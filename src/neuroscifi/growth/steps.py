"""The work of the learning process, a step at a time. `advance` is the one entry: Rest calls it for a period, Sleep's
learning sub-steps for a cycle, and the hourly pass with neither (rest/work.py brings the settings to all three). There is
one queue, and a step is held under one lease, so what one of them took is busy for the others.

One call: tidy up (`process.recover`, the forecasts whose window closed), answer and write what is foreseen in each
project (growth/anticipate.py), then notice needs in the requests that did not go well (growth/signs.py; one waits until
there are lessons) and in the lessons of ordinary use (`nervous.learn.needs`; the lessons of one project, or of none, never
counted or drawn on together with another's), queue the next step of each, then do steps, best first (planner.rank,
planner.screen), while there is time. Which way each choice is made is the method version in force
(`_Worker.version`, growth/methods.py), and a skill is linked to those it was made with. A
caller without a period or a cycle can hold no step (growth_steps.owner_ref), so it notices and queues only.

Before a step is taken, what it is expected to do is committed (`foresee_step`) with the figures of the choice: demand,
value and timing apart, the alternatives, waiting among them. A step whose first checkpoint does not fit the time left is
not started. `left()`, the caller's, is asked before each step and each sandbox trial; at 0 the work gives way: trials
already recorded are kept and end their step, everything else returns to the queue.

The kinds that have an executor (EXECUTORS), each done by one function of nervous/learn.py:

- `plan`: reuse the skill in use, or induce one; the contract is what the gate will ask.
- `compose`: build one from skills in use, for a request that several of them do together (`nervous.learn.gaps`).
- `induce`, `trial`, `gate`: as named. A trial step ends when the skill is decided or its time is; the next one goes on.
- `settle`: the delayed retest, queued 30 days after the gate put a skill in use (or as the version of `retention` in
  force has it, rules.DAYS), with its forecast. `lost` ends the
  opportunity as lapsed and opens a review of the skill. One that comes after its forecast ran out opens a review too, and one
  that kept raising waits a day (lifecycle.AGAIN) and is tried again.
- `lifecycle`: one due review of a skill in use (growth/lifecycle.py).
- `challenge`, `compare`: another way of learning, held to cases of the past (growth/loop.py), only when `methods` says
  the ways may change, and only while no other step can be taken.
- `research`, `harvest`: the look outside for a class whose skill failed (growth/outside.py). A Rest period submits, and a
  Sleep cycle within its own limits (`may_look`); `research`, the setting rest.research_tasks, counts both. The task itself
  is the research worker's, and `harvest` is there to take once it has ended; growth_steps.mode says for each of the two in
  which mode it was done. In a cycle a trial comes after the look that may order it (`after_looks`).

No step calls a model, opens a socket or touches a real place. Sandbox operations are charged to the day's one total
(`cap`, the setting rest.trial_operations), a comparison's also to the share of it that such work has, in the transaction
that records the trial.
"""
from __future__ import annotations

from collections import namedtuple
from datetime import datetime, timedelta
import hashlib
import time

from ..instance import ablation, store as instance_store
from ..instance.errors import LostLease
from . import anticipate, forecasts, lifecycle, loop, methods, outside, planner, process, queue, rules, signs, store, vocab
from .process import Plan, Result, Stopped

DAY = 86400.0
SLICE = 20.0                                        # seconds after which one call starts no other step
CHOICE_KEEP = DAY                                   # the window of a step's forecast
PLAN_KEEP = 30 * DAY                                # a plan not carried out by then expires
RETEST_KEEP = 30 * DAY                              # how long the answer of a retest is waited for
MOST_ERRORS = 3                                     # a step whose work raised so often is given up; giving way never counts
MOST_LOST = 3                                       # and one whose worker was lost with it so often in a row
LEFT_OUT = {"compose": "composites", "research": "discovery", "harvest": "discovery"}   # a step already queued, too
SHOWN = 4                                           # other steps named with a choice

Executor = namedtuple("Executor", "intent probe work")


def advance(db, *, holder: str, clock, left, cap: int, tz, mode: str, owner_ref: str | None = None,
            sleep_step: str | None = None, seconds: float = SLICE, db_path=None, research: int = 0,
            scripted: bool = False, ablate=(), methods: bool = False, night=None, still=lambda: True) -> dict:
    """Take the learning process as far as the time goes. `clock()` gives a process.Clock, `left()` the seconds a step may
    take now, `cap` and `tz` the day's total of sandbox operations and whose day, `research` how many research tasks growth
    may submit in 24 hours, `scripted` whether the requests are a script's, `ablate` what a study's arm leaves out
    (instance/ablation.py; no product path gives it), `methods` whether the ways of learning may change, `night` what a Sleep
    cycle allows of a look outside (sleep/phases.py; without it Sleep submits none), and `still()` whether the ways of
    learning still may change, asked again before a change is put in force. Returns {"left":
    whether something could go on at once, "steps", "trials", "operations", "promoted", "seconds", "opportunities": the ids
    worked on, "handoffs": how many times it went on with what the other mode had begun}."""
    from ..nervous import learn

    worker = _Worker(db, holder, clock, left, cap, tz, mode, owner_ref, sleep_step, seconds, db_path, research,
                     scripted, ablation.checked(ablate, db, db_path), methods, night, still)
    if learn.why_not(db, clock().now) is None:
        try:
            worker.prepare()
            if owner_ref is not None:
                worker.out["left"] = worker.go()
        except LostLease:                           # another holds the step now; what was recorded stands
            worker.out["left"] = True
    worker.out["seconds"] = round(time.monotonic() - worker.started, 3)
    return worker.out


def ended(db, mode: str, since: float) -> set[str]:
    """The opportunities of which a step ended in `mode` after `since`, from the stored steps: what a caller that died
    before it noted its own work had done."""
    return {s["opportunity_id"] for s in queue.steps(db, state="done") if s["mode"] == mode and s["finished_at"] > since}


class _Worker:
    def __init__(self, db, holder, clock, left, cap, tz, mode, owner_ref, sleep_step, seconds, db_path, research,
                 scripted, off=frozenset(), methods=False, night=None, still=lambda: True):
        self.db, self.holder, self.clock, self.left, self.cap, self.tz = db, holder, clock, left, cap, tz
        self.mode, self.owner_ref, self.sleep_step, self.research = mode, owner_ref, sleep_step, research
        self.scripted, self.off, self.methods, self.night, self.still = scripted, off, methods, night, still
        self.db_path = db_path or instance_store.database_path(db)
        self.started = time.monotonic()
        self.until = self.started + seconds
        self.passed_over: set = set()
        self.size = 0                               # the operations one trial of the step in hand takes; 0: it tries none
        self.on_methods = False                     # the step in hand is work on the ways of learning
        self.out = {"left": False, "steps": 0, "trials": 0, "operations": 0, "promoted": 0, "opportunities": [],
                    "handoffs": 0}

    @property
    def now(self) -> float:
        return self.clock().now

    def over(self) -> bool:
        return time.monotonic() >= self.until or self.left() <= 0

    def may_look(self) -> bool:
        """Whether a look outside may be submitted: in a Rest period, or in a Sleep cycle that has room for one."""
        return self.mode == "rest" or self.mode == "sleep" and self.night is not None and self.night.open()

    def day(self) -> str:
        return datetime.fromtimestamp(self.now, self.tz).date().isoformat()

    def tomorrow(self) -> float:
        midnight = datetime.fromtimestamp(self.now, self.tz).replace(hour=0, minute=0, second=0, microsecond=0)
        return (midnight + timedelta(days=1)).timestamp()

    def yesterday(self) -> str:
        return (datetime.fromisoformat(self.day()) - timedelta(days=1)).date().isoformat()

    def version(self, stage: str, slot: str) -> tuple[str, str]:
        """(the id, the rule) of the method version in force: the one place a rule is chosen."""
        return methods.active(self.db, stage, slot, self.now)[:2]

    # ---- what there is to do -----------------------------------------------------------------------------------------

    def prepare(self) -> None:
        from ..nervous import learn

        process.recover(self.db, self.clock())
        if "anticipation" not in self.off:
            anticipate.answer(self.db, self.now)
        process.settle(self.db, self.now, observed=lambda f: anticipate.observed(self.db, f))
        if "anticipation" not in self.off:
            anticipate.foresee(self.db, self.now, self.tomorrow(), scripted=self.scripted)
        signs.note(self.db, self.now)
        for need in learn.needs(self.db, self.now, lambda e: store.project_of(self.db, [("episode", e["id"])])):
            if signs.holds_back(self.db, need):
                continue
            foreseen = "anticipation" not in self.off and anticipate.expected(
                self.db, need["owner"], need["intent_class"], self.now)
            noted = process.notice(
                self.db, kind="upgrade" if need["skill"] else "atomic",
                source="forecast" if foreseen else "repeat_success", project=need["owner"],
                environment=need["environment"], env_class=need["env_class"], effect_class=need["intent_class"],
                components=(need["skill"],) if need["skill"] else (), shape={"verbs": need["verbs"]},
                evidence=[("episode", e) for e in need["episodes"]], now=self.now)
            if noted.how == "merged" and signs.waits(store.get(self.db, noted.id)):
                process.queue_next(self.db, noted.id, self.now)     # (what it waited for is there)
        for gap in () if "composites" in self.off else learn.gaps(
                self.db, self.now, lambda e: store.project_of(self.db, [("episode", e["id"])]),
                cover=self.version("development", "cover")[1]):
            process.notice(self.db, kind="composite", source="composition_gap", project=gap["owner"],
                           environment=gap["environment"], env_class=gap["env_class"], effect_class=gap["intent_class"],
                           components=gap["skills"], shape={"verbs": gap["verbs"]},
                           evidence=[("episode", e) for e in gap["episodes"]], now=self.now)
        if self.methods:
            loop.note(self.db, self.now)
        else:                                       # (what was changed before is still in force, so it is still watched)
            loop.watched(self.db, self.now)
        self.queue()

    def queue(self) -> None:
        if "discovery" not in self.off:
            outside.note(self.db, self.now)
        for held in store.opportunities(self.db, states=(*vocab.UNDECIDED_STATES, "active"), limit=None):
            if held["kind"] == "method":
                if self.methods:
                    loop.go_on(self.db, held, self.now)
            elif held["state"] == "active":
                process.answer_retention(self.db, held["id"], self.now)
                self.owe_retest(held["id"])
            elif held["kind"] in process.ACQUIRED:
                if signs.waits(held):
                    continue
                process.queue_next(self.db, held["id"], self.now)
            elif held["kind"] == "research" and "discovery" not in self.off:
                outside.go_on(self.db, held, self.now, self.research)
            elif held["kind"] == "review":
                lifecycle.go_on(self.db, held, self.now)
        lifecycle.note(self.db, self.now)

    def owe_retest(self, opportunity_id: str) -> None:
        """Commit that the skill still works some days from now (the version of `retention` says how many), and queue the
        check, once."""
        from ..nervous import learn

        with store.transaction(self.db):
            held, now = store.get(self.db, opportunity_id), self.now
            if held["state"] != "active" or _retention(self.db, opportunity_id) or process.standing(self.db, held, now):
                return
            skill = held["decided_by"].removeprefix("skill:")
            lineage, (version, rule) = process._skill(self.db, skill)["lineage"], self.version("retention", "due")
            after = rules.retest_days(rule, **learn.record_of(self.db, lineage, now)) * DAY
            methods.made_with(self.db, skill, "retention", "due", version)
            forecasts.commit(self.db, kind="hypothesis", subject=skill, check_word="delayed_success", now=now,
                             due_at=now + after, expires_at=now + after + RETEST_KEEP,
                             probability=planner.success("settle", self.outcomes()), inputs={"after_s": int(after)},
                             version=rule, opportunity_id=opportunity_id)
            process.queue_step(self.db, opportunity_id, "settle", now, not_before=now + after,
                               subject=lineage)

    def outcomes(self, until: float = float("inf")) -> dict:
        """{step kind: (forecasts that came true, failed)}: a closed opportunity's failed steps are gone, these are not.
        `until`: as it was known then."""
        out = {}
        for f in forecasts.forecasts(self.db, kind="step_choice", state="resolved"):
            if f["resolved_at"] > until:
                continue
            good, bad = out.get(f["choice"], (0, 0))
            out[f["choice"]] = (good + (f["outcome"] == "hit"), bad + (f["outcome"] == "failed"))
        return out

    def times(self, until: float = float("inf")) -> dict:
        runs = {kind: [] for kind in planner.COLD}
        for step in queue.steps(self.db, state="done"):
            spent = step["cost"].get("seconds")
            if step["kind"] in runs and spent is not None and step["finished_at"] <= until:
                runs[step["kind"]].append((spent / max((step["effect"] or {}).get("trials", 1), 1), spent))
        return {kind: planner.timing(kind, found) for kind, found in runs.items()}

    def asked(self, held: dict, at: float | None = None) -> list[dict]:
        """The requests of an opportunity's class, of its project or of none as it is, until `at`."""
        from ..nervous import learn

        ours, at = _of_the_same(self.db, held), self.now if at is None else at
        return [r for r in learn.requests(self.db, held["effect_class"], held["env_class"],
                                          at - planner.DEMAND_DAYS * DAY) if r["at"] <= at and ours(r["id"])]

    def need_at(self, held: dict, at: float) -> dict:
        """rules.Need of an opportunity as it stood then."""
        asked = self.asked(held, at)
        return _need(asked, planner.demand([r["at"] for r in asked], at)["uses_30d"])

    def odds_at(self, held: dict, kind: str, at: float, seed: int) -> dict:
        """planner.odds of a step as they stood then."""
        asked = self.asked(held, at)
        return planner.odds(kind, planner.demand([r["at"] for r in asked], at), planner.worth(asked), self.times(at),
                            self.outcomes(at), seed)

    def figures(self, asked: list[dict], kind: str, times: dict, outcomes: dict) -> dict:
        """What a choice rests on: three estimates, each from its own records, and the score that joins them."""
        wanted, value = planner.demand([r["at"] for r in asked], self.now), planner.worth(asked)
        return {"demand": wanted, "value": value, "timing": times[kind],
                "success": round(planner.success(kind, outcomes), 4),
                "score": planner.score(kind, wanted, value, times, outcomes)}

    def ranked(self, left: float) -> list[dict]:
        """The steps to take, first first, each with the figures it was placed by; `rule`: that of the choice of steps."""
        times, outcomes, found, last, coming = self.times(), self.outcomes(), [], [], []
        rule = self.version("selection", "rank")[1]
        chosen = len(forecasts.forecasts(self.db, kind="step_choice"))
        for step in queue.ready(self.db, self.now):
            if step["kind"] not in EXECUTORS or step["id"] in self.passed_over:
                continue
            if step["kind"] == "research" and not self.may_look():
                continue
            if step["kind"] in LEFT_OUT and LEFT_OUT[step["kind"]] in self.off:
                continue
            held = store.get(self.db, step["opportunity_id"])
            if step["kind"] == "harvest" and not outside.arrived(self.db, held["id"]):
                coming.append(held)
                continue
            if lifecycle.waits(self.db, held, self.now):
                continue
            errors, lost = queue.returns(step)
            if errors >= MOST_ERRORS or lost >= MOST_LOST:
                if held["state"] in vocab.UNDECIDED_STATES:
                    process.close(self.db, held["id"], "rejected", "step_failed" if errors >= MOST_ERRORS else "cut_off",
                                  self.now)
                else:                                   # (the retest of a skill in use is owed: it only waits)
                    queue.put_off(self.db, step["id"], self.now + lifecycle.AGAIN)
                continue
            if step["kind"] in loop.KINDS:              # (after everything else)
                if self.methods and times[step["kind"]]["check_s"] <= left:
                    last.append(_on_methods(step, rule, times, outcomes))
                continue
            asked = self.asked(held)
            why = self.figures(asked, step["kind"], times, outcomes)
            seed = hashlib.sha256(":".join(map(str, (self.owner_ref, chosen, held["kind"], held["effect_class"],
                                                     held["env_class"], step["seq"]))).encode()).hexdigest()
            found.append({"rule": rule, "need": _need(asked, why["demand"]["uses_30d"]), "odds": planner.odds(
                step["kind"], why["demand"], why["value"], times, outcomes, int(seed[:12], 16)),
                "id": step["id"], "kind": step["kind"], "since": held["created_at"], "score": why["score"],
                          "check_s": why["timing"]["check_s"], "why": why, "begun": step["intent"] is not None})
        ranked = planner.screen(planner.rank(found, left, rule), self.version("discovery", "rank")[1])
        return self.after_looks(ranked, coming) + last

    def after_looks(self, ranked: list[dict], coming: list[dict]) -> list[dict]:
        """In a Sleep cycle, the steps without the trials that a look for the same may still say something to: one to
        submit or to read among `ranked`, or one of `coming`, whose task runs, while the cycle still waits for its tasks.
        They are there again in the sub-steps after that, whatever the look brought."""
        if self.night is None:
            return ranked
        looks = [self.held(s) for s in ranked if s["kind"] in ("research", "harvest")]
        effects = {outside.effect_of(self.db, o) for o in looks + (coming if self.night.waits() else [])} - {None}
        return [s for s in ranked if s["kind"] != "trial" or outside.effect_of(self.db, self.held(s)) not in effects] \
            if effects else ranked

    def held(self, chosen: dict) -> dict:
        return store.get(self.db, queue.get(self.db, chosen["id"])["opportunity_id"])

    # ---- doing it ----------------------------------------------------------------------------------------------------

    def go(self) -> bool:
        """Do steps while there is time; whether one could go on at once."""
        while True:
            left = self.left()
            found = self.ranked(left if left > 0 else float("inf"))
            if not found:
                return False
            if left <= 0 or time.monotonic() >= self.until:
                return True
            step = found[0]
            if not step["begun"]:
                process.foresee_step(self.db, step["id"], self.now, choice=step["kind"], version=step["rule"],
                                     probability=step["why"]["success"],
                                     inputs=step["why"] | {"left_s": int(left)} | _drawn(step),
                                     expires_at=self.now + CHOICE_KEEP, alternatives=_alternatives(found[1:]))
            of, crossed, before = queue.get(self.db, step["id"])["opportunity_id"], self.crossed(step), self.out["operations"]
            word = self.perform(step)
            if word in ("done", "failed") or self.out["operations"] > before:
                self.out["opportunities"] = list(dict.fromkeys([*self.out["opportunities"], of]))
                self.out["handoffs"] += crossed
            if word == "done":
                self.out["steps"] += 1
            elif word == "unavailable" and self.over():
                return True                         # it gave way to the end of the time, and goes on later
            else:                                   # (busy, refused, stopped or failed: not again in this call)
                self.passed_over.add(step["id"])
            self.queue()

    def crossed(self, chosen: dict) -> bool:
        """Whether this step goes on with what the other mode began: the last begun step of an acquisition, or this very
        step, was the other's. (A retest a month later is not a handoff.)"""
        if chosen["kind"] == "settle" and not chosen["begun"]:
            return False
        of = queue.get(self.db, chosen["id"])["opportunity_id"]
        begun = [s for s in queue.steps(self.db, opportunity_id=of) if s["intent"] is not None]
        return bool(begun) and begun[-1]["mode"] != self.mode

    def perform(self, chosen: dict) -> str:
        do = EXECUTORS[chosen["kind"]]

        def work(step, renew):
            began, operations = time.monotonic(), self.out["operations"]
            result = do.work(self, step, renew)
            return result._replace(cost={"seconds": round(time.monotonic() - began, 3),
                                         "operations": self.out["operations"] - operations})
        return process.perform(
            self.db, chosen["id"], self.holder, self.clock, mode=self.mode, owner_ref=self.owner_ref,
            sleep_step=self.sleep_step, intent=lambda step: do.intent(self, step), probe=lambda step: do.probe(self, step),
            work=work, refuse=lambda step: self.refuse(step, chosen["check_s"]))

    def refuse(self, step: dict, check_s: float):
        from ..nervous import learn

        why = learn.why_not(self.db, self.now)
        if why:
            return why, None
        if self.left() < check_s:
            return "unavailable", None
        self.on_methods = step["kind"] in loop.KINDS
        tried = _tried_by(self, step)
        skill = tried or _reviewed_by(self, step)
        self.size = learn.size(self.db, skill) if skill else 0
        if tried and self.full():                   # (a review may be decided without a trial)
            return "budget", self.tomorrow()
        return ""

    def full(self) -> bool:
        """Whether the day has no room left for one more trial of the step in hand."""
        from ..nervous import learn

        return self.size > 0 and learn.room(self.db, self.day(), self.cap, method=self.on_methods) < self.size

    def barred(self) -> bool:
        """Whether nothing may be learned any more: a request to act came, or a permission went."""
        from ..nervous import learn

        return learn.why_not(self.db, self.now) is not None

    def guard(self, step: dict):
        """Asked inside every transaction of a step's work: the lease is still held, and the day takes the operations."""
        from ..nervous import learn

        def guard(db, operations: int) -> None:
            queue.assert_held(db, step["id"], self.holder)
            if operations:
                learn.charge(db, self.day(), operations, self.cap, method=self.on_methods)
                self.out["operations"] += operations
        return guard

    def stop(self, renew):
        def stop() -> bool:
            renew()
            return self.over() or self.full()
        return stop

    def give_way(self, word: str):
        raise Stopped(*(("budget", self.tomorrow()) if word == "budget" or self.full() else ("unavailable",)))


def _need(asked: list[dict], uses_30d: float) -> dict:
    """The figures of rules.Need."""
    return {"requests": len(asked), "failed": sum(not r["verified"] for r in asked), "uses_30d": uses_30d,
            "carried": sum(bool(r["reflex"]) for r in asked) / max(len(asked), 1)}


def _on_methods(step: dict, rule: str, times: dict, outcomes: dict) -> dict:
    """A step of growth/loop.py as `ranked` gives one: it stands for no request, so it has no score."""
    kind = step["kind"]
    return {"rule": rule, "id": step["id"], "kind": kind, "score": 0.0, "check_s": times[kind]["check_s"],
            "why": {"timing": times[kind], "success": round(planner.success(kind, outcomes), 4), "score": 0.0},
            "begun": step["intent"] is not None}


def _drawn(step: dict) -> dict:
    """What a rule by chance chose by, so that the choice can be worked out again; nothing for the baseline."""
    return {} if step["rule"] == planner.VERSION or "odds" not in step else {
        "drawn": {"score": step["score"]} | step["odds"] | {"value": planner.early(step, step["rule"])}}


def _alternatives(others: list[dict]) -> list:
    return [{"step": f"step:{s['id']}", "kind": s["kind"], "score": s["score"]} for s in others[:SHOWN]] + [
        {"way": "wait", "score": 0}]


def _of_the_same(db, held: dict):
    """Whether an episode is of the project the opportunity is of, or of none as it is."""
    def same(episode_id: str) -> bool:
        project = store.project_of(db, [("episode", episode_id)])
        return (None if project is None else store.project_digest(db, project)) == held["project_digest"]
    return same


def _retention(db, opportunity_id: str) -> dict | None:
    return next((f for f in forecasts.forecasts(db, kind="hypothesis") if f["opportunity_id"] == opportunity_id
                 and f["check_word"] == "delayed_success"), None)


def _made(worker, step) -> tuple[str, int]:
    """(the id of the skill the opportunity built, the trials its steps reported)."""
    made, trials, _ = process._built(worker.db, step["opportunity_id"])
    return made.removeprefix("skill:"), trials


def _tried_by(worker, step) -> str | None:
    """The skill a step tries in the sandbox."""
    if step["kind"] == "trial":
        return _made(worker, step)[0]
    return _retest_of(worker, step)["skill"].removeprefix("skill:") if step["kind"] == "settle" else None


def _reviewed_by(worker, step) -> str | None:
    """The skill a review may try in the sandbox."""
    from ..nervous import learn

    if step["kind"] != "lifecycle":
        return None
    skill = learn.decided_review(worker.db, lifecycle._review(worker, step))["skill_id"]
    return skill if learn.tried(worker.db, skill)["state"] in ("active", "quarantined") else None


# ---- the kinds of step -----------------------------------------------------------------------------------------------

def _nothing_yet(worker, step):
    """The probe of a step whose work changes nothing outside its own completion."""
    return None


def _plan(worker, step, renew) -> Result:
    from ..nervous import learn

    db, now = worker.db, worker.now
    held = store.get(db, step["opportunity_id"])
    if held["kind"] == "composite":
        return _plan_whole(worker, held)
    serving = learn.serving(db, held["environment"], held["effect_class"], held["env_class"])
    times, outcomes = worker.times(), worker.outcomes()
    why = worker.figures(worker.asked(held), "induce", times, outcomes)
    ways = [{"way": "induce", "score": why["score"]}, {"way": "none", "score": 0}]
    if held["kind"] == "atomic" and serving:
        return Result(plan=Plan("reuse", [{"way": "reuse", "skill": f"skill:{serving}"}, *ways], {}, now, {}))
    return Result(plan=Plan(
        "induce", ways, {"checker": "sandbox_post", "collateral": 0} | learn.needed(db), now + PLAN_KEEP,
        {"probability": why["success"], "inputs": why, "version": worker.version("selection", "rank")[1],
         "expires_at": now + CHOICE_KEEP}, _chose(worker),
        parents=[f"skill:{r}" for role, kind, r in store.refs(db, "opportunity", held["id"], "component")],
        predicted={"uses_30d": why["demand"]["uses_30d"], "saved_s": why["value"]["saved_s"]}))


def _chose(worker) -> dict:
    """The versions in force that chose this need and its steps."""
    return {f"{stage}_{slot}": f"method:{worker.version(stage, slot)[0]}"
            for stage, slot in (("discovery", "rank"), ("selection", "rank"))}


def _plan_whole(worker, held: dict) -> Result:
    from ..nervous import learn

    db, now = worker.db, worker.now
    why = worker.figures(worker.asked(held), "compose", worker.times(), worker.outcomes())
    serving, word, parts = learn.combination(db, _lessons(db, held), cover=worker.version("development", "cover")[1])
    ways = [{"way": "compose", "score": why["score"]}, {"way": "none", "score": 0}]
    if serving:
        return Result(plan=Plan("reuse", [{"way": "reuse", "skill": f"skill:{serving}"}, *ways], {}, now, {}))
    if word:
        return Result(state="failed", why=word)
    return Result(plan=Plan(
        "compose", ways, {"checker": "sandbox_post", "collateral": 0} | learn.needed(db), now + PLAN_KEEP,
        {"probability": why["success"], "inputs": why, "version": worker.version("selection", "rank")[1],
         "expires_at": now + CHOICE_KEEP}, _chose(worker),
        parents=[f"skill:{r}" for r in dict.fromkeys(parts)],
        predicted={"uses_30d": why["demand"]["uses_30d"], "saved_s": why["value"]["saved_s"]}))


def _lessons(db, held: dict) -> list[str]:
    return [r for role, kind, r in store.refs(db, "opportunity", held["id"], "evidence") if kind == "episode"]


def _combined(worker, step):
    from ..nervous import learn

    held = store.get(worker.db, step["opportunity_id"])
    found = learn.combined(worker.db, _lessons(worker.db, held), _of_the_same(worker.db, held),
                           cover=worker.version("development", "cover")[1])
    return {"skill": f"skill:{found}"} if found else None


def _compose(worker, step, renew) -> Result:
    from ..nervous import learn

    held = store.get(worker.db, step["opportunity_id"])
    with store.transaction(worker.db):
        version, rule = worker.version("development", "cover")
        skill, word = learn.combine(worker.db, _lessons(worker.db, held), worker.now, worker.guard(step),
                                    _of_the_same(worker.db, held), cover=rule)
        if skill:
            methods.made_with(worker.db, skill, "development", "cover", version)
    if word == "evidence":
        raise Stopped("evidence", worker.tomorrow())
    return Result({"skill": f"skill:{skill}"}) if skill else Result(state="failed", why=word)


def _built(worker, step):
    from ..nervous import learn

    held = store.get(worker.db, step["opportunity_id"])
    found = learn.built(worker.db, held["environment"], held["effect_class"], held["env_class"],
                        _of_the_same(worker.db, held))
    return {"skill": f"skill:{found}"} if found else None


def _induce(worker, step, renew) -> Result:
    from ..nervous import learn

    held = store.get(worker.db, step["opportunity_id"])
    skill, word = learn.build(worker.db, held["environment"], held["effect_class"], held["env_class"], worker.now,
                              worker.guard(step), _of_the_same(worker.db, held))
    return Result({"skill": f"skill:{skill}"}) if skill else Result(state="failed", why=word)


def _reported(worker, step) -> dict:
    from ..nervous import learn

    skill, reported = _made(worker, step)
    return learn.tried(worker.db, skill) | {"new": learn.tried(worker.db, skill)["trials"] - reported}


def _tried(worker, step):
    """An eligible skill was tried to the end; otherwise the work goes on from the trials recorded."""
    stand = _reported(worker, step)
    if stand["state"] != "eligible" or stand["new"] < 1:
        return None
    _hinted(worker, step)
    return {"trials": stand["new"], "undecided": 0}


def _hinted(worker, step) -> None:
    skill, _ = _made(worker, step)
    outside.tried(worker.db, store.get(worker.db, step["opportunity_id"]), skill, _variants(worker, skill))


def _variants(worker, skill: str) -> str:
    """The rule a skill's trials began with, as long as that version was not taken back; else the one in force."""
    version, rule = worker.version("validation", "variants")
    began = methods.get(worker.db, methods.made_with(worker.db, skill, "validation", "variants", version))
    return began["rule"] if began and began["state"] not in ("rejected", "reverted") else rule


def _trial(worker, step, renew) -> Result:
    from ..nervous import learn

    skill, _ = _made(worker, step)
    before = learn.tried(worker.db, skill)["trials"]
    held = store.get(worker.db, step["opportunity_id"])
    word = learn.trial(worker.db, skill, worker.now, db_path=worker.db_path, stop=worker.stop(renew),
                       guard=worker.guard(step), flavours=outside.flavours(worker.db, held),
                       variants=_variants(worker, skill))
    stand = _reported(worker, step)
    _hinted(worker, step)
    worker.out["trials"] += stand["trials"] - before
    if stand["state"] == "retired":
        return Result({"trials": stand["new"]}, "failed", learn.reason(worker.db, skill))
    if word in ("replay_only", "insufficient") or (word == "decided" and stand["new"] < 1):
        return Result({"trials": stand["new"]}, "failed", "insufficient" if word == "decided" else word)
    if stand["new"] < 1:
        worker.give_way(word)
    return Result({"trials": stand["new"], "undecided": int(word != "decided")})


def _promoted(worker, step):
    from ..nervous import learn

    skill, _ = _made(worker, step)
    if learn.tried(worker.db, skill)["state"] != "active":
        return None
    return {"decision": "promote", "reason": "validated", "skill": f"skill:{skill}"}


def _gate(worker, step, renew) -> Result:
    from ..nervous import learn

    if worker.over():
        worker.give_way("stopped")
    skill, _ = _made(worker, step)
    decision, reason = learn.promote(worker.db, skill, worker.now, worker.guard(step), stop=worker.stop(renew))
    if decision in ("stopped", "budget"):
        worker.give_way(decision)
    worker.out["promoted"] += decision == "promote"
    return Result({"decision": decision, "reason": reason, "skill": f"skill:{skill}"})


def _retest_of(worker, step) -> dict:
    """The skill a retest tries and the first variant of it: once written, the same however often the step comes back,
    while that version is in use."""
    from ..nervous import learn

    held = store.get(worker.db, step["opportunity_id"])
    lineage = process._skill(worker.db, held["decided_by"])["lineage"]
    skill = (learn.in_use(worker.db, lineage) or {"id": held["decided_by"].removeprefix("skill:")})["id"]
    if step["intent"] and step["intent"]["skill"] == f"skill:{skill}":
        return step["intent"]
    return {"skill": f"skill:{skill}", "from": learn.unmet(worker.db, skill)}


def _retested(worker, step):
    """The answer the retest has. One whose forecast ran out before anything was tried is made up for by a review."""
    from ..nervous import learn

    made = _retention(worker.db, step["opportunity_id"])
    if not made or made["state"] != "resolved":
        return None
    if made["outcome"] == "unknown" and not made["resolved_ref"]:
        learn.open_review(worker.db, _retest_of(worker, step)["skill"].removeprefix("skill:"), "overdue", worker.now)
    return {"outcome": made["outcome"]}


def _settle(worker, step, renew) -> Result:
    from ..nervous import learn

    known = _retested(worker, step)
    if known:
        return Result(known)
    of = _retest_of(worker, step)
    word = learn.retest(worker.db, of["skill"].removeprefix("skill:"), of["from"], worker.now, db_path=worker.db_path,
                        stop=worker.stop(renew), guard=worker.guard(step))
    if word in ("stopped", "budget"):
        worker.give_way(word)
    outcome = {"held": "hit", "lost": "failed"}.get(word, "unknown")
    with store.transaction(worker.db):
        queue.assert_held(worker.db, step["id"], worker.holder)
        forecasts.resolve(worker.db, _retention(worker.db, step["opportunity_id"])["id"], outcome, worker.now,
                          ref=of["skill"])
        if word == "lost":
            learn.open_review(worker.db, of["skill"].removeprefix("skill:"), "overdue", worker.now)
    return Result({"outcome": outcome})


def _of_skill(worker, step) -> dict:
    skill, reported = _made(worker, step)
    return {"skill": f"skill:{skill}", "reported": reported}


EXECUTORS = {
    "plan": Executor(lambda worker, step: {"compare": 1}, _nothing_yet, _plan),
    "induce": Executor(lambda worker, step: {"build": 1}, _built, _induce),
    "compose": Executor(lambda worker, step: {"build": 1}, _combined, _compose),
    "trial": Executor(_of_skill, _tried, _trial),
    "gate": Executor(_of_skill, _promoted, _gate),
    "settle": Executor(_retest_of, _retested, _settle),
    "research": Executor(lambda worker, step: {"submit": 1}, outside.submitted, outside.submit),
    "harvest": Executor(lambda worker, step: {"read": 1}, _nothing_yet, outside.harvest),
    "lifecycle": Executor(lifecycle.intent, lifecycle.decided, lifecycle.work),
    "challenge": Executor(lambda worker, step: {"propose": 1}, loop.proposed, loop.challenge),
    "compare": Executor(lambda worker, step: {"compare": 1}, loop.compared, loop.compare),
}
