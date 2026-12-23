"""FR-20: cycle time, throughput and cumulative-flow metrics."""
import json
from datetime import datetime, timedelta

from models.Phase5Models import ActivityEntry
from services import metrics_service as m

COLS = [{"column_id": 1, "column_name": "To Do", "position": 1, "wip_limit": None},
        {"column_id": 2, "column_name": "In Progress", "position": 2, "wip_limit": None},
        {"column_id": 3, "column_name": "Done", "position": 3, "wip_limit": None}]
NOW = datetime(2026, 12, 10, 12, 0)


def task(tid, col, created):
    return {"task_id": tid, "column_id": col, "created_at": created}


def move(log_id, tid, when, src, dst):
    return ActivityEntry(log_id, 5, 1, "A", "CARD_MOVED", "task", tid,
                         json.dumps({"column_id": src}), json.dumps({"column_id": dst}),
                         when, "p", "h")


def scenario():
    d = NOW - timedelta(days=4)
    tasks = [task(1, 3, d), task(2, 2, d), task(3, 3, d)]       # 3 was created in Done
    events = [move(1, 1, d + timedelta(hours=3), 1, 2),
              move(2, 1, d + timedelta(hours=6), 2, 3),         # task 1 cycle = 6 h
              move(3, 2, d + timedelta(hours=1), 1, 2)]
    return tasks, events


def test_done_column_detection_and_fallback():
    assert m.done_column_ids(COLS) == {3}
    renamed = [dict(c, column_name=n) for c, n in zip(COLS, ["A", "B", "C"])]
    assert m.done_column_ids(renamed) == {3}
    assert m.done_column_ids([]) == set()


def test_cycle_time_is_creation_to_first_arrival_in_done():
    tasks, events = scenario()
    hours = m.cycle_times_hours(tasks, events, COLS)
    assert sorted(round(h, 1) for h in hours) == [0.0, 6.0]  # task 3 = created in Done


def test_returning_to_done_twice_counts_first_arrival_only():
    tasks, events = scenario()
    events.append(move(4, 1, NOW, 3, 3))
    assert len(m.completion_times(tasks, events, COLS)) == 2


def test_lead_time_buckets():
    dist = m.lead_time_distribution([0.5, 2, 6, 30, 100, 400])
    assert list(dist.values()) == [1, 1, 1, 1, 1, 1]


def test_throughput_counts_completions_per_day():
    tasks, events = scenario()
    completed = m.completion_times(tasks, events, COLS)
    series = m.throughput_per_day(completed, 7, datetime(2026, 12, 10))
    assert len(series) == 7 and sum(n for _, n in series) == 2


def test_cumulative_flow_replays_history():
    tasks, events = scenario()
    cfd = m.cumulative_flow(tasks, events, COLS, 5, datetime(2026, 12, 10))
    first_day, last_day = cfd[0][1], cfd[-1][1]
    assert sum(first_day.values()) == 3 and sum(last_day.values()) == 3
    assert last_day[3] == 2 and last_day[2] == 1  # tasks 1 & 3 done, task 2 in progress


def test_compute_report_summary():
    tasks, events = scenario()
    report = m.compute_report(tasks, events, COLS, NOW)
    assert report["total_tasks"] == 3 and report["completed_tasks"] == 2
    assert report["open_tasks"] == 1 and report["avg_cycle_hours"] == 3.0
    assert len(report["cumulative_flow"]) == 14


def test_empty_board_has_no_average():
    report = m.compute_report([], [], COLS, NOW)
    assert report["avg_cycle_hours"] is None and report["completed_tasks"] == 0


def test_malformed_event_payloads_are_ignored():
    bad = ActivityEntry(1, 5, 1, "A", "CARD_MOVED", "task", 1, "not json", None, NOW, "p", "h")
    assert m.completion_times([task(1, 1, NOW)], [bad], COLS) == {}
