# Agent Engineering Rules & Guardrails

## 1. Strict Constraints (Read Before Every Edit)
- **NO Hallucinated Model Names:** NEVER use `llama3-70b-8192`, `llama3-8b-8192`, or `llama-3.3-70b-versatile` (deprecated). ALWAYS use `openai/gpt-oss-120b` for primary reasoning & tool-calling, `qwen/qwen3.8-27b` for stateless screen vision, and `whisper-large-v3-turbo` for Groq audio transcription.
- **NO Blocking Calls on FastAPI Event Loop:** `pyttsx3.runAndWait()` and `SpeechRecognition` microphone listening are synchronous blocking calls. They MUST run inside a dedicated `threading.Thread` + `queue.Queue` worker or `asyncio.to_thread()`.
- **NO Unrequested Dependencies:** Do not install LangChain, LlamaIndex, or Docker. Use the official `groq` Python SDK directly with native JSON tool definitions.
- **OS Safety Whitelist:** `os_control.py` must only launch applications mapped in a strict `ALLOWED_APPS` dictionary. Never pass raw LLM output directly into `os.system()` or `subprocess.Popen(..., shell=True)`.

## 2. Coding Standards
- **Python:** Python 3.10+ type hints on all functions. Use `pydantic` v2 for all request/response schemas. Catch hardware exceptions (e.g., missing microphone or `pycaw` COM init failure) gracefully so the server never crashes.
- **React/Frontend:** Functional components with strict TypeScript interfaces. Implement automatic WebSocket reconnection with exponential backoff inside `useAssistantSocket.ts`.
- **State Persistence:** Every completed task in `docs/TASKS.md` must immediately be logged in `docs/MEMORY.md` before starting the next task.