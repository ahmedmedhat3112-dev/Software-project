"""Safe Markdown rendering and @mention parsing (FR-13)."""
import re

import markdown
from markupsafe import Markup, escape

MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_.\-]{2,40})")


def render_markdown(text):
    """HTML-escape first, then Markdown: user input can never inject HTML."""
    return Markup(markdown.markdown(str(escape(text or "")),
                                    extensions=["fenced_code"]))


def extract_mentions(text):
    """Unique lower-case handles found after '@' in the order they appear."""
    seen, handles = set(), []
    for match in MENTION_RE.finditer(text or ""):
        handle = match.group(1).rstrip(".-").lower()
        if handle and handle not in seen:
            seen.add(handle)
            handles.append(handle)
    return handles


def _aliases(member):
    full = (member.get("full_name") or "").strip().lower()
    email_local = (member.get("email") or "").split("@")[0].lower()
    parts = full.split()
    aliases = {email_local, "".join(parts), "_".join(parts), ".".join(parts)}
    if parts:
        aliases.add(parts[0])
    return {a for a in aliases if a}


def resolve_mentions(handles, members):
    """Match handles to workspace members.

    Returns (matched_members, unresolved_handles). A first name that matches
    several members notifies all of them.
    """
    matched, unresolved = [], []
    for handle in handles:
        found = [m for m in members if handle in _aliases(m)]
        if not found:
            unresolved.append(handle)
        for member in found:
            if member not in matched:
                matched.append(member)
    return matched, unresolved


def build_thread(comments):
    """Nest comments (list of dicts with comment_id / parent_comment_id)."""
    by_id = {c["comment_id"]: dict(c, replies=[]) for c in comments}
    roots = []
    for comment in by_id.values():
        parent = by_id.get(comment.get("parent_comment_id"))
        (parent["replies"] if parent else roots).append(comment)
    return roots
