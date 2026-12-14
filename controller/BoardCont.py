
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from repositories.repository_factory import RepositoryFactory
from repositories.board_repository import BoardRepository
from core import permissions as perm
from models.Board import Board
from models.Task import Task

board_bp = Blueprint("board", __name__)


def _to_board(board_id):
    return redirect(url_for("board.board_details", board_id=board_id))


def _parse_date(value):
    value = (value or "").strip()

    if not value:
        return None

    return datetime.strptime(value, "%Y-%m-%d").date()


# ----------------------------------------------------------------------
# boards (FR-04)
# ----------------------------------------------------------------------

@board_bp.route("/workspace/<int:workspace_id>/boards")
def workspace_boards(workspace_id):
    if "user_id" not in session:
        return redirect("/")

    workspace_repo = RepositoryFactory.get_repository("workspace")
    board_repo = RepositoryFactory.get_repository("board")

    members = workspace_repo.get_members(workspace_id, session["user_id"])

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

    boards = board_repo.get_by_workspace(workspace_id, session["user_id"])

    role = workspace["role"]

    return render_template(
        "project/boards.html",
        workspace=workspace,
        members=members,
        boards=boards,
        role=role,
        is_owner=role == perm.OWNER,
        can_manage=perm.can_manage(role) and not workspace["is_archived"],
        templates=list(BoardRepository.BOARD_TEMPLATES.keys()),
        user_name=session["user_name"]
    )


@board_bp.route("/workspace/<int:workspace_id>/board/create", methods=["POST"])
def create_board(workspace_id):
    if "user_id" not in session:
        return redirect("/")

    back = redirect(
        url_for("board.workspace_boards", workspace_id=workspace_id)
    )

    board_name = request.form.get("board_name", "").strip()
    description = request.form.get("description", "").strip()
    visibility = request.form.get("visibility", "Public")
    template_type = request.form.get("template_type", "Standard Software Agile")

    if not board_name:
        flash("Board name is required.", "error")
        return back

    if len(board_name) > 100:
        flash("Board name cannot exceed 100 characters.", "error")
        return back

    if visibility not in ("Public", "Private"):
        flash("Invalid visibility.", "error")
        return back

    if template_type not in BoardRepository.BOARD_TEMPLATES:
        flash("Invalid board template.", "error")
        return back

    try:
        sprint_start = _parse_date(request.form.get("sprint_start_date"))
        sprint_end = _parse_date(request.form.get("sprint_end_date"))
        member_ids = [
            int(value) for value in request.form.getlist("member_ids")
        ]
    except ValueError:
        flash("Invalid date or member selection.", "error")
        return back

    if sprint_start and sprint_end and sprint_end < sprint_start:
        flash("Sprint end date cannot be before the start date.", "error")
        return back

    board = Board(
        workspace_id=workspace_id,
        board_name=board_name,
        description=description,
        visibility=visibility,
        template_type=template_type,
        sprint_start_date=sprint_start,
        sprint_end_date=sprint_end
    )

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.create(board, session["user_id"], member_ids)

    flash(message, "success" if success else "error")
    return back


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
        board["workspace_id"], session["user_id"]
    )

    assignable = [m for m in members if m["role"] in perm.ASSIGNABLE_ROLES]

    return render_template(
        "project/board.html",
        board=board,
        user_name=session["user_name"],
        is_owner=board["is_owner"],
        can_manage=board["can_manage"] and not board["archived"],
        can_edit=board["can_edit"] and not board["archived"],
        members=assignable
    )


# ----------------------------------------------------------------------
# columns (FR-05)
# ----------------------------------------------------------------------

@board_bp.route("/board/<int:board_id>/column/add", methods=["POST"])
def add_column(board_id):
    if "user_id" not in session:
        return redirect("/")

    column_name = request.form.get("column_name", "").strip()
    color = request.form.get("color", "#6c757d").strip()
    insert_before = request.form.get("insert_before", type=int)

    if not column_name:
        flash("Column name is required.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.add_column(
        board_id, session["user_id"], column_name, color, insert_before
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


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
    return _to_board(board_id)


@board_bp.route("/board/column/<int:column_id>/delete", methods=["POST"])
def delete_column(column_id):
    if "user_id" not in session:
        return redirect("/")

    board_id = request.form.get("board_id", type=int)
    move_to = request.form.get("move_to", type=int)

    if not board_id:
        return redirect(url_for("auth.dashboard"))

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.delete_column(
        column_id, session["user_id"], move_to
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


@board_bp.route("/board/<int:board_id>/columns/reorder", methods=["POST"])
def reorder_columns(board_id):
    if "user_id" not in session:
        return redirect("/")

    try:
        column_ids = [
            int(value) for value in request.form.getlist("column_ids")
        ]
    except ValueError:
        flash("Invalid column order.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")
    success, message = repo.reorder_columns(
        board_id, session["user_id"], column_ids
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


# ----------------------------------------------------------------------
# WIP limits (FR-06)
# ----------------------------------------------------------------------

@board_bp.route("/board/column/<int:column_id>/wip", methods=["POST"])
def update_wip_limit(column_id):
    if "user_id" not in session:
        return redirect("/")

    board_id = request.form.get("board_id", type=int)

    if not board_id:
        flash("Invalid board.", "error")
        return redirect(url_for("auth.dashboard"))

    try:
        wip_value = request.form.get("wip_limit", "").strip()

        if wip_value == "":
            wip_limit = None
        else:
            wip_limit = int(wip_value)

            if wip_limit <= 0:
                raise ValueError

    except ValueError:
        flash("WIP Limit must be a positive number or empty.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.update_wip_limit(
        column_id, session["user_id"], wip_limit
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


# ----------------------------------------------------------------------
# tasks (FR-07)
# ----------------------------------------------------------------------

@board_bp.route("/board/<int:board_id>/task/create", methods=["POST"])
def create_task(board_id):
    if "user_id" not in session:
        return redirect("/")

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    column_id = request.form.get("column_id", type=int)

    if not title:
        flash("Task title is required.", "error")
        return _to_board(board_id)

    if len(title) > 200:
        flash("Task title cannot exceed 200 characters.", "error")
        return _to_board(board_id)

    if not column_id:
        flash("Please select a column.", "error")
        return _to_board(board_id)

    task = Task(
        column_id=column_id,
        title=title,
        description=description,
        created_by=session["user_id"]
    )

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.create_task(task, board_id, session["user_id"])

    flash(message, "success" if success else "error")
    return _to_board(board_id)


@board_bp.route("/board/<int:board_id>/task/<int:task_id>/update",
                methods=["POST"])
def update_task(board_id, task_id):
    if "user_id" not in session:
        return redirect("/")

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()

    if not title:
        flash("Task title is required.", "error")
        return _to_board(board_id)

    if len(title) > 200:
        flash("Task title cannot exceed 200 characters.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.update_task(
        task_id, board_id, session["user_id"], title, description
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


@board_bp.route("/board/<int:board_id>/task/<int:task_id>/move",
                methods=["POST"])
def move_task(board_id, task_id):
    if "user_id" not in session:
        return redirect("/")

    column_id = request.form.get("column_id", type=int)
    override = request.form.get("override") == "1"

    if not column_id:
        flash("Please choose a column.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.move_task(
        task_id, board_id, column_id, session["user_id"], override
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)


# ----------------------------------------------------------------------
# assignment (FR-08)
# ----------------------------------------------------------------------

@board_bp.route("/board/<int:board_id>/task/<int:task_id>/assign",
                methods=["POST"])
def assign_task(board_id, task_id):
    if "user_id" not in session:
        return redirect("/")

    try:
        user_ids = [
            int(user_id) for user_id in request.form.getlist("assignee_ids")
        ]
    except ValueError:
        flash("Invalid assignee selection.", "error")
        return _to_board(board_id)

    repo = RepositoryFactory.get_repository("board")

    success, message = repo.assign_task(
        task_id, user_ids, board_id, session["user_id"]
    )

    flash(message, "success" if success else "error")
    return _to_board(board_id)
