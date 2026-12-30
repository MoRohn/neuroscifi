"""How the ways of learning may themselves change (CONTINUAL, spec 11.2), when Rest is on and the owner allowed it
(`nsf rest methods on`). growth/steps.py calls it. With that switch off nothing is proposed, written or compared (1 to 4), and
what is in force stays and is watched (5): a loss still takes it back. That tries nothing and costs the day nothing.

1. `located`: for each slot, the cases that the version in force lost in the last SINCE (growth/cases.py says which stage a
   loss is laid to), of the half that may show a fault. Fewer than MIN_LOSSES say nothing: a healthy record is left alone.
2. `propose`: the slot with the most of them, and the first of its other registered rules, in their order from the
   one in force on and round, for which MIN_LOSSES of them are new: not among those an earlier version of that rule rested on. No code is made and no number is chosen. And only when
   there are HELD_OUT cases of the other half to hold it to, enough of each kind, each of another lineage or class of
   request (the versions of one fail for one reason, so they are one sign), and of none that a comparison of the slot used.
3. `challenge`, a step: writes it as a `challenger` that names its evidence and those cases, with a forecast.
4. `compare`, a step: the way in use twice, the other once, on each of those cases. A trial on a copy is charged to the day's
   total and to the share of it for this (nervous/learn.py METHOD_SHARE), is counted on no skill, and is run once however
   often the step is interrupted. `methods.adopt` then asks the learning gate; anything it refuses is turned down.
5. `watch`: a skill or need decided with a changed way in its first WATCH and lost later, however late, takes it back to
   the one before; the skills in use that were made with it are looked at again. What is decided after that time counts as in 1.

One change is open at a time, until its WATCH is over. Two taken back within SINCE pause all of this. A slot whose change
the owner took back is closed. The limits are the gate's and the constants here; nothing in this module sets one.
"""
from __future__ import annotations

from collections import namedtuple

from ..instance import learning_gate as gate
from ..instance.errors import Conflict
from . import cases, forecasts, methods, process, queue, store, vocab
from .process import Result

DAY = 86400.0
KINDS = ("challenge", "compare")                    # its steps
SINCE = 30 * DAY
WATCH = 14 * DAY
KEEP = 30 * DAY                                     # a comparison not ended by then is given up
MIN_LOSSES = 5
HELD_OUT, HELD_LOSSES, QUOTA = 20, 10, 6            # cases of a comparison, the losses drawn first, the fewest of each kind
WHOLE = 5                                           # trials of a skill built from others in one run of a case
RUNS = 3                                            # the way in use, the same again, the other

Proposal = namedtuple("Proposal", "stage slot rule losses held")


# ---- where, and what instead --------------------------------------------------------------------------------------------

def located(db, now: float) -> list[tuple]:
    """[(stage, slot, its losses)], the most first."""
    out = []
    for stage, slot in vocab.SLOTS:
        version = methods.active(db, stage, slot, now)[0]
        lost = [c for c in cases.found(db, stage, slot, now) if c.lost and c.version == version and c.at > now - SINCE
                and not cases.half(db, stage, slot, c.group)]
        if len(lost) >= MIN_LOSSES:
            out.append((stage, slot, lost))
    return sorted(out, key=lambda found: -len(found[2]))


def propose(db, now: float) -> Proposal | None:
    if sum(v["state"] == "reverted" and v["state_at"] > now - SINCE for v in methods.versions(db)) > 1:
        return None
    for stage, slot, lost in located(db, now):
        if _closed(db, stage, slot):
            continue
        made, held = methods.versions(db, stage, slot), _held_out(db, stage, slot, now)
        registered = vocab.SLOTS[stage, slot]
        after = registered.index(methods.active(db, stage, slot, now)[1]) + 1
        for rule in registered[after:] + registered[:after - 1]:
            seen = {ref for v in made if v["rule"] == rule for ref in _refs(db, v["id"], "evidence")}
            new = [c for c in lost if c.ref not in seen]
            if held and len(new) >= MIN_LOSSES:
                return Proposal(stage, slot, rule, new, held)
    return None


def _closed(db, stage: str, slot: str) -> bool:
    """Whether the owner took back a change of this slot."""
    return gate.undone(db, gate.method_change(db, {"stage": stage, "slot": slot, "rule": vocab.SLOTS[stage, slot][0],
                                                   "params": {}, "parent": None}, {}))


def _refs(db, method_id: str, role: str) -> list[tuple]:
    return [(kind, ref) for _, kind, ref in store.refs(db, "method", method_id, role)]


def _held_out(db, stage: str, slot: str, now: float) -> list:
    """HELD_OUT cases, one of a group and none of a group that a comparison of the slot used, [] when there are not enough:
    the losses of the version in force first, and of the rest those that went well and what earlier versions lost. In the
    order of their ids, which says nothing of them; the first of a group stands for it."""
    used = {cases.group_of(db, ref) for v in methods.versions(db, stage, slot) for ref in _refs(db, v["id"], "subject")}
    version, free = methods.active(db, stage, slot, now)[0], {}
    for c in sorted(cases.found(db, stage, slot, now), key=lambda c: cases.digest([c.ref])):
        if c.group not in used and cases.half(db, stage, slot, c.group):
            free.setdefault(c.group, c)
    lost = [c for c in free.values() if c.lost and c.version == version][:HELD_LOSSES]
    rest = [c for c in free.values() if not (c.lost and c.version == version)][:HELD_OUT - len(lost)]
    held = lost + rest
    enough = len(held) == HELD_OUT and len(lost) >= QUOTA and sum(not c.lost for c in held) >= QUOTA
    return held if enough else []


# ---- the opportunity ----------------------------------------------------------------------------------------------------

def note(db, now: float) -> None:
    """What the loop does of itself, once a call: end what no longer stands, take back what failed, propose one change."""
    with store.transaction(db):                         # (another worker may do the same)
        _tidy(db, now)
        watch(db, now)
    if _open(db):
        return
    found = propose(db, now)
    if found is None:
        return
    with store.transaction(db):
        noted = process.notice(db, kind="method", source="method", environment="files", env_class=_class("method"),
                               effect_class=_class(found.stage, found.slot, found.rule),
                               shape={"stage": found.stage, "slot": found.slot, "rule": found.rule},
                               evidence=[c.ref for c in found.losses], now=now)
        if noted.how == "new":
            store.update(db, noted.id, now, expires_at=now + KEEP)


def watched(db, now: float) -> None:
    """All that is done with the switch off: `watch`, of the changes that are in force."""
    with store.transaction(db):
        watch(db, now)


def _class(*words) -> str:
    return store._sha("growth", *words)[:16]


def _open(db) -> list[dict]:
    return [o for o in store.opportunities(db, states=(*vocab.UNDECIDED_STATES, "active"), limit=None)
            if o["kind"] == "method"]


def _version(db, opportunity_id: str) -> dict | None:
    """The version an opportunity proposed."""
    made = [r for _, kind, r in store.refs(db, "opportunity", opportunity_id, "subject") if kind == "method"]
    return methods.get(db, made[0]) if made else None


def _tidy(db, now: float) -> None:
    """A challenger whose opportunity was closed (its time, a forget) is turned down with it."""
    waiting = {(_version(db, o["id"]) or {}).get("id") for o in _open(db)}
    for v in methods.versions(db):
        if v["state"] == "challenger" and v["id"] not in waiting:
            _turn_down(db, v["id"], {"ended": 1}, now)


def _turn_down(db, method_id: str, figures: dict, now: float) -> None:
    with store.transaction(db):
        methods.reject(db, method_id, figures, now)
        _answer(db, method_id, "advantage_seen", "failed" if "fixes" in figures else "unknown", now)


def _answer(db, method_id: str, check_word: str, outcome: str, now: float) -> None:
    for f in forecasts.forecasts(db, kind="method_effect", state="open", subject=method_id):
        if f["check_word"] == check_word:
            forecasts.resolve(db, f["id"], outcome, max(now, f["committed_at"]), ref=f"method:{method_id}")


def go_on(db, held: dict, now: float) -> None:
    """Queue the next step of a change, or end it as its version ended."""
    with store.transaction(db):
        held = store.get(db, held["id"])
        if held["state"] not in vocab.CLOSED_STATES and not process.standing(db, held, now):
            _go_on(db, held, now)


def _go_on(db, held: dict, now: float) -> None:
    version = _version(db, held["id"])
    state = version["state"] if version else ""
    if held["state"] == "active":
        if state not in ("adopted", "superseded"):      # (the owner took it back)
            process.close(db, held["id"], "lapsed", "", now)
        return
    if state == "challenger" and _closed(db, version["stage"], version["slot"]):
        _turn_down(db, version["id"], {"ended": 1}, now)
        state = "rejected"
    failed = any(s["state"] == "failed" for s in queue.steps(db, opportunity_id=held["id"]))
    if state == "rejected" or failed:
        process.close(db, held["id"], "rejected", "unsupported", now)
    elif state == "adopted":
        _in_use(db, held, version, now)
    else:
        if held["state"] == "noted":
            store.advance(db, held["id"], "noted", "screened", now)
        process.queue_step(db, held["id"], "compare" if state else "challenge", now)


def _in_use(db, held: dict, version: dict, now: float) -> None:
    states = vocab.UNDECIDED_STATES[vocab.UNDECIDED_STATES.index(held["state"]):]
    for old, new in zip(states, states[1:]):
        store.advance(db, held["id"], old, new, now)
    store.decide(db, held["id"], "promote", "validated", now, by=f"method:{version['id']}")
    store.advance(db, held["id"], "gated", "active", now)


# ---- the watch ----------------------------------------------------------------------------------------------------------

def watch(db, now: float) -> None:
    """In the caller's transaction."""
    for v in methods.versions(db):
        if v["state"] != "adopted" or v["parent"] is None or v["ledger_id"] is None:
            continue
        (since,) = db.execute("SELECT created_at FROM improvement_ledger WHERE id=?", (v["ledger_id"],)).fetchone()
        lost = [c for c in cases.found(db, v["stage"], v["slot"], now) if c.lost and c.version == v["id"]
                and c.made <= since + WATCH]
        if lost:
            _take_back(db, v, lost, now)
        elif now >= since + WATCH:
            for held in _open(db):
                if held["state"] == "active" and held["decided_by"] == f"method:{v['id']}":
                    _answer(db, v["id"], "delayed_success", "hit", now)
                    store.advance(db, held["id"], "active", "retained", now)


def _take_back(db, version: dict, lost: list, now: float) -> None:
    from ..nervous import learn

    methods.revert(db, version["id"], {"losses": len(lost)}, now)
    for c in lost:
        store.add_ref(db, "method", version["id"], "against", *c.ref)
    for skill_id, *_ in methods.links(db, method_id=version["id"]):
        if learn.tried(db, skill_id)["state"] == "active":
            learn.open_review(db, skill_id, "method_reverted", now)
    _answer(db, version["id"], "delayed_success", "failed", now)
    for held in store.opportunities(db, states=("active", "retained"), limit=cases.MOST):
        if held["decided_by"] == f"method:{version['id']}":
            process.close(db, held["id"], "lapsed", "", now)


# ---- the steps ----------------------------------------------------------------------------------------------------------

def proposed(worker, step):
    version = _version(worker.db, step["opportunity_id"])
    return {"method": f"method:{version['id']}"} if version else None


def challenge(worker, step, renew) -> Result:
    """Write the version that is proposed, as the record has it now."""
    db, now = worker.db, worker.now
    shape = store.get(db, step["opportunity_id"])["shape"]
    with store.transaction(db):
        queue.assert_held(db, step["id"], worker.holder)
        found = propose(db, now)
        if found is None or shape != {"stage": found.stage, "slot": found.slot, "rule": found.rule}:
            return Result(state="failed", why="evidence")
        refs, held = [c.ref for c in found.losses], [c.ref for c in found.held]
        made = methods.challenge(db, found.stage, found.slot, found.rule, {}, basis=cases.digest(refs), design={
            "losses": len(refs), "cases": len(held), "recorded_lost": sum(c.lost for c in found.held),
            "held_out": cases.digest(held), "stop_days": int(KEEP / DAY)}, now=now)
        for role, named in (("evidence", refs), ("subject", held)):
            for ref in named:
                store.add_ref(db, "method", made, role, *ref)
        store.add_ref(db, "opportunity", step["opportunity_id"], "subject", "method", made)
        _expect(db, made, "advantage_seen", step["opportunity_id"], now, KEEP + DAY)
    return Result({"method": f"method:{made}"})


def _expect(db, method_id: str, check_word: str, opportunity_id: str, now: float, keep: float) -> None:
    """The forecast of a change: even odds, for nothing is known of it yet."""
    forecasts.commit(db, kind="method_effect", subject=method_id, check_word=check_word, now=now, expires_at=now + keep,
                     probability=0.5, inputs={}, version="even_odds", opportunity_id=opportunity_id)


def compared(worker, step):
    version = _version(worker.db, step["opportunity_id"])
    return {"decision": version["state"]} if version and version["state"] != "challenger" else None


def compare(worker, step, renew) -> Result:
    """Go on with the comparison from what is recorded of it, and decide it."""
    db = worker.db
    version = _version(db, step["opportunity_id"])
    stage, slot = version["stage"], version["slot"]
    parent, rule, _ = methods.active(db, stage, slot, worker.now)
    named = set(_refs(db, version["id"], "subject"))
    held = [c for c in cases.found(db, stage, slot, worker.now) if c.ref in named]
    ways, answers, spent, stop = (rule, rule, version["rule"]), [], [0, 0, 0], worker.stop(renew)
    if parent == version["parent"] and len({c.group for c in held}) == HELD_OUT:
        for case in held:
            ran = []
            if stage not in _TRIED and (stop() or worker.barred()):      # (a trial asks for itself, below)
                worker.give_way("stopped")
            for run, way in enumerate(ways):
                if stage in _TRIED:
                    good, operations = _TRIED[stage](worker, step, renew, version["id"], case, run, way)
                    spent[run] += operations
                else:
                    good = cases.right(worker, stage, case, way, run)
                ran.append(good)
            answers.append((case.lost, *ran))
    ratio = round(2 * spent[2] / (spent[0] + spent[1]), 4) if spent[0] + spent[1] else 1.0
    figures = tally(answers, ratio)
    with store.transaction(db):
        queue.assert_held(db, step["id"], worker.holder)
        now = worker.now
        if not worker.still():                      # (switched off meanwhile: what was tried stands until it is on again)
            worker.give_way("stopped")
        try:
            if len(answers) < HELD_OUT:
                raise Conflict("too few cases are left")
            methods.adopt(db, version["id"], figures, now)
        except Conflict:
            _turn_down(db, version["id"], figures, now)
            return Result({"decision": "rejected"})
        _answer(db, version["id"], "advantage_seen", "hit", now)
        _expect(db, version["id"], "delayed_success", step["opportunity_id"], now, 2 * WATCH)
    return Result({"decision": "adopted"})


def tally(answers, cost_ratio: float) -> dict:
    """learning_gate.METHOD_FIGURES of [(recorded as lost, right with the way in use, again, with the other)]. A case counts
    as sound or defective only where the way in use does again what was recorded: right at least once, or wrong twice."""
    return {
        "fixes": sum(other and not (one or two) for _, one, two, other in answers),
        "breaks": sum(one and two and not other for _, one, two, other in answers),
        "lost_correct": sum(not lost and (one or two) and not other for lost, one, two, other in answers),
        "sound": sum(not lost and (one or two) for lost, one, two, _ in answers),
        "defective": sum(lost and not (one or two) for lost, one, two, _ in answers),
        "unstable": sum(one != two for _, one, two, _ in answers), "cost_ratio": cost_ratio}


# ---- trials on a copy ---------------------------------------------------------------------------------------------------

def _trials(worker, step, renew, method_id: str, case, run: int, size: int, decided, one) -> tuple:
    """(what `decided(passed, failed)` says, the operations) of one run of a case: `one(v)` tries variant v. Each trial is
    recorded on the version, with its charge, so it is run once and an interrupted run goes on."""
    db, key = worker.db, case.ref[1][3:]
    guard, stop = worker.guard(step), worker.stop(renew)
    worker.size = size
    while True:
        done = methods.get(db, method_id)["evidence"]
        passed, failed = done.get(key, [[0, 0]] * RUNS)[run]
        word = decided(passed, failed)
        if word is not None:
            return word, size * (passed + failed)
        if stop() or worker.barred():
            worker.give_way("stopped")
        good = one(passed + failed)
        with store.transaction(db):
            guard(db, size)
            runs = done.get(key, [[0, 0]] * RUNS)
            runs[run] = [passed + good, failed + (not good)]
            methods.record_progress(db, method_id, done | {key: runs})


def _candidate(worker, step, renew, method_id, case, run, rule) -> tuple:
    """The trials of one skill in the order of `rule`: right when they accept a sound one, or stop one that failed."""
    from ..nervous import learn

    accepted, operations = _trials(
        worker, step, renew, method_id, case, run, learn.size(worker.db, case.ref[1]),
        lambda passed, failed: learn.accepted(worker.db, passed, failed),
        lambda v: learn.rehearse(worker.db, case.ref[1], v, worker.now, db_path=worker.db_path, variants=rule))
    return accepted == case.facts["sound"], operations


def _whole(worker, step, renew, method_id, case, run, rule) -> tuple:
    """The skill that `rule` builds for one request: right when it passes WHOLE trials. Its cost is what so many uses take,
    not the trials that ran: one that fails the first is no cheaper way to build."""
    from ..nervous import learn

    size, lessons = learn.size_whole(worker.db, case.facts["lessons"], rule), case.facts["lessons"]
    if not size:
        return False, 0
    passes, _ = _trials(worker, step, renew, method_id, case, run, size,
                        lambda passed, failed: False if failed else True if passed == WHOLE else None,
                        lambda v: learn.rehearse_whole(worker.db, lessons, rule, v, worker.now, db_path=worker.db_path))
    return passes, size * WHOLE


_TRIED = {"validation": _candidate, "development": _whole}
