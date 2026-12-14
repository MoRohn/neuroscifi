"""v1 fix lane f4 (review finding 6), in a real Chromium under the real CSP: the note a confirmation leaves when the
owner's standing choice answered it ("Not asked: allowed by your standing choice (…)") belongs to that confirmation's
own outcome. The ask box's Discard (research.discard) goes ahead without the console's act(), so the note stayed
behind and was added to the next, unrelated outcome (here: switching a type of approval back to "ask each time").
Now the ask box's confirmations say their note themselves and leave nothing for the next action."""
from contextlib import closing
import time

from playwright.sync_api import expect

from neuroscifi.instance import approvals
from test_console_uat import go
from test_continuity_records_e2e import KESTREL, action, ask, console, line  # noqa: F401  (fixture)

ASKED_AGAIN = "Discard a stopped research: asked each time again, from the next time."


def test_f4_a_discard_the_standing_choice_allowed_leaves_no_note_for_the_next_action(console, new_page):  # noqa: F811
    with closing(console.db()) as db:
        approvals.choose(db, "research.discard", True, "cli", time.time())
    page = new_page(1440, 900)
    page.goto(console.url)
    ask(page, KESTREL)
    expect(line(page)).to_contain_text("Research queued")
    action(page, "Cancel").click()
    expect(line(page)).to_have_text(f"“{KESTREL}” stopped before it finished. Kept: nothing it had found. "
                                    "Nothing restarts by itself.", timeout=15_000)
    action(page, "Discard").click()
    expect(line(page)).to_have_text(f"“{KESTREL}” was discarded: what it had kept is forgotten.")
    expect(page.locator("#confirmDialog")).to_be_hidden()                            # not asked
    expect(page.locator("#announce")).to_contain_text(
        "Not asked: allowed by your standing choice (discard a stopped research).")
    go(page, "autonomy")                                                              # the next, unrelated action
    page.locator("label[for=approval-research-discard]").click()
    expect(page.locator("#approvalsStatus")).to_have_text(ASKED_AGAIN)
    with closing(console.db()) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
        assert approvals.skipped(db, "research.discard") is None
    assert not page.problems, page.problems
