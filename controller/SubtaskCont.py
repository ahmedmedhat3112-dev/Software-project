"""FR-11: subtask checklist + progress bar data."""
from flask import Blueprint, jsonify

from repositories.subtask_repository import SubtaskRepository
from services.access_service import api_error, authorize_task, current_user_id
from services.card_service import subtask_progress
from services.controller_utils import announce, audit, json_body

subtask_bp = Blueprint("subtask", __name__)


def _progress(repo, task_id):
    items = repo.get_for_task(task_id)
    return subtask_progress(sum(1 for s in items if s.is_completed), len(items))


@subtask_bp.route("/api/task/<int:task_id>/subtasks", methods=["GET"])
def list_subtasks(task_id):
    task, _access, error = authorize_task(task_id)
    if error:
        return error
    repo = SubtaskRepository()
    return jsonify({"ok": True, "subtasks": [s.to_dict() for s in repo.get_for_task(task_id)],
                    "progress": _progress(repo, task_id)})


@subtask_bp.route("/api/task/<int:task_id>/subtasks", methods=["POST"])
def add_subtask(task_id):
    task, _access, error = authorize_task(task_id)
    if error:
        return error
    title = str(json_body().get("title", "")).strip()
    if not title or len(title) > 200:
        return api_error("Subtask title is required (max 200 characters).", 400)
    repo = SubtaskRepository()
    subtask = repo.add(task_id, title)
    audit(task["board_id"], current_user_id(), "SUBTASK_ADDED", "task", task_id,
          None, {"title": title})
    progress = _progress(repo, task_id)
    announce(task["board_id"], task_id=task_id, progress=progress)
    return jsonify({"ok": True, "subtask": subtask.to_dict(), "progress": progress}), 201


def _load(subtask_id):
    repo = SubtaskRepository()
    subtask = repo.get(subtask_id)
    if subtask is None:
        return repo, None, None, None, api_error("Subtask not found.", 404)
    task, _access, error = authorize_task(subtask.task_id)
    return repo, subtask, task, _access, error


@subtask_bp.route("/api/subtask/<int:subtask_id>/toggle", methods=["POST"])
def toggle_subtask(subtask_id):
    repo, subtask, task, _access, error = _load(subtask_id)
    if error:
        return error
    body = json_body()
    completed = bool(body["completed"]) if "completed" in body else not subtask.is_completed
    repo.set_completed(subtask_id, completed)
    audit(task["board_id"], current_user_id(), "SUBTASK_TOGGLED", "task", task["task_id"],
          {"completed": subtask.is_completed}, {"title": subtask.title, "completed": completed})
    progress = _progress(repo, task["task_id"])
    announce(task["board_id"], task_id=task["task_id"], progress=progress)
    return jsonify({"ok": True, "completed": completed, "progress": progress})


@subtask_bp.route("/api/subtask/<int:subtask_id>", methods=["DELETE"])
def delete_subtask(subtask_id):
    repo, subtask, task, _access, error = _load(subtask_id)
    if error:
        return error
    repo.delete(subtask_id)
    audit(task["board_id"], current_user_id(), "SUBTASK_DELETED", "task", task["task_id"],
          {"title": subtask.title}, None)
    progress = _progress(repo, task["task_id"])
    announce(task["board_id"], task_id=task["task_id"], progress=progress)
    return jsonify({"ok": True, "progress": progress})
