"""FR-16: card feed + server-side filtering (the browser filters the same data)."""
from flask import Blueprint, jsonify, request

from repositories.label_repository import LabelRepository
from services.access_service import authorize_board, query_repo
from services.card_service import build_cards, to_json
from services.filter_service import filter_cards
from services.permissions import can_write

search_bp = Blueprint("search", __name__)


def _ints(name):
    out = []
    for raw in request.args.getlist(name):
        out += [int(x) for x in raw.split(",") if x.strip().isdigit()]
    return out


@search_bp.route("/api/board/<int:board_id>/cards")
def cards(board_id):
    access, error = authorize_board(board_id)
    if error:
        return error
    result = filter_cards(
        build_cards(board_id),
        query=request.args.get("q", ""),
        priorities=[p for raw in request.args.getlist("priority") for p in raw.split(",") if p],
        assignee_ids=_ints("assignee"), label_ids=_ints("label"),
        due_from=request.args.get("due_from"), due_to=request.args.get("due_to"))
    members = query_repo().get_workspace_members(access["workspace_id"])
    return jsonify({
        "ok": True, "is_manager": access["is_manager"],
        "can_write": can_write(access["role"]),
        "cards": [to_json(c) for c in result],
        "facets": {
            "labels": [l.to_dict() for l in LabelRepository().get_for_board(board_id)],
            "members": [{"id": m["user_id"], "name": m["full_name"]} for m in members],
            "priorities": ["Low", "Medium", "High", "Critical"]},
    })
