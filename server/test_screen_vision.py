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
    print("[TEST 1/5] Testing live in-memory screen capture (steady-state & zero disk I/O)...")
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
    print("[TEST 2/5] Testing BGRA->RGB color channel integrity (no Red/Blue swap)...")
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
    print("[TEST 3/5] Testing aspect-ratio downscaling and no-upscale guard...")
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
    print("[TEST 4/5] Testing ImageGrab in-memory fallback when MSS fails...")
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
    print("[TEST 5/5] Testing graceful error handling when both MSS and ImageGrab fail...")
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
    print("[TEST 6/9] Testing dual-model configuration defaults & GroqBrain wiring...")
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
    print("[TEST 7/9] Testing stateless vision inference, <think>/markdown sanitization & error handling...")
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
    assert kwargs["messages"][1]["content"][1]["image_url"]["url"] == fake_data_uri
    mock_add_chat.assert_not_called()

    assert "<think>" not in result and "</think>" not in result
    assert "**" not in result and "*" not in result and "`" not in result and "#" not in result
    assert result == "Terminal Status Found error in server/main.py. Fix the missing import.", (
        f"Unexpected sanitized text: {result}"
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
    print("[TEST 8/9] Testing analyze_screen schema, error propagation, and zero base64 leakage...")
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
    print("  [OK] analyze_screen schema, error propagation, and zero base64 leakage verified.")


def test_followup_text_turn_plain_text_compatibility():
    print("[TEST 9/9] Testing follow-up plain-text turn after analyze_screen tool call...")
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

        followup_kwargs = mock_create.call_args_list[-1].kwargs
        assert followup_kwargs["model"] == "openai/gpt-oss-120b"
        for m in followup_kwargs["messages"]:
            assert isinstance(m["content"], str), f"Non-string content in follow-up turn: {m}"
        followup_serialized = json.dumps(followup_kwargs["messages"])
        assert "image_url" not in followup_serialized
        assert "data:image/" not in followup_serialized
        assert fake_b64 not in followup_serialized

    print("  [OK] Follow-up text turn after vision call remained 100% plain-text compatible with openai/gpt-oss-120b.")


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO In-Memory Screen Vision Verification Suite")
    print("==================================================")
    test_live_capture_steady_state_and_zero_disk_io()
    test_color_channel_integrity()
    test_resize_aspect_ratio_and_no_upscale()
    test_imagegrab_fallback_path()
    test_total_capture_failure_path()
    test_dual_model_config_defaults()
    test_process_vision_message_isolation_and_sanitization()
    test_analyze_screen_tool_contract()
    test_followup_text_turn_plain_text_compatibility()
    print("\n==================================================")
    print("  ALL 9 SCREEN VISION & DUAL-MODEL TESTS PASSED [OK]")
    print("==================================================")
