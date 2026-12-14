"""V1 K3 (spec 5.3: projects) and K4 (spec 5.4: resume). Expected values come from the spec: an item is recalled only
in its own project or, standing, everywhere; the prefix never reaches the task, a query or a provider; a resume wording
answers with the same task's state card from durable records, inserting no task and calling nothing."""
import json
import socket
import subprocess
import sys
from types import SimpleNamespace

import pytest

from neuroscifi.instance import governance, store
from neuroscifi.webcortex import claims, consolidate, evolution, knowledge, orchestrator, projects, resume, state
from test_consolidate import T0, claim, cluster, reworded, task_with
from test_orchestrator import open_individual, run_with

DEADLINE = {"atlas": "The Atlas report deadline is 14 March 2027.",
            "atlas2": "The Atlas report deadline is 2 May 2027.",
            "borealis": "The Borealis survey deadline is 9 June 2027."}
ASK = "When is the Atlas report deadline?"


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def produced(db, statement, project, now, n=0):
    """An accepted item a finished task of `project` produced from two sources: (item id, task id)."""
    key = claims.claim_key(statement)
    clusters = [cluster([claim(f"http://h{n}{i}.example/doc", reworded(statement, i), key=key) for i in range(2)])]
    tid = task_with(db, clusters, now, objective=f"note {n}")
    with store.write(db):
        projects.tag(db, "task", tid, project)
    out = consolidate.run(db, tid, now)
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (now, tid))
    knowledge.review(db, out["provisional"][0], True, now + 1)
    return out["provisional"][0], tid


def recalled(db, project, topic=ASK):
    return {i["id"] for i in knowledge.query(db, topic, T0 + 100, project=project)["items"]}


def test_two_similar_projects_with_opposite_instructions_never_leak(individual, web):
    db, path = individual
    a, _ = produced(db, DEADLINE["atlas"], "atlas", T0 - 900, 1)
    b, _ = produced(db, DEADLINE["atlas2"], "atlas2", T0 - 800, 2)
    assert knowledge.row(db, a)["project"] == "atlas" and knowledge.row(db, b)["project"] == "atlas2"
    assert recalled(db, "atlas") == {a} and recalled(db, "atlas2") == {b} and recalled(db, None) == set()
    produced(db, DEADLINE["borealis"], "borealis", T0 - 700, 3)          # a third, unrelated project: no change
    assert recalled(db, "atlas") == {a} and recalled(db, "atlas2") == {b}
    for name, mine, other in (("Atlas", a, b), ("ATLAS2 ", b, a)):       # case and spaces do not matter
        task = orchestrator.submit(db, f"for project {name}: {ASK}", T0, surface="console")
        assert task["project"] == projects.name(name) and task["objective"] == ASK
        done = run_with(db, path, web, task, [])
        report = json.dumps(done["result"])
        assert done["result"]["memory"]["knowledge_ids"] == [mine]       # the answer from memory and its report
        assert knowledge.row(db, other)["statement"] not in report
    texts = [e["detail"].get("text", "") for t in orchestrator.listing(db) for e in state.events(db, t["id"])]
    assert not any("project" in str(t).lower() for t in texts)          # the prefix reached no query or event


def test_a_request_spoken_on_the_console_stays_in_the_consoles_project(individual, web):
    """v1 F3: the console's voice session was a surface of its own ("voice"), so a spoken question got no project while
    the console's line named one: it recalled only standing items and what it found became standing, recalled in
    every project. It now follows the console's active project, as typed requests do."""
    import time as _time
    from neuroscifi.voice.bridge import Bridge, Principal
    db, path = individual
    a, _ = produced(db, DEADLINE["atlas"], "atlas", T0 - 900, 1)
    b, _ = produced(db, DEADLINE["atlas2"], "atlas2", T0 - 800, 2)
    voice = Principal(name="owner", owner=True, research=True, origin="voice", label="Owner console",
                      device_prefix="console:")
    for name, mine, other in (("Atlas", a, b), ("Atlas2", b, a)):
        orchestrator.submit(db, f"for project {name}: What is the latest Kestrel release?", T0, surface="console")
        said = Bridge(_time.time).handle(db, voice, {}, ASK, None)
        task = orchestrator.get(db, said.task_id)
        assert task["origin"] == "voice" and task["project"] == projects.name(name)
        done = run_with(db, path, web, task, [])
        assert done["result"]["memory"]["knowledge_ids"] == [mine]
        assert knowledge.row(db, other)["statement"] not in json.dumps(done["result"])


def test_an_untagged_instruction_inside_a_project_stays_in_it(individual):
    db, _ = individual
    with store.write(db):
        projects.remember(db, "cli", T0, project="atlas")
    said = evolution._cli_assert(db, SimpleNamespace(statement="Atlas reports use metric units.", note=None,
                                                     project=None, standing=False), T0)
    kept = evolution._cli_assert(db, SimpleNamespace(statement="Reports are written in British English.",
                                                     note=None, project=None, standing=True), T0)
    assert said["project"] == "atlas" and kept["project"] is None
    assert said["id"] in recalled(db, "atlas", "units of Atlas reports")
    assert said["id"] not in recalled(db, "atlas2", "units of Atlas reports")      # the similar name: nothing leaks
    assert kept["id"] in recalled(db, "atlas2", "British English reports")         # standing: everywhere


def test_no_project_and_disagreeing_projects_ask_once_and_queue_nothing(individual):
    db, _ = individual
    produced(db, DEADLINE["atlas"], "atlas", T0 - 900, 1)
    produced(db, DEADLINE["atlas2"], "atlas2", T0 - 800, 2)
    count = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    out = orchestrator.submit(db, ASK, T0, surface="console")
    assert out["kind"] == "which_project" and set(out["projects"]) == {"atlas", "atlas2"} and "id" not in out
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == count
    other = orchestrator.submit(db, "What is the latest Kestrel release?", T0, surface="console")   # control
    assert other["id"] and other.get("project") is None


def test_the_named_project_stays_active_until_another_or_none(individual):
    db, _ = individual
    first = orchestrator.submit(db, "for project Atlas: What is the latest Kestrel release?", T0, surface="console")
    again = orchestrator.submit(db, "What is the latest Heron release?", T0 + 1, surface="console")
    assert first["project"] == again["project"] == "atlas"
    assert orchestrator.submit(db, "no project", T0 + 2, surface="console")["project"] is None
    assert orchestrator.submit(db, "What is the latest Osprey release?", T0 + 3, surface="console").get("project") is None
    assert projects.surface(db, "cli")["project"] is None                  # another surface is not touched


# ---- K4 ------------------------------------------------------------------------------------------------------------

WORDINGS = ("Pick up where we stopped.", "Let's continue", "Where were we?", "resume, please",
            "Can we get back to where we were?", "Neuro, carry on")

_SUBMIT = """
import sys
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator
db = store.open_existing(sys.argv[1])
print(orchestrator.submit(db, "for project Atlas: What is the latest Kestrel release?", 1_800_000_000.0,
                          surface="console")["id"])
"""


def _no_network(monkeypatch):
    def refused(*a, **k):
        raise AssertionError("a resume must not open a connection")
    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket, "create_connection", refused)


def test_resume_after_the_process_died_names_the_same_task_without_a_new_row(individual, monkeypatch):
    db, path = individual
    tid = subprocess.run([sys.executable, "-c", _SUBMIT, str(path)], check=True, capture_output=True,
                         text=True).stdout.strip()                       # another process asked, then ended
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='partial', finished_at=? WHERE id=?", (T0 + 5, tid))
    db.close()
    db = store.open_existing(path)
    try:
        _no_network(monkeypatch)
        state.set_config(db, {"enabled": False}, T0 + 6)                  # web access off still answers
        rows = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
        cards = []
        for words in WORDINGS:
            out = orchestrator.submit(db, words, T0 + 10, surface="console", resume=True, origin="console")
            assert out["kind"] == "resume" and out["task_id"] == tid, words
            cards.append(out["card"])
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == rows
        card = cards[0]
        assert all(c == card for c in cards)
        assert card["goal"]["objective"] == "What is the latest Kestrel release?" and card["goal"]["project"] == "atlas"
        assert card["next_step"]["step"] == "continue" and set(resume.CARD_FIELDS) <= set(card)
        assert projects.surface(db, "console")["task_id"] == tid           # D-V1: kept for follow-ups
    finally:
        db.close()


def test_resume_never_crosses_families_and_ignores_unrelated_changes(individual, monkeypatch):
    db, _ = individual
    mine = orchestrator.submit(db, "What is the latest Kestrel release?", T0, origin="pocket", family="f" * 64)
    orchestrator.submit(db, "What is the latest Heron release?", T0 + 1, origin="pocket", family="e" * 64)
    _no_network(monkeypatch)
    before = orchestrator.submit(db, "Pick up where we stopped", T0 + 2, origin="pocket", family="f" * 64,
                                 surface=projects.surface_of("pocket", "f" * 64), resume=True)
    assert before["task_id"] == mine["id"]
    with store.write(db):                                               # an unrelated task changes
        db.execute("UPDATE web_tasks SET status='failed' WHERE family=?", ("e" * 64,))
    after = orchestrator.submit(db, "Pick up where we stopped", T0 + 2, origin="pocket", family="f" * 64,
                                surface=projects.surface_of("pocket", "f" * 64), resume=True)
    assert after == before
    with store.write(db):                                               # two open pieces of work: one question
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,family,created_at,updated_at) "
                   "VALUES('t-2','What is the latest Osprey release?','quick_lookup','failed','pocket',?,?,?)",
                   ("f" * 64, T0 + 3, T0 + 3))
    asked = orchestrator.submit(db, "where were we?", T0 + 4, origin="pocket", family="f" * 64,
                                surface=projects.surface_of("pocket", "f" * 64), resume=True)
    assert asked["kind"] == "which_task" and {c["id"] for c in asked["candidates"]} == {mine["id"], "t-2"}


def test_a_forgotten_task_leaves_the_surface_and_is_never_a_candidate(individual):
    db, _ = individual
    task = orchestrator.submit(db, "What is the latest Kestrel release?", T0, surface="console")
    assert projects.surface(db, "console")["task_id"] == task["id"]
    tagged = orchestrator.submit(db, "for project Atlas: What is the latest Heron release?", T0, surface="cli")
    assert projects.of(db, "task", tagged["id"]) == "atlas"
    governance.forget_research(db, task["id"], T0 + 1)
    governance.forget_research(db, tagged["id"], T0 + 1)
    assert projects.surface(db, "console")["task_id"] is None
    assert db.execute("SELECT count(*) FROM web_projects").fetchone()[0] == 0
    out = orchestrator.submit(db, "Pick up where we stopped", T0 + 2, surface="console", resume=True)
    assert out["task_id"] is None and out["card"] is None


def test_a_replace_question_is_asked_only_within_one_project(individual):
    """k1's K5 with the project condition: items of different projects never ask whether one replaces the other; the
    same assertion in the same project asks once."""
    db, _ = individual
    first = knowledge.assert_fact(db, "Atlas reports use metric units.", T0, project="atlas")
    other = knowledge.assert_fact(db, "Atlas reports use imperial units.", T0 + 1, project="atlas2")
    standing = knowledge.assert_fact(db, "Atlas reports use imperial units.", T0 + 2)
    assert "asked" not in other and "asked" not in standing and other["superseded"] is None
    same = knowledge.assert_fact(db, "Atlas reports use imperial units.", T0 + 3, project="atlas")
    assert same["asked"]["replaces"] == first["id"]
    assert projects.of(db, "pending", same["asked"]["pending_id"]) == "atlas"
