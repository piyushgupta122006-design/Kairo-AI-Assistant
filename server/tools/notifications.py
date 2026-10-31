import base64
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Any, Dict, Optional
import xml.sax.saxutils

logger = logging.getLogger("kairo.notifications")

# Production AppUserModelID for Kairo Assistant
AUMID = "Kairo.Desktop.Assistant"
DEFAULT_FALLBACK_AUMID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

try:
    import winotify
    HAS_WINOTIFY = True
    PRIMARY_ENGINE = "winotify"
except ImportError:
    HAS_WINOTIFY = False
    PRIMARY_ENGINE = "powershell_fallback"


def ensure_aumid_registered() -> str:
    """
    Ensure the Start Menu shortcut and protocol registration exist for AUMID.
    Creates %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Kairo Assistant.lnk if missing.
    Returns the active AUMID string.
    """
    try:
        lnk_path = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Kairo Assistant.lnk")
        if not os.path.exists(lnk_path):
            target_path = os.path.abspath("start_kairo.bat")
            if not os.path.exists(target_path):
                target_path = sys.executable

            cwd = os.getcwd()
            # Generate PowerShell script cleanly via UTF-16LE Base64 to bypass shell CLI escaping issues
            ps_script = f"""
$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut('{lnk_path}')
$sc.TargetPath = '{target_path}'
$sc.Description = 'Kairo Desktop AI Assistant'
$sc.WorkingDirectory = '{cwd}'
$sc.Save()
"""
            encoded = base64.b64encode(ps_script.strip().encode("utf-16le")).decode("utf-8")
            res = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                capture_output=True,
                timeout=3.0,
            )
            if res.returncode == 0:
                logger.info(f"Registered Start Menu shortcut for '{AUMID}' at '{lnk_path}'")
            else:
                logger.warning(f"PowerShell shortcut creation returned code {res.returncode}")

        # Register URL protocol if winotify is available
        if HAS_WINOTIFY:
            try:
                from winotify import Registry
                Registry(app_id=AUMID, executable=sys.executable, script_path=os.path.abspath("start_kairo.bat"))
            except Exception as reg_err:
                logger.debug(f"winotify registry registration note: {reg_err}")

    except Exception as e:
        logger.warning(f"Could not register Start Menu shortcut for AUMID: {e}")

    return AUMID


def _send_powershell_toast(title: str, message: str, app_id: str = DEFAULT_FALLBACK_AUMID) -> bool:
    """Secondary fallback using built-in Windows 10/11 WinRT XML Toast via PowerShell."""
    try:
        title_esc = xml.sax.saxutils.escape(title)
        msg_esc = xml.sax.saxutils.escape(message)
        xml_str = f"<toast><visual><binding template='ToastGeneric'><text>{title_esc}</text><text>{msg_esc}</text></binding></visual></toast>"

        ps_code = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml(@'
{xml_str}
'@)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{app_id}').Show($toast)
"""
        encoded = base64.b64encode(ps_code.strip().encode("utf-16le")).decode("utf-8")
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        return res.returncode == 0
    except Exception as e:
        logger.warning(f"PowerShell toast fallback failed: {e}")
        return False


def _dispatch_single_toast(title: str, message: str, app_id: str) -> bool:
    """Dispatch a single toast banner via winotify (primary) or PowerShell (fallback)."""
    # 1. Primary zero-latency in-process path via winotify
    if HAS_WINOTIFY:
        try:
            from winotify import Notification
            toast = Notification(app_id=app_id, title=title, msg=message)
            toast.show()
            return True
        except Exception as winotify_err:
            logger.warning(f"winotify dispatch error: {winotify_err}, attempting PowerShell fallback.")

    # 2. Resilient secondary fallback
    return _send_powershell_toast(title, message, app_id=DEFAULT_FALLBACK_AUMID)


class ToastDispatcher:
    """
    Thread-safe toast notification queue with an enforced 600ms spacing
    between toasts to prevent banner overlap and Action Center flooding.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._worker_loop,
            name="Kairo-Toast-Dispatcher",
            daemon=True,
        )
        self._thread.start()

    def _worker_loop(self) -> None:
        last_dispatch = 0.0
        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if item is None:
                self._queue.task_done()
                break

            title, message, app_id = item
            now = time.monotonic()
            elapsed = now - last_dispatch
            if elapsed < 0.6:
                time.sleep(0.6 - elapsed)

            try:
                _dispatch_single_toast(title, message, app_id)
            except Exception as e:
                logger.warning(f"Unexpected error in toast dispatcher: {e}")

            last_dispatch = time.monotonic()
            self._queue.task_done()

    def enqueue(self, title: str, message: str, app_id: str) -> bool:
        """Enqueue notification for background rate-limited delivery (<1ms latency)."""
        self._queue.put((title, message, app_id))
        return True

    def shutdown(self) -> None:
        """Clean shutdown of toast worker thread."""
        self._stop_event.set()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)


# Global singleton dispatcher
_toast_dispatcher = ToastDispatcher()

# Register AUMID shortcut on startup
ensure_aumid_registered()


def send_toast_notification(
    title: str,
    message: str,
    app_id: Optional[str] = None,
) -> bool:
    """
    Enqueue a native Windows desktop toast notification banner.
    Returns True immediately (< 50ms) without blocking callers.
    Drained with 600ms spacing to prevent toast overlap.
    """
    resolved_app_id = app_id or AUMID
    return _toast_dispatcher.enqueue(title, message, resolved_app_id)


def send_toast_notification_async(
    title: str,
    message: str,
    app_id: Optional[str] = None,
) -> None:
    """Fire-and-forget toast notification (non-blocking)."""
    send_toast_notification(title, message, app_id)


def send_toast_tool(title: str = "Kairo Assistant", message: str = "Notification from Kairo") -> Dict[str, Any]:
    """Direct tool registry wrapper for OS automation and fast-path execution."""
    success = send_toast_notification(title=title, message=message)
    return {
        "status": "success" if success else "error",
        "message": f"Notification banner queued: '{title}'" if success else "Failed to queue notification banner.",
    }
