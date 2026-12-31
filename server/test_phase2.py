import asyncio
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from unittest.mock import patch
import urllib.request
import wave
import numpy as np
import websockets

def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0

def test_os_control():
    print("\n--- Testing OS Control Tools ---")
    from tools import os_control

    # 1. Volume Set
    v_res = os_control.set_volume(42)
    assert v_res["status"] == "success", f"set_volume failed: {v_res}"
    assert v_res["level"] == 42, f"level mismatch: {v_res}"
    print("[OK] os_control.set_volume(42) passed")

    # 2. Volume Mute & Unmute
    m_res = os_control.mute_volume(True)
    assert m_res["status"] == "success", f"mute failed: {m_res}"
    um_res = os_control.mute_volume(False)
    assert um_res["status"] == "success", f"unmute failed: {um_res}"
    print("[OK] os_control.mute_volume toggle passed")

    # 3. Lock Screen (STRICT DRY-RUN ONLY per constraint 4)
    l_res = os_control.lock_screen(dry_run=True)
    assert l_res["status"] == "success", f"lock_screen dry-run failed: {l_res}"
    assert l_res.get("dry_run") is True, f"dry_run flag missing: {l_res}"
    print("[OK] os_control.lock_screen(dry_run=True) passed (workstation not locked)")

    # 4. App Launch Whitelist Enforcement
    bad_res = os_control.launch_app("curl_malicious")
    assert bad_res["status"] == "error", f"Whitelist failed to block: {bad_res}"
    print("[OK] os_control.launch_app blocked unauthorized application successfully")

    # 5. App Launch Allowed Resolution
    chrome_cmd = os_control._resolve_executable("chrome")
    assert chrome_cmd is not None, "Failed to resolve Chrome command list"
    code_cmd = os_control._resolve_executable("code")
    assert code_cmd is not None, "Failed to resolve VS Code command list"
    print(f"[OK] os_control._resolve_executable resolved Chrome: {chrome_cmd}")
    print(f"[OK] os_control._resolve_executable resolved Code: {code_cmd}")

    # 5b. Console Isolation for cmd vs GUI apps (mocked; no live windows spawned)
    expected_flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    with patch.object(os_control.subprocess, "Popen") as mock_popen:
        cmd_res = os_control.launch_app("cmd")
    assert cmd_res["status"] == "success", f"launch_app('cmd') failed: {cmd_res}"
    mock_popen.assert_called_once()
    _, popen_kwargs = mock_popen.call_args
    assert popen_kwargs.get("shell") is False, f"Expected shell=False, got: {popen_kwargs}"
    assert popen_kwargs.get("creationflags") == expected_flags, (
        f"Expected CREATE_NEW_CONSOLE ({expected_flags}), got: {popen_kwargs.get('creationflags')}"
    )
    print(f"[OK] os_control.launch_app('cmd') passed CREATE_NEW_CONSOLE ({expected_flags}) to Popen")

    with patch.object(os_control.subprocess, "Popen") as mock_popen:
        notepad_res = os_control.launch_app("notepad")
    assert notepad_res["status"] == "success", f"launch_app('notepad') failed: {notepad_res}"
    mock_popen.assert_called_once()
    _, notepad_kwargs = mock_popen.call_args
    assert notepad_kwargs.get("shell") is False, f"Expected shell=False, got: {notepad_kwargs}"
    assert "creationflags" not in notepad_kwargs, (
        f"Did not expect creationflags for GUI app 'notepad', got: {notepad_kwargs}"
    )
    print("[OK] os_control.launch_app('notepad') omitted creationflags")

    # 6. Screenshot (graceful handling)
    s_res = os_control.take_screenshot()
    assert "status" in s_res, f"Unexpected screenshot result: {s_res}"
    print(f"[OK] os_control.take_screenshot handled gracefully: status={s_res['status']}")

def test_groq_llm():
    print("\n--- Testing Groq LLM Brain & Tool Calling ---")
    from core.llm import groq_brain

    # Test tool dispatching with isolated empty history
    result = groq_brain.process_message("Please set the master volume to 55 percent", history=[])
    print(f"Assistant Response: {result.text}")
    print(f"Tool Events: {result.tool_events}")

    assert any(e["tool"] == "set_volume" for e in result.tool_events), (
        f"Expected set_volume tool execution, got: {result.tool_events}"
    )
    print("[OK] Groq LLM tool calling correctly dispatched 'set_volume'")

def test_groq_stt():
    print("\n--- Testing Groq Whisper STT Pipeline ---")
    from config import settings
    from groq import Groq

    client = Groq(api_key=settings.GROQ_API_KEY)

    # Synthetic 1-second audio wave (440Hz tone)
    sample_rate = 16000
    t = np.linspace(0, 1.0, sample_rate, False)
    tone = np.sin(440 * t * 2 * np.pi) * 0.3
    audio_int16 = (tone * 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_int16.tobytes())
    buf.seek(0)

    res = client.audio.transcriptions.create(
        file=("tone.wav", buf.getvalue(), "audio/wav"),
        model=settings.GROQ_STT_MODEL,
    )
    print(f"[OK] Groq Whisper transcribed audio buffer: '{res.text}'")

async def verify_websocket_e2e():
    print("\n--- Testing WebSocket Tool Execution E2E ---")
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri) as ws:
        # Initial state
        msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d = json.loads(msg)
        assert d.get("type") == "STATE_CHANGE" and d.get("payload", {}).get("state") == "IDLE"
        print("[OK] Initial WebSocket state: IDLE")

        # Send TEXT_COMMAND requesting OS action
        print("Sending command: 'Set system volume to 40'")
        await ws.send(json.dumps({
            "type": "TEXT_COMMAND",
            "payload": {"text": "Set system volume to 40"}
        }))

        # Collect responses
        tool_executed = False
        assistant_received = False

        start_t = time.time()
        while time.time() - start_t < 15:
            try:
                incoming = await asyncio.wait_for(ws.recv(), timeout=3.0)
                data = json.loads(incoming)
                mtype = data.get("type")
                payload = data.get("payload", {})
                print(f"  -> WebSocket Event: {mtype} - {payload}")

                if mtype == "TOOL_EXECUTION" and payload.get("tool") == "set_volume":
                    tool_executed = True

                if mtype == "TRANSCRIPT" and payload.get("role") == "assistant":
                    assistant_received = True

                if tool_executed and assistant_received:
                    break
            except asyncio.TimeoutError:
                break

        assert tool_executed, "TOOL_EXECUTION for set_volume was not broadcast"
        assert assistant_received, "Assistant TRANSCRIPT was not broadcast"
        print("[OK] WebSocket E2E tool execution and transcript broadcasting verified")

def main():
    test_os_control()
    test_groq_llm()
    test_groq_stt()

    print("\nStarting Kairo FastAPI server for WebSocket E2E verification...")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(Path(__file__).resolve().parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        start_time = time.time()
        while time.time() - start_time < 10:
            if is_port_open(8000):
                break
            time.sleep(0.5)
        else:
            stderr_out = proc.stderr.read().decode(errors="ignore") if proc.stderr else ""
            raise RuntimeError(f"Server did not boot on port 8000 within 10s: {stderr_out}")

        print("[OK] Server booted on port 8000")

        # Verify /health
        req = urllib.request.Request("http://127.0.0.1:8000/health")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.getcode() == 200
        print("[OK] GET /health returned 200")

        # Verify WebSocket E2E
        asyncio.run(verify_websocket_e2e())
        print("\n==========================================")
        print("All Phase 2 Verification Checks PASSED!")
        print("==========================================")

    finally:
        print("Stopping server process...")
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("Server process cleanly stopped.")

if __name__ == "__main__":
    main()
