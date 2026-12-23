"""FR-14: drag-and-drop move with optimistic locking + WIP check (atomic)."""
from flask import Blueprint, jsonify

from services.access_service import api_error, authorize_task, current_user_id, query_repo
from services.controller_utils import announce, audit, json_body

move_bp = Blueprint("move", __name__)


@move_bp.route("/api/task/<int:task_id>/move", methods=["PATCH", "POST"])
def move_task(task_id):
    task, access, error = authorize_task(task_id)
    if error:
        return error
    data = json_body()
    try:
        to_column = int(data.get("column_id"))
        version = int(data.get("version"))
    except (TypeError, ValueError):
        return api_error("column_id and version are required numbers.", 400)

    override = bool(data.get("override")) and access["is_manager"]
    repo = query_repo()
    status, result = repo.move_task(task_id, to_column, version, override)

    if status == "not_found":
        return api_error("Task not found.", 404)
    if status == "bad_column":
        return api_error("That column does not belong to this board.", 400)
    if status == "conflict":
        return api_error("Someone else changed this card. Board reloaded.", 409,
                         code="conflict", **result)
    if status == "wip_full":
        return api_error(f"WIP limit exceeded: {result['count']}/{result['limit']} tasks",
                         409, code="wip_full", can_override=access["is_manager"], **result)

    if result["moved"]:
        from_id = result["from_column_id"]
        from_name = task["column_name"] if from_id == task["column_id"] else \
            (repo.get_column(from_id) or {}).get("column_name")
        to_name = (repo.get_column(to_column) or {}).get("column_name")
        audit(task["board_id"], current_user_id(), "CARD_MOVED", "task", task_id,
              {"column_id": from_id, "column_name": from_name},
              {"column_id": to_column, "column_name": to_name, "override": override})
        announce(task["board_id"], "card_moved", task_id=task_id,
                 from_column_id=from_id, to_column_id=to_column,
                 version=result["new_version"])
    return jsonify({"ok": True, "version": result["new_version"],
                    "moved": result["moved"]})
