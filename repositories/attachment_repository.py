from models.Phase5Models import Attachment
from repositories.base_repository import BaseRepository

_COLUMNS = ("AttachmentID, TaskID, FileName, StoredName, ContentType, "
            "SizeBytes, Sha256, UploadedBy, UploadedAt")


def _row(r):
    return Attachment(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8])


class AttachmentRepository(BaseRepository):

    def add(self, task_id, file_name, stored_name, content_type, size, sha256, user_id):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO TaskAttachments (TaskID, FileName, StoredName, ContentType, "
                "SizeBytes, Sha256, UploadedBy) OUTPUT INSERTED.AttachmentID "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (task_id, file_name, stored_name, content_type, size, sha256, user_id),
            )
            attachment_id = cur.fetchone()[0]
        return Attachment(attachment_id, task_id, file_name, stored_name,
                          content_type, size, sha256, user_id)

    def get_for_task(self, task_id):
        with self.cursor() as cur:
            cur.execute(
                f"SELECT {_COLUMNS} FROM TaskAttachments WHERE TaskID = ? "
                "ORDER BY AttachmentID",
                (task_id,),
            )
            return [_row(r) for r in cur.fetchall()]

    def get(self, attachment_id):
        with self.cursor() as cur:
            cur.execute(
                f"SELECT {_COLUMNS} FROM TaskAttachments WHERE AttachmentID = ?",
                (attachment_id,),
            )
            r = cur.fetchone()
        return _row(r) if r else None

    def counts_for_board(self, board_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT A.TaskID, COUNT(*) FROM TaskAttachments A
                INNER JOIN TaskCards T ON T.TaskID = A.TaskID
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ? GROUP BY A.TaskID
                """,
                (board_id,),
            )
            return {r[0]: r[1] for r in cur.fetchall()}

    def delete(self, attachment_id):
        with self.cursor(commit=True) as cur:
            cur.execute("DELETE FROM TaskAttachments WHERE AttachmentID = ?",
                        (attachment_id,))
            return cur.rowcount > 0
