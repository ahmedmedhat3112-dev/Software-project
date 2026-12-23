"""FR-11: subtask checklist API."""
from unittest.mock import MagicMock

import pytest

from conftest import ACCESS_MEMBER
from models.Phase5Models import Subtask
from repositories.subtask_repository import SubtaskRepository
from conftest import patch_repo


@pytest.fixture()
def subs(monkeypatch, qrepo, audit_log, login):
    repo = patch_repo(monkeypatch, SubtaskRepository)
    items = [Subtask(1, 11, "a", True, 1), Subtask(2, 11, "b", False, 2)]
    repo.get_for_task.return_value = items
    repo.get.return_value = items[1]
    repo.add.return_value = Subtask(3, 11, "new", False, 3)
    return repo


def test_add_subtask_returns_201_and_progress(client, subs):
    r = client.post("/api/task/11/subtasks", json={"title": "new"})
    assert r.status_code == 201
    assert r.json["subtask"]["title"] == "new"
    assert r.json["progress"] == {"done": 1, "total": 2, "percent": 50}
    subs.add.assert_called_once_with(11, "new")


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_invalid_titles_are_rejected(client, subs, title):
    assert client.post("/api/task/11/subtasks", json={"title": title}).status_code == 400
    subs.add.assert_not_called()


def test_toggle_sets_requested_state_and_audits(client, subs, audit_log):
    r = client.post("/api/subtask/2/toggle", json={"completed": True})
    assert r.status_code == 200 and r.json["completed"] is True
    subs.set_completed.assert_called_once_with(2, True)
    assert audit_log.append.call_args[0][2] == "SUBTASK_TOGGLED"


def test_toggle_without_body_flips_current_state(client, subs):
    client.post("/api/subtask/2/toggle")
    subs.set_completed.assert_called_once_with(2, True)


def test_delete_subtask(client, subs):
    assert client.delete("/api/subtask/2").status_code == 200
    subs.delete.assert_called_once_with(2)


def test_unknown_subtask_is_404(client, subs):
    subs.get.return_value = None
    assert client.post("/api/subtask/99/toggle").status_code == 404


def test_progress_is_none_percent_without_subtasks(client, subs):
    subs.get_for_task.return_value = []
    assert client.get("/api/task/11/subtasks").json["progress"]["percent"] is None


def test_anonymous_users_get_401(app, subs):
    assert app.test_client().post("/api/task/11/subtasks", json={"title": "x"}).status_code == 401


def test_non_members_get_403(client, subs, qrepo):
    qrepo.get_access.return_value = None
    assert client.post("/api/task/11/subtasks", json={"title": "x"}).status_code == 403


def test_regular_members_may_add_subtasks(client, subs, qrepo):
    qrepo.get_access.return_value = dict(ACCESS_MEMBER)
    assert client.post("/api/task/11/subtasks", json={"title": "x"}).status_code == 201
