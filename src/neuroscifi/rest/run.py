"""The Rest tick: the one function the existing timers call (background.ACTIVITIES "rest.period"). The research worker
calls it on every turn of its loop, and `nsf sleep tick`, which `nsf start` runs every 15 minutes, after Sleep's own
pass. With no Rest settings row it reads that one missing row and returns.

One tick: `beat` (was the machine watched without a break?), then the person's last events and the gaps, then the open
period or admission (rest/admit.py). A period is held under a lease by the worker that opened it. It closes in the first
tick in which its admission no longer holds, a lease that ran out or whose worker is gone is closed `lost`, and no
period is taken over by another worker: what follows is a new admission.

The gap is measured on the monotonic clock, which stands still while the machine is suspended, and never as a difference
of wall times. `beat` is called before the early return, and on its own while a long task keeps the caller from ticking:
by the worker's heartbeat thread, and by `nsf start` where there is no worker. Two beats up to BEAT_LIMIT seconds apart
are one watch. Any break (suspend, another boot, silence, a wall clock that jumped) closes the open period and starts
the gap again, and every waiting time is reset with it, so a clock set back holds nothing.

`work(db, period_id, stop) -> bool` does a slice of a period's work and says whether some is left; it asks `stop()`
before each piece. Nothing provides one yet: a period then closes `no_work`, and the next waits longer (BACKOFF).
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime
import logging
import time
from typing import NamedTuple

from ..instance.errors import LostLease
from . import config, observe, period, signals
from .admit import ENTRY, SLACK, admit, needed

log = logging.getLogger(__name__)

BEAT_EVERY = 30.0                                   # seconds between two writes of the watch row
BEAT_LIMIT = 120.0                                  # a longer silence is a break
SESSION_GAP = 300.0                                 # events closer together than this are one session
CHECK = (5.0, 300.0)                                # the next admission check, at least and at most
BUSY_CHECK = 30.0
BACKOFF = (300.0, 3600.0)                           # after a period with nothing to do, doubling up to the second
_GAP_ENDS = {"suspend": "censored_suspend", "downtime": "censored_down", "stale": "censored_stale",
             "clock": "censored_stale"}
CLOSES = {"rest_off": "rest_off", "settings_unreadable": "rest_off", "idle_off": "rest_off",
          "sleep_open": "sleep_boundary", "sleep_due": "sleep_boundary", "sleep_stopped": "sleep_boundary",
          "quiet": "quiet", "uncertain": "lost", **dict.fromkeys(signals.WORDS, "user_returned"),
          "gap_short": "user_returned", "audio": "audio", "pressure": "pressure", "writes_paused": "writes_paused",
          "budget_spent": "budget_spent", "no_time": "no_time", "admit_error": "error"}
_WALL: dict[str, float] = {}                        # file -> wall minus boot time at this process's last beat


class Moment(NamedTuple):
    now: float                                      # wall clock
    mono: float                                     # stands still in suspend
    boottime: float                                 # runs on in suspend
    boot: str


def moment(clock=time.time) -> Moment | None:
    """The clocks, or None where the machine does not tell suspension and boots apart (macOS: not built yet)."""
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
            boot = fh.read().strip()
        return Moment(float(clock()), time.clock_gettime(time.CLOCK_MONOTONIC),
                      time.clock_gettime(time.CLOCK_BOOTTIME), boot)
    except (OSError, AttributeError):
        return None


# ---- the watch -------------------------------------------------------------------------------------------------------

def _broken(db, db_path, seen: dict, m: Moment) -> str | None:
    if seen["boot"] != m.boot:
        return "downtime"
    passed = m.mono - seen["mono"]
    if (m.boottime - seen["boottime"]) - passed > SLACK:
        return "suspend"
    if passed > BEAT_LIMIT:
        return "stale"
    before = _WALL.get(str(db_path))
    if before is not None and abs(m.now - m.boottime - before) > SLACK:
        return "clock"
    # (set back while no process was watching: an event of the record lies ahead)
    return "clock" if any(k["at"] > m.now + SLACK for k in observe.marks(db)) else None


def beat(db, db_path, m: Moment, holder: str | None = None) -> str | None:
    """The machine is being watched: keep the watch row and `holder`'s period alive, or record the break and return its
    word. It starts no watch: that is the tick's."""
    key = str(db_path)
    seen = observe.watch(db)
    word = None
    if seen is not None:
        word = _broken(db, db_path, seen, m)
        if word is not None or seen["uncertain"] or m.mono - seen["mono"] >= BEAT_EVERY:
            with observe.transaction(db):
                seen = observe.watch(db)
                word = None if seen is None else _broken(db, db_path, seen, m)
                if word is not None:
                    _restart(db, key, seen, m, word)
                elif seen is not None and m.mono > seen["mono"]:
                    observe.put_watch(db, mono=m.mono, boottime=m.boottime, uncertain="")
                    held = period.current(db)
                    if held is not None and held["holder"] == holder:
                        period.renew(db, held["id"], holder, m.mono)
    _WALL[key] = m.now - m.boottime
    return word


def _restart(db, key, seen, m, word) -> None:
    held = period.current(db)
    if held is not None:
        _end(db, held, "lost", m.now)
    # the last time the machine was surely watched, in the wall time of then (another boot: not known)
    last = 0.0
    if word == "clock":
        last = _WALL.get(key, 0.0) + seen["boottime"] if key in _WALL else 0.0
    elif word != "downtime":
        last = m.now - (m.boottime - seen["boottime"])
    observe.close_gaps(db, _GAP_ENDS[word], last)
    observe.unwatched(db, m.now)
    observe.put_watch(db, boot=m.boot, mono=m.mono, boottime=m.boottime, gap_mono=m.mono, uncertain=word,
                      next_mono=m.mono, backoff=0)
    if word == "clock":
        from ..growth import queue
        queue.on_clock_break(db, m.now)


def beat_file(db_path, holder: str | None = None, clock=time.time) -> None:
    """`beat` through a connection of its own, for a thread or process that does not tick; never raises."""
    from ..instance import store

    try:
        with closing(store.open_existing(db_path)) as db:
            cfg = config.load(db).config
            m = moment(clock) if cfg.enabled and cfg.idle else None
            if m is not None:
                beat(db, db_path, m, holder)
    except Exception as exc:  # noqa: BLE001 - logged; the watch then reads as broken, which only delays Rest
        log.warning("the watch of the rest gap was not kept (%s)", type(exc).__name__)


# ---- the person's events ---------------------------------------------------------------------------------------------

def _look(db, db_path, cfg, m: Moment) -> None:
    """Take the person's new events into the marks, the gap history and the start of the gap."""
    from ..sleep import admit as sleep_admit

    seen = observe.watch(db)
    if seen is None:                                # the watch begins here, and with it the gap
        offset = datetime.fromtimestamp(m.now, sleep_admit.boundary(db, m.now)[2]).utcoffset()
        with observe.transaction(db):
            observe.close_gaps(db, "censored_stale", 0.0)
            observe.put_watch(db, boot=m.boot, mono=m.mono, boottime=m.boottime, gap_mono=m.mono, uncertain="",
                              next_mono=m.mono, backoff=0, utc_offset=int(offset.total_seconds()))
        return
    try:
        events = signals.events(db, db_path, m.now, m.now - max(3600.0, needed(cfg)))
        running = signals.busy(db, db_path, m.now) in signals.RUNNING
    except signals.Unreadable:
        return                                      # admission meets it too, and refuses
    known = {(k["person"], k["modality"]): k["at"] for k in observe.marks(db)}
    began, new = [m.mono] if running else [], {}
    for person, modality, at in events:
        mono = max(m.mono - (m.now - at), 0.001)
        before = known.get((person, modality))
        if before is None or at > before:
            began.append(mono)
            # a person without a mark and with an older event was forgotten, or Rest was off: no mark is made of it
            if person is not None and (before is not None or m.now - at <= SESSION_GAP):
                new[person, modality] = max(new.get((person, modality), (0.0, 0.0)), (at, mono))
    for (person, modality), (at, mono) in new.items():
        observe.mark(db, person, modality, at, mono, m.boot)
    began += [k["mono"] for k in observe.marks(db) if k["boot"] == m.boot]          # (other processes mark too)
    if began and max(began) > seen["gap_mono"] + (0.0 if new or running else SLACK):
        observe.put_watch(db, gap_mono=min(max(began), m.mono), next_mono=m.mono, backoff=0)
    _history(db, cfg, m, running)


def _history(db, cfg, m: Moment, running: bool) -> None:
    waiting = {g["person"]: g for g in observe.gaps(db, ended="open")}
    if not cfg.observe:
        if waiting:
            observe.close_gaps(db, "censored_stale", 0.0)
        return
    last: dict[str, dict] = {}
    for k in observe.marks(db):                     # the latest first
        last.setdefault(k["person"], k)
    for person, k in last.items():
        gap = waiting.get(person)
        if gap is not None and observe.bucket(k["at"]) > gap["start_bucket"]:
            observe.close_gaps(db, "returned", k["at"], person=person)
            observe.prune(db, m.now)
            gap = None
        # (a mark from before the last break has no monotonic time: the gap after it was not all watched)
        if gap is None and not running and k["boot"] == m.boot and k["mono"] > 0 and m.mono - k["mono"] >= SESSION_GAP:
            observe.open_gap(db, person, k["at"], k["modality"], _session(db, person, k["at"]), scripted=cfg.scripted)


def _session(db, person, until) -> str:
    """How long the session that ends at `until` was, to the bucket: since the person's last gap ended."""
    before = observe.gaps(db, person, ended="returned", limit=1)
    seconds = until - before[-1]["end_bucket"] * observe.BUCKET if before else 0.0
    return "brief" if seconds < 300 else "short" if seconds <= 1800 else "long"


# ---- the period ------------------------------------------------------------------------------------------------------

def _end(db, held: dict, reason: str, now: float, **watch) -> None:
    """Close the period, whoever holds it, and settle its forecast row (nothing was forecast: `unknown`)."""
    from ..growth import forecasts

    now = max(now, held["opened_at"])
    with observe.transaction(db):
        if reason == "sleep_boundary":              # it had work left: Sleep may take it under its own admission
            period.hand_off(db, held["id"], held["holder"], "to_sleep")
        period.close(db, held["id"], held["holder"], reason, now)
        _settle(db, forecasts, held, now)
        if watch:
            observe.put_watch(db, **watch)


def _settle(db, forecasts, held, now) -> None:
    made = forecasts.get(db, held["forecast_id"])
    if made is not None and made["state"] == "open":
        forecasts.resolve(db, made["id"], "unknown", max(now, made["committed_at"]))


def _open(db, cfg, m: Moment, holder, answer) -> dict | None:
    """The new period, or None when another worker opened one first. Its availability row says that nothing was
    predicted: it abstains, with the waited gap and the time counted on."""
    from ..growth import forecasts

    entry = "fixed" if cfg.mode == "fixed" or not cfg.observe else "fallback"
    figures = {"gap_seconds": int(answer.gap), "horizon_seconds": int(answer.horizon)}
    with observe.transaction(db):
        if period.current(db) is not None:
            return None
        made = forecasts.commit(db, kind="abstain", subject="rest_time", inputs=figures, version="fixed_gap_v1",
                                check_word="gap_lasted", now=m.now, expires_at=m.now + answer.horizon)
        period.open(db, holder, entry=entry, **figures, forecast_id=made, now=m.now, mono=m.mono, boot=m.boot)
        observe.admitted(db)
        return period.current(db)


def tick(db, db_path, *, holder: str, clock=time.time, stop=None, work=None, once=False) -> dict:
    """One pass: {"action": "off" | "waiting" | "refused" | "resting" | "closed" | "lost", ...}, with the fixed word as
    "reason" and the period's id. `stop()` true: the caller wants its thread back. `once`: the caller ends with this
    tick, so no period stays open behind it."""
    loaded = config.load(db)
    if loaded.set_by is None and loaded.problem is None:
        return {"action": "off", "reason": "rest_off"}
    try:
        return _tick(db, db_path, loaded, holder, clock, stop, work, once)
    except LostLease:
        return {"action": "lost"}


def _tick(db, db_path, loaded, holder, clock, stop, work, once) -> dict:
    from ..growth import queue

    cfg = loaded.config
    if not (cfg.enabled and cfg.idle):
        held = period.current(db)
        if held is not None:
            _end(db, held, "rest_off", float(clock()))
        return {"action": "off", "reason": "settings_unreadable" if loaded.problem else
                "idle_off" if cfg.enabled else "rest_off"}
    m = moment(clock)
    if m is None:
        return {"action": "refused", "reason": "uncertain"}
    beat(db, db_path, m, holder)
    _look(db, db_path, cfg, m)
    held = period.current(db)
    if held is not None and period.expire(db, m.now, m.mono, m.boot):
        from ..growth import forecasts
        _settle(db, forecasts, held, m.now)
        return {"action": "closed", "reason": "lost", "period": held["id"]}
    if held is not None and held["holder"] != holder:
        return {"action": "refused", "reason": "period_open"}
    if held is None:
        if m.mono < observe.watch(db)["next_mono"]:
            return {"action": "waiting"}
        queue.reclaim(db, m.mono, m.boot)
    answer = admit(db, db_path, m, need=held["id"] if held else ENTRY)
    if answer.refusal is not None:
        return _refused(db, cfg, m, held, answer)
    if held is None:
        held = _open(db, cfg, m, holder, answer)
        if held is None:
            return {"action": "refused", "reason": "period_open"}
    return _use(db, db_path, cfg, held, clock, stop, work, once)


def _refused(db, cfg, m, held, answer) -> dict:
    wait = CHECK[1] if answer.refusal.startswith("sleep_") else BUSY_CHECK
    if answer.refusal == "gap_short":
        wait = min(max(needed(cfg) - answer.gap, CHECK[0]), CHECK[1])
    if held is None:
        observe.put_watch(db, next_mono=m.mono + wait)
        return {"action": "refused", "reason": answer.refusal}
    reason = CLOSES[answer.refusal]
    _end(db, held, reason, m.now, next_mono=m.mono + wait)
    return {"action": "closed", "reason": reason, "period": held["id"]}


def _use(db, db_path, cfg, held, clock, stop, work, once) -> dict:
    """A slice of the period's work, and what becomes of the period after it."""
    def stopped() -> bool:
        if stop is not None and stop():
            return True
        now = moment(clock)                         # read again each time: a call begun since then is seen
        return now is None or admit(db, db_path, now, need=held["id"]).refusal is not None

    left = False
    if work is not None and not stopped():
        try:
            left = work(db, held["id"], stopped)
        except LostLease:
            raise
        except Exception:
            if db.in_transaction:
                db.rollback()
            _idle(db, held, "error", clock)
            raise
    elif work is not None:
        left = True
    if not left:
        return _idle(db, held, "no_work", clock)
    after = moment(clock)
    answer = admit(db, db_path, after, need=held["id"])
    if answer.refusal is not None:                  # the person came back meanwhile: the lease goes now
        return _refused(db, cfg, after, held, answer)
    if once:
        _end(db, held, "no_time", after.now)
        return {"action": "closed", "reason": "no_time", "period": held["id"]}
    return {"action": "resting", "period": held["id"]}


def _idle(db, held, reason, clock) -> dict:
    m = moment(clock)
    turns = observe.watch(db)["backoff"]
    _end(db, held, reason, m.now, next_mono=m.mono + min(BACKOFF[0] * 2 ** turns, BACKOFF[1]),
         backoff=min(turns + 1, 8))
    return {"action": "closed", "reason": reason, "period": held["id"]}
