/* ============================================================
   TaskHarbor - Team Task & Kanban Management Board (CSAI 203)
   Database schema - Microsoft SQL Server
   Matches the team's actual database, but portable: no hard-coded
   file paths, so it runs on any SQL Server / Express instance.
   Creates the TaskHarbor database only when it does not exist.
   For existing databases, use the migration scripts instead.
   Run schema.sql first, then seed.sql.
   ============================================================ */
/* sqlcmd defaults this to OFF, which breaks the filtered indexes */
SET QUOTED_IDENTIFIER ON;
GO
USE master;
GO
IF DB_ID(N'TaskHarbor') IS NULL
    CREATE DATABASE TaskHarbor;
GO
USE TaskHarbor;
GO

/* ---------- FR-01 : users ---------- */
CREATE TABLE Users (
    UserID          INT IDENTITY(1001,1) NOT NULL PRIMARY KEY,
    FullName        NVARCHAR(100) NOT NULL,
    Email           NVARCHAR(255) NOT NULL UNIQUE,
    PasswordHash    NVARCHAR(255) NOT NULL,
    IsEmailVerified BIT           NOT NULL DEFAULT 0,
    CreatedAt       DATETIME2(7)  NOT NULL DEFAULT SYSDATETIME()
);

/* ---------- FR-02 / FR-03 : workspaces and membership ---------- */
CREATE TABLE Workspaces (
    WorkspaceID   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    WorkspaceName NVARCHAR(100) NOT NULL,
    CreatedBy     INT           NOT NULL REFERENCES Users(UserID),
    CreatedAt     DATETIME      NULL DEFAULT SYSDATETIME()
);

CREATE TABLE WorkspaceMembers (
    WorkspaceMemberID INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    WorkspaceID       INT          NOT NULL REFERENCES Workspaces(WorkspaceID) ON DELETE CASCADE,
    UserID            INT          NOT NULL REFERENCES Users(UserID),
    Role              NVARCHAR(20) NOT NULL,
    CONSTRAINT UQ_Workspace_User UNIQUE (WorkspaceID, UserID),
    CONSTRAINT CK_Workspace_Role CHECK (Role IN ('Owner', 'Admin', 'Manager', 'Contributor', 'Guest'))
);
-- one Owner per workspace
CREATE UNIQUE INDEX UQ_Workspace_Owner ON WorkspaceMembers (WorkspaceID) WHERE Role = 'Owner';

/* ---------- FR-04 : boards ---------- */
CREATE TABLE Boards (
    BoardID         INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    WorkspaceID     INT           NOT NULL,
    BoardName       NVARCHAR(100) NOT NULL,
    Description     NVARCHAR(500) NULL,
    Visibility      NVARCHAR(20)  NOT NULL DEFAULT 'Public',
    TemplateType    NVARCHAR(50)  NOT NULL DEFAULT 'Standard Software Agile',
    SprintStartDate DATE          NULL,
    SprintEndDate   DATE          NULL,
    CreatedBy       INT           NOT NULL,
    CreatedAt       DATETIME      NULL DEFAULT GETDATE(),
    CONSTRAINT UQ_BoardName_Workspace UNIQUE (WorkspaceID, BoardName),
    CONSTRAINT FK_Boards_Workspaces FOREIGN KEY (WorkspaceID) REFERENCES Workspaces(WorkspaceID) ON DELETE CASCADE,
    CONSTRAINT FK_Boards_Users FOREIGN KEY (CreatedBy) REFERENCES Users(UserID),
    CONSTRAINT CK_Board_Visibility CHECK (Visibility IN ('Public', 'Private'))
);

/* ---------- FR-05 / FR-06 : columns and WIP limits ---------- */
CREATE TABLE KanbanColumns (
    ColumnID   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    BoardID    INT           NOT NULL,
    ColumnName NVARCHAR(100) NOT NULL,
    Color      NVARCHAR(20)  NULL,
    Position   INT           NOT NULL,
    WIPLimit   INT           NULL,
    CreatedAt  DATETIME2(7)  NULL DEFAULT SYSDATETIME(),
    CONSTRAINT UQ_KanbanColumns_Position UNIQUE (BoardID, Position),
    CONSTRAINT FK_KanbanColumns_Boards FOREIGN KEY (BoardID) REFERENCES Boards(BoardID) ON DELETE CASCADE,
    CONSTRAINT CK_KanbanColumns_Position CHECK (Position >= 1),
    CONSTRAINT CK_KanbanColumns_WIPLimit CHECK (WIPLimit IS NULL OR WIPLimit > 0)
);

/* ---------- FR-07 / FR-09 / FR-10 : task cards ---------- */
CREATE TABLE TaskCards (
    TaskID      INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ColumnID    INT           NOT NULL,
    Title       NVARCHAR(200) NOT NULL,
    Description NVARCHAR(MAX) NULL,
    Priority    NVARCHAR(20)  NOT NULL DEFAULT 'Medium',
    DueDate     DATETIME2(7)  NULL,
    Version     INT           NOT NULL DEFAULT 1,   -- optimistic lock, used by FR-14 later
    TaskCode    NVARCHAR(30)  NULL,
    CreatedBy   INT           NULL,
    CreatedAt   DATETIME2(7)  NOT NULL CONSTRAINT DF_TaskCards_CreatedAt DEFAULT SYSDATETIME(),
    CONSTRAINT FK_TaskCards_KanbanColumns FOREIGN KEY (ColumnID) REFERENCES KanbanColumns(ColumnID) ON DELETE CASCADE,
    CONSTRAINT CK_TaskCards_Priority CHECK (Priority IN ('Low', 'Medium', 'High', 'Critical'))
);
CREATE UNIQUE INDEX UX_TaskCards_TaskCode ON TaskCards (TaskCode) WHERE TaskCode IS NOT NULL;

/* ---------- FR-08 : task assignees ---------- */
CREATE TABLE TaskAssignees (
    TaskID     INT          NOT NULL,
    UserID     INT          NOT NULL,
    AssignedAt DATETIME2(7) NOT NULL DEFAULT SYSDATETIME(),
    CONSTRAINT PK_TaskAssignees PRIMARY KEY (TaskID, UserID),
    CONSTRAINT FK_TaskAssignees_TaskCards FOREIGN KEY (TaskID) REFERENCES TaskCards(TaskID) ON DELETE CASCADE,
    CONSTRAINT FK_TaskAssignees_Users FOREIGN KEY (UserID) REFERENCES Users(UserID)
);
GO

/* ================= Phase 5 additions ================= */
/* ---------- Phase 5 tables (FR-11 .. FR-19). Idempotent. ---------- */

/* FR-11 : subtask checklist */
IF OBJECT_ID('dbo.Subtasks', 'U') IS NULL
CREATE TABLE Subtasks (
    SubtaskID   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    TaskID      INT           NOT NULL,
    Title       NVARCHAR(200) NOT NULL,
    IsCompleted BIT           NOT NULL DEFAULT 0,
    Position    INT           NOT NULL DEFAULT 0,
    CreatedAt   DATETIME2(7)  NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Subtasks_TaskCards FOREIGN KEY (TaskID) REFERENCES TaskCards(TaskID) ON DELETE CASCADE
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Subtasks_Task')
    CREATE INDEX IX_Subtasks_Task ON Subtasks (TaskID);
GO

/* FR-12 : attachment metadata (file bytes live encrypted on disk / object storage) */
IF OBJECT_ID('dbo.TaskAttachments', 'U') IS NULL
CREATE TABLE TaskAttachments (
    AttachmentID INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    TaskID       INT           NOT NULL,
    FileName     NVARCHAR(255) NOT NULL,
    StoredName   NVARCHAR(100) NOT NULL,
    ContentType  NVARCHAR(100) NOT NULL,
    SizeBytes    BIGINT        NOT NULL,
    Sha256       CHAR(64)      NOT NULL,
    UploadedBy   INT           NOT NULL,
    UploadedAt   DATETIME2(7)  NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_TaskAttachments_StoredName UNIQUE (StoredName),
    CONSTRAINT FK_TaskAttachments_TaskCards FOREIGN KEY (TaskID) REFERENCES TaskCards(TaskID) ON DELETE CASCADE,
    CONSTRAINT FK_TaskAttachments_Users FOREIGN KEY (UploadedBy) REFERENCES Users(UserID),
    CONSTRAINT CK_TaskAttachments_Size CHECK (SizeBytes > 0 AND SizeBytes <= 10485760)
);
GO

/* FR-13 : threaded comments */
IF OBJECT_ID('dbo.TaskComments', 'U') IS NULL
CREATE TABLE TaskComments (
    CommentID       INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    TaskID          INT           NOT NULL,
    ParentCommentID INT           NULL,
    AuthorID        INT           NOT NULL,
    Body            NVARCHAR(MAX) NOT NULL,
    CreatedAt       DATETIME2(7)  NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_TaskComments_TaskCards FOREIGN KEY (TaskID) REFERENCES TaskCards(TaskID) ON DELETE CASCADE,
    CONSTRAINT FK_TaskComments_Parent FOREIGN KEY (ParentCommentID) REFERENCES TaskComments(CommentID),
    CONSTRAINT FK_TaskComments_Users FOREIGN KEY (AuthorID) REFERENCES Users(UserID)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_TaskComments_Task')
    CREATE INDEX IX_TaskComments_Task ON TaskComments (TaskID, CreatedAt);
GO

/* FR-17 : labels */
IF OBJECT_ID('dbo.Labels', 'U') IS NULL
CREATE TABLE Labels (
    LabelID INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    BoardID INT          NOT NULL,
    Name    NVARCHAR(50) NOT NULL,
    Color   CHAR(7)      NOT NULL,
    CONSTRAINT UQ_Labels_Board_Name UNIQUE (BoardID, Name),
    CONSTRAINT FK_Labels_Boards FOREIGN KEY (BoardID) REFERENCES Boards(BoardID) ON DELETE CASCADE,
    CONSTRAINT CK_Labels_Color CHECK (Color LIKE '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]')
);
GO
/* TaskID has no FK on purpose: SQL Server rejects two cascade paths
   (Boards->Labels->TaskLabels and Boards->Columns->Tasks->TaskLabels).
   The AFTER DELETE trigger below keeps the table clean instead. */
IF OBJECT_ID('dbo.TaskLabels', 'U') IS NULL
CREATE TABLE TaskLabels (
    TaskID  INT NOT NULL,
    LabelID INT NOT NULL,
    CONSTRAINT PK_TaskLabels PRIMARY KEY (TaskID, LabelID),
    CONSTRAINT FK_TaskLabels_Labels FOREIGN KEY (LabelID) REFERENCES Labels(LabelID) ON DELETE CASCADE
);
GO
CREATE OR ALTER TRIGGER TR_TaskCards_CleanTaskLabels ON TaskCards AFTER DELETE AS
BEGIN
    SET NOCOUNT ON;
    DELETE TL FROM TaskLabels TL INNER JOIN deleted d ON TL.TaskID = d.TaskID;
END;
GO

/* FR-15 : append-only, hash-chained audit ledger (no FK so history outlives boards) */
IF OBJECT_ID('dbo.ActivityLogs', 'U') IS NULL
CREATE TABLE ActivityLogs (
    LogID      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    BoardID    INT           NOT NULL,
    ActorID    INT           NULL,
    EventType  NVARCHAR(40)  NOT NULL,
    EntityType NVARCHAR(30)  NULL,
    EntityID   INT           NULL,
    OldValue   NVARCHAR(MAX) NULL,
    NewValue   NVARCHAR(MAX) NULL,
    CreatedAt  DATETIME2(7)  NOT NULL,
    PrevHash   CHAR(64)      NOT NULL,
    EntryHash  CHAR(64)      NOT NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_ActivityLogs_Board')
    CREATE INDEX IX_ActivityLogs_Board ON ActivityLogs (BoardID, LogID);
GO
CREATE OR ALTER TRIGGER TR_ActivityLogs_Immutable ON ActivityLogs INSTEAD OF UPDATE, DELETE AS
BEGIN
    RAISERROR('ActivityLogs is append-only: UPDATE and DELETE are not allowed.', 16, 1);
END;
GO

/* FR-19 : notifications (in-app bell + email flag) */
IF OBJECT_ID('dbo.Notifications', 'U') IS NULL
CREATE TABLE Notifications (
    NotificationID INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    UserID         INT           NOT NULL,
    Type           NVARCHAR(30)  NOT NULL,
    Message        NVARCHAR(500) NOT NULL,
    LinkUrl        NVARCHAR(300) NULL,
    IsRead         BIT           NOT NULL DEFAULT 0,
    EmailSent      BIT           NOT NULL DEFAULT 0,
    RefKey         NVARCHAR(100) NULL,
    CreatedAt      DATETIME2(7)  NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Notifications_Users FOREIGN KEY (UserID) REFERENCES Users(UserID)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Notifications_User')
    CREATE INDEX IX_Notifications_User ON Notifications (UserID, IsRead, NotificationID DESC);
GO
/* one reminder per user per key (e.g. due_soon:42:2026-12-05) */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'UX_Notifications_RefKey')
    CREATE UNIQUE INDEX UX_Notifications_RefKey ON Notifications (UserID, RefKey) WHERE RefKey IS NOT NULL;
GO
