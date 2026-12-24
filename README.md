# Kairo Desktop Assistant

Local-first Windows voice and text AI assistant built with FastAPI, WebSockets, Groq dual-model inference, native SAPI5 speech synthesis, and a React/Vite/Tailwind Neural Hub Hybrid UI.

Current shipped state: **Phase 8 complete (`79afd19`)**.

## Capabilities

- **Neural Hub Hybrid UI:** Zero-blur obsidian desktop hub (`TopTelemetryBar`, `NavRail`, `NeuralHubStage`, `ToolsPanel`, `ActivityPanel`, `TranscriptDock`, and `VoiceOrb`), live `GET /api/metrics` polling, real-time WebSocket state streaming (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`), `Ctrl+Space` push-to-talk, modality mirroring (voice replies spoken; text replies stay text-only), and instant `stop`/`chup`/`cancel` dismissal.
- **Audio DSP, VAD & barge-in:** `sounddevice` + `wave` capture with FFT vocal-band VAD, adaptive ambient noise floor, bounded TTS-onset barge-in, lexical echo cancellation, and Unicode-safe Whisper junk filtering.
- **Dual-model Groq brain:** Primary reasoning & tool-calling via `openai/gpt-oss-120b` (13 JSON tools, anti-hallucination retry on tool validation errors) paired with stateless screen vision via `qwen/qwen3.8-27b` (plain-text history isolation).
- **Windows OS automation:** Master volume/mute (`pycaw`), workstation lock (`LockWorkStation`), saved screenshots, and whitelisted app launching (`notepad`, `calc`, `chrome`, `code`, `explorer`, `terminal`, `cmd`) with English/Hinglish fast-path routing.
- **In-memory screen vision:** Zero-disk-I/O screen capture (`mss` with `ImageGrab` fallback) downscaled and sent as ephemeral JPEG base64 for 1-hop visual Q&A.
- **Live web search:** Zero-key DuckDuckGo metasearch via `ddgs` with sanitized, concise spoken summaries and search-verb router anti-collision.
- **Universal file reader:** Drag-and-drop `.pdf`, `.docx`, and text/code uploads (8,000-character cap) with selective context injection.
- **Reminders, toasts & system health:** Persistent SQLite reminders scheduled via `APScheduler`, rate-limited native Windows toast notifications (`winotify` + PowerShell fallback), and `psutil` CPU/RAM/battery telemetry with proactive background alerts.

## Tech Stack

- **Backend (`server/`):** Python 3.10+, FastAPI, Uvicorn, WebSockets, Pydantic v2, Groq SDK (`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `whisper-large-v3-turbo`), `sounddevice`, `numpy`, `comtypes` (native Windows SAPI5 `SpVoice`), `pycaw`, `mss`, `Pillow`, `ddgs`, `pypdf`, `python-docx`, `APScheduler`, `python-dateutil`, `winotify`, `psutil`, SQLite (WAL mode).
  - *Note:* `pyttsx3` and `SpeechRecognition` remain in `server/requirements.txt` as legacy Phase 1 entries; runtime TTS uses direct `comtypes` SAPI5 and runtime STT uses `sounddevice` + `wave` + Groq Whisper.
- **Frontend (`client/`):** React 18.3, Vite 6, TypeScript 5.7, Tailwind CSS 3.4, `lucide-react`.

## Folder Structure

```text
Kairo-AI-Assistent/
├── start_kairo.bat             # One-click launcher for backend (8000) & frontend (5173)
├── server/
│   ├── main.py                 # FastAPI server, REST (/health, /api/metrics, /api/upload, /api/context) & WS /ws, fast-path router
│   ├── config.py               # Environment & VAD/barge-in configuration
│   ├── requirements.txt
│   ├── core/                   # llm.py, stt.py, tts.py, memory_db.py
│   ├── tools/                  # os_control, screen_vision, web_search, file_reader,
│   │                           # reminders, notifications, system_health
│   ├── storage/                # Runtime kairo.db & screenshots (gitignored)
│   ├── test_*.py               # Automated verification scripts
│   └── verify_server.py        # Legacy Phase 1 WebSocket smoke script
├── client/
│   ├── package.json
│   ├── vite.config.ts          # Dev server (:5173) with /api & /ws proxies to :8000
│   └── src/
│       ├── App.tsx             # Neural Hub shell & global Ctrl+Space handler
│       ├── hooks/              # useAssistantSocket, useSystemMetrics, useDocumentContext
│       ├── types/              # assistant.ts WebSocket & state contracts
│       └── components/         # TopTelemetryBar, NavRail, NeuralHubStage, VoiceOrb,
│                               # ToolsPanel, ActivityPanel, TranscriptDock, ChatFeed, FileDropzone
└── docs/
    ├── ARCHITECTURE.md         # Current technical architecture
    ├── TASKS.md                # Implementation roadmap
    ├── MEMORY.md               # Append-only decisions ledger
    ├── RULES.md                # Engineering rules & model constraints
    ├── PRD.md                  # Planning reference
    └── DESIGN.md               # Design reference
```

## Prerequisites

- **OS:** Windows 10/11 (required for SAPI5 `SpVoice`, `pycaw`, `winotify`, and `LockWorkStation`).
- **Python:** 3.10+ on `PATH` (host verified on Python 3.14; uses `sounddevice` instead of `PyAudio`).
- **Node.js & npm:** Recent LTS on `PATH`.
- **Groq API key:** With access to `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, and `whisper-large-v3-turbo`.
- **Audio hardware:** Working microphone and speakers (headphones recommended for optimal barge-in behavior).

## Environment Configuration

Create a `.env` file at the project root (or in `server/.env`). Do not commit `.env` (already gitignored). All variable names and defaults defined in `server/config.py`:

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Yes | *(empty)* | Groq API authentication key |
| `KAIRO_HOST` | No | `0.0.0.0` | FastAPI bind host |
| `KAIRO_PORT` | No | `8000` | FastAPI bind port |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Primary reasoning & tool-calling model |
| `GROQ_VISION_MODEL` | No | `qwen/qwen3.8-27b` | Stateless screen vision model |
| `GROQ_STT_MODEL` | No | `whisper-large-v3-turbo` | Groq speech-to-text model |
| `VAD_RMS_THRESHOLD` | No | `180.0` | Minimum RMS threshold for voice detection |
| `VAD_SILENCE_SECONDS` | No | `1.2` | Silence duration after speech to auto-stop |
| `VAD_VOICE_RATIO_THRESHOLD` | No | `0.52` | Minimum FFT vocal-band energy ratio for VAD |
| `VAD_MAX_INITIAL_SILENCE_SECONDS` | No | `6.0` | Inactivity timeout before speech begins |
| `VAD_MAX_RECORDING_SECONDS` | No | `7.0` | Hard ceiling for a single utterance capture |
| `BARGE_IN_RMS_MIN` | No | `1250.0` | Minimum RMS floor for barge-in detection |
| `BARGE_IN_RMS_THRESHOLD` | No | `1250.0` | Legacy alias of `BARGE_IN_RMS_MIN` (unused at runtime) |
| `BARGE_IN_FRAMES_REQUIRED` | No | `5` | Consecutive frames required to trigger barge-in |
| `BARGE_IN_GRACE_MS` | No | `800` | Initial grace window for speaker-bleed calibration |
| `BARGE_IN_VOICE_RATIO_THRESHOLD` | No | `0.65` | Minimum FFT vocal-band ratio for barge-in |

## Installation

From the repository root:

```powershell
pip install -r server/requirements.txt
npm --prefix client install
```

*(Optionally create and activate a Python virtual environment before running `pip install`.)*

## Running Kairo

### Option A: Concurrent Windows Launcher

Double-click or run:

```powershell
.\start_kairo.bat
```

The launcher checks `python` and `npm`, prompts to clear occupied ports `8000` or `5173`, starts both console windows, and opens `http://localhost:5173`.

### Option B: Manual Start (Two Terminals)

Terminal 1 (backend on `http://localhost:8000`):

```powershell
cd server
python main.py
```

Terminal 2 (frontend on `http://localhost:5173`):

```powershell
cd client
npm run dev
```

Verify the backend is up at `http://localhost:8000/health`. Press **`Ctrl+Space`** in the HUD (or click the mic / orb) to toggle voice listening.

## Verification & Tests

Run from the repository root unless noted.

**Unit / mocked suites:**

```powershell
python server/test_system_health.py
python server/test_screen_vision.py
python server/test_web_search.py
```

**Audio / OS hardware suites** *(uses SAPI5 audio, screenshot capture, and `%APPDATA%` Start Menu shortcut checks)*:

```powershell
python server/test_tts.py
python server/test_multimodal_vad.py
```

**Live API / WebSocket E2E suites** *(live Groq API, OS volume/app checks, port `8000`; `test_phase3.py` wipes its test DB rows on teardown)*:

```powershell
cd server
python test_phase2.py
python test_phase3.py
```

**Frontend type-check & production build:**

```powershell
npm --prefix client run build
```

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Current system architecture, pipelines, and contracts
- [docs/TASKS.md](docs/TASKS.md) — Phased implementation roadmap
- [docs/MEMORY.md](docs/MEMORY.md) — Append-only engineering decisions ledger
- [docs/RULES.md](docs/RULES.md) — Engineering rules & model guardrails
- [docs/PRD.md](docs/PRD.md) — Planning reference
- [docs/DESIGN.md](docs/DESIGN.md) — Design reference
