"""tests/e2e/nav.py's go(page, dest) in a real browser. The console (since package 3B) has no sidebar: every one of its
destinations is reached through the menu, and a destination it does not have raises. Pocket has the same shell since
package 3C: every one of its destinations is reached through its menu, one page at a time, and the console's own pages
raise."""
import pytest
from playwright.sync_api import expect

from conftest import pair
from nav import current, destinations, go
from test_console import console  # noqa: F401  (fixture)
from test_pocket_research_e2e import Spark

# The console (src/neuroscifi/console/web/index.html): a section for each of these and an entry in the menu, no #nav.
CONSOLE_TODAY = ["presence", "voice", "research", "questions", "artifacts", "knowledge", "monitors", "teach", "evidence",
                 "graphs", "memory", "learned", "growth", "overview", "autonomy", "checkpoints", "places", "trash", "phones", "privacy", "appearance",
                 "install"]
# Pocket (pocket/web/index.html, since package 3C): a section for each of these and an entry in its menu; research and
# voice show only when the paired Spark offers them (research-ui.mjs, pocket-voice.mjs), so the test pairs with a
# Spark that has research on.
POCKET_TODAY = ["presence", "research", "voice", "field", "localmem", "evening", "spark", "appearance"]
NOT_YET = {"console": [], "pocket": []}


@pytest.mark.parametrize("app, today", [("console", CONSOLE_TODAY), ("pocket", POCKET_TODAY)])
def test_the_lists_here_cover_the_table(app, today):
    assert sorted(today + NOT_YET[app]) == sorted(e["id"] for e in destinations() if e["app"] == app)


def test_go_reaches_every_console_destination_on_todays_page(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    expect(page.locator("#nav")).to_have_count(0)
    expect(page.locator("#menuBtn")).to_be_visible()
    for dest in CONSOLE_TODAY:
        go(page, dest)
        assert current(page) == dest
        entry = next(e for e in destinations() if e["app"] == "console" and e["id"] == dest)
        expect(page.locator(f"#{entry['sections'][0]}")).to_be_visible()
    for dest in ("field", "localmem", "nosuch"):   # Pocket's own pages, and no page at all
        with pytest.raises(KeyError, match=f"console has no destination '{dest}'"):
            go(page, dest)
    assert page.problems == []


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def test_go_reaches_every_pocket_section_on_todays_page(spark, new_page):
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    expect(page.locator("nav[aria-label='Sections']")).to_have_count(0)
    expect(page.locator("#menuBtn")).to_be_visible()
    for dest in POCKET_TODAY:
        go(page, dest)
        assert current(page) == dest
        entry = next(e for e in destinations() if e["app"] == "pocket" and e["id"] == dest)
        expect(page.locator(f"#{entry['sections'][0]}")).to_be_visible()
    for dest in ("memory", "phones", "nosuch"):   # the console's own pages, and no page at all
        with pytest.raises(KeyError, match=f"pocket has no destination '{dest}'"):
            go(page, dest)
    assert page.problems == []
