# Project Memory & Agent State Ledger

## Current Status
- **Active Phase:** Phase 3 (Ready to Start)
- **Last Completed Task:** Task 2.3 (Phase 2 Completed)
- **Backend Port:** `8000`
- **Frontend Port:** `5173`

## Architectural Decisions Log
- **2026-10-25:** Chose local `FastAPI` + `WebSockets` over serverless edge functions because Windows OS automation (`pycaw`, `ctypes`, `subprocess`) requires native local execution.
- **2026-10-25:** Locked Groq model ID to `llama-3.3-70b-versatile` for tool calling and `whisper-large-v3-turbo` for STT.
- **2026-10-25:** Phase 1 executed and verified: Server cleanly boots on port 8000 with CORS and `/health`. Implemented `ConnectionManager` for `/ws` WebSocket managing state broadcasts (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`), transcripts, tool execution, and reminder alerts.
- **2026-10-25:** SAPI5 `pyttsx3` worker implemented in isolated background daemon thread (`core/tts.py`) with `comtypes.CoInitialize()` and threadsafe event loop dispatch (`asyncio.run_coroutine_threadsafe`), supporting non-blocking speech and immediate interruption via `stop_speaking()`.
- **2026-10-25:** Phase 2 executed and verified:
  - `server/tools/os_control.py`: Windows OS automation with `pycaw` master volume/mute, `ctypes` screen lock (with dry_run test flag), `mss` + `PIL.ImageGrab` screenshots, and resilient `_resolve_executable` resolving Chrome, VS Code, and system apps across PATH and standard installation paths.
  - `server/core/llm.py`: Groq tool-calling dispatcher with JSON schemas mapped to `os_control`. Configured `GROQ_MODEL` default to active model `qwen/qwen3.8-27b` with env override capability.
  - `server/core/stt.py`: Microphone audio capture via `sounddevice` and 16-bit PCM WAV encoding with `wave` module, transcribed using Groq `whisper-large-v3-turbo` without `PyAudio`.
  - `server/main.py`: Connected LLM and STT to `/ws` WebSocket handlers with all synchronous operations dispatched via `asyncio.to_thread` to ensure zero event loop blocking. Broadcasts `TOOL_EXECUTION` events and assistant audio responses.
  - Verification: `server/test_phase2.py` validated OS control, tool dispatching, STT transcription, and WebSocket E2E command execution.

## Known Environment Notes (Windows)
- `pycaw` and SAPI5 (`pyttsx3`) inside background threads require `comtypes.CoInitialize()` before accessing Windows Core Audio / SAPI COM APIs.
- Python 3.14 on host: pre-built wheels for `PyAudio` are not distributed on PyPI; `sounddevice` with standard library `wave` is used and verified.
- Active Groq API key has access to `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo`.
- Always update this file after completing any task in `docs/TASKS.md`.