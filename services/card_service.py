"""Builds the enriched card list used by the board JS, filters and exports."""
from repositories.attachment_repository import AttachmentRepository
from repositories.board_query_repository import BoardQueryRepository
from repositories.comment_repository import CommentRepository
from repositories.label_repository import LabelRepository
from repositories.subtask_repository import SubtaskRepository


def subtask_progress(done, total):
    return {"done": done, "total": total,
            "percent": round(done * 100 / total) if total else None}


def build_cards(board_id):
    query = BoardQueryRepository()
    tasks = query.get_board_tasks(board_id)
    assignees = query.get_board_assignees(board_id)
    labels = LabelRepository().get_task_label_map(board_id)
    subtasks = SubtaskRepository().get_for_board(board_id)
    comments = CommentRepository().counts_for_board(board_id)
    attachments = AttachmentRepository().counts_for_board(board_id)
    cards = []
    for task in tasks:
        tid = task["task_id"]
        done, total = subtasks.get(tid, (0, 0))
        cards.append(dict(
            task,
            assignees=assignees.get(tid, []),
            labels=[{"id": l.label_id, "name": l.name, "color": l.color}
                    for l in labels.get(tid, [])],
            subtasks=subtask_progress(done, total),
            comment_count=comments.get(tid, 0),
            attachment_count=attachments.get(tid, 0),
        ))
    return cards


def to_json(card):
    out = dict(card)
    for key in ("due_date", "created_at"):
        if out.get(key) is not None:
            out[key] = out[key].isoformat()
    return out
