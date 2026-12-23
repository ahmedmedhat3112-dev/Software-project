"""Read helpers and the atomic task move used by FR-14 / FR-16 / FR-20."""
from repositories.base_repository import BaseRepository

from services.permissions import MANAGER_ROLES


class BoardQueryRepository(BaseRepository):

    def get_access(self, user_id, board_id):
        """Board info + the user's workspace role, or None if no access."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT B.BoardID, B.WorkspaceID, B.BoardName, B.Visibility,
                       B.CreatedBy, WM.Role
                FROM Boards B
                INNER JOIN WorkspaceMembers WM ON WM.WorkspaceID = B.WorkspaceID
                WHERE B.BoardID = ? AND WM.UserID = ?
                  AND (B.Visibility = 'Public' OR B.CreatedBy = ?)
                """,
                (board_id, user_id, user_id),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return {
            "board_id": row[0], "workspace_id": row[1], "board_name": row[2],
            "visibility": row[3], "created_by": row[4], "role": row[5],
            "is_manager": row[5] in MANAGER_ROLES,
        }

    def get_task_context(self, task_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT T.TaskID, T.Title, T.TaskCode, T.Priority, T.Version,
                       T.ColumnID, C.ColumnName, C.BoardID
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE T.TaskID = ?
                """,
                (task_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return {
            "task_id": row[0], "title": row[1], "task_code": row[2],
            "priority": row[3], "version": row[4], "column_id": row[5],
            "column_name": row[6], "board_id": row[7],
        }

    def get_column(self, column_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT ColumnID, BoardID, ColumnName, WIPLimit, Color "
                "FROM KanbanColumns WHERE ColumnID = ?",
                (column_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return {"column_id": row[0], "board_id": row[1], "column_name": row[2],
                "wip_limit": row[3], "color": row[4]}

    def get_columns(self, board_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT ColumnID, ColumnName, Position, WIPLimit "
                "FROM KanbanColumns WHERE BoardID = ? ORDER BY Position",
                (board_id,),
            )
            return [{"column_id": r[0], "column_name": r[1], "position": r[2],
                     "wip_limit": r[3]} for r in cur.fetchall()]

    def get_board_tasks(self, board_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT T.TaskID, T.TaskCode, T.Title, T.Description, T.Priority,
                       T.DueDate, T.Version, T.CreatedAt, T.ColumnID, C.ColumnName
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ?
                ORDER BY T.TaskID
                """,
                (board_id,),
            )
            return [{
                "task_id": r[0], "task_code": r[1], "title": r[2],
                "description": r[3], "priority": r[4], "due_date": r[5],
                "version": r[6], "created_at": r[7], "column_id": r[8],
                "column_name": r[9],
            } for r in cur.fetchall()]

    def get_board_assignees(self, board_id):
        """{task_id: [{id, name}]} for every task of the board."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT TA.TaskID, U.UserID, U.FullName
                FROM TaskAssignees TA
                INNER JOIN Users U ON U.UserID = TA.UserID
                INNER JOIN TaskCards T ON T.TaskID = TA.TaskID
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ?
                """,
                (board_id,),
            )
            result = {}
            for task_id, user_id, name in cur.fetchall():
                result.setdefault(task_id, []).append({"id": user_id, "name": name})
            return result

    def get_workspace_members(self, workspace_id):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT U.UserID, U.FullName, U.Email, WM.Role
                FROM WorkspaceMembers WM
                INNER JOIN Users U ON U.UserID = WM.UserID
                WHERE WM.WorkspaceID = ?
                ORDER BY U.FullName
                """,
                (workspace_id,),
            )
            return [{"user_id": r[0], "full_name": r[1], "email": r[2],
                     "role": r[3]} for r in cur.fetchall()]

    def get_board_for_column(self, column_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT BoardID FROM KanbanColumns WHERE ColumnID = ?",
                (column_id,),
            )
            row = cur.fetchone()
        return row[0] if row else None

    def find_board_id(self, workspace_id, board_name):
        with self.cursor() as cur:
            cur.execute(
                "SELECT BoardID FROM Boards WHERE WorkspaceID = ? AND BoardName = ?",
                (workspace_id, board_name),
            )
            row = cur.fetchone()
        return row[0] if row else None

    def find_latest_task_id(self, column_id, title):
        with self.cursor() as cur:
            cur.execute(
                "SELECT TOP 1 TaskID FROM TaskCards "
                "WHERE ColumnID = ? AND Title = ? ORDER BY TaskID DESC",
                (column_id, title),
            )
            row = cur.fetchone()
        return row[0] if row else None

    def get_user_email(self, user_id):
        with self.cursor() as cur:
            cur.execute("SELECT Email, FullName FROM Users WHERE UserID = ?", (user_id,))
            row = cur.fetchone()
        return {"email": row[0], "full_name": row[1]} if row else None

    def move_task(self, task_id, to_column_id, expected_version, allow_override):
        """FR-14: one transaction = lock row, check version, check WIP, update.

        Returns (status, data) where status is one of:
        ok | not_found | bad_column | conflict | wip_full
        """
        with self.cursor(commit=True) as cur:
            cur.execute(
                """
                SELECT T.ColumnID, T.Version, C.BoardID
                FROM TaskCards T WITH (UPDLOCK, ROWLOCK)
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE T.TaskID = ?
                """,
                (task_id,),
            )
            current = cur.fetchone()
            if current is None:
                return "not_found", {}
            from_column, version, board_id = current

            cur.execute(
                "SELECT BoardID, WIPLimit FROM KanbanColumns WHERE ColumnID = ?",
                (to_column_id,),
            )
            target = cur.fetchone()
            if target is None or target[0] != board_id:
                return "bad_column", {}

            if version != expected_version:
                return "conflict", {"current_version": version,
                                    "current_column_id": from_column}

            if from_column == to_column_id:
                return "ok", {"from_column_id": from_column,
                              "new_version": version, "moved": False}

            wip_limit = target[1]
            if wip_limit is not None:
                cur.execute(
                    "SELECT COUNT(*) FROM TaskCards WHERE ColumnID = ?",
                    (to_column_id,),
                )
                count = cur.fetchone()[0]
                if count >= wip_limit and not allow_override:
                    return "wip_full", {"count": count, "limit": wip_limit}

            cur.execute(
                "UPDATE TaskCards SET ColumnID = ?, Version = Version + 1 "
                "WHERE TaskID = ? AND Version = ?",
                (to_column_id, task_id, expected_version),
            )
            if cur.rowcount == 0:
                return "conflict", {"current_version": version,
                                    "current_column_id": from_column}
            return "ok", {"from_column_id": from_column,
                          "new_version": expected_version + 1, "moved": True}

    def update_task(self, task_id, title, description, priority, due_date,
                    expected_version):
        """Edit a card. False when someone else changed it first."""
        with self.cursor(commit=True) as cur:
            cur.execute(
                "UPDATE TaskCards SET Title = ?, Description = ?, Priority = ?, "
                "DueDate = ?, Version = Version + 1 "
                "WHERE TaskID = ? AND Version = ?",
                (title, description, priority, due_date, task_id, expected_version),
            )
            return cur.rowcount > 0

    def delete_task(self, task_id, expected_version):
        """Subtasks, comments, attachments and assignees go with it (cascade)."""
        with self.cursor(commit=True) as cur:
            cur.execute("DELETE FROM TaskCards WHERE TaskID = ? AND Version = ?",
                        (task_id, expected_version))
            return cur.rowcount > 0

    def get_task(self, task_id):
        with self.cursor() as cur:
            cur.execute(
                "SELECT Title, Description, Priority, DueDate FROM TaskCards "
                "WHERE TaskID = ?",
                (task_id,),
            )
            r = cur.fetchone()
        if r is None:
            return None
        return {"title": r[0], "description": r[1], "priority": r[2], "due_date": r[3]}

