/* ============================================================
   Migration: FR-03 four-role model, for an EXISTING database.
   'Member' becomes 'Contributor'. Keeps all data, safe to re-run.
   Run in SSMS with SQLCMD Mode, or with sqlcmd.
   ============================================================ */
/* sqlcmd defaults this to OFF, which breaks the filtered indexes */
SET QUOTED_IDENTIFIER ON;
GO
:setvar DatabaseName "TaskHarbor"
USE [$(DatabaseName)];
GO
/* drop the old role check, whatever it is called */
DECLARE @sql NVARCHAR(MAX) = N'';
SELECT @sql += N'ALTER TABLE WorkspaceMembers DROP CONSTRAINT ' + QUOTENAME(name) + N';'
FROM sys.check_constraints
WHERE parent_object_id = OBJECT_ID(N'dbo.WorkspaceMembers') AND definition LIKE N'%Role%';
EXEC sp_executesql @sql;
GO
UPDATE WorkspaceMembers SET Role = 'Contributor' WHERE Role = 'Member';
GO
ALTER TABLE WorkspaceMembers ADD CONSTRAINT CK_Workspace_Role
    CHECK (Role IN ('Owner', 'Admin', 'Manager', 'Contributor', 'Guest'));
GO
