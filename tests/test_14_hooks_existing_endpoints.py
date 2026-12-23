"""Phase 3/4 endpoints are untouched but now audited, broadcast and secured."""
import pytest

from conftest import patch_repo
from repositories.repository_factory import RepositoryFactory
from services import hooks


@pytest.fixture()
def board_repo(monkeypatch, qrepo, audit_log, notif_repo, login):
    from unittest.mock import MagicMock
    repo = MagicMock()
    repo.add_column.return_value = (True, "Column added.")
    repo.update_column.return_value = (True, "Column updated.")
    repo.delete_column.return_value = (True, "Column deleted.")
    repo.update_wip_limit.return_value = (True, "WIP updated.")
    repo.create_task.return_value = (True, "Task created.")
    repo.assign_task.return_value = (True, "Assigned.")
    repo.reorder_columns.return_value = (True, "Reordered.")
    monkeypatch.setattr(RepositoryFactory, "get_repository", staticmethod(lambda name: repo))
    qrepo.get_column.side_effect = lambda cid: {"column_id": cid, "board_id": 5,
                                                "column_name": "Review", "wip_limit": 2, "color": "#fff"}
    qrepo.find_latest_task_id.return_value = 31
    return repo


def last_event(audit_log):
    args = audit_log.append.call_args[0]
    return args[2], args[4], args[5], args[6]


def test_adding_a_column_is_audited(client, board_repo, audit_log):
    client.post("/board/5/column/add", data={"column_name": "QA", "color": "#123456"})
    kind, _eid, _old, new = last_event(audit_log)
    assert kind == "COLUMN_ADDED" and '"QA"' in new


def test_renaming_a_column_records_old_and_new_state(client, board_repo, audit_log):
    client.post("/board/column/8/update", data={"board_id": "5", "column_name": "QA", "color": "#123456"})
    kind, eid, old, new = last_event(audit_log)
    assert kind == "COLUMN_RENAMED" and eid == 8 and '"Review"' in old and '"QA"' in new


def test_deleting_a_column_keeps_its_old_name(client, board_repo, audit_log):
    client.post("/board/column/8/delete", data={"board_id": "5"})
    kind, _eid, old, new = last_event(audit_log)
    assert kind == "COLUMN_DELETED" and '"Review"' in old and new is None


def test_wip_change_is_audited(client, board_repo, audit_log):
    client.post("/board/column/8/wip", data={"board_id": "5", "wip_limit": "4"})
    kind, _e, old, new = last_event(audit_log)
    assert kind == "WIP_LIMIT_CHANGED" and '"wip_limit": 2' in old and '"4"' in new


def test_task_creation_is_audited_with_task_id(client, board_repo, audit_log):
    client.post("/board/5/task/create", data={"title": "New", "column_id": "2", "priority": "High"})
    kind, eid, _o, new = last_event(audit_log)
    assert kind == "CARD_CREATED" and eid == 31 and '"High"' in new


def test_failed_operations_are_not_audited(client, board_repo, audit_log):
    board_repo.add_column.return_value = (False, "Only the owner can add columns.")
    client.post("/board/5/column/add", data={"column_name": "QA"})
    audit_log.append.assert_not_called()


def test_assignment_is_audited_and_notifies_assignees_but_not_the_actor(client, board_repo, audit_log, notif_repo):
    client.post("/board/5/task/11/assign", data={"assignee_ids": ["1", "2", "3"]})
    assert last_event(audit_log)[0] == "CARD_ASSIGNED"
    notified = sorted(c[0][0] for c in notif_repo.create.call_args_list)
    assert notified == [2, 3]
    assert "assigned you to KBN-11" in notif_repo.create.call_args[0][2]


def test_reorder_is_audited(client, board_repo, audit_log):
    client.post("/board/5/columns/reorder", data={"column_ids": ["3", "1", "2"]})
    assert last_event(audit_log)[0] == "COLUMNS_REORDERED"


def test_audit_failure_never_breaks_the_user_action(client, board_repo, audit_log):
    audit_log.append.side_effect = RuntimeError("db down")
    r = client.post("/board/5/column/add", data={"column_name": "QA"})
    assert r.status_code == 302


def test_unknown_endpoint_produces_no_event():
    assert hooks.build_event("board.something_else", {}, None, None) is None


def test_every_response_carries_security_headers(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in r.headers
    https = client.get("/health", headers={"X-Forwarded-Proto": "https"})
    assert "max-age" in https.headers["Strict-Transport-Security"]


def test_phase5_script_is_injected_for_logged_in_html_only(client, login, monkeypatch, app):
    repo = patch_repo(monkeypatch, __import__("repositories.workspace_repository", fromlist=["x"]).WorkspaceRepository)
    repo.get_by_user.return_value = []
    page = client.get("/dashboard").get_data(as_text=True)
    assert "/static/js/phase5.js" in page and "socket.io.min.js" in page
    anonymous = app.test_client().get("/")
    assert b"phase5.js" not in anonymous.data
