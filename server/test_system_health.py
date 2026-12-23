import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict
import unittest.mock as mock

# Ensure project root and server directory are on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from fastapi.testclient import TestClient
from server.main import DIRECT_TOOL_REGISTRY, app, parse_imperative_os_command
from server.tools import system_health
from server.tools.system_health import (
    HealthMonitorDaemon,
    get_battery_status,
    get_system_metrics,
    get_cpu_status,
    get_ram_status,
)


def test_battery_status_telemetry():
    print("[TEST 1/5] Testing battery status extraction and fallback...")
    bat = get_battery_status()
    assert isinstance(bat, dict), "get_battery_status must return a dictionary"
    assert "status" in bat, "Missing 'status' in battery telemetry"
    assert "percent" in bat, "Missing 'percent' in battery telemetry"
    assert "plugged" in bat, "Missing 'plugged' in battery telemetry"
    assert "message" in bat, "Missing 'message' in battery telemetry"
    assert bat["status"] in ("success", "unavailable", "error")
    assert 0 <= bat["percent"] <= 100, f"Invalid battery percentage: {bat['percent']}"
    assert isinstance(bat["plugged"], bool), "plugged must be a boolean"
    print(f"  -> Detected Battery State: {bat['message']} (percent={bat['percent']}%, plugged={bat['plugged']})")
    print("  [OK] Battery status telemetry verified.")


def test_system_metrics_telemetry():
    print("[TEST 2/5] Testing system resource metrics (CPU, RAM, Battery)...")
    metrics = get_system_metrics()
    assert isinstance(metrics, dict), "get_system_metrics must return a dictionary"
    assert metrics.get("status") == "success"
    assert "cpu_percent" in metrics
    assert "ram_percent" in metrics
    assert "ram_available_gb" in metrics
    assert "ram_total_gb" in metrics
    assert "battery" in metrics
    assert 0.0 <= metrics["cpu_percent"] <= 100.0
    assert 0.0 <= metrics["ram_percent"] <= 100.0
    assert metrics["ram_available_gb"] > 0
    assert metrics["cpu_percent"] >= 0.5, f"Expected active CPU >= 0.5%, got {metrics['cpu_percent']}"
    assert "CPU is at 0 percent" not in metrics["message"], f"Cold-start 0 percent defect in message: {metrics['message']}"
    assert "System status report: CPU is at" in metrics["message"], f"Expected 'System status report: CPU is at' in message, got '{metrics['message']}'"
    assert "percent, RAM is at" in metrics["message"], f"Expected 'percent, RAM is at' in message, got '{metrics['message']}'"
    assert "GB available." in metrics["message"], f"Expected 'GB available.' in message, got '{metrics['message']}'"
    assert re.search(r"System status report: CPU is at \d+ percent, RAM is at \d+ percent with \d+GB available\.", metrics["message"]), (
        f"Message does not match clean integer formatting: {metrics['message']}"
    )
    print(f"  -> System Metrics Snapshot: {metrics['message']}")
    print("  [OK] System metrics telemetry verified.")

    # Granular CPU status verification
    cpu_data = get_cpu_status()
    assert cpu_data["status"] == "success"
    assert "cpu_percent" in cpu_data
    assert 0.0 <= cpu_data["cpu_percent"] <= 100.0
    assert cpu_data["cpu_percent"] >= 1, f"Expected active CPU >= 1 percent, got {cpu_data['cpu_percent']}"
    assert cpu_data["message"] != "CPU is at 0 percent.", f"Cold-start 0 percent defect in CPU message: {cpu_data['message']}"
    assert re.search(r"CPU is at \d+ percent\.", cpu_data["message"])
    print(f"  -> Granular CPU Snapshot: {cpu_data['message']}")
    print("  [OK] Granular CPU status verified (non-zero baseline confirmed).")

    # Granular RAM status verification
    ram_data = get_ram_status()
    assert ram_data["status"] == "success"
    assert "ram_percent" in ram_data
    assert "ram_available_gb" in ram_data
    assert 0.0 <= ram_data["ram_percent"] <= 100.0
    assert ram_data["ram_available_gb"] > 0
    assert re.search(r"RAM is at \d+ percent with \d+GB available\.", ram_data["message"])
    print(f"  -> Granular RAM Snapshot: {ram_data['message']}")
    print("  [OK] Granular RAM status verified.")

    # Mock simulation of cold-start and sub-0.5% fallback to interval=0.1
    # 1. Zero return (0.0) -> triggers fallback
    with mock.patch("psutil.cpu_percent", side_effect=[0.0, 24.6]) as mock_cpu:
        res = get_cpu_status()
        assert res["cpu_percent"] == 25
        assert res["message"] == "CPU is at 25 percent."
        assert mock_cpu.call_count == 2
        assert mock_cpu.call_args_list[0] == mock.call(interval=None)
        assert mock_cpu.call_args_list[1] == mock.call(interval=0.1)

    # 2. Sub-0.5% return (0.4) -> triggers fallback so active runtime never rounds to 0%
    with mock.patch("psutil.cpu_percent", side_effect=[0.4, 18.2]) as mock_cpu_sub:
        res_sub = get_cpu_status()
        assert res_sub["cpu_percent"] == 18
        assert res_sub["message"] == "CPU is at 18 percent."
        assert mock_cpu_sub.call_count == 2
        assert mock_cpu_sub.call_args_list[0] == mock.call(interval=None)
        assert mock_cpu_sub.call_args_list[1] == mock.call(interval=0.1)

    # 3. Normal return (15.0) -> does NOT trigger fallback (0ms latency preserved)
    with mock.patch("psutil.cpu_percent", side_effect=[15.0]) as mock_cpu_normal:
        res_norm = get_cpu_status()
        assert res_norm["cpu_percent"] == 15
        assert res_norm["message"] == "CPU is at 15 percent."
        assert mock_cpu_normal.call_count == 1

    # 4. System metrics zero-return fallback
    with mock.patch("psutil.cpu_percent", side_effect=[0.0, 24.6]) as mock_cpu_sys:
        res_sys = get_system_metrics()
        assert res_sys["cpu_percent"] == 24.6
        assert "CPU is at 25 percent" in res_sys["message"]
        assert mock_cpu_sys.call_count == 2
    print("  [OK] CPU cold-start (0.0) and sub-0.5% (0.4) fallback to interval=0.1 verified.")


def test_battery_guard_hysteresis_state_machine():
    print("[TEST 3/5] Testing autonomous guard hysteresis and anti-spam transitions...")
    daemon = HealthMonitorDaemon(poll_interval=100.0)

    # Mock dispatch functions to track invocations without actual speech / soundcard output
    orig_check = daemon._check_battery_state

    # 1. Start in NORMAL state
    assert daemon._alert_state == "NORMAL"

    # 2. Simulate battery dropping to 18% (unplugged) -> should trigger LOW alert
    daemon._check_battery_state({"status": "success", "percent": 18, "plugged": False})
    assert daemon._alert_state == "LOW", f"Expected LOW alert state, got {daemon._alert_state}"

    # 3. Simulate battery still at 18% (unplugged) -> must NOT re-trigger alert (state hysteresis)
    prev_state = daemon._alert_state
    daemon._check_battery_state({"status": "success", "percent": 18, "plugged": False})
    assert daemon._alert_state == "LOW", "State changed unexpectedly on identical reading"

    # 4. Simulate critical battery at 8% (unplugged) -> should transition to CRITICAL_LOW
    daemon._check_battery_state({"status": "success", "percent": 8, "plugged": False})
    assert daemon._alert_state == "CRITICAL_LOW", f"Expected CRITICAL_LOW, got {daemon._alert_state}"

    # 5. Simulate charger connected, battery charging at 50% -> should reset to NORMAL
    daemon._check_battery_state({"status": "success", "percent": 50, "plugged": True})
    assert daemon._alert_state == "NORMAL", f"Expected reset to NORMAL, got {daemon._alert_state}"

    # 6. Simulate battery reaching 96% plugged -> should transition to OVERCHARGE alert
    daemon._check_battery_state({"status": "success", "percent": 96, "plugged": True})
    assert daemon._alert_state == "OVERCHARGE", f"Expected OVERCHARGE, got {daemon._alert_state}"

    # 7. Simulate battery still at 96% plugged -> hysteresis prevents duplicate alert
    daemon._check_battery_state({"status": "success", "percent": 96, "plugged": True})
    assert daemon._alert_state == "OVERCHARGE"

    # 8. Unplug at 85% -> resets back to NORMAL
    daemon._check_battery_state({"status": "success", "percent": 85, "plugged": False})
    assert daemon._alert_state == "NORMAL"

    print("  [OK] Alert state hysteresis verified (anti-spam protection operational).")


def test_intent_router_patterns():
    print("[TEST 4/5] Testing fast-path intent router for battery & system metrics...")
    
    # English battery patterns
    battery_queries = [
        "battery",
        "battery status",
        "battery percentage",
        "battery level",
        "laptop charge",
        "charge kitna hai",
        "kitna charge hai",
        "battery kitni hai",
        "battery kya hai",
        "battery status?",
        "battery kitni hai?",
        "what is the battery percentage?",
    ]
    for q in battery_queries:
        res = parse_imperative_os_command(q)
        assert res is not None, f"Query '{q}' failed to match fast-path intent router"
        assert res["tool"] == "get_battery", f"Query '{q}' routed to '{res['tool']}', expected 'get_battery'"

    # Educational / informational questions must bypass to LLM (return None)
    battery_questions = [
        "how does a battery work?",
        "why does a battery discharge?",
    ]
    for q in battery_questions:
        res = parse_imperative_os_command(q)
        assert res is None, f"Query '{q}' should bypass to LLM, but got {res}"

    # CPU specific patterns
    cpu_queries = [
        "cpu usage",
        "cpu usage?",
        "tell me cpu usage",
        "cpu utilization",
        "cpu load",
        "kitna cpu usage",
    ]
    for q in cpu_queries:
        res = parse_imperative_os_command(q)
        assert res is not None, f"Query '{q}' failed to match fast-path intent router"
        assert res["tool"] == "get_cpu", f"Query '{q}' routed to '{res['tool']}', expected 'get_cpu'"

    # RAM / Memory specific patterns
    ram_queries = [
        "ram usage",
        "ram usage?",
        "memory usage?",
        "tell me ram usage",
        "ram utilization",
        "memory available",
        "kitna ram usage",
    ]
    for q in ram_queries:
        res = parse_imperative_os_command(q)
        assert res is not None, f"Query '{q}' failed to match fast-path intent router"
        assert res["tool"] == "get_ram", f"Query '{q}' routed to '{res['tool']}', expected 'get_ram'"

    # Full system metrics patterns
    system_queries = [
        "system status",
        "system health",
        "system metrics",
        "tell me system status",
        "system status?",
        "what is the system status?",
        "and the system set us",
        "system set us?",
        "system stats",
        "and please tell me system status",
    ]
    for q in system_queries:
        res = parse_imperative_os_command(q)
        assert res is not None, f"Query '{q}' failed to match fast-path intent router"
        assert res["tool"] == "system_status", f"Query '{q}' routed to '{res['tool']}', expected 'system_status'"

    # Tool registry verification
    assert "get_battery" in DIRECT_TOOL_REGISTRY, "get_battery must be in DIRECT_TOOL_REGISTRY"
    assert "system_status" in DIRECT_TOOL_REGISTRY, "system_status must be in DIRECT_TOOL_REGISTRY"
    assert "get_cpu" in DIRECT_TOOL_REGISTRY, "get_cpu must be in DIRECT_TOOL_REGISTRY"
    assert "get_ram" in DIRECT_TOOL_REGISTRY, "get_ram must be in DIRECT_TOOL_REGISTRY"

    # Direct execution check
    bat_res = DIRECT_TOOL_REGISTRY["get_battery"]()
    assert "message" in bat_res
    sys_res = DIRECT_TOOL_REGISTRY["system_status"]()
    assert "message" in sys_res
    cpu_res = DIRECT_TOOL_REGISTRY["get_cpu"]()
    assert cpu_res["status"] == "success" and "CPU is at" in cpu_res["message"]
    ram_res = DIRECT_TOOL_REGISTRY["get_ram"]()
    assert ram_res["status"] == "success" and "RAM is at" in ram_res["message"]

    print("  [OK] Fast-path intent router patterns and registry verified across English and Hinglish.")


def test_daemon_lifecycle():
    print("[TEST 5/5] Testing HealthMonitorDaemon thread lifecycle...")
    daemon = HealthMonitorDaemon(poll_interval=0.2)
    assert daemon._thread is None or not daemon._thread.is_alive()

    daemon.start()
    assert daemon._thread is not None and daemon._thread.is_alive()
    assert daemon._thread.name == "Kairo-Health-Monitor"

    # Let it run one cycle
    time.sleep(0.3)

    daemon.shutdown()
    assert not daemon._thread.is_alive(), "Daemon thread did not terminate within timeout"
    print("  [OK] HealthMonitorDaemon start/stop lifecycle verified without thread leaks.")


def test_api_metrics_endpoint():
    print("[TEST 6/6] Testing GET /api/metrics endpoint contracts and fallbacks...")
    # Do not enter context manager so FastAPI lifespan daemons/DB init do not run.
    client = TestClient(app)
    expected_keys = {
        "cpu_percent",
        "ram_percent",
        "ram_available_gb",
        "battery_percent",
        "battery_plugged",
        "has_battery",
        "status",
    }

    # 1. Mocked laptop with battery
    laptop_payload = {
        "status": "success",
        "cpu_percent": 18.44,
        "ram_percent": 61.26,
        "ram_available_gb": 6.18,
        "ram_total_gb": 16.0,
        "battery": {"status": "success", "percent": 72, "plugged": False, "seconds_left": 7200, "message": "ok"},
        "message": "ok",
    }
    with mock.patch("server.main.system_health.get_system_metrics", return_value=laptop_payload):
        resp = client.get("/api/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert set(data.keys()) == expected_keys
        assert data == {
            "cpu_percent": 18.4,
            "ram_percent": 61.3,
            "ram_available_gb": 6.2,
            "battery_percent": 72,
            "battery_plugged": False,
            "has_battery": True,
            "status": "success",
        }

    # 2. Mocked AC-only desktop (no battery)
    desktop_payload = {
        "status": "success",
        "cpu_percent": 9.1,
        "ram_percent": 40.5,
        "ram_available_gb": 19.0,
        "ram_total_gb": 32.0,
        "battery": {"status": "unavailable", "percent": 100, "plugged": True, "seconds_left": None, "message": "AC"},
        "message": "ok",
    }
    with mock.patch("server.main.system_health.get_system_metrics", return_value=desktop_payload):
        resp = client.get("/api/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert set(data.keys()) == expected_keys
        assert data["has_battery"] is False
        assert data["battery_percent"] is None
        assert data["battery_plugged"] is None
        assert data["status"] == "success"

    # 3. Mocked error state
    with mock.patch("server.main.system_health.get_system_metrics", return_value={"status": "error", "message": "boom"}):
        resp = client.get("/api/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert set(data.keys()) == expected_keys
        assert data == {
            "cpu_percent": None,
            "ram_percent": None,
            "ram_available_gb": None,
            "battery_percent": None,
            "battery_plugged": None,
            "has_battery": False,
            "status": "error",
        }

    # 4. Live host snapshot
    live_resp = client.get("/api/metrics")
    assert live_resp.status_code == 200
    live = live_resp.json()
    assert set(live.keys()) == expected_keys
    assert live["status"] == "success"
    assert 0.0 <= live["cpu_percent"] <= 100.0
    assert 0.0 <= live["ram_percent"] <= 100.0
    assert live["ram_available_gb"] > 0.0
    print(f"  -> Live /api/metrics: {live}")
    print("  [OK] GET /api/metrics endpoint verified.")


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO BATTERY, POWER & HEALTH GUARD VERIFICATION")
    print("==================================================")
    try:
        test_battery_status_telemetry()
        test_system_metrics_telemetry()
        test_battery_guard_hysteresis_state_machine()
        test_intent_router_patterns()
        test_daemon_lifecycle()
        test_api_metrics_endpoint()
        print("\n==================================================")
        print("  ALL SYSTEM HEALTH VERIFICATION TESTS PASSED [OK]")
        print("==================================================")
    except Exception as e:
        print(f"\n[FAIL] Test suite raised exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

