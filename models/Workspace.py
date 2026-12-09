
class Workspace:
    def __init__(
        self,
        workspace_id=None,
        workspace_name=None,
        created_by=None,
        created_at=None,
        description=None,
        slug=None,
        is_archived=False
    ):
        self.workspace_id = workspace_id
        self.workspace_name = workspace_name
        self.created_by = created_by
        self.created_at = created_at
        self.description = description
        self.slug = slug
        self.is_archived = is_archived
