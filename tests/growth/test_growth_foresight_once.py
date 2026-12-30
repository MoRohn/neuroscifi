"""growth/process.py, what is expected: committed before it can be known, answered once, and what was not observed kept
apart from what failed."""
import pytest

import growthkit as kit
import processkit as pk
from growthkit import DAY, OWNER, T0
from neuroscifi.growth import forecasts, process, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance.errors import Conflict, NotFound


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    for n in (1, 2):
        kit.task(db, n)
    kit.skill(db, 1, source=1, state="proposed", reason="induced")
    pk.grant(db)
    yield db
    db.close()


@pytest.fixture
def step(db):
    return process.queue_next(db, pk.notice(db, 1).id, T0)


def choose(db, step, now=T0, **kw):
    return process.foresee_step(db, step, now, choice="plan", **pk.FORECAST | kw)


def outcome(db, fid):
    return forecasts.get(db, fid)["outcome"]


def test_a_plan_commits_the_forecast_of_the_step_it_chose_before_that_step_can_be_taken(db, step):
    pk.finish(db, step, process.Result(plan=pk.plan()))
    build = process.queue_next(db, queue.get(db, step)["opportunity_id"], T0 + 10)
    [held] = forecasts.forecasts(db)
    assert (held["subject"], held["kind"], held["choice"], held["state"], held["probability"]) == \
        (build, "step_choice", "induce", "open", 0.6)
    assert held["alternatives"] == pk.plan().alternatives and held["committed_at"] <= T0 + 10
    assert queue.get(db, build)["tries"] == 0


def test_a_step_is_forecast_once_and_never_after_it_was_begun(db, step):
    fid = choose(db, step)
    assert choose(db, step, T0 + 5, probability=0.9) == fid and forecasts.get(db, fid)["probability"] == 0.6
    pk.finish(db, step, process.Result(plan=pk.plan()))
    build = process.queue_next(db, queue.get(db, step)["opportunity_id"], T0 + 10)
    [first] = forecasts.forecasts(db, state="open")
    forecasts.resolve(db, first["id"], "unknown", T0 + 11)
    assert pk.lease(db, build)
    with pytest.raises(Conflict):                               # leased: its outcome may exist
        choose(db, build, T0 + 12)
    queue.intend(db, build, OWNER, {"attempt": 1})
    queue.release(db, build, OWNER)
    with pytest.raises(Conflict):                               # begun, and given back
        choose(db, build, T0 + 12)
    with pytest.raises(NotFound):
        choose(db, "gs_" + "f" * 32)


@pytest.mark.parametrize("result, expected", [(process.Result(plan=pk.plan()), "hit"),
                                              (process.Result(state="failed", why="no_plan"), "failed")])
def test_the_end_of_a_step_answers_its_forecast_once(db, step, result, expected):
    fid = choose(db, step)
    pk.finish(db, step, result)
    assert outcome(db, fid) == expected
    process.settle(db, T0 + 9 * DAY)
    assert outcome(db, fid) == expected


@pytest.mark.parametrize("settled_first", [True, False])
def test_a_step_that_ends_after_its_window_is_a_miss_whoever_says_so_first(db, step, settled_first):
    fid = choose(db, step, expires_at=T0 + 60)
    assert pk.lease(db, step)
    queue.intend(db, step, OWNER, {"attempt": 1})
    if settled_first:
        assert process.settle(db, T0 + 60) == {"miss": 1}
    process.complete(db, step, OWNER, T0 + 60, process.Result(plan=pk.plan()))
    assert outcome(db, fid) == "miss"


def test_a_choice_that_never_ran_expires_and_a_window_no_one_watched_is_unknown(db, step):
    never = choose(db, step)
    watched, unseen = (process.foresee_need(db, c * 16, T0, **pk.FORECAST) for c in "de")
    quiet = forecasts.commit(db, kind="abstain", subject="need", inputs={}, version="need_v1", now=T0,
                             check_word="request_matched", expires_at=T0 + DAY)
    later = process.foresee_need(db, "f" * 16, T0, **pk.FORECAST | {"expires_at": T0 + 2 * DAY})
    assert process.settle(db, T0 + DAY - 1) == {}
    assert process.settle(db, T0 + DAY, observed=lambda f: f["id"] == watched) == \
        {"expired": 2, "miss": 1, "unknown": 1}
    assert [outcome(db, f) for f in (never, watched, unseen, quiet, later)] == ["expired", "miss", "unknown", "expired", ""]
    assert process.settle(db, T0 + DAY) == {}
    assert "failed" not in {f["outcome"] for f in forecasts.forecasts(db)}


def test_a_need_is_forecast_once_per_window_and_project(db):
    first = process.foresee_need(db, kit.EFFECT, T0, **pk.FORECAST)
    assert process.foresee_need(db, kit.EFFECT, T0 + 5, **pk.FORECAST | {"probability": 0.1}) == first
    mine = process.foresee_need(db, kit.EFFECT, T0, project="Harbour House", **pk.FORECAST)
    assert mine != first and process.foresee_need(db, kit.EFFECT, T0, project="Harbour House", **pk.FORECAST) == mine
    later = pk.FORECAST | {"expires_at": T0 + 3 * DAY}
    assert process.foresee_need(db, kit.EFFECT, T0 + DAY, **later) not in (first, mine)      # the window closed


def test_a_request_answers_only_the_forecasts_written_before_it_while_their_window_is_open(db):
    before = process.foresee_need(db, kit.EFFECT, T0, **pk.FORECAST)
    of_project = process.foresee_need(db, kit.EFFECT, T0, project="Harbour House", **pk.FORECAST)
    other = process.foresee_need(db, "d" * 16, T0, **pk.FORECAST)
    assert process.request_seen(db, kit.EFFECT, T0, ready=True) == []                 # not before the request
    assert process.request_seen(db, kit.EFFECT, T0 + DAY, ready=True) == []           # the window has closed
    assert process.request_seen(db, kit.EFFECT, T0 + 5, ready=False) == [before]
    assert process.request_seen(db, kit.EFFECT, T0 + 6, ready=True) == []             # answered once
    held = forecasts.get(db, before)
    assert (held["outcome"], held["ready"], held["resolved_at"]) == ("hit", 0, T0 + 5)
    assert process.request_seen(db, kit.EFFECT, T0 + 7, ready=True, project="Harbour House") == [of_project]
    assert outcome(db, other) == ""


@pytest.mark.parametrize("answer, retention, state", [("hit", "held", "retained"), ("failed", "lost", "lapsed"),
                                                      ("unknown", "", "active"), ("miss", "", "active"),
                                                      (None, "", "active")])
def test_retention_is_what_the_delayed_check_found_and_an_unknown_decides_nothing(db, answer, retention, state):
    oid = pk.notice(db, 1).id
    pk.to(db, oid, "active")
    fid = kit.forecast(db, kind="hypothesis", check_word="delayed_success", opportunity_id=oid, now=T0 + 11)
    if answer:
        forecasts.resolve(db, fid, answer, T0 + 20)
    assert process.answer_retention(db, oid, T0 + 21) == retention
    held = growth.get(db, oid)
    assert (held["state"], held["retention"]) == (state, retention)
    assert process.answer_retention(db, oid, T0 + 22) == ""      # once
