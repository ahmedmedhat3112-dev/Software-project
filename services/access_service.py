"""Authentication / authorisation helpers shared by the JSON controllers."""
from flask import jsonify, request, session

from repositories.board_query_repository import BoardQueryRepository
from services.permissions import can_write


def api_error(message, status=400, **extra):
    return jsonify(dict({"ok": False, "error": message}, **extra)), status


def current_user_id():
    return session.get("user_id")


def query_repo():
    return BoardQueryRepository()


def authorize_board(board_id, manager_only=False):
    """Returns (access_dict, None) or (None, error_response)."""
    user_id = current_user_id()
    if user_id is None:
        return None, api_error("Authentication required.", 401)
    access = query_repo().get_access(user_id, board_id)
    if access is None:
        return None, api_error("You do not have access to this board.", 403)
    # Guests are read only: every state-changing request is refused here.
    if request.method not in ("GET", "HEAD", "OPTIONS") and not can_write(access["role"]):
        return None, api_error("Guests have read-only access.", 403)
    if manager_only and not access["is_manager"]:
        return None, api_error("Only workspace managers can do this.", 403)
    return access, None


def authorize_task(task_id, manager_only=False):
    """Returns (task_context, access, None) or (None, None, error_response)."""
    if current_user_id() is None:
        return None, None, api_error("Authentication required.", 401)
    task = query_repo().get_task_context(task_id)
    if task is None:
        return None, None, api_error("Task not found.", 404)
    access, error = authorize_board(task["board_id"], manager_only)
    if error:
        return None, None, error
    return task, access, None
