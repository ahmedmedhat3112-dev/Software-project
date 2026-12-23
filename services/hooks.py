"""Cross-cutting behaviour attached to the EXISTING Phase 3/4 endpoints.

Instead of editing the old controllers we observe them here:
  * FR-15  write an audit entry after a successful board mutation
  * FR-18  broadcast a `board_changed` event to everybody on that board
  * FR-19  create in-app/e-mail notifications when people are assigned
  * NFR-03 security headers
  * UI     load the Phase 5 front-end script on every HTML page
"""
from flask import g, request, session

from services import audit_service, realtime_service
from services.notification_service import notify
from repositories.board_query_repository import BoardQueryRepository

SCRIPT_TAGS = (b'<script src="/static/js/vendor/socket.io.min.js"></script>'
               b'<script src="/static/js/phase5.js" defer></script>')

COLUMN_ENDPOINTS = {"board.update_column", "board.delete_column",
                    "board.update_wip_limit"}
BOARD_WRITE_ENDPOINTS = {
    "board.create_board", "board.add_column", "board.update_column",
    "board.delete_column", "board.reorder_columns", "board.update_wip_limit",
    "board.create_task", "board.assign_task",
}


def _flash_ok():
    flashes = session.get("_flashes") or []
    return not flashes or flashes[-1][0] != "error"


def _snapshot_column():
    """Remember the column before it is changed/deleted (old state + board)."""
    column_id = (request.view_args or {}).get("column_id")
    g.audit_column = BoardQueryRepository().get_column(column_id) if column_id else None


def build_event(endpoint, view_args, form, column):
    """Translate a finished request into (board_id, event, entity, id, old, new)."""
    query = BoardQueryRepository()
    board_id = view_args.get("board_id")
    if endpoint == "board.create_board":
        board_id = query.find_board_id(view_args.get("workspace_id"),
                                       form.get("board_name", "").strip())
        return board_id, "BOARD_CREATED", "board", board_id, None, {
            "name": form.get("board_name"), "visibility": form.get("visibility")}
    if column:
        board_id = column["board_id"]
    if endpoint == "board.add_column":
        return board_id, "COLUMN_ADDED", "column", None, None, {
            "name": form.get("column_name"), "color": form.get("color")}
    if endpoint == "board.update_column":
        return board_id, "COLUMN_RENAMED", "column", (column or {}).get("column_id"), \
            {"name": (column or {}).get("column_name"), "color": (column or {}).get("color")}, \
            {"name": form.get("column_name"), "color": form.get("color")}
    if endpoint == "board.delete_column":
        return board_id, "COLUMN_DELETED", "column", (column or {}).get("column_id"), \
            {"name": (column or {}).get("column_name")}, None
    if endpoint == "board.update_wip_limit":
        return board_id, "WIP_LIMIT_CHANGED", "column", (column or {}).get("column_id"), \
            {"wip_limit": (column or {}).get("wip_limit")}, \
            {"wip_limit": form.get("wip_limit") or None}
    if endpoint == "board.reorder_columns":
        return board_id, "COLUMNS_REORDERED", "board", board_id, None, {
            "column_ids": form.getlist("column_ids")}
    if endpoint == "board.create_task":
        column_id = form.get("column_id", type=int)
        task_id = query.find_latest_task_id(column_id, form.get("title", "").strip())
        return board_id, "CARD_CREATED", "task", task_id, None, {
            "title": form.get("title"), "priority": form.get("priority", "Medium"),
            "column_id": column_id, "due_date": form.get("due_date") or None}
    if endpoint == "board.assign_task":
        return board_id, "CARD_ASSIGNED", "task", view_args.get("task_id"), None, {
            "assignee_ids": form.getlist("assignee_ids")}
    return None


def _notify_assignees(view_args, form):
    task_id, board_id = view_args.get("task_id"), view_args.get("board_id")
    actor = session.get("user_id")
    actor_name = session.get("user_name", "Someone")
    task = BoardQueryRepository().get_task_context(task_id)
    label = (task or {}).get("task_code") or f"#{task_id}"
    title = (task or {}).get("title", "a task")
    for raw in form.getlist("assignee_ids"):
        try:
            user_id = int(raw)
        except ValueError:
            continue
        if user_id != actor:
            notify(user_id, "assignment",
                   f"{actor_name} assigned you to {label} \"{title}\".",
                   f"/board/{board_id}/task/{task_id}")


def register_hooks(app):

    @app.before_request
    def snapshot_state():
        if request.method == "POST" and request.endpoint in COLUMN_ENDPOINTS:
            try:
                _snapshot_column()
            except Exception:
                g.audit_column = None

    @app.after_request
    def after(response):
        endpoint = request.endpoint
        # --- FR-15 / FR-18 / FR-19 on existing mutations -------------------
        if (request.method == "POST" and endpoint in BOARD_WRITE_ENDPOINTS
                and response.status_code in (200, 302) and "user_id" in session
                and _flash_ok()):
            try:
                event = build_event(endpoint, request.view_args or {}, request.form,
                                    getattr(g, "audit_column", None))
                if event and event[0] is not None:
                    board_id, kind, entity, entity_id, old, new = event
                    audit_service.record_event(board_id, session["user_id"], kind,
                                               entity, entity_id, old, new)
                    realtime_service.broadcast_board(
                        board_id, "board_changed",
                        {"event_type": kind, "actor": session.get("user_name")},
                        origin=request.headers.get("X-Client-Id"))
                if endpoint == "board.assign_task":
                    _notify_assignees(request.view_args, request.form)
            except Exception as error:  # pragma: no cover - never break the request
                print(f"Post-request hook failed: {error}")

        # --- NFR-03 security headers --------------------------------------
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self' ws: wss:; frame-ancestors 'none'")
        if request.is_secure or request.headers.get("X-Forwarded-Proto") == "https":
            response.headers.setdefault("Strict-Transport-Security",
                                        "max-age=31536000; includeSubDomains")

        # --- load the Phase 5 front-end on every HTML page -----------------
        if (response.mimetype == "text/html" and response.status_code == 200
                and not response.direct_passthrough and "user_id" in session):
            body = response.get_data()
            if b"/static/js/phase5.js" not in body and b"</body>" in body:
                response.set_data(body.replace(b"</body>", SCRIPT_TAGS + b"</body>", 1))
        return response
