
import hashlib
import re
import secrets
from datetime import datetime, timedelta

from core.database_singleton import DatabaseSingleton
from core import permissions as perm
from services import notification_service


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INVITATION_DAYS = 7


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class WorkspaceRepository:

    def __init__(self):
        self.database = DatabaseSingleton()

    # ------------------------------------------------------------------
    # workspaces (FR-02)
    # ------------------------------------------------------------------

    def create(self, workspace):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            if workspace.slug:
                cursor.execute(
                    "SELECT COUNT(*) FROM Workspaces WHERE Slug = ?",
                    (workspace.slug,)
                )
                if cursor.fetchone()[0] > 0:
                    return False, "This workspace URL name is already taken."

            cursor.execute(
                """
                INSERT INTO Workspaces
                (WorkspaceName, Description, Slug, CreatedBy, CreatedAt)
                OUTPUT INSERTED.WorkspaceID
                VALUES (?, ?, ?, ?, SYSDATETIME())
                """,
                (
                    workspace.workspace_name,
                    workspace.description,
                    workspace.slug,
                    workspace.created_by
                )
            )

            workspace_id = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO WorkspaceMembers (WorkspaceID, UserID, Role)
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
                SELECT W.WorkspaceID, W.WorkspaceName, W.CreatedBy, W.CreatedAt,
                       WM.Role, W.Description, W.Slug, W.IsArchived
                FROM Workspaces W
                INNER JOIN WorkspaceMembers WM
                    ON W.WorkspaceID = WM.WorkspaceID
                WHERE WM.UserID = ?
                ORDER BY W.IsArchived, W.CreatedAt DESC
                """,
                (user_id,)
            )

            return [
                {
                    "workspace_id": row[0],
                    "workspace_name": row[1],
                    "created_by": row[2],
                    "created_at": row[3],
                    "role": row[4],
                    "description": row[5],
                    "slug": row[6],
                    "is_archived": bool(row[7])
                }
                for row in cursor.fetchall()
            ]

        finally:
            if conn:
                conn.close()

    def update(self, workspace_id, user_id, new_name, description=None, slug=None):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if role != perm.OWNER:
                return False, "Only the Workspace Owner can change workspace settings."

            if slug:
                cursor.execute(
                    """
                    SELECT COUNT(*) FROM Workspaces
                    WHERE Slug = ? AND WorkspaceID <> ?
                    """,
                    (slug, workspace_id)
                )
                if cursor.fetchone()[0] > 0:
                    return False, "This workspace URL name is already taken."

            cursor.execute(
                """
                UPDATE Workspaces
                SET WorkspaceName = ?, Description = ?, Slug = ?
                WHERE WorkspaceID = ?
                """,
                (new_name, description, slug, workspace_id)
            )

            conn.commit()
            return True, "Workspace updated successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Workspace Update Error:", e)
            return False, "Failed to update Workspace."

        finally:
            if conn:
                conn.close()

    def set_archived(self, workspace_id, user_id, archived):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if role != perm.OWNER:
                return False, "Only the Workspace Owner can archive a workspace."

            cursor.execute(
                "UPDATE Workspaces SET IsArchived = ? WHERE WorkspaceID = ?",
                (1 if archived else 0, workspace_id)
            )

            conn.commit()
            return True, (
                "Workspace archived. It is now read-only."
                if archived else "Workspace restored."
            )

        except Exception as e:
            if conn:
                conn.rollback()
            print("Workspace Archive Error:", e)
            return False, "Failed to change the archive state."

        finally:
            if conn:
                conn.close()

    def delete(self, workspace_id, user_id):
        """Permanently delete the workspace and everything inside it."""
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if role != perm.OWNER:
                return False, "Only the Workspace Owner can delete a workspace."

            board_scope = "SELECT BoardID FROM Boards WHERE WorkspaceID = ?"
            column_scope = (
                "SELECT ColumnID FROM KanbanColumns WHERE BoardID IN ("
                + board_scope + ")"
            )
            task_scope = (
                "SELECT TaskID FROM TaskCards WHERE ColumnID IN ("
                + column_scope + ")"
            )

            cursor.execute(
                "DELETE FROM TaskAssignees WHERE TaskID IN (" + task_scope + ")",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM TaskCards WHERE ColumnID IN (" + column_scope + ")",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM KanbanColumns WHERE BoardID IN (" + board_scope + ")",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM BoardMembers WHERE BoardID IN (" + board_scope + ")",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM Boards WHERE WorkspaceID = ?", (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM WorkspaceInvitations WHERE WorkspaceID = ?",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM WorkspaceMembers WHERE WorkspaceID = ?",
                (workspace_id,)
            )
            cursor.execute(
                "DELETE FROM Workspaces WHERE WorkspaceID = ?", (workspace_id,)
            )

            deleted = cursor.rowcount > 0
            conn.commit()

            if deleted:
                return True, "Workspace deleted successfully."

            return False, "Failed to delete Workspace."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Workspace Delete Error:", e)
            return False, "Failed to delete Workspace."

        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # invitations (FR-02)
    # ------------------------------------------------------------------

    def invite_member(self, workspace_id, inviter_id, email, role):
        """Create an invitation. Returns (success, message, token or None)."""
        conn = None
        try:
            email = (email or "").strip().lower()

            if not EMAIL_PATTERN.match(email):
                return False, "Please enter a valid email address.", None

            if role not in perm.INVITABLE_ROLES:
                return False, "Invalid role.", None

            conn = self.database.get_connection()
            cursor = conn.cursor()

            inviter_role, archived = perm.get_workspace_role(
                cursor, workspace_id, inviter_id
            )

            if inviter_role != perm.OWNER:
                return False, "Only the Workspace Owner can invite members.", None

            if archived:
                return False, "This Workspace is archived (read-only).", None

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM WorkspaceMembers WM
                INNER JOIN Users U ON U.UserID = WM.UserID
                WHERE WM.WorkspaceID = ? AND LOWER(U.Email) = ?
                """,
                (workspace_id, email)
            )

            if cursor.fetchone()[0] > 0:
                return False, "This user is already a member.", None

            # replace any older pending invitation for the same email
            cursor.execute(
                """
                DELETE FROM WorkspaceInvitations
                WHERE WorkspaceID = ? AND LOWER(Email) = ? AND AcceptedAt IS NULL
                """,
                (workspace_id, email)
            )

            token = secrets.token_urlsafe(32)

            cursor.execute(
                """
                INSERT INTO WorkspaceInvitations
                (WorkspaceID, Email, Role, TokenHash, InvitedBy, ExpiresAt)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    email,
                    role,
                    _hash_token(token),
                    inviter_id,
                    datetime.now() + timedelta(days=INVITATION_DAYS)
                )
            )

            conn.commit()
            return True, "Invitation created.", token

        except Exception as e:
            if conn:
                conn.rollback()
            print("Invite Member Error:", e)
            return False, "Failed to create the invitation.", None

        finally:
            if conn:
                conn.close()

    def accept_invitation(self, token, user_id):
        """Returns (success, message, workspace_id or None)."""
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT I.InvitationID, I.WorkspaceID, I.Email, I.Role,
                       I.ExpiresAt, I.AcceptedAt, I.InvitedBy, W.WorkspaceName
                FROM WorkspaceInvitations I
                INNER JOIN Workspaces W ON W.WorkspaceID = I.WorkspaceID
                WHERE I.TokenHash = ?
                """,
                (_hash_token(token),)
            )
            row = cursor.fetchone()

            if row is None:
                return False, "This invitation link is not valid.", None

            (invitation_id, workspace_id, invited_email, role,
             expires_at, accepted_at, invited_by, workspace_name) = row

            if accepted_at is not None:
                return False, "This invitation was already used.", None

            if expires_at < datetime.now():
                return False, "This invitation has expired.", None

            cursor.execute(
                "SELECT FullName, Email FROM Users WHERE UserID = ?",
                (user_id,)
            )
            user = cursor.fetchone()

            if user is None or (user[1] or "").lower() != invited_email.lower():
                return False, (
                    "This invitation was sent to a different email address. "
                    "Log in with the invited account."
                ), None

            existing_role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if existing_role is None:
                cursor.execute(
                    """
                    INSERT INTO WorkspaceMembers (WorkspaceID, UserID, Role)
                    VALUES (?, ?, ?)
                    """,
                    (workspace_id, user_id, role)
                )

            cursor.execute(
                """
                UPDATE WorkspaceInvitations SET AcceptedAt = SYSDATETIME()
                WHERE InvitationID = ?
                """,
                (invitation_id,)
            )

            notification_service.add(
                cursor, invited_by, "invite_accepted",
                f"{user[0]} joined \"{workspace_name}\" as {role}.",
                "/dashboard"
            )

            conn.commit()
            return True, f"You joined \"{workspace_name}\" as {role}.", workspace_id

        except Exception as e:
            if conn:
                conn.rollback()
            print("Accept Invitation Error:", e)
            return False, "Failed to accept the invitation.", None

        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # members and roles (FR-03)
    # ------------------------------------------------------------------

    def get_members(self, workspace_id, user_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if role is None:
                return []

            cursor.execute(
                """
                SELECT U.UserID, U.FullName, U.Email, WM.Role
                FROM WorkspaceMembers WM
                INNER JOIN Users U ON WM.UserID = U.UserID
                WHERE WM.WorkspaceID = ?
                ORDER BY
                    CASE WM.Role
                        WHEN 'Owner' THEN 0
                        WHEN 'Manager' THEN 1
                        WHEN 'Contributor' THEN 2
                        ELSE 3
                    END,
                    U.FullName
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

    def change_role(self, workspace_id, actor_id, member_id, new_role):
        """Owner: Manager / Contributor / Guest for anyone but an Owner.
        Manager: only switch people between Contributor and Guest.
        Permissions are read from the database on every request, so the
        change takes effect immediately."""
        conn = None
        try:
            if new_role not in perm.INVITABLE_ROLES:
                return False, "Invalid role."

            if actor_id == member_id:
                return False, "You cannot change your own role."

            conn = self.database.get_connection()
            cursor = conn.cursor()

            actor_role, archived = perm.get_workspace_role(
                cursor, workspace_id, actor_id
            )
            target_role, _ = perm.get_workspace_role(
                cursor, workspace_id, member_id
            )

            if actor_role not in perm.MANAGE_ROLES:
                return False, "You are not allowed to change roles."

            if archived:
                return False, "This Workspace is archived (read-only)."

            if target_role is None:
                return False, "Member not found."

            if target_role == perm.OWNER:
                return False, "The Owner's role cannot be changed."

            if actor_role == perm.MANAGER:
                low = (perm.CONTRIBUTOR, perm.GUEST)

                if target_role not in low or new_role not in low:
                    return False, (
                        "Managers can only switch members between "
                        "Contributor and Guest."
                    )

            cursor.execute(
                """
                UPDATE WorkspaceMembers SET Role = ?
                WHERE WorkspaceID = ? AND UserID = ?
                """,
                (new_role, workspace_id, member_id)
            )

            # Guests cannot own tasks
            if new_role == perm.GUEST:
                cursor.execute(
                    """
                    DELETE FROM TaskAssignees
                    WHERE UserID = ? AND TaskID IN (
                        SELECT T.TaskID FROM TaskCards T
                        INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                        INNER JOIN Boards B ON B.BoardID = C.BoardID
                        WHERE B.WorkspaceID = ?
                    )
                    """,
                    (member_id, workspace_id)
                )

            notification_service.add(
                cursor, member_id, "role_changed",
                f"Your role was changed to {new_role}.",
                "/dashboard"
            )

            conn.commit()
            return True, f"Role updated to {new_role}."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Change Role Error:", e)
            return False, "Failed to change the role."

        finally:
            if conn:
                conn.close()

    def remove_member(self, workspace_id, actor_id, member_id):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            actor_role, archived = perm.get_workspace_role(
                cursor, workspace_id, actor_id
            )
            target_role, _ = perm.get_workspace_role(
                cursor, workspace_id, member_id
            )

            if actor_role not in perm.MANAGE_ROLES:
                return False, "You are not allowed to remove members."

            if archived:
                return False, "This Workspace is archived (read-only)."

            if target_role is None:
                return False, "Member not found."

            if target_role == perm.OWNER:
                return False, "The Owner cannot be removed."

            if actor_role == perm.MANAGER and target_role not in (
                perm.CONTRIBUTOR, perm.GUEST
            ):
                return False, "Managers can only remove Contributors and Guests."

            # removed members lose all access (UC-06)
            cursor.execute(
                """
                DELETE FROM TaskAssignees
                WHERE UserID = ? AND TaskID IN (
                    SELECT T.TaskID FROM TaskCards T
                    INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                    INNER JOIN Boards B ON B.BoardID = C.BoardID
                    WHERE B.WorkspaceID = ?
                )
                """,
                (member_id, workspace_id)
            )
            cursor.execute(
                """
                DELETE FROM BoardMembers
                WHERE UserID = ? AND BoardID IN (
                    SELECT BoardID FROM Boards WHERE WorkspaceID = ?
                )
                """,
                (member_id, workspace_id)
            )
            cursor.execute(
                """
                DELETE FROM WorkspaceMembers
                WHERE WorkspaceID = ? AND UserID = ?
                """,
                (workspace_id, member_id)
            )

            conn.commit()
            return True, "Member removed successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Remove Member Error:", e)
            return False, "Failed to remove member."

        finally:
            if conn:
                conn.close()
