"""
Quick test: run voice conversion on a single sentence and save to data/outputs/test_voice.wav
Usage:
    python scripts/test_voice.py
    python scripts/test_voice.py --text "Hello, this is a test."
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from local_voice_ai.runtime_env import configure_runtime_environment
configure_runtime_environment(ROOT)

from local_voice_ai.config import AppConfig
from local_voice_ai.voice_converter import VoiceConverter, _save_wav, TARGET_SR

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", default="Hello! I am your HireFlow interviewer today. Let's begin.")
    args = parser.parse_args()

    config = AppConfig.from_env()
    config.ensure_dirs()

    # Find speaker
    marker = config.data_dir / "current_speaker.txt"
    if not marker.exists():
        print("❌ No speaker set. Upload a speaker file via http://127.0.0.1:7860 first.")
        sys.exit(1)

    speaker_name = marker.read_text(encoding="utf-8").strip()
    speaker_path = config.speaker_dir / speaker_name
    if not speaker_path.exists():
        print(f"❌ Speaker file not found: {speaker_path}")
        sys.exit(1)

    print(f"🎙️ Speaker: {speaker_name}")
    print(f"📝 Text: {args.text}")

    converter = VoiceConverter()
    out = config.output_dir / "test_voice.wav"
    converter.synthesize_to_file(args.text, speaker_path, out)

    print(f"\n✅ Saved to: {out}")
    print(f"   Play it to verify voice quality.")

if __name__ == "__main__":
    main()
