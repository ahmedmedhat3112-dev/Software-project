"""FR-15: read-only view of the audit ledger (managers)."""
from flask import Blueprint, jsonify, render_template, request

from repositories.audit_repository import AuditRepository
from services import audit_service
from repositories.label_repository import LabelRepository
from services.access_service import authorize_board, query_repo

activity_bp = Blueprint("activity", __name__)
PAGE_SIZE = 50


@activity_bp.route("/api/board/<int:board_id>/activity")
def activity_json(board_id):
    _access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    page = max(request.args.get("page", 1, type=int), 1)
    entries = AuditRepository().list_recent(
        board_id, PAGE_SIZE, (page - 1) * PAGE_SIZE, request.args.get("event") or None)
    return jsonify({"ok": True, "page": page,
                    "entries": [e.to_dict() for e in entries]})


@activity_bp.route("/api/board/<int:board_id>/activity/verify")
def verify(board_id):
    _access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    entries = AuditRepository().list_all_ascending(board_id)
    valid, broken = audit_service.verify_chain(entries)
    return jsonify({"ok": True, "valid": valid, "entries": len(entries),
                    "first_broken_log_id": broken})


def _names(access, board_id, entries):
    """Turn stored ids into names, only when a row on this page needs them."""
    kinds = {entry.event_type for entry in entries}
    names = {}
    if "CARD_ASSIGNED" in kinds:
        names["assignee_ids"] = {str(m["user_id"]): m["full_name"] for m in
                                 query_repo().get_workspace_members(access["workspace_id"])}
    if "LABELS_CHANGED" in kinds:
        names["label_ids"] = {str(label.label_id): label.name for label in
                              LabelRepository().get_for_board(board_id)}
    return names


@activity_bp.route("/board/<int:board_id>/activity")
def activity_page(board_id):
    access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    page = max(request.args.get("page", 1, type=int), 1)
    event = request.args.get("event") or None
    repo = AuditRepository()
    entries = repo.list_recent(board_id, PAGE_SIZE, (page - 1) * PAGE_SIZE, event)
    valid, broken = audit_service.verify_chain(repo.list_all_ascending(board_id))
    names = _names(access, board_id, entries)
    changes = [audit_service.describe_change(e.event_type, e.old_value, e.new_value, names)
               for e in entries]
    return render_template("project/activity.html", board=access, entries=entries,
                           changes=changes,
                           labels=audit_service.EVENT_LABELS, page=page,
                           has_next=len(entries) == PAGE_SIZE, event=event,
                           chain_valid=valid, broken_id=broken)
