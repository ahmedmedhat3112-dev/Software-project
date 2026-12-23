"""FR-09 / FR-19: due-soon and overdue reminders (once per task per day)."""
import threading
from datetime import datetime, timedelta, timezone

from repositories.notification_repository import NotificationRepository
from services.notification_service import notify


def send_due_reminders(now=None, repository=None):
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    repository = repository or NotificationRepository()
    sent = 0
    for row in repository.get_due_assignments(now + timedelta(hours=24)):
        kind = "overdue" if row["due_date"] < now else "due_soon"
        label = row["task_code"] or f"#{row['task_id']}"
        text = (f"{label} \"{row['title']}\" is overdue." if kind == "overdue"
                else f"{label} \"{row['title']}\" is due within 24 hours.")
        key = f"{kind}:{row['task_id']}:{now:%Y-%m-%d}"
        link = f"/board/{row['board_id']}/task/{row['task_id']}"
        if notify(row["user_id"], kind, text, link, ref_key=key) is not None:
            sent += 1
    return sent


def start_scheduler(interval_minutes):
    """Daemon thread that runs the reminder job every N minutes."""
    stop = threading.Event()

    def loop():
        while not stop.wait(interval_minutes * 60):
            try:
                send_due_reminders()
            except Exception as error:  # pragma: no cover - defensive
                print(f"Reminder job failed: {error}")

    threading.Thread(target=loop, daemon=True, name="reminders").start()
    return stop
