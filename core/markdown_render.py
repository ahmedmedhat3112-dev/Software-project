import bleach
import markdown
from markupsafe import Markup

_TAGS = [
    "p", "br", "hr", "strong", "em", "del", "code", "pre", "blockquote",
    "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "a",
    "table", "thead", "tbody", "tr", "th", "td",
]
_ATTRS = {"a": ["href", "title"]}
_PROTOCOLS = ["http", "https", "mailto"]


def render_markdown(text):
    """Markdown -> sanitized HTML. Raw HTML typed by users is shown as text,
    and code blocks keep their characters (<, >, &) exactly as typed."""
    html = markdown.markdown(
        text or "",
        extensions=["fenced_code", "tables", "nl2br"]
    )
    return Markup(
        bleach.clean(
            html,
            tags=_TAGS,
            attributes=_ATTRS,
            protocols=_PROTOCOLS,
            strip=False
        )
    )
