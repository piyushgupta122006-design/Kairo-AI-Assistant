import asyncio
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import docx
import pypdf
import websockets

def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0

def wipe_test_data():
    """Wipe all test records from SQLite database to guarantee clean state."""
    from core import memory_db
    try:
        with memory_db.get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM reminders")
            cursor.execute("DELETE FROM chat_history")
            cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('reminders', 'chat_history')")
        print("[OK] Test database teardown completed: all test rows wiped")
    except Exception as e:
        print(f"[WARN] Error during database teardown: {e}")

def assert_clean_database():
    """Verify that kairo.db contains zero lingering test records."""
    from core import memory_db
    with memory_db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM reminders")
        rem_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM chat_history")
        chat_count = cursor.fetchone()[0]
    assert rem_count == 0, f"Lingering reminders found in kairo.db: {rem_count}"
    assert chat_count == 0, f"Lingering chat_history found in kairo.db: {chat_count}"
    print("[OK] Clean production database verified (0 reminders, 0 chat logs)")

def test_file_reader_and_truncation():
    print("\n--- 1. Testing Universal File Reader & Truncation ---")
    from tools import file_reader

    # 1. Plain text / code
    sample_code = "def hello():\n    return 'Hello from Kairo test script'\n"
    res_code = file_reader.read_bytes_content("test_script.py", sample_code.encode("utf-8"))
    assert res_code["status"] == "success"
    assert "Hello from Kairo test script" in res_code["content"]
    assert not res_code["truncated"]
    print("[OK] Plain text/code parsing verified")

    # 2. DOCX parsing
    doc = docx.Document()
    doc.add_heading("Kairo Test Document", level=1)
    doc.add_paragraph("This is a paragraph inside a Word document.")
    docx_buf = io.BytesIO()
    doc.save(docx_buf)
    docx_buf.seek(0)

    res_docx = file_reader.read_bytes_content("sample.docx", docx_buf.getvalue())
    assert res_docx["status"] == "success"
    assert "This is a paragraph inside a Word document" in res_docx["content"]
    assert not res_docx["truncated"]
    print("[OK] DOCX parsing verified")

    # 3. PDF parsing
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    pdf_buf.seek(0)

    res_pdf = file_reader.read_bytes_content("sample.pdf", pdf_buf.getvalue())
    assert res_pdf["status"] == "success"
    print("[OK] PDF parsing verified")

    # 4. Truncation safeguard (8,000 characters)
    large_text = "A" * 12000
    res_large = file_reader.read_bytes_content("large.txt", large_text.encode("utf-8"))
    assert res_large["truncated"] is True
    assert res_large["char_count"] < 8200
    assert "[Content truncated to 8,000 characters" in res_large["content"]
    print(f"[OK] Truncation ceiling verified: raw {res_large['raw_char_count']} chars -> truncated to {res_large['char_count']} chars")

def test_sqlite_wal_and_windowing():
    print("\n--- 2. Testing SQLite WAL Mode & History Windowing ---")
    from core import memory_db

    memory_db.init_db()

    # Verify WAL journal mode
    with memory_db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode;")
        mode = cursor.fetchone()[0]
        assert str(mode).lower() == "wal", f"Expected WAL mode, got {mode}"
        print(f"[OK] SQLite PRAGMA journal_mode verified: {mode.upper()}")

    # Test reminder operations
    r = memory_db.create_reminder("Test WAL Reminder", "2026-10-26T18:00:00+00:00")
    assert r["id"] > 0
    assert r["status"] == "PENDING"

    memory_db.mark_reminder_completed(r["id"])
    updated = memory_db.get_reminder(r["id"])
    assert updated["status"] == "COMPLETED"
    print("[OK] SQLite Reminder CRUD verified")

    # Test windowed chat history (insert 10 messages, assert last 6 returned in order)
    for i in range(10):
        role = "user" if i % 2 == 0 else "assistant"
        memory_db.add_chat_message(role, f"Message index {i}")

    history = memory_db.get_recent_chat(limit=6)
    assert len(history) == 6, f"Expected 6 messages, got {len(history)}"
    assert history[0]["content"] == "Message index 4"
    assert history[-1]["content"] == "Message index 9"
    print(f"[OK] Bounded chat history windowing verified: exactly 6 messages ({history[0]['content']} -> {history[-1]['content']})")

def test_timezone_and_rollover():
    print("\n--- 3. Testing Timezone Awareness & Past Time Rollover ---")
    from tools import reminders

    local_tz = reminders.get_local_timezone()
    now_local = datetime.now(local_tz)

    # Relative seconds test
    due_rel = reminders.parse_due_time(delay_seconds=60)
    assert due_rel > datetime.now(timezone.utc)
    print(f"[OK] Relative delay parsing verified: {due_rel.isoformat()}")

    # Past time rollover test using 2-default date comparison (independent of word count)
    past_local = now_local - timedelta(hours=1)
    past_time_str = past_local.strftime("%H:%M")
    due_rollover = reminders.parse_due_time(due_time_str=f"{past_time_str} please")

    # Rolled over timestamp must be in the future (tomorrow)
    now_utc = datetime.now(timezone.utc)
    assert due_rollover > now_utc, f"Rollover failed: {due_rollover} <= {now_utc}"
    assert (due_rollover - now_utc).total_seconds() > 18 * 3600, "Rollover should be tomorrow (>18 hours away)"
    print(f"[OK] Past time '{past_time_str} please' (multi-word) successfully rolled over to tomorrow: {due_rollover.isoformat()}")

def test_apscheduler_event_driven():
    print("\n--- 4. Testing APScheduler Native Date Trigger ---")
    from tools import reminders
    from core import memory_db

    triggered = []

    def on_trigger(rid, title, due_time):
        triggered.append((rid, title))
        print(f"  -> Callback invoked for reminder {rid}: '{title}'")

    reminders.start_reminder_scheduler(broadcast_callback=on_trigger)

    # Schedule reminder 1.5 seconds in the future
    res = reminders.create_reminder_tool(title="Quick APScheduler Test", delay_seconds=1)
    assert res["status"] == "success"
    rid = res["id"]
    print(f"[OK] Scheduled reminder id={rid} with 1-second delay")

    # Wait for native date trigger
    time.sleep(2.5)
    reminders.shutdown_reminder_scheduler()

    assert any(item[0] == rid for item in triggered), f"Reminder {rid} was not triggered in callback"
    # Verify marked completed in SQLite
    rec = memory_db.get_reminder(rid)
    assert rec["status"] == "COMPLETED", f"Status not COMPLETED: {rec}"
    print("[OK] Native date trigger fired, callback executed, SQLite marked COMPLETED")

def test_selective_context_and_groq_tools():
    print("\n--- 5. Testing Groq Tool Calling & Selective Context Injection ---")
    from core.llm import _should_inject_document_context, groq_brain

    file_ctx = {
        "filename": "quarterly_financials.txt",
        "char_count": 1500,
        "content": "Quarterly net revenue grew by 24% year-over-year. Operating margin reached 31%."
    }

    # Generic OS commands MUST NOT inject context (even if 'code' appears in 'open vs code')
    assert not _should_inject_document_context("open vs code", file_ctx)
    assert not _should_inject_document_context("launch code", file_ctx)
    assert not _should_inject_document_context("open chrome", file_ctx)
    assert not _should_inject_document_context("set volume to 40", file_ctx)
    assert not _should_inject_document_context("mute volume", file_ctx)
    assert not _should_inject_document_context("take a screenshot", file_ctx)
    print("[OK] Generic OS commands and app launches (including 'open vs code') correctly skip context injection")

    # Document queries and Hinglish triggers MUST inject context
    assert _should_inject_document_context("Summarize the uploaded file", file_ctx)
    assert _should_inject_document_context("What was the operating margin in the document?", file_ctx)
    assert _should_inject_document_context("Explain quarterly_financials", file_ctx)
    assert _should_inject_document_context("isme kya likha hai batao", file_ctx)
    assert _should_inject_document_context("isko padho aur samjhao", file_ctx)
    print("[OK] English and Hinglish question triggers correctly inject document context")

    # Test Groq create_reminder tool call with isolated empty history
    res = groq_brain.process_message("Remind me in 30 minutes to review the budget", history=[])
    print(f"Assistant response: {res.text}")
    print(f"Tool events: {res.tool_events}")
    assert any(e["tool"] == "create_reminder" for e in res.tool_events), f"Expected create_reminder tool, got {res.tool_events}"
    print("[OK] Groq tool calling dispatched 'create_reminder' successfully")

async def verify_fastapi_e2e():
    print("\n--- 6. Testing FastAPI REST & WebSocket E2E ---")
    
    # 1. Test POST /api/upload with multipart form-data
    boundary = "----KairoTestBoundary7MA4YWxkTrZu0gW"
    sample_content = "KAIRO SPEC: The assistant runs locally on port 8000 and uses Qwen for reasoning."
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="kairo_spec.txt"\r\n'
        f"Content-Type: text/plain\r\n\r\n"
        f"{sample_content}\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")

    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.getcode() == 200
        upload_resp = json.loads(resp.read().decode())
        assert upload_resp["status"] == "success"
        assert upload_resp["filename"] == "kairo_spec.txt"
        print(f"[OK] POST /api/upload succeeded: {upload_resp['message']}")

    # 2. Test GET /api/context
    req_ctx = urllib.request.Request("http://127.0.0.1:8000/api/context")
    with urllib.request.urlopen(req_ctx, timeout=5) as resp:
        ctx_data = json.loads(resp.read().decode())
        assert ctx_data["active"] is True
        assert ctx_data["filename"] == "kairo_spec.txt"
        print(f"[OK] GET /api/context verified: active file = '{ctx_data['filename']}'")

    # 3. Test WebSocket document query & reminder
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri) as ws:
        # Initial state
        await ws.recv()

        # Query the uploaded document
        print("Sending command: 'What model does the kairo_spec document say is used?'")
        await ws.send(json.dumps({
            "type": "TEXT_COMMAND",
            "payload": {"text": "What model does the kairo_spec document say is used?"}
        }))

        doc_answered = False
        start_t = time.time()
        while time.time() - start_t < 20:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                data = json.loads(msg)
                if data.get("type") == "TRANSCRIPT" and data.get("payload", {}).get("role") == "assistant":
                    ans = data["payload"]["text"]
                    print(f"  -> Assistant answer: '{ans}'")
                    if "qwen" in ans.lower():
                        doc_answered = True
                        break
            except asyncio.TimeoutError:
                continue

        assert doc_answered, "Assistant did not answer document query using active context"
        print("[OK] Assistant answered document query using active context successfully")

    # 4. Test DELETE /api/context
    req_del = urllib.request.Request("http://127.0.0.1:8000/api/context", method="DELETE")
    with urllib.request.urlopen(req_del, timeout=5) as resp:
        assert resp.getcode() == 200
        del_data = json.loads(resp.read().decode())
        assert del_data["status"] == "success"
        print("[OK] DELETE /api/context cleared document context")

def main():
    # Guarantee clean starting state
    wipe_test_data()

    try:
        test_file_reader_and_truncation()
        test_sqlite_wal_and_windowing()
        test_timezone_and_rollover()
        test_apscheduler_event_driven()
        test_selective_context_and_groq_tools()

        print("\nStarting Kairo FastAPI server for Phase 3 E2E verification...")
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

            # Run FastAPI & WebSocket E2E checks
            asyncio.run(verify_fastapi_e2e())

        finally:
            print("Stopping server process...")
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            print("Server process cleanly stopped.")

    finally:
        # Mandatory teardown cleanup to ensure zero test pollution in production DB
        print("\n--- Cleaning Up Database Artifacts ---")
        wipe_test_data()
        assert_clean_database()

    print("\n==========================================")
    print("All Phase 3 Verification Checks PASSED (Clean DB Confirmed)!")
    print("==========================================")

if __name__ == "__main__":
    main()
