
from core.database_singleton import DatabaseSingleton
from models.Workspace import Workspace


class WorkspaceRepository:

    def __init__(self):
        self.database = DatabaseSingleton()

    def create(self, workspace):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                INSERT INTO Workspaces
                (WorkspaceName, CreatedBy, CreatedAt)
                OUTPUT INSERTED.WorkspaceID
                VALUES (?, ?, SYSDATETIME())
                """,
                (workspace.workspace_name, workspace.created_by)
            )

            workspace_id = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO WorkspaceMembers
                (WorkspaceID, UserID, Role)
                VALUES (?, ?, 'Owner')
                """,
                (workspace_id, workspace.created_by)
            )

            conn.commit()
            return True, "Workspace created successfully!"

        except Exception as e:
            if conn:
                conn.rollback()

            print("Workspace Database Error:", e)
            return False, "Failed to create Workspace."

        finally:
            if conn:
                conn.close()

    def get_by_user(self, user_id):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT
                    W.WorkspaceID,
                    W.WorkspaceName,
                    W.CreatedBy,
                    W.CreatedAt,
                    WM.Role
                FROM Workspaces W
                INNER JOIN WorkspaceMembers WM
                    ON W.WorkspaceID = WM.WorkspaceID
                WHERE WM.UserID = ?
                ORDER BY W.CreatedAt DESC
                """,
                (user_id,)
            )

            rows = cursor.fetchall()

            workspaces = []

            for row in rows:
                workspaces.append({
                    "workspace_id": row[0],
                    "workspace_name": row[1],
                    "created_by": row[2],
                    "created_at": row[3],
                    "role": row[4]
                })

            return workspaces

        finally:
            if conn:
                conn.close()

    def update(self, workspace_id, user_id, new_name):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                UPDATE Workspaces
                SET WorkspaceName = ?
                WHERE WorkspaceID = ?
                AND EXISTS (
                    SELECT 1
                    FROM WorkspaceMembers
                    WHERE WorkspaceID = ?
                    AND UserID = ?
                    AND Role = 'Owner'
                )
                """,
                (new_name, workspace_id, workspace_id, user_id)
            )

            updated = cursor.rowcount > 0
            conn.commit()

            return updated

        except Exception as e:
            if conn:
                conn.rollback()

            print("Workspace Update Error:", e)
            return False

        finally:
            if conn:
                conn.close()
    def delete(self, workspace_id, user_id):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            # Step 1: Delete members only if user is Owner
            cursor.execute(
                """
                DELETE FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND EXISTS (
                    SELECT 1
                    FROM WorkspaceMembers
                    WHERE WorkspaceID = ?
                    AND UserID = ?
                    AND Role = 'Owner'
                )
                """,
                (workspace_id, workspace_id, user_id)
            )

            if cursor.rowcount == 0:
                conn.rollback()
                return False

            # Step 2: Delete Workspace
            cursor.execute(
                """
                DELETE FROM Workspaces
                WHERE WorkspaceID = ?
                """,
                (workspace_id,)
            )

            deleted = cursor.rowcount > 0
            conn.commit()

            return deleted

        except Exception as e:
            if conn:
                conn.rollback()

            print("Workspace Delete Error:", e)
            return False

        finally:
            if conn:
                conn.close()