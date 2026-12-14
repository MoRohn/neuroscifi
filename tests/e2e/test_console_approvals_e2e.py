"""The owner's standing choices about approvals in a real Chromium under the real CSP (owner's request of 2026-12-14,
instance/approvals.py, docs/guide/APPROVALS.md):
- a question of a type of approval (a statement of yours that may replace an earlier one) offers "Skip the approval
  on these going forward" beside its two answers; choosing it approves this one, saves the choice and says so;
  the next question of that type is not asked: the replacement is made and its question is answered "allowed by your
  standing choice (…)"; a monitor a phone proposes never carries the option (v1 fix lane f4), and a confirmation of
  another type (autonomous research on) is still asked with the option (the controls);
- the confirmation dialog offers the option while a type is asked; choosing it goes ahead, the next confirmation of
  that type is not opened and the status line says "Not asked: allowed by your standing choice (…)"; Autonomy →
  Approvals lists it as skipped, and its switch "Ask each time: …" asks it again from the next time;
- axe finds nothing serious or critical on the Approvals list and on a question with the option."""
from contextlib import closing
import time

from playwright.sync_api import expect

from conftest import AXE
from neuroscifi.instance import approvals
from neuroscifi.webcortex import knowledge, scheduler
from test_console_uat import Uat, go

PHONE = "pocket:" + "5e" * 8
ALLOWED_REPLACE = "allowed by your standing choice (replace what you said before)"
METRIC, IMPERIAL = "Reports for project Atlas use metric units", "Project Atlas reports use imperial units"
NAUTICAL = "Reports for project Atlas use nautical units"


def axe_clean(page, selector):
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("async (sel) => (await axe.run(document.querySelector(sel), {resultTypes: ['violations']}))"
                          ".violations.filter(v => ['serious', 'critical'].includes(v.impact)).map(v => v.id)",
                          selector)
    assert found == [], found


def test_a_question_offers_skipping_its_type_and_the_next_one_is_not_asked(tmp_path, new_page):
    u = Uat(tmp_path)
    try:
        label = approvals.skip_label("knowledge.replace")
        with closing(u.db()) as db:
            old = knowledge.assert_fact(db, METRIC, time.time())
            new = knowledge.assert_fact(db, IMPERIAL, time.time())
            (qid,) = db.execute("SELECT id FROM pending WHERE scope LIKE 'web:replaces:%'").fetchone()
            phone = scheduler.monitor_add(db, "numpy releases", time.time(), interval=86400, authorized_by=PHONE)
        page = new_page(1280, 900)
        page.goto(u.url)
        go(page, "questions")
        card = page.locator(f"#pendingList [data-pending='{qid}']")
        skip = card.locator(f"#skipfwd-{qid}")
        expect(skip).to_have_text(label)
        expect(skip).to_have_attribute("aria-label", f"{label} (question {qid})")
        expect(card.locator(f"#replace-{qid}")).to_be_visible()
        expect(card.locator(f"#keepboth-{qid}")).to_be_visible()
        expect(page.locator(f"#pendingList [data-pending='{phone['pending_id']}']")).to_contain_text("numpy releases")
        expect(page.locator(f"#skipfwd-{phone['pending_id']}")).to_have_count(0)    # a phone's: never the option
        skip.click()
        expect(page.locator("#pendingList")).not_to_contain_text("imperial units")
        with closing(u.db()) as db:
            assert approvals.skipped(db, "knowledge.replace")["surface"] == "console"
            assert knowledge.row(db, old["id"])["superseded_by"] == new["id"]
            third = knowledge.assert_fact(db, NAUTICAL, time.time())
            assert knowledge.row(db, new["id"])["superseded_by"] == third["id"]
            (second,) = db.execute("SELECT id FROM pending WHERE scope=?",
                                   (f"web:replaces:{third['id']}:{new['id']}",)).fetchone()
        page.locator("#refreshQuestions").click()
        go(page, "questions")
        expect(page.locator("#pendingList")).not_to_contain_text("nautical units")
        page.locator("#showResolved").check()
        go(page, "questions")
        expect(page.locator(f"#pendingList [data-pending='{second}']")).to_contain_text(ALLOWED_REPLACE)
        expect(page.locator(f"#skipfwd-{second}")).to_have_count(0)
        go_autonomy = page.locator("label.switch[for=autoSwitch]")             # control: another type still asks
        go(page, "autonomy")
        go_autonomy.click()
        expect(page.locator("#confirmDialog")).to_be_visible()
        expect(page.locator("#confirmSkip")).to_be_visible()
        page.locator("#confirmCancel").click()
        expect(page.locator("#autoSwitch")).not_to_be_checked()
    finally:
        u.close()


def test_the_confirmation_offers_skipping_and_autonomy_lists_and_asks_again(tmp_path, new_page):
    u = Uat(tmp_path)
    try:
        page = new_page(1280, 900)
        page.goto(u.url)
        go(page, "autonomy")
        row = page.locator("#approvalsItems li[data-type='autonomy.on']")
        expect(row.locator("[data-state]")).to_have_text("ask each time")
        expect(page.locator("#approvalsItems li[data-type='action.continue']")).to_contain_text("always asked")
        expect(page.locator("#approvalsItems li[data-type='action.continue'] input")).to_have_count(0)
        expect(page.locator("#approvalsItems input[role=switch]")).to_have_count(
            sum(1 for t in approvals.TYPES.values() if t.built))

        page.locator("label.switch[for=autoSwitch]").click()                 # asked: the dialog has the option
        expect(page.locator("#confirmDialog")).to_be_visible()
        expect(page.locator("#confirmSkip")).to_be_visible()
        expect(page.locator("#confirmSkip")).to_have_text(approvals.SKIP_LABEL)
        page.locator("#confirmSkip").click()
        expect(page.locator("#confirmDialog")).to_be_hidden()
        expect(page.locator("#autoSwitchStatus")).to_contain_text("Autonomous research is on")
        expect(page.locator("#autoSwitchStatus")).to_contain_text(
            "From now on this is not asked (Turn on research without being asked); Autonomy → Approvals asks it again.")
        go(page, "autonomy")
        expect(row.locator("[data-state]")).to_contain_text("skipped since")
        expect(row.locator("[data-state]")).to_contain_text("on the console")

        page.locator("label.switch[for=autoSwitch]").click()                 # off: never asked
        expect(page.locator("#autoSwitch")).not_to_be_checked()
        go(page, "autonomy")
        page.locator("label.switch[for=autoSwitch]").click()                 # on again: not asked, and said so
        expect(page.locator("#confirmDialog")).to_be_hidden()
        expect(page.locator("#autoSwitchStatus")).to_contain_text(
            "Not asked: allowed by your standing choice (turn on research without being asked).")
        expect(page.locator("#autoSwitch")).to_be_checked()

        go(page, "autonomy")                                                  # ask it again from the next time
        switch = page.locator("#approval-autonomy-on")
        expect(switch).not_to_be_checked()
        page.locator("label[for=approval-autonomy-on]").click()
        expect(page.locator("#approvalsStatus")).to_have_text(
            "Turn on research without being asked: asked each time again, from the next time.")
        expect(switch).to_be_checked()
        expect(row.locator("[data-state]")).to_have_text("ask each time")
        page.locator("label.switch[for=autoSwitch]").click()                 # off
        go(page, "autonomy")
        page.locator("label.switch[for=autoSwitch]").click()                 # on: asked again
        expect(page.locator("#confirmDialog")).to_be_visible()
        expect(page.locator("#confirmSkip")).to_be_visible()
        page.locator("#confirmCancel").click()
        expect(page.locator("#autoSwitch")).not_to_be_checked()
        with closing(u.db()) as db:
            rows = db.execute("SELECT type, skip, by, surface FROM approval_choices ORDER BY id").fetchall()
        assert rows == [("autonomy.on", 1, "owner", "console"), ("autonomy.on", 0, "owner", "console")]
    finally:
        u.close()


def test_axe_finds_nothing_serious_on_the_option_and_the_list(tmp_path, new_page):
    u = Uat(tmp_path)
    try:
        with closing(u.db()) as db:
            knowledge.assert_fact(db, METRIC, time.time())
            knowledge.assert_fact(db, IMPERIAL, time.time())
            (asked,) = db.execute("SELECT id FROM pending WHERE scope LIKE 'web:replaces:%'").fetchone()
            approvals.choose(db, "memory.forget", True, "cli", time.time())
        for scheme in ("light", "dark"):
            page = new_page(1280, 900, color_scheme=scheme, bypass_csp=True)    # only so that axe can be injected
            page.goto(u.url)
            go(page, "questions")
            expect(page.locator(f"#skipfwd-{asked}")).to_be_visible()
            axe_clean(page, "#questions")
            go(page, "autonomy")
            expect(page.locator("#approvalsItems li[data-type='memory.forget'] [data-state]")).to_contain_text(
                "on the command line")
            axe_clean(page, "#autonomy")
    finally:
        u.close()
