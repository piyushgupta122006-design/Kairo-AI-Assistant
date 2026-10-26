# Project Memory & Agent State Ledger

## Current Status
- **Active Phase:** Phase 4 (Ready to Start)
- **Last Completed Task:** Task 3.2 (Phase 3 Completed)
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
- **2026-10-26:** Phase 3 executed and verified:
  - `server/tools/file_reader.py`: Universal parser for `.pdf` (`pypdf`), `.docx` (`python-docx`), and text/code files with an 8,000-character truncation ceiling.
  - `server/main.py`: `POST /api/upload`, `GET /api/context`, and `DELETE /api/context` endpoints for document context management.
  - Selective Context Injection: Enhanced with word-boundary matching and question/Hinglish triggers ("what", "kya", "kaise", "batao", "samjhao", "isme") while preventing false positive matches on OS commands like "open vs code" or "launch code".
  - `server/core/memory_db.py`: SQLite memory layer with `PRAGMA journal_mode=WAL;` and 6-message windowed chat history to protect Groq TPM bounds.
  - `server/tools/reminders.py`: Event-driven `APScheduler` native date triggers (`trigger='date'`), timezone-aware parsing with 2-default date comparison for robust +1 day rollover, and startup SQLite synchronization. Wired `create_reminder` and `list_reminders` into `server/core/llm.py`.
  - Database Hygiene & Dependencies: `test_phase3.py` includes teardown wiping all test rows (verified 0 residual rows in `kairo.db`). Replaced `PyAudio` with `sounddevice>=0.4.6` in `requirements.txt`, and updated `.gitignore` to ignore `*.db-wal` and `*.db-shm`.
  - Verification: `server/test_phase3.py` passed all unit and E2E verification checks.

## Known Environment Notes (Windows)
- `pycaw` and SAPI5 (`pyttsx3`) inside background threads require `comtypes.CoInitialize()` before accessing Windows Core Audio / SAPI COM APIs.
- Python 3.14 on host: pre-built wheels for `PyAudio` are not distributed on PyPI; `sounddevice` with standard library `wave` is used and verified.
- Active Groq API key has access to `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo`.
- Always update this file after completing any task in `docs/TASKS.md`.