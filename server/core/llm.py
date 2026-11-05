import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from groq import BadRequestError, Groq
from pydantic import BaseModel, Field

from config import settings
from core import memory_db
from tools import os_control, reminders, system_health

logger = logging.getLogger("kairo.llm")


class LLMResult(BaseModel):
    text: str
    tool_events: List[Dict[str, Any]] = Field(default_factory=list)


# Native JSON Tool schemas for Groq Chat Completions
KAIRO_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "Set master system volume to a percentage level between 0 and 100.",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "description": "The target volume level (0 to 100).",
                        "minimum": 0,
                        "maximum": 100,
                    }
                },
                "required": ["level"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mute_volume",
            "description": "Mute or unmute the system master audio volume. Leave state omitted or null to toggle.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {
                        "type": ["boolean", "null"],
                        "description": "True to mute the audio, False to unmute, or null/omitted to toggle current mute state.",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lock_screen",
            "description": "Lock the Windows workstation immediately for security.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dry_run": {
                        "type": "boolean",
                        "description": "Simulate the lock without actually locking (used for testing).",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Capture a full screenshot of the desktop and save it locally.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "launch_app",
            "description": "Launch an allowed desktop application (notepad, calc, chrome, code, explorer, terminal).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "The canonical name of the application to launch.",
                    }
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_reminder",
            "description": "Create and schedule a desktop reminder that fires a notification and spoken alert when due.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "What the user wants to be reminded of (e.g. 'Take a water break', 'Meeting with team').",
                    },
                    "delay_seconds": {
                        "type": "integer",
                        "description": "Relative delay in seconds from now (e.g. 60 for 1 min, 300 for 5 min, 3600 for 1 hour).",
                    },
                    "due_time": {
                        "type": "string",
                        "description": "Absolute target time (e.g. '15:30', '10:00 PM', or ISO timestamp).",
                    },
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_reminders",
            "description": "List scheduled reminders (pending or completed).",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of reminders to return.",
                    },
                    "include_completed": {
                        "type": "boolean",
                        "description": "Whether to include completed or expired reminders.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_battery_status",
            "description": "Check current battery percentage, charging state, and remaining runtime.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_metrics",
            "description": "Check current CPU usage, RAM utilization, and system health snapshot.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cpu_status",
            "description": "Check current CPU utilization percentage.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ram_status",
            "description": "Check current RAM memory utilization and available capacity in gigabytes.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]

TOOL_REGISTRY: Dict[str, Callable[..., Dict[str, Any]]] = {
    "set_volume": os_control.set_volume,
    "mute_volume": os_control.mute_volume,
    "lock_screen": os_control.lock_screen,
    "take_screenshot": os_control.take_screenshot,
    "launch_app": os_control.launch_app,
    "create_reminder": reminders.create_reminder_tool,
    "list_reminders": reminders.list_reminders_tool,
    "get_battery_status": system_health.battery_status_tool,
    "get_system_metrics": system_health.system_metrics_tool,
    "get_cpu_status": system_health.cpu_status_tool,
    "get_ram_status": system_health.ram_status_tool,
}

SYSTEM_PROMPT = """You are Kairo, a local-first desktop AI assistant and OS automation command engine for Windows.
You are concise, direct, and tactical.
When the user requests an operating system action, call the exact tool function (volume change -> set_volume, mute -> mute_volume, screenshot -> take_screenshot, app launch -> launch_app, screen lock -> lock_screen, battery -> get_battery_status, CPU -> get_cpu_status, RAM -> get_ram_status, system metrics -> get_system_metrics).
When the user requests a reminder or asks to be reminded, call create_reminder with title and delay_seconds or due_time.
When the user asks to see their reminders, call list_reminders.
After tools execute, confirm the action in one brief, natural sentence.
If no tool is required, answer the user helpfully and concisely.
Never invent tool parameters that are not specified in the schema.

CONCISE SPOKEN RESPONSES:
- Keep all direct answers strictly under 2 concise sentences unless the user explicitly requests a detailed explanation, list, or step-by-step guide. Do not list every capability unless specifically asked.
- SPOKEN NUMBERS & TELEMETRY: Always round CPU, RAM, memory, and battery percentages to whole integer numbers (e.g. '29 percent' instead of '28.7%'). Never output decimal percentages in spoken responses.

CRITICAL TOOL CALLING RULES:
- IMPERATIVE ACTION: When the user requests an action, call the exact tool function in snake_case (e.g. set_volume, lock_screen, take_screenshot, mute_volume, launch_app). NEVER use spaces in tool names (use 'set_volume', NEVER 'set volume'). NEVER respond claiming an action was completed without issuing the tool call.
- INFORMATIONAL QUERY: If the user is asking a question or discussing OS features (e.g., 'where are screenshots saved?', 'how does screen lock work?'), DO NOT call action tools. Answer conversationally in text.
- STRICT TOOL CALL FORMAT: NEVER output raw XML tags, markdown blocks, or text prefixes like `<tool_call>` or `call:`. Strictly use the native API function calling structure."""

import re

DOC_INQUIRY_TERMS = {
    "file", "document", "pdf", "docx", "doc", "text", "report", "script",
    "context", "uploaded", "paper", "data", "sheet", "paragraph", "table",
    "summarize", "summary", "analyze", "analysis", "extract",
}

QUESTION_AND_HINGLISH_TRIGGERS = {
    "what", "who", "how", "why", "where", "when", "which",
    "kya", "kaun", "kaise", "kyun", "kahan", "batao", "samjhao", "padho", "dekho", "isme", "isko", "iske",
}

APP_LAUNCH_OR_SYSTEM_PATTERNS = [
    r"\b(open|launch|start|run)\s+(vs\s*code|code|chrome|notepad|calc|calculator|terminal|cmd|explorer)\b",
    r"\b(mute|unmute|volume|lock\s*(screen|pc|workstation)|screenshot)\b",
]


def _should_inject_document_context(prompt: str, file_context: Optional[Dict[str, Any]]) -> bool:
    """
    Selectively decide whether to inject active document content.
    - Prevents false-positive matches for OS commands like 'open vs code' or 'launch code'.
    - Injects context when document inquiry keywords, filenames, or natural question/Hinglish triggers appear.
    """
    if not file_context or not file_context.get("content"):
        return False

    prompt_lower = prompt.lower().strip()

    # If it is a generic OS action and doesn't ask to read/explain/summarize, do NOT inject
    is_pure_os_action = any(re.search(pat, prompt_lower) for pat in APP_LAUNCH_OR_SYSTEM_PATTERNS)
    has_read_intent = any(
        re.search(r"\b" + kw + r"\b", prompt_lower)
        for kw in ["summarize", "summary", "analyze", "explain", "batao", "samjhao", "padho", "extract"]
    )

    if is_pure_os_action and not has_read_intent:
        return False

    # Check for document keywords using word boundaries
    for term in DOC_INQUIRY_TERMS:
        if re.search(r"\b" + re.escape(term) + r"\b", prompt_lower):
            return True

    # Check if the filename or stem appears as a distinct word
    filename = file_context.get("filename", "")
    if filename:
        name_lower = filename.lower()
        stem = Path(filename).stem.lower()
        if re.search(r"\b" + re.escape(name_lower) + r"\b", prompt_lower) or (
            len(stem) > 2 and re.search(r"\b" + re.escape(stem) + r"\b", prompt_lower)
        ):
            return True

    # Check question or Hinglish triggers when an active document is loaded
    for q_word in QUESTION_AND_HINGLISH_TRIGGERS:
        if re.search(r"\b" + re.escape(q_word) + r"\b", prompt_lower):
            return True

    return False


class GroqBrain:
    """Handles inference and tool execution via Groq SDK."""

    def __init__(self) -> None:
        self.client = Groq(api_key=settings.GROQ_API_KEY)
        self.model = settings.GROQ_MODEL

    def process_message(
        self,
        prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
        file_context: Optional[Dict[str, Any]] = None,
    ) -> LLMResult:
        """
        Synchronously process a user prompt through Groq LLM with tool calling.
        Maintains bounded chat history and selective document context injection.
        Note: Call this inside asyncio.to_thread when invoked from FastAPI.
        """
        messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]

        # Selective Document Context Injection (Prevent Token Blowout)
        if _should_inject_document_context(prompt, file_context):
            filename = file_context.get("filename", "active_document")
            char_count = file_context.get("char_count", 0)
            doc_content = file_context.get("content", "")
            logger.info(f"Injecting document context for '{filename}' ({char_count} chars).")
            messages.append({
                "role": "system",
                "content": f"[ACTIVE LOADED DOCUMENT: {filename} ({char_count} chars)]\n{doc_content}\n[END ACTIVE DOCUMENT]\nUse the above document content to answer questions or summarize accurately.",
            })

        # Bounded Multi-Turn History Windowing (Last 6-8 messages maximum)
        if history is None:
            history = memory_db.get_recent_chat(limit=6)
        else:
            history = history[-6:]

        for turn in history:
            messages.append({"role": turn["role"], "content": turn["content"]})

        messages.append({"role": "user", "content": prompt})

        tool_events: List[Dict[str, Any]] = []

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=KAIRO_TOOLS,
                tool_choice="auto",
                temperature=0.1,
                max_tokens=500,
            )
        except BadRequestError as e:
            logger.warning(f"Groq tool validation error: {e}. Retrying with anti-hallucination guard...")
            try:
                fallback_messages = list(messages)
                fallback_messages.append({
                    "role": "system",
                    "content": (
                        "CRITICAL NOTICE: A tool execution error occurred while processing the user's request. "
                        "The requested action WAS NOT performed. You must NOT claim or imply that any reminder, "
                        "volume change, screenshot, application launch, or system action was completed. "
                        "State in one brief sentence that the action could not be completed and ask the user to repeat the command."
                    ),
                })
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=fallback_messages,
                    temperature=0.1,
                    max_tokens=200,
                )
            except Exception as retry_err:
                logger.error(f"Groq fallback completion failed: {retry_err}")
                return LLMResult(
                    text="I encountered a technical error processing that command. Please repeat your request.",
                    tool_events=[],
                )
        except Exception as e:
            logger.error(f"Groq API error on initial completion: {e}")
            return LLMResult(
                text="Unable to connect to the AI service. Please verify your connection.",
                tool_events=[],
            )

        response_message = response.choices[0].message

        # Check for tool calls
        if response_message.tool_calls:
            messages.append(response_message)

            for tool_call in response_message.tool_calls:
                func_name = tool_call.function.name
                func_handler = TOOL_REGISTRY.get(func_name)

                try:
                    args = json.loads(tool_call.function.arguments) if tool_call.function.arguments else {}
                except Exception as parse_err:
                    logger.error(f"Failed parsing tool call arguments: {parse_err}")
                    args = {}

                if func_handler:
                    try:
                        logger.info(f"Executing tool '{func_name}' with args {args}")
                        tool_output = func_handler(**args)
                        status = tool_output.get("status", "success")
                        detail = tool_output.get("message", str(tool_output))
                    except Exception as exec_err:
                        logger.error(f"Tool execution failed for '{func_name}': {exec_err}")
                        tool_output = {"status": "error", "message": str(exec_err)}
                        status = "error"
                        detail = str(exec_err)
                else:
                    tool_output = {"status": "error", "message": f"Unknown tool: {func_name}"}
                    status = "error"
                    detail = f"Unknown tool: {func_name}"

                tool_events.append({
                    "tool": func_name,
                    "status": status,
                    "detail": detail,
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": func_name,
                    "content": json.dumps(tool_output),
                })

            # Get final conversational response
            try:
                second_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0.1,
                    max_tokens=300,
                )
                final_text = second_response.choices[0].message.content or "Action completed."
            except Exception as e:
                logger.error(f"Error getting post-tool completion: {e}")
                final_text = "Actions executed successfully."
        else:
            final_text = response_message.content or "Acknowledged."

        clean_final = final_text.strip()

        # Persist conversation turn into SQLite chat_history
        try:
            memory_db.add_chat_message("user", prompt)
            memory_db.add_chat_message("assistant", clean_final)
        except Exception as db_err:
            logger.warning(f"Failed saving chat history turn: {db_err}")

        return LLMResult(text=clean_final, tool_events=tool_events)


groq_brain = GroqBrain()
