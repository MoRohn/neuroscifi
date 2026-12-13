"""V1 K1 (spec section 5.2, audit C3): what a finished task used and produced (web_task_premises), the finished tasks
a changed item affects (a join over the supersedes chain, computed on demand, never a mark), and the owner's own
decisions (reject, archive, a superseding assertion) marking the knowledge and hypotheses that rest on the item."""
from types import SimpleNamespace

import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge, orchestrator, premises, reflection
from test_consolidate import DAY, T0, claim, cluster, consolidated, reworded, two_sources
from test_orchestrator import open_individual, run_with

OKAPI = "The okapi is a giraffid mammal native to the Ituri rainforest of the Democratic Republic of the Congo."
KESTREL = "Kestrel 3.1.0 is the latest release of the Kestrel build tool."
HERON = "Heron 7.2.0 is the latest release of the Heron database."


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def accepted(db, statement, key, hosts, now, objective):
    """An accepted knowledge item stated by two independent sources; (its id, the task that produced it)."""
    clusters = [cluster([claim(f"http://{h}/{key.split()[0]}", reworded(statement, n), key=key)
                         for n, h in enumerate(hosts)])]
    tid, out = consolidated(db, clusters, now, objective=objective)
    with store.write(db):                       # the research task finished as the worker finishes it
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (now, tid))
    knowledge.review(db, out["provisional"][0], True, now + 1)
    return out["provisional"][0], tid


def marks(db):
    return db.execute("SELECT subject_kind, subject_id, reason, status FROM web_rechecks ORDER BY id").fetchall()


def links(db):
    return set(db.execute("SELECT task_id, knowledge_id, relation FROM web_task_premises"))


def affected(db, kid):
    return {(t["task_id"], t["knowledge_id"], t["relation"]) for t in premises.affected_tasks(db, kid)}


def world(db, path, web):
    """C (okapi) produced by task P and used by task T's memory answer; D rests on C (supported_by); U unrelated."""
    c, p = accepted(db, OKAPI, "okapi giraffid mammal native", ("zoo.example", "museum.example"), T0 - 3600,
                    "What is an okapi?")
    d, _ = accepted(db, KESTREL, "kestrel latest version", ("k1.example", "k2.example"), T0 - 3000,
                    "What is the latest Kestrel release?")
    u, up = accepted(db, HERON, "heron latest version", ("h1.example", "h2.example"), T0 - 2000,
                    "What is the latest Heron release?")
    with store.write(db):
        premises.record(db, "knowledge", d, [("knowledge", c, "supported_by")], T0 - 2900)
    task = orchestrator.submit(db, "Where is the okapi native to?", T0)
    done = run_with(db, path, web, task, [])
    assert done["status"] == "completed" and done["result"]["memory"]["knowledge_ids"] == [c]
    return SimpleNamespace(c=c, d=d, u=u, p=p, up=up, t=task["id"])


def test_a_finished_task_records_what_it_used_and_what_it_produced(individual, web):
    db, path = individual
    w = world(db, path, web)
    assert {(w.t, w.c, "used"), (w.p, w.c, "produced")} <= links(db)
    assert affected(db, w.c) == set()                   # nothing changed yet: nothing is affected


def test_the_owner_rejecting_a_premise_marks_what_rests_on_it_and_lists_the_tasks_that_used_it(individual, web):
    """The audit's reproduction: knowledge D supported_by C, the owner rejects C. Before: no row in web_rechecks, D
    unmarked, no task listed. Now D is marked "to re-check" and the task that used C (and the one that produced it)
    are listed as affected; rejecting an unrelated item first marks and lists nothing."""
    db, path = individual
    w = world(db, path, web)
    knowledge.review(db, w.u, False, T0 + 10)       # control: an unrelated item (only the task that found it)
    assert marks(db) == [] and affected(db, w.c) == set() and affected(db, w.u) == {(w.up, w.u, "produced")}
    assert [(t["task_id"], t["knowledge_id"]) for t in reflection._cli_rechecks(
        db, SimpleNamespace(status=None, limit=50, rank=False, knowledge=None), T0 + 10)["tasks_affected"]["tasks"]] \
        == [(w.up, w.u)]
    before = knowledge.row(db, w.d)
    knowledge.review(db, w.c, False, T0 + 20)
    assert marks(db) == [("knowledge", w.d, "premise_contradicted", "marked")]
    assert affected(db, w.c) == {(w.t, w.c, "used"), (w.p, w.c, "produced")}
    after = knowledge.row(db, w.d)
    assert {k: after[k] for k in ("status", "confidence", "verification")} == \
        {k: before[k] for k in ("status", "confidence", "verification")}        # a mark changes nothing by itself
    out = reflection._cli_rechecks(db, SimpleNamespace(status=None, limit=50, rank=False, knowledge=w.c), T0 + 30)
    listed = out["tasks_affected"]
    assert {t["task_id"] for t in listed["tasks"]} == {w.t, w.p}
    used = next(t for t in listed["tasks"] if t["task_id"] == w.t)
    assert used["says"] == f"its answer used knowledge #{w.c}, which you rejected"


def test_archive_and_a_superseding_assertion_mark_dependents_and_follow_the_chain(individual, web):
    db, path = individual
    w = world(db, path, web)
    knowledge.archive(db, w.u, T0 + 10)                             # control: unrelated, nothing rests on it
    assert marks(db) == []
    new = knowledge.assert_fact(db, "The okapi is not native to the Ituri rainforest of the Democratic Republic of "
                                    "the Congo.", T0 + 20)
    assert new["superseded"] == w.c
    assert marks(db) == [("knowledge", w.d, "premise_superseded", "marked")]
    assert affected(db, new["id"]) == affected(db, w.c) == {(w.t, w.c, "used"), (w.p, w.c, "produced")}
    said = {t["task_id"]: t["says"] for t in premises.affected_tasks(db, new["id"])}
    assert said[w.t] == f"its answer used knowledge #{w.c}, which knowledge #{new['id']} replaced"


def test_a_decision_that_keeps_the_item_live_marks_nothing(individual, web):
    db, path = individual
    w = world(db, path, web)
    knowledge.review(db, w.c, True, T0 + 10)                        # accepted again: nothing changed
    assert marks(db) == [] and affected(db, w.c) == set()


def test_an_answer_that_points_at_prior_knowledge_records_every_item_not_only_the_three_shown(individual):
    """When nothing could be read the report points at what was known (its text shows three items): every one is
    recorded as used, not only the three in the text."""
    db, _ = individual
    ids = []
    for n, version in enumerate(("1.0.0", "1.1.0", "1.2.0", "1.3.0")):
        tid, out = consolidated(db, [two_sources(text=f"Plover {version} is a release of the Plover compiler.",
                                                 key=f"plover compiler release {n}",
                                                 hosts=(f"p{n}a.example", f"p{n}b.example"))], T0 - DAY + n)
        ids += out["provisional"]
    run = SimpleNamespace(objective="Which releases of the Plover compiler exist?", clock=lambda: T0,
                          checkpoint={"known": ids})
    report = {"limitations": [], "answer": [{"text": "x"}], "uncertainties": []}
    status, _ = orchestrator._nothing_read(db, run, report, "Nothing could be read")
    assert status == "partial" and sorted(report["memory"]["knowledge_ids"]) == sorted(ids)
    assert sum(f"knowledge #{k} " in report["uncertainties"][0] for k in ids) == 3
