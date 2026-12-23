from models.Phase5Models import Label
from repositories.base_repository import BaseRepository


class LabelRepository(BaseRepository):

    def create(self, board_id, name, color):
        """Returns Label, or None if the name already exists on this board."""
        with self.cursor(commit=True) as cur:
            cur.execute(
                "SELECT COUNT(*) FROM Labels WHERE BoardID = ? AND Name = ?",
                (board_id, name),
            )
            if cur.fetchone()[0]:
                return None
            cur.execute(
                "INSERT INTO Labels (BoardID, Name, Color) OUTPUT INSERTED.LabelID "
                "VALUES (?, ?, ?)",
                (board_id, name, color),
            )
            label_id = cur.fetchone()[0]
        return Label(label_id, board_id, name, color)

    def get_for_board(self, board_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT LabelID, BoardID, Name, Color FROM Labels "
                "WHERE BoardID = ? ORDER BY Name",
                (board_id,),
            )
            return [Label(*r) for r in cur.fetchall()]

    def get(self, label_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT LabelID, BoardID, Name, Color FROM Labels WHERE LabelID = ?",
                (label_id,),
            )
            r = cur.fetchone()
        return Label(*r) if r else None

    def delete(self, label_id):
        with self.cursor(commit=True) as cur:
            cur.execute("DELETE FROM Labels WHERE LabelID = ?", (label_id,))
            return cur.rowcount > 0

    def get_task_label_map(self, board_id):
        """{task_id: [Label, ...]} for all tasks of a board."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT TL.TaskID, L.LabelID, L.BoardID, L.Name, L.Color
                FROM TaskLabels TL
                INNER JOIN Labels L ON L.LabelID = TL.LabelID
                WHERE L.BoardID = ?
                ORDER BY L.Name
                """,
                (board_id,),
            )
            result = {}
            for r in cur.fetchall():
                result.setdefault(r[0], []).append(Label(r[1], r[2], r[3], r[4]))
            return result

    def set_task_labels(self, task_id, board_id, label_ids):
        """Replace the labels of a task (only labels of the same board)."""
        with self.cursor(commit=True) as cur:
            cur.execute("DELETE FROM TaskLabels WHERE TaskID = ?", (task_id,))
            for label_id in label_ids:
                cur.execute(
                    "INSERT INTO TaskLabels (TaskID, LabelID) "
                    "SELECT ?, LabelID FROM Labels WHERE LabelID = ? AND BoardID = ?",
                    (task_id, label_id, board_id),
                )
