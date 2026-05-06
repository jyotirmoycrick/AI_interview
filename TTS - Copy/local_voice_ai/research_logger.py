"""
SAMIIS — Research Logger
=========================
Structured logging system for research evaluation.

Every interaction is logged as a row in a CSV file with all signals,
decisions, and scores.  The CSV is designed to be loaded directly into
pandas / R for statistical analysis.

CSV schema
───────────
  session_id, turn, timestamp,
  question, answer,
  confidence, speech_rate, hesitation, energy_var, pitch_var,
  semantic_similarity, relevance_label,
  user_state, composite_score,
  reliability_score, reliability_grade,
  system_action, tts_speed,
  needs_repeat

All numeric fields are stored with 4 decimal places for reproducibility.

Usage
──────
    logger = ResearchLogger(output_dir=Path("data/logs"))
    logger.log(
        question="Tell me about yourself.",
        answer="I have five years of experience...",
        confidence=0.82,
        speech_rate=2.1,
        hesitation=0.12,
        energy_var=0.0031,
        pitch_var=22.4,
        semantic_similarity=0.71,
        relevance_label="HIGH",
        user_state="CONFIDENT",
        composite_score=0.78,
        reliability_score=0.81,
        reliability_grade="EXCELLENT",
        system_action="deeper_question",
        tts_speed=1.0,
        needs_repeat=False,
    )
    logger.save()   # flush to CSV
"""
from __future__ import annotations

import csv
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Optional


# ── CSV field order ───────────────────────────────────────────────────────────

_FIELDS = [
    "session_id", "turn", "timestamp",
    "question", "answer",
    "confidence", "speech_rate", "hesitation", "energy_var", "pitch_var",
    "semantic_similarity", "relevance_label",
    "user_state", "composite_score",
    "reliability_score", "reliability_grade",
    "system_action", "tts_speed",
    "needs_repeat",
]


# ── Log entry ─────────────────────────────────────────────────────────────────

@dataclass
class LogEntry:
    session_id: str
    turn: int
    timestamp: float
    question: str
    answer: str
    confidence: float
    speech_rate: float
    hesitation: float
    energy_var: float
    pitch_var: float
    semantic_similarity: float
    relevance_label: str
    user_state: str
    composite_score: float
    reliability_score: float
    reliability_grade: str
    system_action: str
    tts_speed: float
    needs_repeat: bool


# ── Logger ────────────────────────────────────────────────────────────────────

class ResearchLogger:
    """
    Append-only structured logger for SAMIIS research evaluation.

    Each session gets a unique UUID.  Entries are buffered in memory and
    flushed to CSV on save() or when the buffer reaches AUTO_FLUSH_SIZE.
    """

    AUTO_FLUSH_SIZE = 10   # Flush after this many entries

    def __init__(self, output_dir: Path, session_id: Optional[str] = None):
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self._session_id = session_id or str(uuid.uuid4())[:8]
        self._turn = 0
        self._buffer: List[LogEntry] = []

        # CSV path: one file per session
        self._csv_path = (
            self._output_dir
            / f"samiis_session_{self._session_id}_{int(time.time())}.csv"
        )

        # Write header immediately so the file exists even if no entries are logged
        with self._csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=_FIELDS)
            writer.writeheader()

        print(
            f"[MAIIS][Logger] Session {self._session_id!r} -> "
            f"{self._csv_path.name}"
        )

    # ── Write ─────────────────────────────────────────────────────────────────

    def log(
        self,
        question: str,
        answer: str,
        confidence: float,
        speech_rate: float,
        hesitation: float,
        energy_var: float,
        pitch_var: float,
        semantic_similarity: float,
        relevance_label: str,
        user_state: str,
        composite_score: float,
        reliability_score: float,
        reliability_grade: str,
        system_action: str,
        tts_speed: float,
        needs_repeat: bool,
    ) -> None:
        """
        Buffer one interaction log entry.

        All float fields are rounded to 4 decimal places for clean CSV output.
        """
        entry = LogEntry(
            session_id=self._session_id,
            turn=self._turn,
            timestamp=round(time.time(), 3),
            question=question,
            answer=answer,
            confidence=round(confidence, 4),
            speech_rate=round(speech_rate, 4),
            hesitation=round(hesitation, 4),
            energy_var=round(energy_var, 6),
            pitch_var=round(pitch_var, 3),
            semantic_similarity=round(semantic_similarity, 4),
            relevance_label=relevance_label,
            user_state=user_state,
            composite_score=round(composite_score, 4),
            reliability_score=round(reliability_score, 4),
            reliability_grade=reliability_grade,
            system_action=system_action,
            tts_speed=round(tts_speed, 3),
            needs_repeat=needs_repeat,
        )
        self._buffer.append(entry)
        self._turn += 1

        # Console log (structured, machine-parseable)
        print(
            f"[SAMIIS][LOG] turn={self._turn - 1}  "
            f"state={user_state!r}  "
            f"reliability={reliability_score:.4f}({reliability_grade})  "
            f"action={system_action!r}  "
            f"conf={confidence:.3f}  sim={semantic_similarity:.3f}  "
            f"hesit={hesitation:.3f}  rate={speech_rate:.2f}w/s"
        )

        # Auto-flush
        if len(self._buffer) >= self.AUTO_FLUSH_SIZE:
            self.save()

    def save(self) -> Path:
        """Flush buffered entries to the CSV file (append mode)."""
        if not self._buffer:
            return self._csv_path

        with self._csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=_FIELDS)
            for entry in self._buffer:
                row = asdict(entry)
                writer.writerow(row)

        print(
            f"[MAIIS][Logger] Flushed {len(self._buffer)} entries -> "
            f"{self._csv_path.name}"
        )
        self._buffer.clear()
        return self._csv_path

    # ── Read ──────────────────────────────────────────────────────────────────

    @property
    def csv_path(self) -> Path:
        return self._csv_path

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def turn_count(self) -> int:
        return self._turn

    def print_session_summary(self) -> None:
        """Print a human-readable summary of the current session."""
        self.save()   # ensure all entries are flushed first

        print("\n" + "=" * 70)
        print(f"SAMIIS SESSION SUMMARY  [{self._session_id}]")
        print("=" * 70)
        print(f"  Total turns : {self._turn}")
        print(f"  CSV file    : {self._csv_path}")
        print("=" * 70 + "\n")
