import os
import threading
 
from repositories.board_query_repository import BoardQueryRepository
from repositories.notification_repository import NotificationRepository
from services import email_service, realtime_service


def email_enabled():
    return bool(os.getenv("MAIL_SERVER") and os.getenv("MAIL_USERNAME")
                and os.getenv("MAIL_PASSWORD"))


def _send_email(notification_id, user_id, subject, message, link_url):
    try:
        user = BoardQueryRepository().get_user_email(user_id)
        if not user:
            return False
        base = os.getenv("APP_BASE_URL", "").rstrip("/")
        body = f"Hello {user['full_name']},\n\n{message}\n"
        if link_url:
            body += f"\nOpen: {base}{link_url}\n"
        body += "\n- TaskHarbor"
        if email_service.send_email(user["email"], subject, body):
            NotificationRepository().mark_email_sent(notification_id)
            return True
    except Exception as error:
        print(f"Notification email failed: {error}")
    return False


def notify(user_id, type_, message, link_url=None, email=True, ref_key=None,
           background=True):
    notification_id = NotificationRepository().create(
        user_id, type_, message, link_url, ref_key)
    if notification_id is None:
        return None
    realtime_service.push_user(user_id, "notification", {
        "id": notification_id, "type": type_, "message": message, "link": link_url})
    if email and email_enabled():
        args = (notification_id, user_id, f"TaskHarbor: {message[:60]}", message, link_url)
        if background:
            threading.Thread(target=_send_email, args=args, daemon=True).start()
        else:
            _send_email(*args)
    return notification_id