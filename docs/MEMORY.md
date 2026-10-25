# Project Memory & Agent State Ledger

## Current Status
- **Active Phase:** Phase 2 (Ready to Start)
- **Last Completed Task:** Task 1.3 (Phase 1 Completed)
- **Backend Port:** `8000`
- **Frontend Port:** `5173`

## Architectural Decisions Log
- **2026-10-25:** Chose local `FastAPI` + `WebSockets` over serverless edge functions because Windows OS automation (`pycaw`, `ctypes`, `subprocess`) requires native local execution.
- **2026-10-25:** Locked Groq model ID to `llama-3.3-70b-versatile` for tool calling and `whisper-large-v3-turbo` for STT.
- **2026-10-25:** Phase 1 executed and verified: Server cleanly boots on port 8000 with CORS and `/health`. Implemented `ConnectionManager` for `/ws` WebSocket managing state broadcasts (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`), transcripts, tool execution, and reminder alerts.
- **2026-10-25:** SAPI5 `pyttsx3` worker implemented in isolated background daemon thread (`core/tts.py`) with `comtypes.CoInitialize()` and threadsafe event loop dispatch (`asyncio.run_coroutine_threadsafe`), supporting non-blocking speech and immediate interruption via `stop_speaking()`.

## Known Environment Notes (Windows)
- `pycaw` and SAPI5 (`pyttsx3`) inside background threads require `comtypes.CoInitialize()` before accessing Windows Core Audio / SAPI COM APIs.
- Python 3.14 on host: pre-built wheels for `PyAudio` are not distributed on PyPI; audio recording in Phase 2 can use `sounddevice` or `SpeechRecognition` wave capture.
- Always update this file after completing any task in `docs/TASKS.md`.