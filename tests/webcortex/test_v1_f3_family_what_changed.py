"""v1 fix lane F3, architecture review item 5: a paired phone not marked as the owner's never reads the owner's
knowledge through What changed?, nor learns that it differs by project.

Lane f1 kept the owner's knowledge out of a phone's resume card, but the what-changed answer of the same request
(resume.answer -> whatchanged.build) still carried the prior conclusion, the decisive fact, its source and the current
recommendation: knowledge statements the owner holds, quoted to the phone. For a family not marked as the owner's those
fields are now withheld (value None, named in `withheld`; the sentence quotes none of them), and so are the earlier
answers resting on them (the owner's other tasks), the drafts revised and what was sent. What the phone's own question
produced is not the owner's to withhold: when every item the answer rests on was made by a task of that family (its
report already showed it), and every source it quotes was read by one, the phone reads what changed about it; the
owner's drafts and sends stay withheld, and the earlier answers named are only that family's. A source another task
read (the owner's monitor) is the owner's: what rests on it is withheld too, the phone's counts leave it out, and the
answer names no other task (v1 fix lane f4; until then the phone read the monitor's statement, address and task id).
The "which project" question,
even without its statements, told the phone that what the owner knows differs by project: such a phone is no longer
asked it; its request goes on with no project, so only what applies everywhere is recalled. The owner's surfaces and an
owner-marked phone are unchanged: the controls."""
import json

import test_projects_resume as k3

from neuroscifi.instance import store
from neuroscifi.webcortex import claims, knowledge, orchestrator, premises, projects, resume, state, text

FAMILY = "f" * 64
HELD = "The Atlas report deadline is 14 March 2027."
MOVED = "The Atlas report deadline is 2 February 2027."
T0 = k3.T0
individual = k3.individual
WITHHELD = ["prior_conclusion", "decisive_fact", "source", "current_recommendation"]


def changed_since(db, family, *, own=False, read_by_family=False):
    """A finished research of project atlas, asked by `family` (None: the owner), whose answer used the owner's
    deadline (`own`: an item that research itself produced), and a monitor's source read after it that states another
    deadline (`read_by_family`: read by another research of that family instead): the task id."""
    held = knowledge.assert_fact(db, HELD, T0 - 5000, project="atlas")["id"]
    task = orchestrator.submit(db, "for project Atlas: When is the Atlas report deadline?", T0 - 4000,
                               origin="pocket" if family else "console", family=family,
                               surface=projects.surface_of("pocket" if family else "console", family))["id"]
    mon = orchestrator.submit(db, "Atlas news", T0 - 1500, origin="pocket", family=family)["id"] if read_by_family \
        else orchestrator.submit(db, "Atlas news", T0 - 1500, origin="monitor:1")["id"]
    url = "https://wire.example/atlas/1"
    with store.write(db):
        if own:
            db.execute("UPDATE web_knowledge SET task_id=? WHERE id=?", (task, held))
        report = {"summary": HELD, "memory": {"knowledge_ids": [] if own else [held]}}
        db.execute("UPDATE web_tasks SET status='completed', finished_at=?, result=? WHERE id=?",
                   (T0 - 3000, state.dumps(report), task))
        premises.record_task(db, task, report)
        sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                         "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,'wire.example','page',?,?,'live',?,?)",
                         (mon, url, url, T0 - 1400, T0 - 1340, "b" * 64, T0 - 1400)).lastrowid
        db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
                   "retrieved_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',1,?,?,'wire.example',?,0,?)",
                   ("d" * 24, mon, sid, MOVED, claims.claim_key(MOVED), state.dumps(text.values(MOVED)), url,
                    T0 - 1340, T0 - 1400))
    return task


def said(out) -> list:
    dumped = json.dumps(out)
    return [s for s in (HELD, MOVED, "wire.example") if s in dumped]


def test_f3_an_unmarked_phone_gets_what_changed_without_the_owners_knowledge(individual):
    db, _ = individual
    task = changed_since(db, FAMILY)
    typed = orchestrator.submit(db, "What changed since we last looked?", T0, origin="pocket", family=FAMILY,
                                surface=projects.surface_of("pocket", FAMILY), resume=True)
    direct = resume.answer(db, "what_changed", T0, family=FAMILY, task_id=task)
    for out in (typed, direct):
        wc = out["what_changed"]
        assert out["task_id"] == task and said(out) == []
        assert all(wc[name]["value"] is None and wc[name]["records"] == [] for name in WITHHELD)
        assert set(WITHHELD) <= set(wc["withheld"]) and wc["affected"] == []
        assert "Withheld on this device" in wc["sentence"]
        assert wc["rests_on"] == {"knowledge": [], "tasks": []} and wc["unsettled"]["value"] is None
        assert wc["updates"]["sources"] == 0 and "new source" not in wc["sentence"]    # the monitor's is not counted
    owner = resume.answer(db, "what_changed", T0, task_id=task)                       # control: the owner
    assert said(owner) == [HELD, MOVED, "wire.example"] and owner["what_changed"]["withheld"] == []
    marked = resume.answer(db, "what_changed", T0, own_family=FAMILY, task_id=task)   # control: the owner's own phone
    assert said(marked) == [HELD, MOVED, "wire.example"]


def test_f3_an_unmarked_phone_is_not_told_that_knowledge_differs_by_project(individual):
    db, _ = individual
    k3.produced(db, k3.DEADLINE["atlas"], "atlas", T0 - 900, 1)
    k3.produced(db, k3.DEADLINE["atlas2"], "atlas2", T0 - 800, 2)
    out = orchestrator.submit(db, k3.ASK, T0, origin="pocket", family=FAMILY,
                              surface=projects.surface_of("pocket", FAMILY))
    assert "id" in out and out.get("project") is None                   # no question: queued with no project
    assert "differs by project" not in json.dumps(out)
    assert [i["id"] for i in knowledge.query(db, k3.ASK, T0, project=out.get("project"))["items"]] == []
    owner = orchestrator.submit(db, k3.ASK, T0, surface="console")                  # control: the owner is asked
    assert owner["kind"] == "which_project" and "differs by project" in owner["question"]


def test_f3_an_unmarked_phone_reads_what_changed_about_what_its_own_question_produced(individual):
    db, _ = individual
    task = changed_since(db, FAMILY, own=True, read_by_family=True)
    out = resume.answer(db, "what_changed", T0, family=FAMILY, task_id=task)
    wc = out["what_changed"]
    assert said(out) == [HELD, MOVED, "wire.example"]
    assert wc["prior_conclusion"]["value"]["statement"] == HELD and wc["decisive_fact"]["value"]["statement"] == MOVED
    assert wc["withheld"] == ["drafts", "sent"] and wc["drafts"]["value"] is None and wc["sent"]["value"] is None
    assert "Withheld on this device: drafts, sent." in wc["sentence"] and "Nothing has been sent" not in wc["sentence"]
    assert wc["updates"]["sources"] == 1                                            # its own research's source
    other = "e" * 64                                     # control: another family asking of it reads nothing of it
    assert said(resume.answer(db, "what_changed", T0, family=other, task_id=task) or {}) == []


def test_f4_an_unmarked_phone_never_reads_what_the_owners_monitor_read_about_its_own_answer(individual):
    """The phone's own item, changed by a source the owner's monitor read: the statement, its address, the passage
    and the monitor's task id are the owner's, so the answer withholds them (it read them before lane f4)."""
    db, _ = individual
    task = changed_since(db, FAMILY, own=True)
    out = resume.answer(db, "what_changed", T0, family=FAMILY, task_id=task)
    wc = out["what_changed"]
    dumped = json.dumps(out)
    assert MOVED not in dumped and "wire.example" not in dumped and "d" * 24 not in dumped
    monitor = db.execute("SELECT id FROM web_tasks WHERE origin='monitor:1'").fetchone()[0]
    assert monitor not in dumped
    assert all(wc[name]["value"] is None for name in WITHHELD) and set(WITHHELD) <= set(wc["withheld"])
    assert wc["rests_on"] == {"knowledge": [], "tasks": []} and wc["updates"]["sources"] == 0
    owner = resume.answer(db, "what_changed", T0, task_id=task)                       # control: the owner reads it
    assert said(owner) == [HELD, MOVED, "wire.example"] and owner["what_changed"]["rests_on"]["tasks"] == [monitor]
