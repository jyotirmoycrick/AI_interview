"""
MAIIS — User State Model
=========================
Fuses acoustic features (from STT engine) with semantic relevance (from
Semantic Engine) to classify the candidate's current cognitive/emotional
state.

Two operating modes
────────────────────
  trained  — Uses a pre-trained scikit-learn model loaded from disk
             (``models/user_state_model.pkl`` by default).  Trained by
             ``train_model.py`` on the MAIIS dataset.

  rules    — Fully deterministic rule-based fallback.  Active when no
             trained model is available or when ``use_trained=False``.

States
───────
  CONFIDENT  — high acoustic confidence, relevant answer, fluent delivery
  NERVOUS    — high hesitation or low pitch/energy variance
  UNCLEAR    — low ASR confidence (speech was unintelligible)
  IRRELEVANT — answer is semantically off-topic

Rule-based decision rules (priority order)
───────────────────────────────────────────
  1. IF confidence < 0.45                    → UNCLEAR
  2. IF hesitation > 0.35
        OR energy_var < ENERGY_VAR_LOW
        OR pitch_var  < PITCH_VAR_LOW        → NERVOUS
  3. IF similarity < 0.15                    → IRRELEVANT
  4. ELSE                                    → CONFIDENT
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

import numpy as np


# ── State labels ──────────────────────────────────────────────────────────────

class UserState:
    CONFIDENT  = "CONFIDENT"
    NERVOUS    = "NERVOUS"
    UNCLEAR    = "UNCLEAR"
    IRRELEVANT = "IRRELEVANT"


# ── Classification thresholds ─────────────────────────────────────────────────

CONF_UNCLEAR_THRESHOLD       = 0.45
SIM_IRRELEVANT_THRESHOLD     = 0.10
HESITATION_NERVOUS_THRESHOLD = 0.35
ENERGY_VAR_LOW               = 0.0005
PITCH_VAR_LOW                = 15.0

_WEIGHTS = {
    "acoustic_confidence": 0.30,
    "fluency":             0.20,
    "energy_var_norm":     0.15,
    "pitch_var_norm":      0.15,
    "semantic_similarity": 0.20,
}

_ENERGY_VAR_REF = 0.005
_PITCH_VAR_REF  = 40.0

_MODEL_FEATURE_ORDER = [
    "confidence", "speech_rate", "hesitation",
    "energy_var", "pitch_var", "similarity",
]

_DEFAULT_MODEL_PATH = Path("models/user_state_model.pkl")


# ── Result dataclass ──────────────────────────────────────────────────────────

@dataclass
class UserStateResult:
    state: str
    confidence_score: float
    features: Dict[str, float] = field(default_factory=dict)

    def __repr__(self) -> str:
        return (
            f"UserStateResult(state={self.state!r}, "
            f"confidence_score={self.confidence_score:.3f})"
        )


# ── Model ─────────────────────────────────────────────────────────────────────

class UserStateModel:
    """
    Multimodal user state classifier — trained model or rule-based fallback.

    Parameters
    ----------
    model_path  : Explicit path to a ``.pkl`` model file.
    use_trained : False → force rule-based mode.
    """

    def __init__(
        self,
        model_path: Optional[Path] = None,
        use_trained: bool = True,
    ) -> None:
        self._trained_model = None
        self._use_trained = use_trained

        if use_trained:
            candidates = []
            if model_path is not None:
                candidates.append(Path(model_path))
            candidates.append(_DEFAULT_MODEL_PATH)

            for path in candidates:
                if path.exists():
                    try:
                        import joblib
                        self._trained_model = joblib.load(path)
                        print(f"[MAIIS][UserState] Loaded trained model from {path}")
                        break
                    except Exception as exc:
                        print(f"[MAIIS][UserState] Failed to load {path}: {exc}")

        if self._trained_model is None:
            print("[MAIIS][UserState] No trained model — using rule-based classification.")

    @property
    def mode(self) -> str:
        return "trained" if (self._use_trained and self._trained_model is not None) else "rules"

    def classify_with_model(self, features_dict: Dict[str, float]) -> UserStateResult:
        """Classify using the loaded scikit-learn model."""
        if self._trained_model is None:
            raise RuntimeError("No trained model loaded.")

        feature_vector = np.array(
            [features_dict[col] for col in _MODEL_FEATURE_ORDER],
            dtype=np.float64,
        ).reshape(1, -1)

        state: str = str(self._trained_model.predict(feature_vector)[0])

        # Composite score (same formula as rule-based)
        ac  = features_dict["confidence"]
        hes = features_dict["hesitation"]
        ev  = features_dict["energy_var"]
        pv  = features_dict["pitch_var"]
        sim = features_dict["similarity"]

        energy_norm = float(np.clip(ev / _ENERGY_VAR_REF, 0.0, 1.0))
        pitch_norm  = float(np.clip(pv / _PITCH_VAR_REF,  0.0, 1.0))
        fluency     = float(np.clip(1.0 - hes, 0.0, 1.0))

        composite = (
            _WEIGHTS["acoustic_confidence"] * float(np.clip(ac, 0, 1))
            + _WEIGHTS["fluency"]           * fluency
            + _WEIGHTS["energy_var_norm"]   * energy_norm
            + _WEIGHTS["pitch_var_norm"]    * pitch_norm
            + _WEIGHTS["semantic_similarity"] * float(np.clip(sim, 0, 1))
        )
        composite = round(float(np.clip(composite, 0.0, 1.0)), 4)

        return UserStateResult(
            state=state,
            confidence_score=composite,
            features={k: features_dict[k] for k in _MODEL_FEATURE_ORDER},
        )

    def classify(
        self,
        acoustic_confidence: float,
        speech_rate: float,
        hesitation: float,
        energy_var: float,
        pitch_var: float,
        semantic_similarity: float,
    ) -> UserStateResult:
        """Classify state — dispatches to trained model or rule-based logic."""

        # ── Trained model path ────────────────────────────────────────────────
        if self._use_trained and self._trained_model is not None:
            fd: Dict[str, float] = {
                "confidence":  acoustic_confidence,
                "speech_rate": speech_rate,
                "hesitation":  hesitation,
                "energy_var":  energy_var,
                "pitch_var":   pitch_var,
                "similarity":  semantic_similarity,
            }
            result = self.classify_with_model(fd)
            print(
                f"[MAIIS][UserState] mode=trained  state={result.state!r}  "
                f"composite={result.confidence_score:.4f}  "
                f"conf={acoustic_confidence:.3f}  hesit={hesitation:.3f}  "
                f"sim={semantic_similarity:.3f}"
            )
            return result

        # ── Rule-based path (baseline — kept 100% intact) ─────────────────────
        if acoustic_confidence < CONF_UNCLEAR_THRESHOLD:
            state = UserState.UNCLEAR
        elif (
            hesitation > HESITATION_NERVOUS_THRESHOLD
            or energy_var < ENERGY_VAR_LOW
            or pitch_var  < PITCH_VAR_LOW
        ):
            state = UserState.NERVOUS
        elif semantic_similarity < SIM_IRRELEVANT_THRESHOLD:
            state = UserState.IRRELEVANT
        else:
            state = UserState.CONFIDENT

        energy_norm = float(np.clip(energy_var / _ENERGY_VAR_REF, 0.0, 1.0))
        pitch_norm  = float(np.clip(pitch_var  / _PITCH_VAR_REF,  0.0, 1.0))
        fluency     = float(np.clip(1.0 - hesitation, 0.0, 1.0))

        composite = (
            _WEIGHTS["acoustic_confidence"] * float(np.clip(acoustic_confidence, 0, 1))
            + _WEIGHTS["fluency"]           * fluency
            + _WEIGHTS["energy_var_norm"]   * energy_norm
            + _WEIGHTS["pitch_var_norm"]    * pitch_norm
            + _WEIGHTS["semantic_similarity"] * float(np.clip(semantic_similarity, 0, 1))
        )
        composite = round(float(np.clip(composite, 0.0, 1.0)), 4)

        features = {
            "acoustic_confidence": round(acoustic_confidence, 4),
            "speech_rate":         round(speech_rate, 4),
            "hesitation":          round(hesitation, 4),
            "energy_var":          round(energy_var, 6),
            "pitch_var":           round(pitch_var, 3),
            "semantic_similarity": round(semantic_similarity, 4),
        }

        result = UserStateResult(state=state, confidence_score=composite, features=features)

        print(
            f"[MAIIS][UserState] mode=rules  state={state!r}  "
            f"composite={composite:.4f}  conf={acoustic_confidence:.3f}  "
            f"hesit={hesitation:.3f}  sim={semantic_similarity:.3f}  "
            f"energy_var={energy_var:.5f}  pitch_var={pitch_var:.1f}Hz"
        )
        return result
