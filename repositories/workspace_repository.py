
from core.database_singleton import DatabaseSingleton
from models.Workspace import Workspace
from services.permissions import ASSIGNABLE_ROLES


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
                SELECT W.WorkspaceID, W.WorkspaceName,
                       W.CreatedBy, W.CreatedAt, WM.Role
                FROM Workspaces W
                INNER JOIN WorkspaceMembers WM
                    ON W.WorkspaceID = WM.WorkspaceID
                WHERE WM.UserID = ?
                ORDER BY W.CreatedAt DESC
                """,
                (user_id,)
            )

            rows = cursor.fetchall()

            return [
                {
                    "workspace_id": row[0],
                    "workspace_name": row[1],
                    "created_by": row[2],
                    "created_at": row[3],
                    "role": row[4]
                }
                for row in rows
            ]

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

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role = 'Owner'
                """,
                (workspace_id, user_id)
            )

            if cursor.fetchone()[0] == 0:
                return False

            cursor.execute(
                "DELETE FROM WorkspaceMembers WHERE WorkspaceID = ?",
                (workspace_id,)
            )

            cursor.execute(
                "DELETE FROM Workspaces WHERE WorkspaceID = ?",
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

    # Add a member using email
    def add_member(self, workspace_id, owner_id, member_email, role="Contributor"):
        if role not in ASSIGNABLE_ROLES:
            return False, "Invalid role."
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role IN ('Owner', 'Admin')
                """,
                (workspace_id, owner_id)
            )

            if cursor.fetchone()[0] == 0:
                return False, "Only a Workspace Admin can add members."

            cursor.execute(
                "SELECT UserID FROM Users WHERE Email = ?",
                (member_email,)
            )

            member = cursor.fetchone()

            if member is None:
                return False, "User does not exist."

            member_id = member[0]

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ? AND UserID = ?
                """,
                (workspace_id, member_id)
            )

            if cursor.fetchone()[0] > 0:
                return False, "User is already a member."

            cursor.execute(
                """
                INSERT INTO WorkspaceMembers
                (WorkspaceID, UserID, Role)
                VALUES (?, ?, ?)
                """,
                (workspace_id, member_id, role)
            )

            conn.commit()
            return True, "Member added successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Add Member Error:", e)
            return False, "Failed to add member."

        finally:
            if conn:
                conn.close()

    # Get workspace members
    def get_members(self, workspace_id, user_id):
        conn = None
        try: 
            conn = self.database.get_connection()
            cursor = conn.cursor()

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
                SELECT U.UserID, U.FullName, U.Email, WM.Role
                FROM WorkspaceMembers WM
                INNER JOIN Users U ON WM.UserID = U.UserID
                WHERE WM.WorkspaceID = ?
                ORDER BY WM.Role, U.FullName
                """,
                (workspace_id,)
            )

            return [
                {
                    "user_id": row[0],
                    "full_name": row[1],
                    "email": row[2],
                    "role": row[3]
                }
                for row in cursor.fetchall()
            ]

        finally:
            if conn:
                conn.close()

    # Remove a member
    def remove_member(self, workspace_id, owner_id, member_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role IN ('Owner', 'Admin')
                """,
                (workspace_id, owner_id)
            )

            if cursor.fetchone()[0] == 0:
                return False, "Only a Workspace Admin can remove members."

            cursor.execute(
                """
                DELETE FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role <> 'Owner'
                """,
                (workspace_id, member_id)
            )

            removed = cursor.rowcount > 0
            conn.commit()

            if removed:
                return True, "Member removed successfully."

            return False, "Member not found or cannot be removed."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Remove Member Error:", e)
            return False, "Failed to remove member."

        finally:
            if conn:
                conn.close()

    # FR-03: change a member's role (the Owner's role never changes)
    def change_role(self, workspace_id, admin_id, member_id, role):
        if role not in ASSIGNABLE_ROLES:
            return False, "Invalid role."
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role IN ('Owner', 'Admin')
                """,
                (workspace_id, admin_id)
            )

            if cursor.fetchone()[0] == 0:
                return False, "Only a Workspace Admin can change roles."

            cursor.execute(
                """
                UPDATE WorkspaceMembers
                SET Role = ?
                WHERE WorkspaceID = ?
                AND UserID = ?
                AND Role <> 'Owner'
                """,
                (role, workspace_id, member_id)
            )

            changed = cursor.rowcount > 0
            conn.commit()

            if changed:
                return True, "Role updated successfully."

            return False, "Member not found or the role cannot be changed."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Change Role Error:", e)
            return False, "Failed to change role."

        finally:
            if conn:
                conn.close()
