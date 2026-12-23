"""Repository layer against a scripted FakeDB (no SQL Server needed)."""
from datetime import datetime

import pytest

from repositories.attachment_repository import AttachmentRepository
from repositories.audit_repository import AuditRepository, GENESIS_HASH
from repositories.board_query_repository import BoardQueryRepository
from repositories.comment_repository import CommentRepository
from repositories.label_repository import LabelRepository
from repositories.notification_repository import NotificationRepository
from repositories.subtask_repository import SubtaskRepository

NOW = datetime(2026, 12, 5, 12, 0)


# ------------------------------------------------------------- subtasks ---
def test_subtask_add_uses_next_position_and_commits(fake_db):
    fake_db.on("MAX(Position)", [(4,)]).on("INSERT INTO Subtasks", [(77,)])
    sub = SubtaskRepository().add(11, "Write docs")
    assert (sub.subtask_id, sub.position, sub.is_completed) == (77, 4, False)
    assert fake_db.commits == 1


def test_subtask_queries(fake_db):
    fake_db.on("FROM Subtasks WHERE TaskID", [(1, 11, "a", 1, 1), (2, 11, "b", 0, 2)])
    fake_db.on("GROUP BY S.TaskID", [(11, 1, 2), (12, None, 3)])
    repo = SubtaskRepository()
    assert [s.is_completed for s in repo.get_for_task(11)] == [True, False]
    assert repo.get_for_board(5) == {11: (1, 2), 12: (0, 3)}


def test_subtask_get_set_delete(fake_db):
    fake_db.on("WHERE SubtaskID = ?", [(1, 11, "a", 0, 1)], rowcount=1)
    repo = SubtaskRepository()
    assert repo.get(1).title == "a"
    assert repo.set_completed(1, True) is True
    assert repo.delete(1) is True
    assert ("UPDATE Subtasks" in fake_db.sql()[1]) and fake_db.executed[1][1] == (1, 1)


def test_subtask_get_missing(fake_db):
    assert SubtaskRepository().get(404) is None


# ---------------------------------------------------------------- audit ---
def test_audit_append_chains_to_previous_hash(fake_db):
    fake_db.on("SELECT TOP 1 EntryHash", [("abc",)])
    seen = []
    result = AuditRepository().append(5, 1, "CARD_MOVED", "task", 11, None, "x", NOW,
                                      lambda prev: seen.append(prev) or "newhash")
    assert seen == ["abc"] and result == "newhash"
    insert = [e for e in fake_db.executed if e[0].startswith("INSERT")][0]
    assert insert[1][-2:] == ("abc", "newhash") and fake_db.commits == 1


def test_audit_first_entry_uses_genesis_hash(fake_db):
    seen = []
    AuditRepository().append(5, 1, "E", "t", 1, None, None, NOW,
                             lambda prev: seen.append(prev) or "h")
    assert seen == [GENESIS_HASH]


def test_audit_has_no_mutating_api():
    names = {n for n in dir(AuditRepository) if not n.startswith("_")}
    assert not {n for n in names if n.startswith(("update", "delete", "remove"))}


def test_audit_listing_with_filter_and_ascending(fake_db):
    row = (1, 5, 1, "Ahmed", "CARD_MOVED", "task", 11, None, "x", NOW, "p", "h")
    fake_db.on("FROM ActivityLogs", [row])
    repo = AuditRepository()
    assert repo.list_recent(5, event_type="CARD_MOVED")[0].event_type == "CARD_MOVED"
    assert "L.EventType = ?" in fake_db.sql()[0]
    assert len(repo.list_all_ascending(5)) == 1


# --------------------------------------------------------- notifications ---
def test_notification_create_and_dedupe(fake_db):
    fake_db.on("SELECT COUNT(*) FROM Notifications", [(0,)]).on("INSERT INTO Notifications", [(9,)])
    assert NotificationRepository().create(1, "x", "hi", "/l", ref_key="k") == 9
    fake_db.rules.clear()
    fake_db.on("SELECT COUNT(*) FROM Notifications", [(1,)])
    assert NotificationRepository().create(1, "x", "hi", ref_key="k") is None


def test_notification_create_without_ref_key_skips_dedupe(fake_db):
    fake_db.on("INSERT INTO Notifications", [(3,)])
    assert NotificationRepository().create(1, "x", "hi") == 3
    assert not any("COUNT" in s for s in fake_db.sql())


def test_notification_reads_and_updates(fake_db):
    fake_db.on("COUNT(*) FROM Notifications WHERE UserID = ? AND IsRead", [(4,)])
    fake_db.on("SELECT TOP (?)", [(1, 1, "t", "m", None, 0, NOW)])
    fake_db.on("UPDATE Notifications", rowcount=1)
    repo = NotificationRepository()
    assert repo.unread_count(1) == 4
    assert repo.list_for_user(1)[0].is_read is False
    assert repo.mark_read(1, 1) is True
    assert repo.mark_all_read(1) == 1
    repo.mark_email_sent(1)
    assert fake_db.commits == 3


def test_due_assignments_mapping(fake_db):
    fake_db.on("TaskAssignees", [(11, "KBN-11", "Fix", NOW, 5, "To Do", 2)])
    rows = NotificationRepository().get_due_assignments(NOW)
    assert rows[0]["user_id"] == 2 and rows[0]["task_code"] == "KBN-11"


# ------------------------------------------------------------- comments ---
def test_comment_add_root_and_reply(fake_db):
    fake_db.on("INSERT INTO TaskComments", [(50,)]).on("SELECT COUNT(*)", [(1,)])
    repo = CommentRepository()
    assert repo.add(11, 1, "hi") == 50
    assert repo.add(11, 1, "re", parent_id=50) == 50


def test_comment_reply_to_foreign_parent_rejected(fake_db):
    fake_db.on("SELECT COUNT(*)", [(0,)])
    assert CommentRepository().add(11, 1, "x", parent_id=999) is None


def test_comment_listing_and_counts(fake_db):
    fake_db.on("FROM TaskComments C", [(1, 11, 1, "Ahmed", "b", None, NOW)])
    fake_db.on("GROUP BY K.TaskID", [(11, 3)])
    repo = CommentRepository()
    assert repo.get_for_task(11)[0].author_name == "Ahmed"
    assert repo.counts_for_board(5) == {11: 3}


# --------------------------------------------------------------- labels ---
def test_label_create_duplicate_and_new(fake_db):
    fake_db.on_seq("SELECT COUNT(*) FROM Labels", [[(1,)], [(0,)]]).on("INSERT INTO Labels", [(8,)])
    repo = LabelRepository()
    assert repo.create(5, "bug", "#f00") is None
    assert repo.create(5, "bug", "#f00").label_id == 8


def test_label_queries(fake_db):
    fake_db.on("FROM TaskLabels TL", [(11, 1, 5, "bug", "#f00"), (11, 2, 5, "ui", "#00f")])
    fake_db.on("FROM Labels WHERE LabelID", [(1, 5, "bug", "#f00")])
    fake_db.on("FROM Labels WHERE BoardID", [(1, 5, "bug", "#f00")])
    repo = LabelRepository()
    assert [l.name for l in repo.get_task_label_map(5)[11]] == ["bug", "ui"]
    assert repo.get(1).name == "bug" and repo.get_for_board(5)[0].color == "#f00"
    assert repo.delete(1) is True


def test_label_get_missing(fake_db):
    assert LabelRepository().get(1) is None


def test_set_task_labels_replaces_and_scopes_to_board(fake_db):
    LabelRepository().set_task_labels(11, 5, [1, 2])
    sql = fake_db.sql()
    assert sql[0].startswith("DELETE FROM TaskLabels") and len(sql) == 3
    assert "AND BoardID = ?" in sql[1] and fake_db.executed[1][1] == (11, 1, 5)


# ---------------------------------------------------------- attachments ---
def test_attachment_roundtrip(fake_db):
    fake_db.on("INSERT INTO TaskAttachments", [(4,)])
    fake_db.on("FROM TaskAttachments WHERE", [(4, 11, "a.png", "s", "image/png", 10, "h", 1, NOW)])
    fake_db.on("GROUP BY A.TaskID", [(11, 2)])
    repo = AttachmentRepository()
    assert repo.add(11, "a.png", "s", "image/png", 10, "h", 1).attachment_id == 4
    assert repo.get(4).file_name == "a.png"
    assert len(repo.get_for_task(11)) == 1
    assert repo.counts_for_board(5) == {11: 2}
    assert repo.delete(4) is True


def test_attachment_get_missing(fake_db):
    assert AttachmentRepository().get(1) is None


# ------------------------------------------------------ board queries ---
def test_get_access_roles(fake_db):
    fake_db.on("FROM Boards B", [(5, 9, "S1", "Public", 1, "Admin")])
    access = BoardQueryRepository().get_access(1, 5)
    assert access["is_manager"] is True and access["workspace_id"] == 9
    fake_db.rules.clear()
    fake_db.on("FROM Boards B", [(5, 9, "S1", "Public", 1, "Member")])
    assert BoardQueryRepository().get_access(1, 5)["is_manager"] is False


def test_get_access_denied(fake_db):
    assert BoardQueryRepository().get_access(1, 5) is None


def test_simple_lookups(fake_db):
    fake_db.on("T.TaskID, T.Title, T.TaskCode", [(11, "Fix", "KBN-11", "High", 3, 2, "To Do", 5)])
    fake_db.on("SELECT ColumnID, BoardID, ColumnName", [(2, 5, "To Do", 3, "#fff")])
    fake_db.on("SELECT ColumnID, ColumnName, Position", [(2, "To Do", 1, 3)])
    fake_db.on("T.Description", [(11, "KBN-11", "Fix", "d", "High", NOW, 3, NOW, 2, "To Do")])
    fake_db.on("TaskAssignees TA", [(11, 1, "Ahmed"), (11, 2, "Zeyad")])
    fake_db.on("FROM WorkspaceMembers WM", [(1, "Ahmed", "a@x", "Owner")])
    fake_db.on("SELECT BoardID FROM KanbanColumns", [(5,)])
    fake_db.on("SELECT BoardID FROM Boards", [(5,)])
    fake_db.on("SELECT TOP 1 TaskID", [(11,)])
    fake_db.on("SELECT Email, FullName", [("a@x", "Ahmed")])
    repo = BoardQueryRepository()
    assert repo.get_task_context(11)["board_id"] == 5
    assert repo.get_column(2)["wip_limit"] == 3
    assert repo.get_columns(5)[0]["position"] == 1
    assert repo.get_board_tasks(5)[0]["column_name"] == "To Do"
    assert [a["name"] for a in repo.get_board_assignees(5)[11]] == ["Ahmed", "Zeyad"]
    assert repo.get_workspace_members(9)[0]["role"] == "Owner"
    assert repo.get_board_for_column(2) == 5 and repo.find_board_id(9, "S1") == 5
    assert repo.find_latest_task_id(2, "Fix") == 11
    assert repo.get_user_email(1) == {"email": "a@x", "full_name": "Ahmed"}


def test_lookups_return_none_when_missing(fake_db):
    repo = BoardQueryRepository()
    assert repo.get_task_context(1) is None and repo.get_column(1) is None
    assert repo.get_board_for_column(1) is None and repo.find_board_id(1, "x") is None
    assert repo.find_latest_task_id(1, "x") is None and repo.get_user_email(1) is None


# --------------------------------------------------------------- move ---
def _move_db(fake_db, *, task=(2, 3, 5), target=(5, 3), count=0, updated=1):
    if task:
        fake_db.on("WITH (UPDLOCK, ROWLOCK)", [task])
    if target:
        fake_db.on("SELECT BoardID, WIPLimit", [target])
    fake_db.on("SELECT COUNT(*) FROM TaskCards", [(count,)])
    fake_db.on("UPDATE TaskCards", rowcount=updated)


def test_move_ok_bumps_version(fake_db):
    _move_db(fake_db)
    assert BoardQueryRepository().move_task(11, 3, 3, False) == (
        "ok", {"from_column_id": 2, "new_version": 4, "moved": True})
    assert fake_db.commits == 1


def test_move_task_not_found(fake_db):
    _move_db(fake_db, task=None)
    assert BoardQueryRepository().move_task(11, 3, 3, False)[0] == "not_found"


@pytest.mark.parametrize("target", [None, (99, 3)])
def test_move_bad_column(fake_db, target):
    _move_db(fake_db, target=target)
    assert BoardQueryRepository().move_task(11, 3, 3, False)[0] == "bad_column"


def test_move_stale_version_conflicts(fake_db):
    _move_db(fake_db)
    status, data = BoardQueryRepository().move_task(11, 3, 2, False)
    assert status == "conflict" and data["current_version"] == 3
    assert not any(s.startswith("UPDATE") for s in fake_db.sql())


def test_move_same_column_is_noop(fake_db):
    _move_db(fake_db)
    status, data = BoardQueryRepository().move_task(11, 2, 3, False)
    assert status == "ok" and data["moved"] is False


def test_move_wip_full_and_override(fake_db):
    _move_db(fake_db, count=3)
    assert BoardQueryRepository().move_task(11, 3, 3, False) == (
        "wip_full", {"count": 3, "limit": 3})
    assert BoardQueryRepository().move_task(11, 3, 3, True)[0] == "ok"


def test_move_without_wip_limit_skips_count(fake_db):
    _move_db(fake_db, target=(5, None))
    assert BoardQueryRepository().move_task(11, 3, 3, False)[0] == "ok"
    assert not any("COUNT" in s for s in fake_db.sql())


def test_move_lost_race_reports_conflict(fake_db):
    _move_db(fake_db, updated=0)
    assert BoardQueryRepository().move_task(11, 3, 3, False)[0] == "conflict"


def test_transaction_rolls_back_on_error(fake_db, monkeypatch):
    fake_db.on("INSERT INTO Subtasks", [])      # fetchone() -> None -> TypeError
    fake_db.on("MAX(Position)", [(1,)])
    with pytest.raises(TypeError):
        SubtaskRepository().add(11, "x")
    assert fake_db.rollbacks == 1 and fake_db.commits == 0
