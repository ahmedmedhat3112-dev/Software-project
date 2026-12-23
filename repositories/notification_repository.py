from models.Phase5Models import Notification
from repositories.base_repository import BaseRepository


class NotificationRepository(BaseRepository):

    def create(self, user_id, type_, message, link_url=None, ref_key=None):
        """Returns the new id, or None when ref_key was already used (dedupe)."""
        with self.cursor(commit=True) as cur:
            if ref_key is not None:
                cur.execute(
                    "SELECT COUNT(*) FROM Notifications WHERE UserID = ? AND RefKey = ?",
                    (user_id, ref_key),
                )
                if cur.fetchone()[0]:
                    return None
            cur.execute(
                "INSERT INTO Notifications (UserID, Type, Message, LinkUrl, RefKey) "
                "OUTPUT INSERTED.NotificationID VALUES (?, ?, ?, ?, ?)",
                (user_id, type_, message, link_url, ref_key),
            )
            return cur.fetchone()[0]

    def mark_email_sent(self, notification_id):
        with self.cursor(commit=True) as cur:
            cur.execute("UPDATE Notifications SET EmailSent = 1 WHERE NotificationID = ?",
                        (notification_id,))

    def unread_count(self, user_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM Notifications WHERE UserID = ? AND IsRead = 0",
                (user_id,),
            )
            return cur.fetchone()[0]

    def list_for_user(self, user_id, limit=50):
        with self.cursor() as cur:
            cur.execute(
                "SELECT TOP (?) NotificationID, UserID, Type, Message, LinkUrl, IsRead, "
                "CreatedAt FROM Notifications WHERE UserID = ? ORDER BY NotificationID DESC",
                (limit, user_id),
            )
            return [Notification(r[0], r[1], r[2], r[3], r[4], bool(r[5]), r[6])
                    for r in cur.fetchall()]

    def mark_read(self, notification_id, user_id):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "UPDATE Notifications SET IsRead = 1 WHERE NotificationID = ? AND UserID = ?",
                (notification_id, user_id),
            )
            return cur.rowcount > 0

    def mark_all_read(self, user_id):
        with self.cursor(commit=True) as cur:
            cur.execute("UPDATE Notifications SET IsRead = 1 WHERE UserID = ? AND IsRead = 0",
                        (user_id,))
            return cur.rowcount

    def get_due_assignments(self, horizon):
        """Open tasks due before `horizon`, one row per assignee."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT T.TaskID, T.TaskCode, T.Title, T.DueDate, C.BoardID,
                       C.ColumnName, TA.UserID
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                INNER JOIN TaskAssignees TA ON TA.TaskID = T.TaskID
                WHERE T.DueDate IS NOT NULL AND T.DueDate <= ?
                  AND LOWER(C.ColumnName) <> 'done'
                """,
                (horizon,),
            )
            return [{"task_id": r[0], "task_code": r[1], "title": r[2],
                     "due_date": r[3], "board_id": r[4], "column_name": r[5],
                     "user_id": r[6]} for r in cur.fetchall()]
