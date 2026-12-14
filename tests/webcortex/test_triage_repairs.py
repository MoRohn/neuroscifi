"""V1 K7 repairs (spec 5.11, brief section 7 A; found by the acceptance journeys, lane k4). Each class follows from the
spec's words, never from the code's output:

- older period means the source is about an earlier period than the held fact. A date a statement asserts as its value
  (a deadline, an arrival day) says what the value is, not when the statement is about: a correction that moves a
  deadline earlier is a change. A past-tense statement framed in an earlier year ("In 2025 ... was") is about 2025.
- confirms: the same value of a held item, stated in the words of one of the sources the item was made from.
- repeat: a copy of a correction published after it is a repeat of that first copy, counted once among the distinct.
And K2 (brief section 3 "What changed?"): the prior conclusion shown is the held fact the change was judged against, the
decisive passage is the changing source's own sentence, and after the owner forgets a fact the answer rested on, what
became uncertain is named. Each repair has a control: an irrelevant update or an unrelated forget changes nothing."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import consolidate, knowledge, orchestrator, premises, projects, state, triage, \
    whatchanged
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


LEAD = "2 sources read; the top statement is corroborated."


def subject(db, items, objective):
    """The finished task (project atlas) whose answer used `items`, its report led by LEAD."""
    tid = task_with(db, [], T0 - 2500, objective=objective)
    report = {"summary": LEAD, "memory": {"knowledge_ids": list(items)}}
    with store.write(db):
        projects.tag(db, "task", tid, "atlas")
        db.execute("UPDATE web_tasks SET status='completed', finished_at=?, result=? WHERE id=?",
                   (T0 - 2000, state.dumps(report), tid))
        premises.record_task(db, tid, report)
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


def test_the_prior_conclusion_is_the_held_fact_and_the_passage_is_the_changing_source_s(individual):
    db, _ = individual
    deadline, _ = held(db, [HELD_DEADLINE, "The Atlas report deadline is 14 March 2027, the office said."], "atlas",
                       T0 - 3000, 1)
    budget, _ = held(db, [HELD_BUDGET, "Officials said that the Atlas review budget is 40000 euros."], "atlas",
                     T0 - 2900, 2)
    task = subject(db, [deadline, budget], "What are the Atlas report deadline and the Atlas review budget?")
    mon = monitor(db)
    with store.write(db):
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1500)
    control = whatchanged.build(db, task, T0)                     # control: an irrelevant update, no change
    assert control["prior_conclusion"]["value"] == {"task_id": task, "statement": LEAD}
    correction = "The Atlas report deadline is 2 February 2027."
    with store.write(db):
        moved = _source(db, mon, "wire.example", correction, T0 - 1400, 1801526400.0)
        _source(db, mon, "post.example", HELD_BUDGET, T0 - 1300)
    out = whatchanged.build(db, task, T0)
    assert out["prior_conclusion"]["value"] == {"knowledge_id": deadline, "statement": HELD_DEADLINE, "version": 1,
                                                "status": "accepted"} and out["prior_conclusion"]["settled"]
    assert out["decisive_fact"]["value"]["statement"] == correction
    assert out["decisive_fact"]["value"]["against_knowledge_id"] == deadline
    url = db.execute("SELECT url FROM web_sources WHERE id=?", (moved,)).fetchone()[0]
    assert out["source"]["value"] == {"url": url, "passage": correction} and url.startswith("https://wire.example/")
    assert [x for x in out["unsettled"]["value"] if x.get("changes") not in (None, deadline)] == []
    assert rain in {r["source_id"] for r in triage.rows(db, task) if r["class"] == "irrelevant"}
    assert HELD_DEADLINE in out["sentence"] and correction in out["sentence"]


@pytest.mark.parametrize("relation", ["used", "produced"])
def test_after_the_owner_forgets_a_fact_the_answer_rested_on_the_answer_names_what_is_uncertain(individual,
                                                                                                 relation):
    db, _ = individual
    deadline, maker = held(db, [HELD_DEADLINE, "The Atlas report deadline is 14 March 2027, the office said."],
                           "atlas", T0 - 3000, 1)
    unrelated, _ = held(db, ["The Borealis budget is 9000 euros.", "Officials said the Borealis budget is 9000 euros."],
                        "borealis", T0 - 2900, 2)
    if relation == "used":
        task = subject(db, [deadline], "When is the Atlas report deadline?")
    else:                       # the research that found it: its report lists what it made
        task = maker
        report = {"summary": LEAD, "consolidation": {"provisional": [deadline]}}
        with store.write(db):
            db.execute("UPDATE web_tasks SET result=? WHERE id=?", (state.dumps(report), task))
            premises.record_task(db, task, report)
    knowledge.forget(db, unrelated, T0)                           # control: a fact the answer never rested on
    before = whatchanged.build(db, task, T0 + 1)
    assert before["uncertain"] == [] and "Not established" not in before["sentence"]
    knowledge.forget(db, deadline, T0 + 2)
    after = whatchanged.build(db, task, T0 + 3)
    assert "prior_conclusion" in after["uncertain"] and not after["prior_conclusion"]["settled"]
    assert "Not established: prior conclusion" in after["sentence"]
    assert "Nothing the earlier answer rests on has changed" not in after["sentence"]


def test_a_source_about_a_similarly_named_project_s_subject_is_that_project_s(individual):
    """"Other project" means the source matches another project's knowledge better than the active one's: when the
    subject words match both alike, the closer wording decides (the source never says "North")."""
    db, _ = individual
    mine, _ = held(db, ["The Kestrel North workshop venue holds 260 people.",
                        "Officials said that the Kestrel North workshop venue holds 260 people."], "kestrel north",
                   T0 - 3000, 1)
    theirs, _ = held(db, ["The Kestrel workshop venue holds 80 people.",
                          "Officials said that the Kestrel workshop venue holds 80 people."], "kestrel", T0 - 2900, 2)
    mon = monitor(db)
    with store.write(db):
        stale = _source(db, mon, "wire.example", "In 2025 the Kestrel workshop venue held 200 people.", T0 - 1400)
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1300)
        for_north = {r["source_id"]: r for r in triage.classify(db, "t-north", [stale, rain], project="kestrel north",
                                                                topic="Kestrel North workshop", now=T0)}
        for_kestrel = {r["source_id"]: r for r in triage.classify(db, "t-kestrel", [stale, rain], project="kestrel",
                                                                  topic="Kestrel workshop", now=T0)}
    assert (for_north[stale]["class"], for_north[stale]["knowledge_id"]) == ("other_project", theirs)
    assert (for_kestrel[stale]["class"], for_kestrel[stale]["knowledge_id"]) == ("older_period", theirs)  # control
    assert for_north[rain]["class"] == for_kestrel[rain]["class"] == "irrelevant" and mine != theirs


def test_a_source_that_restates_a_held_sentence_in_its_own_frame_matches_that_item(individual):
    """A source that says a held sentence word for word inside words of its own ("According to the latest notice,
    ...") states that item's fact, whatever its key kept: it confirms it for its project and is another project's
    for the other one."""
    db, _ = individual
    from neuroscifi.webcortex import claims
    plain = "The Juniper shipment arrives on 15 January 2027."
    framed = "According to the latest notice, the Juniper shipment arrives on 15 January 2027."
    assert not (set(claims.claim_key(framed).split()) >= set(claims.claim_key(plain).split()))   # keys part ways
    juniper, _ = held(db, [plain, "The Juniper shipment arrives on 15 January 2027, the office said."], "juniper",
                      T0 - 3000, 1)
    held(db, ["The Juniper2 shipment arrives on 27 August 2027.",
              "The Juniper2 shipment arrives on 27 August 2027, the office said."], "juniper2", T0 - 2900, 2)
    mon = monitor(db)
    with store.write(db):
        page = _source(db, mon, "wire.example", framed, T0 - 1400)
        rain = _source(db, mon, "rain.example", RAIN, T0 - 1300)
        mine = {r["source_id"]: r for r in triage.classify(db, "t-1", [page, rain], project="juniper",
                                                           topic="Juniper shipment", now=T0)}
        other = {r["source_id"]: r for r in triage.classify(db, "t-2", [page, rain], project="juniper2",
                                                            topic="Juniper2 shipment", now=T0)}
    assert (mine[page]["class"], mine[page]["knowledge_id"]) == ("confirms", juniper)
    assert (other[page]["class"], other[page]["knowledge_id"]) == ("other_project", juniper)
    assert mine[rain]["class"] == other[rain]["class"] == "irrelevant"
