# System Architecture

This document describes Kairo Desktop Assistant's **`v1.0.0`** architecture (through **Phase 8.6**).

## 1. High-Level Topology

- **Frontend (`client/`):** React 18.3, Vite 6, TypeScript 5.7, Tailwind CSS 3.4, and Lucide icons running on `http://localhost:5173`.
  - Vite dev server (`client/vite.config.ts`) proxies `/api` (`http://127.0.0.1:8000`) and `/ws` (`ws://127.0.0.1:8000`).
  - `useAssistantSocket.ts` connects via the Vite proxy on port `5173` (falling back to `ws://127.0.0.1:8000/ws`) with exponential backoff reconnection and `localStorage` persistence for `Auto-Barge-In` (`kairo_auto_barge_in`).
  - **Neural Hub Hybrid UI** (zero-blur, no-WebGL obsidian `#060B14` layout): `TopTelemetryBar` (live CPU/RAM/battery, dual-model badge, and `Auto-Barge-In` pill), `NavRail` (`Hub`/`Tools`/`Docs`/`Activity`), `NeuralHubStage` (6 clickable module cards + custom SVG Neural Brain Core + `ResizeObserver` pixel-locked dual-fiber SVG traces), `ToolsPanel`, `ActivityPanel`, `TranscriptDock` (collapsible right dock converting to an overlay drawer below `1024px`), `ChatFeed` (`×N` grouped tool badges), and `FileDropzone`.
  - `useSystemMetrics.ts` polls `GET /api/metrics` every `5s` (visibility-aware with `AbortController`); `useDocumentContext.ts` manages active uploaded document state across views.
- **Backend (`server/`):** Python 3.10+ (host verified on Python 3.14) running `FastAPI`, `Uvicorn`, `WebSockets`, and `Pydantic v2` on `http://localhost:8000` (`KAIRO_HOST` / `KAIRO_PORT` in `server/config.py`).
  - All blocking audio, COM, OS automation, capture, and network calls run inside `asyncio.to_thread()` or dedicated daemon threads so the FastAPI event loop stays non-blocking.
- **Hybrid Execution Boundary:** OS control, audio DSP/VAD, file parsing, reminders, notifications, SQLite persistence, and SAPI5 TTS execute locally on Windows; STT (`whisper-large-v3-turbo`), reasoning/tool-calling (`openai/gpt-oss-120b`), and stateless screen vision (`qwen/qwen3.8-27b`) call the Groq cloud API.
- **IPC Bridge:** Bidirectional WebSocket at `ws://localhost:8000/ws` for state broadcasts, transcripts, tool telemetry, direct tool triggers, `Auto-Barge-In` sync, and reminder alerts; REST endpoints handle health checks, live metrics, and multipart document uploads.

```mermaid
flowchart LR
    UI["Neural Hub UI<br/>React/Vite (:5173)"] <-->|"WS /ws + REST /api"| API["FastAPI Server<br/>(:8000)"]
    API -->|"GET /api/metrics"| Health
    API --> STT["STTRecorder<br/>sounddevice + FFT VAD + Groq Whisper"]
    API --> Router["Fast-Path Router<br/>Stop -> Guards -> Compound -> Telemetry -> Vision -> OS"]
    Router -->|"Telemetry / OS / Toast"| Tools["Local OS Tools<br/>os_control, system_health, notifications"]
    Router -->|"Vision (1-hop)"| Vis["screen_vision + qwen/qwen3.8-27b"]
    Router -->|"Fallback / Compound / Tools"| LLM["openai/gpt-oss-120b<br/>13 JSON Tools (MAX_TOOL_ROUNDS=3)"]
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
Kairo-AI-Assistant/
├── .env.example                # Safe environment template (copy to .env)
├── LICENSE                     # MIT License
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
│   │   ├── llm.py              # Dual-model Groq dispatcher, 13 JSON tools, MAX_TOOL_ROUNDS=3 loop
│   │   ├── stt.py              # sounddevice + wave FFT VAD, barge-in toggle & Whisper STT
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
    ├── index.html              # Inline #060B14 anti-white-flash pre-paint styles
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.js
    └── src/
        ├── App.tsx                 # Neural Hub shell, module pulse engine & Ctrl+Space shortcut
        ├── types/assistant.ts      # Strict WebSocket, metrics, context & state contracts
        ├── hooks/
        │   ├── useAssistantSocket.ts  # WS lifecycle, Auto-Barge-In sync & localStorage persistence
        │   ├── useSystemMetrics.ts    # Visibility-aware 5s GET /api/metrics poller
        │   └── useDocumentContext.ts  # Shared active document metadata & clear state
        └── components/
            ├── TopTelemetryBar.tsx # Live CPU/RAM/battery pills, model badge & Auto-Barge-In toggle
            ├── NavRail.tsx         # Primary navigation (Hub, Tools, Docs, Activity)
            ├── NeuralHubStage.tsx  # 6 module cards, pixel-locked ResizeObserver SVG trace layer
            ├── VoiceOrb.tsx        # Multi-layer SVG Neural Brain Core & 4-state visualizer
            ├── ToolsPanel.tsx      # Direct OS action cards & whitelisted app launchers
            ├── ActivityPanel.tsx   # Reminder alerts & tool execution history view
            ├── TranscriptDock.tsx  # Collapsible right dock (<1024px overlay drawer) + upload button
            ├── ChatFeed.tsx        # Live transcript stream & grouped (×N) tool badges
            └── FileDropzone.tsx    # Multipart upload & active document context card
```

## 3. Audio, VAD, Barge-In & STT Pipeline (`server/core/stt.py`)

- **Capture & Encoding:** Uses `sounddevice` (16 kHz mono `int16`) and stdlib `wave` to build in-memory WAV payloads without `PyAudio` (required for host Python 3.14 compatibility). Maintains a short circular pre-roll buffer during `LISTENING` to avoid clipping initial syllables.
- **2-Stage DSP VAD:**
  1. Adaptive EMA ambient noise floor tracking during silence.
  2. NumPy Real FFT (`np.fft.rfft`) human vocal-band energy ratio (`85 Hz – 3400 Hz`) to reject fan rumble and sharp non-vocal clicks.
  - Enforces consecutive-frame onset qualification, silence-after-speech auto-stop, initial-silence inactivity timeout, and a maximum recording duration ceiling.
- **Bounded TTS-Onset Barge-In (`BARGE_IN_MONITOR`):**
  - Never appends speaker playback frames to the pre-roll buffer and clears/drains briefly upon barge-in to avoid self-capture.
  - Combines an initial grace window with a **bounded TTS-onset blanking window** (`_tts_onset_pending` / `_tts_onset_time`) so speaker bleed calibrates once TTS voice energy begins without letting late speech poison the bleed floor if TTS startup is delayed.
  - Requires vocal-band ratio plus RMS above both the configured minimum floor and decaying bleed multiplier across consecutive frames.
  - `stop_barge_in_monitor()` applies a post-TTS acoustic lockout and forces `OFF` if `LISTENING` was entered without confirmed user speech (ghost barge-in guard).
- **Runtime `Auto-Barge-In` Toggle:**
  - `auto_barge_in_enabled` (default `True`) and `set_auto_barge_in(enabled)` guard `start_barge_in_monitor()` and `_handle_barge_in()`.
  - Disabling mid-utterance detaches `self._stream` under `self._lock` and closes only the detached monitor stream outside the lock via `_close_stream_obj()`, leaving manual `LISTENING` capture untouched. Enabling mid-utterance takes effect on the next TTS turn.
  - Manual `STOP_SPEAKING` and `"stop_assistant"` interrupts always remain unconditional regardless of toggle state.
- **Threshold Source of Truth:** All tunable VAD and barge-in parameters (`VAD_*`, `BARGE_IN_*`) live in `server/config.py`; internal timing constants (pre-roll length, reverb drain, lockout, and onset blanking bounds) live in `server/core/stt.py`.
- **Groq STT & Noise Filtering:**
  - Transcribes via `whisper-large-v3-turbo` with `WHISPER_CONTEXT_PROMPT` biasing assistant vocabulary (English and Hinglish phrases).
  - Applies `is_whisper_junk()` (Unicode-aware `_tokenize_transcript()` retaining Unicode letter/number/mark categories) to drop empty, hallucinated (`WHISPER_HALLUCINATIONS`), symbol-only, single-letter-only, and repeated short-token noise while preserving emphatic replies (`no`, `yes`, `ok`).
- **Lexical Echo Cancellation (`server/main.py`):** `is_acoustic_echo_of_assistant()` compares voice transcripts against Kairo's recent TTS utterance (30-second window) with `%` normalized to `percent`, exact single-token checks, and reminder-aware overlap/3-gram bypasses.

## 4. Dual-Model Groq Brain & Fast-Path Router

### Fast-Path Deterministic Router (`parse_imperative_os_command()` in `server/main.py`)
Evaluated before invoking the primary LLM so single imperative actions avoid unnecessary round-trips:
1. **Stop / Dismiss (`stop_assistant`):** Checked before negation; halts TTS, closes barge-in monitoring, and returns `IDLE`.
2. **Safety & Routing Guards:** Negation guard (`don't`, `not`, `never`, `mat`, `nahi`, `na`, `stop`), educational guard (`how/why does...`, `how to`), and unanchored explicit **web search anti-collision guard** (keeps `search`/`google`/`look up` queries off local paths while preserving screen-vision and browser-launch phrases).
3. **Compound Multi-Intent Guard (`_is_compound_intent()`):** Detects prompts joining 2+ distinct actionable domains or 2+ app launches with a conjunction and returns `None` so the primary LLM handles sequential multi-tool execution instead of executing only the first matched fast-path action.
4. **System Telemetry (before Vision):** Multi-metric telemetry routes to `system_status`; single-metric queries route to `get_cpu`, `get_ram`, or `get_battery` via `DIRECT_TOOL_REGISTRY`.
5. **Screen Vision (1-hop):** `analyze_screen` routes directly to `screen_vision.capture_screen_base64()` + `groq_brain.process_vision_message()`. Voice-triggered fast-path vision still runs through `_should_discard_voice_echo()`.
6. **Explanatory / Informational Bypass:** Remaining `explain` and question-word queries route to the primary LLM.
7. **OS & Toast Actions:** `lock_screen`, `take_screenshot`, `mute_volume`, `set_volume`, `launch_app`, and `send_toast`.

### Dual-Model Groq Brain (`server/core/llm.py`)
- **Primary Reasoning & Tool Calling (`openai/gpt-oss-120b`):** Low-temperature chat completions with **13 native JSON tool definitions** (`set_volume`, `mute_volume`, `lock_screen`, `take_screenshot`, `launch_app`, `create_reminder`, `list_reminders`, `get_battery_status`, `get_system_metrics`, `get_cpu_status`, `get_ram_status`, `analyze_screen`, `web_search`).
  - **Bounded Sequential Multi-Tool Loop (`MAX_TOOL_ROUNDS = 3`):** Executes chained tool calls across up to 3 rounds. If all 3 rounds still end with tool calls, executes one final summary-only completion (no tools) to synthesize the response.
  - `BadRequestError` triggers a single anti-hallucination retry (or an honest post-tool error fallback when tool results already ran) instructing the model not to claim failed actions succeeded.
  - `take_screenshot_tool()` strips local filesystem paths before returning to LLM context.
  - Spoken web-search responses pass through `_sanitize_web_spoken_text()` to strip markdown links and URLs.
- **Stateless Screen Vision (`qwen/qwen3.8-27b`):** Invoked only via `process_vision_message()` with in-memory JPEG data URIs and sanitized plain-English spoken output (`_sanitize_spoken_text()` strips `<think>` blocks and markdown).
  - **History Isolation Boundary:** Image data URIs and base64 blobs are never stored in `GroqBrain` conversation history or SQLite (`kairo.db`), preventing multimodal payload errors on subsequent text-only `openai/gpt-oss-120b` turns.
- **Modality Mirroring (`_deliver_assistant_response()`):** Voice input (`is_voice=True`) triggers SAPI5 speech and barge-in monitoring; text input (`is_voice=False`) broadcasts transcripts only.
- **Direct Tool Registry (`DIRECT_TOOL_REGISTRY` in `server/main.py`):** Exposes 12 keys (`lock_screen`, `take_screenshot`, `mute_volume`, `set_volume`, `launch_app`, `send_toast`, `notify`, `get_battery`, `system_status`, `get_cpu`, `get_ram`, `stop_assistant`) for HUD quick actions and fast-path execution.

## 5. Isolated Native TTS Worker (`server/core/tts.py`)

- Runs on a dedicated COM STA daemon thread (`Kairo-TTS-Thread`) using native Windows **SAPI5 (`SAPI.SpVoice`) via `comtypes`** (`pyttsx3` was replaced in Task 5.2 and remains only as a legacy entry in `server/requirements.txt`).
- Uses asynchronous playback (`SVSFlagsAsync = 1`), a short polling loop on `RunningState`, and instant hardware purge (`SVSFPurgeBeforeSpeak | SVSFlagsAsync = 3`).
- **Generational Epoch & Lock Safety:** Every queued utterance carries a generation stamp; `stop_speaking()` drains the queue, increments `_generation`, sets `_interrupt_event`, and returns immediately without blocking the event loop. Stale-generation purge flags are captured via `_take_purge_state_locked()` and executed in `_execute_hardware_purge()` outside non-reentrant `self._lock` to prevent deadlocks.

## 6. Tool Subsystems & Background Daemons (`server/tools/`)

| Module | Responsibility & Key Safeguards |
| --- | --- |
| `os_control.py` | `pycaw` master volume/mute (COM-initialized, auto-toggle when `state=None`), `ctypes` `LockWorkStation()`, `mss` + `PIL.ImageGrab` screenshots saved to `server/storage/screenshots/`, and strict `ALLOWED_APPS` launch whitelist (`shell=False`). |
| `screen_vision.py` | Zero-disk-I/O primary display capture via `mss.MSS()` (`BGRX` -> `RGB`) with `ImageGrab` fallback, `Image.preinit()`, proportional `LANCZOS` downscaling (max 1280 px), and in-memory JPEG base64 encoding. |
| `web_search.py` | Zero-key DuckDuckGo metasearch via `ddgs` (`DDGS(timeout=6)`), `max_results` clamped to `1..3`, HTML/markdown/URL/noise stripping, clean domain `source` labels, and user-safe handling for rate limits, timeouts, and empty results. |
| `file_reader.py` | Extracts `.pdf` (`pypdf`), `.docx` (`python-docx` paragraphs + tables), and text/code (UTF-8 with latin-1 fallback), capped at `8,000` characters. Injected selectively by `_should_inject_document_context()` in `llm.py` (including compound OS + document prompts) to avoid polluting pure OS commands. |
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
- `GET /api/metrics` — Read-only `MetricsResponse` via `asyncio.to_thread(system_health.get_system_metrics)` (`cpu_percent`, `ram_percent`, `ram_available_gb`, `battery_percent`, `battery_plugged`, `has_battery`, `status`); returns `null` metric fields on error and `has_battery: false` on AC-only desktops.
- `POST /api/upload` — Multipart upload parsed via `file_reader` into active session context (broadcasts assistant confirmation transcript).
- `GET /api/context` — Active document metadata (`active`, `filename`, `char_count`, `truncated`).
- `DELETE /api/context` — Clears active document context.

### WebSocket Events (`ws://localhost:8000/ws`)
- **Client -> Server:**
  - `{"type": "START_LISTENING"}`
  - `{"type": "STOP_LISTENING"}`
  - `{"type": "TEXT_COMMAND", "payload": {"text": "string"}}`
  - `{"type": "STOP_SPEAKING"}`
  - `{"type": "DIRECT_TOOL", "payload": {"tool": "string", "args": {}}}` *(`args` optional)*
  - `{"type": "SET_BARGE_IN", "payload": {"enabled": true}}` *(strictly boolean-validated on server)*
- **Server -> Client:**
  - `{"type": "STATE_CHANGE", "payload": {"state": "IDLE" | "LISTENING" | "THINKING" | "SPEAKING"}}`
  - `{"type": "TRANSCRIPT", "payload": {"role": "user" | "assistant", "text": "string"}}`
  - `{"type": "TOOL_EXECUTION", "payload": {"tool": "string", "status": "success" | "error", "detail": "string"}}` *(normalized for compact HUD display on `analyze_screen` and `web_search`)*
  - `{"type": "REMINDER_ALERT", "payload": {"id": 1, "title": "string", "time": "ISO-8601"}}`
  - `{"type": "BARGE_IN_STATUS", "payload": {"enabled": true}}` *(emitted on WS connect and broadcast on change; synced with `kairo_auto_barge_in` in `localStorage`)*

## 9. Neural Hub UI Architecture & Performance Constraints

- **Zero-Blur / No-WebGL Rendering:** Designed for smooth integrated-GPU playback using only solid/translucent fills, inline SVG, and CSS `transform`/`opacity` animations (`backdrop-blur`, WebGL, `<canvas>`, and SVG blur filters are excluded).
- **Pre-Paint Anti-Flash:** `client/index.html` applies inline `#060B14` background / `#E2E8F0` foreground styles on `html`, `body`, and `#root` before React mounts.
- **Pixel-Locked Neural Traces & Pulse Engine:** `NeuralHubStage.tsx` uses a `ResizeObserver` + rAF-coalesced pixel-space SVG layer (`viewBox="0 0 W H"`, skipped below `1024px`) anchored to `coreRingRef`, with a per-module `modulePulses` map iterating unseen `toolExecutions` slices in `App.tsx`.
- **Responsive Layout (`<1024px`):** `TopTelemetryBar.tsx` progressively collapses secondary pills while keeping `Auto-Barge-In` visible; `TranscriptDock.tsx` defaults closed below `1024px` and opens as a solid-scrim overlay drawer with auto-expand and focus on card prefill.
- **Grouped Tool Telemetry:** `ChatFeed.tsx` renders accurate singular/plural counts (`1 tool` vs `3 tools`) and collapses repeated invocations into `×N` badges colored by `latest.status` (with earlier failure counts surfaced in the tooltip).
