"""
MAIIS Dataset Builder
======================
Collects and persists training data for the MAIIS user-state classifier.

Each row captures six acoustic/semantic features extracted during a
candidate response, together with a human-assigned ground-truth label.

CSV Schema
──────────
  confidence, speech_rate, hesitation, energy_var, pitch_var, similarity, label

Usage (CLI)
───────────
  python -m local_voice_ai.dataset_builder --generate-synthetic
  python -m local_voice_ai.dataset_builder --summary
  python -m local_voice_ai.dataset_builder --add
  python -m local_voice_ai.dataset_builder --csv path/to/my.csv --summary
"""
from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np


VALID_LABELS = {"CONFIDENT", "NERVOUS", "UNCLEAR", "IRRELEVANT"}

FEATURE_FIELDS = [
    "confidence", "speech_rate", "hesitation",
    "energy_var", "pitch_var", "similarity",
]
CSV_HEADER = FEATURE_FIELDS + ["label"]

# Realistic feature ranges per class for synthetic generation
_SYNTHETIC_RANGES: Dict[str, Dict[str, tuple]] = {
    "CONFIDENT": {
        "confidence":  (0.75, 0.95),
        "speech_rate": (1.8,  2.8),
        "hesitation":  (0.05, 0.20),
        "energy_var":  (0.003, 0.007),
        "pitch_var":   (20.0, 40.0),
        "similarity":  (0.25, 0.55),
    },
    "NERVOUS": {
        "confidence":  (0.50, 0.75),
        "speech_rate": (0.8,  1.5),
        "hesitation":  (0.35, 0.65),
        "energy_var":  (0.0003, 0.001),
        "pitch_var":   (5.0,  15.0),
        "similarity":  (0.15, 0.35),
    },
    "UNCLEAR": {
        "confidence":  (0.10, 0.44),
        "speech_rate": (0.0,  1.0),
        "hesitation":  (0.0,  0.3),
        "energy_var":  (0.0001, 0.0005),
        "pitch_var":   (0.0,  8.0),
        "similarity":  (0.0,  0.15),
    },
    "IRRELEVANT": {
        "confidence":  (0.60, 0.90),
        "speech_rate": (1.5,  2.5),
        "hesitation":  (0.05, 0.25),
        "energy_var":  (0.002, 0.006),
        "pitch_var":   (15.0, 35.0),
        "similarity":  (0.0,  0.14),
    },
}


@dataclass
class DatasetRow:
    """One labelled training example."""
    confidence:  float
    speech_rate: float
    hesitation:  float
    energy_var:  float
    pitch_var:   float
    similarity:  float
    label:       str

    def __post_init__(self) -> None:
        if self.label not in VALID_LABELS:
            raise ValueError(f"Invalid label {self.label!r}. Must be one of {VALID_LABELS}.")

    def to_dict(self) -> Dict[str, str]:
        return {
            "confidence":  str(self.confidence),
            "speech_rate": str(self.speech_rate),
            "hesitation":  str(self.hesitation),
            "energy_var":  str(self.energy_var),
            "pitch_var":   str(self.pitch_var),
            "similarity":  str(self.similarity),
            "label":       self.label,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, str]) -> "DatasetRow":
        return cls(
            confidence=float(d["confidence"]),
            speech_rate=float(d["speech_rate"]),
            hesitation=float(d["hesitation"]),
            energy_var=float(d["energy_var"]),
            pitch_var=float(d["pitch_var"]),
            similarity=float(d["similarity"]),
            label=d["label"].strip().upper(),
        )


class DatasetBuilder:
    """Manages the MAIIS training dataset CSV."""

    def __init__(self, csv_path: Path) -> None:
        self.csv_path = Path(csv_path)
        self._buffer: List[DatasetRow] = []

    def add_row(self, row: DatasetRow) -> None:
        self._buffer.append(row)

    def save(self) -> Path:
        if not self._buffer:
            print("[DatasetBuilder] Nothing to save.")
            return self.csv_path.resolve()

        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not self.csv_path.exists()

        with self.csv_path.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_HEADER)
            if write_header:
                writer.writeheader()
            for row in self._buffer:
                writer.writerow(row.to_dict())

        saved = len(self._buffer)
        self._buffer.clear()
        print(f"[DatasetBuilder] Saved {saved} row(s) → {self.csv_path}")
        return self.csv_path.resolve()

    def load(self) -> List[DatasetRow]:
        if not self.csv_path.exists():
            return []
        rows: List[DatasetRow] = []
        with self.csv_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for line_no, raw in enumerate(reader, start=2):
                try:
                    rows.append(DatasetRow.from_dict(raw))
                except (KeyError, ValueError) as exc:
                    print(f"[DatasetBuilder] Skipping row {line_no}: {exc}", file=sys.stderr)
        return rows

    def summary(self) -> None:
        rows = self.load()
        if not rows:
            print("[DatasetBuilder] Dataset is empty or file not found.")
            return
        counts: Dict[str, int] = {lbl: 0 for lbl in VALID_LABELS}
        for row in rows:
            counts[row.label] = counts.get(row.label, 0) + 1
        total = len(rows)
        print(f"\n{'─'*40}")
        print(f"  MAIIS Dataset — {self.csv_path}")
        print(f"  Total rows : {total}")
        print(f"{'─'*40}")
        for lbl in sorted(VALID_LABELS):
            n = counts[lbl]
            pct = 100.0 * n / total if total else 0.0
            bar = "█" * int(pct / 5)
            print(f"  {lbl:<12} {n:>4}  ({pct:5.1f}%)  {bar}")
        print(f"{'─'*40}\n")


def generate_synthetic_rows(n_per_class: int = 20, seed: int = 42) -> List[DatasetRow]:
    """Generate n_per_class synthetic rows per label using fixed seed."""
    rng = np.random.default_rng(seed)
    rows: List[DatasetRow] = []
    for label, ranges in _SYNTHETIC_RANGES.items():
        for _ in range(n_per_class):
            rows.append(DatasetRow(
                confidence=float(rng.uniform(*ranges["confidence"])),
                speech_rate=float(rng.uniform(*ranges["speech_rate"])),
                hesitation=float(rng.uniform(*ranges["hesitation"])),
                energy_var=float(rng.uniform(*ranges["energy_var"])),
                pitch_var=float(rng.uniform(*ranges["pitch_var"])),
                similarity=float(rng.uniform(*ranges["similarity"])),
                label=label,
            ))
    return rows


def _prompt_row() -> DatasetRow:
    print("\nEnter feature values:")

    def _ask_float(name: str) -> float:
        while True:
            try:
                return float(input(f"  {name}: ").strip())
            except ValueError:
                print("  ✗ Enter a numeric value.")

    confidence  = _ask_float("confidence  [0–1]")
    speech_rate = _ask_float("speech_rate [w/s]")
    hesitation  = _ask_float("hesitation  [0–1]")
    energy_var  = _ask_float("energy_var  [≥0]")
    pitch_var   = _ask_float("pitch_var   [Hz]")
    similarity  = _ask_float("similarity  [0–1]")

    while True:
        label = input(f"  label {sorted(VALID_LABELS)}: ").strip().upper()
        if label in VALID_LABELS:
            break
        print(f"  ✗ Must be one of {sorted(VALID_LABELS)}.")

    return DatasetRow(confidence, speech_rate, hesitation, energy_var, pitch_var, similarity, label)


def main() -> None:
    parser = argparse.ArgumentParser(description="MAIIS Dataset Builder")
    parser.add_argument("--csv", type=Path, default=Path("data/dataset/maiis_dataset.csv"))
    parser.add_argument("--add", action="store_true")
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--generate-synthetic", action="store_true", dest="generate_synthetic")
    args = parser.parse_args()

    builder = DatasetBuilder(csv_path=args.csv)

    if args.generate_synthetic:
        rows = generate_synthetic_rows(n_per_class=20, seed=42)
        for row in rows:
            builder.add_row(row)
        builder.save()
        print(f"[DatasetBuilder] Generated {len(rows)} synthetic rows.")

    if args.add:
        builder.add_row(_prompt_row())
        builder.save()

    if args.summary:
        builder.summary()

    if not any([args.generate_synthetic, args.add, args.summary]):
        parser.print_help()


if __name__ == "__main__":
    main()
