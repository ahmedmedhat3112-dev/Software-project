"""Card detail page: subtasks, attachments, comments, labels in one view."""
from flask import Blueprint, abort, render_template, session

from controller.AttachmentCont import signed_url
from controller.CommentCont import serialise_thread
from repositories.attachment_repository import AttachmentRepository
from repositories.comment_repository import CommentRepository
from repositories.label_repository import LabelRepository
from repositories.subtask_repository import SubtaskRepository
from services.access_service import authorize_board, query_repo
from services.card_service import subtask_progress
from services.permissions import can_write
from services.text_service import render_markdown

task_page_bp = Blueprint("task_page", __name__)


@task_page_bp.route("/board/<int:board_id>/task/<int:task_id>")
def task_detail(board_id, task_id):
    access, error = authorize_board(board_id)
    if error:
        return error
    task = next((t for t in query_repo().get_board_tasks(board_id)
                 if t["task_id"] == task_id), None)
    if task is None:
        abort(404)
    subtasks = SubtaskRepository().get_for_task(task_id)
    attachments = AttachmentRepository().get_for_task(task_id)
    label_repo = LabelRepository()
    selected = {l.label_id for l in label_repo.get_task_label_map(board_id).get(task_id, [])}
    return render_template(
        "project/task_detail.html", board=access, task=task,
        can_write=can_write(access["role"]),
        description_html=render_markdown(task["description"]),
        subtasks=subtasks,
        progress=subtask_progress(sum(1 for s in subtasks if s.is_completed), len(subtasks)),
        attachments=[(a, signed_url(a.attachment_id, session["user_id"])) for a in attachments],
        comments=serialise_thread(CommentRepository().get_for_task(task_id)),
        labels=label_repo.get_for_board(board_id), selected_labels=selected)
