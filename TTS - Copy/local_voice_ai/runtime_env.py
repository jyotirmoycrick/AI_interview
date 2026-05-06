from __future__ import annotations

import os
from pathlib import Path


def configure_runtime_environment(root_dir: Path | None = None) -> None:
    """Keep third-party model/tool caches inside the project directory."""
    root = root_dir or Path(__file__).resolve().parent.parent
    cache_dir = root / "data" / "cache"
    hf_home = cache_dir / "huggingface"

    for path in (hf_home, cache_dir / "matplotlib"):
        path.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("HF_HOME", str(hf_home))
    os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(hf_home / "hub"))
    os.environ.setdefault("MPLCONFIGDIR", str(cache_dir / "matplotlib"))
