from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from local_voice_ai.runtime_env import configure_runtime_environment


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download local open-source model weights for offline runtime."
    )
    parser.add_argument("--whisper-size", default="base", help="faster-whisper size: tiny, base, small, medium, large-v3")
    parser.add_argument("--whisper-dir", help="Local directory where faster-whisper weights will be stored.")
    parser.add_argument(
        "--tts-model",
        default="tts_models/multilingual/multi-dataset/xtts_v2",
        help="Coqui TTS model name to cache locally.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_runtime_environment()
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)

    from huggingface_hub import snapshot_download
    from TTS.api import TTS

    whisper_dir = Path(args.whisper_dir or f"models/faster-whisper-{args.whisper_size}").resolve()
    whisper_dir.mkdir(parents=True, exist_ok=True)

    repo_id = f"Systran/faster-whisper-{args.whisper_size}"
    print(f"Downloading {repo_id} into {whisper_dir}")
    snapshot_download(
        repo_id=repo_id,
        local_dir=str(whisper_dir),
        local_dir_use_symlinks=False,
    )

    print(f"Caching Coqui TTS model: {args.tts_model}")
    TTS(model_name=args.tts_model, progress_bar=True)

    print("\nDone. You can now run the app without internet.")
    print(f"Use WHISPER_MODEL_DIR={whisper_dir} if you changed the default location.")


if __name__ == "__main__":
    main()
