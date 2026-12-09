
from core.database_singleton import DatabaseSingleton
from models.Board import Board


class BoardRepository:

    DEFAULT_COLUMNS = [
        ("Backlog", "#6c757d", 1, None),
        ("To Do", "#0d6efd", 2, None),
        ("In Progress", "#ffc107", 3, None),
        ("Review", "#0dcaf0", 4, None),
        ("Done", "#198754", 5, None)
    ]

    def __init__(self):
        self.database = DatabaseSingleton()

    def create(self, board, user_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            # Only workspace Owner can create a board
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role = 'Owner'
                """,
                (board.workspace_id, user_id)
            )

            if cursor.fetchone()[0] == 0:
                return False, "Only the Workspace Owner can create boards."

            cursor.execute(
                """
                INSERT INTO Boards
                (
                    WorkspaceID, BoardName, Description,
                    Visibility, TemplateType,
                    SprintStartDate, SprintEndDate,
                    CreatedBy, CreatedAt
                )
                OUTPUT INSERTED.BoardID
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, SYSDATETIME())
                """,
                (
                    board.workspace_id,
                    board.board_name,
                    board.description,
                    board.visibility,
                    board.template_type,
                    board.sprint_start_date,
                    board.sprint_end_date,
                    user_id
                )
            )

            board_id = cursor.fetchone()[0]

            # Add default Kanban columns
            for column in self.DEFAULT_COLUMNS:
                cursor.execute(
                    """
                    INSERT INTO KanbanColumns
                    (BoardID, ColumnName, Color, Position, WIPLimit)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (board_id, *column)
                )

            conn.commit()
            return True, "Board created successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Board Create Error:", e)

            if "UNIQUE" in str(e).upper():
                return False, "A board with this name already exists."

            return False, "Failed to create board."

        finally:
            if conn:
                conn.close()

    def get_by_workspace(self, workspace_id, user_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            # User must be a workspace member
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ? AND UserID = ?
                """,
                (workspace_id, user_id)
            )

            if cursor.fetchone()[0] == 0:
                return []

            cursor.execute(
                """
                SELECT
                    B.BoardID,
                    B.WorkspaceID,
                    B.BoardName,
                    B.Description,
                    B.Visibility,
                    B.TemplateType,
                    B.SprintStartDate,
                    B.SprintEndDate,
                    B.CreatedBy,
                    B.CreatedAt
                FROM Boards B
                WHERE B.WorkspaceID = ?
                AND (
                    B.Visibility = 'Public'
                    OR B.CreatedBy = ?
                )
                ORDER BY B.CreatedAt DESC
                """,
                (workspace_id, user_id)
            )

            return [
                {
                    "board_id": row[0],
                    "workspace_id": row[1],
                    "board_name": row[2],
                    "description": row[3],
                    "visibility": row[4],
                    "template_type": row[5],
                    "sprint_start_date": row[6],
                    "sprint_end_date": row[7],
                    "created_by": row[8],
                    "created_at": row[9]
                }
                for row in cursor.fetchall()
            ]

        finally:
            if conn:
                conn.close()

    def get_by_id(self, board_id, user_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT
                    B.BoardID,
                    B.WorkspaceID,
                    B.BoardName,
                    B.Description,
                    B.Visibility,
                    B.TemplateType,
                    B.SprintStartDate,
                    B.SprintEndDate,
                    B.CreatedBy,
                    B.CreatedAt
                FROM Boards B
                INNER JOIN WorkspaceMembers WM
                    ON B.WorkspaceID = WM.WorkspaceID
                WHERE B.BoardID = ?
                AND WM.UserID = ?
                AND (
                    B.Visibility = 'Public'
                    OR B.CreatedBy = ?
                )
                """,
                (board_id, user_id, user_id)
            )

            row = cursor.fetchone()

            if row is None:
                return None

            board = {
                "board_id": row[0],
                "workspace_id": row[1],
                "board_name": row[2],
                "description": row[3],
                "visibility": row[4],
                "template_type": row[5],
                "sprint_start_date": row[6],
                "sprint_end_date": row[7],
                "created_by": row[8],
                "created_at": row[9],
                "columns": []
            }

            cursor.execute(
                """
                SELECT ColumnID, ColumnName, Color, Position, WIPLimit
                FROM KanbanColumns
                WHERE BoardID = ?
                ORDER BY Position
                """,
                (board_id,)
            )

            board["columns"] = [
                {
                    "column_id": column[0],
                    "column_name": column[1],
                    "color": column[2],
                    "position": column[3],
                    "wip_limit": column[4]
                }
                for column in cursor.fetchall()
            ]

            return board

        finally:
            if conn:
                conn.close()

    def _is_workspace_owner(self, cursor, board_id, user_id):
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM Boards B
            INNER JOIN WorkspaceMembers WM
                ON B.WorkspaceID = WM.WorkspaceID
            WHERE B.BoardID = ?
            AND WM.UserID = ?
            AND WM.Role = 'Owner'
            """,
            (board_id, user_id)
        )

        return cursor.fetchone()[0] > 0

    def add_column(self, board_id, user_id, column_name, color):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            if not self._is_workspace_owner(cursor, board_id, user_id):
                return False, "Only the Workspace Owner can manage columns."

            cursor.execute(
                """
                SELECT ISNULL(MAX(Position), 0) + 1
                FROM KanbanColumns
                WHERE BoardID = ?
                """,
                (board_id,)
            )
            position = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO KanbanColumns
                (BoardID, ColumnName, Color, Position)
                VALUES (?, ?, ?, ?)
                """,
                (board_id, column_name, color, position)
            )

            conn.commit()
            return True, "Column added successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Add Column Error:", e)
            return False, "Failed to add column."

        finally:
            if conn:
                conn.close()

    def update_column(self, column_id, user_id, column_name, color):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT BoardID
                FROM KanbanColumns
                WHERE ColumnID = ?
                """,
                (column_id,)
            )
            row = cursor.fetchone()

            if row is None:
                return False, "Column not found."

            board_id = row[0]

            if not self._is_workspace_owner(cursor, board_id, user_id):
                return False, "Only the Workspace Owner can manage columns."

            cursor.execute(
                """
                UPDATE KanbanColumns
                SET ColumnName = ?, Color = ?
                WHERE ColumnID = ?
                """,
                (column_name, color, column_id)
            )

            conn.commit()
            return True, "Column updated successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Update Column Error:", e)
            return False, "Failed to update column."

        finally:
            if conn:
                conn.close()

    def delete_column(self, column_id, user_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT BoardID
                FROM KanbanColumns
                WHERE ColumnID = ?
                """,
                (column_id,)
            )
            row = cursor.fetchone()

            if row is None:
                return False, "Column not found."

            board_id = row[0]

            if not self._is_workspace_owner(cursor, board_id, user_id):
                return False, "Only the Workspace Owner can manage columns."

            cursor.execute(
                """
                DELETE FROM KanbanColumns
                WHERE ColumnID = ?
                """,
                (column_id,)
            )

            cursor.execute(
                """
                SELECT ColumnID
                FROM KanbanColumns
                WHERE BoardID = ?
                ORDER BY Position
                """,
                (board_id,)
            )

            column_ids = [row[0] for row in cursor.fetchall()]

            # Move positions temporarily to avoid UNIQUE conflicts
            cursor.execute(
                """
                UPDATE KanbanColumns
                SET Position = Position + 100000
                WHERE BoardID = ?
                """,
                (board_id,)
            )

            for position, current_column_id in enumerate(column_ids, start=1):
                cursor.execute(
                    """
                    UPDATE KanbanColumns
                    SET Position = ?
                    WHERE ColumnID = ?
                    """,
                    (position, current_column_id)
                )

            conn.commit()
            return True, "Column deleted successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Delete Column Error:", e)
            return False, "Failed to delete column."

        finally:
            if conn:
                conn.close()

    def reorder_columns(self, board_id, user_id, column_ids):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            if not self._is_workspace_owner(cursor, board_id, user_id):
                return False, "Only the Workspace Owner can manage columns."

            cursor.execute(
                """
                SELECT ColumnID
                FROM KanbanColumns
                WHERE BoardID = ?
                """,
                (board_id,)
            )

            existing_ids = {row[0] for row in cursor.fetchall()}

            if len(column_ids) != len(existing_ids) or set(column_ids) != existing_ids:
                return False, "Invalid column order."

            # Temporary positions prevent UNIQUE constraint conflicts
            cursor.execute(
                """
                UPDATE KanbanColumns
                SET Position = Position + 100000
                WHERE BoardID = ?
                """,
                (board_id,)
            )

            for position, column_id in enumerate(column_ids, start=1):
                cursor.execute(
                    """
                    UPDATE KanbanColumns
                    SET Position = ?
                    WHERE ColumnID = ? AND BoardID = ?
                    """,
                    (position, column_id, board_id)
                )

            conn.commit()
            return True, "Columns reordered successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Reorder Columns Error:", e)
            return False, "Failed to reorder columns."

        finally:
            if conn:
                conn.close()
    def update_wip_limit(self, column_id, user_id, wip_limit):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT BoardID
                FROM KanbanColumns
                WHERE ColumnID = ?
                """,
                (column_id,)
            )

            row = cursor.fetchone()

            if row is None:
                return False, "Column not found."

            board_id = row[0]

            if not self._is_workspace_owner(cursor, board_id, user_id):
                return False, "Only the Workspace Owner can manage WIP limits."

            if wip_limit is not None:
                if isinstance(wip_limit, bool) or not isinstance(wip_limit, int) or wip_limit <= 0:
                    return False, "WIP Limit must be a positive number."

            cursor.execute(
                """
                UPDATE KanbanColumns
                SET WIPLimit = ?
                WHERE ColumnID = ?
                """,
                (wip_limit, column_id)
            )

            conn.commit()
            return True, "WIP Limit updated successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Update WIP Limit Error:", e)
            return False, "Failed to update WIP Limit."

        finally:
            if conn:
                conn.close()