"""FR-18: WebSocket (Socket.IO) broadcasting. All calls are best-effort."""
import os

from flask_socketio import SocketIO

socketio = SocketIO()


def init_app(app):
    origins = os.getenv("CORS_ORIGINS")  # same-origin only when unset
    socketio.init_app(app, async_mode="threading",
                      cors_allowed_origins=origins.split(",") if origins else None)
    return socketio


def board_room(board_id):
    return f"board:{board_id}"


def user_room(user_id):
    return f"user:{user_id}"


def broadcast_board(board_id, event, payload=None, origin=None):
    """Tell every client viewing the board. `origin` lets the sender ignore
    its own echo."""
    data = dict(payload or {}, board_id=board_id, origin=origin)
    try:
        socketio.emit(event, data, to=board_room(board_id))
    except Exception as error:  # pragma: no cover - defensive
        print(f"Broadcast failed: {error}")


def push_user(user_id, event, payload=None):
    try:
        socketio.emit(event, payload or {}, to=user_room(user_id))
    except Exception as error:  # pragma: no cover - defensive
        print(f"Push failed: {error}")


# --- presence: who is looking at which card (FR-13 extension 5a) -----------
import threading as _threading

_viewing = {}
_lock = _threading.Lock()


def mark_viewing(task_id, user_id):
    with _lock:
        _viewing.setdefault(task_id, set()).add(user_id)


def unmark_viewing(task_id, user_id):
    with _lock:
        _viewing.get(task_id, set()).discard(user_id)


def is_viewing(task_id, user_id):
    with _lock:
        return user_id in _viewing.get(task_id, set())
