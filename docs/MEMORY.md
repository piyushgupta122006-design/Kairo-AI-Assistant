# Project Memory & Agent State Ledger

## Current Status
- **Active Phase:** Phase 4 (All Phases Completed & Dynamic Multimodal Interaction Verified)
- **Last Completed Task:** Dynamic Multimodal Interaction, VAD, Barge-in, Native SAPI TTS, & Direct OS Tools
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
- **2026-10-26:** Phase 4 (Task 4.1) executed and verified:
  - Scaffolding & Config: Pinned `tailwindcss@^3.4.17` with PostCSS and Autoprefixer. Configured `client/vite.config.ts` on port 5173 with proxy rules (`/api` and `/ws` to `127.0.0.1:8000`). Configured `tsconfig.json` with strict mode and `@/*` path mapping.
  - Tactical HUD Design System: Defined color palette (`obsidian`, `surface-glass`, `accent-idle #3B82F6`, `accent-listening #EF4444`, `accent-thinking #F59E0B`, `accent-speaking #10B981`, `hud-primary`, `hud-muted`), fonts (`Inter`, `JetBrains Mono`), and glassmorphism styling in `tailwind.config.js` and `src/index.css`.
  - Type Contracts & WebSocket Hook: Implemented `src/types/assistant.ts` with strict WebSocket contracts and `src/hooks/useAssistantSocket.ts` with exponential backoff reconnection (`Math.min(1000 * 1.5^retry, 15000)`), IPv4 address resolution (`ws://127.0.0.1:8000/ws` / Vite proxy fallback to prevent Windows IPv6 connection refusals), and clean state management.
  - Verification: `npm run build` compiled 0 errors, bundling `dist/` cleanly; Vite dev server tested and confirmed returning HTTP 200 on port 5173.
- **2026-10-27:** Phase 4 (Task 4.2) executed and verified:
  - Modular UI Components: Built `VoiceOrb.tsx` (4-state reactive visualizer with audio wave equalizer, rotating rings, and click-to-talk/interrupt), `ChatFeed.tsx` (streaming transcripts with role badges, timestamps, auto-scroll, and tool badges), `FileDropzone.tsx` (drag-and-drop multipart upload without manual Content-Type header, active document context card, and clear button), and `SystemHUD.tsx` (connection status, Groq model pill, quick OS action triggers for mute/screenshot/lock, due reminder alert banners, and tool execution log).
  - App Integration: Integrated into single-screen non-scrolling 3-column HUD viewport (`25% SystemHUD | 50% VoiceOrb & ChatFeed | 25% FileDropzone`) with strict flex constraints (`min-h-0 overflow-y-auto` internal scrolling) and `Ctrl+Space` push-to-talk shortcut.
  - Verification: `npm run build` completed with zero TypeScript errors and bundled production assets cleanly (`dist/assets/index-D4Li8AvP.js`, `dist/assets/index-BCMBgQnh.css`).
- **2026-10-27:** Phase 4 (Task 4.3) executed and verified:
  - Created root concurrent launcher `start_kairo.bat` with directory anchoring (`cd /d "%~dp0"`), system Python/NPM pre-flight checks, interactive port conflict resolution on 8000 and 5173 with filtered LISTENING sockets and tree taskkill (`taskkill /F /T /PID`), timed delays for TCP port release, independent titled console windows (`start "..." cmd /k`), and browser auto-launch (`http://localhost:5173`).
  - Completed all tasks across Phase 1, Phase 2, Phase 3, and Phase 4.
- **2026-10-27:** Post-Release Surgical Bug Fixes:
  - `server/tools/os_control.py`:
    - `lock_screen`: Set default `dry_run=False`, calling `ctypes.windll.user32.LockWorkStation()` directly in production and returning `"Screen locked successfully."`.
    - `take_screenshot`: Return string updated to `f"Screenshot captured and saved to '{filepath}'"` for exact path feedback.
  - `server/core/tts.py`:
    - Root cause resolved: Worker thread initializes COM via `comtypes.CoInitialize()` before `pyttsx3.init('sapi5')`.
    - Properties explicitly configured to `rate=180` and `volume=1.0`.
    - Wrapped speech in try/except resetting any lingering `_inLoop` state so interruption via `stop_speaking()` does not brick subsequent speech turns.
    - `stop_speaking()` drains all pending queue items and guards `self._engine.stop()` against COM errors.
    - Public API preserved: `speak()`, `stop_speaking()`, `is_speaking` (callable and boolean).
  - Verification: `server/test_tts.py` and `server/test_phase2.py` passed all checks with zero regressions.

- **2026-10-28:** Dynamic Multimodal Interaction, VAD, Barge-In, Native SAPI TTS, & Direct Tool Dispatch:
  - `server/core/tts.py`: Completely eliminated `pyttsx3` event-loop corruption by transitioning to direct Windows Native SAPI `SpVoice` via `comtypes.client.CreateObject("SAPI.SpVoice")`. Implemented instant speech kill via `voice.Speak("", 3)` (`SVSFPurgeBeforeSpeak`), fully enabling reliable multi-turn spoken dialogue.
  - `server/core/stt.py`: Implemented energy-based Voice Activity Detection (RMS threshold 350.0) with automatic silence detection (1.2s cutoff). Added a 13-frame (~400ms) pre-roll circular deque buffer to prevent first-syllable clipping, and a barge-in monitor with a 600ms acoustic echo grace window and 1200.0 RMS threshold across 3 frames.
  - `server/tools/os_control.py`: Updated `mute_volume(state: Optional[bool] = None)` to automatically toggle system mute state when called without arguments (`state=None`).
  - `server/core/llm.py`: Added explicit system prompt directives separating imperative tool actions from informational queries; reduced Groq completion temperatures to 0.1 for deterministic tool calling.
  - `server/main.py`: Implemented modality mirroring (voice input triggers audio TTS response; text input returns text-only without audio). Added `DIRECT_TOOL` WebSocket handler for instant LLM-bypassing hardware control, and registered threadsafe event loop callbacks for VAD auto-stop and barge-in.
  - Client HUD: Updated `client/src/types/assistant.ts`, `client/src/hooks/useAssistantSocket.ts`, `client/src/components/SystemHUD.tsx`, and `client/src/App.tsx` with `sendDirectTool` wiring for instant OS buttons (MUTE, SCREEN, LOCK).
  - Verification: `npm --prefix client run build` compiled with 0 TypeScript errors; `server/test_multimodal_vad.py` passed all 4 test suites.

- **2026-10-28:** Barge-In Calibration & Fast-Path OS Intent Router:
  - `server/config.py`: Calibrated `BARGE_IN_RMS_THRESHOLD` default to 450.0 (down from 1200.0, matching normal speech at conversational distances) and `BARGE_IN_FRAMES_REQUIRED` to 2 frames (~64ms) for instant responsiveness.
  - `server/core/stt.py`: Updated `stop_barge_in_monitor()` to only close the audio stream if still in `BARGE_IN_MONITOR` mode; if triggered into `LISTENING`, the audio stream and pre-roll buffers remain active without clipping or dropping user utterances.
  - `server/main.py`: Built `parse_imperative_os_command()` deterministic fast-path intent router supporting English and Hindi/Hinglish imperative actions (Screen Lock, Screenshot, Mute/Unmute toggle, Volume Set) with 0ms LLM latency, while protecting informational queries ("where are screenshots saved?", "how does screen lock work?") to route cleanly to Groq LLM. Updated `on_complete` callback to prevent overwriting `LISTENING` state during barge-in interruptions. Added `set_volume` to `DIRECT_TOOL_REGISTRY`.
  - Verification: `server/test_multimodal_vad.py` passed all 5 test suites; `npm --prefix client run build` compiled with 0 errors.

## Known Environment Notes (Windows)
- `pycaw` and SAPI5 (`pyttsx3`) inside background threads require `comtypes.CoInitialize()` before accessing Windows Core Audio / SAPI COM APIs.
- Python 3.14 on host: pre-built wheels for `PyAudio` are not distributed on PyPI; `sounddevice` with standard library `wave` is used and verified.
- Active Groq API key has access to `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo`.
- Always update this file after completing any task in `docs/TASKS.md`.
