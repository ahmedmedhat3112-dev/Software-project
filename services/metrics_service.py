"""FR-20: cycle time, throughput and cumulative-flow metrics (pure functions)."""
import json
from datetime import datetime, timedelta

BUCKETS = [("< 1 h", 0, 1), ("1-4 h", 1, 4), ("4-24 h", 4, 24),
           ("1-3 d", 24, 72), ("3-7 d", 72, 168), ("> 7 d", 168, float("inf"))]


def done_column_ids(columns):
    """Columns named 'Done'; if none, the right-most column."""
    done = [c["column_id"] for c in columns if c["column_name"].strip().lower() == "done"]
    if done or not columns:
        return set(done)
    return {max(columns, key=lambda c: c["position"])["column_id"]}


def _moves(events):
    """CARD_MOVED events as (task_id, time, from_col, to_col), oldest first."""
    result = []
    for e in events:
        if e.event_type != "CARD_MOVED" or e.entity_id is None:
            continue
        try:
            old = json.loads(e.old_value or "{}")
            new = json.loads(e.new_value or "{}")
        except ValueError:
            continue
        result.append((e.entity_id, e.created_at, old.get("column_id"),
                       new.get("column_id")))
    return sorted(result, key=lambda m: m[1])


def completion_times(tasks, events, columns):
    """{task_id: datetime it first reached a Done column}."""
    done_ids = done_column_ids(columns)
    moves = _moves(events)
    completed = {}
    for task_id, when, _src, dst in moves:
        if dst in done_ids and task_id not in completed:
            completed[task_id] = when
    for task in tasks:
        if task["task_id"] not in completed and task["column_id"] in done_ids:
            first_move = next((m for m in moves if m[0] == task["task_id"]), None)
            if first_move is None:  # created straight in Done
                completed[task["task_id"]] = task["created_at"]
    return completed


def cycle_times_hours(tasks, events, columns):
    completed = completion_times(tasks, events, columns)
    created = {t["task_id"]: t["created_at"] for t in tasks}
    return [max((done - created[tid]).total_seconds() / 3600, 0.0)
            for tid, done in completed.items() if tid in created]


def lead_time_distribution(hours):
    counts = {label: 0 for label, _lo, _hi in BUCKETS}
    for value in hours:
        for label, low, high in BUCKETS:
            if low <= value < high:
                counts[label] += 1
                break
    return counts


def throughput_per_day(completed, days, today):
    start = today - timedelta(days=days - 1)
    series = {(start + timedelta(days=i)): 0 for i in range(days)}
    for when in completed.values():
        day = datetime(when.year, when.month, when.day)
        if day in series:
            series[day] += 1
    return [(d.strftime("%m-%d"), n) for d, n in sorted(series.items())]


def cumulative_flow(tasks, events, columns, days, today):
    """Per day: how many tasks sat in each column at the end of that day."""
    moves = _moves(events)
    first_source = {}
    for task_id, _when, src, _dst in moves:
        first_source.setdefault(task_id, src)
    result = []
    for i in range(days):
        day = today - timedelta(days=days - 1 - i)
        end = day.replace(hour=23, minute=59, second=59)
        counts = {c["column_id"]: 0 for c in columns}
        for task in tasks:
            if task["created_at"] > end:
                continue
            where = first_source.get(task["task_id"], task["column_id"])
            for tid, when, _src, dst in moves:
                if tid == task["task_id"] and when <= end:
                    where = dst
            if where in counts:
                counts[where] += 1
        result.append((day.strftime("%m-%d"), counts))
    return result


def compute_report(tasks, events, columns, now, days=14):
    today = datetime(now.year, now.month, now.day)
    completed = completion_times(tasks, events, columns)
    hours = cycle_times_hours(tasks, events, columns)
    done_ids = done_column_ids(columns)
    return {
        "total_tasks": len(tasks),
        "completed_tasks": len(completed),
        "open_tasks": sum(1 for t in tasks if t["column_id"] not in done_ids),
        "avg_cycle_hours": round(sum(hours) / len(hours), 2) if hours else None,
        "lead_time_distribution": lead_time_distribution(hours),
        "throughput": throughput_per_day(completed, days, today),
        "cumulative_flow": cumulative_flow(tasks, events, columns, days, today),
    }
