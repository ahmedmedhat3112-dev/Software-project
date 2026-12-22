from models.Phase5Models import Comment
from repositories.base_repository import BaseRepository


class CommentRepository(BaseRepository):
 
    def add(self, task_id, author_id, body, parent_id=None):
        with self.cursor(commit=True) as cur:
            if parent_id is not None:
                cur.execute(
                    "SELECT COUNT(*) FROM TaskComments WHERE CommentID = ? AND TaskID = ?",
                    (parent_id, task_id),
                )
                if cur.fetchone()[0] == 0:
                    return None
            cur.execute(
                "INSERT INTO TaskComments (TaskID, ParentCommentID, AuthorID, Body) "
                "OUTPUT INSERTED.CommentID VALUES (?, ?, ?, ?)",
                (task_id, parent_id, author_id, body),
            )
            comment_id = cur.fetchone()[0]
        return comment_id
 
    def get_for_task(self, task_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT C.CommentID, C.TaskID, C.AuthorID, U.FullName, C.Body,
                       C.ParentCommentID, C.CreatedAt
                FROM TaskComments C
                INNER JOIN Users U ON U.UserID = C.AuthorID
                WHERE C.TaskID = ?
                ORDER BY C.CreatedAt, C.CommentID
                """,
                (task_id,),
            )
            return [Comment(r[0], r[1], r[2], r[3], r[4], r[5], r[6])
                    for r in cur.fetchall()]
 
    def counts_for_board(self, board_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT K.TaskID, COUNT(*) FROM TaskComments K
                INNER JOIN TaskCards T ON T.TaskID = K.TaskID
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ? GROUP BY K.TaskID
                """,
                (board_id,),
            )
            return {r[0]: r[1] for r in cur.fetchall()}