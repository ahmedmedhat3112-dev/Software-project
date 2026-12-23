"""Shared fixtures. No SQL Server is needed: repositories are replaced by
mocks (API tests) or by FakeDB (repository tests)."""
import json
import os
import sys
import types
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:  # the ODBC driver is not installed on CI runners
    import pyodbc  # noqa: F401
except Exception:  # pragma: no cover
    sys.modules["pyodbc"] = types.SimpleNamespace(connect=None, IntegrityError=Exception)

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("UPLOAD_DIR", str(ROOT / "tests" / ".uploads"))
for var in ("MAIL_SERVER", "MAIL_USERNAME", "MAIL_PASSWORD"):
    os.environ.pop(var, None)

import app as app_module  # noqa: E402
from core.database_singleton import DatabaseSingleton  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
NOW = datetime(2026, 12, 5, 12, 0, 0)


def load_fixture(name):
    return (FIXTURES / name).read_bytes()


def eicar():
    """EICAR test string, assembled at runtime so no antivirus flags the repo."""
    return (b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*")


# ----------------------------------------------------------------- Flask ---
@pytest.fixture()
def app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def login(client):
    def _login(user_id=1, name="Ahmed Zayed"):
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["user_name"] = name
    _login()
    return _login


# ------------------------------------------------------------- repo mocks ---
def patch_repo(monkeypatch, cls):
    """Replace every public method of a repository class by one MagicMock."""
    mock = MagicMock(name=cls.__name__)
    for name in dir(cls):
        if name.startswith("_") or not callable(getattr(cls, name)):
            continue
        monkeypatch.setattr(
            cls, name,
            (lambda attr: lambda self, *a, **k: getattr(mock, attr)(*a, **k))(name))
    return mock


ACCESS_MANAGER = {"board_id": 5, "workspace_id": 9, "board_name": "Sprint 1",
                  "visibility": "Public", "created_by": 1, "role": "Owner",
                  "is_manager": True}
ACCESS_MEMBER = dict(ACCESS_MANAGER, role="Member", is_manager=False)
TASK_CTX = {"task_id": 11, "title": "Fix bug", "task_code": "KBN-11", "priority": "High",
            "version": 3, "column_id": 2, "column_name": "To Do", "board_id": 5}


@pytest.fixture()
def qrepo(monkeypatch):
    from repositories.board_query_repository import BoardQueryRepository
    mock = patch_repo(monkeypatch, BoardQueryRepository)
    mock.get_access.return_value = dict(ACCESS_MANAGER)
    mock.get_task_context.return_value = dict(TASK_CTX)
    board_state = json.loads(load_fixture("board_state.json"))
    mock.get_workspace_members.return_value = board_state["members"]
    mock.get_columns.return_value = board_state["columns"]
    mock.get_column.side_effect = lambda cid: next(
        (dict(c, board_id=5) for c in board_state["columns"] if c["column_id"] == cid), None)
    return mock


@pytest.fixture()
def audit_log(monkeypatch):
    from repositories.audit_repository import AuditRepository
    mock = patch_repo(monkeypatch, AuditRepository)
    mock.append.return_value = "hash"
    return mock


@pytest.fixture()
def notif_repo(monkeypatch):
    from repositories.notification_repository import NotificationRepository
    mock = patch_repo(monkeypatch, NotificationRepository)
    mock.create.return_value = 100
    mock.unread_count.return_value = 2
    mock.list_for_user.return_value = []
    return mock


# ----------------------------------------------------------------- FakeDB ---
class FakeCursor:
    def __init__(self, db):
        self.db, self._rows, self.rowcount = db, [], 0

    def execute(self, sql, params=()):
        sql = " ".join(sql.split())
        self.db.executed.append((sql, tuple(params) if params else ()))
        self._rows, self.rowcount = self.db.resolve(sql, params)
        return self

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


class FakeConnection:
    def __init__(self, db):
        self.db, self.committed, self.rolled_back, self.closed = db, 0, 0, False

    def cursor(self):
        return FakeCursor(self.db)

    def commit(self):
        self.committed += 1
        self.db.commits += 1

    def rollback(self):
        self.rolled_back += 1
        self.db.rollbacks += 1

    def close(self):
        self.closed = True


class FakeDB:
    """Scripted database: db.on('SELECT COUNT', [(1,)]) answers matching SQL."""

    def __init__(self):
        self.rules, self.executed, self.commits, self.rollbacks = [], [], 0, 0

    def on(self, fragment, rows=None, rowcount=1):
        self.rules.append([fragment, rows, rowcount, False])
        return self

    def on_seq(self, fragment, results):
        """Different answer on every call; the last one repeats."""
        self.rules.append([fragment, list(results), None, True])
        return self

    def resolve(self, sql, params):
        for rule in self.rules:
            fragment, rows, rowcount, seq = rule
            if fragment.lower() in sql.lower():
                if seq:
                    current = rows.pop(0) if len(rows) > 1 else rows[0]
                    return list(current), 1
                return list(rows or []), rowcount
        return [], 0

    def sql(self):
        return [s for s, _ in self.executed]


@pytest.fixture()
def fake_db(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(DatabaseSingleton, "get_connection",
                        lambda self: FakeConnection(db))
    return db
