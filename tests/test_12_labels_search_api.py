"""FR-16 search API and FR-17 labels."""
from datetime import datetime

import pytest

from conftest import ACCESS_MEMBER, patch_repo
from models.Phase5Models import Label
from repositories.attachment_repository import AttachmentRepository
from repositories.comment_repository import CommentRepository
from repositories.label_repository import LabelRepository
from repositories.subtask_repository import SubtaskRepository


@pytest.fixture()
def labels(monkeypatch, qrepo, audit_log, login):
    repo = patch_repo(monkeypatch, LabelRepository)
    repo.create.return_value = Label(1, 5, "Backend", "#0d6efd")
    repo.get.return_value = Label(1, 5, "Backend", "#0d6efd")
    repo.get_for_board.return_value = [Label(1, 5, "Backend", "#0d6efd")]
    repo.get_task_label_map.return_value = {11: [Label(1, 5, "Backend", "#0d6efd")]}
    patch_repo(monkeypatch, SubtaskRepository).get_for_board.return_value = {11: (1, 4)}
    patch_repo(monkeypatch, CommentRepository).counts_for_board.return_value = {11: 2}
    patch_repo(monkeypatch, AttachmentRepository).counts_for_board.return_value = {}
    qrepo.get_board_tasks.return_value = [
        {"task_id": 11, "task_code": "KBN-11", "title": "Fix login", "description": "", "priority": "High",
         "due_date": datetime(2026, 12, 6, 9), "version": 1, "created_at": datetime(2026, 12, 1),
         "column_id": 2, "column_name": "To Do"},
        {"task_id": 12, "task_code": "KBN-12", "title": "Logo", "description": "", "priority": "Low",
         "due_date": None, "version": 1, "created_at": datetime(2026, 12, 1),
         "column_id": 2, "column_name": "To Do"}]
    qrepo.get_board_assignees.return_value = {11: [{"id": 2, "name": "Zeyad"}]}
    return repo


def test_cards_api_returns_enriched_cards_and_facets(client, labels):
    data = client.get("/api/board/5/cards").json
    card = data["cards"][0]
    assert card["subtasks"] == {"done": 1, "total": 4, "percent": 25}
    assert card["labels"][0]["name"] == "Backend" and card["comment_count"] == 2
    assert data["facets"]["priorities"] == ["Low", "Medium", "High", "Critical"]
    assert data["is_manager"] is True


def test_cards_api_filters_server_side(client, labels):
    assert [c["task_code"] for c in client.get("/api/board/5/cards?q=login").json["cards"]] == ["KBN-11"]
    assert [c["task_code"] for c in client.get("/api/board/5/cards?priority=Low").json["cards"]] == ["KBN-12"]
    assert [c["task_code"] for c in client.get("/api/board/5/cards?assignee=2&label=1").json["cards"]] == ["KBN-11"]
    assert client.get("/api/board/5/cards?due_from=2026-12-07").json["cards"] == []


def test_manager_creates_label_with_lowercase_hex(client, labels, audit_log):
    r = client.post("/api/board/5/labels", json={"name": "Backend", "color": "#0D6EFD"})
    assert r.status_code == 201
    labels.create.assert_called_once_with(5, "Backend", "#0d6efd")
    assert audit_log.append.call_args[0][2] == "LABEL_CREATED"


@pytest.mark.parametrize("body", [{"name": "", "color": "#ffffff"}, {"name": "x", "color": "red"},
                                  {"name": "x", "color": "#12345"}, {"name": "n" * 51, "color": "#ffffff"}])
def test_label_validation(client, labels, body):
    assert client.post("/api/board/5/labels", json=body).status_code == 400


def test_duplicate_label_is_409(client, labels):
    labels.create.return_value = None
    assert client.post("/api/board/5/labels", json={"name": "Backend", "color": "#ffffff"}).status_code == 409


def test_members_cannot_create_or_delete_labels_but_can_list(client, labels, qrepo):
    qrepo.get_access.return_value = dict(ACCESS_MEMBER)
    assert client.post("/api/board/5/labels", json={"name": "x", "color": "#ffffff"}).status_code == 403
    assert client.delete("/api/label/1").status_code == 403
    assert client.get("/api/board/5/labels").status_code == 200


def test_delete_label_and_unknown_label(client, labels):
    assert client.delete("/api/label/1").status_code == 200
    labels.get.return_value = None
    assert client.delete("/api/label/9").status_code == 404


def test_assign_several_labels_to_a_card(client, labels):
    assert client.put("/api/task/11/labels", json={"label_ids": [1, 2, 3]}).status_code == 200
    labels.set_task_labels.assert_called_once_with(11, 5, [1, 2, 3])


@pytest.mark.parametrize("ids", ["x", [1, "a"], None])
def test_label_ids_must_be_numbers(client, labels, ids):
    assert client.put("/api/task/11/labels", json={"label_ids": ids}).status_code == 400


def test_labels_page_and_task_page_render(client, labels, monkeypatch):
    assert "Backend" in client.get("/board/5/labels").get_data(as_text=True)
    repo = patch_repo(monkeypatch, CommentRepository)
    repo.get_for_task.return_value = []
    from repositories.subtask_repository import SubtaskRepository as S
    patch_repo(monkeypatch, S).get_for_task.return_value = []
    patch_repo(monkeypatch, AttachmentRepository).get_for_task.return_value = []
    html = client.get("/board/5/task/11").get_data(as_text=True)
    assert "KBN-11" in html and "Checklist" in html and "/static/js/phase5.js" in html
    assert client.get("/board/5/task/999").status_code == 404
