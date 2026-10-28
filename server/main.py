import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
import re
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
from tools import file_reader, os_control, reminders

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

# Direct tool registry — bypasses LLM for instant hardware control
DIRECT_TOOL_REGISTRY: Dict[str, Any] = {
    "lock_screen": os_control.lock_screen,
    "take_screenshot": os_control.take_screenshot,
    "mute_volume": os_control.mute_volume,
    "set_volume": os_control.set_volume,
}


def parse_imperative_os_command(text: str) -> Optional[Dict[str, Any]]:
    """
    Fast deterministic intent router for imperative OS actions (English & Hinglish).
    Bypasses LLM for 0ms latency and 100% execution reliability on core actions.
    Returns dict with 'tool' and 'args' if matched, otherwise None.
    """
    clean = text.lower().strip()
    if not clean:
        return None

    # Informational question check — questions should route to LLM
    if re.search(r"^(where|how|why|what|when|which|kahan|kaise|kyun|kya)\b|\?$", clean):
        return None

    # 1. Screen Lock: e.g. "lock screen", "lock the pc", "screen lock", "lock workstation"
    if re.search(r"\b(lock\s*(?:the\s+|my\s+)?(screen|pc|workstation)|screen\s*lock)\b", clean):
        return {"tool": "lock_screen", "args": {}}

    # 2. Screenshot: e.g. "take a screenshot", "capture screen", "screenshot lo", "screenshot kheecho"
    if re.search(r"\b(take\s*(?:a\s*)?screenshot|capture\s*(?:the\s+)?(screen|screenshot)|screenshot\s*(lo|kheecho|capture))\b", clean):
        return {"tool": "take_screenshot", "args": {}}

    # 3. Mute / Unmute (Toggle): e.g. "mute", "unmute", "awaaz band"
    if re.search(r"\b(mute|unmute|awaaz\s*band)\b", clean):
        return {"tool": "mute_volume", "args": {"state": None}}

    # 4. Volume Set: e.g. "set volume to 50", "volume 70"
    vol_match = re.search(r"\b(?:set\s*volume\s*(?:to\s*)?(\d+)|volume\s*(\d+))\b", clean)
    if vol_match:
        val_str = vol_match.group(1) or vol_match.group(2)
        try:
            level = max(0, min(100, int(val_str)))
            return {"tool": "set_volume", "args": {"level": level}}
        except ValueError:
            pass

    return None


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


async def handle_user_command(text: str, is_voice: bool = False) -> None:
    """
    Process incoming user voice or text command.
    Checks deterministic fast-path OS intent router first.
    If matched, executes direct tool without LLM roundtrip.
    Otherwise dispatches to Groq LLM brain.
    Modality mirroring:
    - is_voice=True  → broadcast transcript + trigger TTS + start barge-in monitor.
    - is_voice=False → broadcast transcript only, no TTS (text in → text out).
    """
    clean_text = text.strip()
    if not clean_text:
        return

    await manager.broadcast_transcript(role="user", text=clean_text)

    # 1. Fast-Path Deterministic Intent Router for Imperative OS Actions
    fast_tool = parse_imperative_os_command(clean_text)
    if fast_tool:
        tool_name = fast_tool["tool"]
        args = fast_tool["args"]
        handler = DIRECT_TOOL_REGISTRY.get(tool_name)
        if handler:
            logger.info(f"Fast-path OS command matched: '{clean_text}' -> {tool_name}({args})")
            try:
                tool_result = await asyncio.to_thread(handler, **args)
                status = tool_result.get("status", "success")
                detail = tool_result.get("message", "Done.")
            except Exception as e:
                status = "error"
                detail = str(e)

            await manager.broadcast_tool_execution(tool=tool_name, status=status, detail=detail)
            await manager.broadcast_transcript(role="assistant", text=detail)

            if is_voice:
                def on_start() -> None:
                    manager.set_state_threadsafe("SPEAKING")
                    if manager._loop and manager._loop.is_running():
                        asyncio.run_coroutine_threadsafe(
                            _start_barge_in_monitor_async(), manager._loop
                        )

                def on_complete() -> None:
                    stt_recorder.stop_barge_in_monitor()
                    if manager.current_state == "SPEAKING":
                        manager.set_state_threadsafe("IDLE")

                tts_worker.speak(detail, on_start=on_start, on_complete=on_complete)
            else:
                await manager.set_state("IDLE")
            return

    # 2. General Intent & Flexible Query Processing via Groq LLM Brain
    await manager.set_state("THINKING")

    try:
        result: LLMResult = await asyncio.to_thread(
            groq_brain.process_message,
            clean_text,
            file_context=active_file_context,
        )

        for event in result.tool_events:
            await manager.broadcast_tool_execution(
                tool=event["tool"],
                status=event["status"],
                detail=event["detail"],
            )

        await manager.broadcast_transcript(role="assistant", text=result.text)

        if is_voice:
            # Voice in → Voice out: trigger TTS and start barge-in after speech begins
            def on_start() -> None:
                manager.set_state_threadsafe("SPEAKING")
                # Start barge-in monitor after TTS begins (grace window applied inside stt.py)
                if manager._loop and manager._loop.is_running():
                    asyncio.run_coroutine_threadsafe(
                        _start_barge_in_monitor_async(), manager._loop
                    )

            def on_complete() -> None:
                stt_recorder.stop_barge_in_monitor()
                if manager.current_state == "SPEAKING":
                    manager.set_state_threadsafe("IDLE")

            tts_worker.speak(result.text, on_start=on_start, on_complete=on_complete)
        else:
            # Text in → Text out: no TTS
            await manager.set_state("IDLE")

    except Exception as e:
        logger.error(f"Error handling command '{clean_text}': {e}")
        await manager.broadcast_transcript(role="assistant", text=f"System error: {e}")
        await manager.set_state("IDLE")


async def _start_barge_in_monitor_async() -> None:
    """Async wrapper to start barge-in monitor with threadsafe callbacks."""
    loop = manager._loop

    async def _handle_barge_in() -> None:
        tts_worker.stop_speaking()
        await manager.set_state("LISTENING")

    async def _handle_vad_auto_stop() -> None:
        text = await asyncio.to_thread(stt_recorder.stop_and_transcribe)
        if text:
            await handle_user_command(text, is_voice=True)
        else:
            await manager.set_state("IDLE")

    stt_recorder.start_barge_in_monitor(
        on_barge_in=_handle_barge_in,
        on_auto_stop=_handle_vad_auto_stop,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()
    manager.set_loop(loop)
    stt_recorder.set_event_loop(loop)  # Register loop for threadsafe VAD callbacks

    memory_db.init_db()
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


# --- Universal File Reader REST Endpoints ---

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

        active_file_context["filename"] = file.filename
        active_file_context["content"] = parsed["content"]
        active_file_context["char_count"] = parsed["char_count"]
        active_file_context["truncated"] = parsed["truncated"]

        logger.info(f"Loaded file '{file.filename}' into active context ({parsed['char_count']} chars).")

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
    return ContextResponse(
        active=bool(active_file_context["filename"]),
        filename=active_file_context["filename"],
        char_count=active_file_context["char_count"],
        truncated=active_file_context["truncated"],
    )


@app.delete("/api/context")
async def clear_active_context() -> Dict[str, Any]:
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
                async def _vad_auto_stop_cb() -> None:
                    text = await asyncio.to_thread(stt_recorder.stop_and_transcribe)
                    if text:
                        await handle_user_command(text, is_voice=True)
                    else:
                        await manager.set_state("IDLE")

                started = await asyncio.to_thread(stt_recorder.start_recording, _vad_auto_stop_cb)
                if started:
                    await manager.set_state("LISTENING")

            elif msg_type == "STOP_LISTENING":
                await manager.set_state("THINKING")
                transcribed_text = await asyncio.to_thread(stt_recorder.stop_and_transcribe)
                if transcribed_text:
                    await handle_user_command(transcribed_text, is_voice=True)
                else:
                    await manager.set_state("IDLE")

            elif msg_type == "STOP_SPEAKING":
                tts_worker.stop_speaking()
                stt_recorder.stop_barge_in_monitor()
                await manager.set_state("IDLE")

            elif msg_type == "TEXT_COMMAND":
                text = payload.get("text", "").strip()
                if text:
                    await handle_user_command(text, is_voice=False)

            elif msg_type == "DIRECT_TOOL":
                # Bypass LLM — execute OS tool directly for instant hardware control
                tool_name = payload.get("tool", "")
                args = payload.get("args", {})
                handler = DIRECT_TOOL_REGISTRY.get(tool_name)
                if handler:
                    try:
                        tool_result = await asyncio.to_thread(handler, **args)
                        status = tool_result.get("status", "success")
                        detail = tool_result.get("message", "Done.")
                    except Exception as e:
                        status = "error"
                        detail = str(e)
                    await manager.broadcast_tool_execution(tool=tool_name, status=status, detail=detail)
                    await manager.broadcast_transcript(role="assistant", text=detail)
                else:
                    logger.warning(f"Unknown direct tool requested: '{tool_name}'")
                    await manager.broadcast_transcript(
                        role="assistant", text=f"Unknown tool: {tool_name}"
                    )
                await manager.set_state("IDLE")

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
