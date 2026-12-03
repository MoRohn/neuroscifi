"""tests/e2e/nav.py's go(page, dest) in a real browser, on today's pages (before the shell packages 3B and 3C): every
destination the page already has is reached, every other one raises the clear "not on this page yet" error."""
import pytest
from playwright.sync_api import expect

from conftest import pair
from nav import current, destinations, go
from test_console import console  # noqa: F401  (fixture)
from test_pocket_research_e2e import Spark

# Today's console (src/neuroscifi/console/web/index.html): a section and a #nav link for each of these.
CONSOLE_TODAY = ["overview", "teach", "evidence", "questions", "research", "autonomy", "knowledge", "artifacts",
                 "graphs", "checkpoints", "memory", "voice", "phones"]
# Pocket today (pocket/web/index.html): the sections exist; research and voice show only when the paired Spark offers
# them (research-ui.mjs, pocket-voice.mjs), so the test pairs with a Spark that has research on.
POCKET_TODAY = ["research", "voice", "field", "localmem", "evening", "spark"]
NOT_YET = {"console": ["presence", "growth", "privacy", "appearance"], "pocket": ["presence", "appearance"]}


@pytest.mark.parametrize("app, today", [("console", CONSOLE_TODAY), ("pocket", POCKET_TODAY)])
def test_the_lists_here_cover_the_table(app, today):
    assert sorted(today + NOT_YET[app]) == sorted(e["id"] for e in destinations() if e["app"] == app)


def test_go_reaches_every_console_destination_on_todays_page(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    expect(page.locator("#nav")).to_be_visible()
    for dest in CONSOLE_TODAY:
        go(page, dest)
        assert current(page) == dest
        expect(page.locator(f"#{dest}")).to_be_visible()
    for dest in NOT_YET["console"]:
        with pytest.raises(AssertionError, match=f"console has no '{dest}' on this page yet"):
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
    for dest in POCKET_TODAY:
        go(page, dest)
        entry = next(e for e in destinations() if e["app"] == "pocket" and e["id"] == dest)
        expect(page.locator(f"#{entry['sections'][0]}")).to_be_visible()
    for dest in NOT_YET["pocket"]:
        with pytest.raises(AssertionError, match=f"pocket has no '{dest}' on this page yet"):
            go(page, dest)
    assert page.problems == []
