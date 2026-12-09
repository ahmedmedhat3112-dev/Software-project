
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
