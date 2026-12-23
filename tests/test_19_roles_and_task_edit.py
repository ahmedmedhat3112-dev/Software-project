"""FR-03 four-role model, and editing / deleting a task card."""
from pathlib import Path

import pytest

from conftest import ACCESS_MANAGER, NOW
from repositories.attachment_repository import AttachmentRepository
from repositories.board_query_repository import BoardQueryRepository
from repositories.workspace_repository import WorkspaceRepository
from services import permissions

EDIT = {"version": 3, "title": "New title", "description": "d", "priority": "Low",
        "due_date": "2026-12-30T10:00"}


def as_role(qrepo, role):
    qrepo.get_access.return_value = dict(ACCESS_MANAGER, role=role,
                                         is_manager=permissions.is_manager(role))


@pytest.fixture()
def cards(qrepo, audit_log, monkeypatch):
    from conftest import patch_repo
    files = patch_repo(monkeypatch, AttachmentRepository)
    files.get_for_task.return_value = []
    qrepo.get_task.return_value = {"title": "Fix bug", "description": "", "priority": "High",
                                   "due_date": NOW}
    qrepo.update_task.return_value = True
    qrepo.delete_task.return_value = True
    return qrepo


def events(audit_log):
    return [c.args[2] for c in audit_log.append.call_args_list]


@pytest.mark.parametrize("role,manage,write", [
    ("Owner", True, True), ("Admin", True, True), ("Manager", True, True),
    ("Contributor", False, True), ("Member", False, True), ("Guest", False, False)])
def test_permission_matrix(role, manage, write):
    assert permissions.is_manager(role) is manage
    assert permissions.can_write(role) is write


@pytest.mark.parametrize("method,path,body", [
    ("patch", "/api/task/11", EDIT),
    ("delete", "/api/task/11", {"version": 3}),
    ("patch", "/api/task/11/move", {"column_id": 3, "version": 3}),
    ("post", "/api/task/11/comments", {"body": "hi"}),
    ("post", "/api/task/11/subtasks", {"title": "x"}),
    ("put", "/api/task/11/labels", {"label_ids": []}),
])
def test_guest_cannot_change_anything(client, login, cards, method, path, body):
    as_role(cards, "Guest")
    assert getattr(client, method)(path, json=body).status_code == 403
    cards.update_task.assert_not_called()
    cards.delete_task.assert_not_called()
    cards.move_task.assert_not_called()


def test_contributor_edits_and_priority_change_is_audited(client, login, cards, audit_log):
    as_role(cards, "Contributor")
    r = client.patch("/api/task/11", json=EDIT)
    assert r.status_code == 200 and r.get_json()["version"] == 4
    assert events(audit_log) == ["CARD_UPDATED", "PRIORITY_CHANGED"]


@pytest.mark.parametrize("change", [
    {"title": " "}, {"priority": "Urgent"}, {"due_date": "soon"}, {"version": "3"}])
def test_edit_validates_input(client, login, cards, change):
    assert client.patch("/api/task/11", json=dict(EDIT, **change)).status_code == 400
    cards.update_task.assert_not_called()


def test_stale_edit_and_delete_conflict(client, login, cards, audit_log):
    cards.update_task.return_value = False
    cards.delete_task.return_value = False
    assert client.patch("/api/task/11", json=EDIT).status_code == 409
    assert client.delete("/api/task/11", json={"version": 1}).status_code == 409
    assert events(audit_log) == []


def test_contributor_cannot_delete(client, login, cards):
    as_role(cards, "Contributor")
    assert client.delete("/api/task/11", json={"version": 3}).status_code == 403
    cards.delete_task.assert_not_called()


def test_project_manager_deletes(client, login, cards, audit_log):
    as_role(cards, "Manager")
    assert client.delete("/api/task/11", json={"version": 3}).status_code == 200
    cards.delete_task.assert_called_once_with(11, 3)
    assert events(audit_log) == ["CARD_DELETED"]


def test_update_and_delete_check_the_version(fake_db):
    repo = BoardQueryRepository()
    fake_db.on("UPDATE TaskCards", rowcount=0).on("DELETE FROM TaskCards", rowcount=1)
    assert repo.update_task(1, "t", "d", "Low", None, 2) is False
    assert repo.delete_task(1, 2) is True
    assert all("Version = ?" in s for s in fake_db.sql())


def test_change_role_rules(fake_db):
    repo = WorkspaceRepository()
    assert repo.change_role(9, 1, 2, "Owner") == (False, "Invalid role.")
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.change_role(9, 3, 2, "Guest")[0] is False
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("UPDATE WorkspaceMembers", rowcount=1)
    assert repo.change_role(9, 1, 2, "Manager") == (True, "Role updated successfully.")
    assert any("Role <> 'Owner'" in s for s in fake_db.sql())


def test_schema_allows_exactly_the_stored_roles():
    schema = (Path(__file__).parent.parent / "database" / "schema.sql").read_text()
    assert "CHECK (Role IN ('Owner', 'Admin', 'Manager', 'Contributor', 'Guest'))" in schema
