"""Role-based access control helpers (FR-03).

Roles (stored in WorkspaceMembers.Role):
    Owner        - Workspace Admin: full control (members, roles, archive, delete)
    Manager      - Project Manager: boards, columns, WIP, assignment, WIP override,
                   and switching users between Guest <-> Contributor
    Contributor  - creates / edits / moves tasks
    Guest        - read only
"""

OWNER = "Owner"
MANAGER = "Manager"
CONTRIBUTOR = "Contributor"
GUEST = "Guest"

ALL_ROLES = (OWNER, MANAGER, CONTRIBUTOR, GUEST)
INVITABLE_ROLES = (MANAGER, CONTRIBUTOR, GUEST)

MANAGE_ROLES = (OWNER, MANAGER)            # boards, columns, WIP, assign
EDIT_ROLES = (OWNER, MANAGER, CONTRIBUTOR)  # tasks (create / edit / move)
ASSIGNABLE_ROLES = EDIT_ROLES               # guests cannot own tasks


def can_manage(role):
    return role in MANAGE_ROLES


def can_edit(role):
    return role in EDIT_ROLES


def get_workspace_role(cursor, workspace_id, user_id):
    """Return (role, is_archived) or (None, False) if the user is not a member."""
    cursor.execute(
        """
        SELECT WM.Role, W.IsArchived
        FROM WorkspaceMembers WM
        INNER JOIN Workspaces W ON W.WorkspaceID = WM.WorkspaceID
        WHERE WM.WorkspaceID = ? AND WM.UserID = ?
        """,
        (workspace_id, user_id)
    )
    row = cursor.fetchone()
    if row is None:
        return None, False
    return row[0], bool(row[1])


def get_board_context(cursor, board_id, user_id):
    """Return a dict describing what `user_id` may do on `board_id`, or None
    if the board does not exist / the user has no access to it."""
    cursor.execute(
        """
        SELECT B.WorkspaceID, B.Visibility, B.CreatedBy, WM.Role, W.IsArchived,
               CASE WHEN EXISTS (
                    SELECT 1 FROM BoardMembers BM
                    WHERE BM.BoardID = B.BoardID AND BM.UserID = ?
               ) THEN 1 ELSE 0 END
        FROM Boards B
        INNER JOIN Workspaces W ON W.WorkspaceID = B.WorkspaceID
        INNER JOIN WorkspaceMembers WM
            ON WM.WorkspaceID = B.WorkspaceID AND WM.UserID = ?
        WHERE B.BoardID = ?
        """,
        (user_id, user_id, board_id)
    )
    row = cursor.fetchone()
    if row is None:
        return None

    workspace_id, visibility, created_by, role, archived, on_list = row

    has_access = (
        visibility == "Public"
        or created_by == user_id
        or bool(on_list)
        or role == OWNER
    )
    if not has_access:
        return None

    return {
        "workspace_id": workspace_id,
        "role": role,
        "archived": bool(archived),
        "can_manage": can_manage(role),
        "can_edit": can_edit(role),
    }


def check(ctx, need="edit"):
    """Return an error message if the action is not allowed, else None."""
    if ctx is None:
        return "You do not have access to this Board."
    if need == "manage" and not ctx["can_manage"]:
        return "Only the Workspace Owner or a Manager can do this."
    if need == "edit" and not ctx["can_edit"]:
        return "Guests have read-only access."
    if ctx["archived"]:
        return "This Workspace is archived (read-only)."
    return None
