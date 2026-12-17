"""The forms read from the report's structure on the real pages (V1 P-a; presence/web/answer-model.mjs and
answer-frame.mjs), in Chromium under the real CSP: revision (before and after from report.change), dispute (the two
sides of a checked claim, each with its claims, its sources by site and their dates) and outcome (an action's result:
checked, acted; not checked, or not done, with the undo as the command to type). One finished report per form and per
fallback (tests/presence/answer_frame_fixtures.py STRUCTURE, FALLBACKS), opened as a person opens it, on the console
and on Pocket, in both themes, at desktop and phone widths, with axe; reduced motion states both values and plays
nothing. The leads are written by tests/presence/test_answer_forms.py from the fixtures' data."""
from contextlib import closing
from pathlib import Path
import sys

import pytest
from playwright.sync_api import expect

from neuroscifi.instance import store
from test_answer_frame_e2e import axe, pocket, show_report
from test_console_uat import Uat, go, open_report, task

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "presence"))
import answer_frame_fixtures as F  # noqa: E402
import test_answer_forms as forms  # noqa: E402

REPORTS = F.structure_reports()
HEADING = {"revision": "What changed", "dispute": "Where the sources disagree", "outcome": "What was done"}
SHOWN = [name for name, (_, form, _) in REPORTS.items() if form in HEADING]
FALLEN = [name for name, (_, form, _) in REPORTS.items() if form not in HEADING]
OVERFLOW = """() => [document.documentElement.scrollWidth - innerWidth,
    ...[...document.querySelectorAll('#answerFrame, #answerFrame *')].map(e => e.getBoundingClientRect().right - innerWidth)]"""


def objective(name):
    return f"{REPORTS[name][0]['question']} ({name})"


@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    for name, (report, _, _) in REPORTS.items():
        made = task(u, objective(name), status="completed", result=report,
                    mode="fact_verification" if report["mode"] == "act" else report["mode"])
        if report["mode"] == "act":           # an action task's row, as the nervous loop leaves it
            with closing(u.db()) as db, store.write(db):
                db.execute("UPDATE web_tasks SET mode='act' WHERE id=?", (made,))
    yield u
    u.close()


def opened(page, console, name):
    page.goto(console.url)
    go(page, "research")
    open_report(page, objective(name))
    return page.locator("#report #answerFrame")


def check_form(page, frame, name, form, surface):
    report = REPORTS[name][0]
    want = forms.expected(name, report)
    expect(frame).to_have_attribute("data-form", form)
    expect(frame.locator("h4")).to_have_text(HEADING[form])
    expect(frame.locator("#answerLead")).to_have_text(want["lead"])
    citation = "#src-" if surface == "console" else "#rsrc-"
    if form == "revision":
        expect(frame.locator(".answerchange")).to_have_count(1)
        expect(frame.locator(".answerpage")).to_contain_text(F.source(1)["url"])
        expect(frame.locator(".answerpage a").first).to_have_attribute("href", f"{citation}1")
        expect(frame.locator(".answerdiff del")).to_have_text([F.OLD_LENGTH])
        expect(frame.locator(".answerdiff ins")).to_have_text([F.GAUGE, F.NEW_LENGTH])
        expect(frame.locator(".answerdiff li")).to_have_text([f"Before: {F.OLD_LENGTH}", f"Now: {F.GAUGE}", f"Now: {F.NEW_LENGTH}"])
    if form == "dispute":
        sides = frame.locator(".answerdispute section")
        expect(sides.locator("h5")).to_have_text(["Supports the checked claim", "Contradicts the checked claim"])
        expect(sides.nth(1).locator(".answerclaims li")).to_have_count(1)        # the copied sentence, once
        expect(sides.nth(1).locator(".answersites li")).to_have_count(1)         # one site for its two pages
        expect(sides.nth(1).locator(".answersites li a")).to_have_count(2)
        expect(sides.nth(0).locator(".answersites li")).to_contain_text("published 2026-11-09")
        joined = frame.locator("#answerCautions li[data-answer-caution~='contradictions']")   # one sentence (ADR-151)
        expect(joined).to_have_text(["Sources contradict the claim that was checked, disagree about part of this answer and "
                                     "contradict a statement in it."])
        expect(joined).to_have_attribute("data-answer-caution", "contested claim-disputed contradictions verdict-disputed")
        expect(joined).to_be_visible()
    if form == "outcome":
        block = want["blocks"][0]
        expect(frame.locator(".answerchecked")).to_have_text(block["done"] + block["checked"] + block["notChecked"])
        expect(frame.locator(".answerundo code")).to_have_text([u["command"] for u in block["undo"]])
        expect(frame.locator("button, #answerTrust")).to_have_count(0)          # no page can undo; not research
    # the page's own model-answer list stays in its place below the frame
    if report.get("reasoning", {}).get("answer"):
        listing = page.locator("#report #modelAnswer" if surface == "console" else "#researchview #rmodelanswer")
        expect(listing).to_have_count(1)
        assert listing.evaluate("e => !document.getElementById('answerFrame').contains(e)")


# ---- the console -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("name", SHOWN)
def test_the_console_draws_each_structure_form(console, new_page, name, scheme):
    page = new_page(1440, 900, color_scheme=scheme, bypass_csp=True)       # bypass only so that axe can be injected
    frame = opened(page, console, name)
    check_form(page, frame, name, REPORTS[name][1], "console")
    if REPORTS[name][1] == "dispute":   # next to each other on a wide screen
        boxes = [frame.locator(".answerdispute section").nth(i).bounding_box() for i in (0, 1)]
        assert abs(boxes[0]["y"] - boxes[1]["y"]) < 1 and boxes[1]["x"] > boxes[0]["x"] + boxes[0]["width"] - 1, boxes
    assert axe(page, "#report") == [], name
    assert not page.problems, page.problems


@pytest.mark.parametrize("name", FALLEN)
def test_the_console_draws_a_broken_structure_as_before(console, new_page, name):
    page = new_page(1440, 900)
    frame = opened(page, console, name)
    form = REPORTS[name][1]
    expect(frame).to_have_attribute("data-form", form)
    expect(frame).to_have_attribute("data-rule", forms.expected(name, REPORTS[name][0])["rule"])
    expect(page.locator(".answerchange, .answerdispute, .answerundo")).to_have_count(0)
    assert not page.problems, page.problems


def test_a_revision_plays_its_change_in_place_once_and_reduced_motion_states_both(console, new_page):
    page = new_page(1440, 900)
    frame = opened(page, console, "revision")
    # the change arrives: the old value is struck and the new one comes in (a real change in the report)
    playing = frame.locator(".answerdiff ins").first.evaluate("e => e.getAnimations().map(a => a.animationName)")
    assert playing == ["answer-now"], playing
    still = new_page(1440, 900, reduced_motion="reduce")
    frame = opened(still, console, "revision")
    for selector in (".answerdiff del", ".answerdiff ins"):
        for el in frame.locator(selector).all():
            expect(el).to_be_visible()
            assert el.evaluate("e => e.getAnimations().length === 0 && getComputedStyle(e).opacity === '1'")
    expect(frame.locator(".answerdiff li").first).to_have_text(f"Before: {F.OLD_LENGTH}")
    assert not page.problems and not still.problems, (page.problems, still.problems)


def test_a_revision_citation_moves_focus_to_its_source(console, new_page):
    page = new_page(1440, 900)
    frame = opened(page, console, "revision")
    frame.locator(".answerpage a").first.click()
    expect(page.locator("#src-1")).to_be_focused()
    assert not page.problems, page.problems


@pytest.mark.parametrize("size", [(320, 568), (390, 844)], ids=["320", "390"])
def test_no_structure_form_overflows_a_narrow_console(console, new_page, size):
    page = new_page(*size, has_touch=True, is_mobile=True)
    page.goto(console.url)
    go(page, "research")
    for name in SHOWN:
        open_report(page, objective(name))
        expect(page.locator("#answerFrame")).to_have_attribute("data-form", REPORTS[name][1])
        assert max(page.evaluate(OVERFLOW)) <= 1, (name, size)
        if REPORTS[name][1] == "dispute":       # stacked when narrow: against below for
            boxes = [page.locator(".answerdispute section").nth(i).bounding_box() for i in (0, 1)]
            assert boxes[1]["y"] >= boxes[0]["y"] + boxes[0]["height"] - 1, boxes
    assert not page.problems, page.problems


# ---- Pocket ------------------------------------------------------------------------------------------------------------

@pytest.fixture
def spark(tmp_path):
    from test_pocket_research_e2e import Spark
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_pocket_draws_the_revision_and_the_dispute(spark, new_page, scheme):
    page = pocket(spark, new_page)
    page.emulate_media(color_scheme=scheme)
    for name in SHOWN + FALLEN:
        report, _, form = REPORTS[name]
        page.set_viewport_size({"width": 390, "height": 844})
        show_report(page, spark, report)
        frame = page.locator("#researchview #answerFrame")
        if form not in HEADING:         # an action is never sent to Pocket; a broken structure is drawn as before
            expect(frame).to_have_attribute("data-form", form)
            expect(page.locator(".answerchange, .answerdispute, .answerundo")).to_have_count(0)
            page.get_by_role("button", name="Close").click()
            continue
        check_form(page, frame, name, form, "pocket")
        for width, height in ((390, 844), (320, 568)):
            page.set_viewport_size({"width": width, "height": height})
            assert max(page.evaluate(OVERFLOW)) <= 1, (name, width)
        page.set_viewport_size({"width": 390, "height": 844})
        assert axe(page, "#researchview") == [], (name, scheme)
        page.get_by_role("button", name="Close").click()
    assert not page.problems, page.problems


def test_pocket_reads_the_trimmed_change_it_is_sent(spark, new_page):
    """phone_report sends ten statements of each list with how many there were: a longer list is not drawn as if it
    were whole (the document instead)."""
    page = pocket(spark, new_page)
    report = F.revision()
    report["change"]["pages"][0]["added"] = [f"New statement {i}." for i in range(12)]
    show_report(page, spark, report)
    expect(page.locator("#researchview #answerFrame")).to_have_attribute("data-form", "document")
    expect(page.locator("#researchview #answerFrame")).to_have_attribute("data-rule", "revision-unknown")
    assert not page.problems, page.problems
