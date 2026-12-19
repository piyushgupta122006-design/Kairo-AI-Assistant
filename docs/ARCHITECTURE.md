# System Architecture

This document describes Kairo Desktop Assistant's implemented architecture through **Phase 7** and **Pre-Phase 8 Pass A (`867c3b0`)**.

## 1. High-Level Topology

- **Frontend (`client/`):** React 18.3, Vite 6, TypeScript 5.7, Tailwind CSS 3.4, and Lucide icons running on `http://localhost:5173`.
  - Vite dev server (`client/vite.config.ts`) proxies `/api` (`http://127.0.0.1:8000`) and `/ws` (`ws://127.0.0.1:8000`).
  - `useAssistantSocket.ts` connects via the Vite proxy on port `5173` (falling back to `ws://127.0.0.1:8000/ws`) with exponential backoff reconnection.
  - Single-screen 3-column tactical HUD (`SystemHUD`, `VoiceOrb` + `ChatFeed`, `FileDropzone`) with `Ctrl+Space` push-to-talk.
- **Backend (`server/`):** Python 3.10+ (host verified on Python 3.14) running `FastAPI`, `Uvicorn`, `WebSockets`, and `Pydantic v2` on `http://localhost:8000` (`KAIRO_HOST` / `KAIRO_PORT` in `server/config.py`).
  - All blocking audio, COM, OS automation, capture, and network calls run inside `asyncio.to_thread()` or dedicated daemon threads so the FastAPI event loop stays non-blocking.
- **IPC Bridge:** Bidirectional WebSocket at `ws://localhost:8000/ws` for state broadcasts, transcripts, tool telemetry, direct tool triggers, and reminder alerts; REST endpoints handle health checks and multipart document uploads.

```mermaid
flowchart LR
    UI["React/Vite HUD<br/>(:5173)"] <-->|"WS /ws + REST /api"| API["FastAPI Server<br/>(:8000)"]
    API --> STT["STTRecorder<br/>sounddevice + FFT VAD + Groq Whisper"]
    API --> Router["Fast-Path Router<br/>Stop -> Guards -> Telemetry -> Vision -> OS"]
    Router -->|"Telemetry / OS / Toast"| Tools["Local OS Tools<br/>os_control, system_health, notifications"]
    Router -->|"Vision (1-hop)"| Vis["screen_vision + qwen/qwen3.8-27b"]
    Router -->|"Fallback / Tools"| LLM["openai/gpt-oss-120b<br/>13 JSON Tools"]
    LLM --> Tools
    LLM --> Vis
    LLM --> Web["web_search (ddgs)"]
    LLM --> Rem["reminders (APScheduler)"]
    API --> DB[("SQLite kairo.db<br/>WAL mode")]
    API --> TTS["TTSWorker<br/>SAPI.SpVoice COM STA"]
    Rem --> TTS
    Rem --> Tools
    Health["HealthMonitorDaemon<br/>psutil 60s poll"] --> TTS
    Health --> Tools
```

## 2. Directory Structure

```text
Kairo-AI-Assistent/
├── README.md
├── start_kairo.bat             # Concurrent Windows launcher (ports 8000 & 5173)
├── docs/
│   ├── ARCHITECTURE.md         # Current system architecture (this file)
│   ├── MEMORY.md               # Append-only engineering & decision ledger
│   ├── TASKS.md                # Phased implementation roadmap
│   ├── RULES.md                # Engineering guardrails & model constraints
│   ├── PRD.md                  # Product requirements reference
│   └── DESIGN.md               # UI/UX design reference
├── server/
│   ├── main.py                 # FastAPI app, REST endpoints, WS router, fast-path router
│   ├── config.py               # Env loader & VAD/barge-in tuning source of truth
│   ├── requirements.txt
│   ├── core/
│   │   ├── llm.py              # Dual-model Groq dispatcher & 13 JSON tool schemas
│   │   ├── stt.py              # sounddevice + wave FFT VAD, barge-in & Whisper STT
│   │   ├── tts.py              # Isolated native SAPI5 (comtypes) COM STA worker
│   │   └── memory_db.py        # SQLite WAL persistence (chat_history & reminders)
│   ├── tools/
│   │   ├── os_control.py       # pycaw volume/mute, LockWorkStation, screenshots, ALLOWED_APPS
│   │   ├── screen_vision.py    # Zero-disk-I/O mss/ImageGrab JPEG base64 capture
│   │   ├── web_search.py       # Zero-key ddgs metasearch with sanitization & clamping
│   │   ├── file_reader.py      # PDF, DOCX, and text/code extractor (8,000-char cap)
│   │   ├── reminders.py        # APScheduler date triggers & multi-channel alerts
│   │   ├── notifications.py    # winotify + PowerShell WinRT toast queue (600ms spacing)
│   │   └── system_health.py    # psutil CPU/RAM/battery telemetry & HealthMonitorDaemon
│   ├── storage/                # Runtime SQLite DB (kairo.db) & saved screenshots (gitignored)
│   ├── test_*.py               # Unit, hardware, and E2E verification scripts
│   └── verify_server.py        # Legacy Phase 1 WebSocket smoke script
└── client/
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.js
    └── src/
        ├── App.tsx             # 3-column HUD layout & Ctrl+Space shortcut
        ├── types/assistant.ts  # Strict WebSocket & state TypeScript contracts
        ├── hooks/useAssistantSocket.ts
        └── components/
            ├── VoiceOrb.tsx        # 4-state voice visualizer & interrupt control
            ├── ChatFeed.tsx        # Live transcript stream & tool badges
            ├── FileDropzone.tsx    # Multipart upload & active document context card
            └── SystemHUD.tsx       # Dual-model badge, quick OS buttons, alerts, tool log
```

## 3. Audio, VAD, Barge-In & STT Pipeline (`server/core/stt.py`)

- **Capture & Encoding:** Uses `sounddevice` (16 kHz mono `int16`) and stdlib `wave` to build in-memory WAV payloads without `PyAudio` (required for host Python 3.14 compatibility). Maintains a short circular pre-roll buffer during `LISTENING` to avoid clipping initial syllables.
- **2-Stage DSP VAD:**
  1. Adaptive EMA ambient noise floor tracking during silence.
  2. NumPy Real FFT (`np.fft.rfft`) human vocal-band energy ratio (`85 Hz – 3400 Hz`) to reject fan rumble and sharp non-vocal clicks.
  - Enforces consecutive-frame onset qualification, silence-after-speech auto-stop, initial-silence inactivity timeout, and a maximum recording duration ceiling.
- **Bounded TTS-Onset Barge-In (`BARGE_IN_MONITOR`):**
  - Never appends speaker playback frames to the pre-roll buffer and clears/drains briefly upon barge-in to avoid self-capture.
  - Combines an initial grace window with a **bounded TTS-onset blanking window** (`_tts_onset_pending` / `_tts_onset_time` in `server/core/stt.py`) so speaker bleed calibrates once TTS voice energy begins without letting late speech poison the bleed floor if TTS startup is delayed.
  - Requires vocal-band ratio plus RMS above both the configured minimum floor and decaying bleed multiplier across consecutive frames.
  - `stop_barge_in_monitor()` applies a post-TTS acoustic lockout and forces `OFF` if `LISTENING` was entered without confirmed user speech (ghost barge-in guard).
- **Threshold Source of Truth:** All tunable VAD and barge-in parameters (`VAD_*`, `BARGE_IN_*`) live in `server/config.py`; internal timing constants (pre-roll length, reverb drain, lockout, and onset blanking bounds) live in `server/core/stt.py`.
- **Groq STT & Noise Filtering:**
  - Transcribes via `whisper-large-v3-turbo` with `WHISPER_CONTEXT_PROMPT` biasing assistant vocabulary (English and Hinglish phrases).
  - Applies `is_whisper_junk()` (Unicode-aware `_tokenize_transcript()` retaining Unicode letter/number/mark categories) to drop empty, hallucinated (`WHISPER_HALLUCINATIONS`), symbol-only, single-letter-only, and repeated short-token noise while preserving emphatic replies (`no`, `yes`, `ok`).
- **Lexical Echo Cancellation (`server/main.py`):** `is_acoustic_echo_of_assistant()` compares voice transcripts against Kairo's recent TTS utterance (30-second window) with `%` normalized to `percent`, exact single-token checks, and reminder-aware overlap/3-gram bypasses.

## 4. Dual-Model Groq Brain & Fast-Path Router

### Fast-Path Deterministic Router (`parse_imperative_os_command()` in `server/main.py`)
Evaluated before invoking the primary LLM so imperative actions avoid unnecessary round-trips:
1. **Stop / Dismiss (`stop_assistant`):** Checked before negation; halts TTS, closes barge-in monitoring, and returns `IDLE`.
2. **Safety & Routing Guards:** Negation guard (`don't`, `not`, `never`, `mat`, `nahi`, `na`, `stop`), educational guard (`how/why does...`, `how to`), and unanchored explicit **web search anti-collision guard** (keeps `search`/`google`/`look up` queries off local paths while preserving screen-vision and browser-launch phrases).
3. **System Telemetry (before Vision):** `get_cpu`, `get_ram`, `system_status`, `get_battery` via `DIRECT_TOOL_REGISTRY`.
4. **Screen Vision (1-hop):** `analyze_screen` routes directly to `screen_vision.capture_screen_base64()` + `groq_brain.process_vision_message()`. Voice-triggered fast-path vision still runs through `_should_discard_voice_echo()`.
5. **Explanatory / Informational Bypass:** Remaining `explain` and question-word queries route to the primary LLM.
6. **OS & Toast Actions:** `lock_screen`, `take_screenshot`, `mute_volume`, `set_volume`, `launch_app`, and `send_toast`.

### Dual-Model Groq Brain (`server/core/llm.py`)
- **Primary Reasoning & Tool Calling (`openai/gpt-oss-120b`):** Low-temperature chat completions with **13 native JSON tool definitions** (`set_volume`, `mute_volume`, `lock_screen`, `take_screenshot`, `launch_app`, `create_reminder`, `list_reminders`, `get_battery_status`, `get_system_metrics`, `get_cpu_status`, `get_ram_status`, `analyze_screen`, `web_search`).
  - `BadRequestError` triggers a single anti-hallucination retry instructing the model not to claim failed actions succeeded.
  - `take_screenshot_tool()` strips local filesystem paths before returning to LLM context.
  - Spoken web-search responses pass through `_sanitize_web_spoken_text()` to strip markdown links and URLs.
- **Stateless Screen Vision (`qwen/qwen3.8-27b`):** Invoked only via `process_vision_message()` with in-memory JPEG data URIs and sanitized plain-English spoken output (`_sanitize_spoken_text()` strips `<think>` blocks and markdown).
  - **History Isolation Boundary:** Image data URIs and base64 blobs are never stored in `GroqBrain` conversation history or SQLite (`kairo.db`), preventing multimodal payload errors on subsequent text-only `openai/gpt-oss-120b` turns.
- **Modality Mirroring (`_deliver_assistant_response()`):** Voice input (`is_voice=True`) triggers SAPI5 speech and barge-in monitoring; text input (`is_voice=False`) broadcasts transcripts only.
- **Direct Tool Registry (`DIRECT_TOOL_REGISTRY` in `server/main.py`):** Exposes 12 keys (`lock_screen`, `take_screenshot`, `mute_volume`, `set_volume`, `launch_app`, `send_toast`, `notify`, `get_battery`, `system_status`, `get_cpu`, `get_ram`, `stop_assistant`) for HUD quick actions and fast-path execution.

## 5. Isolated Native TTS Worker (`server/core/tts.py`)

- Runs on a dedicated COM STA daemon thread (`Kairo-TTS-Thread`) using native Windows **SAPI5 (`SAPI.SpVoice`) via `comtypes`** (`pyttsx3` was replaced in Task 5.2 and remains only as a legacy entry in `server/requirements.txt`).
- Uses asynchronous playback (`SVSFlagsAsync = 1`), a short polling loop on `RunningState`, and instant hardware purge (`SVSFPurgeBeforeSpeak | SVSFlagsAsync = 3`).
- **Generational Epoch & Lock Safety:** Every queued utterance carries a generation stamp; `stop_speaking()` drains the queue, increments `_generation`, sets `_interrupt_event`, and returns immediately without blocking the event loop. Following `867c3b0`, stale-generation purge flags are captured via `_take_purge_state_locked()` and executed in `_execute_hardware_purge()` outside non-reentrant `self._lock` to prevent deadlocks.

## 6. Tool Subsystems & Background Daemons (`server/tools/`)

| Module | Responsibility & Key Safeguards |
| --- | --- |
| `os_control.py` | `pycaw` master volume/mute (COM-initialized, auto-toggle when `state=None`), `ctypes` `LockWorkStation()`, `mss` + `PIL.ImageGrab` screenshots saved to `server/storage/screenshots/`, and strict `ALLOWED_APPS` launch whitelist (`shell=False`). |
| `screen_vision.py` | Zero-disk-I/O primary display capture via `mss.MSS()` (`BGRX` -> `RGB`) with `ImageGrab` fallback, `Image.preinit()`, proportional `LANCZOS` downscaling (max 1280 px), and in-memory JPEG base64 encoding. |
| `web_search.py` | Zero-key DuckDuckGo metasearch via `ddgs` (`DDGS(timeout=6)`), `max_results` clamped to `1..3`, HTML/markdown/URL/noise stripping, clean domain `source` labels, and user-safe handling for rate limits, timeouts, and empty results. |
| `file_reader.py` | Extracts `.pdf` (`pypdf`), `.docx` (`python-docx` paragraphs + tables), and text/code (UTF-8 with latin-1 fallback), capped at `8,000` characters. Injected selectively by `_should_inject_document_context()` in `llm.py` to avoid polluting pure OS commands. |
| `reminders.py` | `APScheduler` `BackgroundScheduler` date triggers with timezone-aware parsing and past-time `+1 day` rollover. Syncs pending SQLite reminders at startup; firing marks `COMPLETED` and emits WebSocket alert, SAPI5 speech, and toast notification. |
| `notifications.py` | `winotify` primary engine with Start Menu AUMID shortcut (`Kairo.Desktop.Assistant`), PowerShell WinRT XML toast fallback, and `ToastDispatcher` worker thread enforcing `600 ms` spacing between banners. |
| `system_health.py` | `psutil` battery, CPU, RAM, and combined system metrics (baseline primed at load with a `0.1s` cold-start fallback if `< 0.5%`, integer spoken phrasing). `HealthMonitorDaemon` polls every `60s` with state hysteresis (`<10%` critical, `<20%` low, `>=95%` overcharge). |

## 7. Persistence (`server/core/memory_db.py`)

- **Database:** SQLite at `server/storage/kairo.db` (gitignored alongside `-wal`/`-shm` files) configured with `PRAGMA journal_mode=WAL;`, `synchronous=NORMAL`, and `foreign_keys=ON`.
- **Tables:**
  - `reminders`: `id`, `title`, `due_time`, `status` (`PENDING` / `COMPLETED` / `EXPIRED` / `CANCELLED`), `created_at`.
  - `chat_history`: `id`, `role`, `content`, `created_at`.
- **Windowing:** `get_recent_chat(limit=6)` supplies a bounded chronological context window to `openai/gpt-oss-120b`.

## 8. REST & WebSocket Contracts

### REST Endpoints (`http://localhost:8000`)
- `GET /health` — Server liveness, version, current state, and UTC timestamp.
- `POST /api/upload` — Multipart upload parsed via `file_reader` into active session context (broadcasts assistant confirmation transcript).
- `GET /api/context` — Active document metadata (`active`, `filename`, `char_count`, `truncated`).
- `DELETE /api/context` — Clears active document context.

### WebSocket Events (`ws://localhost:8000/ws`)
- **Client -> Server:**
  - `{"type": "START_LISTENING"}`
  - `{"type": "STOP_LISTENING"}`
  - `{"type": "TEXT_COMMAND", "payload": {"text": "string"}}`
  - `{"type": "STOP_SPEAKING"}`
  - `{"type": "DIRECT_TOOL", "payload": {"tool": "string", "args": {}}}`
- **Server -> Client:**
  - `{"type": "STATE_CHANGE", "payload": {"state": "IDLE" | "LISTENING" | "THINKING" | "SPEAKING"}}`
  - `{"type": "TRANSCRIPT", "payload": {"role": "user" | "assistant", "text": "string"}}`
  - `{"type": "TOOL_EXECUTION", "payload": {"tool": "string", "status": "success" | "error", "detail": "string"}}` *(normalized for compact HUD display on `analyze_screen` and `web_search`)*
  - `{"type": "REMINDER_ALERT", "payload": {"id": 1, "title": "string", "time": "ISO-8601"}}`
