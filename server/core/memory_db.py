from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Any, Dict, Generator, List, Optional

from config import settings

logger = logging.getLogger("kairo.memory_db")


def _get_connection() -> sqlite3.Connection:
    """Create a thread-safe connection to SQLite with WAL mode enabled."""
    conn = sqlite3.connect(
        settings.DB_PATH,
        timeout=15.0,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Context manager for SQLite operations with auto-commit and rollback."""
    conn = _get_connection()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Database error during transaction: {e}")
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite database with WAL mode and create required tables."""
    settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    with get_db() as conn:
        cursor = conn.cursor()
        
        # Configure WAL mode for concurrency safety
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")

        # Create reminders table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL
            );
            """
        )

        # Create chat_history table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

    logger.info("Database initialized successfully with WAL journal mode.")


def create_reminder(title: str, due_time_iso: str) -> Dict[str, Any]:
    """Insert a new pending reminder and return the record."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO reminders (title, due_time, status, created_at)
            VALUES (?, ?, 'PENDING', ?)
            """,
            (title.strip(), due_time_iso, now_iso),
        )
        reminder_id = cursor.lastrowid

    return {
        "id": reminder_id,
        "title": title.strip(),
        "due_time": due_time_iso,
        "status": "PENDING",
        "created_at": now_iso,
    }


def get_reminder(reminder_id: int) -> Optional[Dict[str, Any]]:
    """Retrieve a single reminder by id."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_pending_reminders() -> List[Dict[str, Any]]:
    """Retrieve all pending reminders ordered by due time."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM reminders WHERE status = 'PENDING' ORDER BY due_time ASC"
        )
        return [dict(row) for row in cursor.fetchall()]


def mark_reminder_status(reminder_id: int, status: str) -> bool:
    """Update status of a reminder (e.g. COMPLETED, EXPIRED, CANCELLED)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE reminders SET status = ? WHERE id = ?",
            (status, reminder_id),
        )
        return cursor.rowcount > 0


def mark_reminder_completed(reminder_id: int) -> bool:
    """Convenience helper to mark reminder as COMPLETED."""
    return mark_reminder_status(reminder_id, "COMPLETED")


def list_reminders(limit: int = 20, include_completed: bool = False) -> List[Dict[str, Any]]:
    """List reminders with optional filtering for completed items."""
    with get_db() as conn:
        cursor = conn.cursor()
        if include_completed:
            cursor.execute(
                "SELECT * FROM reminders ORDER BY due_time ASC LIMIT ?",
                (limit,),
            )
        else:
            cursor.execute(
                "SELECT * FROM reminders WHERE status = 'PENDING' ORDER BY due_time ASC LIMIT ?",
                (limit,),
            )
        return [dict(row) for row in cursor.fetchall()]


def delete_reminder(reminder_id: int) -> bool:
    """Delete a reminder by ID."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        return cursor.rowcount > 0


def add_chat_message(role: str, content: str) -> None:
    """Append a message to the persistent chat history."""
    clean_content = content.strip()
    if not clean_content:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO chat_history (role, content, created_at) VALUES (?, ?, ?)",
            (role, clean_content, now_iso),
        )


def get_recent_chat(limit: int = 6) -> List[Dict[str, str]]:
    """
    Retrieve strictly the last `limit` messages in chronological order.
    Bounded window prevents Groq token limits from overflowing.
    """
    with get_db() as conn:
        cursor = conn.cursor()
        # Fetch latest N in descending order then reverse to chronological order
        cursor.execute(
            """
            SELECT role, content FROM chat_history
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()

    chronological = list(reversed(rows))
    return [{"role": row["role"], "content": row["content"]} for row in chronological]
