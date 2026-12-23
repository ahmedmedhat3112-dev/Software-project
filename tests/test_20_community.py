"""FR-21..FR-25: repository SQL (run on SQLite) and the community routes."""
import sqlite3

import pytest

import app as application
import controller.CommunityCont as community
from repositories.friend_repository import FriendRepository


@pytest.fixture()
def repo():
    db = sqlite3.connect(":memory:")
    db.create_function("SYSUTCDATETIME", 0, lambda: "2026-12-23")
    db.executescript("""
        CREATE TABLE Users (UserID INTEGER PRIMARY KEY, FullName TEXT, Email TEXT);
        CREATE TABLE Friendships (RequesterID INT, AddresseeID INT,
            Status TEXT DEFAULT 'Pending', RespondedAt TEXT);
        INSERT INTO Users VALUES (1,'Ahmed','a@x.com'), (2,'Sara','s@x.com'), (3,'Omar_1','o@x.com');
    """)

    class Connection:
        cursor = staticmethod(lambda: Cursor(db.cursor()))
        commit, rollback = db.commit, db.rollback
        close = staticmethod(lambda: None)

    class Cursor:
        def __init__(self, inner):
            self.inner = inner

        def __getattr__(self, name):
            return getattr(self.inner, name)

    repository = FriendRepository()
    repository.database = type("DB", (), {"get_connection": lambda self: Connection()})()
    return repository


def test_request_accept_and_remove(repo):
    assert repo.send_request(1, 2)
    assert not repo.send_request(1, 2)
    assert not repo.send_request(2, 1)
    assert not repo.send_request(1, 1)
    assert not repo.send_request(1, 99)
    assert repo.search_users(1, "sara")[0]["relation"] == "sent"
    assert repo.search_users(2, "a@x.com")[0]["relation"] == "received"
    assert not repo.accept(1, 2)                      # only the receiver can accept
    assert repo.accept(2, 1)
    assert [f["full_name"] for f in repo.friends(1)] == ["Sara"]
    assert [f["full_name"] for f in repo.friends(2)] == ["Ahmed"]
    assert repo.friend_email(1, 2) == "s@x.com"
    assert repo.remove(2, 1)
    assert repo.friends(1) == [] and repo.friend_email(1, 2) is None


def test_decline_cancel_and_pending(repo):
    repo.send_request(1, 2)
    incoming, outgoing = repo.pending(2)
    assert incoming[0]["full_name"] == "Ahmed" and outgoing == []
    assert not repo.cancel(2, 1)                      # only the sender can cancel
    assert repo.decline(2, 1)
    repo.send_request(1, 2)
    assert repo.cancel(1, 2)
    assert repo.pending(1) == ([], [])


def test_search_hides_email_and_treats_wildcards_literally(repo):
    assert "email" not in repo.search_users(1, "Sara")[0]
    assert repo.search_users(1, "%%") == []
    assert [u["full_name"] for u in repo.search_users(1, "r_1")] == ["Omar_1"]


def test_search_by_handle_is_exact(repo):
    assert repo.search_users(1, "@S")[0]["handle"] == "s"
    assert repo.search_users(1, "@") == []
    assert repo.search_users(1, "@%") == []
    assert "handle" not in repo.search_users(1, "Sara")[0]
    assert repo.my_handle(1) == "a"


@pytest.fixture()
def client(monkeypatch):
    sent = []

    class Friends:
        def send_request(self, a, b): return b == 2
        def accept(self, a, b): return True
        def decline(self, a, b): return True
        def cancel(self, a, b): return True
        def remove(self, a, b): return True
        def friend_email(self, a, b): return "s@x.com" if b == 2 else None
        def my_handle(self, a): return "a"
        def pending(self, a): return [{"user_id": 3, "full_name": "Omar"}], []
        def friends(self, a, q=""): return [{"user_id": 2, "full_name": "Sara", "handle": "s"}]
        def search_users(self, a, term): return [{"user_id": 4, "full_name": "Mona", "relation": "none"}]

    class Workspaces:
        def get_by_user(self, uid):
            return [{"workspace_id": 9, "workspace_name": "Lab", "role": "Owner"}]

        def add_member(self, *args):
            sent.append(("member",) + args)
            return True, "Member added successfully."

    monkeypatch.setattr(community, "FriendRepository", Friends)
    monkeypatch.setattr(community.RepositoryFactory, "get_repository", lambda name: Workspaces())
    monkeypatch.setattr(community, "notify", lambda user, *a: sent.append(("notify", user)))
    test_client = application.app.test_client()
    with test_client.session_transaction() as session:
        session["user_id"], session["user_name"] = 1, "Ahmed"
    test_client.sent = sent
    return test_client


def test_page_needs_login_and_lists_everything(client):
    assert application.app.test_client().get("/community").status_code == 302
    html = client.get("/community?find=mo").get_data(as_text=True)
    for text in ("Mona", "Add Friend", "Omar", "Accept", "Sara"):
        assert text in html
    assert "add-to-workspace" not in html


def test_actions_notify_the_right_user(client):
    client.post("/community/request", data={"user_id": 2})
    client.post("/community/respond", data={"user_id": 3, "action": "accept"})
    client.post("/community/respond", data={"user_id": 4, "action": "decline"})
    client.post("/community/cancel", data={"user_id": 4})
    client.post("/community/remove", data={"user_id": 4})
    assert client.sent == [("notify", 2), ("notify", 3)]


def test_only_a_friend_can_be_added_to_a_workspace(client):
    client.post("/community/add-to-workspace", data={"user_id": 5, "workspace_id": 9})
    assert client.sent == []
    client.post("/community/add-to-workspace",
                data={"user_id": 2, "workspace_id": 9, "role": "Guest"})
    assert client.sent == [("member", 9, 1, "s@x.com", "Guest"), ("notify", 2)]


def test_a_failing_notification_does_not_fail_the_request(client, monkeypatch):
    def broken(*args):
        raise RuntimeError("Invalid column name 'Type'")

    monkeypatch.setattr(community, "notify", broken)
    assert client.post("/community/request", data={"user_id": 2}).status_code == 302
