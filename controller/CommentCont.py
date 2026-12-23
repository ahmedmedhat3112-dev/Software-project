"""FR-13: threaded Markdown comments with @mentions."""
from flask import Blueprint, jsonify, request

from repositories.comment_repository import CommentRepository
from services import realtime_service
from services.access_service import (api_error, authorize_board, authorize_task,
                                     current_user_id, query_repo)
from services.controller_utils import announce, audit, json_body
from services.notification_service import notify
from services.text_service import (build_thread, extract_mentions, render_markdown,
                                   resolve_mentions)
from flask import session

comment_bp = Blueprint("comment", __name__)
MAX_COMMENT = 4000


def serialise_thread(comments):
    flat = [dict(c.to_dict(), html=str(render_markdown(c.body))) for c in comments]
    return build_thread(flat)


def dispatch_mentions(task, access, comment_id, body, author_id, author_name):
    """Notify mentioned members; returns warnings for the commenter."""
    members = query_repo().get_workspace_members(access["workspace_id"])
    matched, unresolved = resolve_mentions(extract_mentions(body), members)
    warnings = [f"No member matches @{h}." for h in unresolved]
    label = task.get("task_code") or f"#{task['task_id']}"
    for member in matched:
        user_id = member["user_id"]
        if user_id == author_id:
            continue
        if access["visibility"] != "Public" and user_id != access["created_by"]:
            warnings.append(f"{member['full_name']} has no access to this board, "
                            "so they were not notified.")
            continue
        notify(user_id, "mention", f"{author_name} mentioned you on {label}.",
               f"/board/{task['board_id']}/task/{task['task_id']}#comment-{comment_id}",
               email=not realtime_service.is_viewing(task["task_id"], user_id))
    return warnings


@comment_bp.route("/api/task/<int:task_id>/comments", methods=["GET"])
def list_comments(task_id):
    _task, _access, error = authorize_task(task_id)
    if error:
        return error
    return jsonify({"ok": True,
                    "comments": serialise_thread(CommentRepository().get_for_task(task_id))})


@comment_bp.route("/api/task/<int:task_id>/comments", methods=["POST"])
def add_comment(task_id):
    task, access, error = authorize_task(task_id)
    if error:
        return error
    data = json_body()
    body = str(data.get("body", "")).strip()
    if not body or len(body) > MAX_COMMENT:
        return api_error(f"Comment is required (max {MAX_COMMENT} characters).", 400)
    parent_id = data.get("parent_id")
    try:
        parent_id = int(parent_id) if parent_id is not None else None
    except (TypeError, ValueError):
        return api_error("Invalid parent comment.", 400)
    author_id = current_user_id()
    comment_id = CommentRepository().add(task_id, author_id, body, parent_id)
    if comment_id is None:
        return api_error("The comment you replied to does not exist.", 404)
    warnings = dispatch_mentions(task, access, comment_id, body, author_id,
                                 session.get("user_name", "Someone"))
    audit(task["board_id"], author_id, "COMMENT_ADDED", "task", task_id, None,
          {"comment_id": comment_id})
    announce(task["board_id"], task_id=task_id)
    return jsonify({"ok": True, "comment_id": comment_id, "warnings": warnings}), 201


@comment_bp.route("/api/board/<int:board_id>/members")
def board_members(board_id):
    """Typeahead source for the @ trigger."""
    access, error = authorize_board(board_id)
    if error:
        return error
    q = request.args.get("q", "").strip().lower()
    members = query_repo().get_workspace_members(access["workspace_id"])
    out = []
    for m in members:
        if access["visibility"] != "Public" and m["user_id"] != access["created_by"]:
            continue
        if q and q not in m["full_name"].lower() and q not in m["email"].lower():
            continue
        out.append({"id": m["user_id"], "name": m["full_name"],
                    "handle": m["email"].split("@")[0]})
    return jsonify({"ok": True, "members": out[:10]})
