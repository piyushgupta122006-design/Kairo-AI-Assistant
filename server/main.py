from pathlib import Path
import sys
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent if "tools" in __file__ else Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent if "main.py" in __file__ else Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import ast
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from config import settings
from core import memory_db
from core.llm import (
    LLMResult,
    _VISION_API_ERROR,
    _VISION_EMPTY_ERROR,
    _VISION_FAILURE_MESSAGES,
    groq_brain,
)
from core.stt import stt_recorder
from core.tts import tts_worker
from server.tools import screen_vision
from tools import file_reader, notifications, os_control, reminders, system_health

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


class MetricsResponse(BaseModel):
    cpu_percent: Optional[float] = None
    ram_percent: Optional[float] = None
    ram_available_gb: Optional[float] = None
    battery_percent: Optional[int] = None
    battery_plugged: Optional[bool] = None
    has_battery: bool = False
    status: str = "success"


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
    "launch_app": os_control.launch_app,
    "send_toast": notifications.send_toast_tool,
    "notify": notifications.send_toast_tool,
    "get_battery": system_health.battery_status_tool,
    "system_status": system_health.system_metrics_tool,
    "get_cpu": system_health.cpu_status_tool,
    "get_ram": system_health.ram_status_tool,
    "stop_assistant": os_control.stop_assistant,
}


_LEADING_WAKE_PREFIX_RE = re.compile(r"^(?:hey\s+)?kairo[,:\s]+")
_LEADING_FILLER_CONJ_RE = re.compile(r"^(?:and|aur|also)\s+")
_CLAUSE_CONJUNCTION_RE = re.compile(
    r"\b(?:and|aur|also|phir|then|plus|saath\s+mein|sath\s+mein|as\s+well\s+as)\b|[;,]"
)

_COMPOUND_APP_CANONICAL: Dict[str, str] = {
    "vs code": "code",
    "code": "code",
    "calc": "calc",
    "calculator": "calc",
    "browser": "chrome",
    "chrome": "chrome",
    "file explorer": "explorer",
    "explorer": "explorer",
    "notepad": "notepad",
    "terminal": "terminal",
    "cmd": "cmd",
}
_COMPOUND_APP_NAME_RE = re.compile(
    r"\b(vs\s*code|file\s*explorer|chrome|browser|code|notepad|calculator|calc|explorer|terminal|cmd)\b"
)

_COMPOUND_INTENT_PATTERNS: List[tuple[str, re.Pattern[str]]] = [
    (
        "telemetry",
        re.compile(
            r"\b(?:cpu|ram|memory|battery(?:\s+(?:status|percentage|percent|level|life|check|kitni|kya))?"
            r"|(?:laptop\s+)?charge|system\s*(?:status|stats|state|set\s*us|health|metrics|report))\b"
        ),
    ),
    (
        "vision",
        re.compile(
            r"\b(?:"
            r"what(?:'s|s|\s+is|\s+are|\s+(?:do|can)\s+you\s+see)\s+(?:[\w']+\s+){0,3}(?:on|in)\s+(?:the\s+|my\s+|this\s+)?screen"
            r"|(?:read|analyze|analyse|inspect|scan|describe|summarize|summarise|explain|debug|look\s+at)\s+(?:[\w']+\s+){0,5}(?:the\s+|my\s+|this\s+)?screen"
            r"|(?:check|show(?:\s+me)?|tell\s+me)\s+(?!(?:(?:the|my|this|current)\s+)?(?:cpu|ram|memory|battery|(?:laptop\s+)?charge|system\s*(?:status|stats|state|set\s*us|health|metrics|report))\b)(?:[\w']+\s+){0,5}(?:the\s+|my\s+|this\s+)?screen"
            r"|screen\s+(?:par|pe|me|mein)\s+(?:kya|kaun|kon|kuch|error|likha)"
            r"|screen\s+(?:dekh\w*|padh\w*|check\s*karo|analyze\s*karo|analyse\s*karo|inspect\s*karo|samjhao|batao)"
            r")\b"
            r"(?!\s+(?:brightness|resolution|time|timeout|size|refresh|recording|settings?|lock|vision|analysis|capture|sharing|recorder|reader|saver))"
        ),
    ),
    ("lock", re.compile(r"\b(?:lock\s*(?:the\s+|my\s+)?(?:screen|pc|workstation)|screen\s*lock)\b")),
    ("screenshot", re.compile(r"\b(?:screenshot|capture\s*(?:the\s+)?screen)\b")),
    ("mute", re.compile(r"\b(?:unmute|mute|mu\s*to\s*volume|awaaz\s*(?:band|chalu))\b")),
    (
        "volume",
        re.compile(
            r"\b(?:set\s*(?:the\s+|system\s+|master\s+|sound\s+)?volume(?:\s*(?:to\s*)?\d+(?!\w)%?)?"
            r"|volume\s*(?:to\s*)?\d+(?!\w)%?"
            r"|\d+%?\s*volume\b"
            r"|volume\s+(?:up|down|badhao|kam|kar\s*(?:o|do))\b)"
        ),
    ),
    (
        "app_launch",
        re.compile(
            r"\b(?:(?:open|launch|start|run)\s+(?:chrome|browser|vs\s*code|code|notepad|calc|calculator|explorer|file\s*explorer|terminal|cmd)"
            r"|(?:chrome|browser|vs\s*code|code|notepad|calc|calculator|explorer|file\s*explorer|terminal|cmd)\s+(?:kholo|chalu\s*karo|open\s*karo))\b"
        ),
    ),
    ("toast", re.compile(r"\b(?:test\s+(?:a\s+)?notification|send\s+(?:a\s+)?toast|test\s+toast|notification\s+(?:test|bhejo|dikhao))\b")),
    ("reminder", re.compile(r"\b(?:remind(?:er|ers)?|alarm|timer|yad|yaad)\b")),
    ("document", re.compile(r"\b(?:uploaded|document|pdf|docx|doc|file(?!\s+explorer\b)|(?<!system\s)report|attached)\b")),
    ("search", re.compile(r"\b(?:web\s+search|search\b(?!\s+(?:on\s+)?(?:my\s+)?screen\b)|look\s+up|google\b(?!\s+chrome\b))\b")),
]


def _is_compound_intent(clean: str) -> bool:
    """Return True when a prompt joins 2+ distinct actionable domains or 2+ apps with a conjunction."""
    normalized = _LEADING_WAKE_PREFIX_RE.sub("", clean).strip()
    normalized = _LEADING_FILLER_CONJ_RE.sub("", normalized).strip()
    if not _CLAUSE_CONJUNCTION_RE.search(normalized):
        return False

    matched_domains = 0
    matched_app_launch = False
    for name, pattern in _COMPOUND_INTENT_PATTERNS:
        if pattern.search(normalized):
            matched_domains += 1
            if name == "app_launch":
                matched_app_launch = True
            if matched_domains >= 2:
                return True

    if matched_app_launch:
        apps = {
            _COMPOUND_APP_CANONICAL[re.sub(r"\s+", " ", m.group(1))]
            for m in _COMPOUND_APP_NAME_RE.finditer(normalized)
        }
        if len(apps) >= 2:
            return True

    return False


def parse_imperative_os_command(text: str) -> Optional[Dict[str, Any]]:
    """
    Fast deterministic intent router for imperative OS actions (English & Hinglish).
    Bypasses LLM for 0ms latency and 100% execution reliability on core actions.
    Returns dict with 'tool' and 'args' if matched, otherwise None.
    """
    clean = re.sub(r"[?!.]+$", "", text.lower().strip()).strip()
    if not clean:
        return None

    # 0. Pure Stop / Dismiss Intent (Evaluated before Negation Guard)
    # Immediately catches dismissal commands without falling through to Negation Guard or LLM
    stop_pattern = r"^(?:(?:kairo\s+)?stop(?:\s+(?:speaking|talking|it|now|please))?|cancel|chup(?:\s+(?:ho\s+jao|raho))?|bas(?:\s+karo)?|ruk\s*jao?|shut\s*up|quiet)$"
    if clean in {"stop", "cancel", "chup", "bas", "ruk jao", "quiet", "shut up", "ruk ja"} or re.match(stop_pattern, clean):
        return {"tool": "stop_assistant", "args": {}}

    # 1. Strict Negation Guard: phrases like "screen lock mat karo" or "don't mute" must NEVER execute OS tools
    if re.search(r"\b(don't|do\s+not|not|never|mat|nahi|na|stop)\b", clean):
        return None

    # Explanatory / educational questions must always route to LLM
    if re.search(r"\b(how|why)\s+(?:does|do|is|are|can)\b|\bhow\s+to\b", clean):
        return None

    # Explicit web search / Hinglish lookup commands must never hit telemetry, vision, or OS fast-paths
    if re.search(
        r"\b(?:web\s+search|search\b(?!\s+(?:on\s+)?(?:my\s+)?screen\b)|look\s+up)\b"
        r"|(?<!\bopen\s)(?<!\blaunch\s)(?<!\bstart\s)\bgoogle\b(?!\s+chrome\b)"
        r"|\b(?:google|search)\s+kar(?:o|\s+do)\b",
        clean,
    ):
        return None

    # Compound Multi-Intent Guard: defer prompts pairing 2+ distinct domains or 2+ apps to GroqBrain
    if _is_compound_intent(clean):
        return None

    # 2. Granular & Full System Telemetry (evaluated before Vision so "check CPU on my screen" stays local)
    if not re.search(r"\bexplain\b", clean):
        # Multi-metric telemetry (e.g. "check CPU and RAM", "CPU aur RAM check karo", "check CPU and battery")
        # routes directly to full system_status snapshot with zero LLM latency.
        metric_count = sum(
            bool(re.search(pat, clean))
            for pat in (
                r"\bcpu\b",
                r"\b(?:ram|memory)\b",
                r"\b(?:battery|(?:laptop\s+)?charge)\b",
            )
        )
        if (
            metric_count >= 2
            and re.search(
                r"\b(?:check|show|tell|get|status|stats|metrics|usage|utilization|percent|percentage|level|load|available|left|report|health|kitn[ai]|batao|dikhao)\b",
                clean,
            )
            and not re.search(
                r"\b(?:work|works|working|made|invented|type|types|history|difference|compare|comparison|vs|versus|better|faster)\b",
                clean,
            )
        ):
            return {"tool": "system_status", "args": {}}

        # CPU specific telemetry
        if re.search(
            r"\b(?:cpu\s*(?:usage|utilization|status|percentage|percent|load)|(?:kitna\s+)?cpu\s*usage|(?:check|show(?:\s+me)?|tell\s+me|get)\s+(?:the\s+|my\s+)?cpu)\b",
            clean,
        ):
            return {"tool": "get_cpu", "args": {}}

        # RAM / Memory specific telemetry
        if re.search(
            r"\b(?:(?:ram|memory)\s*(?:usage|utilization|status|percentage|percent|available|left)|(?:kitna\s+)?(?:ram|memory)\s*usage|(?:check|show(?:\s+me)?|tell\s+me|get)\s+(?:the\s+|my\s+)?(?:ram|memory))\b",
            clean,
        ):
            return {"tool": "get_ram", "args": {}}

        # Full System Telemetry (handles 'tell me system status', 'system status?', 'system stats', 'and the system set us')
        if re.search(r"\b(?:system\s*(?:status|stats|state|set\s*us|health|metrics|report))\b", clean):
            return {"tool": "system_status", "args": {}}

        # Battery Telemetry (handles 'battery status?', 'battery kitni hai?', 'laptop charge')
        if re.search(r"\b(?:battery(?:\s*(?:status|percentage|percent|level|kitni\s*hai|kya\s*hai|life|check))?|(?:kitna\s+)?(?:battery\s+)?charge(?:\s*kitna\s*hai)?|laptop\s+charge)\b", clean):
            if not re.search(r"\b(work|works|working|made|invented|type|types|history)\b", clean):
                return {"tool": "get_battery", "args": {}}

    # 3. Fast-Path Screen Vision (English & Hinglish)
    # Evaluated before generic "explain" / "what" LLM guards so "explain the error on my screen"
    # and "what is on my screen" route directly to qwen/qwen3.8-27b (1 API hop instead of 3).
    # Excludes disk-save screenshots, lock-screen, OS/hardware screen nouns, and meta vision queries.
    if not re.search(
        r"\b(?:screenshots?|save\s+(?:the\s+|my\s+)?screen|lock\s+(?:the\s+|my\s+)?screen|screen\s+(?:lock|vision|analysis|capture|sharing|recorder|reader|saver))\b",
        clean,
    ):
        _screen_noun_guard = r"(?!\s+(?:brightness|resolution|time|timeout|size|refresh|recording|settings?))"
        _vision_noun_or_state = (
            r"(?:the|this|that|an?|error|issue|bug|warning|message|text|code|"
            r"window|app|page|dialog|popup|alert|happening|shown|displayed|written|visible|going|"
            r"open|currently|running|wrong|active|selected)"
        )
        vision_patterns = [
            rf"\b(?:read|analyze|analyse|inspect|check|scan|describe|summarize|summarise|look\s+at)\s+(?:the\s+|my\s+|this\s+)?screen\b{_screen_noun_guard}",
            rf"\b(?:read|analyze|analyse|inspect|check|explain|debug|describe|summarize|summarise|tell\s+me|show(?:\s+me)?)\s+(?:what(?:'s|s|\s+is|\s+are)\s+)?(?:[\w']+\s+){{0,5}}(?:on|in)\s+(?:the\s+|my\s+|this\s+)?screen\b{_screen_noun_guard}",
            rf"\bexplain\s+(?:my|this)\s+screen\b{_screen_noun_guard}",
            rf"\bwhat(?:'s|s|\s+is|\s+are|\s+(?:error|issue|bug|warning|message|text|code|window|app|page)\s+is|\s+(?:do|can)\s+you\s+see)\s+(?:{_vision_noun_or_state}\s+){{0,3}}(?:on|in)\s+(?:the\s+|my\s+|this\s+)?screen\b{_screen_noun_guard}",
            r"\b(?:kya\s+)?(?:mere|meri|mera|the|my|is)?\s*screen\s+(?:par|pe|me|mein)\s+(?:kya|kaun|kon|kuch|error|likha)\b",
            r"\b(?:mere|meri|mera|the|my|is)?\s*screen\s+(?:dekh(?:\s*(?:kar|ke|lo))?|dekhkar|dekhke|dekho|padh(?:\s*(?:kar|ke|lo))?|padhkar|padhke|padho|check\s*karo|analyze\s*karo|analyse\s*karo|inspect\s*karo|samjhao|batao)\b",
        ]
        if any(re.search(pat, clean) for pat in vision_patterns):
            return {"tool": "analyze_screen", "args": {"question": text.strip()}}

    if re.search(r"\bexplain\b", clean):
        return None

    # 4. Informational question check — non-telemetry, non-vision questions should route to LLM
    if re.search(r"^(where|how|why|what|when|which|kahan|kaise|kyun|kya)\b", clean):
        return None

    # 5. Screen Lock: e.g. "lock screen", "lock the pc", "screen lock", "lock workstation"
    if re.search(r"\b(lock\s*(?:the\s+|my\s+)?(screen|pc|workstation)|screen\s*lock)\b", clean):
        return {"tool": "lock_screen", "args": {}}

    # 6. Screenshot: e.g. "take a screenshot", "capture screen", "screenshot", "ek screenshot", "screenshot lo"
    if re.search(r"\b(?:take\s*(?:a\s*)?screenshot|capture\s*(?:the\s+)?(?:screen|screenshot)|(?:ek\s+)?screenshot(?:\s*(?:lo|kheecho|capture))?)\b", clean):
        return {"tool": "take_screenshot", "args": {}}

    # 7. Mute / Unmute & Phonetic Mishearings (e.g. "mute", "unmute", "mute volume", "mu to volume", "mute karo", "volume mute", "awaaz band", "awaaz chalu")
    mute_pattern = r"\b(?:mute(?:\s*(?:the\s+)?volume|\s*kar\s*(?:o|do))?|volume\s*mute|mu\s*to\s*volume|unmute(?:\s*(?:the\s+)?volume|\s*kar\s*(?:o|do))?|awaaz\s*(?:band|chalu))\b"
    mute_match = re.search(mute_pattern, clean)
    if mute_match:
        matched = mute_match.group(0)
        if re.search(r"\b(?:unmute|awaaz\s*chalu)\b", matched):
            state = False
        elif re.search(r"\b(?:mu\s*to\s*volume|mute\s*(?:the\s+)?volume|volume\s*mute|mute\s*kar\s*(?:o|do)|awaaz\s*band)\b", matched):
            state = True
        else:
            # Standalone "mute" defaults to None (toggle)
            state = None
        return {"tool": "mute_volume", "args": {"state": state}}

    # 8. Volume Set: e.g. "set volume to 50", "set system volume to 40", "volume 70"
    vol_match = re.search(r"\b(?:set\s*(?:the\s+|system\s+|master\s+|sound\s+)?volume\s*(?:to\s*)?(\d+)|volume\s*(\d+))\b", clean)
    if vol_match:
        val_str = vol_match.group(1) or vol_match.group(2)
        try:
            level = max(0, min(100, int(val_str)))
            return {"tool": "set_volume", "args": {"level": level}}
        except ValueError:
            pass

    # 9. App Launch (English & Hinglish): e.g. "open chrome", "notepad kholo", "launch vs code", "calculator chalu karo"
    app_patterns = [
        r"\b(?:open|launch|start|run)\s+(chrome|browser|vs\s*code|code|notepad|calc|calculator|explorer|file\s*explorer|terminal|cmd)\b",
        r"\b(chrome|browser|vs\s*code|code|notepad|calc|calculator|explorer|file\s*explorer|terminal|cmd)\s+(?:kholo|chalu\s*karo|open\s*karo)\b",
    ]
    for pat in app_patterns:
        m = re.search(pat, clean)
        if m:
            raw_app = m.group(1).strip()
            app_mapping = {
                "vs code": "code",
                "code": "code",
                "calc": "calc",
                "calculator": "calc",
                "browser": "chrome",
                "chrome": "chrome",
                "file explorer": "explorer",
                "explorer": "explorer",
                "notepad": "notepad",
                "terminal": "terminal",
                "cmd": "cmd",
            }
            canonical_app = app_mapping.get(raw_app, raw_app)
            return {"tool": "launch_app", "args": {"app_name": canonical_app}}

    # 10. Test Toast Notification: e.g. "test notification", "send toast", "test toast", "notification test", "notification bhejo"
    if re.search(r"\b(?:test\s+(?:a\s+)?notification|send\s+(?:a\s+)?toast|test\s+toast|notification\s+(?:test|bhejo|dikhao))\b", clean):
        return {"tool": "send_toast", "args": {"title": "Kairo Assistant", "message": "Test notification from Kairo!"}}

    return None


# Track the last assistant speech for Lexical Echo Cancellation Guard
last_assistant_speech: Dict[str, Any] = {"text": "", "timestamp": 0.0}

# Common English stop words for robust lexical echo cancellation
STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "because", "as", "what",
    "which", "this", "that", "these", "those", "then", "just", "so", "than",
    "such", "both", "through", "about", "for", "is", "of", "while", "during",
    "to", "from", "in", "out", "on", "off", "over", "under", "again", "further",
    "once", "here", "there", "when", "where", "why", "how", "all",
    "any", "each", "few", "more", "most", "other", "some",
    "no", "nor", "not", "only", "own", "same", "too", "very",
    "s", "t", "can", "will", "don", "should", "now", "i", "me", "my", "myself",
    "we", "our", "ours", "ourselves", "you", "your", "yours", "yourself",
    "yourselves", "he", "him", "his", "himself", "she", "her", "hers",
    "herself", "it", "its", "itself", "they", "them", "their", "theirs",
    "themselves", "am", "are", "was", "were", "be", "been", "being", "have",
    "has", "had", "having", "do", "does", "did", "doing", "would", "could",
}


def is_acoustic_echo_of_assistant(user_text: str, assistant_text: str, is_reminder: Optional[bool] = None) -> bool:
    """
    Detect whether transcribed user speech is an acoustic echo of Kairo's own
    recently spoken TTS audio leaking into the microphone.
    Applies 4 guard checks:
    1. Single-token tail protection using EXACT set membership in asst_tokens (excluding stop words).
    2. Exact full-phrase match for reminders (or substring match for general queries >= 8 chars).
    3. Content-word overlap >= 0.60 across >= 2 content words (bypassed if reminder intent).
    4. Any consecutive 3-gram (3-word sequence) from user tokens matching assistant text (bypassed if reminder intent).
    """
    if not user_text or not assistant_text:
        return False

    norm_user = re.sub(r"[^\w\s]", "", user_text.replace("%", " percent ").lower()).strip()
    norm_asst = re.sub(r"[^\w\s]", "", assistant_text.replace("%", " percent ").lower()).strip()

    if not norm_user or not norm_asst:
        return False

    user_tokens = norm_user.split()
    asst_tokens = norm_asst.split()

    if not user_tokens or not asst_tokens:
        return False

    if is_reminder is None:
        is_reminder_intent = bool(re.search(r"\b(remind|reminder|alarm|timer|yad|yaad)\b", norm_user))
    else:
        is_reminder_intent = is_reminder

    # Single-token tail protection using EXACT set membership in asst_tokens (excluding common stop words)
    if len(user_tokens) == 1:
        token = user_tokens[0]
        if token in asst_tokens and token not in STOP_WORDS:
            return True
        return False

    # 1. Exact full-phrase match for reminders, or substring match for general queries (>= 8 chars)
    if is_reminder_intent:
        if norm_user == norm_asst:
            return True
    else:
        if len(norm_user) >= 8 and norm_user in norm_asst:
            return True

    # 2. Filter stop words and compute content-word overlap (requires overlap >= 0.60 across >= 2 words)
    if not is_reminder_intent:
        user_content_words = [w for w in user_tokens if w not in STOP_WORDS]
        asst_content_words = set(w for w in asst_tokens if w not in STOP_WORDS)

        if len(user_content_words) >= 2:
            overlap = sum(1 for w in user_content_words if w in asst_content_words) / len(user_content_words)
            if overlap >= 0.60:
                return True

    # 3. Check if any consecutive 3-gram from user tokens exists in normalized assistant text (bypassed for reminders)
    if not is_reminder_intent and len(user_tokens) >= 3:
        for i in range(len(user_tokens) - 2):
            trigram = " ".join(user_tokens[i : i + 3])
            if trigram in norm_asst:
                return True

    return False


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
        # Emit initial state and auto-barge-in setting to newly connected client
        await websocket.send_json(
            {"type": "STATE_CHANGE", "payload": {"state": self.current_state}}
        )
        await websocket.send_json(
            {
                "type": "BARGE_IN_STATUS",
                "payload": {"enabled": stt_recorder.auto_barge_in_enabled},
            }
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

    async def broadcast_barge_in_status(self, enabled: bool) -> None:
        await self.broadcast(
            {"type": "BARGE_IN_STATUS", "payload": {"enabled": bool(enabled)}}
        )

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


def _format_hud_tool_detail(tool_name: str, status: str, detail: str) -> str:
    """Normalize HUD TOOL_EXECUTION detail so vision and web search calls stay compact."""
    if tool_name == "analyze_screen":
        if status == "success":
            return "Analyzed active screen"
        clean_err = (detail or "").strip() or _VISION_API_ERROR
        return clean_err[:117] + "..." if len(clean_err) > 120 else clean_err
    if tool_name == "web_search":
        raw = (detail or "").strip()
        if status == "error":
            clean_err = re.sub(r"\b(?:https?://|www\.)\S+", "", raw, flags=re.IGNORECASE)
            clean_err = re.sub(r"\s+", " ", clean_err).strip() or "Web search failed."
            return clean_err[:117] + "..." if len(clean_err) > 120 else clean_err

        query_text = ""
        parsed_dict = False
        if raw.startswith("{") and ("'query'" in raw or '"query"' in raw):
            parsed: Any = None
            try:
                parsed = json.loads(raw)
            except Exception:
                try:
                    parsed = ast.literal_eval(raw)
                except Exception:
                    parsed = None
            if isinstance(parsed, dict):
                parsed_dict = True
                query_text = str(parsed.get("query") or "")
        if not parsed_dict:
            query_text = re.sub(r"^searched\s+web\s*:\s*", "", raw, flags=re.IGNORECASE)

        query_text = re.sub(r"\b(?:https?://|www\.)\S+", "", query_text, flags=re.IGNORECASE)
        query_text = re.sub(r"\s+", " ", query_text).strip()
        if not query_text:
            return "Searched web"
        formatted = f"Searched web: {query_text}"
        return formatted[:117] + "..." if len(formatted) > 120 else formatted
    return detail


async def _deliver_assistant_response(text: str, is_voice: bool) -> None:
    """Mirror modality: speak via SAPI5 + barge-in for voice input, else return to IDLE."""
    if is_voice:
        last_assistant_speech["text"] = text
        last_assistant_speech["timestamp"] = time.monotonic()

        def on_start() -> None:
            manager.set_state_threadsafe("SPEAKING")
            if manager._loop and manager._loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    _start_barge_in_monitor_async(), manager._loop
                )

        def on_complete() -> None:
            stt_recorder.stop_barge_in_monitor()
            if not stt_recorder.speech_detected or manager.current_state == "SPEAKING":
                manager.set_state_threadsafe("IDLE")

        tts_worker.speak(text, on_start=on_start, on_complete=on_complete)
    else:
        await manager.set_state("IDLE")


def _should_discard_voice_echo(clean_text: str, is_voice: bool) -> bool:
    """Return True when a voice transcript echoes Kairo's own TTS speech within 30s."""
    if not is_voice:
        return False
    now = time.monotonic()
    if now - last_assistant_speech["timestamp"] > 30.0:
        return False
    is_reminder_intent = bool(re.search(r"\b(remind|reminder|alarm|timer|yad|yaad)\b", clean_text.lower()))
    return is_acoustic_echo_of_assistant(
        clean_text,
        last_assistant_speech["text"],
        is_reminder=is_reminder_intent,
    )


async def handle_user_command(text: str, is_voice: bool = False) -> None:
    """
    Process incoming user voice or text command.
    Checks deterministic fast-path OS & vision intent router first.
    If matched, executes direct tool without LLM roundtrip.
    Otherwise dispatches to Groq LLM brain.
    Modality mirroring:
    - is_voice=True  → broadcast transcript + trigger TTS + start barge-in monitor.
    - is_voice=False → broadcast transcript only, no TTS (text in → text out).
    Guaranteed crash recovery: always resets state to IDLE on unhandled exceptions.
    """
    clean_text = text.strip()
    if not clean_text:
        return

    try:
        # 1. Fast-Path Deterministic Intent Router for Imperative OS & Vision Actions
        # Evaluated first: stop_assistant and fast-path OS tools are exempt from echo discard;
        # fast-path vision still passes the Lexical Echo Guard to prevent TTS-bleed loops.
        fast_tool = parse_imperative_os_command(clean_text)
        if fast_tool:
            tool_name = fast_tool["tool"]
            args = fast_tool["args"]

            if tool_name == "stop_assistant":
                logger.info(f"Pure stop/dismiss command matched: '{clean_text}'")
                tts_worker.stop_speaking()
                stt_recorder.stop_barge_in_monitor()
                await manager.set_state("IDLE")
                return

            if tool_name == "analyze_screen":
                if _should_discard_voice_echo(clean_text, is_voice):
                    logger.warning(
                        f"Discarded acoustic speaker echo matching fast-path vision trigger: '{clean_text}'"
                    )
                    await manager.set_state("IDLE")
                    return

                await manager.broadcast_transcript(role="user", text=clean_text)
                await manager.set_state("THINKING")
                vision_question = args.get("question") or clean_text
                logger.info(f"Fast-path vision command matched: '{clean_text}'")

                status = "success"
                summary = ""
                try:
                    cap = await asyncio.to_thread(screen_vision.capture_screen_base64)
                    if cap.get("status") != "success":
                        status = "error"
                        summary = cap.get("message") or "Display surface unavailable for screen analysis."
                    else:
                        raw_summary = await asyncio.to_thread(
                            groq_brain.process_vision_message,
                            vision_question,
                            cap["data_uri"],
                        )
                        summary = raw_summary.strip() if isinstance(raw_summary, str) else ""
                        if not summary or summary in _VISION_FAILURE_MESSAGES:
                            status = "error"
                            summary = summary or _VISION_EMPTY_ERROR
                except Exception as vision_err:
                    logger.error(f"Fast-path vision execution failed: {vision_err}")
                    status = "error"
                    summary = _VISION_API_ERROR

                hud_detail = _format_hud_tool_detail("analyze_screen", status, summary)
                await manager.broadcast_tool_execution(
                    tool="analyze_screen",
                    status=status,
                    detail=hud_detail,
                )

                if status == "success":
                    try:
                        await asyncio.to_thread(memory_db.add_chat_message, "user", clean_text)
                        await asyncio.to_thread(memory_db.add_chat_message, "assistant", summary)
                    except Exception as db_err:
                        logger.warning(f"Failed saving fast-path vision history turn: {db_err}")

                await manager.broadcast_transcript(role="assistant", text=summary)
                await _deliver_assistant_response(summary, is_voice=is_voice)
                return

            await manager.broadcast_transcript(role="user", text=clean_text)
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
                await _deliver_assistant_response(detail, is_voice=is_voice)
                return

        # 2. Lexical Echo Cancellation Guard for LLM queries: filter acoustic speaker feedback within 30s
        if _should_discard_voice_echo(clean_text, is_voice):
            logger.warning(
                f"Discarded acoustic speaker echo matching assistant's own utterance: '{clean_text}'"
            )
            await manager.set_state("IDLE")
            return

        await manager.broadcast_transcript(role="user", text=clean_text)

        # 3. General Intent & Flexible Query Processing via Groq LLM Brain
        await manager.set_state("THINKING")

        result: LLMResult = await asyncio.to_thread(
            groq_brain.process_message,
            clean_text,
            file_context=active_file_context,
        )

        for event in result.tool_events:
            await manager.broadcast_tool_execution(
                tool=event["tool"],
                status=event["status"],
                detail=_format_hud_tool_detail(
                    event["tool"], event["status"], event["detail"]
                ),
            )

        await manager.broadcast_transcript(role="assistant", text=result.text)
        await _deliver_assistant_response(result.text, is_voice=is_voice)

    except Exception as e:
        logger.error(f"Error in handle_user_command: {e}", exc_info=True)
        await manager.broadcast_transcript(role="assistant", text=f"System error: {e}")
        await manager.set_state("IDLE")


async def _start_barge_in_monitor_async() -> None:
    """Async wrapper to start barge-in monitor with threadsafe callbacks."""
    loop = manager._loop

    async def _handle_barge_in() -> None:
        tts_worker.stop_speaking()
        await manager.set_state("LISTENING")

    async def _handle_vad_auto_stop() -> None:
        await manager.set_state("THINKING")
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
    system_health.start_health_monitor()

    logger.info("Kairo FastAPI Server initialized and ready.")
    yield
    logger.info("Shutting down Kairo server...")
    system_health.shutdown_health_monitor()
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


@app.get("/api/metrics", response_model=MetricsResponse)
async def get_metrics() -> MetricsResponse:
    metrics = await asyncio.to_thread(system_health.get_system_metrics)
    if metrics.get("status") != "success":
        return MetricsResponse(status="error")

    bat = metrics.get("battery") or {}
    has_battery = bat.get("status") == "success"
    return MetricsResponse(
        cpu_percent=round(float(metrics.get("cpu_percent", 0.0)), 1),
        ram_percent=round(float(metrics.get("ram_percent", 0.0)), 1),
        ram_available_gb=round(float(metrics.get("ram_available_gb", 0.0)), 1),
        battery_percent=(
            int(bat["percent"]) if has_battery and bat.get("percent") is not None else None
        ),
        battery_plugged=(
            bool(bat["plugged"]) if has_battery and "plugged" in bat else None
        ),
        has_battery=has_battery,
        status="success",
    )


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
                    await manager.set_state("THINKING")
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

            elif msg_type == "SET_BARGE_IN":
                enabled = payload.get("enabled")
                if isinstance(enabled, bool):
                    new_state = stt_recorder.set_auto_barge_in(enabled)
                    await manager.broadcast_barge_in_status(new_state)
                else:
                    logger.warning(f"Ignoring invalid SET_BARGE_IN payload: {payload}")

            elif msg_type == "TEXT_COMMAND":
                if stt_recorder.is_recording:
                    stt_recorder.stop_barge_in_monitor()
                    await asyncio.to_thread(stt_recorder.stop_and_transcribe)
                text = payload.get("text", "").strip()
                if text:
                    await handle_user_command(text, is_voice=False)

            elif msg_type == "DIRECT_TOOL":
                if stt_recorder.is_recording:
                    stt_recorder.stop_barge_in_monitor()
                    await asyncio.to_thread(stt_recorder.stop_and_transcribe)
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
