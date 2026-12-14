"""V1 K7 repairs (spec 5.11, brief section 7 A; found by the acceptance journeys, lane k4). Each class follows from the
spec's words, never from the code's output:

- older period means the source is about an earlier period than the held fact. A date a statement asserts as its value
  (a deadline, an arrival day) says what the value is, not when the statement is about: a correction that moves a
  deadline earlier is a change. A past-tense statement framed in an earlier year ("In 2025 ... was") is about 2025.
- confirms: the same value of a held item, stated in the words of one of the sources the item was made from.
- repeat: a copy of a correction published after it is a repeat of that first copy, counted once among the distinct.
Each repair has a control: an irrelevant update in the same set stays irrelevant and changes nothing held."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import consolidate, knowledge, orchestrator, premises, projects, triage
from test_consolidate import T0, claim, cluster, task_with
from test_orchestrator import open_individual
from test_update_triage import DAY, _source

HELD_DEADLINE = "The Atlas report deadline is 14 March 2027."
HELD_BUDGET = "The Atlas review budget is 40000 euros."
RAIN = "Local rainfall was above average in November."


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def held(db, wordings, project, now, n):
    """An accepted item of `project` made from two sources that state it in the given wordings (each its own claim key,
    as extraction keys them); (item id, the task that made it)."""
    from neuroscifi.webcortex import claims
    made = cluster([claim(f"http://h{n}{i}.example/doc", w, key=claims.claim_key(w), published=now - DAY)
                    for i, w in enumerate(wordings)])
    tid = task_with(db, [made], now, objective=f"note {n}")
    with store.write(db):
        projects.tag(db, "task", tid, project)
    out = consolidate.run(db, tid, now)
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (now, tid))
    knowledge.review(db, out["provisional"][0], True, now + 1)
    return out["provisional"][0], tid


def subject(db, items, objective):
    """The finished task (project atlas) whose answer used `items`."""
    tid = task_with(db, [], T0 - 2500, objective=objective)
    with store.write(db):
        projects.tag(db, "task", tid, "atlas")
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (T0 - 2000, tid))
        premises.record_task(db, tid, {"memory": {"knowledge_ids": list(items)}})
    return tid


def monitor(db):
    return orchestrator.submit(db, "Atlas news", T0 - 1500, origin="monitor:1")["id"]


def classes(db, task_id, sources):
    rows = {r["source_id"]: r for r in triage.classify(db, task_id, sources, project="atlas",
                                                         topic="Atlas report deadline", now=T0)}
    return [rows[s]["class"] for s in sources], rows


def test_a_correction_to_an_earlier_date_is_a_change_and_its_copy_a_repeat(individual):
    db, _ = individual
    deadline, _ = held(db, [HELD_DEADLINE, "The Atlas report deadline is 14 March 2027, the office said."], "atlas",
                       T0 - 3000, 1)
    with store.write(db):        # as extraction dates it (K8): the one date the sentences state
        db.execute("UPDATE web_knowledge SET event_at=? WHERE id=?", (1804982400.0, deadline))   # 14 March 2027
    task = subject(db, [deadline], "When is the Atlas report deadline?")
    mon = monitor(db)
    earlier = "The Atlas report deadline is 2 February 2027."
    with store.write(db):
        first = _source(db, mon, "wire.example", earlier, T0 - 1400, 1801526400.0)        # 2 February 2027
        copy = _source(db, mon, "daily.example", earlier, T0 - 1300, 1801526400.0)
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1200)
        got, rows = classes(db, task, [first, copy, rain])
    assert got == ["changes", "repeat", "irrelevant"]
    assert rows[first]["knowledge_id"] == deadline and rows[copy]["repeat_of"] == first
    assert triage.counts(db, task)["distinct"] == 2
    assert knowledge.row(db, deadline)["status"] == "accepted"           # control: nothing held moved


def test_a_past_statement_framed_in_an_earlier_year_is_an_older_period(individual):
    db, _ = individual
    budget, _ = held(db, [HELD_BUDGET, "Officials said that the Atlas review budget is 40000 euros."], "atlas",
                     T0 - 3000, 1)
    deadline, _ = held(db, [HELD_DEADLINE, "The Atlas report deadline is 14 March 2027, the office said."], "atlas",
                       T0 - 2900, 2)
    with store.write(db):
        db.execute("UPDATE web_knowledge SET event_at=? WHERE id=?", (1804982400.0, deadline))
    task = subject(db, [budget, deadline], "What are the Atlas report deadline and the Atlas review budget?")
    mon = monitor(db)
    with store.write(db):
        no_date = _source(db, mon, "wire.example", "In 2025 the Atlas review budget was 30000 euros.", T0 - 1400)
        dated = _source(db, mon, "post.example", "In 2025 the Atlas report deadline was 3 March 2025.", T0 - 1300,
                        1740960000.0)                                    # 3 March 2025
        now_said = _source(db, mon, "news.example", "The Atlas review budget is 30000 euros.", T0 - 1200)
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1100)
        got, rows = classes(db, task, [no_date, dated, now_said, rain])
    assert got == ["older_period", "older_period", "changes", "irrelevant"]
    assert (rows[no_date]["knowledge_id"], rows[dated]["knowledge_id"]) == (budget, deadline)


def test_the_same_value_in_the_words_of_a_held_source_confirms(individual):
    db, _ = individual
    # the item's own statement carries a reporting phrase; one of its sources said it plainly
    plain = "The Atlas budget is 40000 euros."
    budget, _ = held(db, ["The Atlas budget is 40000 euros according to the committee.", plain], "atlas", T0 - 3000, 1)
    task = subject(db, [budget], "What is the Atlas budget?")
    mon = monitor(db)
    with store.write(db):
        same = _source(db, mon, "wire.example", plain, T0 - 1400)
        other = _source(db, mon, "post.example", "The Atlas budget is 55000 euros.", T0 - 1300)   # not a copy of it
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1200)
        got, rows = classes(db, task, [same, other, rain])
    assert got == ["confirms", "changes", "irrelevant"]
    assert rows[same]["knowledge_id"] == rows[other]["knowledge_id"] == budget
