"""rest/timing.py in admission: forecasts written before their outcome and answered once, the person's own timing used
only once it proved right, the time a step is given, and what a forget and a restore leave. Every history is made up
(restkit.lived)."""
from contextlib import closing
from datetime import UTC, timedelta, timezone
import sqlite3

import pytest

from neuroscifi.growth import forecasts, process
from neuroscifi.instance import checkpoints, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.rest import admit, model, observe, period, run, timing
from restkit import NOON, lived, more
from sleep_testkit import sleep_on

FAMILY = "d" * 16
MIDNIGHT = NOON // 86400 * 86400
FIGURES = ("gap", "horizon_s", "elapsed_s", "wait_s", "base", "lower", "median_s", "utc_offset")


@pytest.fixture
def past(rest):
    """Ninety made-up days, on which the forecasts of a person's evenings came true; Rest on; Sleep in UTC."""
    sleep_on(rest.db)
    lived(rest.db, 90)
    rest.machine.now = MIDNIGHT - 7200
    return rest


def leave(rest, hour, modality, session, person="owner", **settings):
    """The person's last event is at `hour` of today, the machine is watched, and their gap is open."""
    rest.machine.now = MIDNIGHT + 3600 * hour
    if settings or not rest.db.execute("SELECT 1 FROM meta WHERE key='rest'").fetchone():
        rest.on(**settings)
    rest.tick()
    observe.mark(rest.db, person, modality, rest.machine.now, rest.machine.mono, rest.machine.boot)
    observe.open_gap(rest.db, person, rest.machine.now, modality, session,
                     scripted=settings.get("scripted", False))


def made(db, person="owner", **kw):
    return forecasts.forecasts(db, kind="availability", subject=person, **kw)


def standing(rest, person="owner", tz=UTC):
    return timing.person(rest.db, person, rest.machine.now, tz)


# ---- the entry -------------------------------------------------------------------------------------------------------

def test_a_proved_evening_opens_a_period_at_the_minimum_and_counts_on_an_hour(past):
    assert standing(past).failing is None
    leave(past, 19, "typed", "long")
    past.rested(14, work=more)
    assert past.period is None
    past.rested(2, work=more)
    held = past.period
    assert (held["entry"], held["gap_seconds"], held["horizon_seconds"]) == ("personal", 900, 3600 - 60)
    said = forecasts.get(past.db, held["forecast_id"])
    assert (said["kind"], said["subject"], said["state"]) == ("availability", "rest_time", "open")
    assert model.SURE <= said["probability"] < 1 and said["due_at"] == said["committed_at"] + 3600
    past.rested(60, work=more)
    assert forecasts.get(past.db, held["forecast_id"])["outcome"] == "hit" and past.period["id"] == held["id"]


def test_the_next_check_is_when_the_persons_own_wait_ends(past):
    leave(past, 19, "typed", "long")
    past.rested(11)
    observe.put_watch(past.db, next_mono=0.0)
    past.rested(1)
    assert past.watch["next_mono"] == past.machine.mono + 180


def test_the_same_gap_after_a_brief_spoken_morning_waits_longer(past):
    """Those mornings ended after 22 minutes, 4 buckets: up to bin 4 the person may be about to return; after bin 5 only
    evenings are left, and the wait ends."""
    leave(past, 7, "voice", "brief")
    past.rested(24, work=more)
    assert past.period is None
    past.rested(2, work=more)
    assert past.period["entry"] == "personal" and past.period["gap_seconds"] == 25 * 60
    assert past.period["horizon_seconds"] == 35 * 60 - 60               # Sleep's window opens at 08:00


def test_without_a_proof_the_wait_is_the_fallback_and_the_reason_is_kept(rest):
    sleep_on(rest.db)
    leave(rest, 19, "typed", "long")
    rest.rested(29, work=more)
    assert rest.period is None and made(rest.db) == []
    rest.rested(2, work=more)
    held = rest.period
    assert (held["entry"], held["gap_seconds"], held["horizon_seconds"]) == ("fallback", 1800, 1740)
    said = forecasts.get(rest.db, held["forecast_id"])
    assert (said["kind"], said["probability"], said["inputs"]["why"]) == ("abstain", None, "thin_history")


@pytest.mark.parametrize("word", model.CHECKS)
def test_any_check_that_fails_keeps_the_fallback(past, monkeypatch, word):
    monkeypatch.setattr(model, "failing", lambda *a: word)
    leave(past, 19, "typed", "long")
    past.rested(29, work=more)
    assert past.period is None
    past.rested(2, work=more)
    assert past.period["entry"] == "fallback" and past.period["gap_seconds"] == 1800


def test_a_person_whose_evenings_changed_is_back_at_the_fallback(past):
    """The habit broke: for eight days the evenings ended after 32 minutes, so nothing said for 30 minutes came true."""
    later = NOON + 8 * 86400
    lived(past.db, 8, until=later, evening=32)
    past.machine.now = later
    known = standing(past)
    assert known.failing == "drift"
    assert max(s.weight for s in known.history if s.start * 300 < NOON - 86400) <= 0.25


@pytest.mark.parametrize("settings, entry", [({"mode": "fixed"}, "fixed"), ({"scripted": True}, "fallback")])
def test_a_fixed_delay_and_a_scripted_profile_ask_no_history(past, settings, entry):
    leave(past, 19, "typed", "long", **settings)
    before = len(made(past.db))
    past.rested(31, work=more)
    assert past.period["entry"] == entry and past.period["gap_seconds"] == 1800
    why = forecasts.get(past.db, past.period["forecast_id"])["inputs"]["why"]
    assert len(made(past.db)) == before and why == ("fixed" if entry == "fixed" else "scripted")


def test_scripted_gaps_never_prove_anything(rest):
    sleep_on(rest.db)
    lived(rest.db, 90, scripted=True)
    assert len(observe.gaps(rest.db)) == 180 and made(rest.db) == []
    assert standing(rest).failing == "thin_history" and standing(rest).history == []


def test_another_person_who_was_here_lately_must_be_known_too(past):
    leave(past, 19, "typed", "long")
    observe.mark(past.db, FAMILY, "pocket", past.machine.now - 86400, past.machine.mono, past.machine.boot)
    past.rested(29, work=more)
    assert past.period is None
    past.rested(2, work=more)
    assert past.period["entry"] == "fallback"


def test_two_people_who_must_both_be_away_multiply(past):
    lived(past.db, 90, person=FAMILY)
    leave(past, 19, "typed", "long")
    observe.mark(past.db, FAMILY, "typed", past.machine.now, past.machine.mono, past.machine.boot)
    observe.open_gap(past.db, FAMILY, past.machine.now, "typed", "long")
    cfg = run.config.load(past.db).config
    past.machine.awake(900)
    early = timing.plan(past.db, cfg, past.machine(), 900.0, UTC)
    past.machine.awake(600)
    both = timing.plan(past.db, cfg, past.machine(), 1500.0, UTC)
    observe.forget_person(past.db, FAMILY)
    one = timing.plan(past.db, cfg, past.machine(), 1500.0, UTC)
    assert early.entry == both.entry == one.entry == "personal"
    assert early.wait == 1500.0 and early.probability is None           # each alone would do at 900, both do not
    assert both.probability == pytest.approx(one.probability ** 2) and both.probability >= model.SURE


def test_a_change_of_the_utc_offset_starts_anew(past):
    assert standing(past).failing is None
    moved = standing(past, tz=timezone(timedelta(hours=2)))
    assert moved.failing == "thin_history" and moved.scored == [] and len(moved.history) <= 1


def test_survival_that_was_overstated_is_scaled_down_in_the_plan(past, monkeypatch):
    leave(past, 19, "typed", "long")
    past.machine.awake(900)
    monkeypatch.setattr(model, "scale", lambda scored, horizon: 0.9)
    said = timing.plan(past.db, run.config.load(past.db).config, past.machine(), 900.0, UTC)
    assert (said.entry, said.wait, said.horizon, said.probability) == ("personal", 4 * 1800.0, 900.0, None)


# ---- what a step is given --------------------------------------------------------------------------------------------

def test_a_step_that_does_not_fit_is_not_started(rest):
    rest.on()
    rest.tick()
    asked = []

    def work(db, period_id, stop):
        asked.append((stop(), stop(1740.0), stop(1741.0), stop.left()))
        rest.task()
        asked.append((stop(), stop(1.0), stop.left()))
        return True
    rest.rested(31, work=work)
    assert asked[0] == (False, False, True, 1740.0)         # half an hour, a minute kept for the checkpoint
    assert asked[1] == (True, True, 0.0)


def test_with_no_likely_horizon_a_period_counts_on_the_minimum_only(past, monkeypatch):
    monkeypatch.setattr(model, "proven", lambda *a: False)
    monkeypatch.setattr(model, "failing", lambda *a: None)
    leave(past, 19, "typed", "long")
    past.rested(16, work=more)
    held = past.period
    assert (held["entry"], held["horizon_seconds"]) == ("personal", 15 * 60 - 60)
    said = forecasts.get(past.db, held["forecast_id"])
    assert (said["kind"], said["inputs"]["why"]) == ("abstain", "no_horizon")


def test_when_the_proof_fails_during_a_period_the_minimum_is_left(past, monkeypatch):
    leave(past, 19, "typed", "long")
    past.rested(16, work=more)
    held = past.period
    assert admit.admit(past.db, past.path, past.machine(), need=held["id"]).horizon == 3540
    monkeypatch.setattr(model, "failing", lambda *a: "drift")
    assert admit.admit(past.db, past.path, past.machine(), need=held["id"]).horizon == 840


# ---- forecasts -------------------------------------------------------------------------------------------------------

def test_a_gap_is_forecast_once_before_its_outcome_and_answered_once(past):
    leave(past, 19.02, "typed", "long")                     # (72 seconds past the bucket)
    before = {f["id"] for f in made(past.db)}
    past.rested(14)
    assert {f["id"] for f in made(past.db)} == before
    past.rested(3)
    new = [f for f in made(past.db) if f["id"] not in before]
    assert [(f["inputs"]["horizon_s"], f["choice"]) for f in new] == \
        [(300, ""), (900, ""), (1800, ""), (3600, ""), (900, "shadow")]
    for f in new:
        assert set(f["inputs"]) == set(FIGURES) and (f["check_word"], f["version"]) == ("gap_lasted", model.VERSION)
        assert f["committed_at"] % 300 == 0 and f["committed_at"] <= past.machine.now and f["state"] == "open"
        assert f["due_at"] == f["committed_at"] + 300 + f["inputs"]["wait_s"] + f["inputs"]["horizon_s"]
    past.rested(23)                                         # the gap is at 40 minutes: 5, 15 and the entry are over
    said = [forecasts.get(past.db, f["id"]) for f in new]
    assert [f["outcome"] for f in said] == ["hit", "hit", "", "", "hit"]
    past.task()                                             # back at 40 minutes: 30 more did not come
    past.rested(1)
    said = [forecasts.get(past.db, f["id"]) for f in new]
    assert [f["outcome"] for f in said] == ["hit", "hit", "miss", "miss", "hit"]
    assert all(f["resolved_at"] % 300 == 0 and f["resolved_at"] >= f["committed_at"] for f in said)
    with pytest.raises(Conflict):
        forecasts.resolve(past.db, new[0]["id"], "miss", past.machine.now)
    past.rested(10)
    assert len(made(past.db)) == len(before) + 5


@pytest.mark.parametrize("broken", ["suspend", "reboot", "silence", "off"])
def test_a_broken_watch_is_no_return(past, broken):
    leave(past, 19, "typed", "long")
    past.rested(28)
    if broken == "suspend":
        past.machine.suspended(7200)
    elif broken == "reboot":
        past.machine.rebooted()
    elif broken == "silence":
        past.machine.awake(7200)
    else:
        past.on(enabled=False)
        past.machine.awake(60)
        past.on()
    past.tick()
    last = made(past.db)[-5:]
    assert [f["outcome"] for f in last] == ["hit", "unknown", "unknown", "unknown", "unknown"]
    assert made(past.db, state="open") == []
    assert len(standing(past).scored) == len([f for f in made(past.db) if f["outcome"] in ("hit", "miss")])


def test_an_entry_the_person_came_back_before_is_no_entry(past):
    """On the made-up mornings the model would have entered after 25 minutes; the person was back after 22."""
    mornings = [f for f in made(past.db) if f["choice"] == "shadow" and f["committed_at"] % 86400 < 12 * 3600]
    assert mornings and {f["outcome"] for f in mornings} <= {"expired"}


def test_growth_settles_no_availability_that_can_still_be_answered(past):
    leave(past, 19, "typed", "long")
    past.rested(16)
    process.settle(past.db, past.machine.now + 7200)
    assert len(made(past.db, state="open")) == 5


def test_the_forecast_of_a_period_the_person_ends_is_a_miss(past):
    leave(past, 19, "typed", "long")
    past.rested(16, work=more)
    held = past.period
    past.task()
    past.machine.awake(5)
    past.tick(work=more)
    assert past.closed == ["user_returned"]
    assert forecasts.get(past.db, held["forecast_id"])["outcome"] == "miss"


def test_a_return_first_seen_after_the_period_was_to_last_is_no_hit(past):
    leave(past, 19, "typed", "long")
    past.rested(74, work=more)
    held = past.period
    past.machine.awake(50)
    past.task()                                             # ten seconds before the hour was over
    past.machine.awake(20)
    past.tick(work=more)
    assert past.closed == ["user_returned"]
    assert forecasts.get(past.db, held["forecast_id"])["outcome"] == "unknown"


def test_the_report_counts_each_horizon_and_says_why(past):
    cfg = run.config.RestConfig(enabled=True)
    [owner] = timing.report(past.db, cfg, past.machine.now, UTC)
    assert (owner["person"], owner["status"], owner["reason"], owner["returns"]) == ("owner", "personal", "", 180)
    assert set(owner["reliability"]) == {5, 15, 30, 60}
    assert owner["reliability"][60]["answered"] == owner["reliability"][60]["came_true"] >= model.MIN_RESOLVED
    observe.open_gap(past.db, FAMILY, NOON, "pocket", "brief")
    assert [(r["person"], r["reason"]) for r in timing.report(past.db, cfg, NOON, UTC)] == \
        [(FAMILY, "thin_history"), ("owner", "")]


# ---- what goes -------------------------------------------------------------------------------------------------------

def test_a_forgotten_person_takes_their_forecasts_and_leaves_the_others(past):
    lived(past.db, 40, person=FAMILY)
    leave(past, 19, "typed", "long")
    past.rested(16)
    assert made(past.db, state="open") and made(past.db, FAMILY)
    observe.forget_person(past.db, "owner")
    assert made(past.db) == [] and observe.gaps(past.db, "owner") == []
    assert made(past.db, FAMILY) and standing(past).failing == "thin_history"


def test_a_restore_brings_back_no_forgotten_timing(past, tmp_path):
    lived(past.db, 40, person=FAMILY)
    leave(past, 19, "typed", "long")
    past.rested(16)
    kept = checkpoints.create(past.db, past.path, tmp_path / "cp", past.machine.now)
    with store.write(past.db):
        observe.forget_person(past.db, FAMILY)
    checkpoints.restore(past.db, kept["id"], tmp_path / "copy.sqlite", past.machine.now + 60)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        assert made(copy, FAMILY) == [] and observe.gaps(copy, FAMILY) == []
        assert made(copy) and len(observe.gaps(copy, "owner")) == 181
        past.machine.awake(60)
        run.tick(copy, str(tmp_path / "copy.sqlite"), holder="h:3:3:worker", clock=lambda: past.machine.now)
        assert made(copy, state="open") == [] and period.current(copy) is None


def test_forecasts_go_with_the_gaps_they_were_made_from(past):
    first = made(past.db)[0]["committed_at"]
    observe.prune(past.db, first + 181 * 86400)
    left = observe.gaps(past.db, "owner")
    assert left and min(f["committed_at"] for f in made(past.db)) >= left[0]["start_bucket"] * 300


def test_a_forecast_holds_figures_only(past):
    with pytest.raises(sqlite3.IntegrityError):
        forecasts.commit(past.db, kind="availability", subject="owner", probability=0.5, version=model.VERSION,
                         check_word="gap_lasted", now=NOON, expires_at=NOON, inputs={"why": "Away for lunch"})


def test_with_rest_off_nothing_is_forecast(rest):
    sleep_on(rest.db)
    rest.on(enabled=False)
    rest.finish(rest.task())
    rest.rested(120, work=more)
    assert set(rest.rows().values()) == {0}
    assert timing.report(rest.db, run.config.RestConfig(), rest.machine.now, UTC) == []
