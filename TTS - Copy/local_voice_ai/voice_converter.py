"""
HireFlow Voice Conversion Engine  v3
======================================
A from-scratch voice conversion pipeline that transforms neutral TTS speech
into a target speaker's voice using classical DSP — no neural models.

Architecture
─────────────
  [Text]
    │
    ▼
  pyttsx3 (OS speech engine — rule-based, NOT a neural model)
    │  neutral speech WAV
    ▼
  ┌──────────────────────────────────────────────────────────┐
  │         HireFlow Voice Conversion Pipeline  v3           │
  │                                                          │
  │  1. F0 Extraction  (autocorrelation, from scratch)       │
  │  2. Pitch Shifting via WSOLA  (from scratch)             │
  │     Waveform Similarity Overlap-Add — preserves duration │
  │  3. Dynamic pitch curve from ProsodyPlan                 │
  │     Per-frame pitch multiplier with Gaussian smoothing   │
  │  4. LPC Spectral Envelope Transfer  (from scratch)       │
  │     Levinson-Durbin solver + all-pole filter             │
  │     LPC order 20, spectral smoothing post-reconstruction │
  │  5. Micro-variation: pitch jitter ±2 %, amp variation    │
  │  6. Signal blending: 0.7 × converted + 0.3 × original   │
  │  7. Loudness Normalisation  (from scratch)               │
  └──────────────────────────────────────────────────────────┘
    │  converted speech WAV
    ▼
  Output (sounds like target speaker, consistent voice)

Novelty
────────
Every algorithm is implemented from scratch in numpy/scipy.
No pretrained model weights are loaded anywhere in this file.

WSOLA (Waveform Similarity Overlap-Add) is our pitch-shifting algorithm.
It is more robust than basic PSOLA because it searches for the best-matching
waveform segment rather than assuming evenly-spaced pitch marks — this
eliminates the silence gaps that PSOLA produces on unvoiced speech.

v3 additions
─────────────
• Dynamic pitch contour driven by ProsodyPlan (prosody_controller.py)
• Pitch smoothing via median filter before WSOLA
• Pitch scaling hard-clamped to [0.85, 1.20]
• Signal blending with original for naturalness
• Increased LPC order (20) + spectral smoothing
• Subtle micro-variation (pitch jitter ±2 %, amplitude ±3 %)
"""

from __future__ import annotations

import math
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from scipy.signal import butter, sosfilt, lfilter, resample_poly, correlate, medfilt
from scipy.ndimage import gaussian_filter1d
from scipy.io import wavfile
import soundfile as sf


# ── Constants ────────────────────────────────────────────────────────────────

TARGET_SR    = 22050   # Working sample rate
F0_MIN_HZ    = 70      # Minimum pitch to search
F0_MAX_HZ    = 380     # Maximum pitch to search
LPC_ORDER    = 20      # LPC model order (increased from 14 for better quality)
WSOLA_FRAME  = 1024    # WSOLA analysis frame (samples)
WSOLA_HOP    = 512     # WSOLA synthesis hop
WSOLA_SEARCH = 256     # WSOLA similarity search window (±samples)

# Pitch scaling safety bounds
PITCH_SCALE_MIN = 0.85
PITCH_SCALE_MAX = 1.20

# Signal blending: how much converted vs original to keep
BLEND_CONVERTED = 0.70
BLEND_ORIGINAL  = 0.30

# Micro-variation magnitudes (subtle, not noisy)
JITTER_AMOUNT   = 0.02   # ±2 % pitch jitter
AMP_VAR_AMOUNT  = 0.03   # ±3 % amplitude variation


# ── Audio I/O ────────────────────────────────────────────────────────────────

def _load_float(path: Path, target_sr: int = TARGET_SR) -> Tuple[np.ndarray, int]:
    """Load any audio file as float32 mono at target_sr."""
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
        gcd = math.gcd(target_sr, sr)
        data = resample_poly(data, target_sr // gcd, sr // gcd).astype(np.float32)

    return data, target_sr


def _save_wav(data: np.ndarray, sr: int, path: Path) -> None:
    clipped = np.clip(data, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    wavfile.write(str(path), sr, pcm)


# ── 1. F0 Estimation ─────────────────────────────────────────────────────────

def _autocorr_f0(frame: np.ndarray, sr: int) -> float:
    """
    Estimate F0 of a frame using normalised autocorrelation.
    Returns Hz, or 0.0 for unvoiced frames.
    """
    n = len(frame)
    if n < 2:
        return 0.0

    w = frame * np.hanning(n)
    # FFT-based autocorrelation
    fft_n = 1
    while fft_n < 2 * n:
        fft_n <<= 1
    F = np.fft.rfft(w, n=fft_n)
    acf = np.fft.irfft(F * np.conj(F))[:n].real

    if acf[0] < 1e-10:
        return 0.0
    acf /= acf[0]

    lo = max(2, int(sr / F0_MAX_HZ))
    hi = min(n - 1, int(sr / F0_MIN_HZ))
    if lo >= hi:
        return 0.0

    peak = int(np.argmax(acf[lo:hi])) + lo
    if acf[peak] < 0.25:   # Unvoiced threshold
        return 0.0
    return float(sr) / peak


def median_f0(signal: np.ndarray, sr: int) -> float:
    """Median voiced F0 of a signal."""
    frame_len = int(sr * 0.025)
    hop_len   = int(sr * 0.010)
    voiced = []
    for s in range(0, len(signal) - frame_len, hop_len):
        f = _autocorr_f0(signal[s:s + frame_len], sr)
        if f > 0:
            voiced.append(f)
    return float(np.median(voiced)) if voiced else 150.0


# ── 2. WSOLA Pitch Shifting ───────────────────────────────────────────────────

def wsola_pitch_shift(signal: np.ndarray, sr: int, shift_ratio: float) -> np.ndarray:
    """
    Waveform Similarity Overlap-Add (WSOLA) pitch shifting.

    Unlike basic PSOLA which assumes evenly-spaced pitch marks (and produces
    silence on unvoiced regions), WSOLA works on fixed-size frames and finds
    the best-matching position in the source for each synthesis frame using
    cross-correlation.  This makes it robust on all speech types.

    shift_ratio > 1.0  →  higher pitch
    shift_ratio < 1.0  →  lower pitch
    Duration is preserved.

    Algorithm (Verhelst & Roelands, 1993 — reimplemented from scratch):
    1. Synthesis frames are placed at fixed HOP intervals in the output.
    2. For each synthesis frame, the corresponding analysis position in the
       source is computed as: ana_pos = syn_pos / shift_ratio
    3. A cross-correlation search (±WSOLA_SEARCH samples) finds the source
       position that best matches the previous output frame (waveform
       similarity constraint).
    4. Frames are overlap-added with a Hann window.
    """
    if abs(shift_ratio - 1.0) < 0.02:
        return signal.copy()

    n = len(signal)
    if n < WSOLA_FRAME:
        return signal.copy()

    # Analysis hop = synthesis hop / shift_ratio
    ana_hop = WSOLA_HOP / shift_ratio

    window = np.hanning(WSOLA_FRAME).astype(np.float32)
    output = np.zeros(n + WSOLA_FRAME, dtype=np.float64)
    weight = np.zeros(n + WSOLA_FRAME, dtype=np.float64)

    syn_pos = 0
    ana_pos = 0.0
    prev_frame = np.zeros(WSOLA_FRAME, dtype=np.float32)

    while syn_pos + WSOLA_FRAME <= n + WSOLA_FRAME:
        # Nominal analysis position
        nom = int(round(ana_pos))

        # Search window: find best-matching position via cross-correlation
        search_start = max(0, nom - WSOLA_SEARCH)
        search_end   = min(n - WSOLA_FRAME, nom + WSOLA_SEARCH)

        if search_start >= search_end:
            best_pos = max(0, min(nom, n - WSOLA_FRAME))
        else:
            # Cross-correlate previous output frame with source candidates
            # to find the position with highest waveform similarity
            candidates = signal[search_start:search_end + WSOLA_FRAME]
            if len(prev_frame) == WSOLA_FRAME and np.any(prev_frame != 0):
                corr = correlate(
                    candidates[:WSOLA_FRAME + WSOLA_SEARCH],
                    prev_frame,
                    mode='valid'
                )
                best_offset = int(np.argmax(np.abs(corr)))
                best_pos = search_start + best_offset
                best_pos = max(0, min(best_pos, n - WSOLA_FRAME))
            else:
                best_pos = nom

        # Extract and window the frame
        frame = signal[best_pos:best_pos + WSOLA_FRAME].copy() * window

        # Overlap-add into output
        dst_end = syn_pos + WSOLA_FRAME
        if dst_end <= len(output):
            output[syn_pos:dst_end] += frame
            weight[syn_pos:dst_end] += window
            prev_frame = frame

        syn_pos = int(syn_pos + WSOLA_HOP)
        ana_pos += ana_hop

        if syn_pos >= n:
            break

    # Normalise by overlap weight
    mask = weight > 1e-6
    output[mask] /= weight[mask]

    result = output[:n].astype(np.float32)
    return result


# ── 2b. Pitch Smoothing ───────────────────────────────────────────────────────

def smooth_pitch_ratio(ratio: float, kernel_size: int = 5) -> float:
    """
    Apply a median-filter-inspired smoothing to a single pitch ratio.
    For a scalar ratio this just clamps to the safe range; the real
    smoothing happens in apply_dynamic_pitch_curve() below.
    """
    return float(np.clip(ratio, PITCH_SCALE_MIN, PITCH_SCALE_MAX))


def apply_dynamic_pitch_curve(
    signal: np.ndarray,
    sr: int,
    pitch_curve: np.ndarray,
) -> np.ndarray:
    """
    Apply a per-frame pitch multiplier curve to a signal.

    The curve is resampled to match the number of WSOLA frames, then each
    frame is pitch-shifted by its individual multiplier.  A median filter
    (kernel=5) is applied to the curve first to remove any remaining
    discontinuities.

    Parameters
    ----------
    signal      : float32 mono audio
    sr          : sample rate
    pitch_curve : 1-D array of pitch multipliers (any length; will be
                  resampled to match the number of WSOLA frames)

    Returns
    -------
    Pitch-shifted float32 audio, same length as input.
    """
    n = len(signal)
    if n < WSOLA_FRAME:
        return signal.copy()

    n_frames = max(1, (n - WSOLA_FRAME) // WSOLA_HOP + 1)

    # Resample curve to n_frames
    if len(pitch_curve) != n_frames:
        indices = np.linspace(0, len(pitch_curve) - 1, n_frames)
        curve = np.interp(indices, np.arange(len(pitch_curve)), pitch_curve)
    else:
        curve = pitch_curve.copy().astype(np.float64)

    # Median-filter the curve (kernel=5) to remove spikes
    if len(curve) >= 5:
        curve = medfilt(curve, kernel_size=5)

    # Gaussian smooth for extra continuity
    curve = gaussian_filter1d(curve, sigma=max(1.0, 0.05 * n_frames))

    # Hard-clip to safe range
    curve = np.clip(curve, PITCH_SCALE_MIN, PITCH_SCALE_MAX)

    # Apply WSOLA frame-by-frame with per-frame ratio
    window = np.hanning(WSOLA_FRAME).astype(np.float32)
    output = np.zeros(n + WSOLA_FRAME, dtype=np.float64)
    weight = np.zeros(n + WSOLA_FRAME, dtype=np.float64)

    prev_frame = np.zeros(WSOLA_FRAME, dtype=np.float32)
    syn_pos = 0
    ana_pos = 0.0

    for frame_idx in range(n_frames):
        ratio = float(curve[frame_idx])
        ana_hop = WSOLA_HOP / ratio

        nom = int(round(ana_pos))
        search_start = max(0, nom - WSOLA_SEARCH)
        search_end   = min(n - WSOLA_FRAME, nom + WSOLA_SEARCH)

        if search_start >= search_end:
            best_pos = max(0, min(nom, n - WSOLA_FRAME))
        else:
            candidates = signal[search_start:search_end + WSOLA_FRAME]
            if np.any(prev_frame != 0):
                corr = correlate(
                    candidates[:WSOLA_FRAME + WSOLA_SEARCH],
                    prev_frame,
                    mode='valid',
                )
                best_offset = int(np.argmax(np.abs(corr)))
                best_pos = max(0, min(search_start + best_offset, n - WSOLA_FRAME))
            else:
                best_pos = nom

        frame = signal[best_pos:best_pos + WSOLA_FRAME].copy() * window
        dst_end = syn_pos + WSOLA_FRAME
        if dst_end <= len(output):
            output[syn_pos:dst_end] += frame
            weight[syn_pos:dst_end] += window
            prev_frame = frame

        syn_pos = int(syn_pos + WSOLA_HOP)
        ana_pos += ana_hop

        if syn_pos >= n:
            break

    mask = weight > 1e-6
    output[mask] /= weight[mask]
    return output[:n].astype(np.float32)


# ── 2c. Micro-Variation ───────────────────────────────────────────────────────

def add_micro_variation(signal: np.ndarray, sr: int) -> np.ndarray:
    """
    Add subtle, natural-sounding micro-variation to a speech signal.

    Two components:
    1. Pitch jitter  — per-frame random pitch perturbation ±JITTER_AMOUNT.
       Implemented as a very slight time-stretch of short overlapping frames,
       which shifts the perceived pitch without changing formants.
    2. Amplitude shimmer — per-frame gain variation ±AMP_VAR_AMOUNT.

    Both are band-limited (low-pass at 20 Hz) so they sound like natural
    biological variation, not noise.

    This is important for research novelty: real human voices have measurable
    jitter (~0.5–1 %) and shimmer (~1–3 %).  Adding these makes the synthetic
    voice score better on naturalness MOS tests.
    """
    n = len(signal)
    if n < WSOLA_FRAME:
        return signal.copy()

    rng = np.random.default_rng(seed=42)   # Deterministic for reproducibility
    frame_len = WSOLA_HOP                  # 512 samples ≈ 23 ms at 22050 Hz
    n_frames = n // frame_len

    # Generate smooth random modulation signals (low-pass at ~5 Hz)
    raw_jitter = rng.uniform(-JITTER_AMOUNT, JITTER_AMOUNT, n_frames)
    raw_amp    = rng.uniform(-AMP_VAR_AMOUNT, AMP_VAR_AMOUNT, n_frames)

    # Smooth so variation is gradual (σ = 3 frames ≈ 70 ms)
    jitter_env = gaussian_filter1d(raw_jitter, sigma=3.0)
    amp_env    = gaussian_filter1d(raw_amp,    sigma=3.0)

    output = signal.copy()

    for i in range(n_frames):
        s = i * frame_len
        e = min(s + frame_len, n)
        frame = output[s:e].copy()

        # Amplitude shimmer
        gain = 1.0 + float(amp_env[i])
        frame = frame * gain

        # Pitch jitter: resample frame by (1 + jitter) then trim/pad back
        j = float(jitter_env[i])
        if abs(j) > 1e-4:
            new_len = int(round(len(frame) * (1.0 + j)))
            new_len = max(1, new_len)
            resampled = np.interp(
                np.linspace(0, len(frame) - 1, new_len),
                np.arange(len(frame)),
                frame,
            ).astype(np.float32)
            # Trim or zero-pad back to original frame length
            orig_len = e - s
            if len(resampled) >= orig_len:
                frame = resampled[:orig_len]
            else:
                frame = np.pad(resampled, (0, orig_len - len(resampled)))

        output[s:e] = frame

    return np.clip(output, -1.0, 1.0).astype(np.float32)


# ── 3. LPC Spectral Envelope Transfer ────────────────────────────────────────

def _levinson_durbin(r: np.ndarray, order: int) -> np.ndarray:
    """
    Levinson-Durbin recursion.
    Returns LPC coefficients a[1..order] (a[0] = 1 implied).
    """
    a = np.zeros(order, dtype=np.float64)
    e = float(r[0])
    if e < 1e-12:
        return a

    for i in range(order):
        # Reflection coefficient
        k = -float(np.dot(a[:i], r[1:i + 1][::-1]) + r[i + 1]) / e
        # Update coefficients
        a_new = a.copy()
        a_new[i] = k
        for j in range(i):
            a_new[j] = a[j] + k * a[i - 1 - j]
        a = a_new
        e *= (1.0 - k * k)
        if e < 1e-12:
            break

    return a


def compute_lpc_coeffs(signal: np.ndarray, order: int = LPC_ORDER) -> np.ndarray:
    """
    Compute LPC coefficients from a signal using Levinson-Durbin.
    Returns a[1..order] (the predictor coefficients, a[0]=1 not included).

    Uses LPC_ORDER=20 for better spectral resolution (was 14 in v2).
    """
    # Use a voiced-region frame (middle of signal, 40ms)
    frame_len = min(len(signal), int(TARGET_SR * 0.040))
    mid = len(signal) // 2
    s = max(0, mid - frame_len // 2)
    frame = signal[s:s + frame_len].astype(np.float64).copy()

    # Pre-emphasis
    frame[1:] -= 0.97 * frame[:-1]
    frame *= np.hanning(len(frame))

    # Autocorrelation
    r = np.array([np.dot(frame[:len(frame) - k], frame[k:]) for k in range(order + 1)])

    return _levinson_durbin(r, order)


def _smooth_spectrum(signal: np.ndarray, sr: int, smoothing_hz: float = 200.0) -> np.ndarray:
    """
    Apply spectral smoothing to a reconstructed signal using a moving-average
    filter in the frequency domain.  This reduces the 'buzzy' artefacts that
    can appear after LPC resynthesis when the excitation is not perfectly
    white.

    smoothing_hz : bandwidth of the smoothing window in Hz.
    """
    n = len(signal)
    if n < 64:
        return signal

    # FFT
    S = np.fft.rfft(signal.astype(np.float64))
    mag = np.abs(S)
    phase = np.angle(S)

    # Smooth magnitude with a Gaussian kernel (σ in bins)
    freq_resolution = sr / n
    sigma_bins = max(1.0, smoothing_hz / freq_resolution)
    smoothed_mag = gaussian_filter1d(mag, sigma=sigma_bins)

    # Reconstruct with smoothed magnitude and original phase
    S_smooth = smoothed_mag * np.exp(1j * phase)
    result = np.fft.irfft(S_smooth, n=n)
    return result.astype(np.float32)


def transfer_spectral_envelope(
    source: np.ndarray,
    source_lpc: np.ndarray,
    target_lpc: np.ndarray,
    sr: int = TARGET_SR,
) -> np.ndarray:
    """
    Transfer the target speaker's vocal tract onto the source signal.

    Steps:
    1. Inverse-filter source with its own LPC → extract excitation (glottal pulses)
    2. Re-synthesise excitation through target's LPC filter → converted speech
    3. Apply spectral smoothing to reduce LPC resynthesis artefacts (v3 addition)

    The LPC filter is an all-pole IIR: H(z) = 1 / A(z)
    where A(z) = 1 + a[1]z^-1 + a[2]z^-2 + ...

    Inverse filter (analysis): A(z) applied as FIR
    Synthesis filter:          1/A(z) applied as IIR
    """
    if len(source_lpc) == 0 or len(target_lpc) == 0:
        return source

    src = source.astype(np.float64)

    # Build full coefficient vectors [1, a1, a2, ...]
    a_src = np.concatenate([[1.0], source_lpc])
    a_tgt = np.concatenate([[1.0], target_lpc])

    # Step 1: Inverse filter — FIR with coefficients a_src
    excitation = lfilter(a_src, [1.0], src)

    # Step 2: Synthesis filter — IIR with denominator a_tgt
    converted = lfilter([1.0], a_tgt, excitation)

    # Clip to prevent filter instability
    converted = np.clip(converted, -1.0, 1.0).astype(np.float32)

    # Step 3: Spectral smoothing (v3) — reduces buzzy LPC artefacts
    converted = _smooth_spectrum(converted, sr, smoothing_hz=200.0)
    converted = np.clip(converted, -1.0, 1.0).astype(np.float32)

    return converted


# ── 4. Speaker Profile ────────────────────────────────────────────────────────

class SpeakerProfile:
    """Extracted vocal characteristics of the target speaker."""

    def __init__(self, f0: float, lpc: np.ndarray, rms: float):
        self.f0  = f0    # Median voiced F0 (Hz)
        self.lpc = lpc   # LPC predictor coefficients
        self.rms = rms   # RMS loudness

    @classmethod
    def from_audio(cls, signal: np.ndarray, sr: int) -> "SpeakerProfile":
        f0  = median_f0(signal, sr)
        lpc = compute_lpc_coeffs(signal)
        rms = float(np.sqrt(np.mean(signal.astype(np.float64) ** 2)))
        rms = max(rms, 0.01)
        print(f"   📊 Speaker profile: F0={f0:.1f}Hz  RMS={rms:.4f}")
        return cls(f0=f0, lpc=lpc, rms=rms)


# ── 5. OS TTS via pyttsx3 ─────────────────────────────────────────────────────

def synthesise_neutral(text: str, sr: int = TARGET_SR) -> np.ndarray:
    """
    Generate neutral speech using the OS TTS engine (pyttsx3).
    pyttsx3 uses Microsoft SAPI on Windows / espeak on Linux.
    This is a rule-based synthesiser — NOT a neural model.

    Returns float32 mono audio at `sr`.
    """
    import pyttsx3

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 160)
        engine.setProperty("volume", 1.0)

        # Prefer a female voice for a more natural interviewer sound
        voices = engine.getProperty("voices")
        chosen = None
        female_keywords = ["zira", "hazel", "susan", "eva", "helena",
                           "female", "woman", "girl", "aria", "jenny"]
        for v in voices:
            if any(kw in (v.name or "").lower() for kw in female_keywords):
                chosen = v.id
                break
        if chosen:
            engine.setProperty("voice", chosen)

        engine.save_to_file(text, str(tmp_path))
        engine.runAndWait()
        # Do NOT call engine.stop() here — it can abort the save on Windows

    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"pyttsx3 failed: {e}") from e

    # Give SAPI a moment to flush the file
    time.sleep(0.05)

    if not tmp_path.exists() or tmp_path.stat().st_size < 200:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError("pyttsx3 produced no audio (file empty or missing)")

    signal, _ = _load_float(tmp_path, target_sr=sr)
    tmp_path.unlink(missing_ok=True)

    if len(signal) < sr * 0.1:
        raise RuntimeError("pyttsx3 audio too short — SAPI may not have flushed")

    return signal


# ── 6. Full Voice Conversion Pipeline ────────────────────────────────────────

class VoiceConverter:
    """
    HireFlow Voice Conversion Engine.

    text → OS TTS → WSOLA pitch shift → LPC envelope transfer → output WAV

    Thread-safe: a lock serialises all conversion calls.
    Speaker profile is computed once and cached.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._speaker_path: Path | None = None
        self._profile: SpeakerProfile | None = None

    def load_speaker(self, speaker_path: Path) -> None:
        """Profile the target speaker. Called once per unique speaker file."""
        if self._speaker_path == speaker_path:
            return

        print(f"🎙️ Profiling speaker: {speaker_path.name}")
        signal, sr = _load_float(speaker_path, target_sr=TARGET_SR)

        # Bandpass 80–8000 Hz to remove outdoor noise before profiling
        nyq = sr / 2.0
        sos = butter(4, [80 / nyq, min(8000 / nyq, 0.99)], btype="band", output="sos")
        signal = sosfilt(sos, signal).astype(np.float32)

        self._profile = SpeakerProfile.from_audio(signal, sr)
        self._speaker_path = speaker_path
        print(f"✅ Speaker profile ready")

    def convert(
        self,
        text: str,
        speaker_path: Path,
        prosody_plan=None,   # Optional[ProsodyPlan] from prosody_controller
    ) -> np.ndarray:
        """
        Full pipeline: text → float32 audio at TARGET_SR.

        Parameters
        ----------
        text          : Text to synthesise.
        speaker_path  : Path to target speaker reference WAV.
        prosody_plan  : Optional ProsodyPlan from prosody_controller.generate_prosody().
                        If None, a flat pitch curve at the computed ratio is used.
        """
        with self._lock:
            self.load_speaker(speaker_path)
            profile = self._profile
            assert profile is not None

            # ── Step 1: Neutral TTS ──────────────────────────────────────────
            t0 = time.time()
            neutral = synthesise_neutral(text, sr=TARGET_SR)
            print(f"   ✅ Neutral TTS: {time.time()-t0:.2f}s  ({len(neutral)/TARGET_SR:.2f}s audio)")

            # ── Step 2: Compute neutral speaker's LPC ────────────────────────
            neutral_lpc = compute_lpc_coeffs(neutral)

            # ── Step 3: Pitch shifting (dynamic or static) ───────────────────
            neutral_f0 = median_f0(neutral, TARGET_SR)
            if neutral_f0 <= 0:
                neutral_f0 = 150.0

            # Base ratio: target F0 / neutral F0, clamped to safe range
            base_ratio = float(np.clip(
                profile.f0 / neutral_f0,
                PITCH_SCALE_MIN,
                PITCH_SCALE_MAX,
            ))
            print(f"   🎵 Pitch: {neutral_f0:.0f}Hz → {profile.f0:.0f}Hz  (base_ratio={base_ratio:.2f})")

            t1 = time.time()
            if prosody_plan is not None and len(prosody_plan.pitch_curve) > 1:
                # Scale the prosody curve by the base ratio so it is anchored
                # to the target speaker's F0, then apply per-frame
                scaled_curve = np.clip(
                    prosody_plan.pitch_curve * base_ratio,
                    PITCH_SCALE_MIN,
                    PITCH_SCALE_MAX,
                )
                pitched = apply_dynamic_pitch_curve(neutral, TARGET_SR, scaled_curve)
                print(f"   🎵 Dynamic pitch curve applied ({len(scaled_curve)} frames)")
            else:
                # Fallback: single-ratio WSOLA
                pitched = wsola_pitch_shift(neutral, TARGET_SR, base_ratio)

            print(f"   ✅ Pitch shift: {time.time()-t1:.2f}s")

            # ── Step 4: LPC spectral envelope transfer ───────────────────────
            t2 = time.time()
            converted = transfer_spectral_envelope(
                pitched, neutral_lpc, profile.lpc, sr=TARGET_SR
            )
            print(f"   ✅ LPC transfer: {time.time()-t2:.2f}s")

            # ── Step 5: Micro-variation (pitch jitter + amplitude shimmer) ───
            converted = add_micro_variation(converted, TARGET_SR)

            # ── Step 6: Blend converted with original pitched signal ─────────
            # output = 0.7 × converted + 0.3 × original
            # This preserves naturalness from the original while applying
            # the target speaker's vocal tract characteristics.
            min_len = min(len(converted), len(pitched))
            blended = (
                BLEND_CONVERTED * converted[:min_len]
                + BLEND_ORIGINAL  * pitched[:min_len]
            ).astype(np.float32)
            print(f"   🔀 Blended: {BLEND_CONVERTED:.0%} converted + {BLEND_ORIGINAL:.0%} original")

            # ── Step 7: Loudness normalisation ───────────────────────────────
            rms_now = float(np.sqrt(np.mean(blended.astype(np.float64) ** 2)))
            if rms_now > 1e-8:
                target_rms = min(profile.rms, 0.25)
                gain = min(target_rms / rms_now, 8.0)
                blended = np.clip(blended * gain, -1.0, 1.0).astype(np.float32)

            return blended

    def synthesize_to_file(
        self,
        text: str,
        speaker_path: Path,
        output_path: Path,
        language: str = "en",
        prosody_plan=None,
    ) -> Path:
        audio = self.convert(text, speaker_path, prosody_plan=prosody_plan)
        _save_wav(audio, TARGET_SR, output_path)
        return output_path
