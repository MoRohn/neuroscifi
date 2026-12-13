"""V1 K9 (audit D4, read): one change, one owner question that names the replaced item. Reproduced first on a throwaway
individual: an autonomous refresh (a due prediction's, origin refresh:<id>) whose newer evidence replaced the item asked
"Accept as knowledge" for the new version (consolidate) AND opened an autonomy finding about the same version
(autonomy.after_task): two open questions, neither naming what was replaced."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import autonomy, consolidate, knowledge, orchestrator, state
from test_consolidate import DAY, T0, open_db, two_sources

NEWER = "NumPy 2.4.0 is the latest release of NumPy."


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def _finished(db, clusters, now, origin):
    """A task of `origin` carrying `clusters`, consolidated and finished as the worker finishes it."""
    prepared = orchestrator.prepare(db, "What is the latest numpy release version?", now, mode="fact_verification",
                                    origin=origin)
    with store.write(db):
        task_id = orchestrator.insert(db, prepared, now)
        state.save_clusters(db, task_id, clusters, now)
    out = consolidate.run(db, task_id, now)
    with store.write(db):
        state.update_task(db, task_id, now, status="completed", finished_at=now,
                          result={"consolidation": {k: out[k] for k in ("provisional", "superseded")}})
    autonomy.after_task(db, task_id, now)
    return task_id, out


def _open(db):
    return db.execute("SELECT scope, question FROM pending WHERE resolved_at IS NULL ORDER BY id").fetchall()


def test_a_refresh_that_replaces_an_item_asks_one_question_naming_the_replaced_item(db):
    old = _finished(db, [two_sources(published=T0 - 5 * DAY)], T0, "cli")[1]["provisional"][0]
    knowledge.review(db, old, True, T0 + 1)                 # accepted: its own question is closed
    assert _open(db) == []
    task_id, out = _finished(db, [two_sources(published=T0 - DAY, text=NEWER, hosts=("c.example", "d.example"))],
                             T0 + DAY, f"refresh:{old}")
    assert out["superseded"] and out["superseded"][0]["old"] == old
    new = out["superseded"][0]["new"]
    (scope, question), = _open(db)                          # one change, one question
    assert scope == f"web:knowledge:{new}"
    assert question.startswith(f"Accept as knowledge: «{knowledge.quote(NEWER)}» in place of knowledge #{old} «")
    assert knowledge.quote(knowledge.row(db, old)["statement"]) in question


def test_an_autonomous_task_that_found_a_new_item_still_reports_its_finding(db):
    """Control: a new item replaces nothing; its finding is reported as before."""
    task_id, out = _finished(db, [two_sources()], T0, "curiosity")
    assert out["provisional"] and not out["superseded"]
    assert {s for s, _ in _open(db)} == {f"web:knowledge:{out['provisional'][0]}", f"web:autonomy:{task_id}"}
    (question,) = [q for s, q in _open(db) if s.startswith("web:knowledge:")]
    assert " in place of " not in question
