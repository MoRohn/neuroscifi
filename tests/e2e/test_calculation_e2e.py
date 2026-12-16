"""The calculation on the real pages (V1 K11, P-d; spec 5.5), in Chromium under the real CSP: a task whose
calculation the owner kept shows it in its report with each assumption editable; asking again sends the edited values
to the server (POST /api/web/tasks/<id>/whatif), which answers with a calculation computed on a copy of the records,
so nothing is written until the owner keeps it, and keeping stores one imagined record and no knowledge. On Pocket, a
device paired as the owner's own shows the same calculation read only. Expected values are worked by hand from the
statements: shipped 4 January 2027, 9 days in transit, due 14 January 2027."""
from contextlib import closing
import time

import pytest
from playwright.sync_api import expect

from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge, orchestrator, whatif
from test_console_uat import Uat, go, open_report
from test_pocket_research_e2e import Spark, refresh
from conftest import pair

QUESTION = "Will the Atlas report arrive before its deadline?"
ATLAS = ("The Atlas report ships on 4 January 2027.", "The Atlas courier needs 9 days.",
         "The Atlas report deadline is 14 January 2027.")


def kept(db, task_id):
    """The three items as the task's records and the owner's kept calculation with 12 days in transit."""
    ids = [knowledge.assert_fact(db, s, time.time())["id"] for s in ATLAS]
    with store.write(db):
        db.executemany("INSERT INTO web_task_premises(task_id, knowledge_id, relation) VALUES(?,?,'used')",
                       [(task_id, i) for i in ids])
    whatif.calculate(db, task_id, figures={"ships": f"k:{ids[0]}", "transit": f"k:{ids[1]}", "deadline": f"k:{ids[2]}"},
                     result="ships + transit", holds="<= deadline", change={"transit": "12 days"}, keep=True,
                     now=time.time())


def counts(db):
    return db.execute("SELECT (SELECT count(*) FROM web_knowledge), (SELECT count(*) FROM imagined), "
                      "(SELECT count(*) FROM web_tasks)").fetchone()


@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    yield u
    u.close()


def test_the_report_shows_the_kept_calculation_and_asks_again_without_writing(console, new_page):
    with closing(console.db()) as db:
        task = orchestrator.submit(db, QUESTION, time.time(), origin="console")["id"]
        kept(db, task)
        before = counts(db)
    page = new_page(1440, 900)
    page.goto(console.url)
    go(page, "research")
    open_report(page, QUESTION)
    frame = page.locator("#report #calculationFrame")
    expect(page.locator("#calculation")).not_to_contain_text("null")                          # a note that is not there is not a word
    expect(frame.locator("h4")).to_have_text("What if")
    expect(frame.locator(".answerresult")).to_have_text("Result: 2027-01-16")                  # 4 January + 12 days
    expect(frame.locator(".answerflips")).to_have_text("With these assumptions the conclusion no longer holds.")
    expect(frame.locator(".answerthreshold")).to_have_text("The conclusion flips at transit 10 days.")
    expect(frame.get_by_label("transit")).to_have_value("12")
    frame.get_by_label("transit").fill("10")
    frame.get_by_role("button", name="Ask again with these values").click()
    expect(frame.locator(".answerresult")).to_have_text("Result: 2027-01-14")                  # on the day: it holds
    expect(frame.locator(".answerflips")).to_have_text("With these assumptions the conclusion holds.")
    expect(page.locator("#calculationNote")).to_have_text("Asked again on a copy of your records: nothing was written.")
    with closing(console.db()) as db:
        assert counts(db) == before                                         # a read
    page.locator("#calculationKeep").click()
    expect(page.locator("#calculationNote")).to_have_text(
        "Kept as imagined: a simulation, never evidence. Your knowledge is unchanged.")
    with closing(console.db()) as db:
        assert counts(db) == (before[0], before[1] + 1, before[2])          # one imagined record, no knowledge
    assert not page.problems, page.problems


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def test_pocket_shows_the_owners_calculation_read_only_on_the_owners_own_device(spark, new_page):
    with closing(store.connect(spark.instance)) as db:
        task = orchestrator.submit(db, QUESTION, time.time(), origin="console")["id"]
        kept(db, task)
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    with closing(store.connect(spark.bridge.server.store.path)) as db:
        [label] = [r[0] for r in db.execute("SELECT label FROM devices")]
    assert spark.bridge.server.store.own(label)
    refresh(page)
    page.get_by_role("button", name="Open: " + QUESTION).click()
    frame = page.locator("#researchview #calculationFrame")
    expect(frame.locator(".answerresult")).to_have_text("Result: 2027-01-16")
    expect(frame.get_by_label("transit")).to_have_value("12")
    expect(frame.get_by_label("transit")).not_to_be_editable()
    expect(frame.locator("button")).to_have_count(0)                       # nothing asks again from a phone
    assert not page.problems, page.problems
