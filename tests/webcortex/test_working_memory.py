"""V1 K13 (brief 2 "Working memory", spec 5.5): what matters for a turn is assembled from durable records, and under a
token limit it is dropped in a fixed order: redundant history first, then the rest of the history, the evidence and
the decisions; open work, contradictions and constraints last (the brief: "preserve constraints, contradictions and
unresolved work; remove redundant history before dropping decision-critical evidence"). The goal of the turn is never
dropped. Nothing of another project enters it."""
import json

import pytest

from neuroscifi.instance import store
from neuroscifi.inference.gateway import estimate_tokens
from neuroscifi.webcortex import knowledge, projects, working_memory

T0 = 1_800_000_000.0
LAST = ("open_work", "contradictions", "constraints")


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db
    finally:
        db.close()


def task(db, tid, objective, at, *, project="atlas", status="completed", summary=None):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at,finished_at,result) "
                   "VALUES(?,?,?,?,?,?,?,?,?)", (tid, objective, "quick_lookup", status, "console", at, at,
                                                 None if status == "partial" else at + 5,
                                                 json.dumps({"summary": summary or f"Answer to: {objective}"})))
        projects.tag(db, "task", tid, project)


def atlas(db):
    """The current turn's task with one record of every kind, three earlier turns (one repeating a later one) and a
    turn of a similarly named project."""
    task(db, "h-1", "When does the Atlas print shop open?", T0 - 900)
    task(db, "h-2", "Which courier does Atlas use?", T0 - 800)
    task(db, "h-3", "When does the Atlas print shop open?", T0 - 700)          # asked again: h-1 is redundant
    task(db, "other", "What is the Atlas2 budget?", T0 - 600, project="atlas2", summary="Atlas2 budget is EUR 9.")
    task(db, "now", "Plan the Atlas launch mailing.", T0, status="partial")
    rule = knowledge.assert_fact(db, "Atlas mailings go out on Tuesdays only.", T0 - 500, project="atlas")["id"]
    doubted = knowledge.assert_fact(db, "The Atlas list has 4,000 subscribers.", T0 - 400, project="atlas")["id"]
    foreign = knowledge.assert_fact(db, "Atlas2 mailings go out on Fridays.", T0 - 400, project="atlas2")["id"]
    with store.write(db):
        db.execute("UPDATE web_knowledge SET contradicting=? WHERE id=?",
                   (json.dumps([{"claim": "c-1", "text": "The Atlas list has 3,200 subscribers."}]), doubted))
        db.execute("INSERT INTO pending(kind,scope,question,created_at) VALUES('ask','web:research:now',"
                   "'Send the mailing to the full list or the active part?',?)", (T0 + 1,))
        db.execute("INSERT INTO pending(kind,scope,question,created_at,resolved_at,resolution) VALUES('ask',"
                   "'web:research:now','Use the spring template?',?,?,'yes')", (T0 + 2, T0 + 3))
        db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,retrieved_at,retrieval_mode,"
                   "created_at) VALUES('now','https://atlas.example/list','https://atlas.example/list',"
                   "'atlas.example','page',?, 'live', ?)", (T0 + 4, T0 + 4))
    return {"rule": rule, "doubted": doubted, "foreign": foreign}


def size(memory):
    return sum(estimate_tokens(json.dumps(item, sort_keys=True)) for items in memory["sections"].values()
               for item in items) + estimate_tokens(json.dumps(memory["goal"], sort_keys=True))


def test_everything_fits_at_a_large_limit_and_nothing_of_another_project_enters(individual):
    db = individual
    ids = atlas(db)
    memory = working_memory.assemble(db, "now", T0 + 10, limit=100_000)
    assert memory["dropped"] == [] and memory["over_limit"] is False and memory["tokens"] == size(memory)
    s = memory["sections"]
    assert [h["task_id"] for h in s["history"]] == ["h-3", "h-2"]
    assert [h["task_id"] for h in s["redundant_history"]] == ["h-1"]
    assert [c["knowledge_id"] for c in s["constraints"]] == [ids["rule"]]
    assert [c["knowledge_id"] for c in s["contradictions"]] == [ids["doubted"]]
    assert any("full list" in str(w) for w in s["open_work"]) and s["decisions"] and s["evidence"]
    text = json.dumps(memory)
    assert "Atlas2" not in text and "other" not in [h["task_id"] for h in s["history"]]


def test_at_a_small_limit_redundant_history_goes_first_and_constraints_contradictions_open_work_stay(individual):
    db = individual
    atlas(db)
    full = working_memory.assemble(db, "now", T0 + 10, limit=100_000)
    one_less = working_memory.assemble(db, "now", T0 + 10, limit=full["tokens"] - 1)
    assert one_less["dropped"] == [{"section": "redundant_history", "ref": "h-1"}]
    kept = sum(estimate_tokens(json.dumps(i, sort_keys=True)) for name in LAST for i in full["sections"][name]) \
        + estimate_tokens(json.dumps(full["goal"], sort_keys=True))
    small = working_memory.assemble(db, "now", T0 + 10, limit=kept)
    assert [d["section"] for d in small["dropped"]] == ["redundant_history", "history", "history", "evidence",
                                                         "decisions"]
    assert all(small["sections"][name] == full["sections"][name] for name in LAST)
    assert small["tokens"] <= kept and small["over_limit"] is False
    tiny = working_memory.assemble(db, "now", T0 + 10, limit=1)
    assert [d["section"] for d in tiny["dropped"]][-3:] == list(LAST)          # the last to go, in that order
    assert tiny["goal"]["task_id"] == "now" and tiny["over_limit"] is True     # the goal itself is never dropped


def test_an_unrelated_turn_in_another_project_changes_nothing(individual):
    """Control: a new task, item and question of the similar project leave the assembly byte-identical."""
    db = individual
    atlas(db)
    before = working_memory.assemble(db, "now", T0 + 10, limit=100_000)
    task(db, "other-2", "When does the Atlas2 print shop open?", T0 + 5, project="atlas2")
    knowledge.assert_fact(db, "Atlas2 mailings use the winter template.", T0 + 6, project="atlas2")
    assert working_memory.assemble(db, "now", T0 + 10, limit=100_000) == before
