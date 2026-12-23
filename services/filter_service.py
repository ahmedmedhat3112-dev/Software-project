"""FR-16: keyword + multi-facet filtering (same rules as the browser filter)."""
from datetime import datetime


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:  # "2026-12-06", "2026-12-06T10:00" and "2026-12-06T10:00:00.123"
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def filter_cards(cards, query="", priorities=(), assignee_ids=(), label_ids=(),
                 due_from=None, due_to=None):
    """Return the cards matching ALL given facets (empty facet = no filter)."""
    query = (query or "").strip().lower()
    priorities = {p.lower() for p in priorities}
    assignee_ids = {int(a) for a in assignee_ids}
    label_ids = {int(l) for l in label_ids}
    start, end = _parse_date(due_from), _parse_date(due_to)
    if end is not None and isinstance(due_to, str) and len(due_to) == 10:
        end = end.replace(hour=23, minute=59, second=59)

    result = []
    for card in cards:
        if query:
            haystack = " ".join([
                str(card.get("title", "")), str(card.get("task_code", "")),
                str(card.get("description", "")),
                " ".join(a["name"] for a in card.get("assignees", [])),
                " ".join(l["name"] for l in card.get("labels", [])),
            ]).lower()
            if query not in haystack:
                continue
        if priorities and str(card.get("priority", "")).lower() not in priorities:
            continue
        if assignee_ids and not assignee_ids & {a["id"] for a in card.get("assignees", [])}:
            continue
        if label_ids and not label_ids & {l["id"] for l in card.get("labels", [])}:
            continue
        if start or end:
            due = _parse_date(card.get("due_date"))
            if due is None or (start and due < start) or (end and due > end):
                continue
        result.append(card)
    return result
