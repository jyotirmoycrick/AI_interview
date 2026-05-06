"""
MAIIS — Transcribe Audio Script
=================================
Transcribes an audio file with faster-whisper and prints all acoustic
features alongside a semantic similarity score against a reference question.

Usage
──────
  python scripts/transcribe_audio.py \
      --audio  data/recordings/sample.wav \
      --question "Tell me about yourself"

Output
───────
  ===== OUTPUT =====
  transcript  : I have five years of experience in Python...
  confidence  : 0.872
  speech_rate : 2.14 w/s
  hesitation  : 0.083
  energy_var  : 0.00412
  pitch_var   : 27.300 Hz
  similarity  : 0.3142

All features come directly from STTEngine.transcribe() — nothing is
recomputed here.  Semantic similarity uses TF-IDF cosine similarity
(sklearn) between the question and the cleaned transcript.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# ── Offline mode — no HuggingFace network calls ───────────────────────────────
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# ── Project root on sys.path ──────────────────────────────────────────────────
ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from local_voice_ai.config import AppConfig
from local_voice_ai.stt_engine import STTEngine

# ── Semantic embedding model (loaded once at module level) ────────────────────
# all-MiniLM-L6-v2 is a lightweight 22M-parameter model that produces
# 384-dimensional sentence embeddings.  It understands meaning rather than
# relying on word overlap, so "I am a software engineer" scores high against
# "introduce yourself background education skills" even with zero shared words.
_EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")


# ── Question expansion map ────────────────────────────────────────────────────
# Short interview questions often share no vocabulary with the answer, causing
# TF-IDF similarity to collapse to 0.0.  This map expands each question into a
# richer keyword phrase so the vectoriser has more tokens to match against.
# Keys are matched exactly (case-sensitive).  Unknown questions fall back to
# the original question text unchanged.

QUESTION_MAP: dict[str, str] = {
    "Tell me about yourself":
        "I want to know about your background, education, work experience, and skills",
    "What are your strengths":
        "strengths skills abilities professional qualities what are you good at",
    "What are your weaknesses":
        "weaknesses areas for improvement learning growth challenges",
    "Do you know Java":
        "java programming language experience development projects",
    "What is polymorphism":
        "polymorphism object oriented programming oops concept inheritance",
    "Describe a challenging project":
        "challenging difficult project problem solving overcome obstacles",
    "Where do you see yourself in five years":
        "future career goals growth five years professional development plan",
    "Why do you want this job":
        "motivation interest role company fit why apply",
    "Tell me about your experience":
        "work experience background history skills projects previous roles",
    "How do you handle stress":
        "stress management pressure coping strategies handle difficult situations",
}


# ── Semantic similarity ───────────────────────────────────────────────────────

def compute_similarity(question: str, answer: str) -> float:
    """
    Compute semantic similarity between question and answer using sentence
    embeddings (all-MiniLM-L6-v2) and cosine similarity.

    Unlike TF-IDF, this understands meaning — "I am a software engineer"
    scores high against "tell me about your background and skills"
    even though they share no words.

    Returns 0.0 if either string is empty.
    Expected ranges:
        relevant answer   → 0.35 – 0.70
        irrelevant answer → 0.00 – 0.15
    """
    q = question.lower().strip()
    a = answer.lower().strip()
    if not q or not a:
        return 0.0
    embeddings = _EMBED_MODEL.encode([q, a])
    sim = cosine_similarity([embeddings[0]], [embeddings[1]])[0][0]
    return round(float(sim), 4)


# ── CLI ───────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe audio and compute semantic similarity against a question.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Example:\n"
            "  python scripts/transcribe_audio.py \\\n"
            "      --audio data/recordings/sample.wav \\\n"
            "      --question \"Tell me about yourself\""
        ),
    )
    parser.add_argument(
        "--audio",
        required=True,
        type=Path,
        help="Path to the audio file to transcribe (WAV, WebM, MP3, …).",
    )
    parser.add_argument(
        "--question",
        required=True,
        type=str,
        help="The interview question that was asked (used for similarity scoring).",
    )
    return parser.parse_args()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    args = parse_args()

    audio_path = args.audio
    if not audio_path.exists():
        print(f"ERROR: audio file not found: {audio_path}", file=sys.stderr)
        sys.exit(1)

    # ── Transcribe + extract all features ────────────────────────────────────
    config = AppConfig.from_env()
    config.ensure_dirs()

    result = STTEngine(config).transcribe(audio_path)

    transcript    = result["text"]
    confidence    = result["confidence"]
    speech_rate   = result["speech_rate"]
    hesitation    = result["hesitation"]
    energy_var    = result["energy_var"]
    pitch_var     = result["pitch_var"]

    # ── Clean transcript: remove question contamination and normalize ────────
    transcript_clean = transcript.lower()

    # Remove all known interview question phrases (from QUESTION_MAP keys)
    for q in QUESTION_MAP.keys():
        transcript_clean = transcript_clean.replace(q.lower(), "")

    # Remove common generic lead-in phrases not covered by the map
    transcript_clean = transcript_clean.replace("tell me about yourself", "")
    transcript_clean = transcript_clean.replace("please introduce yourself", "")

    # Remove punctuation noise and collapse whitespace
    transcript_clean = transcript_clean.replace(".", "").strip()

    # ── Question mapping: expand short questions to keyword phrases ───────────
    original_question = args.question
    question = QUESTION_MAP.get(original_question, original_question)

    print("original_question:", original_question)
    print("mapped_question:  ", question)

    # ── Semantic similarity ───────────────────────────────────────────────────
    similarity = compute_similarity(question, transcript_clean)

    # ── Structured output ─────────────────────────────────────────────────────
    print()
    print("===== OUTPUT =====")
    print(f"transcript  : {transcript_clean}")
    print(f"confidence  : {confidence}")
    print(f"speech_rate : {speech_rate} w/s")
    print(f"hesitation  : {hesitation}")
    print(f"energy_var  : {energy_var}")
    print(f"pitch_var   : {pitch_var} Hz")
    print(f"similarity  : {similarity}")
    print("==================")


if __name__ == "__main__":
    main()
