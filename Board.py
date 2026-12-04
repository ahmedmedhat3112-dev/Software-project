
class Board:
    def __init__(
        self,
        board_id=None,
        workspace_id=None,
        board_name=None,
        description=None,
        visibility="Public",
        template_type="Standard Software Agile",
        sprint_start_date=None,
        sprint_end_date=None,
        created_by=None,
        created_at=None
    ):
        self.board_id = board_id
        self.workspace_id = workspace_id
        self.board_name = board_name
        self.description = description
        self.visibility = visibility
        self.template_type = template_type
        self.sprint_start_date = sprint_start_date
        self.sprint_end_date = sprint_end_date
        self.created_by = created_by
        self.created_at = created_at
