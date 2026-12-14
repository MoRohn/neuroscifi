"""Shadow evaluation of a version before the owner adopts it (foresight/learn.py shadow_report; PREDICTIVE lane learn,
item 3): only the resolved decisions that did not build the version count (later ones, and those a pass left beyond
its budget); what it would have chosen against what was chosen, with abstentions; the Brier score of its forecasts of
what followed; how the choices actually made ended; internal and missing outcomes apart; and a version nothing has
checked shows no figure at all."""
import pytest

from neuroscifi.foresight import config, learn, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import NotFound

import synthetic
from synthetic import T0

STALE = cues("stale")
SCOPE = synthetic.scope("records")
ALLOWED = ("fresh_read", "retry", "ask", "finish")
CHEAP = synthetic.Situation(STALE, "fresh_read", effects={"target_changed": 1.0}, allowed=ALLOWED,
                            context={"existing": "retry"})
COSTLY = synthetic.Situation(STALE, "retry", p_unresolved=1.0, retries=3, seconds=300,
                             effects={"goal_unresolved": 1.0}, allowed=ALLOWED)


@pytest.fixture
def db(tmp_path):
    db = instance_store.create(tmp_path / "i.sqlite", T0)
    config.set_mode(db, "shadow")
    try:
        yield db
    finally:
        db.close()


def _built(db, now=T0 + 3000):
    synthetic.write(db, synthetic.stream(0, 16, [CHEAP, COSTLY], scope=SCOPE))
    return learn.consolidation_pass(db, now)["version"]


def test_a_version_nothing_has_checked_shows_no_figure(db):
    version = _built(db)
    report = learn.shadow_report(db, version)
    assert report["out_of_sample"] == 0 and report["warnings"] == ["no_out_of_sample"]
    assert (report["agreement"], report["brier"], report["same"], report["changed"]) == (None, None, 0, 0)
    with pytest.raises(NotFound):
        learn.shadow_report(db, store.new_id("version"))


def test_later_decisions_are_replayed_compared_and_scored(db):
    version = _built(db)
    later = T0 + 4000
    synthetic.write(db, synthetic.stream(1, 6, [COSTLY], scope=SCOPE, start=later)
                    + synthetic.stream(2, 4, [CHEAP], scope=SCOPE, start=later + 600))
    report = learn.shadow_report(db, version)
    assert (report["out_of_sample"], report["replayed"], report["other_points"]) == (10, 10, 0)
    # the version's critic: a fresh read costs nothing, a retry the most, both supported -> it would read first
    assert (report["same"], report["changed"], report["abstained"]) == (4, 6, 0)
    assert report["agreement"] == pytest.approx(0.4)
    assert report["ended"]["changed"] == {"supported": 0, "contradicted": 6, "unknown": 0, "cost": 1.0}
    assert report["ended"]["same"] == {"supported": 4, "contradicted": 0, "unknown": 0, "cost": 0.0}
    assert report["forecasts"] == 30 and report["no_forecast"] == 0
    assert 0 < report["brier"] < 0.05                     # its forecasts of the three effects held on later records
    assert report["warnings"] == ["sparse"]               # 10 decisions: fewer than learn.SPARSE


def test_an_unfamiliar_situation_abstains_and_gives_no_forecast(db):
    version = _built(db)
    synthetic.write(db, synthetic.stream(3, 3, [synthetic.Situation(cues("common_origin"), "retry",
                                                                    allowed=ALLOWED)], scope=SCOPE, start=T0 + 5000))
    report = learn.shadow_report(db, version)
    assert (report["out_of_sample"], report["abstained"], report["same"], report["changed"]) == (3, 3, 0, 0)
    assert report["agreement"] is None and report["brier"] is None and report["no_forecast"] == 9
    assert "few_forecasts" in report["warnings"]


def test_records_left_beyond_a_pass_budget_are_out_of_sample_and_internal_or_missing_are_apart(db):
    synthetic.write(db, synthetic.stream(4, 30, [CHEAP, COSTLY], scope=SCOPE))
    version = learn.consolidation_pass(db, T0 + 3000, budget=20)["version"]
    synthetic.write(db, [synthetic.record(scope=SCOPE, cues=STALE, chosen="fresh_read", at=T0 + 4000 + i,
                                          allowed=ALLOWED, source=source)
                         for i, source in enumerate(("replay", "self_generated", "missing"))])
    report = learn.shadow_report(db, version)
    assert (report["out_of_sample"], report["internal"], report["missing"]) == (10, 2, 1)
    # a later version built from those ten: they are no longer out of its sample, its own later ones are
    newer = learn.consolidation_pass(db, T0 + 5000)["version"]
    assert learn.shadow_report(db, newer)["out_of_sample"] == 0
    assert learn.lineage(db, newer) == (newer, version)


def test_research_decisions_are_scored_but_not_replayed(db):
    version = _built(db)
    synthetic.write(db, [synthetic.record(scope=SCOPE, cues=STALE, chosen="fresh_read", at=T0 + 6000,
                                          domain="research", point="reading_order", allowed=ALLOWED,
                                          observed=("target_changed",))])
    report = learn.shadow_report(db, version)
    assert (report["out_of_sample"], report["replayed"], report["other_points"]) == (1, 0, 1)
    assert report["forecasts"] == 3 and "nothing_replayable" in report["warnings"]
