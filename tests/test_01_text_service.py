"""FR-13: Markdown safety, @mention parsing and comment threads."""
from services.text_service import (build_thread, extract_mentions, render_markdown,
                                   resolve_mentions)

MEMBERS = [
    {"user_id": 1, "full_name": "Ahmed Zayed", "email": "ahmed@taskharbor.test"},
    {"user_id": 2, "full_name": "Zeyad Yasser", "email": "zeyad@taskharbor.test"},
    {"user_id": 3, "full_name": "Zeyad Mostafa", "email": "zm@taskharbor.test"},
]


def test_markdown_renders_formatting():
    assert "<strong>bold</strong>" in render_markdown("**bold**")


def test_markdown_escapes_html_injection():
    html = str(render_markdown("<script>alert(1)</script> <img src=x onerror=1>"))
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html


def test_extract_mentions_unique_lowercase_in_order():
    assert extract_mentions("hi @Zeyad and @ahmed, again @zeyad.") == ["zeyad", "ahmed"]


def test_email_addresses_are_not_mentions():
    assert extract_mentions("write to me@example.com") == []


def test_resolve_by_email_local_and_full_name():
    matched, unresolved = resolve_mentions(["ahmed", "zeyadyasser", "nobody"], MEMBERS)
    assert [m["user_id"] for m in matched] == [1, 2]
    assert unresolved == ["nobody"]


def test_ambiguous_first_name_matches_everyone():
    matched, _ = resolve_mentions(["zeyad"], MEMBERS)
    assert {m["user_id"] for m in matched} == {2, 3}


def test_build_thread_nests_replies():
    flat = [{"comment_id": 1, "parent_comment_id": None},
            {"comment_id": 2, "parent_comment_id": 1},
            {"comment_id": 3, "parent_comment_id": 2},
            {"comment_id": 4, "parent_comment_id": None}]
    roots = build_thread(flat)
    assert [r["comment_id"] for r in roots] == [1, 4]
    assert roots[0]["replies"][0]["replies"][0]["comment_id"] == 3
