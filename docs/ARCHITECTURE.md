# System Architecture

## 1. High-Level Topology
- **Frontend (`client/`):** React 18+ (Vite, TypeScript, Tailwind CSS, Lucide Icons). Runs on `http://localhost:5173`.
- **Backend (`server/`):** Python 3.10+ (`FastAPI`, `Uvicorn`, `WebSockets`). Runs on `http://localhost:8000`.
- **IPC Bridge:** Bidirectional WebSocket at `ws://localhost:8000/ws` for real-time voice states (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`), live transcript streaming, and OS action telemetry. REST endpoints handle multipart file uploads.

## 2. Directory Structure
project-root/
├── docs/
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── RULES.md
│   ├── DESIGN.md
│   ├── TASKS.md
│   └── MEMORY.md
├── server/
│   ├── main.py                 # FastAPI app & WebSocket router
│   ├── config.py               # Env loader (GROQ_API_KEY)
│   ├── requirements.txt
│   ├── core/
│   │   ├── llm.py              # Groq client & tool-call dispatcher
│   │   ├── stt.py              # SpeechRecognition + audio capture
│   │   ├── tts.py              # Threaded non-blocking pyttsx3 worker
│   │   └── memory_db.py        # SQLite CRUD for chat logs & reminders
│   ├── tools/
│   │   ├── os_control.py       # Volume, Lock Screen, App Launcher, Screenshot
│   │   ├── file_reader.py      # PDF, DOCX, TXT, and Code parser
│   │   └── reminders.py        # APScheduler background task runner
│   └── storage/                # Auto-created SQLite DB & screenshots
└── client/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── hooks/useAssistantSocket.ts
        └── components/
            ├── VoiceOrb.tsx        # Reactive audio visualizer
            ├── ChatFeed.tsx        # Streaming transcript & tool logs
            ├── FileDropzone.tsx    # Drag-and-drop universal file reader
            └── SystemHUD.tsx       # Reminders & OS action status bar

## 3. WebSocket Event Contract (`ws://localhost:8000/ws`)
- **Client -> Server:**
  - `{"type": "START_LISTENING"}`
  - `{"type": "STOP_LISTENING"}`
  - `{"type": "TEXT_COMMAND", "payload": {"text": "string"}}`
  - `{"type": "STOP_SPEAKING"}`
- **Server -> Client:**
  - `{"type": "STATE_CHANGE", "payload": {"state": "IDLE" | "LISTENING" | "THINKING" | "SPEAKING"}}`
  - `{"type": "TRANSCRIPT", "payload": {"role": "user" | "assistant", "text": "string"}}`
  - `{"type": "TOOL_EXECUTION", "payload": {"tool": "string", "status": "success" | "error", "detail": "string"}}`
  - `{"type": "REMINDER_ALERT", "payload": {"id": 1, "title": "string", "time": "ISO-8601"}}`