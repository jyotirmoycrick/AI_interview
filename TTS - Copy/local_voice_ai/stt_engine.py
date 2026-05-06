"""
SAMIIS — STT Engine  (Multimodal Feature Extraction)
======================================================
Whisper-based transcription extended with a full multimodal acoustic
feature vector for the Self-Adaptive Multimodal Interview Intelligence
System (SAMIIS).

Beyond basic transcription this engine extracts five acoustic signals
that feed the UserStateModel and AdaptiveInterviewController:

  1. confidence    — duration-weighted exp(avg_logprob) across segments
  2. speech_rate   — words / second of voiced speech
  3. hesitation    — silence ratio between segments (0 = fluent)
  4. energy_var    — variance of per-frame RMS energy (proxy for vocal effort)
  5. pitch_var     — std-dev of voiced F0 contour (proxy for expressiveness)

All five signals are computed from scratch using numpy/scipy — no
additional pretrained models are loaded.

Returned TranscriptionResult
─────────────────────────────
{
    "text":         str,
    "confidence":   float,   # 0.0 – 1.0
    "needs_repeat": bool,
    "language":     str,
    "duration_s":   float,
    "speech_rate":  float,   # words / sec
    "hesitation":   float,   # silence ratio 0–1
    "energy_var":   float,   # RMS frame variance (≥ 0)
    "pitch_var":    float,   # F0 std-dev in Hz (≥ 0)
}
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
import soundfile as sf
from scipy.io import wavfile
from scipy.signal import resample_poly

from faster_whisper import WhisperModel

from local_voice_ai.config import AppConfig


# ── Thresholds ────────────────────────────────────────────────────────────────
LOW_CONFIDENCE_THRESHOLD  = 0.45
MIN_SEGMENT_CHARS         = 3
HIGH_HESITATION_THRESHOLD = 0.35

# Acoustic feature extraction constants
_FRAME_MS   = 25    # RMS / F0 frame length in ms
_HOP_MS     = 10    # Frame hop in ms
_F0_MIN_HZ  = 70
_F0_MAX_HZ  = 380
_UNVOICED_THRESHOLD = 0.25   # Autocorrelation peak threshold


# ── Dataclass ─────────────────────────────────────────────────────────────────

@dataclass
class TranscriptionResult:
    text: str
    confidence: float       # 0.0 – 1.0
    needs_repeat: bool
    language: str
    duration_s: float
    speech_rate: float      # words / sec
    hesitation: float       # silence ratio 0–1
    energy_var: float       # per-frame RMS variance
    pitch_var: float        # F0 contour std-dev (Hz)
    pause_mean_duration: float  # mean inter-segment pause in seconds
    voiced_ratio: float         # fraction of audio span that is voiced (0–1)


class STTEngine:
    """
    SAMIIS STT Engine — Whisper transcription + multimodal acoustic features.

    Loads the Whisper model once and exposes two interfaces:
      transcribe()                → plain str (backward compat)
      transcribe_with_confidence()→ full TranscriptionResult with all 5 features
    """

    def __init__(self, config: AppConfig):
        self.config = config
        if not config.whisper_model_dir.exists():
            raise FileNotFoundError(
                f"Whisper model directory missing: {config.whisper_model_dir}. "
                "Run `python scripts/preload_models.py` during setup."
            )
        print(f"🎤 Loading Whisper model from {config.whisper_model_dir}...")
        self.model = WhisperModel(
            str(config.whisper_model_dir),
            device=config.device,
            compute_type=config.compute_type,
            cpu_threads=4 if config.device == "cpu" else 0,
            num_workers=1,
        )
        print("✅ Whisper model loaded")

    # ── Acoustic feature helpers ──────────────────────────────────────────────

    @staticmethod
    def _load_audio_float(path: Path, target_sr: int = 16000) -> np.ndarray:
        """Load audio as float32 mono at target_sr for feature extraction."""
        try:
            data, sr = sf.read(str(path), always_2d=False)
        except Exception:
            sr, data = wavfile.read(str(path))
            if data.dtype == np.int16:
                data = data.astype(np.float32) / 32768.0
            elif data.dtype == np.int32:
                data = data.astype(np.float32) / 2147483648.0
            else:
                data = data.astype(np.float32)
        if data.ndim == 2:
            data = data.mean(axis=1)
        data = data.astype(np.float32)
        if sr != target_sr:
            import math as _math
            g = _math.gcd(target_sr, sr)
            data = resample_poly(data, target_sr // g, sr // g).astype(np.float32)
        return data

    @staticmethod
    def _compute_energy_variance(signal: np.ndarray, sr: int) -> float:
        """
        Compute variance of per-frame RMS energy.

        A high energy_var indicates the speaker has strong dynamic variation
        (animated, expressive).  A low value indicates flat, monotone delivery
        which correlates with nervousness or disengagement.

        Algorithm: split signal into overlapping frames, compute RMS per frame,
        return variance of the RMS sequence.
        """
        frame_len = int(sr * _FRAME_MS / 1000)
        hop_len   = int(sr * _HOP_MS  / 1000)
        if frame_len == 0 or len(signal) < frame_len:
            return 0.0
        rms_vals: List[float] = []
        for start in range(0, len(signal) - frame_len, hop_len):
            frame = signal[start:start + frame_len]
            rms_vals.append(float(np.sqrt(np.mean(frame.astype(np.float64) ** 2))))
        if len(rms_vals) < 2:
            return 0.0
        return float(np.var(rms_vals))

    @staticmethod
    def _compute_pitch_variance(signal: np.ndarray, sr: int) -> float:
        """
        Compute std-dev of the voiced F0 contour in Hz.

        A high pitch_var indicates expressive, varied intonation.
        A low value indicates flat, monotone speech — a marker of nervousness
        or low engagement in interview research literature.

        Algorithm: autocorrelation-based F0 estimator applied frame-by-frame,
        voiced frames collected, std-dev returned.
        """
        frame_len = int(sr * _FRAME_MS / 1000)
        hop_len   = int(sr * _HOP_MS  / 1000)
        if frame_len < 2 or len(signal) < frame_len:
            return 0.0

        lo = max(2, int(sr / _F0_MAX_HZ))
        hi = min(frame_len - 1, int(sr / _F0_MIN_HZ))
        if lo >= hi:
            return 0.0

        voiced_f0: List[float] = []
        for start in range(0, len(signal) - frame_len, hop_len):
            frame = signal[start:start + frame_len].astype(np.float64)
            frame *= np.hanning(frame_len)
            fft_n = 1
            while fft_n < 2 * frame_len:
                fft_n <<= 1
            F   = np.fft.rfft(frame, n=fft_n)
            acf = np.fft.irfft(F * np.conj(F))[:frame_len].real
            if acf[0] < 1e-10:
                continue
            acf /= acf[0]
            peak = int(np.argmax(acf[lo:hi])) + lo
            if acf[peak] >= _UNVOICED_THRESHOLD:
                voiced_f0.append(float(sr) / peak)

        if len(voiced_f0) < 2:
            return 0.0
        return float(np.std(voiced_f0))

    # ── Public interface ──────────────────────────────────────────────────────

    def transcribe(self, audio_path: Path) -> dict:
        """
        Transcribe audio and return all features as a plain dictionary.

        This is the primary public interface for scripts and dataset building.
        It delegates entirely to transcribe_with_confidence() — no features
        are recomputed.

        Returns
        -------
        dict with keys:
            text          : str    — transcribed text
            confidence    : float  — ASR confidence 0–1
            speech_rate   : float  — words per second
            hesitation    : float  — silence ratio 0–1
            energy_var    : float  — per-frame RMS variance
            pitch_var     : float  — F0 std-dev in Hz
            pause_mean_duration : float — mean inter-segment pause (s)
            voiced_ratio  : float  — fraction of audio span that is voiced
            needs_repeat  : bool   — True if confidence is too low
            language      : str    — detected language code
            duration_s    : float  — wall-clock transcription time
        """
        r = self.transcribe_with_confidence(audio_path)
        return {
            "text":               r.text,
            "confidence":         r.confidence,
            "speech_rate":        r.speech_rate,
            "hesitation":         r.hesitation,
            "energy_var":         r.energy_var,
            "pitch_var":          r.pitch_var,
            "pause_mean_duration": r.pause_mean_duration,
            "voiced_ratio":       r.voiced_ratio,
            "needs_repeat":       r.needs_repeat,
            "language":           r.language,
            "duration_s":         r.duration_s,
        }

    def transcribe_with_confidence(self, audio_path: Path) -> TranscriptionResult:
        """
        Transcribe audio and return the full multimodal feature vector.

        Acoustic features (energy_var, pitch_var) are extracted directly
        from the raw audio file using numpy/scipy — independent of Whisper.
        This means they reflect the actual acoustic signal, not the ASR model's
        internal representations.
        """
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        start_time = time.time()

        # ── Whisper transcription ─────────────────────────────────────────────
        segments_iter, info = self.model.transcribe(
            str(audio_path),
            beam_size=5,
            best_of=5,
            temperature=0.0,
            vad_filter=True,
            vad_parameters=dict(
                threshold=0.45,
                min_speech_duration_ms=200,
                min_silence_duration_ms=400,
            ),
            language="en",
            condition_on_previous_text=False,
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
            no_speech_threshold=0.55,
        )

        accepted_texts: List[str] = []
        weighted_conf_sum   = 0.0
        total_voiced_dur    = 0.0
        total_word_count    = 0
        total_silence       = 0.0
        prev_end: float     = 0.0
        first_start: Optional[float] = None
        last_end: float     = 0.0
        pause_durations: List[float] = []   # individual inter-segment gaps

        for seg in segments_iter:
            text = seg.text.strip()
            if len(text) < MIN_SEGMENT_CHARS:
                continue
            seg_conf = math.exp(max(seg.avg_logprob, -4.0))
            if seg_conf < 0.15:
                print(f"⚠️  Low-conf segment skipped (conf={seg_conf:.2f}): '{text}'")
                continue

            seg_dur = seg.end - seg.start
            if first_start is None:
                first_start = seg.start
            else:
                gap = seg.start - prev_end
                if gap > 0:
                    total_silence += gap
                    pause_durations.append(gap)

            prev_end = seg.end
            last_end = seg.end
            accepted_texts.append(text)
            weighted_conf_sum += seg_conf * seg_dur
            total_voiced_dur  += seg_dur
            total_word_count  += len(text.split())

        result_text = " ".join(accepted_texts).strip()
        elapsed = time.time() - start_time

        # ── Derived metrics ───────────────────────────────────────────────────
        if total_voiced_dur > 0:
            overall_confidence = weighted_conf_sum / total_voiced_dur
            speech_rate        = round(total_word_count / total_voiced_dur, 3)
        else:
            overall_confidence = 0.5 if result_text else 0.0
            speech_rate        = 0.0

        audio_span = last_end - (first_start or 0.0)
        hesitation = round(min(total_silence / audio_span, 1.0), 3) if audio_span > 0 else 0.0

        needs_repeat = overall_confidence < LOW_CONFIDENCE_THRESHOLD or len(result_text) < 5

        # pause_mean_duration: mean of individual inter-segment gaps
        pause_mean_duration = round(float(np.mean(pause_durations)), 3) if pause_durations else 0.0

        # voiced_ratio: fraction of audio span that is voiced speech
        voiced_ratio = round(total_voiced_dur / audio_span, 3) if audio_span > 0 else 0.0

        # ── Acoustic feature extraction (from raw audio) ──────────────────────
        try:
            raw_signal = self._load_audio_float(audio_path, target_sr=16000)
            energy_var = round(self._compute_energy_variance(raw_signal, 16000), 6)
            pitch_var  = round(self._compute_pitch_variance(raw_signal, 16000), 3)
        except Exception as exc:
            print(f"⚠️  Acoustic feature extraction failed: {exc}")
            energy_var = 0.0
            pitch_var  = 0.0

        # ── Structured research log ───────────────────────────────────────────
        print(
            f"🎤 STT {elapsed:.2f}s | conf={overall_confidence:.3f} | "
            f"rate={speech_rate:.2f}w/s | hesit={hesitation:.3f} | "
            f"energy_var={energy_var:.5f} | pitch_var={pitch_var:.1f}Hz | "
            f"pause_mean={pause_mean_duration:.2f}s | voiced_ratio={voiced_ratio:.3f} | "
            f"repeat={needs_repeat}"
        )
        print(f"[MAIIS][STT] confidence={overall_confidence:.3f} → "
              f"{'REPEAT' if needs_repeat else 'OK'}")
        print(f"[MAIIS][STT] speech_rate={speech_rate:.3f}  hesitation={hesitation:.3f}  "
              f"energy_var={energy_var:.5f}  pitch_var={pitch_var:.3f}  "
              f"pause_mean={pause_mean_duration:.3f}  voiced_ratio={voiced_ratio:.3f}")

        return TranscriptionResult(
            text=result_text,
            confidence=round(overall_confidence, 3),
            needs_repeat=needs_repeat,
            language=info.language,
            duration_s=round(elapsed, 2),
            speech_rate=speech_rate,
            hesitation=hesitation,
            energy_var=energy_var,
            pitch_var=pitch_var,
            pause_mean_duration=pause_mean_duration,
            voiced_ratio=voiced_ratio,
        )
