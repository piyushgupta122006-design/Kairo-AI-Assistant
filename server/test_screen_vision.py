import asyncio
import base64
import inspect
import io
import json
import os
from pathlib import Path
import sys
import unittest.mock as mock

from PIL import Image

# Ensure project root and server directory are on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from config import settings
from core import llm
import main
from server.tools import screen_vision
from server.tools.screen_vision import capture_screen_base64


def _make_mock_mss(width: int, height: int, bgra_pixel: bytes = b"\x00\x00\xff\xff") -> mock.MagicMock:
    """Create a mock mss.MSS context manager returning synthetic BGRA pixel data."""
    fake_sct_img = mock.MagicMock()
    fake_sct_img.size = (width, height)
    fake_sct_img.bgra = bgra_pixel * (width * height)

    monitor_info = {"left": 0, "top": 0, "width": width, "height": height}
    fake_sct = mock.MagicMock()
    fake_sct.monitors = [monitor_info, monitor_info]
    fake_sct.grab.return_value = fake_sct_img

    fake_cm = mock.MagicMock()
    fake_cm.__enter__.return_value = fake_sct
    fake_cm.__exit__.return_value = False
    return fake_cm


def _decode_base64_jpeg(b64_payload: str) -> Image.Image:
    raw = base64.b64decode(b64_payload)
    img = Image.open(io.BytesIO(raw))
    img.load()
    return img


def test_live_capture_steady_state_and_zero_disk_io():
    print("[TEST 1/11] Testing live in-memory screen capture (steady-state & zero disk I/O)...")
    screenshots_dir = SERVER_DIR / "storage" / "screenshots"
    before_files = set(os.listdir(screenshots_dir)) if screenshots_dir.exists() else set()

    # Warm-up capture so one-time OS/MSS initialization is excluded from steady-state measurement
    warmup = capture_screen_base64()
    assert warmup.get("status") == "success", f"Warm-up capture failed: {warmup}"

    res = capture_screen_base64()
    assert res.get("status") == "success", f"Live capture failed: {res}"
    print(
        f"  -> Steady-state capture_ms={res['capture_ms']}ms, "
        f"size_kb={res['size_kb']}KB, dims={res['dimensions']}, engine={res['engine']}"
    )

    assert res["capture_ms"] < 250.0, f"Capture too slow: {res['capture_ms']}ms >= 250.0ms"
    assert res["size_kb"] < 300.0, f"Payload too large: {res['size_kb']}KB >= 300.0KB"
    assert res["dimensions"][0] <= 1280, f"Width exceeded 1280px: {res['dimensions']}"
    assert res["data_uri"].startswith("data:image/jpeg;base64,"), "Invalid data_uri prefix"
    assert not res["base64_image"].startswith("data:"), "base64_image must not include data URI prefix"
    assert res["data_uri"] == f"data:image/jpeg;base64,{res['base64_image']}"

    decoded = _decode_base64_jpeg(res["base64_image"])
    assert decoded.format == "JPEG", f"Expected JPEG format, got {decoded.format}"
    assert decoded.mode == "RGB", f"Expected RGB mode, got {decoded.mode}"
    assert decoded.size == res["dimensions"], f"Decoded size {decoded.size} != {res['dimensions']}"

    after_files = set(os.listdir(screenshots_dir)) if screenshots_dir.exists() else set()
    assert after_files == before_files, f"Unexpected files written to screenshots dir: {after_files - before_files}"
    print("  [OK] Live capture latency, payload contract, JPEG decoding, and zero disk I/O verified.")


def test_color_channel_integrity():
    print("[TEST 2/11] Testing BGRA->RGB color channel integrity (no Red/Blue swap)...")
    width, height = 100, 100
    # Solid Red in BGRA byte order: B=0, G=0, R=255, A=255
    fake_cm = _make_mock_mss(width, height, bgra_pixel=bytes([0, 0, 255, 255]))

    with mock.patch.object(screen_vision.mss, "MSS", return_value=fake_cm):
        res = capture_screen_base64()

    assert res.get("status") == "success", f"Expected success, got {res}"
    assert res.get("engine") == "mss"
    decoded = _decode_base64_jpeg(res["base64_image"])
    r, g, b = decoded.getpixel((width // 2, height // 2))
    print(f"  -> Decoded center pixel RGB=({r}, {g}, {b})")
    assert r > 240 and b < 15 and g < 15, f"Color channels inverted or corrupted: RGB=({r}, {g}, {b})"
    print("  [OK] Solid Red BGRA preserved accurately as RGB after JPEG encoding.")


def test_resize_aspect_ratio_and_no_upscale():
    print("[TEST 3/11] Testing aspect-ratio downscaling and no-upscale guard...")
    # 1. Downscale 2560x1440 -> (1280, 720)
    fake_cm_large = _make_mock_mss(2560, 1440)
    with mock.patch.object(screen_vision.mss, "MSS", return_value=fake_cm_large):
        res_large = capture_screen_base64(max_width=1280)

    assert res_large.get("status") == "success"
    assert res_large["dimensions"] == (1280, 720), f"Expected (1280, 720), got {res_large['dimensions']}"
    decoded_large = _decode_base64_jpeg(res_large["base64_image"])
    assert decoded_large.size == (1280, 720)

    # 2. Keep 800x600 unchanged (never upscale)
    fake_cm_small = _make_mock_mss(800, 600)
    with mock.patch.object(screen_vision.mss, "MSS", return_value=fake_cm_small):
        res_small = capture_screen_base64(max_width=1280)

    assert res_small.get("status") == "success"
    assert res_small["dimensions"] == (800, 600), f"Expected (800, 600), got {res_small['dimensions']}"
    decoded_small = _decode_base64_jpeg(res_small["base64_image"])
    assert decoded_small.size == (800, 600)
    print("  [OK] 2560x1440 -> (1280, 720) downscale and 800x600 no-upscale verified.")


def test_imagegrab_fallback_path():
    print("[TEST 4/11] Testing ImageGrab in-memory fallback when MSS fails...")
    rgb_img = Image.new("RGB", (640, 480), color=(25, 140, 230))
    with (
        mock.patch.object(screen_vision.mss, "MSS", side_effect=RuntimeError("Simulated MSS failure")),
        mock.patch.object(screen_vision.ImageGrab, "grab", return_value=rgb_img) as mock_grab,
    ):
        res = capture_screen_base64()

    assert res.get("status") == "success", f"Expected fallback success, got {res}"
    assert res.get("engine") == "imagegrab", f"Expected engine 'imagegrab', got {res.get('engine')}"
    assert res.get("dimensions") == (640, 480)
    mock_grab.assert_called_once_with(all_screens=False)
    print("  [OK] ImageGrab fallback verified with valid JPEG payload.")


def test_total_capture_failure_path():
    print("[TEST 5/11] Testing graceful error handling when both MSS and ImageGrab fail...")
    with (
        mock.patch.object(screen_vision.mss, "MSS", side_effect=RuntimeError("MSS failed")),
        mock.patch.object(screen_vision.ImageGrab, "grab", side_effect=OSError("Display surface unavailable")),
    ):
        res = capture_screen_base64()

    assert res.get("status") == "error", f"Expected status 'error', got {res}"
    assert isinstance(res.get("message"), str) and len(res["message"].strip()) > 0, (
        f"Expected non-empty error message, got {res}"
    )
    print(f"  [OK] Total failure handled cleanly: {res['message']}")


def test_dual_model_config_defaults():
    print("[TEST 6/11] Testing dual-model configuration defaults & GroqBrain wiring...")
    assert settings.GROQ_MODEL == "openai/gpt-oss-120b", (
        f"Expected GROQ_MODEL='openai/gpt-oss-120b', got {settings.GROQ_MODEL}"
    )
    assert settings.GROQ_VISION_MODEL == "qwen/qwen3.8-27b", (
        f"Expected GROQ_VISION_MODEL='qwen/qwen3.8-27b', got {settings.GROQ_VISION_MODEL}"
    )
    assert llm.groq_brain.model == "openai/gpt-oss-120b"
    assert llm.groq_brain.vision_model == "qwen/qwen3.8-27b"

    sig = inspect.signature(llm.GroqBrain.process_vision_message)
    assert sig.parameters["max_tokens"].default == 300, (
        f"Expected default max_tokens=300, got {sig.parameters['max_tokens'].default}"
    )
    print("  [OK] Dual-model defaults (openai/gpt-oss-120b + qwen/qwen3.8-27b) and max_tokens=300 verified.")


def test_process_vision_message_isolation_and_sanitization():
    print("[TEST 7/11] Testing stateless vision inference, <think>/markdown sanitization & error handling...")
    raw_reply = (
        "<think>\nInspecting the active terminal window.\n</think>\n"
        "# Terminal Status\n"
        "- Found **error** in `server/main.py`.\n"
        "1. Fix the *missing* import."
    )
    mock_msg = mock.MagicMock()
    mock_msg.content = raw_reply
    mock_resp = mock.MagicMock()
    mock_resp.choices = [mock.MagicMock(message=mock_msg)]

    fake_data_uri = "data:image/jpeg;base64,/9j/FAKE_IMAGE_BYTES"
    with (
        mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=mock_resp) as mock_create,
        mock.patch.object(llm.memory_db, "add_chat_message") as mock_add_chat,
    ):
        result = llm.groq_brain.process_vision_message("What error is shown?", fake_data_uri)

    mock_create.assert_called_once()
    kwargs = mock_create.call_args.kwargs
    assert kwargs["model"] == "qwen/qwen3.8-27b", f"Expected vision model, got {kwargs['model']}"
    assert kwargs["max_tokens"] == 300
    assert len(kwargs["messages"]) == 2
    sys_prompt_text = kwargs["messages"][0]["content"]
    assert "English" in sys_prompt_text and "Hindi or Hinglish" in sys_prompt_text, (
        f"Vision system prompt missing English spoken lock: {sys_prompt_text}"
    )
    assert kwargs["messages"][1]["content"][1]["image_url"]["url"] == fake_data_uri
    mock_add_chat.assert_not_called()

    assert "<think>" not in result and "</think>" not in result
    assert "**" not in result and "*" not in result and "`" not in result and "#" not in result
    assert result == "Terminal Status Found error in server/main.py. Fix the missing import.", (
        f"Unexpected sanitized text: {result}"
    )

    # Fenced code-block sanitization (```python ... ```)
    fenced_reply = "Check the snippet:\n```python\nprint('hello')\n```\nRun it again."
    mock_fenced_resp = mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content=fenced_reply))])
    with mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=mock_fenced_resp):
        fenced_res = llm.groq_brain.process_vision_message("Read the code", fake_data_uri)
    assert "```" not in fenced_res and "`" not in fenced_res
    assert "python" not in fenced_res
    assert fenced_res == "Check the snippet: print('hello') Run it again.", (
        f"Unexpected fenced code-block sanitization: {fenced_res}"
    )

    # Empty / think-only output returns empty-error sentinel
    mock_msg_empty = mock.MagicMock()
    mock_msg_empty.content = "<think>Unfinished reasoning truncated by token cap"
    mock_resp_empty = mock.MagicMock(choices=[mock.MagicMock(message=mock_msg_empty)])
    with mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=mock_resp_empty):
        empty_res = llm.groq_brain.process_vision_message("Describe screen", fake_data_uri)
    assert empty_res == llm._VISION_EMPTY_ERROR

    # API failure returns API-error sentinel gracefully without raising
    with mock.patch.object(llm.groq_brain.client.chat.completions, "create", side_effect=RuntimeError("API timeout")):
        err_res = llm.groq_brain.process_vision_message("Describe screen", fake_data_uri)
    assert err_res == llm._VISION_API_ERROR
    print("  [OK] Stateless vision call, sanitization, zero DB leakage, and error sentinels verified.")


def test_analyze_screen_tool_contract():
    print("[TEST 8/11] Testing analyze_screen schema, error propagation, and zero base64 leakage...")
    assert "analyze_screen" in llm.TOOL_REGISTRY, "analyze_screen missing from TOOL_REGISTRY"
    schema = next((t["function"] for t in llm.KAIRO_TOOLS if t["function"]["name"] == "analyze_screen"), None)
    assert schema is not None, "analyze_screen missing from KAIRO_TOOLS"
    assert schema["parameters"]["properties"]["question"]["type"] == ["string", "null"]
    assert "required" not in schema["parameters"]

    # 1. Capture failure returns error
    with mock.patch.object(
        screen_vision,
        "capture_screen_base64",
        return_value={"status": "error", "message": "Display surface locked"},
    ):
        cap_err = llm.TOOL_REGISTRY["analyze_screen"](question="What is on screen?")
    assert cap_err["status"] == "error"
    assert "Display surface locked" in cap_err["message"]

    # 2. Vision API failure must NOT be masked as status="success"
    fake_b64 = "SECRET_BASE64_PAYLOAD_ABC123"
    fake_cap = {
        "status": "success",
        "base64_image": fake_b64,
        "data_uri": f"data:image/jpeg;base64,{fake_b64}",
        "size_kb": 42.0,
        "dimensions": (1280, 720),
        "engine": "mss",
        "capture_ms": 50.0,
    }
    with (
        mock.patch.object(screen_vision, "capture_screen_base64", return_value=fake_cap),
        mock.patch.object(llm.groq_brain.client.chat.completions, "create", side_effect=RuntimeError("Vision 503")),
    ):
        vis_err = llm.TOOL_REGISTRY["analyze_screen"](question="Check error")
    assert vis_err["status"] == "error", f"Vision API failure was masked: {vis_err}"
    assert fake_b64 not in json.dumps(vis_err)

    # 3. Empty vision output must NOT be masked as status="success"
    empty_resp = mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="<think>only thinking</think>"))])
    with (
        mock.patch.object(screen_vision, "capture_screen_base64", return_value=fake_cap),
        mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=empty_resp),
    ):
        vis_empty = llm.TOOL_REGISTRY["analyze_screen"](question="Check error")
    assert vis_empty["status"] == "error", f"Empty vision output was masked: {vis_empty}"

    # 4. Successful vision analysis returns clean text and never exposes base64/data_uri
    ok_resp = mock.MagicMock(
        choices=[mock.MagicMock(message=mock.MagicMock(content="**Build failed** with `SyntaxError` on line 10."))]
    )
    with (
        mock.patch.object(screen_vision, "capture_screen_base64", return_value=fake_cap),
        mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=ok_resp),
    ):
        res_ok = llm.TOOL_REGISTRY["analyze_screen"](question="What is the error?")
    assert res_ok["status"] == "success"
    assert res_ok["message"] == "Build failed with SyntaxError on line 10."
    assert "base64_image" not in res_ok and "data_uri" not in res_ok
    serialized = json.dumps(res_ok)
    assert fake_b64 not in serialized and "data:image/" not in serialized

    # 5. Default foreground-window prompt fallback when question=None or whitespace
    expected_default_prompt = "Briefly describe what is currently shown in the active foreground window."
    for q_val in (None, "   "):
        with (
            mock.patch.object(screen_vision, "capture_screen_base64", return_value=fake_cap),
            mock.patch.object(llm.groq_brain.client.chat.completions, "create", return_value=ok_resp) as mock_default_create,
        ):
            res_default = llm.TOOL_REGISTRY["analyze_screen"](question=q_val)
        assert res_default["status"] == "success"
        sent_text = mock_default_create.call_args.kwargs["messages"][1]["content"][0]["text"]
        assert sent_text == expected_default_prompt, (
            f"Expected default foreground prompt for question={q_val!r}, got {sent_text!r}"
        )

    # 6. LLM TOOL_REGISTRY['take_screenshot'] omits local file paths (no disk clutter via mock)
    fake_shot = {
        "status": "success",
        "filename": "screenshot_mock.png",
        "path": r"C:\Users\TEST\screenshot_mock.png",
        "filepath": r"C:\Users\TEST\screenshot_mock.png",
        "message": "Screenshot captured successfully.",
    }
    with mock.patch.object(llm.os_control, "take_screenshot", return_value=fake_shot) as mock_os_shot:
        llm_shot = llm.TOOL_REGISTRY["take_screenshot"]()
    mock_os_shot.assert_called_once()
    assert llm_shot == {"status": "success", "message": "Screenshot captured successfully."}
    assert "path" not in llm_shot and "filepath" not in llm_shot and "filename" not in llm_shot
    assert "path" in fake_shot
    print("  [OK] analyze_screen schema, default prompt fallback, screenshot path stripping, and zero base64 leakage verified.")


def test_followup_text_turn_plain_text_compatibility():
    print("[TEST 9/11] Testing follow-up plain-text turn after analyze_screen tool call...")
    fake_b64 = "FOLLOWUP_TEST_BASE64_BYTES"
    fake_cap = {
        "status": "success",
        "base64_image": fake_b64,
        "data_uri": f"data:image/jpeg;base64,{fake_b64}",
        "size_kb": 55.0,
        "dimensions": (1280, 720),
        "engine": "mss",
        "capture_ms": 48.0,
    }

    tool_call = mock.MagicMock()
    tool_call.id = "call_analyze_1"
    tool_call.function = mock.MagicMock()
    tool_call.function.name = "analyze_screen"
    tool_call.function.arguments = '{"question": "What error is on my screen?"}'

    msg_turn1_tool = mock.MagicMock(content=None, tool_calls=[tool_call])
    msg_vision = mock.MagicMock(content="<think>Checking editor</think> The terminal shows a NameError on line 5.")
    msg_turn1_final = mock.MagicMock(content="The terminal shows a NameError on line 5.", tool_calls=None)
    msg_turn2 = mock.MagicMock(content="Define the missing variable before line 5.", tool_calls=None)

    recorded_history = []

    def _record_chat(role: str, content: str) -> None:
        recorded_history.append({"role": role, "content": content})

    with (
        mock.patch.object(screen_vision, "capture_screen_base64", return_value=fake_cap),
        mock.patch.object(llm.memory_db, "add_chat_message", side_effect=_record_chat),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_turn1_tool)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_vision)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_turn1_final)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_turn2)]),
            ],
        ) as mock_create,
    ):
        res1 = llm.groq_brain.process_message("What error is on my screen?", history=[])
        assert res1.tool_events and res1.tool_events[0]["tool"] == "analyze_screen"
        assert res1.tool_events[0]["status"] == "success"
        assert res1.text == "The terminal shows a NameError on line 5."

        # Verify persisted history has zero image_url or base64 payloads
        assert len(recorded_history) == 2
        for entry in recorded_history:
            assert isinstance(entry["content"], str)
            assert fake_b64 not in entry["content"]
            assert "image_url" not in entry["content"]

        # Follow-up text turn with openai/gpt-oss-120b
        res2 = llm.groq_brain.process_message("How do I fix that?", history=recorded_history)
        assert res2.text == "Define the missing variable before line 5."

        assert len(mock_create.call_args_list) == 4, (
            f"Expected 4 total model calls across Turn 1 (3 hops) + Turn 2 (1 hop), got {len(mock_create.call_args_list)}"
        )
        assert mock_create.call_args_list[0].kwargs["model"] == "openai/gpt-oss-120b"
        assert mock_create.call_args_list[1].kwargs["model"] == "qwen/qwen3.8-27b"
        assert mock_create.call_args_list[2].kwargs["model"] == "openai/gpt-oss-120b"
        assert mock_create.call_args_list[3].kwargs["model"] == "openai/gpt-oss-120b"

        followup_kwargs = mock_create.call_args_list[-1].kwargs
        assert followup_kwargs["model"] == "openai/gpt-oss-120b"
        for m in followup_kwargs["messages"]:
            assert isinstance(m["content"], str), f"Non-string content in follow-up turn: {m}"
        followup_serialized = json.dumps(followup_kwargs["messages"])
        assert "image_url" not in followup_serialized
        assert "data:image/" not in followup_serialized
        assert fake_b64 not in followup_serialized

    print("  [OK] Follow-up text turn after vision call remained 100% plain-text compatible with openai/gpt-oss-120b.")


def test_fast_path_vision_router():
    print("[TEST 10/11] Testing fast-path vision router hits, guards, and zero OS/meta collisions...")

    vision_hits = [
        "what is on my screen",
        "what's on my screen",
        "what is on my screen?",
        "what is open on my screen",
        "what window is currently open on my screen",
        "what's wrong on my screen",
        "what error is on my screen",
        "what do you see on my screen",
        "read my screen",
        "analyze my screen",
        "check my screen",
        "explain the error on my screen",
        "mere screen par kya hai",
        "screen par kya hai",
        "screen dekh kar batao",
        "screen padho",
    ]
    for phrase in vision_hits:
        res = main.parse_imperative_os_command(phrase)
        assert res == {"tool": "analyze_screen", "args": {"question": phrase.strip()}}, (
            f"Vision fast-path failed for '{phrase}': got {res}"
        )

    # Telemetry precedence over fast-path vision
    assert main.parse_imperative_os_command("check CPU on my screen") == {"tool": "get_cpu", "args": {}}
    assert main.parse_imperative_os_command("check RAM on my screen") == {"tool": "get_ram", "args": {}}
    assert main.parse_imperative_os_command("check battery on my screen") == {"tool": "get_battery", "args": {}}

    negations = [
        "don't look at my screen",
        "do not read my screen",
        "screen mat dekho",
        "never check my screen",
        "stop screen analysis",
    ]
    for phrase in negations:
        res = main.parse_imperative_os_command(phrase)
        assert res is None, f"Negation guard failed for '{phrase}': got {res}"

    hardware_nouns = [
        "check my screen brightness",
        "check my screen resolution",
        "check my screen recording",
        "check my screen settings",
    ]
    for phrase in hardware_nouns:
        res = main.parse_imperative_os_command(phrase)
        assert res is None, f"OS/hardware noun guard failed for '{phrase}': got {res}"

    assert main.parse_imperative_os_command("take a screenshot") == {"tool": "take_screenshot", "args": {}}
    assert main.parse_imperative_os_command("screenshot lo") == {"tool": "take_screenshot", "args": {}}
    assert main.parse_imperative_os_command("save my screen") is None
    assert main.parse_imperative_os_command("lock my screen") == {"tool": "lock_screen", "args": {}}

    meta_queries = [
        "how does screen vision work?",
        "what is screen analysis?",
        "what happens on the screen",
        "what shortcut on my screen",
        "explain screen vision",
        "where are screenshots saved?",
    ]
    for phrase in meta_queries:
        res = main.parse_imperative_os_command(phrase)
        assert res is None, f"Meta/informational query '{phrase}' hijacked router: got {res}"

    print("  [OK] Fast-path vision router hits, telemetry precedence, negation/hardware guards, and anti-hijack rules verified.")


def test_fast_path_vision_execution_and_memory_isolation():
    print("[TEST 11/11] Testing fast-path vision execution order, HUD normalization, DB resilience & follow-up...")

    fake_b64 = "FASTPATH_SECRET_B64_XYZ"
    fake_cap = {
        "status": "success",
        "base64_image": fake_b64,
        "data_uri": f"data:image/jpeg;base64,{fake_b64}",
        "size_kb": 44.0,
        "dimensions": (1280, 720),
        "engine": "mss",
        "capture_ms": 40.0,
    }
    long_vision_reply = (
        "The terminal displays a NameError in server/main.py on line 12. "
        "Define the missing variable before calling it."
    )

    async def _run_cases():
        orig_state = main.manager.current_state
        orig_loop = main.manager._loop
        orig_speech = dict(main.last_assistant_speech)

        try:
            # 1. Fast-path vision success (1 vision API call, 0 gpt-oss-120b hops) + Turn 2 follow-up
            broadcasted = []
            call_trace = []
            persisted_chat = []

            async def _fake_broadcast(msg):
                broadcasted.append(msg)
                if msg.get("type") == "STATE_CHANGE":
                    call_trace.append(f"STATE:{msg['payload']['state']}")

            def _fake_capture():
                call_trace.append("CAPTURE")
                return fake_cap

            def _fake_create(**kwargs):
                call_trace.append(f"LLM:{kwargs['model']}")
                if kwargs["model"] == "qwen/qwen3.8-27b":
                    return mock.MagicMock(
                        choices=[mock.MagicMock(message=mock.MagicMock(content=long_vision_reply))]
                    )
                return mock.MagicMock(
                    choices=[
                        mock.MagicMock(
                            message=mock.MagicMock(
                                content="Initialize the missing variable before line 12.",
                                tool_calls=None,
                            )
                        )
                    ]
                )

            def _fake_add_chat(role: str, content: str):
                persisted_chat.append({"role": role, "content": content})

            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", side_effect=_fake_capture),
                mock.patch.object(main.groq_brain.client.chat.completions, "create", side_effect=_fake_create) as mock_create,
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=_fake_add_chat),
                mock.patch.object(main.memory_db, "get_recent_chat", side_effect=lambda limit=6: list(persisted_chat[-limit:])),
            ):
                await main.handle_user_command("Explain the error on my screen", is_voice=False)

                assert mock_create.call_count == 1, f"Expected 1 fast-path vision call, got {mock_create.call_count}"
                assert mock_create.call_args.kwargs["model"] == "qwen/qwen3.8-27b"

                # THINKING must precede capture and vision API inference
                assert call_trace.index("STATE:THINKING") < call_trace.index("CAPTURE") < call_trace.index("LLM:qwen/qwen3.8-27b")

                # Exactly one user transcript (no duplicates)
                user_transcripts = [
                    m for m in broadcasted
                    if m.get("type") == "TRANSCRIPT" and m["payload"]["role"] == "user"
                ]
                assert len(user_transcripts) == 1, f"Duplicate or missing user transcript: {user_transcripts}"

                # Compact HUD TOOL_EXECUTION detail
                tool_msgs = [m for m in broadcasted if m.get("type") == "TOOL_EXECUTION"]
                assert tool_msgs == [
                    {
                        "type": "TOOL_EXECUTION",
                        "payload": {
                            "tool": "analyze_screen",
                            "status": "success",
                            "detail": "Analyzed active screen",
                        },
                    }
                ], f"Unexpected TOOL_EXECUTION payload: {tool_msgs}"

                # Plain-text-only memory_db writes
                assert persisted_chat == [
                    {"role": "user", "content": "Explain the error on my screen"},
                    {"role": "assistant", "content": long_vision_reply},
                ]
                assert fake_b64 not in json.dumps(persisted_chat)
                assert "image_url" not in json.dumps(persisted_chat)
                assert main.manager.current_state == "IDLE"

                # Turn 2 follow-up routes to openai/gpt-oss-120b with plain-text history
                await main.handle_user_command("How do I fix that?", is_voice=False)
                assert mock_create.call_count == 2
                turn2_kwargs = mock_create.call_args_list[1].kwargs
                assert turn2_kwargs["model"] == "openai/gpt-oss-120b"
                turn2_serialized = json.dumps(turn2_kwargs["messages"])
                assert long_vision_reply in turn2_serialized
                assert "image_url" not in turn2_serialized and fake_b64 not in turn2_serialized

            # 2. Capture failure caps error detail <= 120 chars and skips DB write
            broadcasted.clear()
            persisted_chat.clear()
            long_err = "E" * 160
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", return_value={"status": "error", "message": long_err}),
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=_fake_add_chat),
            ):
                await main.handle_user_command("read my screen", is_voice=False)

            err_tools = [m["payload"] for m in broadcasted if m.get("type") == "TOOL_EXECUTION"]
            assert len(err_tools) == 1 and err_tools[0]["status"] == "error"
            assert len(err_tools[0]["detail"]) == 120 and err_tools[0]["detail"].endswith("...")
            assert len(persisted_chat) == 0
            assert main.manager.current_state == "IDLE"

            # 3. Non-fatal SQLite error must not trap UI in THINKING
            broadcasted.clear()
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", return_value=fake_cap),
                mock.patch.object(
                    main.groq_brain.client.chat.completions,
                    "create",
                    return_value=mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="Terminal shows ready."))]),
                ),
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=RuntimeError("database is locked")),
            ):
                await main.handle_user_command("what is on my screen", is_voice=False)

            assert main.manager.current_state == "IDLE", f"UI stuck after SQLite failure: {main.manager.current_state}"
            asst_msgs = [m["payload"]["text"] for m in broadcasted if m.get("type") == "TRANSCRIPT" and m["payload"]["role"] == "assistant"]
            assert asst_msgs == ["Terminal shows ready."]

            # 4. 3-hop LLM fallback path normalizes analyze_screen TOOL_EXECUTION detail
            broadcasted.clear()
            fallback_result = main.LLMResult(
                text="Try defining the variable first.",
                tool_events=[
                    {"tool": "analyze_screen", "status": "success", "detail": long_vision_reply},
                    {"tool": "analyze_screen", "status": "error", "detail": "F" * 160},
                ],
            )
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.groq_brain, "process_message", return_value=fallback_result),
            ):
                await main.handle_user_command("How do I fix the error on my screen?", is_voice=False)

            fb_tools = [m["payload"] for m in broadcasted if m.get("type") == "TOOL_EXECUTION"]
            assert fb_tools == [
                {"tool": "analyze_screen", "status": "success", "detail": "Analyzed active screen"},
                {"tool": "analyze_screen", "status": "error", "detail": ("F" * 117) + "..."},
            ], f"Fallback HUD detail normalization failed: {fb_tools}"
            assert main.manager.current_state == "IDLE"

            # 5. Selective Echo Guard: blocks echoed voice vision, allows text/non-echo voice & OS tools
            import time as _time
            broadcasted.clear()
            persisted_chat.clear()
            main.last_assistant_speech["text"] = "Let me know if you want me to read my screen or check another window."
            main.last_assistant_speech["timestamp"] = _time.monotonic()
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", return_value=fake_cap) as mock_echo_cap,
                mock.patch.object(main.groq_brain.client.chat.completions, "create") as mock_echo_create,
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=_fake_add_chat),
            ):
                await main.handle_user_command("read my screen", is_voice=True)

            mock_echo_cap.assert_not_called()
            mock_echo_create.assert_not_called()
            assert broadcasted == [{"type": "STATE_CHANGE", "payload": {"state": "IDLE"}}], (
                f"Echoed voice vision should only emit IDLE, got {broadcasted}"
            )

            # Same text via typed input (is_voice=False) still executes fast-path vision
            broadcasted.clear()
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", return_value=fake_cap),
                mock.patch.object(
                    main.groq_brain.client.chat.completions,
                    "create",
                    return_value=mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="Text vision ok."))]),
                ),
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=_fake_add_chat),
            ):
                await main.handle_user_command("read my screen", is_voice=False)
            assert any(m.get("type") == "TOOL_EXECUTION" for m in broadcasted)

            # Non-echo voice vision command executes normally and triggers TTS
            broadcasted.clear()
            main.last_assistant_speech["text"] = "CPU is at 25 percent."
            main.last_assistant_speech["timestamp"] = _time.monotonic()
            spoken_texts = []
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.screen_vision, "capture_screen_base64", return_value=fake_cap),
                mock.patch.object(
                    main.groq_brain.client.chat.completions,
                    "create",
                    return_value=mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="Editor window is active."))]),
                ),
                mock.patch.object(main.memory_db, "add_chat_message", side_effect=_fake_add_chat),
                mock.patch.object(main.tts_worker, "speak", side_effect=lambda txt, **kw: spoken_texts.append(txt)),
            ):
                await main.handle_user_command("what is on my screen", is_voice=True)
            assert spoken_texts == ["Editor window is active."]
            assert any(m.get("type") == "TOOL_EXECUTION" for m in broadcasted)

            # stop_assistant and fast-path OS tools stay exempt from echo discard
            broadcasted.clear()
            main.last_assistant_speech["text"] = "stop and set volume to 50"
            main.last_assistant_speech["timestamp"] = _time.monotonic()
            mock_set_vol = mock.MagicMock(return_value={"status": "success", "message": "Volume set to 50%"})
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(main.tts_worker, "stop_speaking") as mock_stop_tts,
                mock.patch.object(main.stt_recorder, "stop_barge_in_monitor"),
                mock.patch.dict(main.DIRECT_TOOL_REGISTRY, {"set_volume": mock_set_vol}),
                mock.patch.object(main.tts_worker, "speak"),
            ):
                await main.handle_user_command("stop", is_voice=True)
                mock_stop_tts.assert_called_once()
                await main.handle_user_command("set volume to 50", is_voice=True)
                mock_set_vol.assert_called_once_with(level=50)

        finally:
            main.manager.current_state = orig_state
            main.manager._loop = orig_loop
            main.last_assistant_speech.clear()
            main.last_assistant_speech.update(orig_speech)

    asyncio.run(_run_cases())
    print("  [OK] Fast-path vision execution order, HUD normalization, DB resilience, and follow-up verified.")


def test_compound_intent_deferral_and_non_regression():
    print("[TEST 12/12] Testing compound-intent deferral, multi-metric telemetry, wake/filler stripping & doc context...")

    compound_deferrals = [
        "Set volume to 30% and check battery status",
        "Set volume to 30% and what is on my screen",
        "What is on my screen and tell me about the uploaded document",
        "Set volume and check battery status",
        "30% volume kar do aur battery batao",
        "open chrome and notepad",
        "Set volume to 30% and tell me about the uploaded document",
        "volume 30 karo aur screen par kya hai",
        "set volume to 50% phir notepad kholo",
        "open chrome and mute volume",
        "lock screen and take a screenshot",
        "mute volume aur reminder lagao 5 minute mein",
        "read my screen and summarize the file",
        "set volume to 30%, also check battery",
        "chrome aur notepad kholo",
        "check CPU and read my screen",
        "check my screen and check CPU",
        "Set volume to 30% and check CPU and RAM",
    ]
    for phrase in compound_deferrals:
        routed = main.parse_imperative_os_command(phrase)
        assert routed is None, f"Compound prompt '{phrase}' hijacked fast-path into {routed}"

    # Wake-word prefix, leading STT filler conjunction, and OS/telemetry collision guards
    non_regressions = [
        ("Hey Kairo, open file explorer", {"tool": "launch_app", "args": {"app_name": "explorer"}}),
        ("and please open file explorer", {"tool": "launch_app", "args": {"app_name": "explorer"}}),
        ("Kairo, check system report", {"tool": "system_status", "args": {}}),
        ("Kairo, check system report, please", {"tool": "system_status", "args": {}}),
        ("Kairo, check CPU on my screen", {"tool": "get_cpu", "args": {}}),
        ("Kairo, check CPU on my screen, please", {"tool": "get_cpu", "args": {}}),
        ("and the system set us", {"tool": "system_status", "args": {}}),
        ("and please tell me system status", {"tool": "system_status", "args": {}}),
        ("check CPU and RAM", {"tool": "system_status", "args": {}}),
        ("CPU aur RAM check karo", {"tool": "system_status", "args": {}}),
        ("check CPU and battery", {"tool": "system_status", "args": {}}),
        ("check RAM and battery", {"tool": "system_status", "args": {}}),
        ("stop", {"tool": "stop_assistant", "args": {}}),
        ("chup", {"tool": "stop_assistant", "args": {}}),
        ("cancel", {"tool": "stop_assistant", "args": {}}),
        ("set volume to 30%", {"tool": "set_volume", "args": {"level": 30}}),
        ("and set volume to 30%", {"tool": "set_volume", "args": {"level": 30}}),
    ]
    for phrase, expected in non_regressions:
        routed = main.parse_imperative_os_command(phrase)
        assert routed == expected, f"Non-regression failed for '{phrase}': expected {expected}, got {routed}"

    # Payload conjunctions & informational CPU/RAM comparisons must NOT trip compound guard
    assert main._is_compound_intent("set a reminder to buy milk and eggs in 5 minutes") is False
    assert main._is_compound_intent("search for python and fastapi") is False
    assert main.parse_imperative_os_command("search for Python and FastAPI") is None
    assert main.parse_imperative_os_command("what is the difference between CPU and RAM") is None

    # Selective document context injection for compound OS + document vs pure OS commands
    fake_doc_ctx = {
        "filename": "notes.pdf",
        "content": "Quarterly roadmap and budget summary.",
        "char_count": 37,
        "truncated": False,
    }
    assert llm._should_inject_document_context(
        "Set volume to 30% and tell me about the uploaded document", fake_doc_ctx
    ) is True
    assert llm._should_inject_document_context(
        "What is on my screen and tell me about the uploaded document", fake_doc_ctx
    ) is True
    assert llm._should_inject_document_context("set volume to 30%", fake_doc_ctx) is False
    assert llm._should_inject_document_context("mute volume and open file explorer", fake_doc_ctx) is False
    assert llm._should_inject_document_context("open file explorer", fake_doc_ctx) is False

    # Mocked async handle_user_command deferral verification (zero live Groq API calls)
    async def _run_deferral_checks():
        orig_state = main.manager.current_state
        orig_doc_ctx = dict(main.active_file_context)
        broadcasted = []

        async def _fake_broadcast(msg):
            broadcasted.append(msg)

        try:
            main.active_file_context.clear()
            main.active_file_context.update(fake_doc_ctx)

            mock_set_vol = mock.MagicMock(return_value={"status": "success", "message": "Volume set to 30%"})
            mock_get_bat = mock.MagicMock(return_value={"status": "success", "message": "Battery is at 80%"})

            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.dict(
                    main.DIRECT_TOOL_REGISTRY,
                    {"set_volume": mock_set_vol, "get_battery": mock_get_bat},
                ),
                mock.patch.object(main.groq_brain, "process_vision_message") as mock_direct_vision,
                mock.patch.object(
                    main.groq_brain,
                    "process_message",
                    return_value=main.LLMResult(text="Done.", tool_events=[]),
                ) as mock_process,
            ):
                prompts = [
                    "Set volume to 30% and check battery status",
                    "Set volume to 30% and what is on my screen",
                    "What is on my screen and tell me about the uploaded document",
                ]
                for p in prompts:
                    await main.handle_user_command(p, is_voice=False)

                mock_set_vol.assert_not_called()
                mock_get_bat.assert_not_called()
                mock_direct_vision.assert_not_called()
                assert mock_process.call_count == 3
                for idx, p in enumerate(prompts):
                    call = mock_process.call_args_list[idx]
                    assert call.args == (p,)
                    assert call.kwargs["file_context"] is main.active_file_context
                assert main.manager.current_state == "IDLE"
        finally:
            main.manager.current_state = orig_state
            main.active_file_context.clear()
            main.active_file_context.update(orig_doc_ctx)

    asyncio.run(_run_deferral_checks())
    print("  [OK] Compound deferrals, multi-metric telemetry, collision guards, doc context & async routing verified.")


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO In-Memory Screen Vision Verification Suite")
    print("==================================================")
    try:
        test_live_capture_steady_state_and_zero_disk_io()
        test_color_channel_integrity()
        test_resize_aspect_ratio_and_no_upscale()
        test_imagegrab_fallback_path()
        test_total_capture_failure_path()
        test_dual_model_config_defaults()
        test_process_vision_message_isolation_and_sanitization()
        test_analyze_screen_tool_contract()
        test_followup_text_turn_plain_text_compatibility()
        test_fast_path_vision_router()
        test_fast_path_vision_execution_and_memory_isolation()
        test_compound_intent_deferral_and_non_regression()
        print("\n==================================================")
        print("  ALL 12 SCREEN VISION, FAST-PATH & DUAL-MODEL TESTS PASSED [OK]")
        print("==================================================")
    finally:
        main.tts_worker.shutdown()
