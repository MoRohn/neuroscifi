"""V1 K7 (spec 5.11: update triage) and K2 ("What changed?"). Each seed generates a dated update set against held
project context: a correction of the accepted premise and its syndicated copies, a confirmation of a separate fact, a
near-match for another project, a stale source about an older period, new and irrelevant items, with counts, wording
and domains varied. The answer key is built here, beside the generator, never read from the product."""
import random

import pytest

from neuroscifi.instance import governance, store
from neuroscifi.webcortex import claims, knowledge, orchestrator, premises, state, text, triage, whatchanged
from test_consolidate import T0
from test_orchestrator import open_individual
from test_projects_resume import produced

DAY = 86400.0
DEADLINE = "The Atlas report deadline is 14 March 2027."
VENUE = "The Atlas review budget is 40000 euros."
OTHER = "The Atlas2 report deadline is 2 May 2027."


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def _source(db, task_id, host, sentence, at, event_at=None, n=[0]):
    n[0] += 1
    url = f"https://{host}/item/{n[0]}"
    sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                     "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,?,'page',?,?,'live',?,?)",
                     (task_id, url, url, host, at, at + 60, f"{n[0]:064x}", at)).lastrowid
    db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
               "retrieved_at,event_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',?,?,?,?,?,?,0,?)",
               (f"{n[0]:024x}", task_id, sid, sentence, claims.claim_key(sentence), claims.polarity(sentence),
                state.dumps(text.values(sentence)), url, host, at + 60, event_at, at))
    return sid


def world(db):
    """The subject task (project atlas) used the accepted deadline and venue; atlas2 holds its own deadline."""
    deadline, subject = produced(db, DEADLINE, "atlas", T0 - 3000, 1)
    venue, _ = produced(db, VENUE, "atlas", T0 - 2900, 2)
    produced(db, OTHER, "atlas2", T0 - 2800, 3)
    with store.write(db):
        db.execute("UPDATE web_knowledge SET event_at=? WHERE id=?", (T0 - 12 * DAY, deadline))
        db.execute("UPDATE web_tasks SET objective='When is the Atlas report deadline?', finished_at=? WHERE id=?",
                   (T0 - 2000, subject))
        premises.record_task(db, subject, {"memory": {"knowledge_ids": [deadline, venue]}})
    return deadline, venue, subject


def updates(db, seed):
    """A seeded update set in its own (monitor) task; returns (task id, {source id: expected class})."""
    rnd = random.Random(seed)
    task = orchestrator.submit(db, "Atlas news", T0 - 1500, origin="monitor:1")["id"]
    hosts = iter(rnd.sample([f"{w}{i}.example" for w in ("wire", "daily", "post", "news", "blog") for i in range(9)], 40))
    plan = [("changes", "The Atlas report deadline is 21 March 2027.", None),
            ("confirms", rnd.choice([VENUE, "This year the Atlas review budget is 40000 euros."]), None),
            ("other_project", OTHER.replace("2 May", rnd.choice(["9 May", "16 May"])), None),
            ("older_period", "The Atlas report deadline is 30 March 2026.", T0 - 400 * DAY),
            ("new", rnd.choice(["The Atlas report will include a methods appendix.",
                                "Each Atlas report section gets a named reviewer this time."]), None)]
    plan += [("irrelevant", sentence, None) for sentence in rnd.sample(  # distinct stories: none copies another
        ["The city marathon starts at 9 am on Sunday.", "A new bakery opened near the central station.",
         "Local rainfall was above average in November.", "The museum extends its opening hours in winter.",
         "Two ferries were added to the harbour timetable.", "The library lends board games from next month."],
        rnd.randint(2, 6))]
    copies = rnd.randint(1, 3)
    order = list(range(1, len(plan)))
    rnd.shuffle(order)
    key, at = {}, T0 - 1400
    with store.write(db):
        sid = _source(db, task, next(hosts), plan[0][1], at)                  # the correction first
        key[sid] = "changes"
        for c in range(copies):                                               # its syndicated copies after it
            key[_source(db, task, next(hosts), plan[0][1], at + 100 + c)] = "repeat"
        for i in order:
            cls, sentence, event = plan[i]
            key[_source(db, task, next(hosts), sentence, at + 1000 + i, event)] = cls
    return task, key


@pytest.mark.parametrize("seed", range(5))
def test_each_update_gets_the_class_of_the_answer_key_and_counts_are_recomputed(individual, seed):
    db, _ = individual
    deadline, venue, subject = world(db)
    _, key = updates(db, seed)
    out = whatchanged.build(db, subject, T0)
    got = {r["source_id"]: r["class"] for r in triage.rows(db, subject)}
    assert got == key
    assert out["updates"] == {"sources": len(key), "distinct": len(key) - sum(c == "repeat" for c in key.values()),
                              "by_class": {c: sum(v == c for v in key.values()) for c in triage.CLASSES}}
    judged = {r["class"]: r for r in triage.rows(db, subject)}
    assert (judged["changes"]["knowledge_id"], judged["confirms"]["knowledge_id"]) == (deadline, venue)
    assert out["decisive_fact"]["value"]["statement"] == "The Atlas report deadline is 21 March 2027."
    assert out["decisive_fact"]["settled"] is False and "current_recommendation" in out["uncertain"]
    assert out["source"]["value"]["passage"] == "The Atlas report deadline is 21 March 2027."


def test_the_owner_s_correction_is_the_decisive_fact_and_names_the_affected_answer(individual):
    db, _ = individual
    deadline, _, subject = world(db)
    new = knowledge.assert_fact(db, "The Atlas report deadline is 21 March 2027.", T0, project="atlas")
    assert new["superseded"] == deadline
    out = whatchanged.build(db, subject, T0 + 1)
    assert out["prior_conclusion"]["value"]["knowledge_id"] == deadline and out["prior_conclusion"]["settled"]
    assert out["decisive_fact"]["value"]["knowledge_id"] == new["id"] and out["decisive_fact"]["settled"]
    assert out["current_recommendation"]["value"]["knowledge_id"] == new["id"]
    assert subject in {a["task_id"] for a in out["affected"]}
    assert "source" in out["uncertain"]          # the owner's word has no passage: named, never filled in
    assert "21 March 2027" in out["sentence"] and "Not established: source" in out["sentence"]


def test_an_irrelevant_update_changes_nothing(individual):
    db, _ = individual
    _, _, subject = world(db)
    before = whatchanged.build(db, subject, T0)
    task = orchestrator.submit(db, "Atlas news", T0 - 1500, origin="monitor:1")["id"]
    with store.write(db):
        _source(db, task, "rain.example", "Local rainfall was above average in November.", T0 - 1400)
    after = whatchanged.build(db, subject, T0)
    fields = ("prior_conclusion", "decisive_fact", "source", "current_recommendation", "unsettled", "affected")
    assert {f: after[f] for f in fields} == {f: before[f] for f in fields}
    assert after["updates"]["by_class"]["irrelevant"] == 1 and after["updates"]["sources"] == 1


def test_a_forgotten_source_or_task_takes_its_classes(individual):
    db, _ = individual
    _, _, subject = world(db)
    task, key = updates(db, 0)
    whatchanged.build(db, subject, T0)
    assert len(triage.rows(db, subject)) == len(key)
    governance.forget_research(db, task, T0 + 1)
    assert triage.rows(db, subject) == []
    governance.forget_research(db, subject, T0 + 2)
    assert db.execute("SELECT count(*) FROM web_update_classes").fetchone()[0] == 0
