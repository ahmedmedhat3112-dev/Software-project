"""Edit and delete a task card (optimistic locking, audited, broadcast)."""
from datetime import datetime

from flask import Blueprint, jsonify

from controller.AttachmentCont import get_storage
from repositories.attachment_repository import AttachmentRepository
from services.access_service import (api_error, authorize_task, current_user_id,
                                     query_repo)
from services.controller_utils import announce, audit, json_body

task_bp = Blueprint("task", __name__)
PRIORITIES = ("Low", "Medium", "High", "Critical")
CONFLICT = "Someone else changed this card. Reload and try again."


def _version(data):
    value = data.get("version")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _snapshot(task):
    due = task["due_date"]
    return dict(task, due_date=due.strftime("%Y-%m-%dT%H:%M") if due else None)


@task_bp.route("/api/task/<int:task_id>", methods=["PATCH"])
def edit_task(task_id):
    task, _access, error = authorize_task(task_id)
    if error:
        return error
    data = json_body()
    version = _version(data)
    title = str(data.get("title", "")).strip()
    description = str(data.get("description") or "").strip()
    priority = data.get("priority")
    due_raw = str(data.get("due_date") or "").strip()

    if version is None:
        return api_error("version is a required number.", 400)
    if not title or len(title) > 200:
        return api_error("Task title is required (max 200 characters).", 400)
    if priority not in PRIORITIES:
        return api_error("Invalid priority level.", 400)
    try:
        due_date = datetime.strptime(due_raw, "%Y-%m-%dT%H:%M") if due_raw else None
    except ValueError:
        return api_error("Invalid due date.", 400)

    repo = query_repo()
    before = repo.get_task(task_id)
    if before is None:
        return api_error("Task not found.", 404)
    if not repo.update_task(task_id, title, description, priority, due_date, version):
        return api_error(CONFLICT, 409, code="conflict")

    after = {"title": title, "description": description, "priority": priority,
             "due_date": due_date}
    audit(task["board_id"], current_user_id(), "CARD_UPDATED", "task", task_id,
          _snapshot(before), _snapshot(after))
    if before["priority"] != priority:
        audit(task["board_id"], current_user_id(), "PRIORITY_CHANGED", "task", task_id,
              {"priority": before["priority"]}, {"priority": priority})
    announce(task["board_id"], "board_changed", event_type="CARD_UPDATED")
    return jsonify({"ok": True, "version": version + 1})


@task_bp.route("/api/task/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    # FR-03: deleting a card needs a Workspace Admin or Project Manager
    task, _access, error = authorize_task(task_id, manager_only=True)
    if error:
        return error
    version = _version(json_body())
    if version is None:
        return api_error("version is a required number.", 400)

    # read the file names first: the rows disappear with the task
    files = [a.stored_name for a in AttachmentRepository().get_for_task(task_id)]
    if not query_repo().delete_task(task_id, version):
        return api_error(CONFLICT, 409, code="conflict")
    for stored_name in files:
        try:
            get_storage().delete(stored_name)
        except (OSError, ValueError) as error_:
            print(f"Could not delete attachment file: {error_}")

    audit(task["board_id"], current_user_id(), "CARD_DELETED", "task", task_id,
          {"task_code": task["task_code"], "title": task["title"]}, None)
    announce(task["board_id"], "board_changed", event_type="CARD_DELETED")
    return jsonify({"ok": True, "board_id": task["board_id"]})
