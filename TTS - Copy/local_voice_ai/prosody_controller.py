"""
SAMIIS — Prosody Intelligence Controller
==========================================
Generates a structured prosody plan for the voice conversion pipeline.
Prosody is driven by TWO signals:

  1. Sentence type  — question / feedback / greeting / default
  2. User state     — CONFIDENT / NERVOUS / UNCLEAR / IRRELEVANT

This dual-signal design is the research novelty: the AI interviewer's
voice adapts not just to what it is saying, but to how the candidate
is feeling.  A nervous candidate hears a slower, lower-variance delivery;
a confident candidate hears a faster, more expressive one.

Prosody matrix (sentence_type × user_state)
────────────────────────────────────────────
                  CONFIDENT   NERVOUS    UNCLEAR    IRRELEVANT
  question        1.00/0.95   0.95/0.88  0.97/0.90  0.98/0.92
  feedback        1.05/1.05   1.00/0.92  1.00/0.95  1.00/0.95
  greeting        1.02/1.00   0.98/0.90  1.00/0.95  1.00/0.95
  default         0.98/1.00   0.93/0.88  0.95/0.90  0.96/0.92
  (pitch_scale / speed)

Pitch curve shapes per user state
───────────────────────────────────
  CONFIDENT  — full expressive contour (sentence-type shape, full amplitude)
  NERVOUS    — compressed contour (reduced amplitude ×0.5, slower decay)
  UNCLEAR    — flat contour (minimal variation, clear and measured)
  IRRELEVANT — slight downward drift (redirecting, authoritative)

Humanization additions (v4)
────────────────────────────
  apply_pitch_contour()  — phrase-aware rising/falling pitch (±5 % max)
  add_pitch_jitter()     — micro-variation noise (std ≤ 0.5 Hz equivalent)

Returned ProsodyPlan
─────────────────────
{
    "sentence_type": str,
    "user_state":    str,
    "pitch_scale":   float,
    "pitch_curve":   np.ndarray,
    "speed":         float,
    "pauses":        list[float],
}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
from scipy.ndimage import gaussian_filter1d

# ── Humanization constants ────────────────────────────────────────────────────
# All values are deliberately conservative to protect intelligibility.

# apply_pitch_contour: max deviation from 1.0 (±5 %)
_CONTOUR_MAX_RISE = 0.05   # questions rise by up to +5 %
_CONTOUR_MAX_FALL = 0.03   # statements fall by up to −3 %

# add_pitch_jitter: Gaussian noise std as a fraction of the curve value
# At a typical pitch_scale of 1.0 this is ≈ 0.003 — well below audible
# distortion threshold.  Equivalent to < 0.5 Hz jitter on a 150 Hz F0.
_JITTER_STD = 0.003


# ── Sentence-type patterns ────────────────────────────────────────────────────

_QUESTION_RE = re.compile(
    r'\?$'
    r'|^(can you|could you|would you|what|how|why|when|where|who'
    r'|tell me|describe|explain|give me|walk me|have you|do you'
    r'|did you|are you|is there|in your)',
    re.I,
)
_FEEDBACK_RE = re.compile(
    r'^(great|good|nice|excellent|interesting|thank|thanks|i see'
    r'|understood|got it|sure|no worries|perfect|wonderful|alright'
    r'|okay|noted|absolutely)',
    re.I,
)
_GREETING_RE = re.compile(
    r'^(hello|hi |welcome|thank you for joining|that concludes'
    r'|the interview is|good morning|good afternoon|good evening)',
    re.I,
)


def classify_sentence(text: str) -> str:
    """Return one of: 'question', 'feedback', 'greeting', 'default'."""
    t = text.strip()
    if _GREETING_RE.search(t):
        return "greeting"
    if _FEEDBACK_RE.search(t):
        return "feedback"
    if _QUESTION_RE.search(t):
        return "question"
    return "default"


# ── Pause extraction ──────────────────────────────────────────────────────────

def _extract_pauses(text: str, speed: float) -> List[float]:
    """
    Estimate pause positions (in seconds from utterance start) based on
    punctuation.  Durations are scaled by the inverse of speed so faster
    speech still has proportionally shorter pauses.

    Returns a list of (approximate) pause durations in seconds.
    """
    pauses: List[float] = []
    # Rough character-to-second mapping at normal speed (~14 chars/sec)
    chars_per_sec = 14.0 * speed
    pos = 0.0

    for char in text:
        pos += 1.0 / chars_per_sec
        if char in {',', ';'}:
            pauses.append(round(pos, 3))   # short pause
        elif char in {'.', '!', '?'}:
            pauses.append(round(pos, 3))   # sentence boundary pause

    return pauses


# ── Pitch curve generators ────────────────────────────────────────────────────

def _make_pitch_curve(
    n_frames: int,
    sentence_type: str,
    base_scale: float,
    user_state: str = "CONFIDENT",
) -> np.ndarray:
    """
    Generate a smooth per-frame pitch multiplier array of length n_frames.

    Curve shapes per sentence type:
    • question  — flat then rising in last 25 %
    • feedback  — starts slightly high, decays to base
    • greeting  — gentle arc (rise → peak at 40 % → fall)
    • default   — mild downward drift

    User state modulates the amplitude of the contour:
    • CONFIDENT  — full amplitude (×1.0)
    • NERVOUS    — compressed (×0.5) — flatter, less expressive
    • UNCLEAR    — minimal (×0.2) — nearly flat, clear and measured
    • IRRELEVANT — slight downward override (authoritative redirect)
    """
    t = np.linspace(0.0, 1.0, n_frames)
    curve = np.ones(n_frames, dtype=np.float64)

    # Amplitude modulation by user state
    state_amp = {
        "CONFIDENT":  1.0,
        "NERVOUS":    0.5,
        "UNCLEAR":    0.2,
        "IRRELEVANT": 0.3,
    }.get(user_state, 1.0)

    if user_state == "IRRELEVANT":
        # Override: gentle downward drift regardless of sentence type
        curve = 1.0 - 0.04 * t * state_amp
    elif sentence_type == "question":
        rise_start = 0.75
        mask = t >= rise_start
        curve[mask] = 1.0 + 0.08 * state_amp * (
            (t[mask] - rise_start) / (1.0 - rise_start)
        )
    elif sentence_type == "feedback":
        curve = 1.0 + 0.05 * state_amp * np.exp(-4.0 * t)
    elif sentence_type == "greeting":
        curve = 1.0 + 0.06 * state_amp * np.sin(np.pi * t / 0.8) * (t <= 0.8)
    else:  # default / declarative
        curve = 1.0 - 0.03 * state_amp * t

    # Scale to global pitch_scale
    curve *= base_scale

    # Gaussian smooth (σ = 5 % of frames)
    sigma = max(1.0, 0.05 * n_frames)
    curve = gaussian_filter1d(curve, sigma=sigma)

    # Hard-clip to safe range
    curve = np.clip(curve, 0.85, 1.20)

    return curve.astype(np.float32)


# ── Humanization helpers (v4) ─────────────────────────────────────────────────

def apply_pitch_contour(
    curve: np.ndarray,
    is_question: bool,
) -> np.ndarray:
    """
    Apply a phrase-aware pitch contour on top of an existing pitch curve.

    Questions  → slight rising pitch in the final 20 % of frames (+5 % max).
    Statements → slight falling pitch across the whole curve (−3 % max).

    The modification is additive and clamped to [0.85, 1.20] so it can
    never push the curve outside the safe WSOLA range.

    Parameters
    ----------
    curve       : Existing per-frame pitch multiplier array (float32).
    is_question : True → rising tail; False → falling slope.

    Returns
    -------
    Modified float32 array of the same length.
    """
    print("[HUMANIZE] Applying pitch contour")
    n = len(curve)
    if n < 4:
        return curve

    result = curve.astype(np.float64).copy()
    t = np.linspace(0.0, 1.0, n)

    if is_question:
        # Rising tail: only the last 20 % of frames get the rise
        rise_start = 0.80
        mask = t >= rise_start
        # Linear ramp from 0 → _CONTOUR_MAX_RISE over the tail
        ramp = (t - rise_start) / (1.0 - rise_start)
        result[mask] += _CONTOUR_MAX_RISE * ramp[mask]
    else:
        # Gentle falling slope across the whole utterance
        result -= _CONTOUR_MAX_FALL * t

    # Smooth the modification so there are no discontinuities
    sigma = max(1.0, 0.04 * n)
    result = gaussian_filter1d(result, sigma=sigma)

    # Hard-clip to safe WSOLA range
    result = np.clip(result, 0.85, 1.20)
    return result.astype(np.float32)


def add_pitch_jitter(
    curve: np.ndarray,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """
    Add very small frame-to-frame pitch jitter to break up robotic monotone.

    The noise std is _JITTER_STD (0.003) relative to the curve value, which
    at a typical pitch_scale of 1.0 is equivalent to < 0.5 Hz jitter on a
    150 Hz fundamental — below the threshold for audible distortion.

    The noise is low-pass filtered (σ = 3 frames ≈ 30 ms) so it sounds like
    natural biological variation rather than digital noise.

    Parameters
    ----------
    curve : Per-frame pitch multiplier array (float32).
    rng   : Optional numpy Generator for reproducibility.

    Returns
    -------
    Jittered float32 array of the same length.
    """
    print("[HUMANIZE] Adding pitch jitter")
    if rng is None:
        rng = np.random.default_rng()

    n = len(curve)
    if n < 4:
        return curve

    # Generate noise proportional to the local curve value
    noise = rng.normal(0.0, _JITTER_STD, n) * curve.astype(np.float64)

    # Low-pass smooth so variation is gradual (σ = 3 frames)
    noise = gaussian_filter1d(noise, sigma=3.0)

    result = curve.astype(np.float64) + noise
    result = np.clip(result, 0.85, 1.20)
    return result.astype(np.float32)

@dataclass
class ProsodyPlan:
    sentence_type: str
    user_state: str
    pitch_scale: float
    pitch_curve: np.ndarray
    speed: float
    pauses: List[float]

    def __repr__(self) -> str:
        return (
            f"ProsodyPlan(type={self.sentence_type!r}, "
            f"state={self.user_state!r}, "
            f"pitch_scale={self.pitch_scale:.3f}, "
            f"speed={self.speed:.3f}, "
            f"pauses={len(self.pauses)} marks, "
            f"curve_len={len(self.pitch_curve)})"
        )


# ── Prosody matrix: (sentence_type, user_state) → (pitch_scale, speed) ───────
# Rows: sentence type.  Columns: user state.
# Format: (pitch_scale, speed)

_PROSODY_MATRIX = {
    #                  CONFIDENT      NERVOUS        UNCLEAR        IRRELEVANT
    "question": {
        "CONFIDENT":  (1.00, 0.95),
        "NERVOUS":    (0.95, 0.88),
        "UNCLEAR":    (0.97, 0.90),
        "IRRELEVANT": (0.98, 0.92),
        "DEFAULT":    (1.00, 0.95),
    },
    "feedback": {
        "CONFIDENT":  (1.05, 1.05),
        "NERVOUS":    (1.00, 0.92),
        "UNCLEAR":    (1.00, 0.95),
        "IRRELEVANT": (1.00, 0.95),
        "DEFAULT":    (1.05, 1.05),
    },
    "greeting": {
        "CONFIDENT":  (1.02, 1.00),
        "NERVOUS":    (0.98, 0.90),
        "UNCLEAR":    (1.00, 0.95),
        "IRRELEVANT": (1.00, 0.95),
        "DEFAULT":    (1.02, 1.00),
    },
    "default": {
        "CONFIDENT":  (0.98, 1.00),
        "NERVOUS":    (0.93, 0.88),
        "UNCLEAR":    (0.95, 0.90),
        "IRRELEVANT": (0.96, 0.92),
        "DEFAULT":    (0.98, 1.00),
    },
}

# Frames used for the pitch curve
_CURVE_FRAMES = 100


def generate_prosody(
    text: str,
    n_frames: int = _CURVE_FRAMES,
    user_state: Optional[str] = None,
) -> ProsodyPlan:
    """
    Classify *text* and return a ProsodyPlan modulated by *user_state*.

    Parameters
    ----------
    text       : The sentence to be spoken.
    n_frames   : Number of frames for the pitch curve (default 100).
    user_state : One of CONFIDENT / NERVOUS / UNCLEAR / IRRELEVANT.
                 If None, defaults to CONFIDENT behaviour.

    Returns
    -------
    ProsodyPlan with pitch_scale, pitch_curve, speed, pauses.
    """
    sentence_type = classify_sentence(text)
    state_key = user_state if user_state in _PROSODY_MATRIX[sentence_type] else "DEFAULT"

    pitch_scale, speed = _PROSODY_MATRIX[sentence_type][state_key]

    pitch_curve = _make_pitch_curve(n_frames, sentence_type, pitch_scale, user_state or "CONFIDENT")

    # ── v4 humanization: contour + jitter ────────────────────────────────────
    is_q = (sentence_type == "question")
    pitch_curve = apply_pitch_contour(pitch_curve, is_question=is_q)
    pitch_curve = add_pitch_jitter(pitch_curve)
    # ─────────────────────────────────────────────────────────────────────────

    pauses = _extract_pauses(text, speed)

    plan = ProsodyPlan(
        sentence_type=sentence_type,
        user_state=user_state or "CONFIDENT",
        pitch_scale=pitch_scale,
        pitch_curve=pitch_curve,
        speed=speed,
        pauses=pauses,
    )

    print(
        f"[SAMIIS][Prosody] type={sentence_type!r}  state={state_key!r}  "
        f"pitch_scale={pitch_scale:.2f}  speed={speed:.2f}  pauses={len(pauses)}"
    )
    return plan
