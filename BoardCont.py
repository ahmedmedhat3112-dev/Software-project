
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

    board = repo.get_by_id(board_id, session["user_id"])

    if board is None:
        flash("Board not found or access denied.", "error")
        return redirect(url_for("auth.dashboard"))

    return render_template(
        "project/board.html",
        board=board,
        user_name=session["user_name"]
    )
