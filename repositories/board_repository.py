import re

from services.email_service import send_email_async
from services import notification_service
from core.database_singleton import DatabaseSingleton
from core import permissions as perm
from core.markdown_render import render_markdown


COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")


class BoardRepository:

    # FR-04: board templates. "QA Workflow" matches UC-01 / Phase 3 (4 columns).
    BOARD_TEMPLATES = {
        "Standard Software Agile": [
            ("Backlog", "#6c757d"),
            ("To Do", "#0d6efd"),
            ("In Progress", "#ffc107"),
            ("Review", "#0dcaf0"),
            ("Done", "#198754"),
        ],
        "QA Workflow": [
            ("Backlog", "#6c757d"),
            ("In Progress", "#ffc107"),
            ("QA", "#fd7e14"),
            ("Done", "#198754"),
        ],
        "Basic Kanban": [
            ("To Do", "#0d6efd"),
            ("In Progress", "#ffc107"),
            ("Done", "#198754"),
        ],
    }

    def __init__(self):
        self.database = DatabaseSingleton()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_color(color):
        color = (color or "").strip()
        return color if COLOR_PATTERN.match(color) else "#6c757d"

    @staticmethod
    def _apply_column_order(cursor, board_id, ordered_ids):
        """Re-number columns 1..n. Positions are moved out of the way first so a
        UNIQUE (BoardID, Position) constraint is never violated."""
        cursor.execute(
            "UPDATE KanbanColumns SET Position = Position + 100000 WHERE BoardID = ?",
            (board_id,)
        )
        for position, column_id in enumerate(ordered_ids, start=1):
            cursor.execute(
                """
                UPDATE KanbanColumns SET Position = ?
                WHERE ColumnID = ? AND BoardID = ?
                """,
                (position, column_id, board_id)
            )

    @staticmethod
    def _ordered_column_ids(cursor, board_id):
        cursor.execute(
            "SELECT ColumnID FROM KanbanColumns WHERE BoardID = ? ORDER BY Position",
            (board_id,)
        )
        return [row[0] for row in cursor.fetchall()]

    @staticmethod
    def _column_board(cursor, column_id):
        cursor.execute(
            "SELECT BoardID FROM KanbanColumns WHERE ColumnID = ?",
            (column_id,)
        )
        row = cursor.fetchone()
        return row[0] if row else None

    @staticmethod
    def _task_count(cursor, column_id):
        cursor.execute(
            "SELECT COUNT(*) FROM TaskCards WHERE ColumnID = ?",
            (column_id,)
        )
        return cursor.fetchone()[0]

    # ------------------------------------------------------------------
    # boards (FR-04)
    # ------------------------------------------------------------------

    def create(self, board, user_id, member_ids=None):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            role, archived = perm.get_workspace_role(
                cursor, board.workspace_id, user_id
            )

            if role is None:
                return False, "You do not have access to this Workspace."

            if not perm.can_manage(role):
                return False, "Only the Workspace Owner or a Manager can create boards."

            if archived:
                return False, "This Workspace is archived (read-only)."

            if board.template_type not in self.BOARD_TEMPLATES:
                return False, "Invalid board template."

            if (
                board.sprint_start_date and board.sprint_end_date
                and board.sprint_end_date < board.sprint_start_date
            ):
                return False, "Sprint end date cannot be before the start date."

            # UC-01 3a: board title must be unique inside the workspace
            cursor.execute(
                """
                SELECT COUNT(*) FROM Boards
                WHERE WorkspaceID = ? AND LOWER(BoardName) = LOWER(?)
                """,
                (board.workspace_id, board.board_name)
            )
            if cursor.fetchone()[0] > 0:
                return False, "A board with this name already exists."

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

            for position, (name, color) in enumerate(
                self.BOARD_TEMPLATES[board.template_type], start=1
            ):
                cursor.execute(
                    """
                    INSERT INTO KanbanColumns
                    (BoardID, ColumnName, Color, Position, WIPLimit)
                    VALUES (?, ?, ?, ?, NULL)
                    """,
                    (board_id, name, color, position)
                )

            # Private boards: grant access to the selected workspace members
            if board.visibility == "Private":
                for member_id in set(member_ids or []):
                    if member_id == user_id:
                        continue

                    member_role, _ = perm.get_workspace_role(
                        cursor, board.workspace_id, member_id
                    )
                    if member_role is None:
                        continue

                    cursor.execute(
                        "INSERT INTO BoardMembers (BoardID, UserID) VALUES (?, ?)",
                        (board_id, member_id)
                    )

                    notification_service.add(
                        cursor, member_id, "board_access",
                        f"You were given access to the board \"{board.board_name}\".",
                        f"/board/{board_id}"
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

            role, _ = perm.get_workspace_role(cursor, workspace_id, user_id)

            if role is None:
                return []

            cursor.execute(
                """
                SELECT
                    B.BoardID, B.WorkspaceID, B.BoardName, B.Description,
                    B.Visibility, B.TemplateType,
                    B.SprintStartDate, B.SprintEndDate,
                    B.CreatedBy, B.CreatedAt
                FROM Boards B
                WHERE B.WorkspaceID = ?
                AND (
                    B.Visibility = 'Public'
                    OR B.CreatedBy = ?
                    OR EXISTS (
                        SELECT 1 FROM BoardMembers BM
                        WHERE BM.BoardID = B.BoardID AND BM.UserID = ?
                    )
                    OR ? = 1
                )
                ORDER BY B.CreatedAt DESC
                """,
                (workspace_id, user_id, user_id, 1 if role == perm.OWNER else 0)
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

            ctx = perm.get_board_context(cursor, board_id, user_id)

            if ctx is None:
                return None

            cursor.execute(
                """
                SELECT
                    B.BoardID, B.WorkspaceID, B.BoardName, B.Description,
                    B.Visibility, B.TemplateType,
                    B.SprintStartDate, B.SprintEndDate,
                    B.CreatedBy, B.CreatedAt
                FROM Boards B
                WHERE B.BoardID = ?
                """,
                (board_id,)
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
                "role": ctx["role"],
                "is_owner": ctx["role"] == perm.OWNER,
                "can_manage": ctx["can_manage"],
                "can_edit": ctx["can_edit"],
                "archived": ctx["archived"],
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
                    "wip_limit": column[4],
                    "tasks": []
                }
                for column in cursor.fetchall()
            ]

            columns_by_id = {c["column_id"]: c for c in board["columns"]}

            # every task of the board in ONE query (creator name included)
            cursor.execute(
                """
                SELECT
                    T.ColumnID, T.TaskID, T.TaskCode, T.Title, T.Description,
                    T.CreatedBy, U.FullName, T.CreatedAt, T.UpdatedAt
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                LEFT JOIN Users U ON U.UserID = T.CreatedBy
                WHERE C.BoardID = ?
                ORDER BY T.CreatedAt DESC
                """,
                (board_id,)
            )

            tasks_by_id = {}
            for task in cursor.fetchall():
                item = {
                    "task_id": task[1],
                    "task_code": task[2],
                    "title": task[3],
                    "description": task[4],
                    "description_html": render_markdown(task[4]),
                    "created_by": task[5],
                    "creator_name": task[6] or "Unknown",
                    "created_at": task[7],
                    "updated_at": task[8],
                    "assignees": []
                }
                tasks_by_id[item["task_id"]] = item
                columns_by_id[task[0]]["tasks"].append(item)

            # every assignee of the board in ONE query
            cursor.execute(
                """
                SELECT TA.TaskID, U.UserID, U.FullName
                FROM TaskAssignees TA
                INNER JOIN Users U ON U.UserID = TA.UserID
                INNER JOIN TaskCards T ON T.TaskID = TA.TaskID
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE C.BoardID = ?
                ORDER BY TA.AssignedAt
                """,
                (board_id,)
            )

            for row in cursor.fetchall():
                task = tasks_by_id.get(row[0])
                if task:
                    task["assignees"].append(
                        {"user_id": row[1], "user_name": row[2]}
                    )

            for column in board["columns"]:
                column["task_count"] = len(column["tasks"])
                column["is_full"] = (
                    column["wip_limit"] is not None
                    and column["task_count"] >= column["wip_limit"]
                )

            return board

        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # columns (FR-05)
    # ------------------------------------------------------------------

    def add_column(self, board_id, user_id, column_name, color,
                   insert_before_id=None):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "manage"
            )
            if error:
                return False, error

            cursor.execute(
                """
                SELECT ISNULL(MAX(Position), 0) + 1
                FROM KanbanColumns WHERE BoardID = ?
                """,
                (board_id,)
            )
            position = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO KanbanColumns (BoardID, ColumnName, Color, Position)
                OUTPUT INSERTED.ColumnID
                VALUES (?, ?, ?, ?)
                """,
                (board_id, column_name, self._clean_color(color), position)
            )
            new_id = cursor.fetchone()[0]

            # optional: place the new column before an existing one
            if insert_before_id:
                order = self._ordered_column_ids(cursor, board_id)
                order.remove(new_id)

                if insert_before_id in order:
                    order.insert(order.index(insert_before_id), new_id)
                    self._apply_column_order(cursor, board_id, order)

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

            board_id = self._column_board(cursor, column_id)

            if board_id is None:
                return False, "Column not found."

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "manage"
            )
            if error:
                return False, error

            cursor.execute(
                """
                UPDATE KanbanColumns SET ColumnName = ?, Color = ?
                WHERE ColumnID = ?
                """,
                (column_name, self._clean_color(color), column_id)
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

    def delete_column(self, column_id, user_id, move_to_id=None):
        """UC-04: a column that still holds tasks can only be deleted if its
        tasks are moved to another column (which must have WIP capacity)."""
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            board_id = self._column_board(cursor, column_id)

            if board_id is None:
                return False, "Column not found."

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "manage"
            )
            if error:
                return False, error

            remaining = [
                c for c in self._ordered_column_ids(cursor, board_id)
                if c != column_id
            ]

            if not remaining:
                return False, "A board must keep at least one column."

            task_count = self._task_count(cursor, column_id)

            if task_count > 0:
                if not move_to_id or move_to_id not in remaining:
                    return False, (
                        "This column still has tasks. "
                        "Choose a column to move them to before deleting."
                    )

                cursor.execute(
                    """
                    SELECT WIPLimit FROM KanbanColumns WITH (UPDLOCK, HOLDLOCK)
                    WHERE ColumnID = ?
                    """,
                    (move_to_id,)
                )
                limit = cursor.fetchone()[0]

                if limit is not None:
                    target_count = self._task_count(cursor, move_to_id)

                    if target_count + task_count > limit:
                        return False, (
                            f"The target column cannot hold {task_count} more "
                            f"task(s) (WIP limit {limit}, currently {target_count})."
                        )

                cursor.execute(
                    "UPDATE TaskCards SET ColumnID = ? WHERE ColumnID = ?",
                    (move_to_id, column_id)
                )

            cursor.execute(
                "DELETE FROM KanbanColumns WHERE ColumnID = ?",
                (column_id,)
            )

            self._apply_column_order(cursor, board_id, remaining)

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

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "manage"
            )
            if error:
                return False, error

            existing_ids = set(self._ordered_column_ids(cursor, board_id))

            if len(column_ids) != len(existing_ids) or set(column_ids) != existing_ids:
                return False, "Invalid column order."

            self._apply_column_order(cursor, board_id, column_ids)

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

    # ------------------------------------------------------------------
    # WIP limits (FR-06)
    # ------------------------------------------------------------------

    def update_wip_limit(self, column_id, user_id, wip_limit):
        conn = None
        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            board_id = self._column_board(cursor, column_id)

            if board_id is None:
                return False, "Column not found."

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "manage"
            )
            if error:
                return False, error

            if wip_limit is not None:
                if isinstance(wip_limit, bool) or not isinstance(wip_limit, int) or wip_limit <= 0:
                    return False, "WIP Limit must be a positive number."

            cursor.execute(
                "UPDATE KanbanColumns SET WIPLimit = ? WHERE ColumnID = ?",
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

    @staticmethod
    def _wip_check(cursor, column_id, board_id, exclude_task_id=None):
        """Lock the target column row, then return (exists, limit, count).
        The lock is held until commit/rollback, so two simultaneous requests
        cannot both squeeze into the last free slot."""
        cursor.execute(
            """
            SELECT WIPLimit FROM KanbanColumns WITH (UPDLOCK, HOLDLOCK)
            WHERE ColumnID = ? AND BoardID = ?
            """,
            (column_id, board_id)
        )
        row = cursor.fetchone()

        if row is None:
            return False, None, 0

        cursor.execute(
            "SELECT COUNT(*) FROM TaskCards WHERE ColumnID = ?",
            (column_id,)
        )
        return True, row[0], cursor.fetchone()[0]

    # ------------------------------------------------------------------
    # tasks (FR-07)
    # ------------------------------------------------------------------

    def create_task(self, task, board_id, user_id):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "edit"
            )
            if error:
                return False, error

            exists, wip_limit, current = self._wip_check(
                cursor, task.column_id, board_id
            )

            if not exists:
                return False, "Invalid column."

            if wip_limit is not None and current >= wip_limit:
                return False, f"WIP limit exceeded: {current}/{wip_limit} tasks."

            cursor.execute(
                """
                INSERT INTO TaskCards (ColumnID, Title, Description, CreatedBy)
                OUTPUT INSERTED.TaskID
                VALUES (?, ?, ?, ?)
                """,
                (task.column_id, task.title, task.description, user_id)
            )

            task_id = cursor.fetchone()[0]
            task_code = f"KBN-{task_id}"

            cursor.execute(
                "UPDATE TaskCards SET TaskCode = ? WHERE TaskID = ?",
                (task_code, task_id)
            )

            conn.commit()
            return True, f"Task {task_code} created successfully."

        except Exception as e:
            if conn:
                conn.rollback()

            print("Create Task Error:", e)
            return False, "Failed to create task."

        finally:
            if conn:
                conn.close()

    def update_task(self, task_id, board_id, user_id, title, description):
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            error = perm.check(
                perm.get_board_context(cursor, board_id, user_id), "edit"
            )
            if error:
                return False, error

            cursor.execute(
                """
                UPDATE T
                SET T.Title = ?, T.Description = ?, T.UpdatedAt = SYSDATETIME()
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE T.TaskID = ? AND C.BoardID = ?
                """,
                (title, description, task_id, board_id)
            )

            if cursor.rowcount == 0:
                return False, "Task not found."

            conn.commit()
            return True, "Task updated successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Update Task Error:", e)
            return False, "Failed to update task."

        finally:
            if conn:
                conn.close()

    def move_task(self, task_id, board_id, target_column_id, user_id,
                  override=False):
        """FR-06: move a card, enforcing the WIP limit of the target column.
        Owner / Manager may override a full column."""
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            ctx = perm.get_board_context(cursor, board_id, user_id)
            error = perm.check(ctx, "edit")
            if error:
                return False, error

            cursor.execute(
                """
                SELECT T.ColumnID
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE T.TaskID = ? AND C.BoardID = ?
                """,
                (task_id, board_id)
            )
            row = cursor.fetchone()

            if row is None:
                return False, "Task not found."

            if row[0] == target_column_id:
                return False, "The task is already in this column."

            exists, wip_limit, current = self._wip_check(
                cursor, target_column_id, board_id
            )

            if not exists:
                return False, "Invalid column."

            overridden = False

            if wip_limit is not None and current >= wip_limit:
                if override and ctx["can_manage"]:
                    overridden = True
                elif override:
                    return False, (
                        f"WIP limit exceeded: {current}/{wip_limit} tasks. "
                        "Only the Owner or a Manager can override it."
                    )
                else:
                    suffix = (
                        " You can override it with the override option."
                        if ctx["can_manage"]
                        else " Ask a Manager to override it."
                    )
                    return False, (
                        f"WIP limit exceeded: {current}/{wip_limit} tasks." + suffix
                    )

            cursor.execute(
                "UPDATE TaskCards SET ColumnID = ? WHERE TaskID = ?",
                (target_column_id, task_id)
            )

            conn.commit()

            if overridden:
                return True, (
                    f"Task moved. WIP limit overridden "
                    f"({current + 1}/{wip_limit})."
                )

            return True, "Task moved successfully."

        except Exception as e:
            if conn:
                conn.rollback()
            print("Move Task Error:", e)
            return False, "Failed to move task."

        finally:
            if conn:
                conn.close()

    # ------------------------------------------------------------------
    # assignment (FR-08)
    # ------------------------------------------------------------------

    def assign_task(self, task_id, user_ids, board_id, current_user_id):
        """Make `user_ids` the exact assignee list of the task: new people are
        added (and notified in-app + by email), unselected people are removed.
        An empty list clears all assignees."""
        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            ctx = perm.get_board_context(cursor, board_id, current_user_id)
            error = perm.check(ctx, "manage")
            if error:
                return False, error

            cursor.execute(
                """
                SELECT T.Title, T.TaskCode
                FROM TaskCards T
                INNER JOIN KanbanColumns C ON C.ColumnID = T.ColumnID
                WHERE T.TaskID = ? AND C.BoardID = ?
                """,
                (task_id, board_id)
            )

            task_row = cursor.fetchone()

            if not task_row:
                return False, "Task not found."

            task_title, task_code = task_row[0], task_row[1]

            cursor.execute(
                "SELECT FullName FROM Users WHERE UserID = ?",
                (current_user_id,)
            )
            assigner_row = cursor.fetchone()
            assigner_name = assigner_row[0] if assigner_row else "TaskHarbor user"

            wanted = set(user_ids)

            # every wanted user must be a workspace member who can own tasks
            for user_id in wanted:
                member_role, _ = perm.get_workspace_role(
                    cursor, ctx["workspace_id"], user_id
                )

                if member_role is None:
                    return False, "One or more selected users are not workspace members."

                if member_role not in perm.ASSIGNABLE_ROLES:
                    return False, "Guests cannot be assigned to tasks."

            cursor.execute(
                "SELECT UserID FROM TaskAssignees WHERE TaskID = ?",
                (task_id,)
            )
            current = {row[0] for row in cursor.fetchall()}

            to_add = wanted - current
            to_remove = current - wanted

            for user_id in to_remove:
                cursor.execute(
                    "DELETE FROM TaskAssignees WHERE TaskID = ? AND UserID = ?",
                    (task_id, user_id)
                )

            new_assignees = []

            for user_id in to_add:
                cursor.execute(
                    "INSERT INTO TaskAssignees (TaskID, UserID) VALUES (?, ?)",
                    (task_id, user_id)
                )

                cursor.execute(
                    "SELECT FullName, Email FROM Users WHERE UserID = ?",
                    (user_id,)
                )
                user_row = cursor.fetchone()

                if user_row:
                    new_assignees.append(
                        {"name": user_row[0], "email": user_row[1]}
                    )

                if user_id != current_user_id:
                    notification_service.add(
                        cursor, user_id, "task_assigned",
                        f"{assigner_name} assigned you to {task_code}: {task_title}",
                        f"/board/{board_id}"
                    )

            conn.commit()

            # emails are sent in the background (never blocks the request)
            for assignee in new_assignees:
                if not assignee["email"]:
                    continue

                send_email_async(
                    assignee["email"],
                    "New Task Assigned to You",
                    (
                        f"Hello {assignee['name']},\n\n"
                        f"A new task has been assigned to you.\n\n"
                        f"Task: {task_code} - {task_title}\n"
                        f"Assigned by: {assigner_name}\n\n"
                        f"Please check TaskHarbor for more details."
                    )
                )

            if not to_add and not to_remove:
                return True, "Assignment unchanged."

            return True, "Assignment saved successfully."

        except Exception as e:
            if conn:
                conn.rollback()

            print("Assign Task Error:", e)
            return False, "Failed to assign task."

        finally:
            if conn:
                conn.close()
