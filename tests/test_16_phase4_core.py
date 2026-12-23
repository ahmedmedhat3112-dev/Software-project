"""Regression tests for FR-01..FR-10 (auth, workspaces, boards, tasks)."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from controller.BoardCont import compute_urgency
from repositories.repository_factory import RepositoryFactory


@pytest.fixture()
def repos(monkeypatch):
    """One MagicMock per repository type handed out by the factory."""
    store = {"user": MagicMock(), "workspace": MagicMock(), "board": MagicMock()}
    monkeypatch.setattr(RepositoryFactory, "get_repository",
                        staticmethod(lambda kind: store[kind]))
    return store


def _msg(client, path, **form):
    return client.post(path, data=form)


# ------------------------------------------------------------ FR-09 urgency ---
NOW = datetime(2026, 12, 5, 12, 0)


@pytest.mark.parametrize("due,column,level", [
    (None, "To Do", None),
    (NOW - timedelta(hours=1), "To Do", "overdue"),
    (NOW + timedelta(hours=5), "To Do", "amber"),
    (NOW + timedelta(hours=24), "To Do", "amber"),
    (NOW + timedelta(hours=25), "To Do", "neutral"),
    (NOW - timedelta(days=9), " Done ", "done"),
])
def test_urgency_levels(due, column, level):
    result = compute_urgency(due, column, NOW)
    assert (result["level"] if result else None) == level


def test_urgency_defaults_to_current_time():
    assert compute_urgency(datetime.now() + timedelta(days=3), "To Do")["level"] == "neutral"


# ------------------------------------------------------------- FR-01 / FR-02 ---
@pytest.mark.parametrize("form,text", [
    ({"full_name": "", "email": "a@b.co", "password": "x", "confirm_password": "x"}, "All fields"),
    ({"full_name": "A", "email": "bad", "password": "12345678", "confirm_password": "12345678"}, "Invalid email"),
    ({"full_name": "A", "email": "a@b.co", "password": "short", "confirm_password": "short"}, "at least 8"),
    ({"full_name": "A", "email": "a@b.co", "password": "12345678", "confirm_password": "87654321"}, "do not match"),
])
def test_register_validation(client, repos, form, text):
    assert text in _msg(client, "/users/register", **form).get_data(as_text=True)
    repos["user"].create.assert_not_called()


def test_register_success_duplicate_and_failure(client, repos):
    form = dict(full_name="Ahmed", email="A@B.co", password="12345678", confirm_password="12345678")
    repos["user"].get_by_email.return_value = None
    repos["user"].create.return_value = (True, "Account created successfully!")
    assert "Account created" in _msg(client, "/users/register", **form).get_data(as_text=True)
    assert repos["user"].get_by_email.call_args[0][0] == "a@b.co"   # normalised

    repos["user"].get_by_email.return_value = object()
    assert "already exists" in _msg(client, "/users/register", **form).get_data(as_text=True)

    repos["user"].get_by_email.side_effect = RuntimeError("db down")
    assert "Registration failed" in _msg(client, "/users/register", **form).get_data(as_text=True)


def test_register_reports_repository_error(client, repos):
    repos["user"].get_by_email.return_value = None
    repos["user"].create.return_value = (False, "Database error occurred.")
    r = _msg(client, "/users/register", full_name="A", email="a@b.co",
             password="12345678", confirm_password="12345678")
    assert "Database error" in r.get_data(as_text=True)


def test_login_flow(client, repos):
    from werkzeug.security import generate_password_hash
    user = MagicMock(user_id=7, full_name="Ahmed",
                     password_hash=generate_password_hash("Password123"))
    repos["user"].get_by_email.return_value = user
    r = _msg(client, "/users/login", email="a@b.co", password="Password123")
    assert r.status_code == 302 and r.headers["Location"].endswith("/dashboard")
    with client.session_transaction() as s:
        assert s["user_id"] == 7

    bad = _msg(client, "/users/login", email="a@b.co", password="wrong")
    assert bad.status_code == 200                       # re-renders the form, no redirect
    client.get("/users/logout")
    with client.session_transaction() as s:
        assert "user_id" not in s
    assert _msg(client, "/users/login", email="", password="").status_code == 200
    repos["user"].get_by_email.side_effect = RuntimeError()
    assert _msg(client, "/users/login", email="a@b.co", password="x").status_code == 200
    with client.session_transaction() as s:
        assert "user_id" not in s


def test_logout_clears_session(client, login):
    assert client.get("/users/logout").status_code == 302
    with client.session_transaction() as s:
        assert "user_id" not in s


def test_dashboard_requires_login_and_renders(client, repos):
    assert client.get("/dashboard").status_code == 302
    with client.session_transaction() as s:
        s.update(user_id=1, user_name="Ahmed")
    repos["workspace"].get_by_user.return_value = [{
        "workspace_id": 1, "workspace_name": "Team Alpha", "created_by": 1,
        "created_at": NOW, "role": "Owner"}]
    r = client.get("/dashboard")
    assert r.status_code == 200 and "Team Alpha" in r.get_data(as_text=True)


# ------------------------------------------------------- FR-02 workspaces ---
@pytest.mark.parametrize("path", [
    "/workspace/create", "/workspace/update", "/workspace/delete",
    "/workspace/add-member", "/workspace/remove-member",
])
def test_workspace_routes_redirect_anonymous(client, path):
    r = client.post(path)
    assert r.status_code == 302 and r.headers["Location"] == "/"


def test_workspace_crud_delegates_to_repository(client, repos, login):
    ws = repos["workspace"]
    ws.create.return_value = (True, "ok")
    ws.update.return_value = True
    ws.delete.return_value = True
    ws.add_member.return_value = (True, "added")
    ws.remove_member.return_value = (True, "removed")

    assert client.post("/workspace/create", data={"workspace_name": "W"}).status_code == 302
    assert ws.create.call_args[0][0].workspace_name == "W"
    client.post("/workspace/update", data={"workspace_id": "1", "workspace_name": "N"})
    ws.update.assert_called_once_with("1", 1, "N")
    client.post("/workspace/delete", data={"workspace_id": "1"})
    ws.delete.assert_called_once_with("1", 1)
    client.post("/workspace/add-member", data={"workspace_id": "1", "member_email": " z@x.co "})
    ws.add_member.assert_called_once_with("1", 1, "z@x.co", "Contributor")
    client.post("/workspace/remove-member", data={"workspace_id": "1", "member_id": "2"})
    ws.remove_member.assert_called_once_with("1", 1, "2")


@pytest.mark.parametrize("path,form,method", [
    ("/workspace/create", {}, "create"),
    ("/workspace/update", {"workspace_id": "1"}, "update"),
    ("/workspace/delete", {}, "delete"),
    ("/workspace/add-member", {"workspace_id": "1"}, "add_member"),
    ("/workspace/remove-member", {"workspace_id": "1"}, "remove_member"),
])
def test_workspace_routes_validate_input(client, repos, login, path, form, method):
    assert client.post(path, data=form).status_code == 302
    getattr(repos["workspace"], method).assert_not_called()


def test_workspace_update_and_delete_failure_messages(client, repos, login):
    repos["workspace"].update.return_value = False
    repos["workspace"].delete.return_value = False
    client.post("/workspace/update", data={"workspace_id": "1", "workspace_name": "N"})
    client.post("/workspace/delete", data={"workspace_id": "1"})
    with client.session_transaction() as s:
        flashed = [m for _, m in s["_flashes"]]
    assert "Failed to update Workspace." in flashed and "Failed to delete Workspace." in flashed


# ------------------------------------------------------------ FR-03/04 boards ---
def _login_session(client):
    with client.session_transaction() as s:
        s.update(user_id=1, user_name="Ahmed")


BOARD = {
    "board_id": 5, "workspace_id": 9, "board_name": "Sprint 1", "description": "d",
    "visibility": "Public", "template_type": "Standard Software Agile",
    "sprint_start_date": None, "sprint_end_date": None, "created_by": 1, "created_at": NOW,
    "columns": [{"column_id": 2, "column_name": "To Do", "color": "#0d6efd", "position": 1,
                 "wip_limit": 3, "tasks": [{
                     "task_id": 11, "task_code": "KBN-11", "title": "Fix", "description": "**bold** <b>x</b>",
                     "created_by": 1, "created_at": NOW, "priority": "High",
                     "due_date": datetime.now() + timedelta(hours=2), "assignees": []}]}],
}
MEMBERS = [{"user_id": 1, "full_name": "Ahmed", "email": "a@x", "role": "Owner"}]


def test_workspace_boards_page(client, repos):
    _login_session(client)
    repos["workspace"].get_members.return_value = MEMBERS
    repos["workspace"].get_by_user.return_value = [
        {"workspace_id": 9, "workspace_name": "W", "created_by": 1, "created_at": NOW, "role": "Owner"}]
    repos["board"].get_by_workspace.return_value = [dict(BOARD)]
    r = client.get("/workspace/9/boards")
    assert r.status_code == 200 and "Sprint 1" in r.get_data(as_text=True)


def test_workspace_boards_denied_cases(client, repos):
    _login_session(client)
    repos["workspace"].get_members.return_value = []
    assert client.get("/workspace/9/boards").status_code == 302
    repos["workspace"].get_members.return_value = MEMBERS
    repos["workspace"].get_by_user.return_value = []
    assert client.get("/workspace/9/boards").status_code == 302
    client.get("/users/logout")
    assert client.get("/workspace/9/boards").headers["Location"] == "/"


def test_board_page_renders_markdown_safely(client, repos):
    _login_session(client)
    repos["board"].get_by_id.return_value = {**BOARD, "columns": [dict(BOARD["columns"][0])]}
    repos["workspace"].get_members.return_value = MEMBERS
    html = client.get("/board/5").get_data(as_text=True)
    assert "<strong>bold</strong>" in html and "<b>x</b>" not in html   # FR-05 XSS-safe
    assert "Due soon" in html                                           # FR-09 badge


def test_board_page_not_found(client, repos):
    _login_session(client)
    repos["board"].get_by_id.return_value = None
    assert client.get("/board/5").status_code == 302


def test_create_board_validation_and_success(client, repos, login):
    base = "/workspace/9/board/create"
    for form in ({"board_name": ""}, {"board_name": "B", "visibility": "Secret"},
                 {"board_name": "B", "template_type": "Other"}):
        client.post(base, data=form)
    repos["board"].create.assert_not_called()
    repos["board"].create.return_value = (True, "Board created successfully.")
    client.post(base, data={"board_name": "B", "visibility": "Private"})
    board = repos["board"].create.call_args[0][0]
    assert (board.board_name, board.visibility, board.workspace_id) == ("B", "Private", 9)


def test_column_management(client, repos, login):
    b = repos["board"]
    b.add_column.return_value = b.update_column.return_value = (True, "ok")
    b.delete_column.return_value = b.reorder_columns.return_value = (True, "ok")
    b.update_wip_limit.return_value = (True, "ok")

    client.post("/board/5/column/add", data={"column_name": "QA", "color": "#fff"})
    b.add_column.assert_called_once_with(5, 1, "QA", "#fff")
    client.post("/board/5/column/add", data={"column_name": " "})
    assert b.add_column.call_count == 1

    client.post("/board/column/2/update", data={"column_name": "X", "board_id": "5"})
    b.update_column.assert_called_once()
    client.post("/board/column/2/update", data={"column_name": "X"})
    assert b.update_column.call_count == 1

    client.post("/board/column/2/delete", data={"board_id": "5"})
    b.delete_column.assert_called_once_with(2, 1)
    client.post("/board/column/2/delete")
    assert b.delete_column.call_count == 1

    client.post("/board/5/columns/reorder", data={"column_ids": ["3", "2"]})
    b.reorder_columns.assert_called_once_with(5, 1, [3, 2])
    client.post("/board/5/columns/reorder", data={"column_ids": ["x"]})
    assert b.reorder_columns.call_count == 1


@pytest.mark.parametrize("value,expected", [("", None), ("4", 4)])
def test_wip_limit_parsing(client, repos, login, value, expected):
    repos["board"].update_wip_limit.return_value = (True, "ok")
    client.post("/board/column/2/wip", data={"board_id": "5", "wip_limit": value})
    repos["board"].update_wip_limit.assert_called_once_with(2, 1, expected)


@pytest.mark.parametrize("form", [{"board_id": "5", "wip_limit": "0"},
                                  {"board_id": "5", "wip_limit": "abc"}, {}])
def test_wip_limit_rejects_bad_values(client, repos, login, form):
    client.post("/board/column/2/wip", data=form)
    repos["board"].update_wip_limit.assert_not_called()


# ---------------------------------------------------------- FR-05/07/08/09 tasks ---
def _task_form(**over):
    form = {"title": "Do it", "description": "d", "column_id": "2",
            "priority": "High", "due_date": "2026-12-10T09:30"}
    form.update(over)
    return form


def test_create_task_success_carries_priority_and_due_date(client, repos, login):
    repos["board"].create_task.return_value = (True, "Task KBN-1 created successfully.")
    client.post("/board/5/task/create", data=_task_form())
    task = repos["board"].create_task.call_args[0][0]
    assert task.priority == "High" and task.due_date == datetime(2026, 12, 10, 9, 30)
    assert task.created_by == 1


@pytest.mark.parametrize("over", [
    {"priority": "Urgent"}, {"due_date": "tomorrow"}, {"title": " "},
    {"title": "x" * 201}, {"column_id": ""},
])
def test_create_task_validation(client, repos, login, over):
    client.post("/board/5/task/create", data=_task_form(**over))
    repos["board"].create_task.assert_not_called()


def test_create_task_without_due_date_is_allowed(client, repos, login):
    repos["board"].create_task.return_value = (True, "ok")
    client.post("/board/5/task/create", data=_task_form(due_date=""))
    assert repos["board"].create_task.call_args[0][0].due_date is None


def test_assign_task(client, repos, login):
    repos["board"].assign_task.return_value = (True, "Task assigned successfully.")
    client.post("/board/5/task/11/assign", data={"assignee_ids": ["1", "2"]})
    repos["board"].assign_task.assert_called_once_with(11, [1, 2], 5, 1)
    client.post("/board/5/task/11/assign", data={})
    client.post("/board/5/task/11/assign", data={"assignee_ids": ["z"]})
    assert repos["board"].assign_task.call_count == 1


@pytest.mark.parametrize("path,form", [
    ("/board/5/column/add", {"column_name": "x"}),
    ("/board/column/2/update", {}), ("/board/column/2/delete", {}),
    ("/board/5/columns/reorder", {}), ("/board/column/2/wip", {}),
    ("/board/5/task/create", {}), ("/board/5/task/11/assign", {}),
    ("/workspace/9/board/create", {}),
])
def test_board_mutations_need_login(client, path, form):
    r = client.post(path, data=form)
    assert r.status_code == 302 and r.headers["Location"] == "/"


def test_factory_returns_repositories_and_rejects_unknown():
    assert RepositoryFactory.get_repository("user").__class__.__name__ == "UserRepository"
    assert RepositoryFactory.get_repository("workspace").__class__.__name__ == "WorkspaceRepository"
    assert RepositoryFactory.get_repository("board").__class__.__name__ == "BoardRepository"
    with pytest.raises(ValueError):
        RepositoryFactory.get_repository("nope")
