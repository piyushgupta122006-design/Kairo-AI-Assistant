import base64
import io
import logging
import time
from typing import Any, Dict, Optional, Tuple

import mss
from PIL import Image, ImageGrab

logger = logging.getLogger("kairo.screen_vision")

# Pre-register Pillow's built-in codecs (including JPEG) at import time without touching display hardware
try:
    Image.preinit()
except Exception:
    pass


def _capture_rgb_in_memory() -> Tuple[Image.Image, str]:
    """
    Capture the primary display into an in-memory RGB PIL Image.
    Tries mss first for low latency and falls back to PIL.ImageGrab on failure.
    """
    mss_err: Optional[Exception] = None
    try:
        with mss.MSS() as sct:
            if not sct.monitors:
                raise RuntimeError("No display monitors reported by MSS.")
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            sct_img = sct.grab(monitor)
            if sct_img is None:
                raise RuntimeError("MSS grab returned None.")
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            return img, "mss"
    except Exception as err:
        mss_err = err
        logger.warning(f"MSS in-memory capture failed, falling back to ImageGrab: {err}")

    try:
        grab_img = ImageGrab.grab(all_screens=False)
        if grab_img is None:
            raise RuntimeError("ImageGrab.grab returned None.")
        return grab_img.convert("RGB"), "imagegrab"
    except Exception as img_err:
        logger.error(f"All screen capture engines failed (mss={mss_err}; imagegrab={img_err})")
        raise RuntimeError(
            f"Display surface unavailable or screen capture failed (mss: {mss_err}; imagegrab: {img_err})"
        ) from img_err


def capture_screen_base64(max_width: int = 1280, quality: int = 80) -> Dict[str, Any]:
    """
    Capture the primary display in memory, downscale proportionally if wider than max_width,
    encode as JPEG without disk I/O, and return base64 payloads plus capture telemetry.
    """
    t_start = time.perf_counter()
    try:
        img, engine = _capture_rgb_in_memory()

        if img.mode != "RGB":
            img = img.convert("RGB")

        if max_width > 0 and img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = max(1, int(round(img.height * ratio)))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        clamped_quality = max(1, min(100, int(quality)))
        with io.BytesIO() as buffer:
            img.save(buffer, format="JPEG", quality=clamped_quality)
            jpeg_bytes = buffer.getvalue()

        base64_image = base64.b64encode(jpeg_bytes).decode("utf-8")
        capture_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

        return {
            "status": "success",
            "base64_image": base64_image,
            "data_uri": f"data:image/jpeg;base64,{base64_image}",
            "size_kb": round(len(jpeg_bytes) / 1024.0, 2),
            "dimensions": (int(img.width), int(img.height)),
            "engine": engine,
            "capture_ms": capture_ms,
        }
    except Exception as err:
        return {
            "status": "error",
            "message": str(err),
        }
