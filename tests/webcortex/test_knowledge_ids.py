"""V1 K6 (audit C5; spec section 5 "Also"): a knowledge id or a hypothesis id is never given again after a forget, so an
old reference never names a different fact; a forget scrubs the forgotten id from what tasks used (web_task_premises)
and from the stored reports' memory.knowledge_ids, marks those reports as quoting a forgotten item, and tells the owner
which task reports still hold the text and the command that removes them. The upgrade of a file at the previous
version: tests/instance/test_knowledge_ids_migration.py."""
from pathlib import Path
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.webcortex import evolution, knowledge, orchestrator, state
from test_consolidate import T0, task_with, two_sources
from test_orchestrator import open_individual, run_with
from test_task_premises import HERON, OKAPI, accepted

ZLIB = "Zlib 1.3.1 is the latest release of the zlib library."


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def _sequence(conn, table):
    return conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()[0]


def test_the_newest_forgotten_item_s_id_is_never_given_again_and_a_restore_does_not_bring_it_back(individual, web,
                                                                                                  tmp_path):
    """The audit's reproduction: forget the newest item, assert a new fact: it got the forgotten id (C5). Now its id is
    fresh, and a restore of a checkpoint taken before the forget still does not bring the forgotten item back."""
    db, path = individual
    older, _ = accepted(db, HERON, "heron latest version", ("h1.example", "h2.example"), T0 - 4000,
                        "What is the latest Heron release?")
    newest, producer = accepted(db, OKAPI, "okapi giraffid mammal native", ("zoo.example", "museum.example"),
                                T0 - 3600, "What is an okapi?")
    task = orchestrator.submit(db, "Where is the okapi native to?", T0)
    assert run_with(db, path, web, task, [])["result"]["memory"]["knowledge_ids"] == [newest]
    cp = checkpoints.create(db, Path(path), tmp_path / "cps", T0 + 1)
    out = knowledge.forget(db, newest, T0 + 2)
    fact = knowledge.assert_fact(db, ZLIB, T0 + 3)
    assert fact["id"] > newest > older                                  # fresh: not the forgotten id
    checkpoints.restore(db, cp["id"], tmp_path / "restored.sqlite", T0 + 4)
    with sqlite3.connect(tmp_path / "restored.sqlite") as copy:
        assert copy.execute("SELECT count(*) FROM web_knowledge WHERE id=? OR statement LIKE '%okapi%'",
                            (newest,)).fetchone()[0] == 0
        assert copy.execute("SELECT count(*) FROM web_task_premises WHERE knowledge_id=?", (newest,)).fetchone()[0] \
            == 0
        assert _sequence(copy, "web_knowledge") >= newest              # the copy never gives that id either
        report = state.loads(copy.execute("SELECT result FROM web_tasks WHERE id=?", (task["id"],)).fetchone()[0])
        assert report["memory"]["knowledge_ids"] == [] and report["memory"]["quotes_forgotten"] is True
    assert out["status"] == "forgotten"


def test_a_forget_scrubs_the_id_from_reports_and_says_which_reports_still_hold_its_text(individual, web):
    db, path = individual
    kept, _ = accepted(db, HERON, "heron latest version", ("h1.example", "h2.example"), T0 - 4000,
                       "What is the latest Heron release?")
    kid, producer = accepted(db, OKAPI, "okapi giraffid mammal native", ("zoo.example", "museum.example"),
                             T0 - 3600, "What is an okapi?")
    user = orchestrator.submit(db, "Where is the okapi native to?", T0)
    run_with(db, path, web, user, [])
    other = orchestrator.submit(db, "What is the latest Heron release?", T0 + 1)
    run_with(db, path, web, other, [], clock=lambda: T0 + 1)
    out = knowledge.forget(db, kid, T0 + 2)
    report = state.task(db, user["id"])["result"]
    assert report["memory"]["knowledge_ids"] == [] and report["memory"]["quotes_forgotten"] is True
    assert not any(a.get("knowledge_id") == kid for a in report["answer"])
    untouched = state.task(db, other["id"])["result"]["memory"]          # control: a report that never used it
    assert untouched["knowledge_ids"] == [kept] and "quotes_forgotten" not in untouched
    assert db.execute("SELECT count(*) FROM web_task_premises WHERE knowledge_id=?", (kid,)).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM web_task_premises WHERE knowledge_id=?", (kept,)).fetchone()[0] >= 2
    remains = out["remains"]
    assert remains["tasks"] == sorted([producer, user["id"]])
    for task_id in (producer, user["id"]):
        assert f"nsf forget research {task_id}" in remains["says"]
    assert "still" in remains["says"]


def test_a_forget_with_nothing_left_elsewhere_says_nothing_remains(individual):
    db, _ = individual
    fact = knowledge.assert_fact(db, ZLIB, T0)
    out = knowledge.forget(db, fact["id"], T0 + 1)
    assert out["status"] == "forgotten" and "remains" not in out


def test_a_forgotten_hypothesis_id_is_never_given_again(individual):
    db, _ = individual
    tid = task_with(db, [two_sources()])

    def opened(n, task_id=None):
        with store.write(db):
            hid, _ = evolution.open_hypothesis(db, key=f"plover hypothesis {n}", statement=f"Plover {n}.0 exists.",
                                               origin="insufficient", verification={"confidence": 0.4}, claims=[],
                                               values=[f"v{n}.0"], polarity=1, now=T0 + n, task_id=task_id)
        return hid
    first, newest = opened(1), opened(2, tid)
    governance.forget_research(db, tid, T0 + 3)
    assert db.execute("SELECT count(*) FROM web_hypotheses WHERE id=?", (newest,)).fetchone()[0] == 0
    assert opened(3) > newest > first
