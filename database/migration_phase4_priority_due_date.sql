/* ============================================================
   Migration for teammates who ALREADY have a TaskHarbor created
   before Phase 4. Adds FR-09 (DueDate) and FR-10 (Priority).
   Safe to run more than once. Does not delete any data.
   ============================================================ */
-- Set this SQLCMD variable to the exact DB_NAME from your local .env.
:setvar DatabaseName "TaskHarbor"
USE [$(DatabaseName)];
GO
IF COL_LENGTH('TaskCards', 'Priority') IS NULL
    ALTER TABLE TaskCards ADD Priority NVARCHAR(10) NOT NULL
        CONSTRAINT DF_TaskCards_Priority DEFAULT 'Medium';
GO
IF COL_LENGTH('TaskCards', 'DueDate') IS NULL
    ALTER TABLE TaskCards ADD DueDate DATETIME2 NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_TaskCards_Priority')
    ALTER TABLE TaskCards ADD CONSTRAINT CK_TaskCards_Priority
        CHECK (Priority IN ('Low', 'Medium', 'High', 'Critical'));
GO
