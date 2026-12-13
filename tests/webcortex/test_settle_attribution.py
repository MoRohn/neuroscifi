"""V1 K12 (brief 3.5, spec 5.5): when a prediction fails, exactly one cause class from recorded facts: source absent at
the time -> retrieval; source present, claim misread -> interpretation; plan lacked the step -> planning; step failed
-> execution; read-back absent or same-channel -> verification; source dated after the decision -> change in the world;
otherwise undetermined. It is stored with the prediction and shown by `nsf explain --prediction ID`. The expected
classes below follow from the dates the fixtures give each source relative to the decision (the prediction's
creation), not from the code."""
import json

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import governance
from neuroscifi.webcortex import predictions, settle
from test_consolidate import DAY, T0, claim, cluster, consolidated, open_db, reworded, task_with, two_sources

NEW = "NumPy 2.4.0 is the latest release of the NumPy library."
HOSTS = ("c.example", "d.example")


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def held(db):
    """An item verified at T0 from two independent sources published before; its prediction is made at T0 (the
    decision)."""
    _, first = consolidated(db, [two_sources(published=T0 - 5 * DAY)])
    kid = first["provisional"][0]
    return kid, predictions.record(db, kid, "still holds at next refresh", T0 + DAY, T0)


def new_sources(published, retrieved):
    return [cluster([claim(f"http://{h}/numpy", reworded(NEW, n), published=published, retrieved=retrieved)
                     for n, h in enumerate(HOSTS)])]


def failed_by(db, pred, published, retrieved=T0 + 2 * DAY):
    tid, second = consolidated(db, new_sources(published, retrieved), T0 + 2 * DAY)
    out = predictions.check(db, pred["id"], {"consolidation": second, "task_id": tid}, T0 + 2 * DAY)
    assert out["outcome"] == "error"
    return out


def test_a_source_dated_after_the_decision_is_a_change_in_the_world(db):
    _, pred = held(db)
    out = failed_by(db, pred, published=T0 + DAY)
    assert out["detail"]["attribution"]["cause"] == "change_in_world"
    facts = out["detail"]["attribution"]["facts"]
    assert facts["decided_at"] == T0 and len(facts["sources"]) == 2
    assert all(s["dated_after"] is True and s["present"] is False for s in facts["sources"])


def test_a_source_that_existed_but_was_not_held_is_retrieval(db):
    _, pred = held(db)
    assert failed_by(db, pred, published=T0 - 3 * DAY)["detail"]["attribution"]["cause"] == "retrieval"


def test_a_source_held_at_the_decision_and_read_otherwise_is_interpretation(db):
    _, pred = held(db)
    task_with(db, new_sources(T0 - 3 * DAY, T0 - 3600), T0 - 3600,
              objective="Which NumPy release is the newest?")     # the same pages were already read before T0
    assert failed_by(db, pred, published=T0 - 3 * DAY)["detail"]["attribution"]["cause"] == "interpretation"


def test_a_contradiction_without_a_held_claim_and_an_independent_read_back_is_undetermined(db):
    kid, pred = held(db)
    out = predictions.check(db, pred["id"], {"consolidation": {"contested": [
        {"knowledge_id": kid, "reason": "different versions: 2.3.5 vs 2.4.0"}]}}, T0 + 2 * DAY)
    assert out["outcome"] == "error"
    assert out["detail"]["attribution"]["cause"] == "undetermined"
    assert out["detail"]["attribution"]["facts"]["sources"] == []
    assert out["detail"]["attribution"]["facts"]["readback"] == "independent"     # two origin groups verified it


def test_an_unrelated_source_changes_no_attribution(db):
    """Control: a page about another subject, read before the decision, leaves the class and the facts as they are."""
    _, pred = held(db)
    task_with(db, [cluster([claim("http://e.example/bridge", "The Kestrel bridge is 412 metres long.",
                                  key="kestrel bridge length", published=T0 - 9 * DAY, retrieved=T0 - 3600)])],
              T0 - 3600, objective="How long is the Kestrel bridge?")
    out = failed_by(db, pred, published=T0 + DAY)
    assert out["detail"]["attribution"]["cause"] == "change_in_world"
    assert {s["claim_id"] for s in out["detail"]["attribution"]["facts"]["sources"]} == \
        {c.id for c in new_sources(T0 + DAY, T0 + 2 * DAY)[0].claims}


def test_a_failed_hypothesis_prediction_is_attributed_from_the_settling_sources(db):
    """The hypothesis path (evolution.observe): an undated 'latest' statement is held as a hypothesis at T0; pages
    published after it and verified later state another version."""
    _, first = consolidated(db, [two_sources(published=None, text="Zlib 1.3.1 is the latest release of the zlib "
                                             "library.", hosts=("e.example", "f.example"), key="zlib latest version")],
                            T0, objective="What is the latest zlib release?")
    hid = first["held"][0]["hypothesis_id"]
    pid = db.execute("SELECT id FROM web_predictions WHERE hypothesis_id=?", (hid,)).fetchone()[0]
    later = cluster([claim(f"http://{h}/zlib", reworded("Zlib 1.3.2 is the latest release of the zlib library.", n),
                           key="zlib latest version", published=T0 + DAY, retrieved=T0 + 2 * DAY)
                     for n, h in enumerate(("g.example", "h.example"))])
    _, second = consolidated(db, [later], T0 + 2 * DAY, objective="What is the latest zlib release?")
    assert [s["outcome"] for s in second["predictions_settled"] if s["prediction_id"] == pid] == ["error"]
    detail = predictions._row(db, pid)["detail"]
    assert detail["attribution"]["cause"] == "change_in_world"


def test_forgetting_the_settling_task_takes_the_attribution_with_its_observation(db):
    _, pred = held(db)
    tid, second = consolidated(db, new_sources(T0 + DAY, T0 + 2 * DAY), T0 + 2 * DAY)
    predictions.check(db, pred["id"], {"consolidation": second, "task_id": tid}, T0 + 2 * DAY)
    governance.forget_research(db, tid, T0 + 3 * DAY)
    detail = predictions._row(db, pred["id"])["detail"]
    assert "attribution" not in detail and detail["observation"] == {"forgotten": True}


def test_a_confirmed_prediction_carries_no_attribution(db):
    kid, pred = held(db)
    out = predictions.check(db, pred["id"], {"consolidation": {"unchanged": [kid]}}, T0 + 2 * DAY)
    assert out["outcome"] == "confirmed" and "attribution" not in out["detail"]


@pytest.mark.parametrize("facts, cause", [
    ({"sources": [{"present": True, "dated_after": False}, {"present": False, "dated_after": True}]},
     "interpretation"),
    ({"sources": [{"present": False, "dated_after": False}, {"present": False, "dated_after": True}]}, "retrieval"),
    ({"sources": [{"present": False, "dated_after": True}], "readback": "same_channel"}, "change_in_world"),
    ({"sources": [{"present": False, "dated_after": None}], "readback": "same_channel"}, "verification"),
    ({"plan_lacked_step": True, "step_failed": True, "readback": "none"}, "planning"),
    ({"plan_lacked_step": False, "step_failed": True, "readback": "none"}, "execution"),
    ({"step_failed": False, "readback": "none"}, "verification"),
    ({"readback": "same_channel"}, "verification"),
    ({"readback": "independent"}, "undetermined"),
    ({}, "undetermined"),
])
def test_the_rule_gives_exactly_one_class_in_its_order(facts, cause):
    assert settle.attribute(facts) == cause and cause in settle.CAUSES


def test_nsf_explain_shows_the_stored_attribution(db, tmp_path, capsys):
    _, pred = held(db)
    failed_by(db, pred, published=T0 - 3 * DAY)
    assert main(["explain", "--prediction", str(pred["id"]), "--db", str(tmp_path / "individual.sqlite")]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["prediction_id"] == pred["id"] and shown["outcome"] == "error"
    assert shown["attribution"]["cause"] == "retrieval" and shown["sentence"].startswith("Cause: retrieval")
