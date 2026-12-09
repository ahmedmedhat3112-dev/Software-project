
from flask import Blueprint, jsonify, session

from services import notification_service

notification_bp = Blueprint("notification", __name__)


@notification_bp.route("/notifications")
def list_notifications():
    if "user_id" not in session:
        return jsonify({"unread": 0, "items": []}), 401

    return jsonify(notification_service.list_for_user(session["user_id"]))


@notification_bp.route("/notifications/read", methods=["POST"])
def mark_read():
    if "user_id" not in session:
        return jsonify({"ok": False}), 401

    notification_service.mark_all_read(session["user_id"])
    return jsonify({"ok": True})
