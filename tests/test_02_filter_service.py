"""FR-16: keyword + faceted filtering."""
from services.filter_service import filter_cards

CARDS = [
    {"task_id": 1, "task_code": "KBN-1", "title": "Fix login bug", "description": "oauth",
     "priority": "Critical", "due_date": "2026-12-06T10:00:00",
     "assignees": [{"id": 1, "name": "Ahmed"}], "labels": [{"id": 7, "name": "Backend"}]},
    {"task_id": 2, "task_code": "KBN-2", "title": "Design logo", "description": "",
     "priority": "Low", "due_date": None, "assignees": [], "labels": [{"id": 8, "name": "Frontend"}]},
    {"task_id": 3, "task_code": "KBN-3", "title": "Write docs", "description": "login page",
     "priority": "High", "due_date": "2026-12-20T09:00:00",
     "assignees": [{"id": 2, "name": "Zeyad"}], "labels": []},
]


def ids(result):
    return [c["task_id"] for c in result]


def test_no_filters_returns_everything():
    assert ids(filter_cards(CARDS)) == [1, 2, 3]


def test_query_matches_title_description_assignee_label_and_code():
    assert ids(filter_cards(CARDS, query="login")) == [1, 3]
    assert ids(filter_cards(CARDS, query="zeyad")) == [3]
    assert ids(filter_cards(CARDS, query="frontend")) == [2]
    assert ids(filter_cards(CARDS, query="kbn-2")) == [2]


def test_priority_filter_is_case_insensitive_multi():
    assert ids(filter_cards(CARDS, priorities=["critical", "LOW"])) == [1, 2]


def test_assignee_and_label_filters():
    assert ids(filter_cards(CARDS, assignee_ids=[2])) == [3]
    assert ids(filter_cards(CARDS, label_ids=["7"])) == [1]


def test_due_window_excludes_cards_without_due_date():
    assert ids(filter_cards(CARDS, due_from="2026-12-01", due_to="2026-12-10")) == [1]


def test_due_to_date_only_is_inclusive_of_whole_day():
    assert ids(filter_cards(CARDS, due_to="2026-12-06")) == [1]


def test_facets_combine_with_and():
    assert ids(filter_cards(CARDS, query="login", priorities=["High"])) == [3]
    assert filter_cards(CARDS, query="login", priorities=["Low"]) == []
