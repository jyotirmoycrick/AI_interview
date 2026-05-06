from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(root: Path) -> None:
    """Load .env file from the project root if it exists (no external deps)."""
    env_file = root / ".env"
    if not env_file.exists():
        return
    with env_file.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AppConfig:
    root_dir: Path
    data_dir: Path
    speaker_dir: Path
    output_dir: Path
    recording_dir: Path
    whisper_model_dir: Path
    tts_model_name: str
    tts_language: str
    device: str
    compute_type: str
    host: str
    port: int
    debug: bool
    max_upload_mb: int

    @classmethod
    def from_env(cls) -> "AppConfig":
        root = Path(__file__).resolve().parent.parent
        _load_dotenv(root)

        data_dir = root / "data"
        whisper_model = os.getenv(
            "WHISPER_MODEL_DIR",
            str(root / "models" / "faster-whisper-base"),
        )
        return cls(
            root_dir=root,
            data_dir=data_dir,
            speaker_dir=data_dir / "speakers",
            output_dir=data_dir / "outputs",
            recording_dir=data_dir / "recordings",
            whisper_model_dir=Path(whisper_model),
            tts_model_name=os.getenv(
                "TTS_MODEL_NAME",
                "tts_models/multilingual/multi-dataset/xtts_v2",
            ),
            tts_language=os.getenv("TTS_LANGUAGE", "en"),
            device=os.getenv("LOCAL_AI_DEVICE", "cpu"),
            compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
            host=os.getenv("HOST", "127.0.0.1"),
            port=int(os.getenv("PORT", "7860")),
            debug=_bool_env("FLASK_DEBUG", False),
            max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "200")),
        )

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.speaker_dir,
            self.output_dir,
            self.recording_dir,
            self.whisper_model_dir.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)
