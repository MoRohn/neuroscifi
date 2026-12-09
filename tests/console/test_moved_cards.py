"""LIVING S3a (ADR-119): the console page against the table of homes of the Research page's four management cards. Each
moved id and sentence is in its new page's section and nowhere in `section#research`; ADR-119's table lists each id
with its home. Pure Python over index.html; the browser test tests/e2e/test_console_moved_cards.py checks what only a
running page builds (the monitor buttons, the why-text, llmState) and that each still acts."""
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "src" / "neuroscifi" / "console" / "web" / "index.html"
ADR = ROOT / "docs" / "architecture" / "ARCHITECTURAL_DECISIONS.md"

# The table of homes: each home's section, the ids it holds in the markup, and its sentences, word for word.
HOMES = {
    "privacy": {"ids": ["h-websettings", "webSummary", "webSettings", "webSwitches", "swEnabled", "swAutonomous",
                        "swPocket", "swBrowser", "swPocketRecent", "webSettingsStatus"],
                "words": ["Change web settings", "Owner switches"]},
    "monitors": {"ids": ["h-monitors", "monitorList", "monitorForm", "monTopic", "monHours", "monMode", "monitorBtn",
                         "monitorStatus"],
                 "words": ["A monitor re-runs a topic on a schedule and records a finding only when something meaningful "
                           "changed.", "Kind of research", "Add monitor"]},
    "overview": {"ids": ["h-providers", "providerTable", "h-reasoning", "llmStatus"],
                 "words": ["As recorded by the last research runs; opening this page contacts nothing.",
                           "Opening this page asks the configured model endpoint for its state (nsf llm status)."]},
}
# Built by console.js on its page, not in the markup: the table of ADR-119 lists them with their home all the same.
BUILT = {"monitors": ["monitorBtn-why", "confirmDialog"], "overview": ["llmState"]}
STATUS = {"webSettingsStatus": "privacy", "monitorStatus": "monitors"}
HEADINGS = {"h-websettings": ("h2", "privacy"), "h-monitors": ("h1", "monitors"), "h-providers": ("h2", "overview"),
            "h-reasoning": ("h2", "overview")}


class Sections(HTMLParser):
    """Each element id, its tag, attributes and the view section around it; each view section's text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.where, self.text = [], {}, {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        section = next((s for t, s in reversed(self.stack) if s), None)
        if tag == "section" and "view" in (a.get("class") or "").split():
            section = a.get("id")
        if a.get("id"):
            self.where[a["id"]] = (tag, a, section)
        if tag not in {"input", "meta", "link", "br", "img"}:
            self.stack.append((tag, section if tag == "section" else None))

    def handle_endtag(self, tag):
        while self.stack:
            if self.stack.pop()[0] == tag:
                break

    def handle_data(self, data):
        section = next((s for t, s in reversed(self.stack) if s), None)
        if section:
            self.text[section] = self.text.get(section, "") + data


@pytest.fixture(scope="module")
def page():
    p = Sections()
    p.feed(PAGE.read_text())
    return p


def norm(text):
    return " ".join(text.split())


@pytest.mark.parametrize("home", HOMES)
def test_each_moved_id_and_sentence_is_in_its_new_page_and_none_on_research(page, home):
    for i in HOMES[home]["ids"]:
        assert i in page.where, f"#{i} is gone from the page"
        assert page.where[i][2] == home, f"#{i} is in #{page.where[i][2]}, its home is #{home}"
    for words in HOMES[home]["words"]:
        assert words in norm(page.text[home]), f"{words!r} is not on #{home}"
        assert words not in norm(page.text["research"]), f"{words!r} is still on Research"


def test_status_lines_headings_and_the_closed_settings(page):
    for i, home in STATUS.items():
        tag, attrs, section = page.where[i]
        assert (attrs.get("role"), section) == ("status", home), i
    for i, (tag, home) in HEADINGS.items():
        assert page.where[i][0] == tag and page.where[i][1].get("tabindex") == "-1" and page.where[i][2] == home, i
    assert "open" not in page.where["webSettings"][1], "Change web settings is closed by default"


def test_research_keeps_its_own(page):
    for i in ("h-research", "refreshResearch", "webOff", "webEnable", "webOffStatus", "reportCard", "askHistory",
              "taskList", "researchLive"):
        assert page.where[i][2] == "research", i
    assert page.where["researchLive"][1].get("aria-live") == "polite"


def test_the_decision_record_lists_every_home():
    adr = ADR.read_text()
    start = adr.index("# ADR-119 ")
    body = adr[start:adr.find("\n# ADR-", start + 1) if "\n# ADR-" in adr[start + 1:] else len(adr)]
    rows = [line for line in body.splitlines() if line.strip().startswith("| ") and "`#" in line]
    for home, spec in HOMES.items():
        row = next((r for r in rows if f"`#{home}`" in r.split("|")[2]), None)
        assert row, f"ADR-119's table has no row for #{home}"
        for i in spec["ids"] + BUILT.get(home, []):
            assert any(f"`{i}`" in r for r in rows if f"`#{home}`" in r.split("|")[2]), f"ADR-119: {i} not under #{home}"
