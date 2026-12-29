"""What a caller offers to autonomous admission on the paths of Rest and Sleep: the day's allowance is asked first on
both, only what was offered is answered with, its words are sent as they are, and nothing found by it is pursued."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import autonomy, orchestrator, state
from test_orchestrator import T0, open_individual
from test_project_fence import item

DAY = 86400.0
WORDS = "python csv column csv manual edge cases"
KEY = "capability:" + "a" * 32
OFFER = {"kind": "capability", "key": KEY, "statement": WORDS, "mode": "quick_lookup", "info_gain": 1.0,
         "signals": {"gap": 1.0}}
KNOWN = "The Zephyr compiler version 4.2.0 was released on 17 November 2026."


@pytest.fixture
def db(tmp_path):
    for db, _path in open_individual(tmp_path):
        autonomy.enable(db, T0 - DAY)
        yield db


def curiosity(db, now=T0, key=None, words="earlier words"):
    prepared = orchestrator.prepare(db, words, now, mode="quick_lookup", origin="curiosity")
    with store.write(db):
        task = orchestrator.insert(db, prepared, now)
        if key:
            state.log_event(db, task, "decision", {"autonomy": {"key": key}}, now)
    return task


@pytest.mark.parametrize("path", ["rest", "sleep"])
def test_a_spent_allowance_closes_the_gate_of_rest_as_of_sleep(db, path):
    state.set_config(db, {"daily_autonomous": state.get_config(db).daily_autonomous | {"tasks": 1}}, T0)
    assert autonomy.admission(db, T0, path=path, offered=[OFFER])["gate"] is None
    task = curiosity(db)
    spent = autonomy.admission(db, T0, path=path, offered=[OFFER])
    assert "daily autonomous cap reached" in (spent["gate"] or "") and spent["chosen"] == []
    orchestrator.cancel(db, task, T0)
    from neuroscifi.instance import governance
    governance.forget_research(db, task, T0 + 1)
    assert autonomy.admission(db, T0 + 2, path=path, offered=[OFFER])["path"] == path


@pytest.mark.parametrize("path", ["rest", "sleep"])
def test_only_what_was_offered_is_answered_with_and_in_its_own_words(db, path):
    kid = item(db, KNOWN)
    assert [c["knowledge_id"] for c in autonomy.admission(db, T0, path=path)["chosen"]] == [kid]
    (chosen,) = autonomy.admission(db, T0, path=path, offered=[OFFER])["chosen"]
    assert (chosen["kind"], chosen["key"], chosen["objective"]) == ("capability", KEY, WORDS)


def test_without_the_owners_recorded_enablement_nothing_is_admitted(db):
    autonomy.disable(db, T0)
    out = autonomy.admission(db, T0, path="rest", offered=[OFFER])
    assert out["gate"] and out["chosen"] == []


def test_what_was_looked_for_lately_waits(db):
    curiosity(db, key=KEY)
    out = autonomy.admission(db, T0 + 60, path="rest", offered=[OFFER])
    assert out["chosen"] == [] and "within the last" in next(r for r in out["refused"] if r["key"] == KEY)["reason"]


def test_what_a_look_outside_found_is_not_pursued_by_curiosity(db):
    task = curiosity(db, key=KEY, words=WORDS)
    lineage = autonomy._lineage(db)
    with store.write(db):
        db.execute("INSERT INTO web_claims(id, task_id, text, key, kind, polarity, source_url, domain, retrieved_at, "
                   "created_at) VALUES(?, ?, 'The csv column manual lists edge cases.', 'csv column', 'finding', 1, "
                   "'https://example.org/p', 'example.org', ?, ?)", ("b" * 24, task, T0, T0))
    lineage = autonomy._lineage(db)
    assert lineage("csv column")[0] > autonomy.MAX_DERIVATION_DEPTH and lineage(KEY)[0] == 0
