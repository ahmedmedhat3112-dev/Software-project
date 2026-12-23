"""Phase 3/4 repositories (users, workspaces, boards) against FakeDB."""
from datetime import datetime
import types

import pytest

import repositories.user_repository as user_mod
from models.Board import Board
from models.Task import Task
from models.User import User
from models.Workspace import Workspace
from repositories.board_repository import BoardRepository
from repositories.user_repository import UserRepository
from repositories.workspace_repository import WorkspaceRepository

NOW = datetime(2026, 12, 5, 12, 0)
IS_OWNER = "AND Role = 'Owner'"


# ---------------------------------------------------------------- users ---
def test_user_get_by_email(fake_db):
    fake_db.on("FROM Users", [(1, "Ahmed", "a@x", "hash", 0, NOW)])
    user = UserRepository().get_by_email("a@x")
    assert (user.user_id, user.password_hash) == (1, "hash")
    fake_db.rules.clear()
    assert UserRepository().get_by_email("none@x") is None


def test_user_create_hashes_password(fake_db):
    ok, msg = UserRepository().create(User(full_name="A", email="a@x", password="Password123"))
    assert ok and "created" in msg
    stored = fake_db.executed[0][1][2]
    assert stored != "Password123" and stored.startswith(("scrypt:", "pbkdf2:"))  # NFR-03


def test_user_create_duplicate_and_error(fake_db, monkeypatch):
    class Dup(Exception):
        pass
    monkeypatch.setattr(user_mod.pyodbc, "IntegrityError", Dup, raising=False)
    monkeypatch.setattr(UserRepository, "__init__", lambda self: None)
    repo = UserRepository()
    conn_factory = types.SimpleNamespace(get_connection=lambda: _Boom(Dup("x")))
    repo.database = conn_factory
    assert repo.create(User(full_name="A", email="a", password="12345678")) == (False, "Email already exists.")
    repo.database = types.SimpleNamespace(get_connection=lambda: _Boom(RuntimeError("x")))
    assert repo.create(User(full_name="A", email="a", password="12345678")) == (False, "Database error occurred.")


class _Boom:
    def __init__(self, exc):
        self.exc, self.rolled = exc, False

    def cursor(self):
        raise self.exc

    def rollback(self):
        self.rolled = True

    def close(self):
        pass


# ----------------------------------------------------------- workspaces ---
def test_workspace_create_and_failure(fake_db):
    fake_db.on("OUTPUT INSERTED.WorkspaceID", [(9,)])
    assert WorkspaceRepository().create(Workspace(workspace_name="W", created_by=1))[0] is True
    assert any("'Owner'" in s for s in fake_db.sql()) and fake_db.commits == 1
    fake_db.rules.clear()                       # INSERT returns nothing -> TypeError
    assert WorkspaceRepository().create(Workspace(workspace_name="W", created_by=1)) == (
        False, "Failed to create Workspace.")
    assert fake_db.rollbacks == 1


def test_workspace_get_by_user(fake_db):
    fake_db.on("FROM Workspaces W", [(9, "W", 1, NOW, "Owner")])
    assert WorkspaceRepository().get_by_user(1)[0]["role"] == "Owner"


def test_workspace_update_and_delete(fake_db):
    fake_db.on("UPDATE Workspaces", rowcount=1)
    assert WorkspaceRepository().update(9, 1, "N") is True
    fake_db.rules.clear()
    assert WorkspaceRepository().update(9, 2, "N") is False

    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("DELETE FROM Workspaces", rowcount=1)
    assert WorkspaceRepository().delete(9, 1) is True
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert WorkspaceRepository().delete(9, 2) is False


def test_workspace_add_member_paths(fake_db):
    repo = WorkspaceRepository()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.add_member(9, 2, "z@x") == (False, "Only a Workspace Admin can add members.")

    fake_db.rules.clear()
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)], [(0,)]]).on("SELECT UserID FROM Users", [])
    assert repo.add_member(9, 1, "z@x") == (False, "User does not exist.")

    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("SELECT UserID FROM Users", [(2,)])
    assert repo.add_member(9, 1, "z@x") == (False, "User is already a member.")

    fake_db.rules.clear()
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)], [(0,)]]).on("SELECT UserID FROM Users", [(2,)])
    assert repo.add_member(9, 1, "z@x") == (True, "Member added successfully.")


def test_workspace_members_listing_and_removal(fake_db):
    repo = WorkspaceRepository()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.get_members(9, 1) == []             # not a member -> nothing leaks
    fake_db.rules.clear()
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)]]).on("FROM WorkspaceMembers WM", [(1, "A", "a@x", "Owner")])
    assert repo.get_members(9, 1)[0]["email"] == "a@x"

    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.remove_member(9, 2, 3) == (False, "Only a Workspace Admin can remove members.")
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("DELETE FROM WorkspaceMembers", rowcount=1)
    assert repo.remove_member(9, 1, 3) == (True, "Member removed successfully.")
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("DELETE FROM WorkspaceMembers", rowcount=0)
    assert repo.remove_member(9, 1, 3)[0] is False


# --------------------------------------------------------------- boards ---
def _board():
    return Board(workspace_id=9, board_name="B", description="d",
                 visibility="Public", template_type="Standard Software Agile")


def test_board_create_inserts_five_default_columns(fake_db):
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("OUTPUT INSERTED.BoardID", [(5,)])
    ok, _ = BoardRepository().create(_board(), 1)
    assert ok and sum("INSERT INTO KanbanColumns" in s for s in fake_db.sql()) == 5


def test_board_create_requires_owner_and_reports_duplicates(fake_db):
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert BoardRepository().create(_board(), 2) == (False, "Only a Workspace Admin or Project Manager can create boards.")
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)])                      # INSERT returns no row -> failure
    assert BoardRepository().create(_board(), 1)[0] is False


def test_board_listing_checks_membership(fake_db):
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert BoardRepository().get_by_workspace(9, 1) == []
    fake_db.rules.clear()
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)]]).on("FROM Boards B", [
        (5, 9, "B", "d", "Public", "T", None, None, 1, NOW)])
    assert BoardRepository().get_by_workspace(9, 1)[0]["board_name"] == "B"


def test_board_get_by_id_builds_columns_and_tasks(fake_db):
    fake_db.on("FROM Boards B", [(5, 9, "B", "d", "Public", "T", None, None, 1, NOW)])
    fake_db.on("FROM KanbanColumns", [(2, "To Do", "#fff", 1, 3)])
    fake_db.on("FROM TaskCards", [(11, "KBN-11", "Fix", "d", 1, NOW, "High", NOW)])
    fake_db.on("FROM TaskAssignees TA", [(1, "Ahmed")])
    board = BoardRepository().get_by_id(5, 1)
    task = board["columns"][0]["tasks"][0]
    assert task["priority"] == "High" and task["assignees"][0]["user_name"] == "Ahmed"
    assert "CASE Priority" in " ".join(fake_db.sql())          # FR-07 ordering


def test_board_get_by_id_denied(fake_db):
    assert BoardRepository().get_by_id(5, 1) is None


def test_column_owner_checks(fake_db):
    repo = BoardRepository()
    not_owner = lambda: fake_db.rules.clear() or fake_db.on("SELECT BoardID", [(5,)]).on("SELECT COUNT(*)", [(0,)])
    not_owner()
    msg = "Only a Workspace Admin or Project Manager can manage columns."
    assert repo.update_column(2, 2, "X", "#f") == (False, msg)
    assert repo.delete_column(2, 2) == (False, msg)
    assert repo.add_column(5, 2, "X", "#f") == (False, msg)
    assert repo.reorder_columns(5, 2, [1]) == (False, msg)
    assert repo.update_wip_limit(2, 2, 3)[0] is False


def test_column_not_found(fake_db):
    repo = BoardRepository()
    assert repo.update_column(2, 1, "X", "#f") == (False, "Column not found.")
    assert repo.delete_column(2, 1) == (False, "Column not found.")
    assert repo.update_wip_limit(2, 1, 3) == (False, "Column not found.")


def _owner_db(fake_db):
    fake_db.on("SELECT BoardID", [(5,)]).on("SELECT COUNT(*)", [(1,)])


def test_column_add_update_delete_succeed(fake_db):
    _owner_db(fake_db)
    fake_db.on("MAX(Position)", [(5,)]).on("SELECT ColumnID", [(1,), (3,)])
    repo = BoardRepository()
    assert repo.add_column(5, 1, "QA", "#f")[0] is True
    assert repo.update_column(2, 1, "QA", "#f")[0] is True
    ok, _ = repo.delete_column(2, 1)
    assert ok and any("Position + 100000" in s for s in fake_db.sql())   # re-numbering


def test_reorder_columns(fake_db):
    _owner_db(fake_db)
    fake_db.on("SELECT ColumnID", [(1,), (2,), (3,)])
    repo = BoardRepository()
    assert repo.reorder_columns(5, 1, [3, 1, 2])[0] is True
    assert repo.reorder_columns(5, 1, [1, 2]) == (False, "Invalid column order.")
    assert repo.reorder_columns(5, 1, [1, 2, 99]) == (False, "Invalid column order.")


@pytest.mark.parametrize("value,ok", [(None, True), (4, True), (0, False), (-1, False),
                                      (True, False), ("3", False)])
def test_wip_limit_rules(fake_db, value, ok):
    _owner_db(fake_db)
    assert BoardRepository().update_wip_limit(2, 1, value)[0] is ok


def _task(**over):
    data = dict(column_id=2, title="T", description="d", priority="High", due_date=NOW, created_by=1)
    data.update(over)
    return Task(**data)


def test_create_task_happy_path_generates_code(fake_db):
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("SELECT WIPLimit", [(None,)]) \
        .on("OUTPUT INSERTED.TaskID", [(11,)])
    ok, msg = BoardRepository().create_task(_task(), 5, 1)
    assert ok and "KBN-11" in msg
    insert = [e for e in fake_db.executed if "INSERT INTO TaskCards" in e[0]][0]
    assert insert[1][3:5] == ("High", NOW)


def test_create_task_guards(fake_db):
    repo = BoardRepository()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.create_task(_task(), 5, 2) == (False, "You do not have access to this Board.")
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)])
    assert repo.create_task(_task(), 5, 1) == (False, "Invalid column.")
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(3,)]).on("SELECT WIPLimit", [(3,)])
    assert repo.create_task(_task(), 5, 1) == (False, "This column has reached its WIP limit.")


def test_assign_task_sends_mail_only_to_new_assignees(fake_db, monkeypatch):
    sent = []
    monkeypatch.setattr("repositories.board_repository.send_email",
                        lambda to, subject, body: sent.append(to) or True)
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)], [(1,)], [(1,)], [(0,)]])
    fake_db.on("SELECT T.Title", [("Fix bug",)]).on("SELECT FullName FROM Users", [("Ahmed",)])
    fake_db.on("SELECT FullName, Email", [("Zeyad", "z@x")])
    ok, msg = BoardRepository().assign_task(11, [2], 5, 1)
    assert (ok, msg) == (True, "Task assigned successfully.") and sent == ["z@x"]


def test_assign_task_already_assigned_sends_nothing(fake_db, monkeypatch):
    sent = []
    monkeypatch.setattr("repositories.board_repository.send_email",
                        lambda *a: sent.append(a) or True)
    fake_db.on("SELECT COUNT(*)", [(1,)]).on("SELECT T.Title", [("Fix",)])
    assert BoardRepository().assign_task(11, [2], 5, 1)[0] is True and sent == []


def test_assign_task_mail_failure_is_reported(fake_db, monkeypatch):
    monkeypatch.setattr("repositories.board_repository.send_email", lambda *a: False)
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)], [(1,)], [(1,)], [(0,)]])
    fake_db.on("SELECT T.Title", [("Fix",)]).on("SELECT FullName, Email", [("Z", "z@x")])
    ok, msg = BoardRepository().assign_task(11, [2], 5, 1)
    assert ok and "email notifications could not be sent" in msg


def test_assign_task_guards(fake_db):
    repo = BoardRepository()
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert repo.assign_task(11, [2], 5, 2)[1] == "You do not have access to this Board."
    fake_db.rules.clear()
    fake_db.on_seq("SELECT COUNT(*)", [[(1,)], [(0,)]])
    assert repo.assign_task(11, [2], 5, 2)[1] == "Only a Workspace Admin or Project Manager can assign tasks."
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*)", [(1,)])
    assert repo.assign_task(11, [2], 5, 1)[1] == "Task not found."


def test_get_task_assignees_swallows_errors(fake_db, monkeypatch):
    repo = BoardRepository()
    repo.database = types.SimpleNamespace(get_connection=lambda: _Boom(RuntimeError()))
    assert repo.get_task_assignees(1) == []
