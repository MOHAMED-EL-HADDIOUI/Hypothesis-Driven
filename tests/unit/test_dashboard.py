"""UI structure tests: required views, states, and accessibility hooks."""

from html.parser import HTMLParser
from pathlib import Path


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.roles = []
        self.aria_labels = 0
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if "role" in a:
            self.roles.append(a["role"])
        if "aria-label" in a or "aria-labelledby" in a:
            self.aria_labels += 1
        if tag == "html" and "lang" in a:
            self.lang = a["lang"]


def _collect():
    html = Path("dashboard/index.html").read_text(encoding="utf-8")
    js = Path("dashboard/app.js").read_text(encoding="utf-8")
    c = Collector()
    c.feed(html)
    return html, js, c


def test_required_views_exist():
    _, _, c = _collect()
    for panel in (
        "panel-overview",
        "panel-tape",
        "panel-prices",
        "panel-agents",
        "panel-exp",
        "panel-replay",
    ):
        assert panel in c.ids, panel
    assert c.roles.count("tab") == 6
    assert "log" in c.roles  # live region for the tape


def test_states_and_a11y_hooks():
    html, js, c = _collect()
    assert c.lang == "en"
    assert c.aria_labels >= 5
    assert "skip" in html.lower()  # skip link
    assert "prefers-reduced-motion" in html
    for token in ("disconnected", "reconnecting", "No ", "Could not load"):
        assert token in html or token in js
    assert "@media" in html  # responsive breakpoints


def test_ws_resilience_and_tokens():
    html = Path("dashboard/index.html").read_text(encoding="utf-8")
    _, js, _ = _collect()
    for token in ("backoffMs", "seenSeq", "encodeURIComponent", "--bg"):
        assert token in js or token in html
    assert "innerHTML" in js  # rendering present (escaped via esc())
    assert "function esc" in js  # XSS escaping helper
