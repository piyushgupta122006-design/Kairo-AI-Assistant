# Product Requirements Document (PRD): KAIRO Desktop AI Assistant

## 1. Objective
Build a local-first, voice-activated desktop AI assistant and OS automation suite for Windows 10/11 using a Python 3.10+ backend (`FastAPI` + `WebSockets`) and a `React` + `Vite` frontend.

## 2. Core Features & Acceptance Criteria
1. **Voice-First Command Engine:**
   - Support push-to-talk (Hotkey `Ctrl+Space` or UI button) and continuous local wake-word detection ("Hey Kairo").
   - Capture microphone audio via `sounddevice` / `SpeechRecognition`, transcribe via Groq `whisper-large-v3-turbo` (with offline fallback), and stream responses back via non-blocking TTS (`pyttsx3` in a dedicated worker thread).
2. **Ultra-Fast Groq Inference & Tool Routing:**
   - Use Groq API (`llama-3.3-70b-versatile`) with structured JSON tool-calling to decide whether a prompt requires a conversational reply, OS automation, file analysis, or reminder creation.
3. **Desktop OS Automation (Windows):**
   - **System Volume:** Set/mute/unmute master volume via `pycaw`.
   - **App Launcher:** Open whitelisted local applications (`notepad`, `calc`, `code`, `chrome`, `explorer`) via `subprocess.Popen`.
   - **Lock Screen:** Lock Windows workstation immediately via `ctypes.windll.user32.LockWorkStation()`.
   - **Screenshot:** Capture full screen via `mss` or `Pillow` (`ImageGrab`), save to `./storage/screenshots/`, and return preview to UI.
4. **Universal AI File Reader:**
   - Accept drag-and-drop uploads in the React UI for `.pdf` (`pypdf`), `.docx` (`python-docx`), `.txt`/code files, and images (`.png`, `.jpg`).
   - Extract text chunks into session context so the user can query the document via voice or text.
5. **Smart Task Reminders:**
   - Parse natural language reminder requests via Groq tool calls, store in local `SQLite` (`./storage/kairo.db`), run background checks via `APScheduler`, and trigger both Windows toast notifications and WebSocket UI alerts.

## 3. Out of Scope
- Arbitrary destructive shell execution (`rm -rf`, `del /f /s /q`, registry edits).
- Cloud database dependencies (all state stays local in SQLite/JSON).