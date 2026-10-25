import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from config import settings
from core.tts import tts_worker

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


manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Store running event loop for threadsafe callbacks
    loop = asyncio.get_running_loop()
    manager.set_loop(loop)
    logger.info("Kairo FastAPI Server initialized and ready.")
    yield
    logger.info("Shutting down Kairo server...")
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
                await manager.set_state("LISTENING")

            elif msg_type == "STOP_LISTENING":
                await manager.set_state("IDLE")

            elif msg_type == "STOP_SPEAKING":
                tts_worker.stop_speaking()
                await manager.set_state("IDLE")

            elif msg_type == "TEXT_COMMAND":
                text = payload.get("text", "").strip()
                if text:
                    await manager.broadcast_transcript(role="user", text=text)
                    await manager.set_state("THINKING")
                    # Skeleton response in Phase 1 (Groq tool dispatch wired in Phase 2)
                    reply = f"Kairo core active. Echo: {text}"
                    await manager.broadcast_transcript(role="assistant", text=reply)
                    
                    def on_start() -> None:
                        manager.set_state_threadsafe("SPEAKING")

                    def on_complete() -> None:
                        manager.set_state_threadsafe("IDLE")

                    tts_worker.speak(reply, on_start=on_start, on_complete=on_complete)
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
