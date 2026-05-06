"""
HireFlow Adaptive Audio Processor
===================================
A purpose-built signal processing layer for AI interview voice synthesis.

This module is written entirely from scratch using numpy and scipy —
no pretrained models, no cloud APIs.  It solves three problems that
generic TTS pipelines ignore:

1. Speaker Reference Denoising
   The reference audio recorded in noisy environments (outdoor, fan noise,
   reverb) bleeds into XTTS voice cloning.  We apply a custom spectral
   subtraction algorithm tuned for human speech frequencies (80–8000 Hz)
   to clean the reference before embedding extraction.

2. Artifact-Free Sentence Stitching
   XTTS generates trailing noise/wind in the last ~50ms of each chunk.
   We trim silence + artifacts using an energy envelope detector, then
   apply a raised-cosine crossfade between chunks so the concatenated
   audio sounds like one continuous utterance.

3. Interview Prosody Normalisation
   Interview speech has specific loudness requirements — too quiet sounds
   nervous, too loud sounds aggressive.  We normalise each chunk to a
   target RMS level and apply a mild de-esser to reduce harsh sibilants
   that are amplified by voice cloning.

v3 additions
─────────────
4. Light Reverb (optional)
   A very small room simulation (Schroeder reverberator, from scratch)
   adds a subtle sense of acoustic space without muddying the speech.

5. Dynamic Compression
   A feed-forward compressor (attack/release envelope follower) replaces
   the simple RMS normalisation for more consistent perceived loudness
   across varying speech dynamics.

v4 humanization additions
──────────────────────────
6. apply_energy_envelope()
   Smooth amplitude variation (0.98–1.04) shaped as a gentle arc.
   Breaks up the flat energy profile of synthetic speech.

7. crossfade_concat() — safe-mode upgrade
   Only crossfades when both segment tails have low RMS (< voiced threshold).
   Skips crossfade on voiced boundaries to avoid smearing consonants.
   Crossfade window reduced to 20–25 ms.

8. SpeakerDenoiser — reduced aggressiveness
   DENOISE_ALPHA lowered from 1.8 → 1.2.
   Spectral floor raised from 0.2 % → 0.5 % of original power.
   Protects 2k–6k Hz clarity band.

9. trim_artifacts() — 20 ms guard band
   Last active frame + 2 guard frames (was 2, now 4 = ~20 ms extra).
   Prevents tight trimming that clips final consonants.
"""

from __future__ import annotations

import io
import wave
from pathlib import Path
from typing import Tuple

import numpy as np

# scipy is already a dependency of faster-whisper and coqui-tts
from scipy.signal import butter, sosfilt, resample_poly
from scipy.io import wavfile


# ── Constants ────────────────────────────────────────────────────────────────

INTERVIEW_TARGET_RMS = 0.08        # Target loudness (0–1 float32 scale)
CROSSFADE_MS = 22                  # Crossfade duration (v4: 20–25 ms, was 25)
ARTIFACT_TRIM_MS = 60              # Trim trailing artifacts from each chunk
SILENCE_THRESHOLD_DB = -42         # Below this = silence
DENOISE_ALPHA = 1.2                # v4: reduced from 1.8 → less aggressive
SPEECH_LOW_HZ = 80                 # Lowest speech fundamental
SPEECH_HIGH_HZ = 8000              # Highest useful speech frequency

# Reverb parameters (very small room — subtle presence, not echo)
REVERB_ROOM_SIZE  = 0.08           # Room size coefficient (0 = dry, 1 = large hall)
REVERB_WET_MIX    = 0.12           # Wet/dry mix (12 % wet keeps speech intelligible)

# Dynamic compression parameters
COMP_THRESHOLD    = 0.25           # Amplitude threshold above which gain is reduced
COMP_RATIO        = 3.0            # Compression ratio (3:1)
COMP_ATTACK_MS    = 5.0            # Attack time in ms
COMP_RELEASE_MS   = 80.0           # Release time in ms
COMP_MAKEUP_GAIN  = 1.4            # Post-compression makeup gain

# v4 humanization constants
# Energy envelope: gentle amplitude arc (0.98 → 1.04 → 0.98)
ENERGY_ENV_MIN    = 0.98
ENERGY_ENV_MAX    = 1.04
# Crossfade safe-mode: only crossfade when tail RMS is below this
CROSSFADE_VOICED_RMS_THRESHOLD = 0.04
# Spectral floor raised to protect clarity (was 0.002 = 0.2 %)
_DENOISE_SPECTRAL_FLOOR = 0.005    # 0.5 % of original power


# ── Helpers ──────────────────────────────────────────────────────────────────

def _db_to_linear(db: float) -> float:
    return 10 ** (db / 20.0)


def _rms(signal: np.ndarray) -> float:
    return float(np.sqrt(np.mean(signal.astype(np.float64) ** 2)))


def _load_wav_float(path: Path) -> Tuple[np.ndarray, int]:
    """Load any WAV file as float32 mono, resampled to 24 kHz."""
    sr, data = wavfile.read(str(path))

    # Convert to float32 in [-1, 1]
    if data.dtype == np.int16:
        data = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        data = data.astype(np.float32) / 2147483648.0
    elif data.dtype == np.uint8:
        data = (data.astype(np.float32) - 128.0) / 128.0
    else:
        data = data.astype(np.float32)

    # Stereo → mono
    if data.ndim == 2:
        data = data.mean(axis=1)

    # Resample to 24 kHz (XTTS native rate)
    if sr != 24000:
        gcd = np.gcd(24000, sr)
        data = resample_poly(data, 24000 // gcd, sr // gcd).astype(np.float32)
        sr = 24000

    return data, sr


def _save_wav_float(data: np.ndarray, sr: int, path: Path) -> None:
    """Save float32 audio as 16-bit PCM WAV."""
    clipped = np.clip(data, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    wavfile.write(str(path), sr, pcm)


# ── 1. Speaker Reference Denoiser ────────────────────────────────────────────

class SpeakerDenoiser:
    """
    Spectral subtraction denoiser for speaker reference audio.

    Algorithm (original implementation):
    1. Estimate noise PSD from the first 200ms (assumed to be pre-speech silence
       or background noise before the speaker starts talking).
    2. Compute STFT of the full signal.
    3. Subtract alpha * noise_PSD from the magnitude spectrum (over-subtraction
       with spectral flooring to avoid musical noise).
    4. Reconstruct via ISTFT with original phase.
    5. Apply a bandpass filter (80–8000 Hz) to remove sub-bass rumble and
       high-frequency hiss that voice cloning amplifies.

    This is NOT a neural denoiser — it is a classical DSP algorithm written
    from scratch, which means it runs in <50ms on CPU and has no model weights.
    """

    def __init__(self, sr: int = 24000, frame_ms: int = 25, hop_ms: int = 10):
        self.sr = sr
        self.frame_len = int(sr * frame_ms / 1000)
        self.hop_len = int(sr * hop_ms / 1000)
        self.fft_len = 1
        while self.fft_len < self.frame_len:
            self.fft_len *= 2

    def _stft(self, signal: np.ndarray) -> np.ndarray:
        window = np.hanning(self.frame_len)
        frames = []
        for start in range(0, len(signal) - self.frame_len, self.hop_len):
            frame = signal[start:start + self.frame_len] * window
            frames.append(np.fft.rfft(frame, n=self.fft_len))
        return np.array(frames)  # (n_frames, fft_bins)

    def _istft(self, spec: np.ndarray, original_len: int) -> np.ndarray:
        window = np.hanning(self.frame_len)
        output = np.zeros(original_len + self.frame_len, dtype=np.float64)
        window_sum = np.zeros_like(output)

        for i, frame_spec in enumerate(spec):
            frame = np.fft.irfft(frame_spec, n=self.fft_len)[:self.frame_len]
            start = i * self.hop_len
            output[start:start + self.frame_len] += frame * window
            window_sum[start:start + self.frame_len] += window ** 2

        # Overlap-add normalisation
        mask = window_sum > 1e-8
        output[mask] /= window_sum[mask]
        return output[:original_len].astype(np.float32)

    def _bandpass(self, signal: np.ndarray) -> np.ndarray:
        """Butterworth bandpass 80–8000 Hz."""
        nyq = self.sr / 2.0
        low = SPEECH_LOW_HZ / nyq
        high = min(SPEECH_HIGH_HZ / nyq, 0.99)
        sos = butter(4, [low, high], btype="band", output="sos")
        return sosfilt(sos, signal).astype(np.float32)

    def denoise(self, signal: np.ndarray) -> np.ndarray:
        """
        Denoise a float32 mono signal.
        Returns a cleaned float32 signal of the same length.
        """
        if len(signal) < self.sr * 0.5:
            # Too short to estimate noise — just bandpass
            return self._bandpass(signal)

        # Estimate noise from first 200ms
        noise_frames_n = int(0.2 * self.sr)
        noise_segment = signal[:noise_frames_n]
        noise_spec = self._stft(noise_segment)
        if len(noise_spec) == 0:
            return self._bandpass(signal)

        noise_psd = np.mean(np.abs(noise_spec) ** 2, axis=0)

        # STFT of full signal
        spec = self._stft(signal)
        if len(spec) == 0:
            return self._bandpass(signal)

        mag = np.abs(spec)
        phase = np.angle(spec)

        # Spectral subtraction with flooring (prevents musical noise)
        # v4: floor raised to _DENOISE_SPECTRAL_FLOOR (0.5 %) to protect
        # the 2k–6k Hz clarity band from over-attenuation.
        mag_sq = mag ** 2
        cleaned_sq = mag_sq - DENOISE_ALPHA * noise_psd
        floor = _DENOISE_SPECTRAL_FLOOR * mag_sq
        cleaned_sq = np.maximum(cleaned_sq, floor)
        cleaned_mag = np.sqrt(cleaned_sq)

        # Reconstruct
        cleaned_spec = cleaned_mag * np.exp(1j * phase)
        cleaned = self._istft(cleaned_spec, len(signal))

        # Bandpass to remove residual rumble/hiss
        return self._bandpass(cleaned)


# ── 2. Artifact Trimmer ──────────────────────────────────────────────────────

def trim_artifacts(signal: np.ndarray, sr: int) -> np.ndarray:
    """
    Remove trailing silence and wind artifacts from a TTS chunk.

    XTTS v2 often generates 50–100ms of low-energy noise at the end of
    each synthesised chunk.  This function:
    1. Computes a short-time energy envelope (10ms frames).
    2. Finds the last frame above the silence threshold.
    3. Trims everything after that point + a small guard band.
    4. Also trims leading silence.
    """
    if len(signal) == 0:
        return signal

    frame_len = int(sr * 0.010)  # 10ms frames
    if frame_len == 0:
        return signal

    # Energy envelope
    n_frames = len(signal) // frame_len
    if n_frames == 0:
        return signal

    energy = np.array([
        _rms(signal[i * frame_len:(i + 1) * frame_len])
        for i in range(n_frames)
    ])

    threshold = _db_to_linear(SILENCE_THRESHOLD_DB)

    # Find first and last active frame
    active = np.where(energy > threshold)[0]
    if len(active) == 0:
        return signal  # All silence — return as-is, let caller handle

    first_active = max(0, active[0] - 1)  # 1 frame guard at start
    # v4: 4 guard frames at end (~20 ms) instead of 2 — prevents tight
    # trimming that clips final consonants or trailing voiced sounds.
    last_active = min(n_frames - 1, active[-1] + 4)

    # Extra trim: remove the last ARTIFACT_TRIM_MS regardless
    artifact_frames = int(ARTIFACT_TRIM_MS / 10)
    last_active = max(first_active, last_active - artifact_frames)

    start_sample = first_active * frame_len
    end_sample = (last_active + 1) * frame_len

    return signal[start_sample:end_sample]


# ── 3. Crossfade Stitcher ────────────────────────────────────────────────────

def apply_energy_envelope(signal: np.ndarray) -> np.ndarray:
    """
    Apply a smooth amplitude envelope to break up the flat energy profile
    of synthetic speech.

    The envelope is a gentle arc: starts at ENERGY_ENV_MIN (0.98), rises
    to ENERGY_ENV_MAX (1.04) at the midpoint, then returns to ENERGY_ENV_MIN.
    This gives the utterance a natural breath-arc shape.

    Variation is only +-3 % so it is imperceptible as distortion but
    measurably reduces the robotic flat-energy quality.
    """
    print("[HUMANIZE] Applying envelope")
    n = len(signal)
    if n < 4:
        return signal

    t = np.linspace(0.0, np.pi, n, dtype=np.float64)
    envelope = ENERGY_ENV_MIN + (ENERGY_ENV_MAX - ENERGY_ENV_MIN) * np.sin(t)

    result = signal.astype(np.float64) * envelope
    return np.clip(result, -1.0, 1.0).astype(np.float32)


def crossfade_concat(chunks: list[np.ndarray], sr: int) -> np.ndarray:
    """
    Concatenate audio chunks with raised-cosine crossfade — safe mode (v4).

    v4 changes vs v3:
    - Crossfade window reduced to CROSSFADE_MS (22 ms, was 25 ms).
    - Safe-mode check: crossfade is SKIPPED when either the tail of chunk N
      or the head of chunk N+1 has RMS above CROSSFADE_VOICED_RMS_THRESHOLD.
      This prevents smearing voiced consonants at boundaries.
    - When skipped, a hard concatenation is used (no click because the
      silence padding from process_tts_chunks already separates chunks).
    """
    if not chunks:
        return np.array([], dtype=np.float32)
    if len(chunks) == 1:
        return chunks[0]

    fade_samples = int(sr * CROSSFADE_MS / 1000)
    fade_samples = max(1, fade_samples)

    # Raised-cosine fade curves
    t = np.linspace(0, np.pi, fade_samples, dtype=np.float32)
    fade_out = ((1 + np.cos(t)) / 2).astype(np.float32)
    fade_in  = (1.0 - fade_out).astype(np.float32)

    result = chunks[0].copy()

    for chunk in chunks[1:]:
        if len(result) < fade_samples or len(chunk) < fade_samples:
            result = np.concatenate([result, chunk])
            continue

        # ── Safe-mode check ───────────────────────────────────────────────
        tail_rms = _rms(result[-fade_samples:])
        head_rms = _rms(chunk[:fade_samples])
        both_quiet = (
            tail_rms < CROSSFADE_VOICED_RMS_THRESHOLD and
            head_rms < CROSSFADE_VOICED_RMS_THRESHOLD
        )

        if both_quiet:
            # Standard crossfade — both regions are low-energy (silence/breath)
            overlap = (
                result[-fade_samples:] * fade_out +
                chunk[:fade_samples] * fade_in
            )
            result = np.concatenate([result[:-fade_samples], overlap, chunk[fade_samples:]])
        else:
            # Skip crossfade — at least one side is voiced; hard-concat is safer
            print("[HUMANIZE] Crossfade safe mode — skipping voiced boundary")
            result = np.concatenate([result, chunk])

    return result


# ── 4. Prosody Normaliser ────────────────────────────────────────────────────

def normalise_loudness(signal: np.ndarray, target_rms: float = INTERVIEW_TARGET_RMS) -> np.ndarray:
    """
    Normalise audio to a target RMS level suitable for interview speech.

    Interview context requires consistent loudness — the AI interviewer
    should sound confident and clear, not too quiet (nervous) or too loud
    (aggressive).  We target RMS = 0.08 (~-22 dBFS) which matches typical
    professional podcast/interview audio.
    """
    current_rms = _rms(signal)
    if current_rms < 1e-8:
        return signal
    gain = target_rms / current_rms
    # Soft-limit gain to prevent over-amplification of near-silent chunks
    gain = min(gain, 8.0)
    return np.clip(signal * gain, -1.0, 1.0).astype(np.float32)


def de_ess(signal: np.ndarray, sr: int, threshold: float = 0.15) -> np.ndarray:
    """
    Mild de-esser: attenuate harsh sibilants (4–10 kHz) that voice cloning
    tends to over-emphasise.

    Algorithm: detect frames where high-frequency energy exceeds threshold,
    apply a gentle shelf cut in those frames only.
    """
    if sr < 8000:
        return signal

    frame_len = int(sr * 0.010)
    if frame_len == 0 or len(signal) < frame_len:
        return signal

    # High-shelf filter for sibilant band
    nyq = sr / 2.0
    high = min(4000 / nyq, 0.99)
    sos = butter(2, high, btype="high", output="sos")
    hf = sosfilt(sos, signal)

    output = signal.copy()
    n_frames = len(signal) // frame_len

    for i in range(n_frames):
        s = i * frame_len
        e = s + frame_len
        hf_rms = _rms(hf[s:e])
        if hf_rms > threshold:
            # Attenuate this frame's high frequencies by 6 dB
            reduction = threshold / (hf_rms + 1e-8)
            reduction = max(0.5, reduction)  # Never more than 6 dB cut
            output[s:e] = (signal[s:e] - hf[s:e]) + hf[s:e] * reduction

    return output


# ── 5. Light Reverb ───────────────────────────────────────────────────────────

def apply_light_reverb(
    signal: np.ndarray,
    sr: int,
    room_size: float = REVERB_ROOM_SIZE,
    wet_mix: float = REVERB_WET_MIX,
) -> np.ndarray:
    """
    Add a very subtle room reverb using a Schroeder reverberator.

    The Schroeder reverberator (Schroeder, 1962) is a classic DSP structure
    consisting of parallel comb filters followed by series all-pass filters.
    It is implemented here entirely from scratch in numpy.

    Parameters
    ----------
    signal    : float32 mono audio
    sr        : sample rate
    room_size : controls comb filter delay lengths (0 = dry, 1 = large room)
    wet_mix   : wet/dry blend (0 = fully dry, 1 = fully wet)

    The default settings (room_size=0.08, wet_mix=0.12) produce a very
    subtle sense of acoustic space — enough to make the voice sound less
    'dead' without introducing audible echo or muddiness.
    """
    if wet_mix <= 0.0 or len(signal) < sr * 0.1:
        return signal

    n = len(signal)
    sig = signal.astype(np.float64)

    # Comb filter delays (in samples) — scaled by room_size
    # Base delays chosen to be mutually prime (avoids resonance artefacts)
    base_delays_ms = [29.7, 37.1, 41.1, 43.7]
    comb_gains = [0.805, 0.827, 0.783, 0.764]

    comb_out = np.zeros(n, dtype=np.float64)

    for delay_ms, gain in zip(base_delays_ms, comb_gains):
        delay_samples = max(1, int(sr * delay_ms / 1000.0 * (1.0 + room_size)))
        if delay_samples >= n:
            continue

        # Feedback comb filter: y[n] = x[n] + gain * y[n - delay]
        y = np.zeros(n, dtype=np.float64)
        for i in range(n):
            if i >= delay_samples:
                y[i] = sig[i] + gain * y[i - delay_samples]
            else:
                y[i] = sig[i]
        comb_out += y

    # Normalise comb output
    comb_out /= len(base_delays_ms)

    # All-pass filters for diffusion
    ap_delays_ms = [5.0, 1.7]
    ap_gain = 0.7

    ap_out = comb_out.copy()
    for delay_ms in ap_delays_ms:
        delay_samples = max(1, int(sr * delay_ms / 1000.0))
        if delay_samples >= n:
            continue

        # All-pass: y[n] = -gain*x[n] + x[n-d] + gain*y[n-d]
        x = ap_out.copy()
        y = np.zeros(n, dtype=np.float64)
        for i in range(n):
            xd = x[i - delay_samples] if i >= delay_samples else 0.0
            yd = y[i - delay_samples] if i >= delay_samples else 0.0
            y[i] = -ap_gain * x[i] + xd + ap_gain * yd
        ap_out = y

    # Wet/dry mix
    result = (1.0 - wet_mix) * sig + wet_mix * ap_out
    return np.clip(result, -1.0, 1.0).astype(np.float32)


# ── 6. Dynamic Compression ────────────────────────────────────────────────────

def dynamic_compress(
    signal: np.ndarray,
    sr: int,
    threshold: float = COMP_THRESHOLD,
    ratio: float = COMP_RATIO,
    attack_ms: float = COMP_ATTACK_MS,
    release_ms: float = COMP_RELEASE_MS,
    makeup_gain: float = COMP_MAKEUP_GAIN,
) -> np.ndarray:
    """
    Feed-forward dynamic range compressor.

    Unlike simple RMS normalisation (which applies a single gain to the
    whole signal), a compressor uses an envelope follower to apply
    time-varying gain reduction only when the signal exceeds the threshold.
    This produces more consistent perceived loudness while preserving the
    natural dynamics of speech.

    Algorithm (from scratch):
    1. Compute the instantaneous amplitude envelope using a peak follower
       with separate attack and release time constants.
    2. Compute gain reduction: GR = 1 - (1 - 1/ratio) * max(0, env - threshold)
       (linear domain, simplified feed-forward).
    3. Apply gain reduction sample-by-sample.
    4. Apply makeup gain to restore overall loudness.

    Parameters
    ----------
    threshold   : amplitude above which compression begins (0–1 linear)
    ratio       : compression ratio (e.g. 3.0 = 3:1)
    attack_ms   : time constant for gain reduction onset
    release_ms  : time constant for gain reduction recovery
    makeup_gain : post-compression gain to restore loudness
    """
    n = len(signal)
    if n == 0:
        return signal

    sig = signal.astype(np.float64)

    # Time constants (samples)
    attack_coef  = np.exp(-1.0 / (sr * attack_ms  / 1000.0))
    release_coef = np.exp(-1.0 / (sr * release_ms / 1000.0))

    # Envelope follower
    envelope = np.zeros(n, dtype=np.float64)
    env = 0.0
    for i in range(n):
        level = abs(sig[i])
        if level > env:
            env = attack_coef  * env + (1.0 - attack_coef)  * level
        else:
            env = release_coef * env + (1.0 - release_coef) * level
        envelope[i] = env

    # Gain computation
    gain = np.ones(n, dtype=np.float64)
    above = envelope > threshold
    if np.any(above):
        # Gain reduction in dB: GR_dB = (1 - 1/ratio) * (threshold_dB - env_dB)
        # In linear domain (simplified):
        gain[above] = threshold / (envelope[above] + 1e-12) * (
            1.0 + (envelope[above] / (threshold + 1e-12) - 1.0) / ratio
        )
        gain[above] = np.clip(gain[above], 0.0, 1.0)

    compressed = sig * gain * makeup_gain
    return np.clip(compressed, -1.0, 1.0).astype(np.float32)


# ── 7. Public API ─────────────────────────────────────────────────────────────

_denoiser: SpeakerDenoiser | None = None


def get_denoiser(sr: int = 24000) -> SpeakerDenoiser:
    global _denoiser
    if _denoiser is None or _denoiser.sr != sr:
        _denoiser = SpeakerDenoiser(sr=sr)
    return _denoiser


def clean_speaker_reference(input_path: Path, output_path: Path) -> Path:
    """
    Denoise a speaker reference file and save a cleaned version.
    Called once when a new speaker is uploaded.
    Returns the path to the cleaned file.
    """
    try:
        signal, sr = _load_wav_float(input_path)
        denoiser = get_denoiser(sr)
        cleaned = denoiser.denoise(signal)
        cleaned = normalise_loudness(cleaned, target_rms=0.12)  # Slightly louder for reference
        _save_wav_float(cleaned, sr, output_path)
        print(f"✅ Speaker reference cleaned: {output_path.name}")
        return output_path
    except Exception as e:
        print(f"⚠️ Speaker denoising failed ({e}), using original")
        return input_path


def process_tts_chunks(
    wav_paths: list[Path],
    output_path: Path,
    apply_reverb: bool = True,
    inter_chunk_silence_ms: int = 70,
) -> Path:
    """
    Post-process a list of TTS WAV chunks with word-loss prevention.

    Steps per chunk:
    1. Load
    2. Trim trailing artifacts
    3. Dynamic compression
    4. De-ess
    5. Append *inter_chunk_silence_ms* of silence padding (prevents word clipping)

    Then:
    6. Crossfade-stitch all chunks
    7. Optional light reverb
    8. Final loudness normalisation
    9. Waveform length consistency check (logs warning on anomaly)
    10. Save

    Parameters
    ----------
    wav_paths              : WAV chunk paths to process.
    output_path            : Destination path for combined output WAV.
    apply_reverb           : Apply subtle Schroeder reverb (default True).
    inter_chunk_silence_ms : Silence padding between chunks in ms (default 70).
    """
    chunks: list[np.ndarray] = []
    sr = 24000
    total_input_samples = 0

    for p in wav_paths:
        try:
            signal, file_sr = _load_wav_float(p)
            sr = file_sr
            total_input_samples += len(signal)

            signal = trim_artifacts(signal, sr)
            if len(signal) == 0:
                print(f"⚠️ Chunk {p.name} was all silence after trimming, skipping")
                continue

            signal = dynamic_compress(signal, sr)
            signal = de_ess(signal, sr)

            # v4: energy envelope — gentle amplitude arc per chunk
            signal = apply_energy_envelope(signal)

            # Add silence padding AFTER each chunk to prevent word clipping
            # at chunk boundaries
            if inter_chunk_silence_ms > 0:
                silence = np.zeros(
                    int(sr * inter_chunk_silence_ms / 1000), dtype=np.float32
                )
                signal = np.concatenate([signal, silence])

            chunks.append(signal)
        except Exception as e:
            print(f"⚠️ Could not process chunk {p.name}: {e}")

    if not chunks:
        print("⚠️ All chunks failed processing, falling back to raw concat")
        _raw_concat_wav(wav_paths, output_path)
        return output_path

    combined = crossfade_concat(chunks, sr)

    if apply_reverb:
        combined = apply_light_reverb(combined, sr)
        print(f"   🏠 Light reverb applied (room={REVERB_ROOM_SIZE}, wet={REVERB_WET_MIX})")

    combined = normalise_loudness(combined)

    # ── Waveform length consistency check ─────────────────────────────────────
    output_samples = len(combined)
    if total_input_samples > 0:
        ratio = output_samples / total_input_samples
        if ratio < 0.5 or ratio > 3.0:
            print(
                f"[MAIIS][AudioProcessor] ⚠️  Length anomaly: "
                f"input={total_input_samples} samples  "
                f"output={output_samples} samples  ratio={ratio:.2f}"
            )
        else:
            print(
                f"[MAIIS][AudioProcessor] ✅ Length OK: "
                f"output={output_samples/sr:.2f}s  ratio={ratio:.2f}"
            )

    _save_wav_float(combined, sr, output_path)
    print(f"✅ Audio post-processed: {len(chunks)} chunks → {output_path.name}")
    return output_path


def _raw_concat_wav(wav_paths: list[Path], output_path: Path) -> None:
    """Fallback: raw WAV concatenation without processing."""
    all_frames = b""
    params = None
    for p in wav_paths:
        try:
            with wave.open(str(p), "rb") as wf:
                if params is None:
                    params = wf.getparams()
                all_frames += wf.readframes(wf.getnframes())
        except Exception:
            pass
    if params and all_frames:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams(params)
            out.writeframes(all_frames)
        output_path.write_bytes(buf.getvalue())
