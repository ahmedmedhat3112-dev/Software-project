"""FR-15 / FR-20: activity stream, chain verification, reports and exports."""
import json
from datetime import datetime

import pytest

from conftest import ACCESS_MEMBER
from models.Phase5Models import ActivityEntry
from repositories.audit_repository import GENESIS_HASH
from services.audit_service import compute_hash

T = datetime(2026, 12, 5, 10, 0, 0)


def chain():
    h = compute_hash(GENESIS_HASH, 5, 1, "CARD_MOVED", "task", 11,
                     json.dumps({"column_id": 1}), json.dumps({"column_id": 3}), T)
    return [ActivityEntry(1, 5, 1, "Ahmed", "CARD_MOVED", "task", 11,
                          json.dumps({"column_id": 1}), json.dumps({"column_id": 3}),
                          T, GENESIS_HASH, h)]


@pytest.fixture()
def board(qrepo, audit_log, login):
    audit_log.list_recent.return_value = chain()
    audit_log.list_all_ascending.return_value = chain()
    qrepo.get_board_tasks.return_value = [
        {"task_id": 11, "task_code": "KBN-11", "title": "A", "description": "", "priority": "High",
         "due_date": None, "version": 1, "created_at": datetime(2026, 12, 1), "column_id": 3,
         "column_name": "Done"}]
    qrepo.get_board_assignees.return_value = {}
    return qrepo


def test_activity_json_lists_entries(client, board):
    r = client.get("/api/board/5/activity?page=1&event=CARD_MOVED")
    assert r.status_code == 200 and r.json["entries"][0]["event_type"] == "CARD_MOVED"


def test_verify_endpoint_reports_valid_and_tampered_chain(client, board, audit_log):
    assert client.get("/api/board/5/activity/verify").json["valid"] is True
    tampered = chain()
    tampered[0].new_value = "{}"
    audit_log.list_all_ascending.return_value = tampered
    r = client.get("/api/board/5/activity/verify")
    assert r.json["valid"] is False and r.json["first_broken_log_id"] == 1


def test_activity_page_renders_and_shows_integrity_banner(client, board):
    html = client.get("/board/5/activity").get_data(as_text=True)
    assert "Project activity stream" in html and "Audit chain verified" in html
    assert "Card moved" in html


def test_activity_is_for_managers_only(client, board):
    board.get_access.return_value = dict(ACCESS_MEMBER)
    assert client.get("/board/5/activity").status_code == 403
    assert client.get("/api/board/5/activity").status_code == 403


@pytest.fixture()
def reports_data(board, monkeypatch):
    from repositories.label_repository import LabelRepository
    from repositories.subtask_repository import SubtaskRepository
    from repositories.comment_repository import CommentRepository
    from repositories.attachment_repository import AttachmentRepository
    from conftest import patch_repo
    patch_repo(monkeypatch, LabelRepository).get_task_label_map.return_value = {}
    patch_repo(monkeypatch, SubtaskRepository).get_for_board.return_value = {11: (1, 2)}
    patch_repo(monkeypatch, CommentRepository).counts_for_board.return_value = {}
    patch_repo(monkeypatch, AttachmentRepository).counts_for_board.return_value = {}


def test_reports_page_renders_three_svg_charts(client, board, reports_data):
    html = client.get("/board/5/reports").get_data(as_text=True)
    assert html.count('role="img"') == 3 and "Cumulative flow" in html and "Avg cycle time" in html


def test_export_csv_and_json_download_and_audit(client, board, reports_data, audit_log):
    csv_r = client.get("/board/5/export.csv")
    assert csv_r.status_code == 200 and "attachment" in csv_r.headers["Content-Disposition"]
    assert "KBN-11" in csv_r.get_data(as_text=True)
    json_r = client.get("/board/5/export.json")
    data = json.loads(json_r.data)
    assert data["columns"][0]["column_id"] == 1 and "board" in data
    assert audit_log.append.call_args[0][2] == "EXPORT"


def test_export_is_manager_only(client, board, reports_data):
    board.get_access.return_value = dict(ACCESS_MEMBER)
    assert client.get("/board/5/export.csv").status_code == 403
    assert client.get("/board/5/reports").status_code == 403
