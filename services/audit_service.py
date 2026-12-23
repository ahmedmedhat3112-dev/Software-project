"""FR-15: tamper-evident audit ledger (SHA-256 hash chain per board)."""
import hashlib
import json
from datetime import datetime, timezone

from repositories.audit_repository import AuditRepository, GENESIS_HASH

EVENT_LABELS = {
    "CARD_CREATED": "Card created", "CARD_MOVED": "Card moved",
    "CARD_ASSIGNED": "Card assigned",
    "CARD_UPDATED": "Card edited", "CARD_DELETED": "Card deleted", "PRIORITY_CHANGED": "Priority changed",
    "COLUMN_ADDED": "Column added", "COLUMN_RENAMED": "Column renamed",
    "COLUMN_DELETED": "Column deleted", "COLUMNS_REORDERED": "Columns reordered",
    "WIP_LIMIT_CHANGED": "WIP limit changed", "BOARD_CREATED": "Board created",
    "COMMENT_ADDED": "Comment added", "SUBTASK_ADDED": "Subtask added",
    "SUBTASK_TOGGLED": "Subtask toggled", "SUBTASK_DELETED": "Subtask deleted",
    "ATTACHMENT_ADDED": "Attachment added", "ATTACHMENT_DELETED": "Attachment deleted",
    "LABEL_CREATED": "Label created", "LABEL_DELETED": "Label deleted",
    "LABELS_CHANGED": "Card labels changed", "EXPORT": "Data exported",
}


FIELD_LABELS = {"title": "Title", "description": "Description", "priority": "Priority",
                "due_date": "Due date", "column_name": "Column", "name": "Name",
                "color": "Color", "file": "File", "size": "Size", "wip_limit": "WIP limit",
                "task_code": "Task", "comment_id": "Comment", "assignee_ids": "Assignees",
                "label_ids": "Labels"}


def _load(value):
    if not value:
        return {}
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return {"value": value}
    return data if isinstance(data, dict) else {"value": data}


def _text(key, value, names):
    if value is None or value == "" or value == []:
        return "None"
    if key in ("assignee_ids", "label_ids"):
        lookup = names.get(key, {})
        return ", ".join(lookup.get(str(item), f"#{item}") for item in value)
    if key == "size":
        return f"{max(1, round(value / 1024))} KB"
    if key == "comment_id":
        return f"#{value}"
    if key == "due_date":
        return str(value).replace("T", " ")[:16]
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def describe_change(event_type, old_value, new_value, names=None):
    """Readable rows for the activity page. Display only: the stored ledger
    (and so the hash chain) is left untouched."""
    old, new, names = _load(old_value), _load(new_value), names or {}
    if event_type == "SUBTASK_TOGGLED":
        state = lambda data: "Done" if data.get("completed") else "Not done"
        title = new.get("title") or old.get("title") or "Subtask"
        return [{"field": title, "old": state(old), "new": state(new)}]
    rows = []
    for key in list(dict.fromkeys([*old, *new])):
        if key == "column_id" and ("column_name" in old or "column_name" in new):
            continue
        if key == "override":
            if new.get(key):
                rows.append({"field": "WIP limit", "old": None, "new": "Overridden"})
            continue
        before, after = old.get(key), new.get(key)
        if old and new and before == after:
            continue
        label = FIELD_LABELS.get(key, key.replace("_", " ").capitalize())
        if event_type.startswith("SUBTASK") and key == "title":
            label = "Subtask"
        if key == "description" and old and new:
            rows.append({"field": label, "old": None, "new": "Edited"})
            continue
        rows.append({"field": label,
                     "old": _text(key, before, names) if key in old else None,
                     "new": _text(key, after, names) if key in new else None,
                     "removed": key in old and key not in new and not new})
    return rows


def _dump(value):
    if value is None:
        return None
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True,
                                                           ensure_ascii=False)


def compute_hash(prev_hash, board_id, actor_id, event_type, entity_type,
                 entity_id, old_value, new_value, created_at):
    payload = "|".join(str(x) for x in (
        prev_hash, board_id, actor_id, event_type, entity_type, entity_id,
        old_value, new_value, created_at.strftime("%Y-%m-%dT%H:%M:%S.%f")))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_event(board_id, actor_id, event_type, entity_type=None, entity_id=None,
                 old_value=None, new_value=None, repository=None):
    """Append an event. Never raises: a failing audit write must not break
    the user's action (the failure is printed so it shows up in logs)."""
    repository = repository or AuditRepository()
    created_at = datetime.now(timezone.utc).replace(tzinfo=None)
    old_value, new_value = _dump(old_value), _dump(new_value)
    try:
        return repository.append(
            board_id, actor_id, event_type, entity_type, entity_id,
            old_value, new_value, created_at,
            lambda prev: compute_hash(prev, board_id, actor_id, event_type,
                                      entity_type, entity_id, old_value,
                                      new_value, created_at),
        )
    except Exception as error:  # pragma: no cover - defensive
        print(f"Audit write failed: {error}")
        return None


def verify_chain(entries):
    """entries: ActivityEntry list in ascending order.

    Returns (is_valid, first_broken_log_id or None).
    """
    prev = GENESIS_HASH
    for entry in entries:
        expected = compute_hash(prev, entry.board_id, entry.actor_id,
                                entry.event_type, entry.entity_type,
                                entry.entity_id, entry.old_value,
                                entry.new_value, entry.created_at)
        if entry.prev_hash != prev or entry.entry_hash != expected:
            return False, entry.log_id
        prev = entry.entry_hash
    return True, None
