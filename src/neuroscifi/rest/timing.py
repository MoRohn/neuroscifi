"""The available time: what rest/model.py says of each person's own gaps, written down before it is known, and used only
once it has proved right for that person.

- `watch_gap`: in a gap that has just reached `min_gap_minutes`, one forecast per horizon and one of the model's own entry
  (choice "shadow"), kind "availability", subject the person. None for a scripted gap, a fixed delay or a thin history.
- `settle`: the answer, once: `hit` when the gap outlasted the horizon, `miss` when the person came back before, `expired`
  for an entry they came back before, `unknown` when the watch broke first. A broken watch is never a return.
- `plan`: how long to wait and how much time to count on. Without a person's proof the delay is `gap_minutes`, with the
  reason as a fixed word. People's histories are never mixed; everyone seen lately must be away, so their
  probabilities multiply.
- `report`: the stand per person, for display.

Times of a forecast are rounded to the bucket, as the gaps are: no exact time of a return is kept. An answer grants time
and nothing else.
"""
from __future__ import annotations

from datetime import datetime
from typing import NamedTuple

from . import model, observe

KIND = "availability"
PERIOD = "rest_time"                                # the subject of a period's own forecast (rest/run.py): no person
SHADOW = "shadow"
FALLBACK_CAP = 1800.0                               # an unproved horizon is never longer
LATEST = 4                                          # personal entry waits at most this many times `gap_minutes`
PRESENT_DAYS = 30                                   # whoever was here since then counts as someone who may return
KEEP = 86400.0                                      # an answer that nobody could give by then is given by growth
REASONS = ("fixed", *model.CHECKS, "scripted", "unwatched")


class Plan(NamedTuple):
    entry: str                                      # rest_periods.entry
    wait: float                                     # the gap that opens a period, seconds
    horizon: float                                  # the time counted on, seconds
    reason: str = ""                                # why the timing is not personal (REASONS)
    probability: float | None = None                # of `horizon`; None: not claimed


class Person(NamedTuple):
    history: list
    scored: list
    starts: list
    failing: str | None


def _offset(now: float, tz) -> int:
    return int(datetime.fromtimestamp(now, tz).utcoffset().total_seconds())


def person(db, name: str, now: float, tz) -> Person:
    """What is known of a person's timing. A change of the UTC offset starts it anew."""
    from ..growth import forecasts

    made = [f for f in forecasts.forecasts(db, kind=KIND, subject=name) if f["version"] == model.VERSION]
    offset = _offset(now, tz)
    since = max((f["committed_at"] for f in made if f["inputs"]["utc_offset"] != offset), default=0.0)
    scored = [model.Scored(f["committed_at"], f["inputs"]["horizon_s"] // 60, f["probability"], f["inputs"]["base"],
                           f["outcome"] == "hit", f["choice"] == SHADOW)
              for f in made if f["outcome"] in ("hit", "miss") and f["committed_at"] > since]
    gaps = observe.gaps(db, name)
    history = model.spells(gaps, tz, now, since=since, flagged=model.drift(scored)[1])
    return Person(history, scored, sorted(g["start_bucket"] for g in gaps if not g["scripted"]),
                  model.failing(history, scored, tz, now))


# ---- forecasts -------------------------------------------------------------------------------------------------------

def _enters(likely, first: float, last: float) -> float:
    """The first gap from `first` on, bin by bin, after which ENTRY more minutes are likely enough; `last` at the latest."""
    if first >= last:
        return first
    while first < last and likely(first) < model.SURE:
        first += model.BIN
    return min(first, last)


def watch_gap(db, cfg, now: float, gap: dict, elapsed: float) -> None:
    """Forecast the person's open gap once, in the first five minutes after it reached the minimum."""
    from ..growth import forecasts
    from ..sleep import admit as sleep_admit

    least = 60.0 * cfg.min_gap_minutes
    if cfg.mode == "fixed" or gap["scripted"] or not least <= elapsed < least + model.BIN:
        return
    name = gap["person"]
    before = forecasts.newest(db, KIND, name)
    if before is not None and before["inputs"].get("gap") == gap["id"]:
        return
    tz = sleep_admit.boundary(db, now)[2]
    known = person(db, name, now, tz)
    if known.failing == "thin_history":
        return
    here = model.context(gap, known.starts, tz)
    at = float(now // model.BIN * model.BIN)

    def commit(horizon, said, choice="", wait=0.0):
        forecasts.commit(
            db, kind=KIND, subject=name, probability=said.p, choice=choice, version=model.VERSION,
            check_word="gap_lasted", now=at, due_at=(due := at + model.BIN + wait + 60 * horizon), expires_at=due + KEEP,
            inputs={"gap": gap["id"], "horizon_s": 60 * horizon, "elapsed_s": int(least), "wait_s": int(wait),
                    "base": said.base, "lower": said.lower, "median_s": middle, "utc_offset": _offset(now, tz)})

    middle = 60 * model.median(known.history, here, least)
    factor = model.scale(known.scored, model.ENTRY)
    enters = _enters(lambda g: factor * model.estimate(known.history, here, g, (model.ENTRY,))[model.ENTRY].lower,
                     least, LATEST * 60.0 * cfg.gap_minutes)
    with observe.transaction(db):
        for horizon, said in model.estimate(known.history, here, least).items():
            commit(horizon, said)
        commit(model.ENTRY, model.estimate(known.history, here, enters, (model.ENTRY,))[model.ENTRY], SHADOW,
               enters - least)


def settle(db, until: float, ended: str | None = None, name: str | None = None) -> None:
    """Answer the open forecasts of a person, or everyone's. `until`: the last time the gap was surely seen to last, or
    when it `ended` (a word of observe.GAP_ENDS; None: it goes on)."""
    from ..growth import forecasts

    for f in forecasts.forecasts(db, kind=KIND, state="open", subject=name):
        if f["subject"] == PERIOD:
            continue
        if until >= f["due_at"]:
            outcome = "hit"
        elif ended is None:
            continue
        elif ended != "returned":
            outcome = "unknown"
        else:
            outcome = "expired" if until < f["committed_at"] + f["inputs"]["wait_s"] else "miss"
        forecasts.resolve(db, f["id"], outcome, max(f["committed_at"], float(until // model.BIN * model.BIN)))


# ---- how long to wait, and what to count on --------------------------------------------------------------------------

def floor(cfg) -> float:
    """What is counted on when no horizon is likely enough."""
    return min(60.0 * cfg.min_gap_minutes, FALLBACK_CAP)


def delay(cfg, reason: str) -> Plan:
    """The plain delay: as much time again as was waited, up to half an hour."""
    wait = 60.0 * cfg.gap_minutes
    return Plan("fixed" if reason == "fixed" else "fallback", wait, min(wait, FALLBACK_CAP), reason)


def plan(db, cfg, m, gap: float, tz) -> Plan:
    """The plan for a machine-wide gap of `gap` seconds at the moment `m`."""
    if cfg.mode == "fixed" or not cfg.observe:
        return delay(cfg, "fixed")
    if cfg.scripted:
        return delay(cfg, "scripted")
    last: dict[str, dict] = {}
    for mark in observe.marks(db):                  # the latest first
        if m.now - mark["at"] <= PRESENT_DAYS * 86400:
            last.setdefault(mark["person"], mark)
    if not last:
        return delay(cfg, "thin_history")
    waiting = {g["person"]: g for g in observe.gaps(db, ended="open")}
    people = []
    for name, mark in last.items():
        known = person(db, name, m.now, tz)
        if known.failing:
            return delay(cfg, known.failing)
        open_gap = waiting.get(name)
        if open_gap is None or open_gap["scripted"] or mark["boot"] != m.boot or mark["mono"] <= 0:
            return delay(cfg, "unwatched")
        people.append((known, model.context(open_gap, known.starts, tz), m.mono - mark["mono"] - gap))

    def likely(horizon, at):
        p = 1.0
        for known, here, ahead in people:
            p *= (model.scale(known.scored, horizon)
                  * model.estimate(known.history, here, at + ahead, (horizon,))[horizon].lower)
        return p

    wait = _enters(lambda at: likely(model.ENTRY, at), max(gap, 60.0 * cfg.min_gap_minutes),
                   LATEST * 60.0 * cfg.gap_minutes)
    horizon, probability = floor(cfg), None
    for minutes in model.HORIZONS:
        if not all(model.proven(known.scored, minutes) for known, *_ in people):
            break
        if (p := likely(minutes, gap)) < model.SURE:
            break
        if 60 * minutes >= horizon:
            horizon, probability = 60.0 * minutes, p
    return Plan("personal", wait, horizon, "", probability)


def report(db, cfg, now: float, tz) -> list[dict]:
    """Per person with a gap history: `personal`, or `fallback` with the reason, and the counts it rests on."""
    out = []
    for name in sorted({g["person"] for g in observe.gaps(db)}):
        known = person(db, name, now, tz)
        reason = ("fixed" if cfg.mode == "fixed" or not cfg.observe else "scripted" if cfg.scripted else known.failing)
        out.append({"person": name, "status": "fallback" if reason else "personal", "reason": reason or "",
                    "returns": sum(s.returned for s in known.history),
                    "censored": sum(not s.returned for s in known.history),
                    "reliability": {t: dict(zip(("answered", "came_true"), model.reliability(known.scored, (t,))))
                                    for t in model.HORIZONS}})
    return out
