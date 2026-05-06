from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from local_voice_ai.config import AppConfig
from local_voice_ai.tts_engine import TTSEngine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate cloned-voice speech locally with XTTS.")
    parser.add_argument("--text", required=True, help="Text to synthesize.")
    parser.add_argument("--speaker", required=True, help="Path to speaker reference audio.")
    parser.add_argument("--language", default=None, help="XTTS language code, defaults to TTS_LANGUAGE or en.")
    parser.add_argument("--out", default=None, help="Optional output WAV path.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = AppConfig.from_env()
    config.ensure_dirs()

    output_path = TTSEngine(config).synthesize(
        text=args.text,
        speaker_wav=Path(args.speaker),
        language=args.language or config.tts_language,
    )

    if args.out:
        requested_path = Path(args.out)
        requested_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.replace(requested_path)
        output_path = requested_path

    print(output_path)


if __name__ == "__main__":
    main()
