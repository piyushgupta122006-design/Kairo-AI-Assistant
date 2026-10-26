import json
import logging
from typing import Any, Callable, Dict, List, Optional
from groq import Groq
from pydantic import BaseModel, Field

from config import settings
from tools import os_control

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
            "description": "Mute or unmute the system master audio volume.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {
                        "type": "boolean",
                        "description": "True to mute the audio, False to unmute.",
                    }
                },
                "required": ["state"],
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
]

TOOL_REGISTRY: Dict[str, Callable[..., Dict[str, Any]]] = {
    "set_volume": os_control.set_volume,
    "mute_volume": os_control.mute_volume,
    "lock_screen": os_control.lock_screen,
    "take_screenshot": os_control.take_screenshot,
    "launch_app": os_control.launch_app,
}

SYSTEM_PROMPT = """You are Kairo, a local-first desktop AI assistant and OS automation command engine for Windows.
You are concise, direct, and tactical.
When the user requests an operating system action (volume change, mute, screenshot, app launch, screen lock), always call the relevant tool.
After tools execute, confirm the action in one brief, natural sentence.
If no tool is required, answer the user helpfully and concisely.
Never invent tool parameters that are not specified in the schema."""


class GroqBrain:
    """Handles inference and tool execution via Groq SDK."""

    def __init__(self) -> None:
        self.client = Groq(api_key=settings.GROQ_API_KEY)
        self.model = settings.GROQ_MODEL

    def process_message(
        self,
        prompt: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> LLMResult:
        """
        Synchronously process a user prompt through Groq LLM with tool calling.
        Note: Call this inside asyncio.to_thread when invoked from FastAPI.
        """
        messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]

        if history:
            messages.extend(history)

        messages.append({"role": "user", "content": prompt})

        tool_events: List[Dict[str, Any]] = []

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=KAIRO_TOOLS,
                tool_choice="auto",
                temperature=0.2,
                max_tokens=500,
            )
        except Exception as e:
            logger.error(f"Groq API error on initial completion: {e}")
            return LLMResult(
                text=f"Error connecting to AI inference service: {e}",
                tool_events=[],
            )

        response_message = response.choices[0].message

        # Check for tool calls
        if response_message.tool_calls:
            # Append model's tool call request message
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

                # Append tool execution result back to conversation
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": func_name,
                    "content": json.dumps(tool_output),
                })

            # Get final conversational response summarizing the actions
            try:
                second_response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0.3,
                    max_tokens=300,
                )
                final_text = second_response.choices[0].message.content or "Action completed."
            except Exception as e:
                logger.error(f"Error getting post-tool completion: {e}")
                final_text = "Actions executed successfully."
        else:
            final_text = response_message.content or "Acknowledged."

        return LLMResult(text=final_text.strip(), tool_events=tool_events)


groq_brain = GroqBrain()
