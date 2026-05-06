"""
MAIIS — Reliability Scoring Engine
=====================================
Computes a normalised reliability score (0–1) and detects the UNCERTAIN
state for borderline responses.

Formula
────────
  reliability = w1*confidence + w2*(1-hesitation) + w3*similarity
              + w4*energy_var_norm + w5*pitch_var_norm

UNCERTAIN state
────────────────
  IF confidence ∈ [0.40, 0.60] AND similarity ∈ [0.30, 0.50]
  → state = UNCERTAIN (borderline — system asks a follow-up clarification)

Grades: POOR < 0.30 | FAIR 0.30–0.50 | GOOD 0.50–0.70 | EXCELLENT ≥ 0.70
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

import numpy as np


GRADE_POOR = 0.30
GRADE_FAIR = 0.50
GRADE_GOOD = 0.70

# UNCERTAIN detection window
UNCERTAIN_CONF_LOW  = 0.40
UNCERTAIN_CONF_HIGH = 0.60
UNCERTAIN_SIM_LOW   = 0.30
UNCERTAIN_SIM_HIGH  = 0.50

_ENERGY_VAR_REF = 0.005
_PITCH_VAR_REF  = 40.0


def _grade(score: float) -> str:
    if score < GRADE_POOR: return "POOR"
    if score < GRADE_FAIR: return "FAIR"
    if score < GRADE_GOOD: return "GOOD"
    return "EXCELLENT"


@dataclass
class ReliabilityScore:
    score: float
    grade: str
    uncertain: bool = False
    breakdown: Dict[str, float] = field(default_factory=dict)

    def __repr__(self) -> str:
        u = "  UNCERTAIN" if self.uncertain else ""
        return f"ReliabilityScore(score={self.score:.4f}, grade={self.grade!r}{u})"


class ReliabilityEngine:
    """
    Computes reliability score and detects UNCERTAIN borderline responses.

    Weights are configurable for ablation studies (zero out a component
    to measure its contribution to overall accuracy).
    """

    DEFAULT_WEIGHTS = {
        "confidence": 0.35,
        "fluency":    0.20,
        "relevance":  0.25,
        "energy":     0.10,
        "pitch":      0.10,
    }

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        w = dict(self.DEFAULT_WEIGHTS)
        if weights:
            w.update(weights)
        total = sum(w.values())
        self._w = {k: v / total for k, v in w.items()} if total > 0 else dict(self.DEFAULT_WEIGHTS)
        print(
            f"[MAIIS][Reliability] Weights: "
            + "  ".join(f"{k}={v:.2f}" for k, v in self._w.items())
        )

    def compute(
        self,
        confidence: float,
        hesitation: float,
        semantic_similarity: float,
        energy_var: float,
        pitch_var: float,
    ) -> ReliabilityScore:
        """
        Compute reliability score and check for UNCERTAIN state.

        UNCERTAIN is flagged when both confidence and similarity are in
        their respective borderline ranges — the system cannot confidently
        classify the response and should ask a follow-up clarification.
        """
        conf_n   = float(np.clip(confidence, 0.0, 1.0))
        fluency  = float(np.clip(1.0 - hesitation, 0.0, 1.0))
        rel_n    = float(np.clip(semantic_similarity, 0.0, 1.0))
        energy_n = float(np.clip(energy_var / _ENERGY_VAR_REF, 0.0, 1.0))
        pitch_n  = float(np.clip(pitch_var  / _PITCH_VAR_REF,  0.0, 1.0))

        conf_c   = self._w["confidence"] * conf_n
        fluency_c = self._w["fluency"]   * fluency
        rel_c    = self._w["relevance"]  * rel_n
        energy_c = self._w["energy"]     * energy_n
        pitch_c  = self._w["pitch"]      * pitch_n

        total = round(float(np.clip(conf_c + fluency_c + rel_c + energy_c + pitch_c, 0.0, 1.0)), 4)

        # UNCERTAIN detection
        uncertain = (
            UNCERTAIN_CONF_LOW <= confidence <= UNCERTAIN_CONF_HIGH
            and UNCERTAIN_SIM_LOW <= semantic_similarity <= UNCERTAIN_SIM_HIGH
        )

        breakdown = {
            "confidence_contrib": round(conf_c,    4),
            "fluency_contrib":    round(fluency_c, 4),
            "relevance_contrib":  round(rel_c,     4),
            "energy_contrib":     round(energy_c,  4),
            "pitch_contrib":      round(pitch_c,   4),
        }

        result = ReliabilityScore(score=total, grade=_grade(total), uncertain=uncertain, breakdown=breakdown)

        print(
            f"[MAIIS][Reliability] score={total:.4f}  grade={result.grade!r}  "
            f"uncertain={uncertain}  "
            + "  ".join(f"{k}={v:.4f}" for k, v in breakdown.items())
        )
        return result
