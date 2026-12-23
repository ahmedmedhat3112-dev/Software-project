"""FR-18: Socket.IO event handlers (rooms per board / per user)."""
from flask import session
from flask_socketio import emit, join_room, leave_room

from services import realtime_service
from services.access_service import query_repo
from services.realtime_service import board_room, socketio, user_room


@socketio.on("connect")
def on_connect():
    user_id = session.get("user_id")
    if user_id is None:
        return False  # reject anonymous sockets
    join_room(user_room(user_id))
    return True


@socketio.on("join_board")
def on_join_board(data):
    user_id, board_id = session.get("user_id"), (data or {}).get("board_id")
    if user_id is None or not isinstance(board_id, int):
        return {"ok": False}
    if query_repo().get_access(user_id, board_id) is None:
        return {"ok": False}
    join_room(board_room(board_id))
    emit("joined", {"board_id": board_id})
    return {"ok": True}


@socketio.on("leave_board")
def on_leave_board(data):
    board_id = (data or {}).get("board_id")
    if isinstance(board_id, int):
        leave_room(board_room(board_id))


@socketio.on("view_task")
def on_view_task(data):
    task_id = (data or {}).get("task_id")
    if session.get("user_id") and isinstance(task_id, int):
        realtime_service.mark_viewing(task_id, session["user_id"])


@socketio.on("leave_task")
def on_leave_task(data):
    task_id = (data or {}).get("task_id")
    if session.get("user_id") and isinstance(task_id, int):
        realtime_service.unmark_viewing(task_id, session["user_id"])
