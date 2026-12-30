"""What each way of learning came to, read from the records it left: one case for each skill or need, with the version it was
made with, whether it was lost, and whether another rule would have done better. Reads only.

A case is `lost` or it went well; what was not observed to its end is neither, and is no case. Each loss is laid to one
stage, by a fixed rule, the first that fits, in this order over all of them: what one stage answers for (a skill, or the need
it was built for) is no case of a later one.

- validation: a skill that passed its trials failed among its first EARLY uses; or a candidate was turned down and the same
  body, tried again later, was put in use and never failed.
- retention: a skill failed in use after more uses than that and before its later check, or that check failed.
- development: a skill built from skills in use failed its trials, or did what one in use already did.
- selection: a step was taken for a need that came to nothing while a need that ended in a skill in use waited.
- discovery: a new need was worked on while another waited that was then asked for more often, three times or more, in LATER.

What no rule of a stage could have changed (a source fetched twice, a skill retired and then missed) is laid to none.

`right` says what a rule does with a case. For validation and development it is a trial on a copy (growth/loop.py runs
those). For the rest nothing runs: the rule chooses again from the figures of that moment, none of them later. A case is
never of both halves of a slot (`half`): the half a lineage or a class of request falls in is fixed by the individual.
"""
from __future__ import annotations

from collections import namedtuple
import hashlib

from ..instance import store as instance_store
from . import forecasts, methods, planner, queue, rules, store

DAY = 86400.0
EARLY = 5                                           # uses in which a fault is one the trials should have shown
LATER = 14 * DAY                                    # how long after a choice what was asked for is counted
ASKED = 3                                           # requests in LATER that make a need passed over a loss
KEPT_DAYS = 30                                      # a check any sooner says too little of what is still known
MOST = 1_000_000

# ref: (kind, id); group: the lineage or class (16 hex); made, at: when it was decided, and when it was known
Case = namedtuple("Case", "ref group version lost made at facts")


def found(db, stage: str, slot: str, now: float) -> list[Case]:
    """Every case of a slot, oldest first, without the losses that an earlier stage answers for."""
    answered: set = set()
    for earlier, cases in _FOUND.items():
        if earlier == stage:
            break
        answered |= {ref for c in cases(db, now) if c.lost for ref in _of(db, c)}
    return sorted((c for c in _FOUND[stage](db, now) if not (c.lost and answered & _of(db, c))),
                  key=lambda c: (c.at, c.ref))


def _of(db, case: Case) -> set:
    """What a loss is a loss of: the skill, or the need with the skills built for it."""
    if case.ref[0] == "skill":
        return {case.ref}
    return {case.ref} | {(kind, ref) for _, kind, ref in store.refs(db, "opportunity", case.ref[1], "subject")
                         if kind == "skill"}


def half(db, stage: str, slot: str, group: str) -> int:
    """0: a case of this group may show a fault; 1: it is held out, and may only decide."""
    drawn = f"{instance_store.birth(db)['instance_id']}:method:{stage}:{slot}:{group}"
    return hashlib.sha256(drawn.encode()).digest()[0] % 2


def group_of(db, ref: tuple) -> str | None:
    """The group of the case a reference names, also when it is no case any more; None when that is not held."""
    kind, named = ref
    table, column = {"skill": ("nervous_skills", "lineage"), "opportunity": ("growth_opportunities", "effect_class")}[kind]
    row = db.execute(f"SELECT {column} FROM {table} WHERE id=?", (named,)).fetchone()
    return row[0] if row else None


def _made_with(db, skill_id: str, stage: str, slot: str) -> str | None:
    return next((m for _, *of, m in methods.links(db, skill_id=skill_id) if of == [stage, slot]), None)


def _skills(db) -> list[dict]:
    """The skills whose body is held."""
    names = ("id", "lineage", "state", "reason", "digest", "good", "bad", "created_at", "state_at", "updated_at")
    return [dict(zip(names, r)) for r in db.execute(
        "SELECT id, lineage, state, reason, body_digest, live_passed, live_failed, created_at, state_at, updated_at FROM "
        "nervous_skills WHERE body IS NOT NULL ORDER BY created_at, rowid")]


# ---- validation ------------------------------------------------------------------------------------------------------

def _validation(db, now):
    rows = _skills(db)
    for r in rows:
        uses = r["good"] + r["bad"]
        well = r["good"] and not r["bad"] and r["state"] in ("active", "superseded")
        if r["state"] == "retired" and r["reason"] == "trial_failed":
            twin = next((t for t in rows if t["digest"] == r["digest"] and t["created_at"] > r["created_at"] and t["good"]
                         and not t["bad"] and t["state"] in ("active", "superseded")), None)
            if twin is None:
                continue
            lost, sound, at = True, True, twin["updated_at"]
        elif well or r["bad"] and uses <= EARLY:
            lost, sound, at = not well, bool(well), r["updated_at"]
        else:
            continue
        yield Case(("skill", r["id"]), r["lineage"], _made_with(db, r["id"], "validation", "variants"), lost,
                   r["created_at"], at, {"sound": sound})


# ---- retention -------------------------------------------------------------------------------------------------------

def _retention(db, now):
    rows = {r["id"]: r for r in _skills(db)}
    for f in forecasts.forecasts(db, kind="hypothesis"):
        r = rows.get(f["subject"])
        if f["check_word"] != "delayed_success" or r is None:
            continue
        failed_at = r["state_at"] if (r["state"], r["reason"]) == ("rolled_back", "live_failure") else None
        until = f["resolved_at"] if f["outcome"] in ("hit", "failed") else f["expires_at"]
        if failed_at is not None and failed_at < until:
            if r["good"] + r["bad"] <= EARLY:
                continue                            # (the trials' to answer for)
            lost, at = True, failed_at
        elif f["outcome"] in ("hit", "failed"):
            lost, at = f["outcome"] == "failed", f["resolved_at"]
        else:
            continue
        yield Case(("skill", r["id"]), r["lineage"], _made_with(db, r["id"], "retention", "due"), lost,
                   f["committed_at"], at, {"days": (at - f["committed_at"]) / DAY})


# ---- development -----------------------------------------------------------------------------------------------------

def _development(db, now):
    for held in reversed(store.opportunities(db, limit=MOST)):
        if held["kind"] != "composite":
            continue
        lost = held["decision_reason"] in ("trial_failed", "regression_failed", "duplicate")
        refs = store.refs(db, "opportunity", held["id"])
        lessons = [r for role, kind, r in refs if (role, kind) == ("evidence", "episode")]
        built = [r for role, kind, r in refs if (role, kind) == ("subject", "skill")]
        if lessons and (lost or held["decision"] == "promote"):
            yield Case(("opportunity", held["id"]), held["effect_class"],
                       _made_with(db, built[-1], "development", "cover") if built else None, lost, held["created_at"],
                       held["decided_at"], {"lessons": lessons})


# ---- selection and discovery -----------------------------------------------------------------------------------------

def _choices(db, slot: str, kinds):
    """The first choice of a step made for each need while another need waited: (its forecast, the opportunity, the
    candidates, that one first: each its opportunity, its kind of step and its score)."""
    met, known = set(), {}

    def of(step_id):
        step = queue.get(db, step_id)
        if step is None:
            return None
        held = known.setdefault(step["opportunity_id"], store.get(db, step["opportunity_id"]))
        return held if held is not None and held["kind"] in ("atomic", "composite", "upgrade") else None
    for f in forecasts.forecasts(db, kind="step_choice"):
        if f["choice"] not in kinds or f["opportunity_id"] in met:
            continue
        chosen, first = of(f["subject"]), {}
        for a in f["alternatives"]:
            other = of(a["step"].removeprefix("step:")) if "step" in a and a["kind"] in kinds else None
            if other is not None and chosen is not None and other["effect_class"] != chosen["effect_class"]:
                first.setdefault(other["id"], (other, a["kind"], a["score"]))
        if first:
            met.add(f["opportunity_id"])
            version = chosen["methods"].get(slot, "").removeprefix("method:") or None
            yield f, version, [(chosen, f["choice"], f["inputs"]["score"]), *first.values()]


def _selection(db, now):
    kinds = [k for k in planner.REMAINING if k in ("plan", "induce", "compose", "trial", "gate")]
    for f, version, candidates in _choices(db, "selection_rank", kinds):
        paid = [held["decision"] == "promote" for held, *_ in candidates]
        if paid[0] or candidates[0][0]["decision"] and any(paid):
            yield Case(("opportunity", f["opportunity_id"]), candidates[0][0]["effect_class"], version, not paid[0],
                       f["committed_at"], max(h["decided_at"] for (h, *_), p in zip(candidates, paid) if p),
                       {"candidates": candidates, "good": paid})


def _discovery(db, now):
    for f, version, candidates in _choices(db, "discovery_rank", planner.OPENING):
        at = f["committed_at"] + LATER
        asked = [_asked(db, held, f["committed_at"], at) for held, *_ in candidates]
        wasted = candidates[0][0]["decision"] not in ("promote", "") and any(
            held["decision"] == "promote" for held, *_ in candidates)
        lost = max(asked) > asked[0]
        if at <= now and not wasted and (max(asked) >= ASKED if lost else asked[0] > 0):
            yield Case(("opportunity", f["opportunity_id"]), candidates[0][0]["effect_class"], version, lost,
                       f["committed_at"], at, {"candidates": candidates, "good": [n == max(asked) for n in asked]})


def _asked(db, held: dict, after: float, until: float) -> int:
    from ..nervous import learn

    return sum(after < r["at"] <= until for r in learn.requests(db, held["effect_class"], held["env_class"], after))


# (in the order in which a loss is laid to them)
_FOUND = {"validation": _validation, "retention": _retention, "development": _development, "selection": _selection,
          "discovery": _discovery}


# ---- what a rule does with a case --------------------------------------------------------------------------------------

def right(worker, stage: str, case: Case, rule: str, run: int) -> bool:
    """Whether `rule` does well with a case of retention, selection or discovery. `run`: a rule by chance draws anew."""
    if stage == "retention":
        days = rules.retest_days(rule, **_known(worker.db, case))
        return days < case.facts["days"] if case.lost else days >= min(case.facts["days"], KEPT_DAYS)
    candidates, at = case.facts["candidates"], case.made
    order = sorted(range(len(candidates)), key=lambda n: -candidates[n][2])
    if stage == "discovery":
        first = max(order, key=lambda n: rules.DISCOVERY[rule][0](rules.Need(**worker.need_at(candidates[n][0], at))))
    else:
        first = max(order, key=lambda n: planner.early({"score": candidates[n][2], "odds": worker.odds_at(
            *candidates[n][:2], at, _seed(case, run, candidates[n][0]))}, rule))
    return case.facts["good"][first]


def _seed(case: Case, run: int, held: dict) -> int:
    return int(hashlib.sha256(f"{case.ref[1]}:{run}:{held['id']}".encode()).hexdigest()[:12], 16)


def _known(db, case: Case) -> dict:
    from ..nervous import learn

    return learn.record_of(db, case.group, case.made, then=True)


def digest(refs) -> str:
    return store.evidence_digest([tuple(r) for r in refs])


__all__ = ["Case", "digest", "found", "group_of", "half", "right"]
