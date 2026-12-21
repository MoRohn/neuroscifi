"""Lane f2 (code review of the v1 candidate, 2026-12-14, and lane s1's findings), each with its control:

- resume (spec 5.4 "unresolved work first"): only an offer to accept what a finished research found is the knowledge's
  question; a question disputing what the task concluded (sources now contradict it, a page echoing the system's own
  answer disagrees with it, its prediction failed) keeps the task unresolved, also when it was added as an update to
  an open offer of the same item;
- What changed (K2): an earlier answer that both found and used the replaced fact is one earlier answer, not two;
- a monitor run whose feeds listed more items than are kept (orchestrator.MAX_LISTED) says so: the uncounted items
  are counted and named as not established, never dropped silently."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge, orchestrator, state, triage, whatchanged
from test_orchestrator import T0, open_individual, run_with, site  # noqa: F401
from test_resume_review_questions import _finished, resume_individual  # noqa: F401
from test_update_triage import world

HELD = "The Atlas report deadline is 14 March 2027."
OFFER = f"Accept as knowledge: «{HELD}» (2 independent sources, confidence 0.80, freshness class stable)?"
DISPUTES = {
    "contradicted": f"Sources now contradict known «{HELD}»: «The Atlas report deadline is 2 February 2027.» (values "
                    "differ: 2027-02-02 vs 2027-03-14). Keep it as knowledge?",
    "echo": f"A page now disagrees with known «{HELD}»: «The Atlas report deadline is 9 May 2027.» (it repeats a value "
            "that only this system's own earlier answer had stated, without a source, so it is not counted as evidence "
            "and the known statement was not changed). Keep it as knowledge?",
    "prediction": f"Prediction failed: «{HELD}» was expected to hold at the next refresh, but a source states another "
                  "value. Keep it as knowledge?",
}


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def _item_of(db, task_id):
    with store.write(db):
        return db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,"
                          "freshness_class,first_verified_at,last_verified_at,valid_from,supporting,contradicting,"
                          "sources,claim_values,polarity,task_id,created_at,updated_at) VALUES('atla deadlin',1,?,"
                          "'accepted',0.7,0.1,'stable',?,?,?,'[]','[]','[]','[]',1,?,?,?)",
                          (HELD, T0, T0, T0, task_id, T0, T0)).lastrowid


def _picked(db):
    return orchestrator.submit(db, "Pick up where we stopped", T0 + 20, surface="console", origin="console",
                               resume=True)["task_id"]


@pytest.mark.parametrize("kind", sorted(DISPUTES))
def test_a_question_disputing_a_finished_research_s_conclusion_keeps_it_unresolved(resume_individual, kind):  # noqa: F811
    db, _ = resume_individual
    earlier = _finished(db, "for project Atlas: When is the Atlas report deadline?", T0)
    item = _item_of(db, earlier)
    with store.write(db):
        knowledge.open_question(db, f"web:knowledge:{item}", DISPUTES[kind], T0 + 2)
    later = _finished(db, "Count the lines that contain fig in fruit.txt", T0 + 10)
    assert _picked(db) == earlier and later != earlier


def test_a_dispute_added_to_an_open_offer_keeps_the_research_unresolved(resume_individual):  # noqa: F811
    db, _ = resume_individual
    earlier = _finished(db, "for project Atlas: When is the Atlas report deadline?", T0)
    item = _item_of(db, earlier)
    with store.write(db):
        asked = knowledge.open_question(db, f"web:knowledge:{item}", OFFER, T0 + 2)
    later = _finished(db, "Count the lines that contain fig in fruit.txt", T0 + 10)
    assert _picked(db) == later                                      # control: an offer alone does not
    with store.write(db):                                            # one open question per item: added as an update
        assert knowledge.open_question(db, f"web:knowledge:{item}", DISPUTES["contradicted"], T0 + 12) == asked
    assert _picked(db) == earlier


def test_an_earlier_answer_that_found_and_used_the_replaced_fact_is_counted_once(individual):
    """Found by lane s1: "2 earlier answer(s) rest on the replaced version" for one answer, which both produced the
    deadline and used it."""
    db, _ = individual
    deadline, venue, subject = world(db)
    relations = {r[0] for r in db.execute("SELECT relation FROM web_task_premises WHERE task_id=? AND knowledge_id=?",
                                          (subject, deadline))}
    assert relations == {"produced", "used"}
    knowledge.assert_fact(db, "The Atlas report deadline is 21 March 2027.", T0, project="atlas")
    out = whatchanged.build(db, subject, T0 + 1)
    assert [a["task_id"] for a in out["affected"]] == [subject]
    assert "1 earlier answer(s) rest on the replaced version." in out["sentence"]
    assert venue not in {a["knowledge_id"] for a in out["affected"]}         # control: the kept fact rests nothing


class _Listing:
    """A feed-like provider: no result, `n` items listed (every one it considered)."""
    general_web = False

    def __init__(self, n):
        from neuroscifi.webcortex.types import QUERY_KINDS
        self.name, self.kinds = "feeds", frozenset(QUERY_KINDS)
        self.last_listed = [{"url": f"https://news.example/item/{i}", "title": f"Local note {i}",
                             "published_at": T0 - 1000 + i, "summary": "", "feed": "https://news.example/rss"}
                            for i in range(n)]

    def search(self, query, limit, *, budget=None, usage=None):
        return []


@pytest.mark.parametrize("extra", [0, 7])
def test_a_listing_longer_than_is_kept_is_said_to_be_cut_and_counted(individual, site, extra):  # noqa: F811
    db, path = individual
    task = orchestrator.submit(db, "Atlas news", T0, origin="monitor:1")
    run_with(db, path, site, task, [_Listing(orchestrator.MAX_LISTED + extra)])
    checkpoint = state.task(db, task["id"])["checkpoint"]
    assert len(checkpoint["listed"]) == orchestrator.MAX_LISTED and checkpoint.get("listed_cut", 0) == extra
    with store.write(db):
        triage.record_listed(db, state.task(db, task["id"]), T0 + 1)
        triage.classify(db, task["id"], [r[0] for r in db.execute("SELECT id FROM web_sources WHERE task_id=?",
                                                                  (task["id"],))], project=None, topic="Atlas news",
                        now=T0 + 1)
    assert triage.counts(db, task["id"])["sources"] == orchestrator.MAX_LISTED
    assert triage.not_counted(db, task["id"]) == extra
    subject = _finished(db, "What is the Atlas report deadline?", T0 - 5000)
    with store.write(db):
        db.execute("UPDATE web_sources SET retrieved_at=? WHERE task_id=?", (T0 + 1, task["id"]))
    out = whatchanged.build(db, subject, T0 + 2)
    assert out["updates"]["sources"] == orchestrator.MAX_LISTED
    if extra:
        assert out["updates_not_counted"] == extra and "updates" in out["uncertain"]
        assert f"{extra} more listed updates were not kept, so they are not counted." in out["sentence"]
    else:                                                           # control: a listing that fits says nothing more
        assert out["updates_not_counted"] == 0 and "updates" not in out["uncertain"]
        assert "not counted" not in out["sentence"]
