"""Continuity on the real pages (V1 P-b, P-d, P-e; spec 5.4 to 5.6), in Chromium under the real CSP: the one line
offers ONE continuation from the resume resolver's card on load, and choosing it shows the card (goal, constraints,
questions, approvals, what was done, next step) in Details; two open pieces of work are the server's one question with
its candidates; the active project is plain text beside the line ("No project" when none); a task the owner cancels
says what was kept and offers Continue, which goes through the existing request; a citation opens at its passage; a
device paired as the owner's own follows the owner's console task read only. On the console at desktop and tablet
width, and on Pocket. Expected words are written from the spec and the resolver's records, not read from the page."""
from contextlib import closing
import re
import time

import pytest
from playwright.sync_api import expect

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, projects
from test_console_uat import Uat, go, open_report, river_report, task
from test_pocket_research_e2e import Spark, refresh
from conftest import pair

KESTREL = "What is the latest Kestrel release?"
HERON = "What is the latest Heron release?"
SIZES = {"desktop": (1440, 900), "tablet": (820, 1180)}


@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    yield u
    u.close()


def line(page):
    return page.locator("#askStatus")


def action(page, name):
    return page.locator("#askBar .ask-actions button[data-action]", has_text=name)


@pytest.mark.parametrize("size", list(SIZES))
def test_the_console_offers_one_continuation_and_shows_its_card_when_chosen(console, new_page, size):
    task(console, KESTREL, status="partial")
    page = new_page(*SIZES[size])
    page.goto(console.url)
    # on load: ONE continuation from the card, its goal in the person's own words
    expect(line(page)).to_have_text(f"Pick up where you stopped: “{KESTREL}” (stopped part way).")
    expect(page.locator("#askBar .ask-actions button[data-action]")).to_have_count(1)
    expect(page.locator(".ask-context")).to_have_text("No project")
    action(page, "Pick up").click()
    # chosen: where it stopped, what was kept, nothing restarted; the card in Details
    expect(line(page)).to_have_text(f"“{KESTREL}” stopped before it finished. Kept: nothing it had found. "
                                    "Nothing restarts by itself.")
    details = page.locator("#askBar .ask-details")
    expect(details).to_be_visible()
    for heading in ("Goal", "Accepted constraints", "Open questions", "Waiting for your approval", "What was done",
                    "Next step"):
        expect(details).to_contain_text(heading)
    expect(details).to_contain_text(KESTREL)
    expect(action(page, "Continue")).to_have_count(1)
    with closing(console.db()) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1          # nothing queued by itself
    assert not page.problems, page.problems


def test_two_open_pieces_of_work_are_one_question_with_their_candidates(console, new_page):
    first = task(console, KESTREL)
    task(console, HERON, created=time.time() + 1)
    page = new_page(*SIZES["desktop"])
    page.goto(console.url)
    expect(line(page)).to_contain_text("Which one do you mean?")
    expect(page.locator("#askBar .ask-actions button[data-action='choose']")).to_have_count(2)
    page.locator(f"#askBar .ask-actions button[data-action='choose'][data-task='{first}']").click()
    expect(line(page)).to_have_text(re.compile(rf"^Where you stopped: “{re.escape(KESTREL)}” \(queued\)\."))
    assert not page.problems, page.problems


def test_the_active_project_is_plain_text_beside_the_line(console, new_page):
    with closing(console.db()) as db:
        t = orchestrator.submit(db, KESTREL, time.time(), origin="console", project="atlas")
        with store.write(db):
            projects.remember(db, "console", time.time(), project="atlas")
    page = new_page(*SIZES["tablet"])
    page.goto(console.url)
    expect(page.locator(".ask-context")).to_have_text("Project: atlas")
    expect(line(page)).to_contain_text(KESTREL)
    action(page, "Pick up").click()
    expect(page.locator("#askBar .ask-details")).to_contain_text("In project atlas.")
    assert t["id"]
    # the context is text, never a second field
    assert page.locator(".ask-context").evaluate("e => e.tagName + ':' + e.querySelectorAll('input, textarea, select').length") == "P:0"
    assert not page.problems, page.problems


def test_no_project_goes_with_the_continuation_once_a_report_is_opened(console, new_page):
    # spec 5.3: "No project" is said beside a continuation or its card; a report opened next is neither, so the label
    # goes with them (it was left standing until the next Send)
    task(console, KESTREL, status="partial")
    report = river_report(time.time())
    task(console, report["question"], status="completed", result=report)
    page = new_page(*SIZES["desktop"])
    page.goto(console.url)
    expect(line(page)).to_have_text(f"Pick up where you stopped: “{KESTREL}” (stopped part way).")
    expect(page.locator(".ask-context")).to_have_text("No project")
    go(page, "research")
    open_report(page, report["question"])
    expect(line(page)).to_contain_text(report["question"])
    expect(page.locator(".ask-context")).to_be_hidden()
    assert not page.problems, page.problems


def test_an_active_project_stays_beside_the_line_when_a_report_is_opened(console, new_page):
    # control: the label of an active project is the project's state, not the continuation's, and a report opened
    # next leaves it as it was
    report = river_report(time.time())
    with closing(console.db()) as db:
        orchestrator.submit(db, KESTREL, time.time(), origin="console", project="atlas")
        with store.write(db):
            projects.remember(db, "console", time.time(), project="atlas")
    task(console, report["question"], status="completed", result=report)
    page = new_page(*SIZES["desktop"])
    page.goto(console.url)
    expect(page.locator(".ask-context")).to_have_text("Project: atlas")
    go(page, "research")
    open_report(page, report["question"])
    expect(line(page)).to_contain_text(report["question"])
    expect(page.locator(".ask-context")).to_have_text("Project: atlas")
    assert not page.problems, page.problems


def test_a_task_the_owner_cancels_says_what_was_kept_and_continues_only_when_asked(console, new_page):
    page = new_page(*SIZES["desktop"])
    page.goto(console.url)
    page.locator("#askObjective").fill(KESTREL)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    action(page, "Cancel").click()
    expect(line(page)).to_have_text(f"“{KESTREL}” stopped before it finished. Kept: nothing it had found. "
                                    "Nothing restarts by itself.", timeout=15_000)
    with closing(console.db()) as db:
        assert [r[0] for r in db.execute("SELECT status FROM web_tasks")] == ["cancelled"]
    action(page, "Continue").click()
    expect(action(page, "Cancel")).to_have_count(1)                    # the continuation is followed, cancellable
    with closing(console.db()) as db:
        statuses = sorted(r[0] for r in db.execute("SELECT status FROM web_tasks"))
    assert statuses == ["cancelled", "queued"]                       # one continuation, through the existing request
    assert not page.problems, page.problems


def test_a_citation_opens_at_its_passage(console, new_page):
    report = river_report(time.time())
    task(console, report["question"], status="completed", result=report)
    page = new_page(*SIZES["desktop"])
    page.goto(console.url)
    go(page, "research")
    open_report(page, report["question"])
    quoted = [a for a in report["answer"] if a["type"] == "quote" and 1 in a.get("citations", [])][0]["text"]
    passage = page.locator("#src-1 .srcpassage").first
    expect(passage.locator("q")).to_have_text(quoted)
    href = passage.locator("a").get_attribute("href")
    assert href.startswith(report["sources"][0]["url"].split("#")[0]) and "#:~:text=The%20Varnel%20River" in href
    assert not page.problems, page.problems


# ---- Pocket ------------------------------------------------------------------------------------------------------------

@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def own(spark, on=True):
    with closing(store.connect(spark.bridge.server.store.path)) as db:
        [label] = [r[0] for r in db.execute("SELECT label FROM devices")]
    assert spark.bridge.server.store.own(label, on=on)


def test_pocket_follows_the_owners_console_task_read_only_once_marked_as_the_owners_own(spark, new_page):
    with closing(store.connect(spark.instance)) as db:
        orchestrator.submit(db, HERON, time.time(), origin="console")
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    refresh(page)
    expect(page.locator("#researchlist")).not_to_contain_text(HERON)           # not marked: its own questions only
    own(spark)
    refresh(page)
    expect(page.locator("#researchlist")).to_contain_text(HERON)
    expect(page.locator("#researchlist")).to_contain_text("read only")
    # on return to the page (Pocket keeps no pairing across a reload): the offer is the same work as the listing
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator("#researchmsg")).to_have_text(f"Pick up where you stopped: “{HERON}” (queued).")
    expect(page.locator("#researchask .ask-context")).to_have_text("No project")
    page.locator("#researchask .ask-actions button[data-action='pick-up']").click()
    expect(page.locator("#researchmsg")).to_have_text(re.compile(rf"^Where you stopped: “{re.escape(HERON)}” \(queued\)\."))
    expect(page.locator("#researchask .ask-context")).to_have_text("No project")   # beside its card too
    expect(page.locator("#researchask .ask-actions button")).to_have_count(0)    # no action of the owner's here
    expect(page.locator("#researchask .ask-details")).to_contain_text("This phone cannot act.")   # v1 F3 permissions
    # the card, one part longer since v1 F3, now covers this phone's page up to the header (the foot grows over the
    # page by design and scrolls inside itself): the person folds it before opening the report behind it
    page.locator("#researchask .ask-toggle").click()
    page.get_by_role("button", name="Open: " + HERON).click()
    expect(page.locator("#researchview h3")).to_have_text(HERON)
    expect(page.locator("#researchview .rfollowed")).to_have_text(
        "Read only here: asked on another of your devices. Cancel or continue it there.")
    expect(page.locator("#researchview button", has_text="Cancel research")).to_have_count(0)
    assert not page.problems, page.problems


def test_pocket_says_no_project_beside_the_continuation_and_not_beside_the_report_opened_next(spark, new_page):
    # spec 5.3, as the console: a linked tablet is offered the phone's question; once the person opens that report the
    # line is the report's, and "No project" goes with the continuation (it stayed until the next Send)
    from test_pocket_research_e2e import QUESTION, ask
    import nav

    phone, tablet = new_page(390, 844), new_page(820, 1180)
    phone.goto(spark.url)
    pair(phone)
    phone.locator("#linkdevice").click()
    expect(phone.locator("#handoff")).to_contain_text("Enter on your other device")
    code = phone.locator("#handoff").inner_text().rsplit(": ", 1)[1].strip()
    ask(phone)
    tablet.goto(spark.url)
    pair(tablet, code)
    nav.go(tablet, "research")
    tablet.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(tablet.locator("#researchmsg")).to_have_text(f"Pick up where you stopped: “{QUESTION}” (queued).")
    expect(tablet.locator("#researchask .ask-context")).to_have_text("No project")
    tablet.get_by_role("button", name="Open: " + QUESTION).click()
    expect(tablet.locator("#researchview h3")).to_have_text(QUESTION)
    expect(tablet.locator("#researchmsg")).not_to_contain_text("Pick up where you stopped")
    expect(tablet.locator("#researchask .ask-context")).to_be_hidden()
    assert not phone.problems and not tablet.problems


# ---- the preview form (V1 P-d): n2's kept preview on a made item; stale once its input changed ------------------------

def test_a_made_item_shows_its_kept_preview_and_says_when_it_is_stale(console, new_page, tmp_path):
    from neuroscifi.artifacts import produce, revise
    import nav

    work = tmp_path / "work"
    work.mkdir()
    (work / "sales.csv").write_bytes(b"month,sales\njan,10\nfeb,12\n")
    with closing(console.db()) as db:
        made = produce.produce(db, "a table of the sales by month",
                               [produce.Given("sales.csv", (work / "sales.csv").read_bytes())], form="table")
        assert made.status == "made", made.words
        revise.preview(db, made.artifact, work / "report.html", [work / "sales.csv"])
    page = new_page(*SIZES["tablet"])
    page.goto(console.url)
    nav.go(page, "artifacts")
    page.locator(f"#artifactList .art-item[data-id='{made.artifact}'] .art-open").click()
    frame = page.locator("#artifactPane #previewFrame")
    expect(frame).to_have_attribute("data-stale", "false")
    expect(frame.locator(".answerlead")).to_contain_text(str(work / "report.html"))
    expect(frame.locator(".answerundo code")).to_have_text(
        f"nsf artifact write {made.artifact} {work / 'report.html'} --input {work / 'sales.csv'}")
    (work / "sales.csv").write_bytes(b"month,sales\njan,10\nfeb,13\n")      # the input changed since the preview
    page.locator("#artifactList .art-item .art-open").first.click()
    page.locator(f"#artifactList .art-item[data-id='{made.artifact}'] .art-open").click()
    expect(frame).to_have_attribute("data-stale", "true")
    expect(frame.locator(".answerstale")).to_contain_text("out of date")
    expect(frame.locator(".answerundo")).to_have_count(0)                     # nothing to write from a stale one
    assert not page.problems, page.problems
