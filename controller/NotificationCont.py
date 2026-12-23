"""FR-19: notification bell + list (read / unread)."""
from flask import Blueprint, jsonify, render_template

from repositories.notification_repository import NotificationRepository
from services.access_service import api_error, current_user_id

notification_bp = Blueprint("notification", __name__)


def _guard():
    return None if current_user_id() is not None else api_error("Authentication required.", 401)


@notification_bp.route("/api/notifications")
def list_notifications():
    if (denied := _guard()):
        return denied
    repo, uid = NotificationRepository(), current_user_id()
    return jsonify({"ok": True, "unread": repo.unread_count(uid),
                    "notifications": [n.to_dict() for n in repo.list_for_user(uid)]})


@notification_bp.route("/api/notifications/unread-count")
def unread_count():
    if (denied := _guard()):
        return denied
    return jsonify({"ok": True, "unread": NotificationRepository().unread_count(current_user_id())})


@notification_bp.route("/api/notifications/<int:notification_id>/read", methods=["POST"])
def mark_read(notification_id):
    if (denied := _guard()):
        return denied
    if not NotificationRepository().mark_read(notification_id, current_user_id()):
        return api_error("Notification not found.", 404)
    return jsonify({"ok": True})


@notification_bp.route("/api/notifications/read-all", methods=["POST"])
def mark_all_read():
    if (denied := _guard()):
        return denied
    return jsonify({"ok": True, "updated": NotificationRepository().mark_all_read(current_user_id())})


@notification_bp.route("/notifications")
def notifications_page():
    if (denied := _guard()):
        return denied
    repo, uid = NotificationRepository(), current_user_id()
    return render_template("project/notifications.html",
                           notifications=repo.list_for_user(uid), unread=repo.unread_count(uid))
