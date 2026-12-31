# Project Memory & Agent State Ledger

## Current Status
- **Active Phase:** Phase 7 (Screen Intelligence & Multimodal Vision Bridge)
- **Last Completed Task:** Task 7.5: Live Web Search & Knowledge Engine via Zero-Key ddgs (`05c2a3e`) — Phase 7 Complete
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

- **2026-10-28:** Production-Grade DSP Audio Pipeline & Intent Router Upgrade:
  - `server/core/stt.py` & `server/config.py`:
    - Replaced raw RMS thresholding with a 2-stage DSP Voice Activity Detector using NumPy Real FFT (`np.fft.rfft`). Computed vocal band energy ratio (85Hz–3400Hz) requiring $\ge 0.60$ ratio to reject low-frequency fan/AC rumble (<80Hz) and high-frequency clicks/clatter (>3500Hz).
    - Added adaptive ambient noise floor tracking (`0.95 * floor + 0.05 * rms`, clamped 15.0–250.0). Required signal $\ge \max(350.0, \text{floor} \times 3.0)$ and ratio $\ge 0.60$ for 2 consecutive frames before triggering speech capture.
    - Dynamic laptop speaker-bleed calibration in `BARGE_IN_MONITOR`: Measures peak speaker bleed during first 500ms grace window, requiring $\ge \max(650.0, \text{bleed} \times 1.75)$ and vocal ratio $\ge 0.65$ across 4 frames (~128ms) to interrupt TTS.
    - Whisper hallucination blacklist filter: Drops phantom noise transcriptions (*"thank you"*, *"thanks for watching."*, etc.) or inputs $< 2$ characters.
  - `server/main.py`:
    - Added top-level strict Negation Guard in `parse_imperative_os_command()` (`don't`, `not`, `never`, `mat`, `nahi`, `na`, `stop`) to prevent negated phrases from executing OS actions.
    - Added fast-path app launch supporting English and Hinglish commands (*"open chrome"*, *"notepad kholo"*, *"launch vs code"*, *"calculator chalu karo"*), routing to `launch_app` in `DIRECT_TOOL_REGISTRY`.
    - Added active mic recording cleanup on incoming WebSocket `TEXT_COMMAND` and `DIRECT_TOOL` messages.
  - `server/core/stt.py` (Audio Shape Squeeze & CFFI Exception Guard):
    - Added `np.squeeze(chunk).astype(np.float32)` at the beginning of `compute_voice_band_ratio()` to handle 2D `(512, 1)` sounddevice frames cleanly, preventing CFFI IndexError during live capture.
    - Wrapped `_audio_callback()` in a `try...except Exception as err:` block to safeguard against raw CFFI crashes.
  - Verification: `server/test_multimodal_vad.py` passed all 6 test suites including 1D and 2D sounddevice array shape compatibility tests; `npm --prefix client run build` compiled 0 errors.

- **2026-10-28:** Task 5.6: Acoustic Self-Conversation Loop Prevention & Lexical Echo Cancellation:
  - `server/config.py`: Calibrated barge-in constants (`BARGE_IN_GRACE_MS=800`, `BARGE_IN_RMS_MIN=1500.0`, `BARGE_IN_RMS_THRESHOLD=1500.0`, `BARGE_IN_FRAMES_REQUIRED=5`) to prevent false barge-in triggers from speaker output.
  - `server/core/stt.py`:
    - Zero Pre-Roll Poisoning: Prevented microphone audio frames from appending to `_preroll` while in `BARGE_IN_MONITOR` mode, preventing assistant TTS playback from contaminating the user speech buffer.
    - Post-Barge-In Acoustic Drain: In `_handle_barge_in()`, set `_buffer = []` (never prepending `_preroll` on barge-in) and initiated a 220ms reverb drain window (`_barge_in_drain_until = time.monotonic() + 0.22`), dropping lingering room reverb before opening speech capture.
    - Continuous Speaker Bleed Tracking: Maintained `_speaker_bleed_rms` decay tracking during `BARGE_IN_MONITOR`.
  - `server/main.py`:
    - Tracked `last_assistant_speech` dictionary with text and timestamp upon every TTS invocation.
    - Implemented stop-word-safe `is_acoustic_echo_of_assistant()` applying three layers:
      1. Substring match for normalized string length $\ge 8$.
      2. Content-word overlap $\ge 0.60$ across $\ge 2$ words after filtering common English `STOP_WORDS` (protecting legitimate short commands like *"What is the time?"* and *"Set volume to 50"* from false-positive discard).
      3. Verbatim 3-gram matching against normalized assistant text.
    - In `handle_user_command()`, discarded voice transcripts matching recent assistant speech within 30 seconds and reset state to `IDLE` without invoking Groq LLM or triggering speech synthesis loops.
  - Verification: `server/test_multimodal_vad.py` passed all 7 test suites; `npm --prefix client run build` compiled 0 errors.

- **2026-10-28:** Task 5.7: VAD Sensitivity Calibration & Inactivity Silence Timeout:
  - `server/config.py`:
    - Adjusted `VAD_RMS_THRESHOLD` default from `350.0` to `180.0` (matching normal conversational speech levels at 1-2 feet).
    - Adjusted `VAD_VOICE_RATIO_THRESHOLD` default from `0.60` to `0.52` (accommodating natural vocal variations).
    - Added `VAD_MAX_INITIAL_SILENCE_SECONDS: float = 6.0` safety timeout to prevent indefinite LISTENING hangs when no speech is detected.
  - `server/core/stt.py`:
    - Added `self._recording_start_time` tracking in `__init__()`, initialized in `start_recording()` and on barge-in transitions.
    - In `_handle_vad()`, added timeout check before speech detection: if elapsed recording time $\ge$ `VAD_MAX_INITIAL_SILENCE_SECONDS`, sets `_mode = "OFF"` and dispatches `_on_auto_stop` callback so server cleanly returns to `IDLE`.
    - In `stop_and_transcribe()`, ensured `_close_stream()` is always invoked cleanly even when `_buffer` is empty.
  - Verification: `server/test_multimodal_vad.py` passed all 7 suites (including VAD constants and 6.0s timeout assertion); `npm --prefix client run build` compiled with 0 errors.

- **2026-10-29:** Task 5.8: Runtime Stability & Event Loop Recovery:
  - `server/main.py`:
    - Added missing `import time` import, resolving `NameError: name 'time' is not defined` on line 300 during voice interaction echo checks.
    - Wrapped entire `handle_user_command()` pipeline in top-level `try...except Exception as e:` block logging full tracebacks via `logger.error(..., exc_info=True)` and guaranteeing UI state resets to `IDLE` on unexpected runtime errors.
    - Added immediate `await manager.set_state("THINKING")` in `_vad_auto_stop_cb()` and `_handle_vad_auto_stop()` before calling `stop_and_transcribe`, providing snappy UI feedback while Whisper inference is executing.
  - `server/core/stt.py`:
    - Implemented atomic buffer extraction in `stop_and_transcribe()`: copies and clears `self._buffer` under `self._lock` before invoking `_close_stream()`, passing `frames` directly to `_finalize_and_transcribe(frames)`. This prevents concurrent `STOP_LISTENING` clicks from racing with VAD silence auto-stops.
    - Added `_dispatch_async_callback(callback, name)` with a `future.add_done_callback` logger surfacing unhandled exceptions in background asyncio coroutines.
  - Verification: `server/test_multimodal_vad.py` passed all 7 suites (including atomic extraction & crash recovery checks); `npm --prefix client run build` compiled 0 errors.

- **2026-10-29:** Task 5.9: UX & Audio Pipeline Optimizations:
  - `server/main.py`:
    - Re-ordered `parse_imperative_os_command()` evaluation before the lexical echo guard in `handle_user_command()`. This ensures imperative hardware actions (volume, mute, lock, screenshot, app launch) are never blocked by lexical echo checks, while preserving echo cancellation for conversational LLM queries.
    - Expanded screenshot regex in `parse_imperative_os_command()` to match standalone `"screenshot"`, `"ek screenshot"`, and `"ek screenshot lo"`.
  - `server/config.py` & `server/core/stt.py`:
    - Added `VAD_MAX_RECORDING_SECONDS = 7.0` in `server/config.py`.
    - In `STTRecorder._handle_vad()`, added a 7.0s recording ceiling check while speech is detected (`total_elapsed >= settings.VAD_MAX_RECORDING_SECONDS`) to auto-stop recording and prevent ambient room noise from dragging audio capture out.
  - `server/tools/os_control.py`:
    - Updated `take_screenshot()` to return `"message": "Screenshot captured successfully."` alongside `"path"` and `"filepath"`, ensuring SAPI TTS speaks a clean feedback sentence instead of reading out the entire 150-character filesystem path.
  - Verification: `server/test_multimodal_vad.py` passed all 7 suites (including regex expansion, 7.0s ceiling, clean screenshot feedback, and fast-path priority assertions); `npm --prefix client run build` compiled 0 errors.

- **2026-10-29:** Task 5.10: Barge-In Sensitivity, Adaptive Ongoing Speech Separation, and LLM Verbosity Guard:
  - `server/config.py`:
    - Lowered `BARGE_IN_RMS_MIN` and `BARGE_IN_RMS_THRESHOLD` from `1500.0` to `650.0`, calibrated for natural voice interruption at conversational distances without shouting.
    - Reduced `BARGE_IN_FRAMES_REQUIRED` from `5` to `3` frames (~96ms) for immediate responsiveness.
  - `server/core/stt.py`:
    - Calibrated speaker bleed multiplier in `_handle_barge_in()` from `1.75` to `1.35`, cleanly rejecting laptop speaker output while allowing natural user speech to interrupt TTS.
    - Fixed speaker bleed tracking in `_handle_barge_in()`: removed `max(..., rms)` when `_barge_in_frame_count == 0` so that `_speaker_bleed_rms` decays exponentially (`_speaker_bleed_rms * 0.995`) rather than adopting incoming microphone RMS, which previously elevated `barge_threshold` above incoming speech and blocked barge-in from triggering.
    - Implemented adaptive ongoing speech separation in `_handle_vad()`: frames during active speech capture qualify as speech only if `rms >= max(VAD_RMS_THRESHOLD, noise_floor * 2.5)` and `voice_ratio >= VAD_VOICE_RATIO_THRESHOLD`. Low-level room noise or typing clicks now cleanly advance the 1.2s silence timer rather than extending recordings to the 7.0s ceiling.
  - `server/core/llm.py`:
    - Added `CONCISE SPOKEN RESPONSES` constraint to `SYSTEM_PROMPT` restricting direct spoken answers to strictly under 2 concise sentences unless a detailed explanation or list is explicitly requested.
  - `server/test_multimodal_vad.py`:
    - Updated barge-in sensitivity assertions (`BARGE_IN_RMS_MIN == 650.0`, `BARGE_IN_FRAMES_REQUIRED == 3`).
    - Added test for post-grace-window conversational barge-in transitions across 3 consecutive frames with 1.35x speaker bleed rejection.
    - Added tests for adaptive ongoing speech silence separation verifying that non-vocal audio frames correctly advance the silence counter to auto-stop while valid speech keeps listening active.
    - Added assertion for `CONCISE SPOKEN RESPONSES` and 2-sentence constraint in `SYSTEM_PROMPT`.
- **2026-10-30:** Task 5.11: Asynchronous SAPI Speech Synthesis and STA Hardware Audio Purge:
  - Root Cause Analysis:
    - In live testing, barge-in calls to `tts_worker.stop_speaking()` from the asyncio event loop or STT thread were attempting cross-thread COM calls to `self._voice.Speak("", 3)`, raising `_ctypes.COMError: CoInitialize has not been called` (or violating STA apartment marshaling rules), while the worker thread remained blocked in synchronous SAPI `Speak(payload, 0)`. As a result, the physical audio output buffer was never purged and completed playback to the end of the sentence.
    - Furthermore, in the initial implementation of the asynchronous wait loop, `_purge_done_event.clear()` was executed after `_interrupt_event.set()`, introducing a race condition where the STA thread purged and signaled completion before the caller cleared the event, forcing `stop_speaking()` to block for the full 500ms timeout on the event loop.
  - Architectural Fix in `server/core/tts.py`:
    - Defined SAPI SpeechVoiceSpeakFlags constants: `SVS_FLAGS_ASYNC = 1`, `SVS_PURGE_BEFORE_SPEAK = 2`, `SVS_FLAGS_PURGE = 3`.
    - Speech synthesis now uses non-blocking asynchronous playback: `self._voice.Speak(payload, SVS_FLAGS_ASYNC)`.
    - Added a responsive 20ms slicing wait loop in the STA worker thread running `self._interrupt_event.wait(timeout=0.02)` before checking `RunningState == 1`, preventing premature completion triggers and waking immediately on barge-in.
    - Synchronized `_needs_hardware_purge` under `self._lock` so `_execute_purge()` only calls SAPI `Speak("", SVS_FLAGS_PURGE)` when speech was physically active, avoiding 350ms DirectSound/WASAPI audio device flush penalties when interrupting idle or unvoiced queue items.
    - In `stop_speaking()`, `_purge_done_event.clear()` is called strictly under `self._lock` before `_interrupt_event.set()`, completely preventing missed purge signals. Enqueues `("purge", ...)` to wake `queue.get()` instantly with 0ms delay.
  - Verification:
    - `server/test_tts.py`: All 5 test suites passed with exit code 0 (`test_tts_playback` [3.08s runtime], `test_tts_interruption`, `test_lock_screen_signature_and_feedback`, `test_screenshot_path_feedback`, `test_rapid_interruptions_and_concurrency` [idle stop in 0.12ms, rapid interrupts at 0ms, 10ms, 30ms, 60ms delay, clean recovery]).
    - `server/test_multimodal_vad.py`: All 7 test suites passed cleanly with exit code 0.

- **2026-10-30:** Task 5.12: Non-Blocking stop_speaking & Generational Epoch Tracking:
  - Root Cause Analysis:
    - SAPI SpVoice `Speak("", SVS_FLAGS_PURGE)` synchronously purges DirectSound/WASAPI audio device buffers on Windows. While audio already streaming for >200ms purges in ~50ms, purging an audio device immediately after speech start (e.g. 5-50ms after `Speak`) encounters the Windows Core Audio stream initialization lock, taking ~300ms to 470ms to complete.
    - Because `stop_speaking()` previously waited synchronously on `_purge_done_event.wait(timeout=0.5)`, caller threads (such as the FastAPI asyncio event loop during live barge-in, or test threads) blocked for ~370ms, violating the strict non-blocking event-loop mandate in `docs/RULES.md` and failing `assert dur < 0.35` in rapid interruption tests.
  - Architectural Fix in `server/core/tts.py`:
    - Eliminated synchronous waiting from `stop_speaking()`. When called from external threads, `stop_speaking()` immediately drains `self._queue`, increments `self._generation += 1`, resets `self._is_speaking = False`, sets `self._interrupt_event`, and returns in <0.1ms without blocking the caller or asyncio event loop.
    - Implemented generational epoch tracking: Every utterance enqueued via `speak()` is stamped with `self._generation`. The worker thread verifies `item_gen == self._generation` before initiating speech. Any stale utterances enqueued prior to an interrupt are automatically dropped without firing `on_complete` or deadlocking.
    - Responsive 20ms slicing wait in the dedicated COM STA thread apartment unblocks instantly (0ms) upon `_interrupt_event.set()`, executing `self._voice.Speak("", SVS_FLAGS_PURGE)` in the background to cut off physical speaker audio immediately.
  - Verification:
    - `server/test_tts.py`: All 5 test suites passed with exit code 0 (`stop_speaking()` executed in 0.10ms idle, 0.10ms at 0ms, 0.08ms at 10ms, 0.08ms at 30ms, 0.08ms at 60ms, with clean recovery).
    - `server/test_multimodal_vad.py`: All 7 DSP and multimodal interaction suites passed cleanly with exit code 0.
- **2026-10-31:** Task 6.1: Production-Grade Windows Native Toast Notification Bridge:
  - `server/requirements.txt`:
    - Installed `winotify==1.1.0` in the active Python environment and pinned `winotify>=0.2.0`.
  - `server/tools/notifications.py`:
    - Implemented `ensure_aumid_registered() -> str`: Checks and creates `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Kairo Assistant.lnk` pointing to `start_kairo.bat` (or python executable) via base64 encoded PowerShell script and registers URL protocol via `winotify.Registry(app_id="Kairo.Desktop.Assistant")`.
    - Made `winotify.Notification` the primary zero-latency execution path, keeping the base64 PowerShell WinRT XML Toast script purely as a secondary fallback.
    - Implemented thread-safe `ToastDispatcher` worker thread (`Kairo-Toast-Dispatcher`) backed by `queue.Queue` with an enforced 600ms spacing between successive notifications, preventing banner overlap and Windows Action Center flooding.
    - Non-blocking calling latency: `send_toast_notification()`, `send_toast_notification_async()`, and `send_toast_tool()` enqueue immediately (measured 0.032ms, strictly < 50ms) without blocking callers.
  - `server/tools/reminders.py`:
    - Expired reminders feed into the rate-limited toast dispatcher concurrently with WebSocket `REMINDER_ALERT` events and SAPI vocal alerts.
  - `server/main.py`:
    - Registered `send_toast` and `notify` into `DIRECT_TOOL_REGISTRY` and wired fast-path intent router patterns.
  - Verification:
    - `server/test_multimodal_vad.py`: Test Suite 8 upgraded to verify `HAS_WINOTIFY is True`, primary engine `winotify`, Start Menu AUMID shortcut existence, sub-50ms dispatch latency (0.032ms), and 3-burst queue debouncing without deadlock (0.01ms). All 8 production test suites passed with exit code 0.
    - `npm --prefix client run build`: 0 TypeScript errors.
- **2026-11-01:** Task 6.2: Battery, Power & System Health Guard:
  - `server/requirements.txt`:
    - Added `psutil>=5.9.8` (psutil 7.2.2 verified operational).
  - `server/tools/system_health.py`:
    - Implemented `get_battery_status()` extracting percent, charging status, and remaining time with clean natural language messages and graceful desktop AC fallback.
    - Implemented `get_system_metrics()` capturing CPU utilization, RAM usage, available memory, and battery snapshot.
    - Implemented `HealthMonitorDaemon` background worker thread (`Kairo-Health-Monitor`) polling every 60s with state hysteresis:
      * Low battery (<20% unplugged): single toast and vocal warning.
      * Critical battery (<10% unplugged): urgent toast and critical vocal warning.
      * Overcharge (>=95% plugged): gentle toast reminder to unplug for battery longevity.
      * Prevents repeated alert spam while laptop remains in a given state.
  - `server/main.py`:
    - Registered `get_battery` and `system_status` in `DIRECT_TOOL_REGISTRY`.
    - Wired `system_health.start_health_monitor()` and `system_health.shutdown_health_monitor()` into FastAPI `lifespan`.
    - Added fast-path intent router rule 9 for battery and system status in English and Hinglish (`"battery"`, `"battery status"`, `"charge kitna hai"`, `"kitna charge hai"`, `"laptop charge"`, `"system status"`).
  - `server/core/llm.py`:
    - Added tool schemas for `get_battery_status` and `get_system_metrics` in `KAIRO_TOOLS` and wired them to `TOOL_REGISTRY`.
  - Verification:
    - `server/test_system_health.py`: All 5 test suites passed (telemetry extraction, system metrics, state hysteresis transitions, fast-path intent router matching across English/Hinglish, and daemon thread lifecycle).
    - `server/test_multimodal_vad.py`: All 8 production audio, VAD, barge-in, router, and toast suites passed with exit code 0.
    - `npm --prefix client run build`: 0 TypeScript errors.
- **2026-11-01:** Task 6.2 Production Bugfix: Balanced Calibration & Import Normalization:
  - `server/main.py` & `server/tools/system_health.py`:
    - Injected path anchoring before importing project modules to normalize imports across direct execution, subpackages, and test harnesses. Fixed 3-level parent resolution (`.parent.parent.parent`) when `"tools"` in `__file__` so `PROJECT_ROOT` cleanly resolves to repo root and `SERVER_DIR` to `server/`.
    - Added package-safe fallback imports (`try: from core... except ModuleNotFoundError: from server.core...`) in `server/tools/system_health.py`.
  - `server/config.py` & `server/core/stt.py`:
    - Calibrated barge-in defaults: `BARGE_IN_RMS_MIN = 850.0`, `BARGE_IN_RMS_THRESHOLD = 850.0`, `BARGE_IN_FRAMES_REQUIRED = 4` (~128ms).
    - Updated speaker bleed multiplier to `1.65x` (`max(BARGE_IN_RMS_MIN, _speaker_bleed_rms * 1.65)`), eliminating self-interrupts at 40-50% speaker volume while remaining sensitive to deliberate conversational speech.
  - `server/main.py` (`is_acoustic_echo_of_assistant`):
    - Added single-token tail protection using EXACT set membership in `asst_tokens` (excluding common stop words) evaluated *before* phrase substring match, preventing substring false drops of legitimate single words (e.g. 'no' from 'notification', 'charging' from 'discharging') while reliably catching true single-word echoes ('percent', 'charging' when verbatim).
  - `server/tools/system_health.py` (`get_system_metrics`):
    - Rounded CPU, RAM, and available memory to clean integers for natural SAPI spoken cadence (`"CPU is at {round(cpu_pct)}%, RAM is at {round(ram_pct)}% with {round(ram_avail_gb)}GB available. {bat['message']}"`).
  - `task_6_2_bugfix_plan.md`:
    - Documented balanced specifications, verification matrix, and architecture rationale.
  - `server/main.py` (Fast-Path Volume Intent Router):
    - Expanded volume regex `vol_match = re.search(r"\b(?:set\s*(?:the\s+|system\s+|master\s+|sound\s+)?volume\s*(?:to\s*)?(\d+)|volume\s*(\d+))\b", clean)` to match volume commands containing qualifiers like "set system volume to 40", resolving an `AssertionError` in `test_phase2.py` where requests were incorrectly routed to the LLM.
  - Verification:
    - `server/test_system_health.py`: Passed all 5 test suites including clean integer spoken audio formatting assertions.
    - `server/test_multimodal_vad.py`: Passed all 8 production test suites with updated barge-in calibration (850 RMS, 4 frames, 1.65x multiplier), exact single-token echo tests ('percent' -> True, 'no' -> False), single-word >=8 char false-match prevention ('charging' -> False for 'discharging'), and fast-path volume qualifiers.
    - `server/test_phase2.py`: All Phase 2 OS control, Groq LLM tool calling, Groq Whisper STT, and WebSocket E2E verification checks passed cleanly.
    - `server/test_phase3.py`: All Phase 3 Universal file reader, SQLite WAL history, timezone awareness, APScheduler triggers, and REST/WebSocket E2E checks passed cleanly with 0 database residue.
    - `server/test_tts.py`: All 5 SAPI TTS, lock screen signature, screenshot feedback, and rapid interruption stress tests passed cleanly.
    - `npm --prefix client run build`: Bundled production client assets with 0 errors.
- **2026-11-02:** Task 6.3: Live Hardware Video Testing Hardening & Acoustic Calibration:
  - `server/config.py`:
    - Elevated `BARGE_IN_RMS_MIN = 1100.0` and `BARGE_IN_RMS_THRESHOLD = 1100.0`, preventing self-interrupts from 1054.2 RMS spikes observed on loud SAPI syllables ('TWENTY', 'PERCENT') at 46% laptop volume, while preserving user voice sensitivity (1300-2500+ RMS). Retained `BARGE_IN_FRAMES_REQUIRED = 4`.
  - `server/tools/system_health.py`:
    - Formatted `get_system_metrics()` to open with continuous vocal power: `msg = f"System status report: CPU is at {round(cpu_pct)}%, RAM is at {round(ram_pct)}% with {round(ram_avail_gb)}GB available. {bat['message']}"`. This ensures robust speaker bleed calibration during the 800ms grace window.
  - `server/main.py` (`is_acoustic_echo_of_assistant` & `handle_user_command`):
    - Hardened reminder echo cancellation: when `is_reminder_intent` is True (`remind`, `reminder`, `alarm`, `timer`, `yad`, `yaad`), exact substring matching (`len >= 8`) and 3-gram matching remain fully active to drop verbatim assistant reminder feedback, while ONLY the fuzzy 60% content-word overlap check is bypassed. This prevents genuine follow-up commands like "This time set the reminder for 10 seconds" from being falsely discarded while guarding against infinite echo loops.
  - `server/core/stt.py`:
    - Expanded `WHISPER_HALLUCINATIONS` blacklist with silence mistranscriptions: `"who's live"`, `"who's live."`, `"who is live"`, `"23%."`, `"23%"`.
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_multimodal_vad.py`: 8/8 test suites passed including 1100.0 RMS barge-in calibration, all 17 Whisper hallucination cases, and hardened reminder echo bypass assertions.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.
- **2026-11-02:** Task 6.4: Acoustic Barge-In RMS Cushion & Reminder 3-Gram Echo Fix:
  - `server/config.py`:
    - Elevated `BARGE_IN_RMS_MIN = 1250.0`, `BARGE_IN_RMS_THRESHOLD = 1250.0`, and `BARGE_IN_FRAMES_REQUIRED = 5` (~160ms), successfully absorbing 1114.5 RMS TTS syllable spikes observed at 46% volume.
  - `server/tools/system_health.py`:
    - Replaced literal '%' with the spoken word 'percent' (`{round(cpu_pct)} percent`, `{round(ram_pct)} percent`) in `get_system_metrics()`.
  - `server/main.py` (`is_acoustic_echo_of_assistant`):
    - Normalized '%' to ' percent ' in user and assistant text before punctuation stripping, ensuring consistent phonetic matching.
    - Wrapped the 3-gram echo check inside `if not is_reminder_intent:`, ensuring follow-up reminder commands (e.g. "This time set a reminder for 10 seconds to drink water") are not dropped due to shared context phrases like "to drink water".
    - Enforced exact full-phrase matching (`norm_user == norm_asst`) for reminders to prevent verbatim speaker echo loops.
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_multimodal_vad.py`: 8/8 test suites passed (1250 RMS, 5 frames, 3-gram reminder bypass, exact full-phrase loop drop, and % normalization).
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-02:** Task 6.5: Groq Tool Calling 400 Fallback & Router Punctuation/Telemetry Hardening:
  - `server/core/llm.py`:
    - Updated `SYSTEM_PROMPT` with strict rules:
      * `STRICT TOOL CALL FORMAT`: Forbids raw XML tags, markdown blocks, or text prefixes like `<tool_call>` or `call:`, enforcing native API function calling structure.
      * `SPOKEN NUMBERS & TELEMETRY`: Mandates whole integer percentages (e.g. '29 percent' instead of '28.7%') and prohibits decimal percentages in spoken responses.
    - Wrapped Groq Chat Completion call in `try...except BadRequestError`. On tool validation error (e.g., model outputting `<tool_call>` or unregistered function names), catches the 400 and retries once with an explicit anti-hallucination system notice (`"CRITICAL NOTICE: A tool execution error occurred... The requested action WAS NOT performed... State in one brief sentence that the action could not be completed and ask the user to repeat the command"`). This prevents technical JSON error dumps and eliminates false completion claims for unexecuted actions (reminders, volume, app launch).
  - `server/main.py` (`parse_imperative_os_command`):
    - Stripped trailing punctuation (`clean = re.sub(r"[?!.]+$", "", text.lower().strip()).strip()`) so questions like `"system status?"`, `"battery status?"`, and `"battery kitni hai?"` match fast-path regex without regex boundary failure.
    - Added educational question guard (`re.search(r"\b(how|why)\s+(?:does|do|is|are|can)\b|\bhow\s+to\b|\bexplain\b", clean)`): ensures explanatory queries (e.g. `"How does a battery work?"`, `"Why does a battery discharge?"`) bypass fast-path and route cleanly to the LLM.
    - Added dedicated fast-path patterns for standalone and conversational CPU, RAM, and memory telemetry (`cpu usage`, `ram usage`, `memory usage`, `system status`, `system health`, `system metrics`, `tell me system status`) routing to `system_status`.
    - Added battery telemetry patterns (`battery`, `battery status`, `battery percentage`, `battery level`, `laptop charge`, `charge kitna hai`, `battery kitni hai`, etc.) with educational term exclusion routing directly to `get_battery`.
  - `server/test_phase2.py`:
    - Passed `history=[]` in `test_groq_llm` to ensure unit test isolation and prevent database chat history pollution from interfering with tool execution checks.
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed (added punctuation, conversational questions, and educational bypass assertions).
    - `server/test_multimodal_vad.py`: 8/8 test suites passed (added educational query bypass tests, punctuation telemetry routing checks, and system prompt rule assertions).
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-03:** Task 6.6: Whisper STT Context Biasing & Phonetic Tolerance Hardening:
  - `server/core/stt.py`:
    - Defined `WHISPER_CONTEXT_PROMPT: str = "Kairo, system status, battery percentage, screenshot, reminder, volume, mute, lock screen, CPU, RAM, drink water."`.
    - In `STTRecorder._finalize_and_transcribe(frames)`: passed `prompt=WHISPER_CONTEXT_PROMPT` to Groq Whisper STT API (`client.audio.transcriptions.create`), anchoring the decoder vocabulary to assistant commands and eliminating acoustic drift/hallucinations during low-energy speech tails (e.g. preventing "system status" from transcribing as "system set us").
  - `server/main.py` (`parse_imperative_os_command`):
    - Added phonetic slurs and common mishearings (`stats`, `set\s*us`) into the fast-path system telemetry regex:
      `r"\b(?:system\s*(?:status|stats|state|set\s*us|health|metrics|report)|cpu\s*(?:usage|utilization|status|percentage|percent|load)|(?:ram|memory)\s*(?:usage|utilization|status|percentage|percent|available|left))\b"`.
    - Ensured queries with leading filler words ("and the system set us", "system set us?", "and please tell me system status") cleanly match the fast-path telemetry router with 0ms LLM latency.
  - `server/test_system_health.py`:
    - Added test assertions for `"and the system set us"`, `"system set us?"`, `"system stats"`, and `"and please tell me system status"` routing to `system_status`.
  - `server/test_multimodal_vad.py`:
    - Added unit test asserting `stt_recorder._finalize_and_transcribe()` injects `WHISPER_CONTEXT_PROMPT` into Groq Whisper STT API call kwargs.
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_multimodal_vad.py`: 8/8 test suites passed.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-03:** Task 6.7: Decouple Telemetry Metrics (Granular CPU & RAM Tools and Fast-Path Routing):
  - `server/tools/system_health.py`:
    - Implemented granular telemetry extraction functions `get_cpu_status()` and `get_ram_status()`.
    - Formatted focused, single-purpose spoken messages (`"CPU is at {round(cpu_pct)} percent."`, `"RAM is at {round(ram_pct)} percent with {round(ram_avail_gb)}GB available."`).
    - Added tool wrappers `cpu_status_tool()` and `ram_status_tool()`.
    - Preserved `get_system_metrics()` and `system_metrics_tool()` for full concatenated system health reports.
  - `server/main.py`:
    - Registered `"get_cpu": system_health.cpu_status_tool` and `"get_ram": system_health.ram_status_tool` into `DIRECT_TOOL_REGISTRY`.
    - Decoupled `parse_imperative_os_command()` into distinct priority branches:
      * CPU: `r"\b(?:cpu\s*(?:usage|utilization|status|percentage|percent|load)|(?:kitna\s+)?cpu\s*usage)\b"` -> `get_cpu`
      * RAM: `r"\b(?:(?:ram|memory)\s*(?:usage|utilization|status|percentage|percent|available|left)|(?:kitna\s+)?(?:ram|memory)\s*usage)\b"` -> `get_ram`
      * Full system: `r"\b(?:system\s*(?:status|stats|state|set\s*us|health|metrics|report))\b"` -> `system_status`
      * Battery: `r"\b(?:battery(?:\s*(?:status|percentage|percent|level|kitni\s*hai|kya\s*hai|life|check))?|(?:kitna\s+)?(?:battery\s+)?charge(?:\s*kitna\s*hai)?|laptop\s+charge)\b"` -> `get_battery`
    - Cleaned up redundant `|\?$` from informational questions regex.
  - `server/core/llm.py`:
    - Added `get_cpu_status` and `get_ram_status` schemas to `KAIRO_TOOLS` and wired to `TOOL_REGISTRY`.
    - Clarified `SYSTEM_PROMPT` to explicitly require snake_case tool names without spaces (`set_volume`, `lock_screen`, etc.).
  - `server/core/stt.py`:
    - Updated stale docstring in `start_barge_in_monitor()` from 500ms to 800ms calibration grace window.
  - `server/test_system_health.py`:
    - Removed dead variable `alerts_triggered = []`.
    - Added unit tests for `get_cpu_status()` and `get_ram_status()`.
    - Updated fast-path router tests to assert `"cpu usage?"` -> `get_cpu` and `"ram usage?"` -> `get_ram`.
  - `server/test_multimodal_vad.py`:
    - Verified `"get_cpu"` and `"get_ram"` in `DIRECT_TOOL_REGISTRY`.
    - Updated router test assertions to match decoupled tools.
  - `server/test_phase3.py`:
    - Added `history=[]` in reminder tool test to prevent dirty database chat history from polluting LLM inference.
    - Extended WebSocket document query timeout with `continue` on `TimeoutError` to absorb transient network latency.
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_multimodal_vad.py`: 8/8 test suites passed.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-03:** Task 6.8.1: Ghost Barge-In Speech-Tail Reverb Lockout:
  - `server/core/stt.py`:
    - Added `_tts_speech_end_time` and `_barge_in_lockout_ms: float = 200.0` in `STTRecorder.__init__()`.
    - Added threadsafe `@property def speech_detected(self) -> bool`.
    - Guarded `_handle_barge_in()` against triggering during active acoustic drain/lockout windows (`if time.monotonic() < self._barge_in_drain_until: return`).
    - Hardened `stop_barge_in_monitor()`:
      * If `self._mode == "BARGE_IN_MONITOR"`, sets `_mode = "OFF"` and closes stream.
      * If `self._mode == "LISTENING"` and `not self._speech_detected` (false ghost barge-in caused by TTS speech-tail reverberation), forces `_mode = "OFF"`, purges `self._buffer`, and closes stream.
      * Engages a 200ms acoustic lockout timer `self._barge_in_drain_until = time.monotonic() + 0.20` upon TTS completion to reject lingering room reflections.
  - `server/main.py`:
    - In both TTS `on_complete` callbacks, checked `stt_recorder.speech_detected`; if False or if assistant was in `SPEAKING` state, strictly broadcasts `IDLE` state to reset the UI.
  - `server/test_multimodal_vad.py`:
    - Verified `stop_barge_in_monitor()` forces mode to `OFF` when `speech_detected == False`, and preserves `LISTENING` mode when `speech_detected == True`.
  - Verification:
    - `server/test_multimodal_vad.py`: 8/8 test suites passed.
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-04:** Task 6.8.2: CPU Cold-Start Telemetry Baseline & Fallback:
  - `server/tools/system_health.py`:
    - Primed `psutil.cpu_percent(interval=None)` immediately at module load so the OS system CPU counter baseline begins tracking ticks at process start.
    - In both `get_system_metrics()` and `get_cpu_status()`, added fallback logic: if `cpu_pct < 0.5` (which would evaluate/round to 0 percent in spoken output), takes an immediate 100ms sample `cpu_pct = psutil.cpu_percent(interval=0.1)`. Normal calls remain 0ms non-blocking (`interval=None`), while cold-start or sub-tick calls capture active runtime utilization and never report 0 percent.
    - Primed baseline inside `start_health_monitor()` when FastAPI `lifespan` initiates.
  - `server/test_system_health.py`:
    - Asserted active system returns `metrics["cpu_percent"] >= 0.5` and `cpu_data["cpu_percent"] >= 1` with no `"CPU is at 0 percent"` messages.
    - Added unit tests with `unittest.mock.patch` validating cold-start fallback (0.0 -> 0.1s sample), sub-0.5% fallback (0.4 -> 0.1s sample), and normal path 0ms latency preservation (15.0 -> no fallback).
  - Verification:
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_multimodal_vad.py`: 8/8 test suites passed.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-11-04:** Task 6.8.3: Intent Router Hardening & Phonetic Tolerance:
  - `server/main.py`:
    - Evaluated dedicated Pure Stop / Dismissal Intent before the Negation Guard, matching `"stop"`, `"stop speaking"`, `"stop talking"`, `"stop it"`, `"kairo stop"`, `"cancel"`, `"chup"`, `"chup ho jao"`, `"chup raho"`, `"bas"`, `"bas karo"`, `"ruk jao"`, `"ruk ja"`, `"shut up"`, `"quiet"` and immediately halting TTS (`stop_speaking()`), closing barge-in monitor (`stop_barge_in_monitor()`), and broadcasting `IDLE` state with 0ms LLM latency and zero verbal feedback.
    - Expanded Mute / Unmute regex to capture Whisper phonetic slurs (`"mu to volume"`), explicit Hindi/English mute commands (`"mute karo"`, `"mute kar do"`, `"volume mute"`, `"mute volume"`, `"mute the volume"`, `"awaaz band"` enforcing `state=True`), and explicit unmute commands (`"unmute"`, `"unmute volume"`, `"unmute the volume"`, `"unmute karo"`, `"unmute kar do"`, `"awaaz chalu"` enforcing `state=False`), while preserving standalone `"mute"` toggle (`state=None`).
    - Registered `"stop_assistant"` in `DIRECT_TOOL_REGISTRY`.
  - `server/core/stt.py`:
    - Updated `WHISPER_CONTEXT_PROMPT` to `"Kairo, system status, battery percentage, screenshot, reminder, volume, mute volume, unmute, lock screen, CPU, RAM, drink water."` to eliminate Whisper token drift to `"mu to volume"`.
  - `server/core/llm.py`:
    - Audited `mute_volume` JSON tool schema in `KAIRO_TOOLS`: removed `"required": ["state"]` and permitted `["boolean", "null"]` to eliminate Groq API HTTP 400 Bad Request schema validation failures.
  - `server/tools/os_control.py`:
    - Added defensive type coercion in `mute_volume()` for stringified boolean values and added `stop_assistant()` handler.
  - Verification:
    - `server/test_multimodal_vad.py`: 8/8 production test suites passed.
    - `server/test_system_health.py`: 5/5 test suites passed.
    - `server/test_phase2.py`: All checks passed.
    - `server/test_phase3.py`: All checks passed with 0 database residue.
    - `server/test_tts.py`: All checks passed.
    - `npm --prefix client run build`: 0 TypeScript errors.

- **2026-12-14:** Pre-Phase 7 Hygiene Hotfix (`16d5f02`):
  - `server/test_tts.py`: Updated stale `test_screenshot_path_feedback()` assertion to validate `res["message"] == "Screenshot captured successfully."` and verify `res["path"]` exists on disk.
  - `server/core/stt.py`: Appended `"uploaded file, document, PDF"` to `WHISPER_CONTEXT_PROMPT` while keeping all 12 existing assistant terms intact.
  - `server/test_multimodal_vad.py`: Added assertions in Test Suite 4 confirming `"uploaded file"`, `"document"`, and `"PDF"` are present in `WHISPER_CONTEXT_PROMPT`.
  - Verification: `server/test_tts.py` (5/5 tests) and `server/test_multimodal_vad.py` (8/8 suites) passed on host Windows environment with exit code 0.

- **2026-12-14:** Task 7.1: In-Memory Screen Vision Pipeline (`b069760`):
  - `server/tools/screen_vision.py`: Implemented `capture_screen_base64(max_width=1280, quality=80)` with zero disk I/O using `mss.MSS()` (`BGRX` -> `RGB`), `PIL.ImageGrab.grab(all_screens=False)` fallback, `Image.preinit()` codec warmup, aspect-ratio `LANCZOS` downscaling (never upscaling), and JPEG `BytesIO` encoding without `optimize=True`.
  - `server/test_screen_vision.py`: Created live capture and mocked unit suite (5/5 tests passed, steady-state ~55–66ms on host, zero files written to `server/storage/screenshots/`). Verified live Groq vision capability on `qwen/qwen3.8-27b`.

- **2026-12-14:** Task 7.2: Dual-Model Configuration & Groq Vision Inference Dispatcher (`c53a8a1`):
  - `server/config.py`: Switched default `GROQ_MODEL` to `"openai/gpt-oss-120b"` for primary tool calling/reasoning and added `GROQ_VISION_MODEL` defaulting to `"qwen/qwen3.8-27b"`.
  - `server/core/llm.py`:
    - Added `_sanitize_spoken_text()` stripping closed/truncated `<think>` blocks, code fences, `#` headings, bullet prefixes, and inline markdown for clean SAPI5 TTS output.
    - Added stateless `GroqBrain.process_vision_message(prompt, data_uri, max_tokens=300)` sending isolated multimodal payloads to `self.vision_model` with explicit error fallbacks (`_VISION_EMPTY_ERROR`, `_VISION_API_ERROR`).
    - **Plain-Text History Isolation Rule:** `process_vision_message()` and `analyze_screen_tool()` never persist `image_url` or base64 data into SQLite (`memory_db`) or `GroqBrain` conversation history, preventing HTTP 400 crashes on subsequent text-only `openai/gpt-oss-120b` turns.
    - Registered `analyze_screen` (nullable `question`) in `KAIRO_TOOLS`/`TOOL_REGISTRY` returning `status="error"` on capture, empty, or vision API failures and omitting `base64_image`/`data_uri` from tool outputs; updated `SYSTEM_PROMPT` to separate `take_screenshot` vs `analyze_screen`.
  - Verification: `server/test_screen_vision.py` (9/9), `server/test_multimodal_vad.py` (8/8), `server/test_phase2.py`, `server/test_phase3.py` (0 DB residue), and live 2-turn dual-model probe all passed.

- **2026-12-14:** Known Deferred Follow-Ups (Post-Task 7.2):
  - Frontend HUD (`client/src/App.tsx` and `client/src/components/SystemHUD.tsx`) still hardcodes `modelName="qwen/qwen3.8-27b"` (queued for Task 7.3).
  - Advisory in `server/core/tts.py`: `_worker_loop` calls `_execute_purge()` while holding non-reentrant `self._lock` if `item_gen < self._generation` triggers after dequeue (rare race; untouched out of scope).
  - `docs/RULES.md` still contains the legacy `llama-3.3-70b-versatile` constraint note.

- **2026-12-15:** Task 7.3: Fast-Path Vision Router & Dual-Model HUD Sync (`6312dd7`):
  - `server/main.py`: Added 1-hop fast-path screen vision rules (`analyze_screen`) in `parse_imperative_os_command()` routing directly to `screen_vision.capture_screen_base64()` + `groq_brain.process_vision_message()` (live 1-hop baseline `~2.2–2.5s` steady-state, 1 Groq POST), persisting plain-text turns in `memory_db`, and extracting shared `_format_hud_tool_detail()` & `_deliver_assistant_response()`.
  - `client/src/App.tsx` & `client/src/components/SystemHUD.tsx`: Synced Brain Model pill to `"gpt-oss + qwen3.8"` with `min-w-0` truncation and full-model hover tooltip (`Primary: openai/gpt-oss-120b | Vision: qwen/qwen3.8-27b`).
  - `server/test_screen_vision.py`: Expanded from 9 to 11/11 tests (`test_fast_path_vision_router`, `test_fast_path_vision_execution_and_memory_isolation`).

- **2026-12-15:** Task 7.4: Live Voice Vision Hardening & Regression Fixes (`050d4a0`):
  - `server/main.py`: Evaluated Telemetry (`get_cpu`, `get_ram`, `system_status`, `get_battery`) ahead of Vision, tightened Pattern 4 (`_vision_noun_or_state`) so meta queries like `"what happens on the screen"` bypass fast-path vision, and gated fast-path voice vision with `_should_discard_voice_echo()` while keeping `stop_assistant` and OS fast-path tools exempt.
  - `server/core/llm.py` & `server/core/stt.py`: Added `NEGATIVE COMMAND:` rule in `SYSTEM_PROMPT`, `take_screenshot_tool()` wrapper stripping `path`/`filepath` from LLM context (keeping `os_control.take_screenshot()` intact), English-only SAPI5 output lock in `process_vision_message()`, and vision/Hinglish phrases (`what is on my screen, analyze screen, mere screen par kya hai, screen mat dekho`) in `WHISPER_CONTEXT_PROMPT`; updated `test_multimodal_vad.py` and `test_screen_vision.py`.
  - `client/src/components/SystemHUD.tsx`: Switched HUD badge container to `grid-cols-1 2xl:grid-cols-2` for narrow-viewport stacking; verified across live host, browser, and voice tests.

- **2026-12-15:** Known Deferred Follow-Ups (Post-Task 7.4):
  - Speaker-bleed self-barge-in during TTS (`RMS ~2292, Ratio ~2.92` without headphones) and STT single/repeated-character junk leaks (`'I.'`, `'A. A. A. A.'`) not caught by fixed hallucination phrases.
  - Occasional Groq Vision API queue/retry latency spike (`~36.8s` observed once vs `~2.2–2.5s` normal steady-state).
  - Missing repo `README.md`.
  - Advisory in `server/core/tts.py`: `_worker_loop` calls `_execute_purge()` while holding non-reentrant `self._lock` if `item_gen < self._generation` triggers after dequeue (rare race; untouched out of scope).
  - Phase 8 UI redesign target: lightweight Neural Hub hybrid layout (real Kairo modules + permanent live transcript panel, no GPU-heavy 3D lag).

- **2026-12-17:** Task 7.5: Live Web Search & Knowledge Engine (`05c2a3e`) — Phase 7 Complete:
  - Implementation & verified `ddgs==9.16.1` (`primp==2.0.2`) API contract: Pinned `ddgs>=9.0.0` in `server/requirements.txt`; built `server/tools/web_search.py` using `from ddgs import DDGS` with constructor `DDGS(timeout=6)` and `client.text(query=..., max_results=...)`, clamping `max_results` to `1..3`, stripping HTML/markdown/URLs/noise, extracting clean domain `source` labels, and handling CGNAT `202 Ratelimit` / `RatelimitException` / `TimeoutException` / empty queries cleanly. Registered `web_search` in `KAIRO_TOOLS` & `TOOL_REGISTRY` (`server/core/llm.py`) with concise 2-sentence plain English / zero-URL / no-raw-domain rules, `NEGATIVE COMMAND:` search exclusions, spoken output sanitization, and plain-text-only `memory_db` persistence. Added compact `web_search` HUD formatting (`_format_hud_tool_detail`) in `server/main.py` and verified via `test_web_search.py` (4/4), `test_screen_vision.py` (11/11), `test_multimodal_vad.py` (8/8), host `test_tts.py`, `test_phase2.py`, `test_phase3.py`, and live voice/browser testing.
  - Live Voice Verification Findings: Observed `~6.6–10.5s` end-to-end latency from zero-key multi-engine metasearch (retained intentionally for CGNAT rate-limit resilience), and replaced the initial `^`-anchored prefix check in `parse_imperative_os_command()` with an unanchored explicit search-verb guard (protecting screen-vision and `"google chrome"` / `"open chrome"` launches) after Whisper misheard `"Hey Kairo"` as `"Hairo, search mobile battery price."` / `"A Kairo, search battery price."`.
  - Phase 7 Status & Remaining Post-Phase 7 Candidates: Phase 7 code is complete; open candidates remain `README.md`, `docs/ARCHITECTURE.md` refresh, STT single/repeated-character junk & speaker-bleed self-barge-in hardening, `server/core/tts.py` `_execute_purge()` lock advisory, and Phase 8 Neural Hub UI redesign.

- **2026-12-19:** Pre-Phase 8 Pass A & Pass B Completed (Repo Ready for Phase 8):
  - Pre-Phase 8 Pass A (`867c3b0`): Fixed TTS stale-generation lock handling in `server/core/tts.py` by extracting `_take_purge_state_locked()` and executing SAPI hardware purges via `_execute_hardware_purge()` outside non-reentrant `self._lock`; added Unicode-safe `is_whisper_junk()` (`_tokenize_transcript()` retaining Unicode L/N/M marks, filtering empty/symbol-only/single-letter/repeated short-token noise while exempting `no`/`yes`/`ok`) in `server/core/stt.py`; added bounded TTS-onset barge-in guard (500ms onset blanking bounded by 1200ms startup wait via `_tts_onset_pending`/`_tts_onset_time`).
  - Pre-Phase 8 Pass B: Refreshed `docs/ARCHITECTURE.md` from Phase 1 to the verified Phase 7 + Pass A architecture and created root `README.md`. Repo is now ready for Phase 8 (Neural Hub UI redesign).

- **2026-12-23:** Phase 8: Neural Hub Hybrid UI Redesign Completed (Option 1B + Option 2B):
  - Backend (Option 1B): Added read-only `GET /api/metrics` (`MetricsResponse`) in `server/main.py` running `await asyncio.to_thread(system_health.get_system_metrics)` with honest `null` fields on errors and `has_battery: false` / `battery_*: null` on AC-only desktops. Added `test_api_metrics_endpoint()` in `server/test_system_health.py` (6/6 passed). WebSocket handlers and all core/tool modules untouched.
  - Frontend (Option 2B): Replaced the 3-column tactical HUD with a zero-blur obsidian neural grid desktop hub (`#060B14`, cyan `#22D3EE` / violet `#8B5CF6`, GPU-only `transform`/`opacity` animations). Added `TopTelemetryBar`, `NavRail` (`Hub`/`Tools`/`Docs`/`Activity`), `NeuralHubStage` (6 smart clickable module cards with near-solid opaque fill and SVG trace layer locked in a shared `relative w-full h-full max-h-[600px]` wrapper), redesigned `VoiceOrb`, `ToolsPanel` (`grid-cols-2 xl:grid-cols-3` whitelisted app launchers), `ActivityPanel`, `TranscriptDock` (permanent right dock with Paperclip upload and input reset), visibility-aware 5s `useSystemMetrics` hook with `AbortController`, and shared `useDocumentContext` hook (`"Document context cleared."`). Deleted superseded `client/src/components/SystemHUD.tsx`. Preserved `useAssistantSocket.ts` untouched and shared `handleVoiceAction` (`SPEAKING` → `stopSpeaking()`, `LISTENING` → `stopListening()`, `IDLE` → `startListening()`, `THINKING` ignored) across `Ctrl+Space` (global, `e.repeat`-guarded) and UI controls.
  - Verification: `npm --prefix client run build` passed (0 errors), `python server/test_system_health.py` passed (6/6), and live browser + voice testing verified Paperclip same-file re-upload, `Tools` direct dispatch, manual `SPEAKING` interrupt, and `THINKING` guard.

- **2026-12-29:** Phase 8.5: Neural Hub Lighting Fix & Zero-Lag Visual Overhaul (plus Post-Phase 8 Continuity):
  - Post-Phase 8 hotfixes recorded for ledger continuity: `64dcab3` (`fix(os): isolate cmd/powershell console window and sync README to Phase 8`) and `95303a2` (`fix(llm): honest post-tool error fallback and dynamic per-request date`).
  - Root Causes Fixed (`client/src/App.tsx`, `client/src/components/NeuralHubStage.tsx`): Replaced single-slot `activeModulePulse` (whose `[toolExecutions]` effect cleanup cancelled prior timers on unmapped tools like `stop_assistant` and dropped earlier batched multi-tool pulses) with a per-module `modulePulses` map, unseen-slice iteration past `lastSeenToolIdRef`, and unmount-only timer cleanup; added `Document Reader` pulse on upload (`handleUploadFile`) and `activeContext` transitions; replaced hardcoded `viewBox="0 0 1000 600"` (`preserveAspectRatio="none"`) traces with `ResizeObserver` + rAF-coalesced pixel-space geometry (`viewBox="0 0 W H"`, skipped `<1024px`) anchored via `coreRingRef` directly to the orb perimeter; eliminated the sudden drop to `0.24` opacity amber lines by establishing a luminous cyan (left `#22D3EE`) / violet (right `#A78BFA`) `IDLE` baseline (`coreOpacity: 0.78`) with `280ms` CSS return transitions. `useAssistantSocket.ts` confirmed append-only and untouched; `server/*` untouched.
  - Zero-Lag Visual Architecture (`VoiceOrb.tsx`, `NeuralHubStage.tsx`, `TranscriptDock.tsx`, `ChatFeed.tsx`, `index.css`, `tailwind.config.js`): Built a custom multi-layer inline SVG Neural Brain Core (symmetrical cortical hemispheres, synaptic pathways/nodes, corpus callosum spine, 24-tick HUD reticle, 6 aligned orbital ports, and static CSS `radial-gradient` ambient halo) synced to all 4 states (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`); layered dual-fiber SVG traces (halo/mid/core + `animate-trace-flow` pulse overlay) with glowing dual-circle port dots; tightened compact cards with crisp status pills (`READY`, `LISTENING`, `SPEAKING`, `ACTIVE`, `LOADED`, `ALERT`, `ERROR`); added instant collapsible `TranscriptDock` (open by default, `w-10` collapsed rail, no CSS width transition) with auto-expand + rAF input focus on card prefill. Zero WebGL, canvas, blur filters, or SVG filters.
  - Verification: `npm --prefix client run build` passed (exit `0`, 1,600 modules, `7.48s`); GPU guardrail regex scan returned `0 matches`; live browser + voice testing passed across dock collapse/auto-expand, view switching, same-file re-upload pulsing, reminder lighting recovery, and fullscreen resize re-locking.

- **2026-12-30 / 2026-12-31:** Phase 8.6: Tier 1 Hardening (Pass 1 & Pass 2):
  - **Pass 1 (`c7a3563`):** Added deterministic compound multi-intent guard (`_is_compound_intent()`) and multi-metric `system_status` fast-path routing in `server/main.py`; updated `_should_inject_document_context()` for compound OS+document prompts and implemented bounded sequential multi-tool execution (`MAX_TOOL_ROUNDS = 3`) in `server/core/llm.py` with mocked unit test coverage.
  - **Pass 2:**
    - *Auto-Barge-In Runtime Toggle & Protocol:* Added `auto_barge_in_enabled` (default `True`) and `set_auto_barge_in()` in `server/core/stt.py`, guarding `start_barge_in_monitor()` and `_handle_barge_in()`. Disabling mid-utterance detaches `self._stream` under `self._lock` and closes only the detached monitor stream outside the lock via `_close_stream_obj()`, leaving manual `LISTENING` capture untouched; enabling mid-utterance applies on the next TTS turn. Added `BARGE_IN_STATUS` emit on WS connect, `broadcast_barge_in_status()`, and strictly boolean-validated `SET_BARGE_IN` handling in `server/main.py` (manual `STOP_SPEAKING` / `"stop_assistant"` remain unconditional). Extended `client/src/types/assistant.ts` and `client/src/hooks/useAssistantSocket.ts` with `kairo_auto_barge_in` `localStorage` persistence, `hasStoredBargeInPrefRef` set on user toggle (preventing server defaults from overwriting fresh-tab toggles after backend restarts/reconnects), and `pendingBargeInSyncRef` flicker protection. Added mocked `test_auto_barge_in_toggle()` in `server/test_multimodal_vad.py`.
    - *UI Polish (Integrated-GPU Safe):* Added inline `#060B14` / `#E2E8F0` pre-paint styles on `html`, `body`, and `#root` in `client/index.html` to eliminate cold-load white flash; made `TopTelemetryBar.tsx` responsive below `lg` with compact spacing, progressive badge hiding (`CPU`/`RAM` `md+`, `BAT` `lg+`, dual-model `xl+`), and always-visible `Barge-In: ON/OFF` (`BI: ON/OFF` below `sm`); converted `TranscriptDock.tsx` into a `<1024px` overlay drawer with solid translucent scrim (zero `backdrop-blur`), defaulting `isDockOpen` in `App.tsx` to `window.innerWidth >= 1024`; updated `ChatFeed.tsx` to show accurate singular/plural header count (`1 tool` vs `3 tools`) and grouped `×N` badges colored by `latest.status === 'success'` with earlier failure counts in the tooltip.
  - **Verification:** `py_compile`, mocked `test_auto_barge_in_toggle()`, `test_screen_vision.py` (12/12), `test_web_search.py` (6/6), `test_system_health.py` (6/6), `npm --prefix client run build` (`tsc && vite build`, `0` errors), `dist/index.html` pre-paint check, zero GPU-blur/WebGL guardrail hits, and live browser & voice testing all passed (zero white flash, Auto-Barge-In OFF speaker/room-noise suppression + reload persistence, `<1024px` header & overlay dock, tool count grammar + `×N` grouping, and multi-tool regression checks).

- **2026-12-31:** Tier 2 — `v1.0.0` Public Packaging, Docs Sync, License & Pre-Public Leak Audit:
  - Added root `LICENSE` (MIT, `Copyright (c) 2026 Piyush Gupta`) and clean `.env.example` (exact `server/config.py` keys and safe defaults/placeholders, verified unignored by `.gitignore`).
  - Refreshed `README.md` for `v1.0.0` (removed volatile commit hash, updated to honest hybrid local-OS + Groq cloud inference wording, documented Phase 8.5/8.6 capabilities, added `copy .env.example .env`, Neural Hub screenshot placeholder, MIT license link, and repo-rename-ready `Kairo-AI-Assistant` paths/URLs).
  - Synced `docs/ARCHITECTURE.md` to `v1.0.0` (removed dead `SystemHUD.tsx` references, updated component tree & Mermaid diagram for Neural Hub Hybrid UI, added `GET /api/metrics`, `SET_BARGE_IN`/`BARGE_IN_STATUS`, `auto_barge_in_enabled` toggle, `_is_compound_intent()`, `MAX_TOOL_ROUNDS = 3`, and zero-blur UI notes).
  - Sanitized the 3 hardcoded local `cwd` paths in `server/test_phase2.py`, `server/test_phase3.py`, and `server/verify_server.py` to `str(Path(__file__).resolve().parent)`.
  - Audit confirmed zero `.env` commits, zero API key prefixes, and clean `.agents/rules/kairo-ai-assistent.md`.

## Known Environment Notes (Windows)
- `pycaw` and SAPI5 (`pyttsx3`) inside background threads require `comtypes.CoInitialize()` before accessing Windows Core Audio / SAPI COM APIs.
- Python 3.14 on host: pre-built wheels for `PyAudio` are not distributed on PyPI; `sounddevice` with standard library `wave` is used and verified.
- Active Groq API key has access to `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo`.
- Always update this file after completing any task in `docs/TASKS.md`.
