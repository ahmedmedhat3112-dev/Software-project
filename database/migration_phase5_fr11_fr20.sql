/* ============================================================
   Migration: Phase 5 (FR-11 to FR-20)
   Apply to an EXISTING TaskHarbor database. Adds 8 tables and 2
   triggers, changes nothing that already exists, keeps all data.
   Safe to run more than once.
   ============================================================ */
-- Set this SQLCMD variable to the exact DB_NAME from your local .env.
:setvar DatabaseName "TaskHarbor"
USE [$(DatabaseName)];
GO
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
