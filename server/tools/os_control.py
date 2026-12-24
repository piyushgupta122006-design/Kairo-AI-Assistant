import ctypes
from datetime import datetime
import logging
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from config import settings

logger = logging.getLogger("kairo.os_control")

# Canonical application whitelist
ALLOWED_APPS: Dict[str, List[str]] = {
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "file_explorer": ["explorer.exe"],
    "chrome": ["chrome.exe"],
    "browser": ["chrome.exe"],
    "code": ["code.cmd", "code.exe"],
    "vscode": ["code.cmd", "code.exe"],
    "terminal": ["wt.exe", "powershell.exe", "cmd.exe"],
    "cmd": ["cmd.exe"],
}


def _resolve_executable(app_key: str) -> Optional[List[str]]:
    """
    Resiliently resolve executable command list for Windows.
    Checks PATH via shutil.which and standard installation directories
    to prevent FileNotFoundError for applications like Chrome and VS Code.
    """
    candidates = ALLOWED_APPS.get(app_key, [])
    
    # 1. Check if any candidate name is in system PATH
    for candidate in candidates:
        found = shutil.which(candidate)
        if found:
            return [found]

    # 2. Check well-known Windows directories for Chrome
    if app_key in {"chrome", "browser"}:
        known_chrome_paths = [
            os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("LocalAppData", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for path in known_chrome_paths:
            if os.path.exists(path):
                return [path]
        # Fallback to cmd start
        return ["cmd.exe", "/c", "start", "chrome"]

    # 3. Check well-known Windows directories for VS Code
    if app_key in {"code", "vscode"}:
        known_code_paths = [
            os.path.join(os.environ.get("LocalAppData", ""), "Programs", "Microsoft VS Code", "Code.exe"),
            os.path.join(os.environ.get("LocalAppData", ""), "Programs", "Microsoft VS Code", "bin", "code.cmd"),
            os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Microsoft VS Code", "Code.exe"),
        ]
        for path in known_code_paths:
            if os.path.exists(path):
                return [path]
        return ["cmd.exe", "/c", "code"]

    # 4. Fallback to candidate binary name directly
    if candidates:
        return [candidates[0]]

    return None


def _get_audio_endpoint():
    """Retrieve audio endpoint volume interface safely."""
    from pycaw.pycaw import AudioUtilities
    device = AudioUtilities.GetSpeakers()
    if hasattr(device, "EndpointVolume"):
        return device.EndpointVolume
    
    # Classic pycaw interface fallback
    from ctypes import POINTER, cast
    import comtypes
    from pycaw.pycaw import IAudioEndpointVolume
    interface = device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def set_volume(level: int) -> Dict[str, Any]:
    """
    Set master system volume to a percentage between 0 and 100.
    Initializes Windows COM on the calling thread.
    """
    import comtypes
    try:
        comtypes.CoInitialize()
        clamped = max(0, min(100, int(level)))
        scalar = clamped / 100.0
        endpoint = _get_audio_endpoint()
        endpoint.SetMasterVolumeLevelScalar(scalar, None)
        logger.info(f"Master volume set to {clamped}%")
        return {"status": "success", "level": clamped, "message": f"Volume set to {clamped}%"}
    except Exception as e:
        logger.error(f"Failed setting volume: {e}")
        return {"status": "error", "message": f"Failed to set volume: {e}"}
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def mute_volume(state: Optional[bool] = None) -> Dict[str, Any]:
    """
    Mute or unmute master system volume.
    When state is None, queries current mute status and toggles it.
    Initializes Windows COM on the calling thread.
    """
    import comtypes
    try:
        comtypes.CoInitialize()
        endpoint = _get_audio_endpoint()

        if isinstance(state, str):
            state = state.lower() in ("true", "1", "yes", "mute")

        # Auto-toggle when no explicit state given
        if state is None:
            current = bool(endpoint.GetMute())
            state = not current
            logger.info(f"Auto-toggling mute: current={current} -> new={state}")

        endpoint.SetMute(1 if state else 0, None)
        status_text = "muted" if state else "unmuted"
        logger.info(f"Master volume {status_text}")
        return {"status": "success", "muted": state, "message": f"Volume {status_text}"}
    except Exception as e:
        logger.error(f"Failed to toggle mute: {e}")
        return {"status": "error", "message": f"Failed to toggle mute: {e}"}
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def get_volume() -> Dict[str, Any]:
    """Get current master volume level and mute status."""
    import comtypes
    try:
        comtypes.CoInitialize()
        endpoint = _get_audio_endpoint()
        scalar = endpoint.GetMasterVolumeLevelScalar()
        muted = bool(endpoint.GetMute())
        level = int(round(scalar * 100))
        return {"status": "success", "level": level, "muted": muted}
    except Exception as e:
        logger.error(f"Failed to query volume: {e}")
        return {"status": "error", "message": f"Failed to query volume: {e}"}
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def lock_screen(dry_run: bool = False) -> Dict[str, Any]:
    """
    Lock the Windows workstation.
    Supports dry_run to prevent locking active developer sessions during tests.
    """
    if dry_run:
        logger.info("[Dry Run] Workstation lock triggered.")
        return {"status": "success", "dry_run": True, "message": "Workstation lock simulated (dry run)"}
    try:
        result = ctypes.windll.user32.LockWorkStation()
        if result == 0:
            return {"status": "error", "message": "LockWorkStation call returned failure"}
        logger.info("Workstation locked successfully.")
        return {"status": "success", "message": "Screen locked successfully."}
    except Exception as e:
        logger.error(f"Error locking workstation: {e}")
        return {"status": "error", "message": f"Failed to lock workstation: {e}"}


def take_screenshot() -> Dict[str, Any]:
    """Capture full screen and save to server storage directory."""
    import mss
    from PIL import ImageGrab
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"screenshot_{timestamp}.png"
    filepath = settings.SCREENSHOTS_DIR / filename

    # Attempt 1: MSS capture
    try:
        with mss.MSS() as sct:
            sct.shot(mon=1, output=str(filepath))
        logger.info(f"Screenshot captured via MSS and saved to: {filepath}")
        return {
            "status": "success",
            "filename": filename,
            "path": str(filepath),
            "filepath": str(filepath),
            "message": "Screenshot captured successfully.",
        }
    except Exception as mss_err:
        logger.warning(f"MSS screenshot failed, attempting ImageGrab: {mss_err}")

    # Attempt 2: PIL ImageGrab fallback
    try:
        img = ImageGrab.grab(all_screens=True)
        img.save(str(filepath))
        logger.info(f"Screenshot captured via ImageGrab and saved to: {filepath}")
        return {
            "status": "success",
            "filename": filename,
            "path": str(filepath),
            "filepath": str(filepath),
            "message": "Screenshot captured successfully.",
        }
    except Exception as img_err:
        logger.warning(f"ImageGrab failed: {img_err}")

    # Display surface is unavailable (e.g. desktop locked or display asleep)
    msg = "Display surface currently unavailable (workstation display may be locked or asleep)."
    logger.info(msg)
    return {
        "status": "error",
        "message": msg,
    }


def launch_app(app_name: str) -> Dict[str, Any]:
    """
    Safely launch an allowed desktop application.
    Enforces a strict whitelist to prevent arbitrary command execution.
    """
    normalized = app_name.lower().strip()
    cmd = _resolve_executable(normalized)
    
    if not cmd:
        allowed_list = list(ALLOWED_APPS.keys())
        logger.warning(f"Rejected unwhitelisted application launch: '{app_name}'")
        return {
            "status": "error",
            "message": f"App '{app_name}' is not allowed. Whitelisted apps: {allowed_list}",
        }

    try:
        popen_kwargs: Dict[str, Any] = {"shell": False}
        if normalized in {"cmd", "terminal"} and Path(cmd[0]).stem.lower() in {"cmd", "powershell", "pwsh"}:
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        # Never pass shell=True
        subprocess.Popen(cmd, **popen_kwargs)
        logger.info(f"Launched application: {normalized} with command: {cmd}")
        return {
            "status": "success",
            "app": normalized,
            "message": f"Launched {normalized} successfully",
        }
    except Exception as e:
        logger.error(f"Failed to launch '{normalized}': {e}")
        return {
            "status": "error",
            "message": f"Failed to launch '{app_name}': {e}",
        }


def stop_assistant() -> Dict[str, Any]:
    """
    Acknowledge dismissal / stop command from user.
    """
    return {"status": "success", "message": "Stopped."}

