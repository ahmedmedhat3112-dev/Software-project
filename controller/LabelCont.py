"""FR-17: reusable colour-coded labels, several per card."""
import re

from flask import Blueprint, jsonify, render_template

from repositories.label_repository import LabelRepository
from services.access_service import (api_error, authorize_board, authorize_task,
                                     current_user_id)
from services.controller_utils import announce, audit, json_body

label_bp = Blueprint("label", __name__)
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@label_bp.route("/api/board/<int:board_id>/labels")
def list_labels(board_id):
    _access, error = authorize_board(board_id)
    if error:
        return error
    return jsonify({"ok": True, "labels": [l.to_dict() for l in
                                           LabelRepository().get_for_board(board_id)]})


@label_bp.route("/api/board/<int:board_id>/labels", methods=["POST"])
def create_label(board_id):
    _access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    data = json_body()
    name, color = str(data.get("name", "")).strip(), str(data.get("color", "")).strip()
    if not name or len(name) > 50:
        return api_error("Label name is required (max 50 characters).", 400)
    if not HEX_RE.match(color):
        return api_error("Color must be a HEX value like #1abc9c.", 400)
    label = LabelRepository().create(board_id, name, color.lower())
    if label is None:
        return api_error("A label with this name already exists.", 409)
    audit(board_id, current_user_id(), "LABEL_CREATED", "label", label.label_id, None,
          {"name": name, "color": color})
    announce(board_id, "board_changed", event_type="LABEL_CREATED")
    return jsonify({"ok": True, "label": label.to_dict()}), 201


@label_bp.route("/api/label/<int:label_id>", methods=["DELETE"])
def delete_label(label_id):
    repo = LabelRepository()
    label = repo.get(label_id)
    if label is None:
        return api_error("Label not found.", 404)
    _access, error = authorize_board(label.board_id, manager_only=True)
    if error:
        return error
    repo.delete(label_id)
    audit(label.board_id, current_user_id(), "LABEL_DELETED", "label", label_id,
          {"name": label.name}, None)
    announce(label.board_id, "board_changed", event_type="LABEL_DELETED")
    return jsonify({"ok": True})


@label_bp.route("/api/task/<int:task_id>/labels", methods=["PUT", "POST"])
def set_task_labels(task_id):
    task, _access, error = authorize_task(task_id)
    if error:
        return error
    ids = json_body().get("label_ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        return api_error("label_ids must be a list of numbers.", 400)
    LabelRepository().set_task_labels(task_id, task["board_id"], ids)
    audit(task["board_id"], current_user_id(), "LABELS_CHANGED", "task", task_id,
          None, {"label_ids": ids})
    announce(task["board_id"], task_id=task_id)
    return jsonify({"ok": True})


@label_bp.route("/board/<int:board_id>/labels")
def labels_page(board_id):
    access, error = authorize_board(board_id)
    if error:
        return error
    return render_template("project/labels.html", board=access,
                           labels=LabelRepository().get_for_board(board_id))
