from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Callable, Dict, Optional
from apscheduler.schedulers.background import BackgroundScheduler
from dateutil import parser as date_parser

from core import memory_db
from core.tts import tts_worker

logger = logging.getLogger("kairo.reminders")

# Global background scheduler instance
_scheduler: Optional[BackgroundScheduler] = None
_broadcast_callback: Optional[Callable[[int, str, str], Any]] = None


def get_local_timezone():
    """Determine local system timezone."""
    return datetime.now().astimezone().tzinfo


def parse_due_time(
    delay_seconds: Optional[int] = None,
    due_time_str: Optional[str] = None,
) -> datetime:
    """
    Parse due time with timezone awareness and past-time rollover.
    - If delay_seconds is given: calculates now_utc + delay.
    - If due_time_str is given: localizes naive datetimes to local system timezone.
      If the time has already passed today, rolls over by +1 day.
    - Returns UTC datetime.
    """
    now_utc = datetime.now(timezone.utc)
    local_tz = get_local_timezone()
    now_local = datetime.now(local_tz)

    if delay_seconds is not None and delay_seconds > 0:
        return now_utc + timedelta(seconds=int(delay_seconds))

    if due_time_str:
        cleaned = due_time_str.strip()
        default_a = datetime(2000, 1, 1)
        default_b = datetime(2001, 2, 2)
        
        # Test if an explicit date was provided by parsing with two different default dates
        parsed_a = date_parser.parse(cleaned, fuzzy=True, default=default_a)
        parsed_b = date_parser.parse(cleaned, fuzzy=True, default=default_b)
        has_explicit_date = (parsed_a.date() == parsed_b.date())

        # Parse using today's local date as baseline
        parsed = date_parser.parse(
            cleaned,
            fuzzy=True,
            default=datetime(now_local.year, now_local.month, now_local.day),
        )

        # Localize naive timestamp to local system timezone
        if parsed.tzinfo is None:
            parsed_local = parsed.replace(tzinfo=local_tz)
        else:
            parsed_local = parsed.astimezone(local_tz)

        # If time has already passed today and no explicit date was supplied, rollover to tomorrow
        if not has_explicit_date and parsed_local <= now_local:
            parsed_local += timedelta(days=1)

        return parsed_local.astimezone(timezone.utc)

    # Default fallback: 5 minutes from now if neither was provided
    return now_utc + timedelta(minutes=5)


def _on_reminder_triggered(reminder_id: int, title: str, due_time_iso: str) -> None:
    """Invoked by APScheduler native date trigger when a reminder expires."""
    logger.info(f"Reminder triggered [ID={reminder_id}]: '{title}'")
    
    # 1. Update SQLite status
    memory_db.mark_reminder_completed(reminder_id)

    # 2. Trigger WebSocket alert event via registered callback
    if _broadcast_callback:
        try:
            _broadcast_callback(reminder_id, title, due_time_iso)
        except Exception as e:
            logger.error(f"Error executing reminder broadcast callback: {e}")

    # 3. Speak non-blocking vocal alert
    tts_worker.speak(f"Reminder alert: {title}")

    # 4. Trigger non-blocking native Windows toast notification banner
    try:
        from tools.notifications import send_toast_notification_async
        send_toast_notification_async(title="Kairo Reminder", message=title)
    except Exception as notif_err:
        logger.warning(f"Could not send native toast notification for reminder {reminder_id}: {notif_err}")


def schedule_reminder_job(reminder_id: int, title: str, due_datetime_utc: datetime) -> None:
    """Register an event-driven date job with APScheduler."""
    global _scheduler
    if not _scheduler or not _scheduler.running:
        logger.warning("Scheduler is not running; starting on-demand.")
        start_reminder_scheduler(_broadcast_callback)

    job_id = f"reminder_{reminder_id}"
    _scheduler.add_job(
        _on_reminder_triggered,
        trigger="date",
        run_date=due_datetime_utc,
        args=[reminder_id, title, due_datetime_utc.isoformat()],
        id=job_id,
        replace_existing=True,
    )
    logger.info(f"Scheduled APScheduler date job '{job_id}' for {due_datetime_utc.isoformat()}")


def create_reminder_tool(
    title: str,
    delay_seconds: Optional[int] = None,
    due_time: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Tool function called by Groq LLM to create and schedule a reminder.
    """
    clean_title = title.strip() if title else "Untitled Reminder"
    try:
        due_dt = parse_due_time(delay_seconds=delay_seconds, due_time_str=due_time)
        due_iso = due_dt.isoformat()

        # Save record in SQLite
        record = memory_db.create_reminder(title=clean_title, due_time_iso=due_iso)

        # Schedule event-driven trigger
        schedule_reminder_job(
            reminder_id=record["id"],
            title=clean_title,
            due_datetime_utc=due_dt,
        )

        local_tz = get_local_timezone()
        local_display = due_dt.astimezone(local_tz).strftime("%I:%M %p, %b %d")

        return {
            "status": "success",
            "id": record["id"],
            "title": clean_title,
            "due_time": due_iso,
            "display_time": local_display,
            "message": f"Reminder set for '{clean_title}' at {local_display}",
        }
    except Exception as e:
        logger.error(f"Failed to create reminder: {e}")
        return {
            "status": "error",
            "message": f"Failed to schedule reminder: {e}",
        }


def list_reminders_tool(
    limit: int = 10,
    include_completed: bool = False,
) -> Dict[str, Any]:
    """
    Tool function called by Groq LLM to view active and past reminders.
    """
    try:
        reminders = memory_db.list_reminders(limit=limit, include_completed=include_completed)
        return {
            "status": "success",
            "count": len(reminders),
            "reminders": reminders,
            "message": f"Found {len(reminders)} reminders.",
        }
    except Exception as e:
        logger.error(f"Failed to list reminders: {e}")
        return {
            "status": "error",
            "message": f"Failed to list reminders: {e}",
        }


def sync_pending_reminders_on_startup() -> None:
    """
    Sync pending reminders from SQLite on server boot:
    - If due in the future: schedule native APScheduler date trigger.
    - If already expired: mark as EXPIRED in SQLite.
    """
    now_utc = datetime.now(timezone.utc)
    pending = memory_db.get_pending_reminders()
    scheduled_count = 0
    expired_count = 0

    for rem in pending:
        try:
            due_dt = datetime.fromisoformat(rem["due_time"])
            if due_dt > now_utc:
                schedule_reminder_job(rem["id"], rem["title"], due_dt)
                scheduled_count += 1
            else:
                # Mark expired
                memory_db.mark_reminder_status(rem["id"], "EXPIRED")
                expired_count += 1
        except Exception as e:
            logger.warning(f"Could not parse due_time for reminder {rem['id']}: {e}")

    logger.info(
        f"Reminder startup sync complete: {scheduled_count} scheduled, {expired_count} expired."
    )


def start_reminder_scheduler(
    broadcast_callback: Optional[Callable[[int, str, str], Any]] = None,
) -> None:
    """Initialize and start the background scheduler."""
    global _scheduler, _broadcast_callback
    _broadcast_callback = broadcast_callback

    if _scheduler is None:
        _scheduler = BackgroundScheduler()

    if not _scheduler.running:
        _scheduler.start()
        logger.info("APScheduler background scheduler started.")

    # Synchronize any existing pending reminders from database
    sync_pending_reminders_on_startup()


def shutdown_reminder_scheduler() -> None:
    """Gracefully shutdown the scheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("APScheduler background scheduler shut down.")
        _scheduler = None
