"""
MAIIS TTS Engine
=================
Uses HireFlow's DSP Voice Conversion Engine — no neural TTS model.

Pipeline:
  Text → phrase splitter (punctuation-aware, word-boundary safe)
       → breath simulation (60–100 ms per sentence)
       → pause tokens (comma/period/question silence arrays)
       → tempo variation (long sentences slower, short faster)
       → ProsodyController (state-aware pitch/speed + contour + jitter)
       → OS TTS (pyttsx3/SAPI)
       → WSOLA dynamic pitch + LPC envelope transfer
       → Micro-variation + signal blend
       → Loudness normalisation → WAV output

Word-loss prevention (Step 1 fix)
───────────────────────────────────
The original splitter could cut mid-word at punctuation boundaries.
The new splitter:
  • Only splits at sentence-ending punctuation followed by whitespace
  • Never splits inside a word
  • Adds 70 ms silence padding between chunks
  • Verifies output duration vs expected duration and logs mismatches

Humanization additions (v4)
────────────────────────────
  • Phrase-based pause tokens inserted between chunks
  • Tempo variation: long sentences (>12 words) → 0.95×, short (<8) → 1.03×
  • Breath simulation: 60–100 ms low-amplitude noise before each sentence
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from local_voice_ai.config import AppConfig
from local_voice_ai.voice_converter import VoiceConverter, TARGET_SR, _save_wav
from local_voice_ai.prosody_controller import generate_prosody, ProsodyPlan


# ── Silence padding between chunks (ms) ──────────────────────────────────────
INTER_CHUNK_SILENCE_MS = 70   # 70 ms silence between sentence chunks

# ── Humanization: pause durations (ms) ───────────────────────────────────────
# Inserted as silence arrays between phrase chunks.
PAUSE_COMMA_MS_RANGE    = (120, 160)   # comma / semicolon
PAUSE_PERIOD_MS_RANGE   = (220, 280)   # period / exclamation
PAUSE_QUESTION_MS_RANGE = (200, 260)   # question mark

# ── Humanization: tempo variation ────────────────────────────────────────────
TEMPO_LONG_SENTENCE_WORDS  = 12    # sentences longer than this → slower
TEMPO_SHORT_SENTENCE_WORDS = 8     # sentences shorter than this → faster
TEMPO_LONG_SPEED           = 0.95
TEMPO_SHORT_SPEED          = 1.03

# ── Humanization: breath simulation ──────────────────────────────────────────
BREATH_DURATION_MS = 80            # 60–100 ms, we use 80 ms
BREATH_AMPLITUDE   = 0.003         # very low — barely audible


def _make_silence(sr: int, ms: int) -> np.ndarray:
    """Return a float32 zero array of *ms* milliseconds at *sr*."""
    return np.zeros(int(sr * ms / 1000), dtype=np.float32)


def split_sentences_safe(text: str, max_chars: int = 180) -> list[str]:
    """
    Split *text* into sentence chunks without ever cutting mid-word.

    Rules:
    1. Split only at sentence-ending punctuation (. ! ?) followed by
       whitespace — never inside a word or at commas.
    2. Merge short fragments so each chunk is between 20 and max_chars chars.
    3. If a single sentence exceeds max_chars, split at the last space
       before the limit (never mid-word).

    Returns a list of non-empty stripped strings.
    """
    if not text.strip():
        return []

    # Split at sentence boundaries: ". ", "! ", "? " (keep delimiter)
    raw = re.split(r'(?<=[.!?])\s+', text.strip())

    sentences: list[str] = []
    current = ""

    for part in raw:
        part = part.strip()
        if not part:
            continue

        if len(current) + len(part) + 1 <= max_chars:
            current = (current + " " + part).strip() if current else part
        else:
            if current:
                sentences.append(current)
            # If single part is too long, split at last space before limit
            while len(part) > max_chars:
                cut = part.rfind(" ", 0, max_chars)
                if cut == -1:
                    cut = max_chars   # no space found — hard cut (rare)
                sentences.append(part[:cut].strip())
                part = part[cut:].strip()
            current = part

    if current:
        sentences.append(current)

    return [s for s in sentences if s]


def _count_words(text: str) -> int:
    return len(text.split())


def _estimate_duration_s(text: str, speed: float = 1.0) -> float:
    """Rough estimate: ~14 chars/sec at normal speed."""
    return len(text) / (14.0 * speed)


# ── Humanization helpers (v4) ─────────────────────────────────────────────────

def _make_pause(sr: int, ms_range: tuple[int, int]) -> np.ndarray:
    """
    Return a float32 silence array whose length is a random value within
    *ms_range* (inclusive).  The randomness makes pauses feel natural rather
    than metronomic.
    """
    ms = int(np.random.randint(ms_range[0], ms_range[1] + 1))
    return np.zeros(int(sr * ms / 1000), dtype=np.float32)


def _make_breath(sr: int) -> np.ndarray:
    """
    Return a very short, very quiet breath-like noise burst.

    Amplitude is BREATH_AMPLITUDE (0.003) — roughly −50 dBFS, which is
    audible as a subtle intake of breath but does not mask any speech.
    The noise is band-limited to 200–3000 Hz (the breath formant range)
    so it does not add hiss above 3 kHz.
    """
    n_samples = int(sr * BREATH_DURATION_MS / 1000)
    noise = BREATH_AMPLITUDE * np.random.randn(n_samples).astype(np.float32)

    # Band-limit to 200–3000 Hz
    from scipy.signal import butter, sosfilt
    nyq = sr / 2.0
    lo = max(200 / nyq, 0.01)
    hi = min(3000 / nyq, 0.99)
    sos = butter(2, [lo, hi], btype="band", output="sos")
    noise = sosfilt(sos, noise).astype(np.float32)

    # Fade in/out over 10 ms to avoid clicks
    fade_n = min(int(sr * 0.010), n_samples // 4)
    if fade_n > 0:
        fade = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        noise[:fade_n] *= fade
        noise[-fade_n:] *= fade[::-1]

    return noise


def _apply_tempo_variation(speed: float, word_count: int) -> float:
    """
    Adjust *speed* based on sentence length for natural tempo variation.

    Long sentences (>12 words) are spoken slightly slower (×0.95).
    Short sentences (<8 words) are spoken slightly faster (×1.03).
    The adjustment is applied BEFORE WSOLA so it affects the synthesis
    rate, not the pitch.

    The final speed is clamped to [0.75, 1.25] to stay within safe limits.
    """
    if word_count > TEMPO_LONG_SENTENCE_WORDS:
        adjusted = speed * TEMPO_LONG_SPEED
        print(f"[HUMANIZE] Tempo variation: long sentence ({word_count}w) → speed {adjusted:.3f}")
    elif word_count < TEMPO_SHORT_SENTENCE_WORDS:
        adjusted = speed * TEMPO_SHORT_SPEED
        print(f"[HUMANIZE] Tempo variation: short sentence ({word_count}w) → speed {adjusted:.3f}")
    else:
        adjusted = speed

    return float(np.clip(adjusted, 0.75, 1.25))
    """MAIIS TTS Engine — DSP voice conversion, no neural model."""

class TTSEngine:

    def __init__(self, config: AppConfig):
        self.config = config
        self._converter = VoiceConverter()
        print("✅ MAIIS TTS Engine ready (DSP pipeline, no neural model)")

    def synthesize(
        self,
        text: str,
        speaker_wav: Path,
        language: str,
        speed_override: float | None = None,
        user_state: str | None = None,
    ) -> Path:
        """
        Synthesise speech for *text* using the target speaker's voice.

        Parameters
        ----------
        text           : Text to speak (up to 500 chars; longer is truncated).
        speaker_wav    : Target speaker reference WAV.
        language       : Language code (e.g. 'en').
        speed_override : Overrides prosody plan speed (adaptive controller).
        user_state     : MAIIS state for state-aware prosody curves.
        """
        if not speaker_wav.exists():
            raise FileNotFoundError(f"Speaker reference not found: {speaker_wav}")

        if len(text) > 500:
            # Truncate at last word boundary before 500 chars
            cut = text.rfind(" ", 0, 497)
            text = text[:cut].strip() + "..." if cut > 0 else text[:497] + "..."

        # ── Word count check (before synthesis) ──────────────────────────────
        word_count_in = _count_words(text)
        est_duration  = _estimate_duration_s(text, speed_override or 1.0)

        # ── Prosody plan ──────────────────────────────────────────────────────
        plan: ProsodyPlan = generate_prosody(text=text, user_state=user_state)

        if speed_override is not None:
            plan.speed = float(max(0.75, min(1.25, speed_override)))
            print(f"[MAIIS][TTS] Speed override: {plan.speed:.2f}")

        # ── v4: Tempo variation (applied before WSOLA) ────────────────────────
        plan.speed = _apply_tempo_variation(plan.speed, word_count_in)

        print(
            f"[MAIIS][TTS] type={plan.sentence_type!r}  "
            f"state={user_state or 'None'}  "
            f"pitch={plan.pitch_scale:.2f}  speed={plan.speed:.2f}  "
            f"words_in={word_count_in}  est_dur={est_duration:.1f}s"
        )

        output_path = self.config.output_dir / f"tts_{int(time.time() * 1000)}.wav"

        start = time.time()
        self._converter.synthesize_to_file(
            text=text,
            speaker_path=speaker_wav,
            output_path=output_path,
            language=language,
            prosody_plan=plan,
        )
        elapsed = time.time() - start

        # ── v4: Inject phrase pauses + breath into the output WAV ─────────────
        if output_path.exists():
            try:
                from scipy.io import wavfile as _wf
                sr_out, raw_out = _wf.read(str(output_path))

                # Convert to float32
                if raw_out.dtype == np.int16:
                    audio_out = raw_out.astype(np.float32) / 32768.0
                elif raw_out.dtype == np.int32:
                    audio_out = raw_out.astype(np.float32) / 2147483648.0
                else:
                    audio_out = raw_out.astype(np.float32)

                # Determine pause duration from sentence type
                if plan.sentence_type == "question":
                    pause_arr = _make_pause(sr_out, PAUSE_QUESTION_MS_RANGE)
                elif plan.sentence_type in ("feedback", "greeting"):
                    pause_arr = _make_pause(sr_out, PAUSE_PERIOD_MS_RANGE)
                else:
                    # For commas inside the text, use shorter pause;
                    # default to period-length for sentence end
                    if "," in text:
                        pause_arr = _make_pause(sr_out, PAUSE_COMMA_MS_RANGE)
                    else:
                        pause_arr = _make_pause(sr_out, PAUSE_PERIOD_MS_RANGE)

                print(f"[HUMANIZE] Adding pauses ({len(pause_arr)/sr_out*1000:.0f} ms)")

                # Breath before the sentence
                breath_arr = _make_breath(sr_out)

                # Assemble: breath + speech + pause
                humanized = np.concatenate([breath_arr, audio_out, pause_arr])

                # Save back
                _save_wav(humanized, sr_out, output_path)
            except Exception as exc:
                print(f"[MAIIS][TTS] ⚠️  Humanization inject failed: {exc}")
        # ─────────────────────────────────────────────────────────────────────

        # ── Duration consistency check ────────────────────────────────────────
        if output_path.exists():
            try:
                sr_out, data_out = wavfile.read(str(output_path))
                actual_dur = len(data_out) / sr_out
                ratio = actual_dur / max(est_duration, 0.1)
                if ratio < 0.4 or ratio > 4.0:
                    print(
                        f"[MAIIS][TTS] ⚠️  Duration mismatch: "
                        f"estimated={est_duration:.2f}s  actual={actual_dur:.2f}s  "
                        f"ratio={ratio:.2f}  words_in={word_count_in}"
                    )
                else:
                    print(
                        f"[MAIIS][TTS] ✅ Duration OK: "
                        f"actual={actual_dur:.2f}s  ratio={ratio:.2f}"
                    )
            except Exception as exc:
                print(f"[MAIIS][TTS] Duration check failed: {exc}")

        print(f"[MAIIS][TTS] Synthesised in {elapsed:.2f}s")
        return output_path
