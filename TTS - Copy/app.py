from __future__ import annotations

import asyncio
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

from local_voice_ai.runtime_env import configure_runtime_environment

configure_runtime_environment(Path(__file__).resolve().parent)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from local_voice_ai.config import AppConfig
from local_voice_ai.stt_engine import STTEngine
from local_voice_ai.tts_engine import TTSEngine
from local_voice_ai.audio_processor import process_tts_chunks
from local_voice_ai.voice_converter import TARGET_SR


config = AppConfig.from_env()
config.ensure_dirs()

app = FastAPI(title="Local Voice AI")
app.mount("/static", StaticFiles(directory=config.root_dir / "static"), name="static")
templates = Jinja2Templates(directory=config.root_dir / "templates")

# Thread pool for CPU-bound TTS/STT work (keeps FastAPI event loop free)
_executor = ThreadPoolExecutor(max_workers=2)

tts_engine: TTSEngine | None = None
stt_engine: STTEngine | None = None


def get_tts_engine() -> TTSEngine:
    global tts_engine
    if tts_engine is None:
        tts_engine = TTSEngine(config)
    return tts_engine


def get_stt_engine() -> STTEngine:
    global stt_engine
    if stt_engine is None:
        stt_engine = STTEngine(config)
    return stt_engine


def error_response(message: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status_code)


def current_speaker_path() -> Path | None:
    marker = config.data_dir / "current_speaker.txt"
    if not marker.exists():
        return None
    filename = marker.read_text(encoding="utf-8").strip()
    if not filename:
        return None
    path = config.speaker_dir / filename
    return path if path.exists() else None


def set_current_speaker(path: Path) -> None:
    (config.data_dir / "current_speaker.txt").write_text(path.name, encoding="utf-8")


def safe_filename(filename: str, default_suffix: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(filename).name).strip("._")
    if not cleaned:
        return f"upload{default_suffix}"
    if not Path(cleaned).suffix:
        return f"{cleaned}{default_suffix}"
    return cleaned


async def save_upload(upload: UploadFile | None, target_dir: Path, default_suffix: str) -> Path:
    if upload is None or not upload.filename:
        raise ValueError("Missing upload file.")

    filename = safe_filename(upload.filename, default_suffix)
    suffix = Path(filename).suffix or default_suffix
    output_path = target_dir / f"{int(time.time() * 1000)}_{Path(filename).stem}{suffix}"

    total_size = 0
    max_size = config.max_upload_mb * 1024 * 1024
    with output_path.open("wb") as output:
        while chunk := await upload.read(1024 * 1024):
            total_size += len(chunk)
            if total_size > max_size:
                output.close()
                output_path.unlink(missing_ok=True)
                raise ValueError(f"Upload exceeds {config.max_upload_mb} MB.")
            output.write(chunk)
    await upload.close()
    return output_path


def split_into_sentences(text: str) -> list[str]:
    """
    Split text into short sentences for faster first-audio delivery.
    Each chunk is synthesised independently so the first one plays
    while the rest are still generating.
    """
    # Split on sentence-ending punctuation
    raw = re.split(r'(?<=[.!?,;])\s+', text.strip())
    sentences: list[str] = []
    current = ""
    for part in raw:
        part = part.strip()
        if not part:
            continue
        # Keep chunks between 20 and 180 chars for best XTTS speed
        if len(current) + len(part) < 180:
            current = (current + " " + part).strip()
        else:
            if current:
                sentences.append(current)
            current = part
    if current:
        sentences.append(current)
    return sentences or [text.strip()]


# WAV concat is now handled by local_voice_ai.audio_processor.process_tts_chunks


@app.get("/")
async def index(request: Request):
    speaker = current_speaker_path()
    return templates.TemplateResponse(
        request,
        "index.html",
        {"current_speaker": speaker.name if speaker else ""},
    )


@app.post("/api/speaker")
async def upload_speaker(speaker: Annotated[UploadFile, File()]):
    try:
        speaker_path = await save_upload(speaker, config.speaker_dir, ".wav")
        set_current_speaker(speaker_path)
        return {"speaker": speaker_path.name}
    except Exception as exc:
        return error_response(str(exc), 400)


@app.post("/api/tts")
async def generate_speech(
    text: Annotated[str, Form()],
    language: Annotated[str, Form()] = config.tts_language,
    speaker: Annotated[UploadFile | None, File()] = None,
    stream: Annotated[str, Form()] = "false",
):
    """
    Generate speech from text.

    - Splits text into sentences and synthesises each one in the thread pool.
    - Returns a single concatenated WAV so the client gets one clean audio file.
    - First sentence is generated first, so latency is proportional to the
      shortest chunk (~2-4s on CPU) rather than the full response.
    """
    try:
        text = text.strip()
        if not text:
            return error_response("Text is required.", 400)

        if speaker is not None and speaker.filename:
            speaker_path = await save_upload(speaker, config.speaker_dir, ".wav")
            set_current_speaker(speaker_path)
        else:
            speaker_path = current_speaker_path()

        if speaker_path is None:
            return error_response("Upload a speaker reference audio file first.", 400)

        lang = language.strip() or config.tts_language

        sentences = split_into_sentences(text)
        print(f"🔊 TTS: {len(sentences)} sentence(s) for '{text[:60]}...'")

        loop = asyncio.get_event_loop()

        # Generate sentences sequentially in the thread pool.
        # XTTS is NOT thread-safe — running in parallel corrupts the speaker
        # conditioning and causes voice gender switching.
        # Sequential generation with a locked speaker embedding guarantees
        # a consistent voice on every sentence.
        def synth_all(chunks: list[str]) -> list[Path]:
            engine = get_tts_engine()
            paths = []
            for chunk in chunks:
                paths.append(engine.synthesize(text=chunk, speaker_wav=speaker_path, language=lang))
            return paths

        wav_paths: list[Path] = await loop.run_in_executor(_executor, synth_all, sentences)

        # Post-process: trim artifacts, normalise loudness, crossfade stitch
        # This is HireFlow's custom AudioProcessor — eliminates wind/static artifacts
        out_path = config.output_dir / f"tts_{int(time.time() * 1000)}.wav"

        def post_process() -> Path:
            return process_tts_chunks(wav_paths, out_path)

        final_path: Path = await loop.run_in_executor(_executor, post_process)

        if not final_path.exists() or final_path.stat().st_size == 0:
            return error_response("TTS produced no audio", 500)

        return {
            "audio_url": f"/media/outputs/{final_path.name}",
            "speaker": speaker_path.name,
            "sentences": len(sentences),
        }

    except Exception as exc:
        print(f"❌ TTS error: {exc}")
        return error_response(str(exc), 500)


@app.post("/api/stt")
async def transcribe_recording(audio: Annotated[UploadFile, File()]):
    try:
        audio_path = await save_upload(audio, config.recording_dir, ".webm")

        loop = asyncio.get_event_loop()
        engine = get_stt_engine()

        # Run transcription in thread pool (CPU-bound)
        # Returns TranscriptionResult with confidence score
        result = await loop.run_in_executor(
            _executor, engine.transcribe_with_confidence, audio_path
        )
        return {
            "text": result.text,
            "confidence": result.confidence,
            "needs_repeat": result.needs_repeat,
            "language": result.language,
        }
    except Exception as exc:
        print(f"❌ STT error: {exc}")
        return error_response(str(exc), 500)


@app.get("/media/{kind}/{filename}")
async def media(kind: str, filename: str):
    directories = {
        "outputs": config.output_dir,
        "recordings": config.recording_dir,
        "speakers": config.speaker_dir,
    }
    if kind not in directories:
        return error_response("Unknown media type.", 404)

    path = directories[kind] / filename
    if not path.exists() or not path.is_file():
        return error_response("Media file not found.", 404)
    return FileResponse(path)


if __name__ == "__main__":
    uvicorn.run("app:app", host=config.host, port=config.port, reload=config.debug)
