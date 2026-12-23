"""FR-18 (WebSockets) and FR-19 (notifications, reminders)."""
from datetime import datetime, timedelta

import pytest

from conftest import NOW
from models.Phase5Models import Notification
from services import notification_service, realtime_service
from services.reminder_service import send_due_reminders


# ------------------------------------------------------------ FR-19 API ---
def test_unread_count_and_list(client, notif_repo, login):
    notif_repo.list_for_user.return_value = [
        Notification(1, 1, "mention", "Zeyad mentioned you", "/board/5/task/11", False, NOW)]
    assert client.get("/api/notifications/unread-count").json["unread"] == 2
    data = client.get("/api/notifications").json
    assert data["notifications"][0]["message"] == "Zeyad mentioned you"


def test_mark_read_and_mark_all(client, notif_repo, login):
    notif_repo.mark_read.return_value = True
    notif_repo.mark_all_read.return_value = 4
    assert client.post("/api/notifications/5/read").status_code == 200
    notif_repo.mark_read.assert_called_with(5, 1)
    assert client.post("/api/notifications/read-all").json["updated"] == 4
    notif_repo.mark_read.return_value = False
    assert client.post("/api/notifications/6/read").status_code == 404


def test_notifications_require_login(app, notif_repo):
    c = app.test_client()
    assert c.get("/api/notifications").status_code == 401
    assert c.get("/notifications").status_code == 401


def test_notifications_page_renders(client, notif_repo, login):
    notif_repo.list_for_user.return_value = [
        Notification(1, 1, "assignment", "You were assigned", "/board/5/task/1", False, NOW)]
    html = client.get("/notifications").get_data(as_text=True)
    assert "You were assigned" in html and "Mark all as read" in html


# ----------------------------------------------------------- dispatcher ---
def test_notify_creates_record_and_skips_email_when_not_configured(notif_repo, monkeypatch):
    sent = []
    monkeypatch.setattr(notification_service.email_service, "send_email", lambda *a: sent.append(a))
    assert notification_service.notify(2, "mention", "hi", "/x", background=False) == 100
    assert sent == []


def test_notify_sends_email_when_configured_and_marks_it(notif_repo, monkeypatch, qrepo):
    monkeypatch.setenv("MAIL_SERVER", "smtp.test")
    monkeypatch.setenv("MAIL_USERNAME", "u")
    monkeypatch.setenv("MAIL_PASSWORD", "p")
    qrepo.get_user_email.return_value = {"email": "z@x.com", "full_name": "Zeyad"}
    sent = []
    monkeypatch.setattr(notification_service.email_service, "send_email",
                        lambda to, subject, body: sent.append((to, subject, body)) or True)
    notification_service.notify(2, "assignment", "You were assigned", "/board/5", background=False)
    assert sent[0][0] == "z@x.com" and "You were assigned" in sent[0][2]
    notif_repo.mark_email_sent.assert_called_once_with(100)


def test_duplicate_ref_key_is_not_delivered_twice(notif_repo):
    notif_repo.create.return_value = None
    assert notification_service.notify(2, "due_soon", "x", ref_key="k", background=False) is None


# ------------------------------------------------------------ reminders ---
def test_reminders_split_overdue_and_due_soon_and_dedupe_by_day(notif_repo):
    notif_repo.get_due_assignments.return_value = [
        {"task_id": 1, "task_code": "KBN-1", "title": "Late", "due_date": NOW - timedelta(hours=2),
         "board_id": 5, "column_name": "To Do", "user_id": 2},
        {"task_id": 2, "task_code": "KBN-2", "title": "Soon", "due_date": NOW + timedelta(hours=5),
         "board_id": 5, "column_name": "To Do", "user_id": 3}]
    assert send_due_reminders(NOW, repository=notif_repo) == 2
    first, second = [c[0] for c in notif_repo.create.call_args_list]
    assert first[1] == "overdue" and "overdue" in first[2]
    assert second[1] == "due_soon" and "24 hours" in second[2]
    keys = [c[0][4] for c in notif_repo.create.call_args_list]
    assert keys == ["overdue:1:2026-12-05", "due_soon:2:2026-12-05"]


def test_reminder_already_sent_today_is_not_counted(notif_repo):
    notif_repo.get_due_assignments.return_value = [
        {"task_id": 1, "task_code": None, "title": "T", "due_date": NOW, "board_id": 5,
         "column_name": "To Do", "user_id": 2}]
    notif_repo.create.return_value = None
    assert send_due_reminders(NOW, repository=notif_repo) == 0


# --------------------------------------------------------- FR-18 sockets ---
@pytest.fixture()
def sio(app, client, login, qrepo):
    return realtime_service.socketio.test_client(app, flask_test_client=client)


def test_anonymous_socket_is_rejected(app):
    assert not realtime_service.socketio.test_client(app).is_connected()


def test_join_board_requires_access(app, client, login, qrepo, sio):
    assert sio.emit("join_board", {"board_id": 5}, callback=True)["ok"] is True
    qrepo.get_access.return_value = None
    assert sio.emit("join_board", {"board_id": 6}, callback=True)["ok"] is False
    assert sio.emit("join_board", {"board_id": "x"}, callback=True)["ok"] is False


def test_board_broadcast_reaches_members_only(app, client, login, qrepo, sio):
    sio.emit("join_board", {"board_id": 5}, callback=True)
    sio.get_received()
    outsider = realtime_service.socketio.test_client(app, flask_test_client=client)
    realtime_service.broadcast_board(5, "card_moved", {"task_id": 11}, origin="abc")
    got = [m for m in sio.get_received() if m["name"] == "card_moved"]
    assert got and got[0]["args"][0]["task_id"] == 11 and got[0]["args"][0]["origin"] == "abc"
    assert not [m for m in outsider.get_received() if m["name"] == "card_moved"]


def test_user_receives_private_push(sio):
    sio.get_received()
    realtime_service.push_user(1, "notification", {"message": "hello"})
    assert any(m["name"] == "notification" for m in sio.get_received())


def test_presence_events_track_who_views_a_card(sio):
    sio.emit("view_task", {"task_id": 42})
    assert realtime_service.is_viewing(42, 1)
    sio.emit("leave_task", {"task_id": 42})
    assert not realtime_service.is_viewing(42, 1)


def test_moving_a_card_pushes_event_to_other_clients(app, client, login, qrepo, audit_log, sio):
    sio.emit("join_board", {"board_id": 5}, callback=True)
    sio.get_received()
    qrepo.move_task.return_value = ("ok", {"from_column_id": 2, "new_version": 4, "moved": True})
    client.patch("/api/task/11/move", json={"column_id": 3, "version": 3},
                 headers={"X-Client-Id": "tab-1"})
    event = [m for m in sio.get_received() if m["name"] == "card_moved"][0]["args"][0]
    assert event["to_column_id"] == 3 and event["version"] == 4 and event["origin"] == "tab-1"
