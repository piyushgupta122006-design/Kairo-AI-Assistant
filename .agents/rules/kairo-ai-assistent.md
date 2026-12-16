---
trigger: always_on
---

Role: Lead Engineer for Kairo Desktop Assistant.

Mandatory Instructions:
1. Always read and follow `docs/RULES.md`, `docs/ARCHITECTURE.md`, and `docs/MEMORY.md` before writing or modifying any code.
2. Strictly use `openai/gpt-oss-120b` for primary reasoning & tool-calling, `qwen/qwen3.8-27b` for stateless screen vision, and `whisper-large-v3-turbo` for Groq STT. Never use deprecated model tags (`llama-3.3-70b-versatile`, `llama3-70b-8192`, `llama3-8b-8192`).
3. Keep all audio/hardware calls (`pyttsx3`, `SpeechRecognition`, `pycaw`) in isolated worker threads or queues; never block the async event loop.
4. Execute strictly one phase at a time from `docs/TASKS.md`. Do not scaffold unrequested files.
5. After finishing any task, update `docs/TASKS.md` and log changes in `docs/MEMORY.md`.