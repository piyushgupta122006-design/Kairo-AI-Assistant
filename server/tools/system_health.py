from pathlib import Path
import sys
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent if "tools" in __file__ else Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent if "main.py" in __file__ else Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import logging
import threading
import time
from typing import Any, Dict, Optional
import psutil

try:
    from core.tts import tts_worker
    from tools.notifications import send_toast_notification_async
except ModuleNotFoundError:
    from server.core.tts import tts_worker
    from server.tools.notifications import send_toast_notification_async

logger = logging.getLogger("kairo.system_health")

# Prime psutil internal CPU counters baseline at module load so first query does not return 0.0
try:
    psutil.cpu_percent(interval=None)
except Exception:
    pass


def get_battery_status() -> Dict[str, Any]:
    """Retrieve current battery percentage, charging state, and remaining runtime."""
    try:
        battery = psutil.sensors_battery()
        if battery is None:
            return {
                "status": "unavailable",
                "percent": 100,
                "plugged": True,
                "seconds_left": None,
                "message": "No battery detected (system is running on continuous AC power).",
            }

        percent = round(battery.percent)
        plugged = bool(battery.power_plugged)
        secsleft = (
            battery.secsleft
            if battery.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN)
            else None
        )

        if plugged:
            if percent >= 100:
                msg = "Battery is at 100% and fully charged."
            else:
                msg = f"Battery is at {percent}% and charging."
        else:
            if secsleft and secsleft > 0:
                hours = secsleft // 3600
                mins = (secsleft % 3600) // 60
                msg = f"Battery is at {percent}% (approximately {hours}h {mins}m remaining)."
            else:
                msg = f"Battery is at {percent}% (discharging)."

        return {
            "status": "success",
            "percent": percent,
            "plugged": plugged,
            "seconds_left": secsleft,
            "message": msg,
        }
    except Exception as e:
        logger.error(f"Error reading battery status: {e}")
        return {
            "status": "error",
            "percent": 0,
            "plugged": True,
            "seconds_left": None,
            "message": f"Unable to read battery status: {e}",
        }


def get_system_metrics() -> Dict[str, Any]:
    """Retrieve CPU load, memory utilization, and battery state snapshot."""
    try:
        cpu_pct = psutil.cpu_percent(interval=None)
        if cpu_pct < 0.5:
            cpu_pct = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        ram_pct = mem.percent
        ram_avail_gb = round(mem.available / (1024 ** 3), 1)
        ram_total_gb = round(mem.total / (1024 ** 3), 1)
        bat = get_battery_status()

        msg = f"System status report: CPU is at {round(cpu_pct)} percent, RAM is at {round(ram_pct)} percent with {round(ram_avail_gb)}GB available. {bat['message']}"

        return {
            "status": "success",
            "cpu_percent": cpu_pct,
            "ram_percent": ram_pct,
            "ram_available_gb": ram_avail_gb,
            "ram_total_gb": ram_total_gb,
            "battery": bat,
            "message": msg,
        }
    except Exception as e:
        logger.error(f"Error reading system metrics: {e}")
        return {
            "status": "error",
            "message": f"Unable to read system metrics: {e}",
        }


def battery_status_tool() -> Dict[str, Any]:
    """Tool wrapper for battery status."""
    return get_battery_status()


def get_cpu_status() -> Dict[str, Any]:
    """Retrieve current CPU load percentage."""
    try:
        cpu_pct = psutil.cpu_percent(interval=None)
        if cpu_pct < 0.5:
            cpu_pct = psutil.cpu_percent(interval=0.1)
        msg = f"CPU is at {round(cpu_pct)} percent."
        return {
            "status": "success",
            "cpu_percent": round(cpu_pct),
            "message": msg,
        }
    except Exception as e:
        logger.error(f"Error reading CPU status: {e}")
        return {
            "status": "error",
            "cpu_percent": 0,
            "message": f"Unable to read CPU status: {e}",
        }


def cpu_status_tool() -> Dict[str, Any]:
    """Tool wrapper for CPU status."""
    return get_cpu_status()


def get_ram_status() -> Dict[str, Any]:
    """Retrieve current RAM utilization and available capacity in gigabytes."""
    try:
        mem = psutil.virtual_memory()
        ram_pct = mem.percent
        ram_avail_gb = round(mem.available / (1024 ** 3), 1)
        msg = f"RAM is at {round(ram_pct)} percent with {round(ram_avail_gb)}GB available."
        return {
            "status": "success",
            "ram_percent": round(ram_pct),
            "ram_available_gb": ram_avail_gb,
            "message": msg,
        }
    except Exception as e:
        logger.error(f"Error reading RAM status: {e}")
        return {
            "status": "error",
            "ram_percent": 0,
            "ram_available_gb": 0.0,
            "message": f"Unable to read RAM status: {e}",
        }


def ram_status_tool() -> Dict[str, Any]:
    """Tool wrapper for RAM status."""
    return get_ram_status()


def system_metrics_tool() -> Dict[str, Any]:
    """Tool wrapper for system metrics."""
    return get_system_metrics()


class HealthMonitorDaemon:
    """Autonomous proactive power & battery monitor with state hysteresis."""

    def __init__(self, poll_interval: float = 60.0) -> None:
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._alert_state: str = "NORMAL"  # NORMAL, LOW, CRITICAL_LOW, OVERCHARGE
        self._lock = threading.Lock()

    def _check_battery_state(self, bat: Dict[str, Any]) -> None:
        if bat.get("status") != "success":
            return

        percent = bat.get("percent", 100)
        plugged = bat.get("plugged", True)

        with self._lock:
            if not plugged:
                if percent < 10:
                    if self._alert_state != "CRITICAL_LOW":
                        self._alert_state = "CRITICAL_LOW"
                        send_toast_notification_async(
                            title="Critical Battery Warning",
                            message=f"Battery critically low at {percent}%! Connect your charger immediately.",
                        )
                        tts_worker.speak(
                            f"Warning: Battery is critically low at {percent} percent. Please connect the charger immediately."
                        )
                elif percent < 20:
                    if self._alert_state not in ("LOW", "CRITICAL_LOW"):
                        self._alert_state = "LOW"
                        send_toast_notification_async(
                            title="Battery Low",
                            message=f"Battery at {percent}%. Please plug in your charger.",
                        )
                        tts_worker.speak(
                            f"Battery is low at {percent} percent. Please connect your charger."
                        )
                elif percent >= 25:
                    self._alert_state = "NORMAL"
            else:
                if percent >= 95:
                    if self._alert_state != "OVERCHARGE":
                        self._alert_state = "OVERCHARGE"
                        send_toast_notification_async(
                            title="Battery Fully Charged",
                            message=f"Battery is at {percent}%. You can unplug your charger to preserve battery longevity.",
                        )
                elif percent < 90:
                    self._alert_state = "NORMAL"

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                bat = get_battery_status()
                self._check_battery_state(bat)
            except Exception as e:
                logger.warning(f"Error in health monitor check: {e}")

            if self._stop_event.wait(timeout=self.poll_interval):
                break

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="Kairo-Health-Monitor",
            daemon=True,
        )
        self._thread.start()
        logger.info("HealthMonitorDaemon started.")

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        logger.info("HealthMonitorDaemon stopped.")


# Global singleton daemon
_health_monitor = HealthMonitorDaemon()


def start_health_monitor() -> None:
    try:
        psutil.cpu_percent(interval=None)
    except Exception:
        pass
    _health_monitor.start()


def shutdown_health_monitor() -> None:
    _health_monitor.shutdown()

