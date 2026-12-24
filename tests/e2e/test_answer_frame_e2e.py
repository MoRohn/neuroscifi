"""The answer's frame on the real pages (LIVING S2b-2, ADR-116; presence/web/answer-frame.mjs), in Chromium under the
real CSP: one finished report per form (tests/presence/answer_frame_fixtures.py) planted in the instance and opened
as a person opens it. The console first: the form, each severe caution in words, every piece of today's report in
its home (the table of homes, walked), citations that move focus to the source, "n more" by keyboard, the memory
form's research action, no layout shift as the answer arrives, no overflow at 320 and 390 px, axe, and a report the
frame cannot draw shown exactly as today. Pocket's half is in the same file, below."""
from contextlib import closing
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import sys
import time

import pytest
from playwright.sync_api import Error as PlaywrightError, expect

import nav
from conftest import AXE, pair
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator
from neuroscifi.webcortex import state as wstate
from test_console_uat import Uat, go, open_report, task
from test_pocket_research_e2e import QUESTION, SPEECH, Spark, refresh, unlock
from test_pocket_research_e2e import ask as pocket_ask

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "presence"))
import answer_frame_fixtures as F  # noqa: E402
from test_answer_model import OLD_POCKET_SHAPE  # noqa: E402

REPORTS = F.all_reports()
SEVERE = {"contested": "Sources disagree about part of this answer.", "contradictions": "Some sources contradict others.",
          "conflicting": "Credible sources conflict, and neither side clearly outweighs the other.",
          "not-live": "Read from the cache, not checked live now."}
CONFLICT = ("Sources disagree about part of this answer; credible sources conflict, and neither side clearly outweighs "
            "the other.")
SAVED = ("From a saved copy last checked on "
         f"{datetime.fromtimestamp(REPORTS['memory'][0]['sources'][0]['retrieved_at'], timezone.utc):%Y-%m-%d}, not checked now.")


def listed(name):
    return 0 if name in F.UNLISTED or REPORTS[name][1] == "document" else len(REPORTS[name][0]["reasoning"]["answer"])


def objective(name):
    return f"{REPORTS[name][0]['question']} ({name})"


@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    for name, (report, _) in REPORTS.items():
        task(u, objective(name), status="completed", result=report, mode=report["mode"])
    yield u
    u.close()


def applies(when, name, surface):
    report, form = REPORTS[name]
    x = report.get("reasoning") or {}
    if when is None:
        return True
    if when == "light":
        return form != "document"
    if when == "listed":
        return form != "document" and name not in F.UNLISTED
    if when == "model":
        return str(x.get("generated_by", "")).startswith("model:")
    if when == "cautions":
        return name in F.CAUTIONED
    if when == "folds":
        return name in F.FOLDED[surface]
    if when in ("gaps", "note"):
        return bool(x.get(when))
    return bool(report.get(when))


def walk_homes(page, name, surface):
    """Every row of the table of homes that this report has: its piece is where the table says."""
    checked = 0
    for row in F.HOMES:
        for selector, state, when in row[surface]:
            if state == "n/a" or not applies(when, name, surface):
                continue
            target = page.locator(selector).first
            if state == "closed":
                expect(target).to_be_attached()
                assert target.evaluate("e => !e.open"), (name, selector)
            elif state == "folded":
                unfolds(page, target, (name, selector))
            else:
                expect(target).to_be_visible()
            if state == "above":
                assert target.evaluate("e => Boolean(e.compareDocumentPosition(document.getElementById('answerFrame')) "
                                       "& Node.DOCUMENT_POSITION_FOLLOWING)"), (name, selector)
            checked += 1
    return checked


def unfolds(page, target, why):
    """Collapsed by default (ADR-149): the piece is in the page, hidden inside its closed section; a click on the
    section's heading shows it, and a second click folds it again."""
    expect(target).to_be_attached()
    expect(target).to_be_hidden()
    fold = target.locator("xpath=ancestor::details[1]")
    assert fold.evaluate("d => !d.open && /^(section|rsection)$/.test(d.className)"), why
    fold.locator("xpath=./summary").click()
    expect(target).to_be_visible()
    fold.locator("xpath=./summary").click()
    expect(target).to_be_hidden()


def severe_words(page, name, surface):
    for words in SEVERE.values():
        if page.locator("#answerFrame").get_by_text(words, exact=True).count():
            expect(page.locator("#answerCautions li.severe", has_text=words)).to_be_visible()
    if name == "severe":
        # the three conflict cautions are one sentence that keeps each fact (ADR-151), said first and once
        joined = page.locator("#answerCautions li.severe", has_text=re.compile("disagree|conflict|contradict"))
        expect(joined).to_have_text([CONFLICT])
        expect(joined).to_have_attribute("data-answer-caution", "contested contradictions conflicting")
        expect(joined).to_be_visible()
    if name == "memory":       # said once, by the trust line: a saved copy, its date, not checked now
        expect(page.locator("#answerTrust")).to_have_text(SAVED)
        expect(page.locator("#answerFrame").get_by_text(SEVERE["not-live"])).to_have_count(0)


def folds_only_what_is_said_below(page, surface):
    """Whatever waits behind "n more" is a row its page's own sections say in words (F.FOLDABLE, written in the
    fixtures, not read from the module)."""
    folded = page.locator("#answerCautionsMore li").evaluate_all("l => l.map(e => e.dataset.answerCaution)")
    assert set(folded) <= F.FOLDABLE[surface], folded
    # those sections are folded by default (ADR-149): each is in the page and shows its words once opened
    if "limitations" in folded:
        unfolds(page, page.locator("#limitations" if surface == "console" else "#rsec-limitations ul"), "limitations")
    if "undated" in folded:
        unfolds(page, page.locator("#report ol.sources" if surface == "console" else "#researchview .rsources").get_by_text(
            "Undated" if surface == "pocket" else "undated").first, "undated")
    return folded


def axe(page, scope):
    # contrast is read at rest: a task's frame fades in the first time it is drawn (ui.css answer-in), and read mid-fade
    # its text is partly transparent (CI, bac96aaa: color-contrast on #answerFrame > h4 and #answerTrust)
    page.wait_for_function("""s => document.querySelector(s).getAnimations({subtree: true})
        .every(a => a.playState === 'finished')""", arg=scope, timeout=5000)
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("""s => axe.run(document.querySelector(s), {resultTypes: ['violations']}).then(r =>
        r.violations.map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.map(n => n.target.join(' '))})))""", scope)
    return [v for v in found if v["impact"] in ("serious", "critical")]


# ---- the console -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", list(REPORTS))
def test_the_console_draws_each_form_with_every_piece_in_its_home(console, new_page, name):
    page = new_page(1440, 900, bypass_csp=True)       # only so that axe can be injected
    page.goto(console.url)
    go(page, "research")
    open_report(page, objective(name))
    form = REPORTS[name][1]
    frame = page.locator("#report #answerFrame")
    expect(frame).to_have_attribute("data-form", form)
    expect(page.locator("#answerTrust")).to_be_visible()
    if form != "document":
        expect(frame.locator("h4")).to_have_text("Answer")
        expect(frame.locator("#modelAnswer li")).to_have_count(listed(name))
        expect(page.locator("#report #modelAnswer")).to_have_count(1 if listed(name) else 0)
    else:                      # under the answer, never above it
        expect(frame.locator("h4")).to_have_count(0)
        assert page.locator("#report ol.answers").evaluate(
            "e => Boolean(e.compareDocumentPosition(document.getElementById('answerFrame')) & Node.DOCUMENT_POSITION_FOLLOWING)")
    if name == "findings":
        expect(page.locator("#modelAnswer li").nth(2).locator(".answersingle")).to_have_text("Cites one source.")
        expect(page.locator("#modelAnswer .answersingle")).to_have_count(1)
    if name == "brief":
        expect(page.locator("#answerCautions li")).to_have_text(["Missing from the evidence: An independent survey of the river's length."])
    if form == "verdict":
        expect(page.locator("#answerLead strong")).to_have_text("Supported")
        unfolds(page, page.locator("#verdictText"), "verdict")   # today's verdict section stays below, folded (ADR-149)
    if form == "compare":
        table = page.locator("#answerCompare")
        expect(table.locator("caption")).to_have_text("Varnel River and Orrin River, compared on 2 aspects.")
        expect(table.locator("th[scope=col]")).to_have_text(["Aspect", "Varnel River", "Orrin River"])
        expect(table.locator("th[scope=row]")).to_have_text(["length", "mouth"])
        expect(table.locator("tbody tr").nth(1).locator("td").nth(1)).to_have_text(
            "The sources read say nothing about this for Orrin River.")
        assert page.locator("#answerFrame #modelAnswer").evaluate(
            "e => Boolean(e.compareDocumentPosition(document.getElementById('answerCompare')) & Node.DOCUMENT_POSITION_FOLLOWING)")
    severe_words(page, name, "console")
    folded = folds_only_what_is_said_below(page, "console")
    if name == "pocketfold":
        assert folded == ["limitations"], folded
    assert walk_homes(page, name, "console") >= 6
    assert axe(page, "#report") == [], name
    assert not page.problems, page.problems


def test_a_citation_in_the_frame_moves_focus_to_its_source(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, objective("verdict"))
    expect(page.locator("#report-sources")).not_to_have_attribute("open", "")      # Sources folded by default (ADR-149)
    page.locator("#answerLead a.cite").first.click()
    expect(page.locator("#src-1")).to_be_focused()                              # the citation opened the fold
    expect(page.locator("#src-1")).to_be_visible()
    page.locator("#answerLead a.cite").last.click()
    expect(page.locator("#src-2")).to_be_focused()
    assert not page.problems, page.problems


def test_n_more_opens_and_closes_by_keyboard_and_stays_open_on_a_redraw(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, objective("mild"))
    expect(page.locator("#answerCautions li")).to_have_count(3)
    more = page.locator("#answerMore")
    expect(more).to_have_text("3 more")
    expect(more).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#answerCautionsMore")).to_be_hidden()
    more.focus()
    page.keyboard.press("Enter")
    expect(more).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#answerCautionsMore li")).to_have_text(["A page needed JavaScript and may have been read in part.",
                                                                 "Hidden text was removed from a page before it was read.",
                                                                 "Some sources were read but not cited."])
    # each folded fact is said below as well, in today's source flags, in Sources once opened (folded: ADR-149)
    page.locator("#report-sources > summary").click()
    for flag in ("needs JavaScript", "2 hidden elements removed", "read, not cited"):
        expect(page.locator("#report ol.sources .badge", has_text=flag)).to_be_visible()
    more.focus()
    page.keyboard.press(" ")
    expect(more).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#answerCautionsMore")).to_be_hidden()
    assert not page.problems, page.problems


def test_the_memory_form_offers_the_console_s_own_research_on_the_web(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, objective("memory"))
    expect(page.locator("#answerTrust")).to_have_text(SAVED)
    with page.expect_request(lambda r: r.url.endswith("/api/web/tasks") and r.method == "POST") as sent:
        page.locator("#answerResearchWeb").click()
    body = json.loads(sent.value.post_data)
    assert body["objective"] == objective("memory")
    assert not page.problems, page.problems


def test_a_report_the_frame_cannot_draw_is_today_s_report(console, new_page):
    """A model answer with a sentence the answer model cannot read (blank text): the frame's list would not hold the
    response's sentences, so the page draws today's report exactly, and nothing else."""
    report = F.findings()
    report["reasoning"]["answer"].insert(1, F.sentence("   ", [1]))
    task(console, "A report the frame cannot draw", status="completed", result=report, mode=report["mode"])
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, "A report the frame cannot draw")
    expect(page.locator("#report #modelAnswer li")).to_have_count(4)
    expect(page.locator("#report h4").first).to_have_text("Answer")
    expect(page.locator("#reasoningLabel")).to_be_visible()
    expect(page.locator("#answerFrame, #answerTrust, #answerCautions")).to_have_count(0)
    assert not page.problems, page.problems


@pytest.mark.parametrize("size", [(320, 568), (390, 844)], ids=["320", "390"])
def test_no_form_overflows_a_narrow_screen(console, new_page, size):
    page = new_page(*size, has_touch=True, is_mobile=True)
    page.goto(console.url)
    go(page, "research")
    for name in REPORTS:
        open_report(page, objective(name))
        expect(page.locator("#answerFrame")).to_have_attribute("data-form", REPORTS[name][1])
        wide = page.evaluate("""() => [document.documentElement.scrollWidth - innerWidth,
            ...[...document.querySelectorAll('#answerFrame, #answerFrame *')].map(e => e.getBoundingClientRect().right - innerWidth)]""")
        assert max(wide) <= 1, (name, size, max(wide))
    assert not page.problems, page.problems


def test_the_answer_arrives_without_moving_what_is_above_it(console, new_page):
    """A running task, then its report: the question and the lines above the frame stay where they were, and the
    frame comes in one drawing (no block arrives later and pushes another)."""
    db = console.db()
    try:
        t = orchestrator.submit(db, "A question that is still being researched", time.time(), mode="quick_lookup",
                                origin="console")
        with store.write(db):
            wstate.update_task(db, t["id"], time.time(), status="reading", stage="reading")
    finally:
        db.close()
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, "A question that is still being researched")
    before = page.locator("#report h3.question").bounding_box()
    page.evaluate("""() => { window.__shifts = []; new PerformanceObserver(l => { for (const e of l.getEntries())
        window.__shifts.push({value: e.value, nodes: e.sources.map(s => s.node && (s.node.id || s.node.className || s.node.nodeName))}); })
        .observe({type: 'layout-shift', buffered: false}); }""")
    report = F.verdict()
    db = console.db()
    try:
        with store.write(db):
            wstate.update_task(db, t["id"], time.time(), status="completed", stage=None, result=report, finished_at=time.time())
    finally:
        db.close()
    expect(page.locator("#answerFrame")).to_have_attribute("data-form", "verdict", timeout=15_000)
    after = page.locator("#report h3.question").bounding_box()
    assert (before["x"], before["y"]) == (after["x"], after["y"])
    shifts = page.evaluate("window.__shifts")
    inside = [s for s in shifts if any(n in ("answerFrame", "answerframe arrive", "answerframe") for n in s["nodes"])]
    assert inside == [], shifts
    assert not page.problems, page.problems


# ---- Pocket ------------------------------------------------------------------------------------------------------------

@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def pocket(spark, new_page, size=(390, 844)):
    """A paired phone with one finished task (a real run), whose report each check replaces with a fixture."""
    page = new_page(*size, bypass_csp=True)            # only so that axe can be injected
    page.add_init_script(SPEECH)                       # an on-device voice, so that Read aloud shows (its home is walked)
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    spark.work()
    return page


def show_report(page, spark, report):
    with closing(store.connect(spark.instance)) as db:
        task_id = db.execute("SELECT id FROM web_tasks").fetchone()[0]
        db.execute("UPDATE web_tasks SET result=? WHERE id=?", (json.dumps(report), task_id))
        db.commit()
    refresh(page)
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    # A foreground poll may already have rendered the original report with this
    # same heading. Wait for the newly requested fixture's DOM, not the old one.
    card = page.locator("#researchview")
    if card.is_visible():
        card.get_by_role("button", name="Close", exact=True).click()
        expect(card).to_be_hidden()
    page.get_by_role("button", name="Open: " + QUESTION).click()
    expect(page.locator("#researchview h3")).to_have_text(QUESTION)


def test_pocket_draws_each_form_with_every_piece_in_its_home(spark, new_page):
    page = pocket(spark, new_page)
    for name, (report, form) in REPORTS.items():
        page.set_viewport_size({"width": 390, "height": 844})
        show_report(page, spark, report)
        frame = page.locator("#researchview #answerFrame")
        if form == "compare":  # the owner's open point O-S3: Pocket shows today's report for a comparison
            expect(page.locator("#researchview #rmodelanswer li")).to_have_count(len(report["reasoning"]["answer"]))
            expect(frame).to_have_count(0)
            expect(page.locator("#answerCompare, #answerTrust")).to_have_count(0)
            assert page.locator("#researchview h4").all_inner_texts()[0] == "Answer"
            page.get_by_role("button", name="Close").click()
            continue
        expect(frame).to_have_attribute("data-form", form)
        if form != "document":
            expect(frame.locator("h4")).to_have_text("Answer")
            expect(frame.locator("#rmodelanswer li")).to_have_count(listed(name))
            expect(page.locator("#researchview #rmodelanswer")).to_have_count(1 if listed(name) else 0)
            expect(page.locator("#researchview h4", has_text="Extractive summary (quoted evidence)")).to_be_visible()
            headings = page.locator("#researchview h4").all_inner_texts()
            assert headings.count("Answer") == 1 and headings[0] == "Answer", (name, headings)
        else:                  # under the answer, never above it
            assert page.locator("#researchview h4:text-is('Answer')").evaluate(
                "e => Boolean(e.compareDocumentPosition(document.getElementById('answerFrame')) & Node.DOCUMENT_POSITION_FOLLOWING)")
        if name == "findings":
            expect(page.locator("#rmodelanswer .answersingle")).to_have_count(1)
        if form == "memory":   # only the console researches from an answer (the lead's decision 3)
            expect(page.get_by_role("button", name="Research this on the web now")).to_have_count(0)
            expect(page.locator("#answerResearchWeb")).to_have_count(0)
        if form == "verdict":
            expect(page.locator("#answerLead strong")).to_have_text("Supported")
        severe_words(page, name, "pocket")
        folded = folds_only_what_is_said_below(page, "pocket")
        assert folded == (["limitations"] if name == "pocketfold" else []), (name, folded)
        assert walk_homes(page, name, "pocket") >= 5
        if name == "mild":
            expect(page.locator("#answerCautions li")).to_have_count(6)       # Pocket's sections do not say three of them
            expect(page.locator("#answerMore")).to_have_count(0)
        for width, height in ((390, 844), (320, 568)):
            page.set_viewport_size({"width": width, "height": height})
            wide = page.evaluate("""() => [document.documentElement.scrollWidth - innerWidth,
                ...[...document.querySelectorAll('#answerFrame, #answerFrame *')].map(e => e.getBoundingClientRect().right - innerWidth)]""")
            assert max(wide) <= 1, (name, width, max(wide))
        page.set_viewport_size({"width": 390, "height": 844})
        assert axe(page, "#researchview") == [], name
        page.get_by_role("button", name="Close").click()
    assert not page.problems, page.problems


def test_a_pocket_citation_moves_focus_to_its_source_and_back_returns(spark, new_page):
    page = pocket(spark, new_page)
    show_report(page, spark, F.verdict())
    citation = page.locator("#answerLead .cites a").first
    citation.scroll_into_view_if_needed()
    address, before = page.url, page.evaluate("scrollY")
    citation.click()
    expect(page.locator("#rsrc-1")).to_be_focused()
    page.wait_for_function(f"Math.abs(scrollY - {before}) > 40")
    page.go_back()             # back to the citation, on the same page (one history entry per citation followed)
    page.wait_for_function(f"Math.abs(scrollY - {before}) < 4")
    assert page.url == address
    expect(citation).to_be_focused()
    expect(page.locator(".citation-return")).to_have_count(0)
    expect(page.locator("#answerFrame")).to_be_visible()
    page.locator("#answerLead .cites a").last.click()
    expect(page.locator("#rsrc-2")).to_be_focused()
    page.get_by_role("button", name="Back to sentence").click()
    expect(page.locator("#answerLead .cites a").last).to_be_focused()
    page.wait_for_function(f"Math.abs(scrollY - {before}) < 4")
    assert not page.problems, page.problems


def test_pocket_puts_its_list_back_when_the_frame_fails_mid_draw(spark, new_page):
    """The frame takes Pocket's model-answer list into itself; when it then fails (here: marking a one-source
    sentence throws), the list goes back where it was and the report is today's."""
    page = pocket(spark, new_page)
    page.evaluate("""() => { const append = HTMLLIElement.prototype.append;
        HTMLLIElement.prototype.append = function (...kids) {
            if (kids.some((k) => k?.classList?.contains('answersingle'))) throw new Error('planted');
            return append.apply(this, kids); }; }""")
    show_report(page, spark, F.findings())
    expect(page.locator("#answerFrame")).to_have_count(0)
    expect(page.locator("#researchview #rmodelanswer li")).to_have_count(3)
    assert page.locator("#rmodellabel").evaluate("e => e.nextElementSibling?.id") == "rmodelanswer"
    assert page.locator("#researchview h4").all_inner_texts()[0] == "Answer"
    assert not page.problems, page.problems


def test_pocket_shows_a_report_the_frame_cannot_draw_as_today(spark, new_page):
    page = pocket(spark, new_page)
    report = F.findings()
    report["reasoning"]["answer"].insert(1, F.sentence("   ", [1]))
    show_report(page, spark, report)
    expect(page.locator("#rmodelanswer li")).to_have_count(4)
    expect(page.locator("#researchview h4").first).to_have_text("Answer")
    expect(page.locator("#answerFrame, #answerTrust, #answerCautions")).to_have_count(0)
    assert not page.problems, page.problems


def test_an_answer_in_the_shape_before_s2b1_opens_and_its_saved_copy_too(spark, new_page):
    """A phone that saved an answer before LIVING S2b-1 keeps the report as it arrived: it opens as the document form
    (its missing facts not known), from the Spark and from the vault."""
    page = pocket(spark, new_page)

    def old(route):
        try:
            body = route.fetch().json()      # a poll still in flight when the test's page closes: dropped
        except PlaywrightError:
            return
        spark.fulfill_signed(route, {**body, "report": OLD_POCKET_SHAPE})
    page.route("**/api/research_get", old)
    page.get_by_role("button", name="Open: " + QUESTION).click()
    expect(page.locator("#answerFrame")).to_have_attribute("data-form", "document")
    expect(page.locator("#answerTrust")).to_contain_text("not known here")
    unlock(page)
    nav.go(page, "research")
    page.get_by_role("button", name="Save for offline").click()
    expect(page.locator("#researchmsg")).to_have_text("Saved in your encrypted vault for 24 hours.")
    page.get_by_role("button", name="Close").click()
    page.get_by_role("button", name="View saved: " + QUESTION).click()
    expect(page.locator("#researchbody .rsaved")).to_have_text("Saved copy · Completed")
    expect(page.locator("#answerFrame")).to_have_attribute("data-form", "document")
    expect(page.locator(".rsources li")).to_have_count(2)
    assert not page.problems, page.problems
