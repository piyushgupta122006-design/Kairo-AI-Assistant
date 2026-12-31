import asyncio
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import websockets

def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0

async def verify_ws():
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri) as ws:
        # 1. Expect initial state broadcast
        msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
        data = json.loads(msg)
        assert data.get("type") == "STATE_CHANGE", f"Unexpected initial msg: {data}"
        assert data.get("payload", {}).get("state") == "IDLE", f"Unexpected state: {data}"
        print("[OK] Initial WebSocket state verified: IDLE")

        # 2. Test START_LISTENING
        await ws.send(json.dumps({"type": "START_LISTENING"}))
        msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
        data = json.loads(msg)
        assert data.get("type") == "STATE_CHANGE"
        assert data.get("payload", {}).get("state") == "LISTENING"
        print("[OK] State transition to LISTENING verified")

        # 3. Test STOP_LISTENING
        await ws.send(json.dumps({"type": "STOP_LISTENING"}))
        msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
        data = json.loads(msg)
        assert data.get("type") == "STATE_CHANGE"
        assert data.get("payload", {}).get("state") == "IDLE"
        print("[OK] State transition to IDLE verified")

        # 4. Test TEXT_COMMAND
        await ws.send(json.dumps({"type": "TEXT_COMMAND", "payload": {"text": "Ping"}}))
        # Expect user transcript
        msg1 = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d1 = json.loads(msg1)
        assert d1.get("type") == "TRANSCRIPT" and d1.get("payload", {}).get("role") == "user"
        print("[OK] User transcript broadcast verified")

        # Expect THINKING state
        msg2 = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d2 = json.loads(msg2)
        assert d2.get("type") == "STATE_CHANGE" and d2.get("payload", {}).get("state") == "THINKING"
        print("[OK] State transition to THINKING verified")

        # Expect assistant transcript
        msg3 = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d3 = json.loads(msg3)
        assert d3.get("type") == "TRANSCRIPT" and d3.get("payload", {}).get("role") == "assistant"
        # Expect SPEAKING state when TTS worker starts
        msg_speaking = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d_speaking = json.loads(msg_speaking)
        assert d_speaking.get("type") == "STATE_CHANGE" and d_speaking.get("payload", {}).get("state") == "SPEAKING"
        print("[OK] State transition to SPEAKING verified")

        # 5. Test STOP_SPEAKING interrupt
        await ws.send(json.dumps({"type": "STOP_SPEAKING"}))
        msg4 = await asyncio.wait_for(ws.recv(), timeout=3.0)
        d4 = json.loads(msg4)
        assert d4.get("type") == "STATE_CHANGE" and d4.get("payload", {}).get("state") == "IDLE"
        print("[OK] STOP_SPEAKING interrupt & state return to IDLE verified")

def main():
    print("Starting Kairo server on port 8000...")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(Path(__file__).resolve().parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        # Wait for port 8000 to be open
        start_time = time.time()
        while time.time() - start_time < 10:
            if is_port_open(8000):
                break
            time.sleep(0.5)
        else:
            stderr_out = proc.stderr.read().decode(errors="ignore") if proc.stderr else ""
            raise RuntimeError(f"Server did not start within 10s. Stderr: {stderr_out}")

        print("[OK] Server booted and listening on http://127.0.0.1:8000")

        # Test /health endpoint
        req = urllib.request.Request("http://127.0.0.1:8000/health")
        with urllib.request.urlopen(req, timeout=5) as resp:
            status_code = resp.getcode()
            body = json.loads(resp.read().decode())
            assert status_code == 200, f"Health check returned {status_code}"
            assert body.get("status") == "ok", f"Health status not ok: {body}"
            print(f"[OK] GET /health verified: {body}")

        # Test WebSocket
        asyncio.run(verify_ws())
        print("\nAll Phase 1 verifications PASSED successfully!")

    finally:
        print("Terminating server process...")
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("Server process cleanly stopped.")

if __name__ == "__main__":
    main()
