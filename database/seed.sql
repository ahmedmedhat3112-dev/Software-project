/* ============================================================
   Sample data for demo / grading. Run AFTER schema.sql.
   All demo accounts use the password:  Password123
   ============================================================ */
/* sqlcmd defaults this to OFF, which breaks the filtered indexes */
SET QUOTED_IDENTIFIER ON;
GO
USE TaskHarbor;
GO
SET NOCOUNT ON;

DECLARE @hash NVARCHAR(255) =
 N'scrypt:32768:8:1$R2B30uHv4k3ODVO1$b118e224d53cc030d73a50772fe4ff7200d011fa78c310a1152599e074d3c592c097d099c4398a23321e943c654fe9d0ff9eebbd5e210c1ed66b8ec12c3cf3ff';

/* ---- Users ---- */
INSERT INTO Users (FullName, Email, PasswordHash, IsEmailVerified) VALUES
 (N'Ahmed Zayed',          N'ahmed@taskharbor.test',  @hash, 1),
 (N'Zeyad Yasser Gamal',   N'zeyad@taskharbor.test',  @hash, 1),
 (N'Hossam Eldeen Ayman',  N'hossam@taskharbor.test', @hash, 1),
 (N'Omar Waleed Mahmoud',  N'omar@taskharbor.test',   @hash, 1);

DECLARE @ahmed INT = (SELECT UserID FROM Users WHERE Email = N'ahmed@taskharbor.test');
DECLARE @zeyad INT = (SELECT UserID FROM Users WHERE Email = N'zeyad@taskharbor.test');
DECLARE @hossam INT = (SELECT UserID FROM Users WHERE Email = N'hossam@taskharbor.test');
DECLARE @omar INT = (SELECT UserID FROM Users WHERE Email = N'omar@taskharbor.test');

/* ---- Workspace + members ---- */
INSERT INTO Workspaces (WorkspaceName, CreatedBy) VALUES (N'CSAI 203 Team', @ahmed);
DECLARE @ws INT = SCOPE_IDENTITY();

INSERT INTO WorkspaceMembers (WorkspaceID, UserID, Role) VALUES
 (@ws, @ahmed,  'Owner'),
 (@ws, @zeyad,  'Manager'),
 (@ws, @hossam, 'Contributor'),
 (@ws, @omar,   'Contributor');

/* a read-only account to demonstrate the Guest role (FR-03) */
INSERT INTO Users (FullName, Email, PasswordHash, IsEmailVerified)
VALUES (N'Demo Guest', N'guest@taskharbor.test', @hash, 1);
INSERT INTO WorkspaceMembers (WorkspaceID, UserID, Role) VALUES (@ws, SCOPE_IDENTITY(), 'Guest');

/* ---- Board + default columns ---- */
INSERT INTO Boards (WorkspaceID, BoardName, Description, Visibility, TemplateType,
                    SprintStartDate, SprintEndDate, CreatedBy)
VALUES (@ws, N'Sprint 1 Execution', N'Phase 4 prototype board', 'Public',
        N'Standard Software Agile', CAST(SYSDATETIME() AS DATE),
        DATEADD(DAY, 14, CAST(SYSDATETIME() AS DATE)), @ahmed);
DECLARE @board INT = SCOPE_IDENTITY();

INSERT INTO KanbanColumns (BoardID, ColumnName, Color, Position, WIPLimit) VALUES
 (@board, N'Backlog',     '#6c757d', 1, NULL),
 (@board, N'To Do',       '#0d6efd', 2, NULL),
 (@board, N'In Progress', '#ffc107', 3, 3),
 (@board, N'Review',      '#0dcaf0', 4, NULL),
 (@board, N'Done',        '#198754', 5, NULL);

DECLARE @cBacklog INT = (SELECT ColumnID FROM KanbanColumns WHERE BoardID=@board AND Position=1);
DECLARE @cTodo    INT = (SELECT ColumnID FROM KanbanColumns WHERE BoardID=@board AND Position=2);
DECLARE @cProg    INT = (SELECT ColumnID FROM KanbanColumns WHERE BoardID=@board AND Position=3);
DECLARE @cDone    INT = (SELECT ColumnID FROM KanbanColumns WHERE BoardID=@board AND Position=5);

/* ---- Tasks (priority + due date show FR-09 / FR-10) ---- */
INSERT INTO TaskCards (ColumnID, Title, Description, Priority, DueDate, CreatedBy) VALUES
 (@cBacklog, N'Design notification emails',
     N'Draft the **email templates** for assignments.', 'Low',
     DATEADD(DAY, 7, SYSDATETIME()), @ahmed),
 (@cTodo, N'Fix token expiration bug',
     N'Steps to reproduce:' + CHAR(10) + N'1. Login' + CHAR(10) + N'2. Wait 10 minutes', 'Critical',
     DATEADD(HOUR, 5, SYSDATETIME()), @zeyad),
 (@cTodo, N'Write SRS traceability report',
     N'Map every implemented feature to its FR.', 'High',
     DATEADD(HOUR, 60, SYSDATETIME()), @hossam),
 (@cProg, N'Implement WIP limit UI',
     N'Show a warning when the column is full.', 'Medium',
     DATEADD(HOUR, -3, SYSDATETIME()), @omar),
 (@cDone, N'Create login and register pages',
     N'Done in phase 3.', 'Medium',
     DATEADD(DAY, -2, SYSDATETIME()), @ahmed);

UPDATE TaskCards SET TaskCode = CONCAT('KBN-', TaskID) WHERE TaskCode IS NULL;

/* ---- Assignees ---- */
INSERT INTO TaskAssignees (TaskID, UserID)
SELECT TaskID, @zeyad  FROM TaskCards WHERE Title = N'Fix token expiration bug';
INSERT INTO TaskAssignees (TaskID, UserID)
SELECT TaskID, @hossam FROM TaskCards WHERE Title = N'Write SRS traceability report';
INSERT INTO TaskAssignees (TaskID, UserID)
SELECT TaskID, @omar   FROM TaskCards WHERE Title = N'Implement WIP limit UI';
GO

/* ============================================================
   Phase 5 sample data (FR-11 .. FR-19). Requires the Phase 5
   tables (schema.sql already contains them).
   ============================================================ */
USE TaskHarbor;
GO
SET NOCOUNT ON;

DECLARE @board INT = (SELECT TOP 1 BoardID FROM Boards WHERE BoardName = N'Sprint 1 Execution');
DECLARE @ahmed INT = (SELECT UserID FROM Users WHERE Email = N'ahmed@taskharbor.test');
DECLARE @zeyad INT = (SELECT UserID FROM Users WHERE Email = N'zeyad@taskharbor.test');
DECLARE @bug   INT = (SELECT TaskID FROM TaskCards WHERE Title = N'Fix token expiration bug');
DECLARE @report INT = (SELECT TaskID FROM TaskCards WHERE Title = N'Write SRS traceability report');

/* FR-11 subtasks */
INSERT INTO Subtasks (TaskID, Title, IsCompleted, Position) VALUES
 (@bug, N'Reproduce the bug', 1, 1),
 (@bug, N'Write a failing test', 1, 2),
 (@bug, N'Fix and deploy', 0, 3),
 (@report, N'Map FR-01 to FR-10', 1, 1),
 (@report, N'Map FR-11 to FR-20', 0, 2);

/* FR-17 labels */
INSERT INTO Labels (BoardID, Name, Color) VALUES
 (@board, N'Backend',  '#0d6efd'),
 (@board, N'Frontend', '#198754'),
 (@board, N'Urgent',   '#dc3545');
INSERT INTO TaskLabels (TaskID, LabelID)
SELECT @bug, LabelID FROM Labels WHERE BoardID = @board AND Name IN (N'Backend', N'Urgent');
INSERT INTO TaskLabels (TaskID, LabelID)
SELECT @report, LabelID FROM Labels WHERE BoardID = @board AND Name = N'Frontend';

/* FR-13 comments (one reply) */
INSERT INTO TaskComments (TaskID, AuthorID, Body) VALUES
 (@bug, @ahmed, N'@zeyad can you take a look? Tokens expire after **10 minutes**.');
DECLARE @root INT = SCOPE_IDENTITY();
INSERT INTO TaskComments (TaskID, ParentCommentID, AuthorID, Body) VALUES
 (@bug, @root, @zeyad, N'On it. Reproduced locally.');

/* FR-19 notifications */
INSERT INTO Notifications (UserID, Type, Message, LinkUrl) VALUES
 (@zeyad, N'mention', N'Ahmed Zayed mentioned you on a task.', CONCAT(N'/board/', @board, N'/task/', @bug));
GO
