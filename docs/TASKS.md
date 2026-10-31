# Implementation Roadmap & Task Checklist

## Phase 1: Backend Core & WebSocket Skeleton
- [x] **Task 1.1:** Initialize `server/requirements.txt` (`fastapi`, `uvicorn[standard]`, `websockets`, `groq`, `python-dotenv`, `pydantic`, `pyttsx3`, `SpeechRecognition`, `PyAudio`, `pycaw`, `comtypes`, `mss`, `Pillow`, `pypdf`, `python-docx`, `apscheduler`) and `server/config.py`.
- [x] **Task 1.2:** Build `server/main.py` with `/health` endpoint, CORS middleware, and `/ws` WebSocket connection manager supporting state broadcasts.
- [x] **Task 1.3:** Build `server/core/tts.py` using a background `threading.Thread` + `queue.Queue` worker around `pyttsx3` with a `stop_speaking()` interrupt method.

## Phase 2: Groq LLM Brain & OS Automation Tools
- [x] **Task 2.1:** Implement `server/tools/os_control.py` with safe functions: `set_volume(level)`, `mute_volume(state)`, `lock_screen()`, `take_screenshot()`, and `launch_app(app_name)`.
- [x] **Task 2.2:** Implement `server/core/llm.py` using `groq` SDK (`llama-3.3-70b-versatile`) with JSON tool schemas wired to `os_control.py`.
- [x] **Task 2.3:** Implement `server/core/stt.py` for microphone capture and Groq `whisper-large-v3-turbo` transcription, wired into the WebSocket `START_LISTENING` event.

## Phase 3: Universal File Reader & Smart Reminders
- [x] **Task 3.1:** Build `server/tools/file_reader.py` and `POST /api/upload` endpoint in `main.py` to extract text from `.pdf`, `.docx`, and code/text files into active session memory.
- [x] **Task 3.2:** Build `server/core/memory_db.py` (SQLite) and `server/tools/reminders.py` (`APScheduler`) to store natural language reminders and emit `REMINDER_ALERT` over WebSocket when due.

## Phase 4: React Vite Frontend HUD
- [x] **Task 4.1:** Scaffold `client/` with React + Vite + TypeScript + Tailwind CSS and build `src/hooks/useAssistantSocket.ts`.
- [x] **Task 4.2:** Build `VoiceOrb.tsx`, `ChatFeed.tsx`, `FileDropzone.tsx`, and `SystemHUD.tsx` adhering strictly to `docs/DESIGN.md`.
- [x] **Task 4.3:** Create root `start_kairo.bat` script to launch both FastAPI backend and Vite frontend concurrently.

## Post-Release Enhancements & Multimodal Upgrades
- [x] **Task 5.1:** Surgical bug fixes to OS control (`lock_screen` default, screenshot path feedback) and `tts.py` COM thread worker initialization.
- [x] **Task 5.2:** Dynamic multimodal interaction, energy-based VAD (auto-stop), barge-in interruption with acoustic echo guard, native SAPI SpVoice TTS, and direct OS tool dispatching.
- [x] **Task 5.3:** Barge-In calibration (450 RMS / 2 frames) and deterministic fast-path intent router for English/Hinglish OS actions with 0ms LLM latency.
- [x] **Task 5.4:** Production DSP audio pipeline (NumPy FFT 85Hz-3400Hz vocal bandpass, adaptive noise floor tracking, dynamic speaker bleed calibration), Whisper hallucination filter, and negation-safe app launch fast path.
- [x] **Task 5.5:** Audio chunk squeeze to 1D (`np.squeeze(chunk)`) in `compute_voice_band_ratio()` and CFFI callback exception guard in `server/core/stt.py`.
- [x] **Task 5.6:** Acoustic self-conversation loop prevention (zero pre-roll poisoning during `BARGE_IN_MONITOR`, 220ms room reverb drain, empty buffer on barge-in, calibrated thresholds: 800ms grace window / 1500.0 RMS min / 5 frames, and stop-word-safe lexical echo cancellation guard in `server/main.py`).
- [x] **Task 5.7:** VAD sensitivity calibration (RMS 180.0, voice ratio 0.52) and inactivity safety timeout (6.0s initial silence auto-close to IDLE) in `server/config.py` and `server/core/stt.py`.
- [x] **Task 5.8:** Runtime stability & event loop recovery (added `import time` & top-level crash recovery in `handle_user_command`, immediate `THINKING` state on VAD auto-stop, atomic buffer extraction in `stop_and_transcribe`, and unhandled async callback exception logger).
- [x] **Task 5.9:** UX & audio pipeline optimizations (re-ordered fast-path intent router before lexical echo guard, expanded screenshot regex for "ek screenshot", added 7.0s max recording ceiling, and clean spoken screenshot feedback).
- [x] **Task 5.10:** Barge-In sensitivity calibration (650.0 RMS, 3 frames, 1.35x bleed multiplier), adaptive speech silence separation (requiring vocal ratio and noise floor threshold during active speech), and LLM spoken verbosity guard (<2 concise sentences).
- [x] **Task 5.11:** Asynchronous non-blocking SAPI speech synthesis (`SVSFlagsAsync = 1`) and instant hardware audio output buffer purge (`SVSFPurgeBeforeSpeak = 2`, `flags = 3`) executed strictly inside the dedicated COM STA thread apartment.
- [x] **Task 5.12:** Non-blocking `stop_speaking()` with generational epoch tracking, zero caller event-loop blocking, and background STA hardware buffer purging.


## Phase 6: System Bridges & OS Integration
- [x] **Task 6.1:** Production-Grade Windows Native Toast Notification Bridge (`winotify` primary zero-latency engine, `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Kairo Assistant.lnk` AUMID registration, rate-limited burst queue with 600ms debouncing, secondary PowerShell WinRT XML fallback, non-blocking reminder alert triggers, and direct tool registry wiring).
