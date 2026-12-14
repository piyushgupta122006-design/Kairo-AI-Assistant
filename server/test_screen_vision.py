import base64
import io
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


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO In-Memory Screen Vision Verification Suite")
    print("==================================================")
    test_live_capture_steady_state_and_zero_disk_io()
    test_color_channel_integrity()
    test_resize_aspect_ratio_and_no_upscale()
    test_imagegrab_fallback_path()
    test_total_capture_failure_path()
    print("\n==================================================")
    print("  ALL SCREEN VISION VERIFICATION TESTS PASSED [OK]")
    print("==================================================")
