"""FR-20: JSON / CSV export of a whole board."""
import csv
import io
from datetime import datetime, timezone

CSV_HEADERS = ["Task Code", "Title", "Column", "Priority", "Due Date",
               "Assignees", "Labels", "Subtasks Done", "Subtasks Total", "Created At"]


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _csv_safe(value):
    """Neutralise spreadsheet formula injection (=, +, -, @ at the start)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def build_export(board, columns, cards):
    """cards: enriched dicts (assignees, labels, subtasks)."""
    by_column = {c["column_id"]: [] for c in columns}
    for card in cards:
        by_column.setdefault(card["column_id"], []).append({
            "task_id": card["task_id"], "task_code": card["task_code"],
            "title": card["title"], "description": card.get("description"),
            "priority": card["priority"], "due_date": _iso(card.get("due_date")),
            "created_at": _iso(card.get("created_at")),
            "assignees": [a["name"] for a in card.get("assignees", [])],
            "labels": [l["name"] for l in card.get("labels", [])],
            "subtasks": card.get("subtasks", {"done": 0, "total": 0}),
        })
    return {
        "board": {"board_id": board["board_id"], "name": board["board_name"],
                  "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "columns": [{"column_id": c["column_id"], "name": c["column_name"],
                     "position": c["position"], "wip_limit": c["wip_limit"],
                     "tasks": by_column.get(c["column_id"], [])} for c in columns],
    }


def to_csv(columns, cards):
    names = {c["column_id"]: c["column_name"] for c in columns}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_HEADERS)
    for card in cards:
        sub = card.get("subtasks", {"done": 0, "total": 0})
        writer.writerow([_csv_safe(v) for v in [
            card["task_code"], card["title"], names.get(card["column_id"], ""),
            card["priority"], _iso(card.get("due_date")) or "",
            "; ".join(a["name"] for a in card.get("assignees", [])),
            "; ".join(l["name"] for l in card.get("labels", [])),
            sub["done"], sub["total"], _iso(card.get("created_at")) or ""]])
    return out.getvalue()
