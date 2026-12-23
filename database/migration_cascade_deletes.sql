/* ============================================================
   For an EXISTING TaskHarbor (created before this fix).
   Makes deletes cascade so that deleting a workspace, board or
   column no longer fails on foreign keys. Keeps all data.
   Safe to run more than once.
   ============================================================ */
USE TaskHarbor;
GO
IF OBJECT_ID('FK_Boards_Workspaces') IS NOT NULL ALTER TABLE Boards DROP CONSTRAINT FK_Boards_Workspaces;
ALTER TABLE Boards ADD CONSTRAINT FK_Boards_Workspaces
    FOREIGN KEY (WorkspaceID) REFERENCES Workspaces(WorkspaceID) ON DELETE CASCADE;
GO
IF OBJECT_ID('FK_TaskCards_KanbanColumns') IS NOT NULL ALTER TABLE TaskCards DROP CONSTRAINT FK_TaskCards_KanbanColumns;
ALTER TABLE TaskCards ADD CONSTRAINT FK_TaskCards_KanbanColumns
    FOREIGN KEY (ColumnID) REFERENCES KanbanColumns(ColumnID) ON DELETE CASCADE;
GO
IF OBJECT_ID('FK_TaskAssignees_TaskCards') IS NOT NULL ALTER TABLE TaskAssignees DROP CONSTRAINT FK_TaskAssignees_TaskCards;
ALTER TABLE TaskAssignees ADD CONSTRAINT FK_TaskAssignees_TaskCards
    FOREIGN KEY (TaskID) REFERENCES TaskCards(TaskID) ON DELETE CASCADE;
GO
