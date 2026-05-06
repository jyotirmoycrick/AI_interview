"""
SAMIIS — Conversation Memory Engine
=====================================
Tracks the full history of the interview session to enable:

  1. Topic coverage tracking — ensures all question topics are visited
     and avoids repeating questions the candidate already answered well.
  2. Repeated mistake detection — identifies patterns (e.g. consistently
     UNCLEAR or IRRELEVANT answers) and escalates difficulty or support.
  3. Difficulty progression — increases question difficulty over time
     when the candidate is performing well (CONFIDENT state streak).

Data model
───────────
Each interaction is stored as a MemoryEntry:
  {
      "turn":              int,
      "question":          str,
      "answer":            str,
      "user_state":        str,
      "reliability_score": float,
      "semantic_sim":      float,
      "topic":             str,
  }

The engine exposes:
  add_entry()          — record a completed turn
  should_repeat()      — True if the last N turns were UNCLEAR
  should_increase_difficulty() — True if last N turns were CONFIDENT
  get_topic_coverage() — dict of topic → answered (bool)
  get_next_question()  — select next question avoiding already-covered topics
  get_summary()        — full session statistics for research logging
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ── Configuration ─────────────────────────────────────────────────────────────

REPEAT_STREAK_THRESHOLD     = 2   # N consecutive UNCLEAR → flag for repeat
CONFIDENT_STREAK_THRESHOLD  = 3   # N consecutive CONFIDENT → increase difficulty
IRRELEVANT_STREAK_THRESHOLD = 2   # N consecutive IRRELEVANT → redirect


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class MemoryEntry:
    turn: int
    question: str
    answer: str
    user_state: str
    reliability_score: float
    semantic_sim: float
    topic: str = "general"


# ── Engine ────────────────────────────────────────────────────────────────────

class MemoryEngine:
    """
    Session-scoped conversation memory for SAMIIS.

    Maintains a chronological log of all turns and exposes query methods
    that the AdaptiveInterviewController uses to make informed decisions.
    """

    def __init__(self, question_bank: List[str], topics: Optional[List[str]] = None):
        """
        Parameters
        ----------
        question_bank : Ordered list of interview questions.
        topics        : Optional topic label per question (same length as
                        question_bank).  If None, all topics are 'general'.
        """
        self._question_bank: List[str] = list(question_bank)
        self._topics: List[str] = (
            list(topics) if topics and len(topics) == len(question_bank)
            else ["general"] * len(question_bank)
        )
        self._history: List[MemoryEntry] = []
        self._asked_indices: set[int] = set()
        self._turn: int = 0

        # Build topic coverage map
        self._topic_coverage: Dict[str, bool] = {
            t: False for t in self._topics
        }

        print(
            f"[SAMIIS][Memory] Initialised: "
            f"{len(self._question_bank)} questions, "
            f"{len(set(self._topics))} topics"
        )

    # ── Write ─────────────────────────────────────────────────────────────────

    def add_entry(
        self,
        question: str,
        answer: str,
        user_state: str,
        reliability_score: float,
        semantic_sim: float,
        question_index: Optional[int] = None,
    ) -> None:
        """
        Record a completed interaction turn.

        Parameters
        ----------
        question        : The question that was asked.
        answer          : The candidate's transcribed answer.
        user_state      : Classified state (CONFIDENT/NERVOUS/UNCLEAR/IRRELEVANT).
        reliability_score : Composite reliability score 0–1.
        semantic_sim    : Semantic similarity of the answer 0–1.
        question_index  : Index in question_bank (for topic tracking).
        """
        topic = "general"
        if question_index is not None and 0 <= question_index < len(self._topics):
            topic = self._topics[question_index]
            self._asked_indices.add(question_index)
            # Mark topic as covered if answer was relevant
            if user_state in ("CONFIDENT",) or semantic_sim >= 0.30:
                self._topic_coverage[topic] = True

        entry = MemoryEntry(
            turn=self._turn,
            question=question,
            answer=answer,
            user_state=user_state,
            reliability_score=reliability_score,
            semantic_sim=semantic_sim,
            topic=topic,
        )
        self._history.append(entry)
        self._turn += 1

        print(
            f"[SAMIIS][Memory] Turn {self._turn} recorded: "
            f"state={user_state!r}  rel={reliability_score:.3f}  "
            f"topic={topic!r}"
        )

    # ── Query ─────────────────────────────────────────────────────────────────

    def should_repeat(self) -> bool:
        """
        Return True if the last REPEAT_STREAK_THRESHOLD turns were UNCLEAR.
        Signals the controller to ask the candidate to repeat or rephrase.
        """
        if len(self._history) < REPEAT_STREAK_THRESHOLD:
            return False
        recent = self._history[-REPEAT_STREAK_THRESHOLD:]
        return all(e.user_state == "UNCLEAR" for e in recent)

    def should_increase_difficulty(self) -> bool:
        """
        Return True if the last CONFIDENT_STREAK_THRESHOLD turns were CONFIDENT.
        Signals the controller to advance to harder questions.
        """
        if len(self._history) < CONFIDENT_STREAK_THRESHOLD:
            return False
        recent = self._history[-CONFIDENT_STREAK_THRESHOLD:]
        return all(e.user_state == "CONFIDENT" for e in recent)

    def should_redirect(self) -> bool:
        """
        Return True if the last IRRELEVANT_STREAK_THRESHOLD turns were IRRELEVANT.
        Signals the controller to explicitly redirect the candidate.
        """
        if len(self._history) < IRRELEVANT_STREAK_THRESHOLD:
            return False
        recent = self._history[-IRRELEVANT_STREAK_THRESHOLD:]
        return all(e.user_state == "IRRELEVANT" for e in recent)

    def get_next_question_index(self, current_index: int) -> int:
        """
        Return the index of the next question to ask.

        Priority:
          1. Skip questions whose topic is already well-covered.
          2. Prefer questions not yet asked.
          3. Fall back to sequential order.
        """
        n = len(self._question_bank)
        if n == 0:
            return 0

        # Try to find an unasked question on an uncovered topic
        for i in range(current_index + 1, n):
            if i not in self._asked_indices:
                topic = self._topics[i]
                if not self._topic_coverage.get(topic, False):
                    return i

        # Fall back: any unasked question
        for i in range(current_index + 1, n):
            if i not in self._asked_indices:
                return i

        # All asked — wrap to next sequential
        return min(current_index + 1, n - 1)

    def get_topic_coverage(self) -> Dict[str, bool]:
        """Return a dict of topic → covered (bool)."""
        return dict(self._topic_coverage)

    def get_consecutive_state(self, state: str) -> int:
        """Return the length of the current trailing streak of *state*."""
        count = 0
        for entry in reversed(self._history):
            if entry.user_state == state:
                count += 1
            else:
                break
        return count

    def get_average_reliability(self) -> float:
        """Return the mean reliability score across all turns so far."""
        if not self._history:
            return 0.0
        return round(sum(e.reliability_score for e in self._history) / len(self._history), 4)

    def get_summary(self) -> Dict:
        """Return a full session summary dict for research logging."""
        state_counts: Dict[str, int] = {}
        for e in self._history:
            state_counts[e.user_state] = state_counts.get(e.user_state, 0) + 1

        return {
            "total_turns":        self._turn,
            "avg_reliability":    self.get_average_reliability(),
            "state_distribution": state_counts,
            "topic_coverage":     self.get_topic_coverage(),
            "questions_asked":    len(self._asked_indices),
        }

    @property
    def history(self) -> List[MemoryEntry]:
        """Read-only access to the full history."""
        return list(self._history)
