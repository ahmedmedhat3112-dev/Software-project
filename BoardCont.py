
from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from repositories.repository_factory import RepositoryFactory
from models.Board import Board


board_bp = Blueprint("board", __name__)


@board_bp.route("/workspace/<int:workspace_id>/boards")
def workspace_boards(workspace_id):
    if "user_id" not in session:
        return redirect("/")

    workspace_repo = RepositoryFactory.get_repository("workspace")
    board_repo = RepositoryFactory.get_repository("board")

    members = workspace_repo.get_members(
        workspace_id,
        session["user_id"]
    )

    if not members:
        flash("You do not have access to this Workspace.", "error")
        return redirect(url_for("auth.dashboard"))

    workspaces = workspace_repo.get_by_user(session["user_id"])
    workspace = next(
        (w for w in workspaces if w["workspace_id"] == workspace_id),
        None
    )

    if workspace is None:
        return redirect(url_for("auth.dashboard"))

    boards = board_repo.get_by_workspace(
        workspace_id,
        session["user_id"]
    )

    is_owner = any(
        member["user_id"] == session["user_id"]
        and member["role"] == "Owner"
        for member in members
    )

    return render_template(
        "project/boards.html",
        workspace=workspace,
        members=members,
        boards=boards,
        is_owner=is_owner,
        user_name=session["user_name"]
    )


@board_bp.route("/workspace/<int:workspace_id>/board/create", methods=["POST"])
def create_board(workspace_id):
    if "user_id" not in session:
        return redirect("/")

    board_name = request.form.get("board_name", "").strip()
    description = request.form.get("description", "").strip()
    visibility = request.form.get("visibility", "Public")
    template_type = request.form.get(
        "template_type",
        "Standard Software Agile"
    )

    if not board_name:
        flash("Board name is required.", "error")
        return redirect(
            url_for("board.workspace_boards", workspace_id=workspace_id)
        )

    if visibility not in ("Public", "Private"):
        flash("Invalid visibility.", "error")
        return redirect(
            url_for("board.workspace_boards", workspace_id=workspace_id)
        )

    if template_type != "Standard Software Agile":
        flash("Invalid board template.", "error")
        return redirect(
            url_for("board.workspace_boards", workspace_id=workspace_id)
        )

    board = Board(
        workspace_id=workspace_id,
        board_name=board_name,
        description=description,
        visibility=visibility,
        template_type=template_type
    )

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.create(board, session["user_id"])

    flash(message, "success" if success else "error")

    return redirect(
        url_for("board.workspace_boards", workspace_id=workspace_id)
    )



@board_bp.route("/board/<int:board_id>")
def board_details(board_id):
    if "user_id" not in session:
        return redirect("/")

    repo = RepositoryFactory.get_repository("board")
    workspace_repo = RepositoryFactory.get_repository("workspace")

    board = repo.get_by_id(board_id, session["user_id"])

    if board is None:
        flash("Board not found or access denied.", "error")
        return redirect(url_for("auth.dashboard"))

    members = workspace_repo.get_members(
        board["workspace_id"],
        session["user_id"]
    )

    is_owner = any(
        member["user_id"] == session["user_id"]
        and member["role"] == "Owner"
        for member in members
    )

    return render_template(
        "project/board.html",
        board=board,
        user_name=session["user_name"],
        is_owner=is_owner
    )


@board_bp.route("/board/<int:board_id>/column/add", methods=["POST"])
def add_column(board_id):
    if "user_id" not in session:
        return redirect("/")

    column_name = request.form.get("column_name", "").strip()
    color = request.form.get("color", "#6c757d").strip()

    if not column_name:
        flash("Column name is required.", "error")
        return redirect(url_for("board.board_details", board_id=board_id))

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.add_column(
        board_id, session["user_id"], column_name, color
    )

    flash(message, "success" if success else "error")
    return redirect(url_for("board.board_details", board_id=board_id))


@board_bp.route("/board/column/<int:column_id>/update", methods=["POST"])
def update_column(column_id):
    if "user_id" not in session:
        return redirect("/")

    column_name = request.form.get("column_name", "").strip()
    color = request.form.get("color", "#6c757d").strip()
    board_id = request.form.get("board_id", type=int)

    if not board_id or not column_name:
        flash("Invalid column data.", "error")
        return redirect(url_for("auth.dashboard"))

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.update_column(
        column_id, session["user_id"], column_name, color
    )

    flash(message, "success" if success else "error")
    return redirect(url_for("board.board_details", board_id=board_id))


@board_bp.route("/board/column/<int:column_id>/delete", methods=["POST"])
def delete_column(column_id):
    if "user_id" not in session:
        return redirect("/")

    board_id = request.form.get("board_id", type=int)

    if not board_id:
        return redirect(url_for("auth.dashboard"))

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.delete_column(
        column_id, session["user_id"]
    )

    flash(message, "success" if success else "error")
    return redirect(url_for("board.board_details", board_id=board_id))


@board_bp.route("/board/<int:board_id>/columns/reorder", methods=["POST"])
def reorder_columns(board_id):
    if "user_id" not in session:
        return redirect("/")

    try:
        column_ids = [
            int(value)
            for value in request.form.getlist("column_ids")
        ]
    except ValueError:
        flash("Invalid column order.", "error")
        return redirect(url_for("board.board_details", board_id=board_id))

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.reorder_columns(
        board_id, session["user_id"], column_ids
    )

    flash(message, "success" if success else "error")
    return redirect(url_for("board.board_details", board_id=board_id))
@board_bp.route("/board/column/<int:column_id>/wip", methods=["POST"])
def update_wip_limit(column_id):
    if "user_id" not in session:
        return redirect("/")

    board_id = request.form.get("board_id")

    if not board_id:
        flash("Invalid board.", "error")
        return redirect(url_for("auth.dashboard"))

    try:
        board_id = int(board_id)

        wip_value = request.form.get("wip_limit", "").strip()

        if wip_value == "":
            wip_limit = None
        else:
            wip_limit = int(wip_value)

            if wip_limit <= 0:
                raise ValueError

    except ValueError:
        flash("WIP Limit must be a positive number or empty.", "error")
        return redirect(url_for("board.board_details", board_id=board_id))

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.update_wip_limit(
        column_id,
        session["user_id"],
        wip_limit
    )

    flash(message, "success" if success else "error")

    return redirect(url_for("board.board_details", board_id=board_id))