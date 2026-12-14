class Task:

    def __init__(
        self,
        column_id,
        title,
        description=None,
        task_code=None,
        created_by=None,
        created_at=None
    ):
        self.column_id = column_id
        self.title = title
        self.description = description
        self.task_code = task_code
        self.created_by = created_by
        self.created_at = created_at