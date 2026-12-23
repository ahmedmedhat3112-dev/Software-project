"""FR-14 + FR-06: atomic card move, optimistic locking, WIP override."""
import pytest

from conftest import ACCESS_MEMBER, TASK_CTX


@pytest.fixture()
def move(client, qrepo, audit_log, login):
    qrepo.move_task.return_value = ("ok", {"from_column_id": 2, "new_version": 4, "moved": True})
    return lambda **body: client.patch("/api/task/11/move", json=body)


def test_successful_move_returns_new_version_and_audits(move, qrepo, audit_log):
    r = move(column_id=3, version=3)
    assert r.status_code == 200 and r.json["version"] == 4
    qrepo.move_task.assert_called_once_with(11, 3, 3, False)
    args = audit_log.append.call_args[0]
    assert args[2] == "CARD_MOVED" and '"To Do"' in args[5] and '"Done"' in args[6]


def test_version_conflict_returns_409_with_current_state(move, qrepo):
    qrepo.move_task.return_value = ("conflict", {"current_version": 9, "current_column_id": 3})
    r = move(column_id=3, version=3)
    assert r.status_code == 409 and r.json["code"] == "conflict" and r.json["current_version"] == 9


def test_wip_limit_blocks_member_with_clear_message(move, qrepo):
    qrepo.get_access.return_value = dict(ACCESS_MEMBER)
    qrepo.move_task.return_value = ("wip_full", {"count": 3, "limit": 3})
    r = move(column_id=2, version=3)
    assert r.status_code == 409 and r.json["error"] == "WIP limit exceeded: 3/3 tasks"
    assert r.json["can_override"] is False


def test_manager_can_override_wip_limit(move, qrepo):
    move(column_id=2, version=3, override=True)
    assert qrepo.move_task.call_args[0][3] is True


def test_member_override_flag_is_ignored(move, qrepo):
    qrepo.get_access.return_value = dict(ACCESS_MEMBER)
    move(column_id=2, version=3, override=True)
    assert qrepo.move_task.call_args[0][3] is False


def test_moving_inside_same_column_is_a_noop_without_audit(move, qrepo, audit_log):
    qrepo.move_task.return_value = ("ok", {"from_column_id": 2, "new_version": 3, "moved": False})
    assert move(column_id=2, version=3).json["moved"] is False
    audit_log.append.assert_not_called()


@pytest.mark.parametrize("status,code", [("not_found", 404), ("bad_column", 400)])
def test_error_statuses(move, qrepo, status, code):
    qrepo.move_task.return_value = (status, {})
    assert move(column_id=3, version=3).status_code == code


@pytest.mark.parametrize("body", [{}, {"column_id": "x", "version": 1}, {"column_id": 2}])
def test_validation(move, body):
    assert move(**body).status_code == 400


def test_requires_login_and_board_access(app, client, qrepo, login):
    assert app.test_client().patch("/api/task/11/move", json={"column_id": 3, "version": 1}).status_code == 401
    qrepo.get_access.return_value = None
    assert client.patch("/api/task/11/move", json={"column_id": 3, "version": 1}).status_code == 403
    qrepo.get_task_context.return_value = None
    assert client.patch("/api/task/11/move", json={"column_id": 3, "version": 1}).status_code == 404
