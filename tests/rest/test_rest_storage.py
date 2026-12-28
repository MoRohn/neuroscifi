"""rest/observe.py and rest/period.py, the storage: marks, gaps, the watch and periods, and how each goes."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import growthkit as kit  # noqa: E402
from growthkit import BOOT, DAY, FAMILY, OWNER, T0  # noqa: E402
from neuroscifi.dialogue import config as dialogue_config  # noqa: E402
from neuroscifi.instance import checkpoints, schema, store  # noqa: E402
from neuroscifi.instance.errors import Conflict, LostLease, ValidationError  # noqa: E402
from neuroscifi.rest import config, observe, period  # noqa: E402

WATCH = {"boot": BOOT, "mono": 10.0, "boottime": 11.0, "gap_mono": 5.0, "uncertain": "", "next_mono": 70.0, "backoff": 0,
         "utc_offset": -18000}
FORECAST = "gf_" + "1" * 32


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def opened(db, holder=OWNER, now=T0, **kw):
    return period.open(db, holder, **{"entry": "fixed", "gap_seconds": 1800, "horizon_seconds": 600,
                                      "forecast_id": FORECAST, "now": now, "mono": 10.0, "boot": BOOT} | kw)


def seen(db):
    for person in ("owner", FAMILY):
        observe.mark(db, person, "typed", T0, 5.0, BOOT)
        observe.open_gap(db, person, T0, "typed", "short")
    observe.put_watch(db, **WATCH)


# ---- marks and gaps --------------------------------------------------------------------------------------------------

def test_a_mark_is_overwritten_and_keeps_no_history(db):
    observe.mark(db, "owner", "typed", T0, 5.0, BOOT)
    observe.mark(db, "owner", "voice", T0 + 1, 6.0, BOOT)
    observe.mark(db, "owner", "typed", T0 + 2, 7.0, "boot-2")
    assert [(m["modality"], m["at"], m["boot"]) for m in observe.marks(db)] == \
        [("typed", T0 + 2, "boot-2"), ("voice", T0 + 1, BOOT)]
    with pytest.raises(ValidationError):
        observe.mark(db, "owner", "telepathy", T0, 5.0, BOOT)


@pytest.mark.parametrize("ended", observe.GAP_ENDS)
def test_a_gap_is_kept_in_buckets_and_closed_once(db, ended):
    gap = observe.open_gap(db, "owner", T0 + 299, "typed", "long", scripted=True)
    with pytest.raises(Conflict):
        observe.open_gap(db, "owner", T0, "typed", "long")
    observe.open_gap(db, FAMILY, T0, "pocket", "brief")                       # another person's is its own
    assert observe.close_gaps(db, ended, T0 + 3601, person="owner") == 1
    held = observe.gaps(db, "owner")[0]
    assert (held["id"], held["start_bucket"], held["end_bucket"], held["ended"], held["scripted"], held["waited"]) == \
        (gap, T0 // 300, T0 // 300 + 12, ended, 1, 1)
    assert observe.close_gaps(db, ended, T0 + 9999, person="owner") == 0
    for change in ("ended='open', end_bucket=NULL", "end_bucket=end_bucket+1", "waited=0", "start_bucket=1",
                   "person='someone'"):
        with pytest.raises(sqlite3.IntegrityError):
            kit.write(db, f"UPDATE rest_gaps SET {change} WHERE id=?", (gap,))
    assert observe.close_gaps(db, "censored_down", T0 - 9000) == 1            # a clock set back: never before its start
    assert observe.gaps(db, FAMILY)[0]["end_bucket"] == T0 // 300


def test_an_admitted_period_ends_the_waiting_of_every_open_gap(db):
    seen(db)
    observe.close_gaps(db, "returned", T0 + 900, person=FAMILY)
    assert observe.admitted(db) == 1 and observe.admitted(db) == 0
    assert [(g["person"], g["waited"]) for g in observe.gaps(db)] == [("owner", 0), (FAMILY, 1)]


def test_the_watch_is_one_row_without_a_time_of_day(db):
    assert observe.watch(db) is None
    observe.put_watch(db, **WATCH)
    observe.put_watch(db, mono=20.0, uncertain="suspend")
    assert observe.watch(db) == WATCH | {"mono": 20.0, "uncertain": "suspend"}
    observe.put_watch(db)
    with pytest.raises(ValidationError):
        observe.put_watch(db, at=T0)
    with pytest.raises(sqlite3.IntegrityError):
        observe.put_watch(db, uncertain="tired")
    with pytest.raises(sqlite3.IntegrityError):
        kit.write(db, "INSERT INTO rest_watch(id, boot, mono, boottime, gap_mono, next_mono, utc_offset) "
                      "VALUES(2, 'b', 1, 1, 1, 1, 0)")


def test_old_and_surplus_gaps_are_pruned(db, monkeypatch):
    monkeypatch.setattr(observe, "KEEP_ROWS", 3)
    for n in range(5):
        observe.open_gap(db, "owner", T0 + n * 3600, "typed", "short")
        observe.close_gaps(db, "returned", T0 + n * 3600 + 1800, person="owner")
    observe.open_gap(db, FAMILY, T0 - 300 * DAY, "pocket", "short")
    observe.close_gaps(db, "returned", T0 - 299 * DAY, person=FAMILY)
    observe.open_gap(db, FAMILY, T0 - 298 * DAY, "pocket", "short")           # open: it stays whatever its age
    assert observe.prune(db, T0 + DAY) == 3
    assert [g["start_bucket"] - T0 // 300 for g in observe.gaps(db, "owner")] == [24, 36, 48]
    assert [g["ended"] for g in observe.gaps(db, FAMILY)] == ["open"]
    assert observe.prune(db, T0 + 200 * DAY) == 3


# ---- what goes -------------------------------------------------------------------------------------------------------

def test_a_removed_family_leaves_no_timing(db):
    seen(db)
    dialogue_config.set_(db, {"talk": False}, person=FAMILY)
    with store.write(db):
        dialogue_config.forget_person(db, FAMILY)
    assert {m["person"] for m in observe.marks(db)} == {g["person"] for g in observe.gaps(db)} == {"owner"}
    seen_after = observe.watch(db)
    with store.write(db):                                                       # with no settings of its own, too
        dialogue_config.forget_person(db, "owner")
    assert observe.marks(db) == [] and observe.gaps(db) == [] and observe.watch(db) == seen_after


def test_turning_rest_or_observing_off_takes_the_last_events(db):
    seen(db)
    with store.write(db):
        config.write_row(db, config.RestConfig(enabled=True, observe=False), T0, by="owner:cli")
    assert observe.marks(db) == [] and observe.watch(db) is None and len(observe.gaps(db)) == 2


def test_a_restore_carries_the_live_files_gaps_and_no_mark(db, tmp_path):
    seen(db)
    first = opened(db)
    made = checkpoints.create(db, tmp_path / "i.sqlite", tmp_path / "cp", T0 + 100)
    period.close(db, first, OWNER, "user_returned", T0 + 200)
    second = opened(db, now=T0 + 300)
    with store.write(db):
        dialogue_config.forget_person(db, FAMILY)
    observe.close_gaps(db, "returned", T0 + 400)
    last = observe.open_gap(db, "owner", T0 + 900, "voice", "long")
    kit.write(db, "DELETE FROM rest_gaps WHERE id=?", (observe.open_gap(db, FAMILY, T0, "pocket", "brief"),))
    checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", T0 + 1000)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        assert observe.marks(copy) == [] and observe.watch(copy) is None
        assert [(g["person"], g["ended"]) for g in observe.gaps(copy)] == \
            [("owner", "returned"), ("owner", "censored_restore")]
        assert [(p["id"], p["close_reason"]) for p in period.periods(copy)] == \
            [(second, "restored"), (first, "user_returned")]
        assert period.current(copy) is None
        assert observe.open_gap(copy, "owner", T0 + 2000, "typed", "short") == last + 2   # no id is given twice
    assert period.current(db)["id"] == second


# ---- periods ---------------------------------------------------------------------------------------------------------

def test_one_period_is_open_and_its_holder_alone_writes_it(db):
    pid = opened(db)
    assert opened(db, "h:2:2:rest") is None and period.current(db)["id"] == pid
    period.renew(db, pid, OWNER, 60.0)
    period.spend(db, pid, OWNER, seconds=2.5, steps=1)
    period.spend(db, pid, OWNER, seconds=1.5, operations=7)
    period.hand_off(db, pid, OWNER, "to_sleep")
    for write in (lambda h: period.renew(db, pid, h, 1.0), lambda h: period.spend(db, pid, h, steps=1),
                  lambda h: period.hand_off(db, pid, h, "both"), lambda h: period.close(db, pid, h, "no_work", T0)):
        with pytest.raises(LostLease):
            write("h:2:2:rest")
    held = period.current(db)
    assert held["spent"] == {"seconds": 4.0, "steps": 1, "operations": 7} and held["handoff"] == "to_sleep"
    assert held["lease_mono"] == 180.0


@pytest.mark.parametrize("reason", schema.REST_CLOSE_REASONS)
def test_a_period_closes_once_for_a_fixed_reason(db, reason):
    pid = opened(db)
    period.close(db, pid, OWNER, reason, T0 - 5)                               # (a clock set back)
    held = period.periods(db)[0]
    assert (held["state"], held["close_reason"], held["closed_at"], held["holder"], held["lease_boot"]) == \
        ("closed", reason, T0, "", None)
    with pytest.raises(LostLease):
        period.close(db, pid, OWNER, "no_work", T0 + 9)
    with pytest.raises(sqlite3.IntegrityError):
        kit.write(db, "UPDATE rest_periods SET close_reason='error' WHERE id=?", (pid,))
    assert opened(db, now=T0 + 10)


def test_a_period_whose_worker_is_gone_is_closed_as_lost(db):
    opened(db, ttl=120.0)
    assert period.expire(db, T0 + 1, 130.0, BOOT) == 0
    assert period.expire(db, T0 + 1, 131.0, BOOT) == 1 and period.periods(db)[0]["close_reason"] == "lost"
    opened(db)
    assert period.expire(db, T0 + 1, 11.0, "boot-2") == 1 and period.expire(db, T0 + 1, 11.0, "boot-2") == 0


def test_a_period_takes_fixed_words_only(db):
    for bad in ({"entry": "hunch"}, {"holder": ""}):
        with pytest.raises(ValidationError):
            opened(db, **bad)
    with pytest.raises(sqlite3.IntegrityError):
        opened(db, forecast_id="seven")
    pid = opened(db)
    for bad in (lambda: period.close(db, pid, OWNER, "bored", T0), lambda: period.hand_off(db, pid, OWNER, "sideways"),
                lambda: period.spend(db, pid, OWNER, mood=1), lambda: period.spend(db, pid, OWNER, steps=-1)):
        with pytest.raises(ValidationError):
            bad()
