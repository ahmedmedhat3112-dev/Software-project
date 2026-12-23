from models.Phase5Models import Subtask
from repositories.base_repository import BaseRepository


class SubtaskRepository(BaseRepository):

    def add(self, task_id, title):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "SELECT COALESCE(MAX(Position), 0) + 1 FROM Subtasks WHERE TaskID = ?",
                (task_id,),
            )
            position = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO Subtasks (TaskID, Title, Position) "
                "OUTPUT INSERTED.SubtaskID VALUES (?, ?, ?)",
                (task_id, title, position),
            )
            subtask_id = cur.fetchone()[0]
        return Subtask(subtask_id, task_id, title, False, position)

    def get_for_task(self, task_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT SubtaskID, TaskID, Title, IsCompleted, Position "
                "FROM Subtasks WHERE TaskID = ? ORDER BY Position, SubtaskID",
                (task_id,),
            )
            return [Subtask(r[0], r[1], r[2], bool(r[3]), r[4]) for r in cur.fetchall()]

    def get_for_board(self, board_id):
        """{task_id: (done, total)} for the whole board in one query."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT S.TaskID, SUM(CASE WHEN S.IsCompleted = 1 THEN 1 ELSE 0 END),
                       COUNT(*)
                FROM Subtasks S
                INNER JOIN TaskCards T ON T.TaskID = S.TaskID
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ?
                GROUP BY S.TaskID
                """,
                (board_id,),
            )
            return {r[0]: (int(r[1] or 0), int(r[2])) for r in cur.fetchall()}

    def get(self, subtask_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT SubtaskID, TaskID, Title, IsCompleted, Position "
                "FROM Subtasks WHERE SubtaskID = ?",
                (subtask_id,),
            )
            r = cur.fetchone()
        return Subtask(r[0], r[1], r[2], bool(r[3]), r[4]) if r else None

    def set_completed(self, subtask_id, completed):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "UPDATE Subtasks SET IsCompleted = ? WHERE SubtaskID = ?",
                (1 if completed else 0, subtask_id),
            )
            return cur.rowcount > 0

    def delete(self, subtask_id):
        with self.cursor(commit=True) as cur:
            cur.execute("DELETE FROM Subtasks WHERE SubtaskID = ?", (subtask_id,))
            return cur.rowcount > 0
