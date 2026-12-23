"""Plain data objects for the Phase 5 features (FR-11 .. FR-19)."""
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional


class _Base:
    def to_dict(self):
        data = asdict(self)
        for key, value in data.items():
            if isinstance(value, datetime):
                data[key] = value.isoformat()
        return data


@dataclass
class Subtask(_Base):
    subtask_id: int
    task_id: int
    title: str
    is_completed: bool = False
    position: int = 0


@dataclass
class Attachment(_Base):
    attachment_id: int
    task_id: int
    file_name: str
    stored_name: str
    content_type: str
    size_bytes: int
    sha256: str
    uploaded_by: int
    uploaded_at: Optional[datetime] = None

    @property
    def is_image(self):
        return self.content_type.startswith("image/")


@dataclass
class Comment(_Base):
    comment_id: int
    task_id: int
    author_id: int
    author_name: str
    body: str
    parent_comment_id: Optional[int] = None
    created_at: Optional[datetime] = None


@dataclass
class Label(_Base):
    label_id: int
    board_id: int
    name: str
    color: str


@dataclass
class Notification(_Base):
    notification_id: int
    user_id: int
    type: str
    message: str
    link_url: Optional[str] = None
    is_read: bool = False
    created_at: Optional[datetime] = None


@dataclass
class ActivityEntry(_Base):
    log_id: int
    board_id: int
    actor_id: Optional[int]
    actor_name: Optional[str]
    event_type: str
    entity_type: Optional[str]
    entity_id: Optional[int]
    old_value: Optional[str]
    new_value: Optional[str]
    created_at: datetime
    prev_hash: str
    entry_hash: str
