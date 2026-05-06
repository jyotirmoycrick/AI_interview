# Fully Local Voice AI

Minimal local voice cloning + text-to-speech + speech-to-text system.

- TTS voice cloning: Coqui XTTS v2, running locally through the maintained `coqui-tts` package
- STT transcription: faster-whisper, running locally
- UI: tiny FastAPI page with text input, speaker sample upload, generated audio playback, microphone recording, and transcription display
- External APIs: none
- Cloud services: none

The first setup step downloads open-source model weights. After setup, the app runs from local files only.

## Requirements

- Windows, macOS, or Linux
- Python 3.10, 3.11, or 3.12
- Microphone access in a browser
- A speaker reference audio file, preferably WAV, with clear speech and low background noise

## Install

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If `py -3.11` is not available, install Python 3.11 first, or use Python 3.10/3.12 if either is already installed.

This project uses `coqui-tts==0.24.3` instead of the old `TTS==0.22.0` package. The old package does not publish Windows wheels, so pip tries to compile it locally and fails unless Microsoft C++ Build Tools are installed.

Generic shell equivalent:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

For GPU acceleration, install the PyTorch build that matches your CUDA version before installing `requirements.txt`. CPU works, but XTTS can be slow.

## Download Local Models During Setup

This is the only step that needs internet.

```powershell
python scripts\preload_models.py
```

That caches:

- `tts_models/multilingual/multi-dataset/xtts_v2` for cloned-voice TTS
- `Systran/faster-whisper-base` into `models/faster-whisper-base` for STT

To use a different Whisper size:

```powershell
python scripts\preload_models.py --whisper-size small --whisper-dir models\faster-whisper-small
$env:WHISPER_MODEL_DIR="models\faster-whisper-small"
```

## Run Offline

After model preload, internet is not required.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
uvicorn app:app --host 127.0.0.1 --port 7860
```

Open:

```text
http://127.0.0.1:7860
```

## Troubleshooting

If you see `Could not load libtorchcodec` on Windows, remove the optional `torchcodec` package:

```powershell
pip uninstall -y torchcodec
```

This app does not need `torchcodec`. When it is installed, newer PyTorch/Hugging Face audio code may try to load FFmpeg-backed TorchCodec DLLs and fail if Windows does not have the matching shared FFmpeg runtime.

## How To Test TTS Voice Cloning

1. Upload a speaker reference audio file.
2. Enter text.
3. Click `Generate Speech`.
4. Play the generated WAV in the browser.

The app stores the latest uploaded sample in `data/speakers` and reuses it for later generations until you upload another sample.

CLI equivalent:

```powershell
python scripts\generate_speech.py --speaker samples\reference.wav --text "This is cloned locally." --out data\outputs\demo.wav
```

## How To Test STT

1. Click `Record & Transcribe`.
2. Speak for five seconds.
3. The browser sends the recording to the local FastAPI server.
4. faster-whisper transcribes it locally and displays the text.

CLI equivalent:

```powershell
python scripts\transcribe_audio.py --audio data\recordings\sample.wav
```

## Configuration

Environment variables:

```text
LOCAL_AI_DEVICE=cpu            # cpu or cuda
WHISPER_COMPUTE_TYPE=int8      # int8 for CPU, float16 often for CUDA
WHISPER_MODEL_DIR=models/faster-whisper-base
TTS_MODEL_NAME=tts_models/multilingual/multi-dataset/xtts_v2
TTS_LANGUAGE=en
PORT=7860
```

CUDA example:

```powershell
$env:LOCAL_AI_DEVICE="cuda"
$env:WHISPER_COMPUTE_TYPE="float16"
uvicorn app:app --host 127.0.0.1 --port 7860
```

## Local-Only Boundary

Runtime model calls are made only through local Python libraries. The app does not call external APIs or cloud services. If you run it without internet after `preload_models.py`, TTS and STT inference still happen on the machine.

Only use voice samples you have permission to clone.
