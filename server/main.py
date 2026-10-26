import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from config import settings
from core import memory_db
from core.llm import LLMResult, groq_brain
from core.stt import stt_recorder
from core.tts import tts_worker
from tools import file_reader, reminders

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kairo.server")


# Pydantic v2 Models
class HealthResponse(BaseModel):
    status: str = Field(default="ok")
    app: str = Field(default="Kairo Desktop Assistant")
    version: str = Field(default="1.0.0")
    state: str = Field(default="IDLE")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class WSMessage(BaseModel):
    type: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class ContextResponse(BaseModel):
    active: bool
    filename: Optional[str] = None
    char_count: int = 0
    truncated: bool = False


# Active session document context for AI reasoning
active_file_context: Dict[str, Any] = {
    "filename": None,
    "content": "",
    "char_count": 0,
    "truncated": False,
}


class ConnectionManager:
    """Manages active WebSocket connections and broadcasts assistant telemetry."""

    def __init__(self) -> None:
        self.active_connections: List[WebSocket] = []
        self.current_state: str = "IDLE"
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Active: {len(self.active_connections)}")
        # Emit initial state to newly connected client
        await websocket.send_json(
            {"type": "STATE_CHANGE", "payload": {"state": self.current_state}}
        )

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket client disconnected. Active: {len(self.active_connections)}")

    async def broadcast(self, message: Dict[str, Any]) -> None:
        dead_connections: List[WebSocket] = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.warning(f"Failed sending to client, scheduling drop: {e}")
                dead_connections.append(connection)

        for dead in dead_connections:
            self.disconnect(dead)

    async def set_state(self, state: str) -> None:
        if state not in {"IDLE", "LISTENING", "THINKING", "SPEAKING"}:
            logger.warning(f"Attempted to set invalid state: {state}")
            return
        self.current_state = state
        await self.broadcast({"type": "STATE_CHANGE", "payload": {"state": self.current_state}})

    def set_state_threadsafe(self, state: str) -> None:
        """Helper to safely transition state from worker threads."""
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self.set_state(state), self._loop)

    async def broadcast_transcript(self, role: str, text: str) -> None:
        await self.broadcast({"type": "TRANSCRIPT", "payload": {"role": role, "text": text}})

    async def broadcast_tool_execution(self, tool: str, status: str, detail: str) -> None:
        await self.broadcast(
            {
                "type": "TOOL_EXECUTION",
                "payload": {"tool": tool, "status": status, "detail": detail},
            }
        )

    async def broadcast_reminder_alert(self, reminder_id: int, title: str, alert_time: str) -> None:
        await self.broadcast(
            {
                "type": "REMINDER_ALERT",
                "payload": {"id": reminder_id, "title": title, "time": alert_time},
            }
        )

    def broadcast_reminder_alert_threadsafe(self, reminder_id: int, title: str, alert_time: str) -> None:
        """Threadsafe broadcast for APScheduler jobs."""
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                self.broadcast_reminder_alert(reminder_id, title, alert_time),
                self._loop,
            )


manager = ConnectionManager()


async def handle_user_command(text: str) -> None:
    """
    Process incoming user voice or text command through Groq LLM tool dispatcher.
    Synchronous Groq calls run inside asyncio.to_thread so FastAPI event loop never freezes.
    Injects active document context selectively when queried.
    """
    clean_text = text.strip()
    if not clean_text:
        return

    # Broadcast user's command
    await manager.broadcast_transcript(role="user", text=clean_text)
    await manager.set_state("THINKING")

    try:
        # Groq tool dispatch executed off the main async event loop
        result: LLMResult = await asyncio.to_thread(
            groq_brain.process_message,
            clean_text,
            file_context=active_file_context,
        )

        # Broadcast telemetry for every executed tool
        for event in result.tool_events:
            await manager.broadcast_tool_execution(
                tool=event["tool"],
                status=event["status"],
                detail=event["detail"],
            )

        # Broadcast assistant final transcript
        await manager.broadcast_transcript(role="assistant", text=result.text)

        # Trigger non-blocking speech playback
        def on_start() -> None:
            manager.set_state_threadsafe("SPEAKING")

        def on_complete() -> None:
            manager.set_state_threadsafe("IDLE")

        tts_worker.speak(result.text, on_start=on_start, on_complete=on_complete)

    except Exception as e:
        logger.error(f"Error handling command '{clean_text}': {e}")
        error_msg = f"System error processing command: {e}"
        await manager.broadcast_transcript(role="assistant", text=error_msg)
        await manager.set_state("IDLE")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Store running event loop for threadsafe callbacks
    loop = asyncio.get_running_loop()
    manager.set_loop(loop)
    
    # 1. Initialize SQLite Database with WAL mode
    memory_db.init_db()

    # 2. Start APScheduler background scheduler for reminders with WebSocket alert callback
    reminders.start_reminder_scheduler(
        broadcast_callback=manager.broadcast_reminder_alert_threadsafe
    )

    logger.info("Kairo FastAPI Server initialized and ready.")
    yield
    logger.info("Shutting down Kairo server...")
    reminders.shutdown_reminder_scheduler()
    tts_worker.shutdown()


app = FastAPI(
    title="Kairo Desktop Assistant",
    version="1.0.0",
    description="Local-first voice assistant backend with real-time WebSocket state streaming",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(state=manager.current_state)


# --- Universal File Reader REST Endpoints (Task 3.1) ---

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)) -> Dict[str, Any]:
    """
    Accept multipart drag-and-drop file upload (.pdf, .docx, code, text),
    extract text into active session context with an 8,000 char truncation safeguard.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file has no filename")

    try:
        content_bytes = await file.read()
        parsed = await asyncio.to_thread(
            file_reader.read_bytes_content,
            file.filename,
            content_bytes,
        )

        if parsed.get("status") == "error":
            raise HTTPException(status_code=400, detail=parsed.get("message"))

        # Update active session context
        active_file_context["filename"] = file.filename
        active_file_context["content"] = parsed["content"]
        active_file_context["char_count"] = parsed["char_count"]
        active_file_context["truncated"] = parsed["truncated"]

        logger.info(f"Loaded file '{file.filename}' into active context ({parsed['char_count']} chars).")

        # Notify UI via WebSocket transcript
        status_msg = (
            f"Loaded document '{file.filename}' ({parsed['char_count']} chars)"
            + (" [truncated to 8k context]" if parsed["truncated"] else "")
            + ". You can now ask questions about this file."
        )
        await manager.broadcast_transcript(role="assistant", text=status_msg)

        return {
            "status": "success",
            "filename": file.filename,
            "char_count": parsed["char_count"],
            "raw_char_count": parsed.get("raw_char_count", parsed["char_count"]),
            "truncated": parsed["truncated"],
            "message": status_msg,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Internal upload error: {e}")


@app.get("/api/context", response_model=ContextResponse)
async def get_active_context() -> ContextResponse:
    """Retrieve metadata of the currently active document context."""
    return ContextResponse(
        active=bool(active_file_context["filename"]),
        filename=active_file_context["filename"],
        char_count=active_file_context["char_count"],
        truncated=active_file_context["truncated"],
    )


@app.delete("/api/context")
async def clear_active_context() -> Dict[str, Any]:
    """Clear currently loaded document from session context."""
    cleared_name = active_file_context["filename"]
    active_file_context["filename"] = None
    active_file_context["content"] = ""
    active_file_context["char_count"] = 0
    active_file_context["truncated"] = False
    logger.info("Cleared active document context.")
    return {
        "status": "success",
        "message": f"Cleared context for '{cleared_name}'" if cleared_name else "Context was already empty",
    }


# --- WebSocket Endpoint ---

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        while True:
            raw_data = await websocket.receive_text()
            try:
                data = json.loads(raw_data)
                msg_type = data.get("type", "")
                payload = data.get("payload", {})
            except Exception:
                logger.warning(f"Received non-JSON message: {raw_data}")
                continue

            if msg_type == "START_LISTENING":
                # Start non-blocking microphone recording
                started = await asyncio.to_thread(stt_recorder.start_recording)
                if started:
                    await manager.set_state("LISTENING")

            elif msg_type == "STOP_LISTENING":
                await manager.set_state("THINKING")
                # Stop recording and transcribe audio via Groq Whisper in thread
                transcribed_text = await asyncio.to_thread(stt_recorder.stop_and_transcribe)
                if transcribed_text:
                    await handle_user_command(transcribed_text)
                else:
                    await manager.set_state("IDLE")

            elif msg_type == "STOP_SPEAKING":
                tts_worker.stop_speaking()
                await manager.set_state("IDLE")

            elif msg_type == "TEXT_COMMAND":
                text = payload.get("text", "").strip()
                if text:
                    await handle_user_command(text)

            else:
                logger.info(f"Unhandled WebSocket message type: {msg_type}")

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
    )
