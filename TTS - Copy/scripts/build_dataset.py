"""
MAIIS — Automated Dataset Builder
===================================
Scans data/recordings/, transcribes every audio file, extracts all
acoustic + semantic features, and writes a clean CSV ready for model
training — with zero manual input.

Expected filename format
─────────────────────────
  <name>_<qN>_<label>_<index>.<ext>
  e.g.  koyel_q1_confident_1.wav
        koyel_q2_nervous_1.wav
        koyel_q3_irrelevent_1.wav   ← typo variant also handled

Output
───────
  data/training_dataset.csv
  Columns: confidence, speech_rate, hesitation, energy_var, pitch_var,
           similarity, label

Usage
──────
  python scripts/build_dataset.py
  python scripts/build_dataset.py --recordings data/recordings --output data/training_dataset.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

# ── Offline mode ──────────────────────────────────────────────────────────────
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# ── Project root on sys.path ──────────────────────────────────────────────────
ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity as sk_cosine

from local_voice_ai.config import AppConfig
from local_voice_ai.stt_engine import STTEngine


# ── Constants ─────────────────────────────────────────────────────────────────

# Accepted audio extensions
AUDIO_EXTENSIONS = {".wav", ".mp3"}

# CSV column order
CSV_FIELDS = [
    "confidence", "speech_rate", "hesitation",
    "energy_var", "pitch_var", "similarity", "label",
]

# Map question slot (q1–q4) → expanded semantic phrase for similarity scoring
QUESTION_MAP: dict[str, str] = {
    "q1": "introduce yourself background education skills experience",
    "q2": "strengths skills abilities professional qualities",
    "q3": "java programming language experience development",
    "q4": "polymorphism object oriented programming oops concept",
}

# Phrases to strip from the transcript before computing similarity
_CLEAN_PHRASES = [
    "tell me about yourself",
    "what are your strengths",
    "do you know java",
    "what is polymorphism",
    "please introduce yourself",
    "describe a challenging project",
    "where do you see yourself in five years",
    "why do you want this job",
    "tell me about your experience",
    "how do you handle stress",
]

# Label normalisation — handles the "irrelevent" typo in the recordings
_LABEL_MAP: dict[str, str] = {
    "confident":  "CONFIDENT",
    "nervous":    "NERVOUS",
    "unclear":    "UNCLEAR",
    "irrelevant": "IRRELEVANT",
    "irrelevent": "IRRELEVANT",   # typo variant present in the dataset
}

# Embedding model — loaded once, reused for every file
_EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")


# ── Helpers ───────────────────────────────────────────────────────────────────

def compute_similarity(question: str, answer: str) -> float:
    """
    Semantic cosine similarity between question and answer using
    all-MiniLM-L6-v2 sentence embeddings.  Returns 0.0 on empty input.
    """
    q = question.lower().strip()
    a = answer.lower().strip()
    if not q or not a:
        return 0.0
    emb = _EMBED_MODEL.encode([q, a])
    return round(float(sk_cosine([emb[0]], [emb[1]])[0][0]), 4)


def clean_transcript(text: str) -> str:
    """
    Lowercase, remove known question phrases and punctuation noise.
    Mirrors the cleaning logic in transcribe_audio.py.
    """
    t = text.lower()
    for phrase in _CLEAN_PHRASES:
        t = t.replace(phrase, "")
    t = t.replace(".", "").replace(",", "").replace("?", "").strip()
    return t


def parse_filename(path: Path) -> tuple[str, str] | None:
    """
    Extract (question_key, label) from a filename like:
        koyel_q1_confident_1.wav  →  ("q1", "CONFIDENT")
        koyel_q2_irrelevent_1.wav →  ("q2", "IRRELEVANT")

    Returns None if the filename does not match the expected pattern.
    """
    stem = path.stem.lower()          # e.g. "koyel_q1_confident_1"
    parts = stem.split("_")

    # Find the question slot (qN) and label in the parts list
    question_key: str | None = None
    label: str | None = None

    for part in parts:
        if part in QUESTION_MAP:
            question_key = part
        if part in _LABEL_MAP:
            label = _LABEL_MAP[part]

    if question_key is None or label is None:
        return None

    return question_key, label


def scan_audio_files(recordings_dir: Path) -> list[Path]:
    """Return sorted list of audio files in recordings_dir."""
    files = [
        p for p in recordings_dir.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    ]
    return sorted(files)


# ── Core pipeline ─────────────────────────────────────────────────────────────

def process_file(
    audio_path: Path,
    stt: STTEngine,
    index: int,
    total: int,
) -> dict | None:
    """
    Transcribe one audio file and return a feature row dict, or None on error.

    Parameters
    ----------
    audio_path : Path to the audio file.
    stt        : Initialised STTEngine (shared across all files).
    index      : 1-based position in the file list (for progress logging).
    total      : Total number of files being processed.
    """
    parsed = parse_filename(audio_path)
    if parsed is None:
        print(
            f"  ⚠️  SKIP  {audio_path.name}  "
            f"— filename does not match expected pattern"
        )
        return None

    question_key, label = parsed
    mapped_question = QUESTION_MAP[question_key]

    print(f"  Processing {audio_path.name} → {label} [{index}/{total}]", end="", flush=True)

    try:
        result = stt.transcribe(audio_path)
    except Exception as exc:
        print(f"  FAILED — {exc}")
        return None

    # Extract features
    confidence  = result["confidence"]
    speech_rate = result["speech_rate"]
    hesitation  = result["hesitation"]
    energy_var  = result["energy_var"]
    pitch_var   = result["pitch_var"]
    raw_text    = result["text"]

    # Clean transcript and compute similarity
    cleaned = clean_transcript(raw_text)
    similarity = compute_similarity(mapped_question, cleaned)

    print(f"  sim={similarity:.4f}  conf={confidence:.3f}  Done")

    return {
        "confidence":  confidence,
        "speech_rate": speech_rate,
        "hesitation":  hesitation,
        "energy_var":  energy_var,
        "pitch_var":   pitch_var,
        "similarity":  similarity,
        "label":       label,
    }


# ── CLI ───────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MAIIS automated dataset builder — processes all recordings and writes CSV.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Example:\n"
            "  python scripts/build_dataset.py\n"
            "  python scripts/build_dataset.py "
            "--recordings data/recordings --output data/training_dataset.csv"
        ),
    )
    parser.add_argument(
        "--recordings",
        type=Path,
        default=None,
        help="Directory containing audio files (default: <project_root>/data/recordings).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output CSV path (default: <project_root>/data/training_dataset.csv).",
    )
    return parser.parse_args()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    args = parse_args()

    # Resolve paths relative to project root
    recordings_dir = args.recordings or (ROOT_DIR / "data" / "recordings")
    output_path    = args.output     or (ROOT_DIR / "data" / "training_dataset.csv")

    if not recordings_dir.exists():
        print(f"ERROR: recordings directory not found: {recordings_dir}", file=sys.stderr)
        sys.exit(1)

    # ── Scan files ────────────────────────────────────────────────────────────
    audio_files = scan_audio_files(recordings_dir)
    if not audio_files:
        print(f"No audio files found in {recordings_dir}")
        sys.exit(0)

    print(f"\nMAIIS Dataset Builder")
    print(f"{'─' * 50}")
    print(f"  Recordings dir : {recordings_dir}")
    print(f"  Output CSV     : {output_path}")
    print(f"  Files found    : {len(audio_files)}")
    print(f"{'─' * 50}\n")

    # ── Initialise STT (once) ─────────────────────────────────────────────────
    config = AppConfig.from_env()
    config.ensure_dirs()
    stt = STTEngine(config)

    # ── Process files ─────────────────────────────────────────────────────────
    rows: list[dict] = []
    skipped = 0
    failed  = 0

    for i, audio_path in enumerate(audio_files, start=1):
        row = process_file(audio_path, stt, index=i, total=len(audio_files))
        if row is None:
            # parse_filename returned None → skip; errors already printed
            skipped += 1
        else:
            rows.append(row)

    # ── Write CSV ─────────────────────────────────────────────────────────────
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{'─' * 50}")
    print(f"  Dataset written : {output_path}")
    print(f"  Rows saved      : {len(rows)}")
    print(f"  Skipped         : {skipped}")
    print(f"{'─' * 50}")

    # Label distribution
    if rows:
        from collections import Counter
        dist = Counter(r["label"] for r in rows)
        print("\n  Label distribution:")
        for lbl, count in sorted(dist.items()):
            print(f"    {lbl:<12} {count}")
    print()


if __name__ == "__main__":
    main()
