"""FR-13: threaded comments, @mentions and notifications."""
import pytest

from conftest import ACCESS_MANAGER, patch_repo
from models.Phase5Models import Comment
from repositories.comment_repository import CommentRepository
from services import notification_service, realtime_service


@pytest.fixture()
def comments(monkeypatch, qrepo, audit_log, notif_repo, login):
    repo = patch_repo(monkeypatch, CommentRepository)
    repo.add.return_value = 77
    repo.get_for_task.return_value = [
        Comment(1, 11, 1, "Ahmed", "**hi** <b>x</b>", None),
        Comment(2, 11, 2, "Zeyad", "reply", 1)]
    return repo


def test_post_comment_and_notify_mentioned_member(client, comments, notif_repo):
    r = client.post("/api/task/11/comments", json={"body": "@zeyadyasser please review"})
    assert r.status_code == 201 and r.json["comment_id"] == 77
    args = notif_repo.create.call_args[0]
    assert args[0] == 2 and args[1] == "mention" and "KBN-11" in args[2]
    assert args[3].endswith("#comment-77")


def test_author_is_not_notified_about_own_mention(client, comments, notif_repo):
    client.post("/api/task/11/comments", json={"body": "note to self @ahmed"})
    notif_repo.create.assert_not_called()


def test_unknown_handle_gives_a_warning_not_an_error(client, comments, notif_repo):
    r = client.post("/api/task/11/comments", json={"body": "ping @ghost"})
    assert r.status_code == 201 and "No member matches @ghost." in r.json["warnings"]


def test_mention_of_user_without_private_board_access_is_suppressed(client, comments, qrepo, notif_repo):
    qrepo.get_access.return_value = dict(ACCESS_MANAGER, visibility="Private", created_by=1)
    r = client.post("/api/task/11/comments", json={"body": "@zeyadyasser look"})
    notif_repo.create.assert_not_called()
    assert any("no access" in w for w in r.json["warnings"])


def test_email_is_skipped_when_mentioned_user_is_viewing_the_card(client, comments, notif_repo, monkeypatch):
    sent = []
    monkeypatch.setattr(notification_service, "email_enabled", lambda: True)
    monkeypatch.setattr(notification_service.threading.Thread, "start", lambda self: sent.append(self))
    realtime_service.mark_viewing(11, 2)
    client.post("/api/task/11/comments", json={"body": "@zeyadyasser hi"})
    assert sent == []
    realtime_service.unmark_viewing(11, 2)
    client.post("/api/task/11/comments", json={"body": "@zeyadyasser hi again"})
    assert len(sent) == 1


@pytest.mark.parametrize("body", ["", "  ", "x" * 4001])
def test_invalid_comment_bodies(client, comments, body):
    assert client.post("/api/task/11/comments", json={"body": body}).status_code == 400


def test_reply_to_unknown_parent_is_404(client, comments):
    comments.add.return_value = None
    assert client.post("/api/task/11/comments", json={"body": "x", "parent_id": 5}).status_code == 404


def test_invalid_parent_id_is_400(client, comments):
    assert client.post("/api/task/11/comments", json={"body": "x", "parent_id": "abc"}).status_code == 400


def test_list_returns_nested_sanitised_thread(client, comments):
    thread = client.get("/api/task/11/comments").json["comments"]
    assert len(thread) == 1 and thread[0]["replies"][0]["comment_id"] == 2
    assert "<strong>hi</strong>" in thread[0]["html"] and "<b>x</b>" not in thread[0]["html"]


def test_member_typeahead_filters_by_query(client, comments):
    names = [m["name"] for m in client.get("/api/board/5/members?q=zey").json["members"]]
    assert names == ["Zeyad Yasser", "Zeyad Mostafa"]


def test_typeahead_on_private_board_only_shows_the_creator(client, comments, qrepo):
    qrepo.get_access.return_value = dict(ACCESS_MANAGER, visibility="Private", created_by=1)
    assert [m["id"] for m in client.get("/api/board/5/members").json["members"]] == [1]
