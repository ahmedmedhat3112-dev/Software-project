"""FR-20: CSV / JSON export and SVG charts."""
import csv
import io
from datetime import datetime

from services import chart_service, export_service

COLUMNS = [{"column_id": 1, "column_name": "To Do", "position": 1, "wip_limit": 2},
           {"column_id": 2, "column_name": "Done", "position": 2, "wip_limit": None}]
CARDS = [{"task_id": 1, "task_code": "KBN-1", "title": "=HYPERLINK(\"evil\")", "description": "d",
          "priority": "High", "column_id": 1, "due_date": datetime(2026, 12, 6, 9, 0),
          "created_at": datetime(2026, 12, 1), "assignees": [{"id": 1, "name": "Ahmed"}],
          "labels": [{"id": 1, "name": "Backend"}], "subtasks": {"done": 1, "total": 2}},
         {"task_id": 2, "task_code": "KBN-2", "title": "Plain", "priority": "Low",
          "column_id": 2, "assignees": [], "labels": []}]


def test_csv_has_header_and_one_row_per_card():
    rows = list(csv.reader(io.StringIO(export_service.to_csv(COLUMNS, CARDS))))
    assert rows[0] == export_service.CSV_HEADERS and len(rows) == 3
    assert rows[1][2] == "To Do" and rows[1][7:9] == ["1", "2"]


def test_csv_neutralises_formula_injection():
    rows = list(csv.reader(io.StringIO(export_service.to_csv(COLUMNS, CARDS))))
    assert rows[1][1].startswith("'=")


def test_json_export_groups_cards_by_column():
    data = export_service.build_export({"board_id": 5, "board_name": "S1"}, COLUMNS, CARDS)
    assert data["board"]["name"] == "S1"
    assert [len(c["tasks"]) for c in data["columns"]] == [1, 1]
    assert data["columns"][0]["tasks"][0]["due_date"].startswith("2026-12-06")
    assert data["columns"][0]["tasks"][0]["assignees"] == ["Ahmed"]


def test_bar_chart_is_valid_svg_with_escaped_labels():
    svg = str(chart_service.bar_chart(["<b>x</b>", "y"], [3, 1], "T"))
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "<b>x</b>" not in svg and "&lt;b&gt;" in svg
    assert svg.count("<rect") == 2


def test_stacked_area_chart_draws_one_polygon_per_series():
    svg = str(chart_service.stacked_area_chart(
        ["a", "b", "c"], {"To Do": [1, 2, 3], "Done": [0, 1, 1]}, "CFD"))
    assert svg.count("<polygon") == 2 and "To Do" in svg


def test_charts_survive_empty_data():
    assert "<svg" in str(chart_service.bar_chart([], [], "empty"))
    assert "<svg" in str(chart_service.stacked_area_chart([], {}, "empty"))
