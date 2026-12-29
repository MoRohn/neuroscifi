"""Sleep step bodies and the background pass (NERVOUS SPEC section 14, AMENDMENTS F1; lanes N10 and N11): the night
and background work that makes learning run. Without it nothing in the product induces a skill or tries one.

One pass is these parts, in this order, each bounded by the pass's Budget (seconds, sandbox operations, and a stop
check asked between parts and before every sandbox trial: the owner's activity, quiet, an action task starting, a
cancel of the Sleep cycle):

  sweep     the expiring capture folder (`sidecar.sweep`, settings capture_days / capture_bytes) and the record's caps
            (`record.prune`)
  explore   Discover and Explore (nervous/explore.py, SPEC 14.1 `nervous.explore`; Sleep's sub-step only, never
            in the background pass or a pass run with the default parts, PASS_PARTS): what is least known in the
            granted places, from the record (`explore.discover`, counted as `found`; finding is not doing: a
            background pass that only found writes no record), then, within night_operations operations a UTC day
            (counted from the pass records) and at most half of what a pass with trials has left, read-only practice
            (`observe`) in a copy of a files or terminal place, never the place itself, every operation decided by
            `authority.decide` under the place's grant; stopped before each operation by the pass's budget, an
            action task queued or acting, the stop switch or a revoked grant. With night_operations 0 (the default)
            nothing is practised
  induce    the intent classes with at least skill_k verified, independently checked home episodes (`skills.due`)
            that have a new one since the class was last tried (the pass records say when), ordered by the settings'
            replay_weights over three categories (failure: a failed or unverified episode of the class in the last
            FAILURE_DAYS days; novelty: no skill of the class yet; recency: the newest episodes first), at most
            INDUCE_CLASSES, each through `skills.induce` (which reads home episodes only, AMENDMENTS F2)
  trials    the controlled trials of every proposed skill (`trials.evaluate`: replays of the held-back episodes, then
            sandbox variants of a files skill in a copied folder, never on a real place, until the interval rule
            decides; each sandbox trial is charged its steps as operations against the budget)
  promote   Day 1 package 8 (owner decision 2026-12-17): every eligible skill the learning gate allows
            (instance/learning_gate.py) that passes the validated rule (drawn wholly from home, with sandbox trials) is put
            in use by itself, whatever the promotion setting; nobody is asked. Any other stays eligible, unused
  retire    active skills: the demotion rule again (`live_streak_failed` >= 2, or after 5 uses a Wilson upper bound
            below the floor now in force), and one review `inactive` (nervous/learn.review) opened for a skill unused
            for DECAY_HALF_LIVES x retention_half_life_days, which moves nothing (INACTIVITY_RETIRES); proposed skills: retired `trial_failed` with evidence `insufficient` once
            INSUFFICIENT_NIGHTS distinct UTC days' pass records found it stalled (no trial left to run: its held-back
            episodes replayed and no sandbox possible for its place) - counted from the records, not the clock
  regress   every active skill replayed on its newest source (a failure is counted; the live-failure rules stay what
            demotes an active skill), and an eligible skill replays every other active skill of its class once a new
            one became active (`trials.regression`): a failure retires it `regression_failed`
  routes    the routing statistics decayed by retention_half_life_days (a row untouched for ROUTE_DECAY_AGE or more:
            s and f halve per half-life, the row's updated_at is now; SPEC 12.1's own decay base)
  regulate  `regulation.step` (SPEC 13)
  foresight only while the individual's foresight mode is observe, shadow or active (PREDICTIVE; off, the default:
            the part is not run and leaves no trace in the record, so the pass is what it was): foresight's
            consolidation (`foresight.learn.consolidation_pass`) turns at most PASS_RECORDS resolved decision records,
            highest priority first and stopped by the pass's budget between records, into a candidate version, drops
            the skill exceptions of skills that can no longer be used (`live_skills`), and moves the candidate to
            shadow; it never adopts (only `nsf nervous foresight adopt` does). Its counts join the pass record

The pass writes ONE record: a `decision` event with no task (the existing event log; no new table) whose detail is
{"nervous": {...}}: where it ran, the cycle and sub-step under Sleep, how long, each part's counts, what was skipped
and why, the classes tried, the skills induced (with the replay category that ranked their class), tried, made
eligible, asked about, promoted, demoted, retired, and the stalled ones. Figures, fixed words and record ids only.
A background pass that found nothing to do writes no record (only its hourly counter).

Where it runs:
- Sleep (on for new installations): sub-steps registered in sleep/phases.py
  (SPEC 14.1 with F1), each in the plan only while `present` holds: `nervous.review` (pure, counts only),
  `nervous.induce` (probed: sweep, induce, routes), `nervous.trial.1-3` (probed: one proposed skill each, TRIAL_SECONDS),
  `nervous.promote` (own, subject to the learning gate), `nervous.regress` (probed: retire, regress), `nervous.regulate`
  (own), and `nervous.explore` (probed, phase `discover`, only while night_operations is above 0: explore). A probed
  sub-step's probe is its own pass record (`sleep_probe`).
- Sleep off: `background_pass`, called by the research worker when it idles (webcortex/scheduler.py), at most once per
  BACKGROUND_EVERY seconds (counter BACKGROUND_COUNTER), only with a live grant and readable, unhalted settings, only
  while quiet allows `nervous.consolidate`, never while an action task is queued or acting, bounded by
  BACKGROUND_SECONDS and by `night_operations` sandbox operations (0 by default: replay trials only, as SPEC 14.2
  says), and stopped between parts by the owner's activity. No part starts a model, the vision level, a phone or a
  browser, and none touches the network: a sandbox trial runs file operations in a copied folder.

With no live grant nothing runs and nothing is written (`present` is False: the inert rule).
"""

from __future__ import annotations

import json
import time
from types import MappingProxyType

from .. import background
from ..instance import store
from ..instance.errors import Conflict, NotFound
from . import config, explore, record, regulation, sidecar, skills, trials, vocab

DAY = 86400.0
BACKGROUND_ACTIVITY = "nervous.consolidate"
BACKGROUND_COUNTER = "nervous.background_at"
BACKGROUND_EVERY = 3600.0          # SPEC 14.2: at most one background pass an hour
BACKGROUND_SECONDS = 30.0          # SPEC 14.2: the background pass's time bound
INDUCE_CLASSES = 20                # SPEC 14.1: intent classes induced per night or pass
TRIAL_SECONDS = 60.0               # SPEC 14.1: a Sleep trial sub-step's time
SLEEP_SECONDS = 120.0              # lane N11: a probed Sleep sub-step's time (well inside the lease's 600 s)
OWN_SECONDS = 4.0                  # an own Sleep sub-step stays inside sleep's 5 s step deadline
INSUFFICIENT_NIGHTS = 3            # SPEC 11.3: stalled on 3 distinct nights -> retired (trial_failed, insufficient)
DECAY_HALF_LIVES = 3               # SPEC 14.1: unused for 3 x retention_half_life_days: a review is due (below)
INACTIVITY_RETIRES = False         # CONTINUAL L7 (owner decision D-C4): that time alone moves nothing. True is the rule
#                                    before it: such a skill is retired `decayed` at once, with no review
ROUTE_DECAY_AGE = DAY              # lane N11: a route row younger than this is left for the next pass
FAILURE_DAYS = 14                  # the replay category `failure`: a failed or unverified episode in 14 days
LIST_MOST = 50                     # ids kept per list of a pass record
ACTING = ("queued", "acting")      # an action task in one of these holds every pass
PARTS = vocab.CONSOLIDATE_PARTS
PASS_PARTS = tuple(p for p in PARTS if p != "explore")   # SPEC 14.2's background work; explore is Sleep's
LEARNING_PARTS = ("induce", "trials", "promote")         # CONTINUAL: growth's steps while Rest is on; the rest stays here
STEP_PARTS = MappingProxyType({"nervous.induce": ("sweep", "induce", "routes"),
                               "nervous.trial.1": ("trials",), "nervous.trial.2": ("trials",),
                               "nervous.trial.3": ("trials",), "nervous.promote": ("promote",),
                               "nervous.regress": ("retire", "regress"), "nervous.regulate": ("regulate",),
                               "nervous.explore": ("explore",)})
STEP_SECONDS = MappingProxyType({"nervous.induce": SLEEP_SECONDS, "nervous.trial.1": TRIAL_SECONDS,
                                 "nervous.trial.2": TRIAL_SECONDS, "nervous.trial.3": TRIAL_SECONDS,
                                 "nervous.promote": OWN_SECONDS, "nervous.regress": SLEEP_SECONDS,
                                 "nervous.regulate": OWN_SECONDS, "nervous.explore": SLEEP_SECONDS})
SKIPS = vocab.CONSOLIDATE_SKIPS


# ---- whether anything runs at all -----------------------------------------------------------------------------------

def _granted(db, now: float, environment: str | None = None) -> bool:
    if not record.present(db, "nervous_grants"):
        return False
    sql = "SELECT 1 FROM nervous_grants WHERE revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)"
    params = [now]
    if environment is not None:
        sql += " AND environment=? AND device='home'"
        params.append(environment)
    return db.execute(sql + " LIMIT 1", params).fetchone() is not None


def why_not(db, now: float | None = None) -> str | None:
    """Why nothing of this module runs now (a word of SKIPS), or None: a live grant, readable settings, not halted."""
    now = time.time() if now is None else now
    if not _granted(db, now) or not record.present(db, "nervous_skills"):
        return "no_grant"
    loaded = config.load(db)
    if loaded.problem is not None:
        return "settings_unreadable"
    if loaded.config.halted:
        return "halted"
    return None


def present(db, now: float | None = None) -> bool:
    """SPEC 14.1's `when` of every nervous Sleep sub-step (AMENDMENTS F1 calls it `nervous.active`): at least one
    live grant, readable settings and not halted."""
    return why_not(db, now) is None


active = present


def foresight_on(db) -> bool:
    """Whether the part `foresight` runs: the individual's foresight mode is not `off` (absent reads off)."""
    from ..foresight import config as foresight_config
    return foresight_config.mode(db) != "off"


def live_skills(db) -> list | None:
    """The ids of the skills that may still be used (not retired or rolled back, their steps held): foresight drops the
    exceptions of every other skill. None when the file has no skills table."""
    if not record.present(db, "nervous_skills"):
        return None
    terminal = ",".join("?" * len(vocab.SKILL_TERMINAL))
    return [i for (i,) in db.execute(f"SELECT id FROM nervous_skills WHERE state NOT IN ({terminal}) AND body IS NOT "
                                     "NULL ORDER BY id", vocab.SKILL_TERMINAL)]


def exploring(db, now: float | None = None) -> bool:
    """The `when` of `nervous.explore` (SPEC 14.1): `present`, and night_operations above 0."""
    return present(db, now) and config.load(db).config.night_operations > 0


def validated(db, now: float | None = None) -> bool:
    """The `when` of `nervous.promote`: `present` (Day 1 package 8: learning never waits for an answer)."""
    return present(db, now)


def acting(db) -> bool:
    """Whether an action task is queued or acting (no pass runs beside one)."""
    return db.execute(f"SELECT 1 FROM web_tasks WHERE mode='act' AND status IN ({','.join('?' * len(ACTING))}) "
                      "LIMIT 1", ACTING).fetchone() is not None


class Budget:
    """A pass's bound: `seconds` of wall time, `operations` sandbox operations (None: no count), and `stop()` asked
    between parts and before each sandbox trial. `ledger(n)`: whether the day's shared total takes `n` more operations.
    `why` is the SKIPS word that ended it, once ended."""

    def __init__(self, seconds: float, operations: int | None = None, stop=None, clock=time.monotonic, ledger=None):
        self.ledger = ledger
        self.clock, self.deadline, self.left, self.stop = clock, clock() + seconds, operations, stop
        self.started, self.why, self.spent_operations = clock(), None, False
        self.used = 0

    def over(self) -> bool:
        if self.why is None:
            if self.clock() >= self.deadline:
                self.why = "budget_spent"
            elif self.stop is not None and self.stop():
                self.why = "stopped"
        return self.why is not None

    def operations(self, n: int) -> bool:
        """Charge `n` operations before a sandbox trial; False (nothing charged) when the pass is over or fewer are
        left."""
        if self.over():
            return False
        if (self.left is not None and self.left < n) or (self.ledger is not None and not self.ledger(n)):
            self.spent_operations = True
            return False
        if self.left is not None:
            self.left -= n
        self.used += n
        return True

    def seconds(self) -> float:
        return round(self.clock() - self.started, 3)


# ---- the parts -------------------------------------------------------------------------------------------------------

class _Pass:
    """One pass's state and its record."""

    def __init__(self, db, now: float, budget: Budget, where: str, cfg, *, cycle=None, step=None, db_path=None,
                 only=None):
        self.db, self.now, self.budget, self.where, self.cfg, self.only = db, now, budget, where, cfg, only
        self.db_path = store.database_path(db) if db_path is None else db_path
        self.rec = {"pass": where, "at": now, "parts": {}, "skipped": {}}
        if cycle is not None:
            self.rec |= {"cycle": cycle, "step": step}
        self.lists: dict = {}

    def note(self, name: str, item) -> None:
        held = self.lists.setdefault(name, [])
        if len(held) < LIST_MOST and item not in held:
            held.append(item)

    def run(self, parts) -> dict:
        self.parts = tuple(parts)
        for part in parts:
            if part == "foresight" and not foresight_on(self.db):
                continue                              # off: no trace at all, the record is what it was
            if self.budget.over():
                self.rec["skipped"][part] = self.budget.why
                continue
            self.rec["parts"][part] = getattr(self, "_" + part)()
        return self.finish()

    def finish(self) -> dict:
        self.rec["seconds"] = self.budget.seconds()
        self.rec["operations"] = self.budget.used
        if self.budget.spent_operations:
            self.rec["skipped"].setdefault("sandbox", "operations_spent")
        self.rec |= {k: v for k, v in self.lists.items() if v}
        return self.rec

    def busy(self) -> bool:
        """Whether a background pass did or found anything worth its record: a count above 0, a move, a stop, or a
        skill found stalled that no record of today names stalled yet (a skill only waiting for operations, or
        stalled again on the same day, writes nothing more)."""
        counts = [v for name, part in self.rec["parts"].items() for k, v in part.items()
                  if isinstance(v, int) and (name, k) != ("explore", "found")]
        moved = any(v for k, v in self.lists.items() if k not in ("tried", "stalled"))
        today = record.day_of(self.now)
        known = {i for at, ids in _records(self.db, self.now - DAY, "stalled") if record.day_of(at) == today
                 for i in (ids if isinstance(ids, list) else ())}
        return any(counts) or moved or bool(set(self.lists.get("stalled", ())) - known) or any(
            w in ("stopped", "budget_spent") for w in self.rec["skipped"].values())

    # (a) sweep
    def _sweep(self) -> dict:
        out = {}
        if self.db_path is not None:
            swept = sidecar.sweep(sidecar.folder(self.db_path), self.now, capture_days=self.cfg.capture_days,
                                  capture_bytes=self.cfg.capture_bytes)
            out |= {"expired": swept.get("expired", 0), "over_size": swept.get("over_size", 0)}
        out |= {f"pruned_{k}": v for k, v in record.prune(self.db, self.now, self.cfg).items()}
        return out

    # explore (Discover, then Explore within the night's operations)
    def _explore(self) -> dict:
        found = explore.discover(self.db, self.now, self.cfg, most=explore.DISCOVER_MOST)
        allowance = max(0, self.cfg.night_operations - explore.spent_today(self.db, self.now))
        if self.budget.left is not None:
            allowance = min(allowance, self.budget.left // 2 if "trials" in self.parts else self.budget.left)

        def stop():                    # asked before each operation; `operations` asks the pass's budget and stop
            if acting(self.db):
                return "act_task"
            why = why_not(self.db, self.now)
            if why is not None:
                return why
            return None if self.budget.operations(1) else (self.budget.why or "operations_spent")
        out = explore.practise(self.db, self.now, self.cfg, found["gaps"], db_path=self.db_path,
                               allowance=allowance, stop=stop)
        if out["stopped"] in ("budget_spent", "stopped"):
            self.rec["skipped"]["explore"] = out["stopped"]
        if out["explored"]:
            self.rec["explored"] = out["explored"]
        return {"found": found["found"], "practised": out["practised"], "observed": out["observed"],
                "errors": out["errors"], "refused": out["refused"], "places": out["places"],
                "skipped": out["skipped"]}

    # (b) induce
    def _induce(self) -> dict:
        counts = {"classes": 0, "induced": 0}
        for intent_class, env_class, category in due(self.db, self.now, self.cfg):
            if counts["classes"] >= INDUCE_CLASSES:
                break
            if self.budget.over():
                self.rec["skipped"]["induce"] = self.budget.why
                break
            out = skills.induce(self.db, intent_class, env_class, self.now, self.cfg)
            counts["classes"] += 1
            self.note("classes", [intent_class, env_class, out["word"]])
            for skill_id in [out["skill"], *out.get("more", ())] if out["skill"] is not None else ():
                counts["induced"] += 1
                self.note("induced", [skill_id, category])
        return counts

    # (c) trials, and the owner told of what became eligible
    def _trials(self) -> dict:
        counts = {"skills": 0, "trials": 0, "eligible": 0, "retired": 0, "asked": 0}
        rows = record.skills(self.db, state="proposed")
        rows = sorted((r for r in rows if r["body"] is not None and (self.only is None or r["id"] in self.only)),
                      key=lambda r: (r["created_at"], r["id"]))
        for row in rows:
            if self.budget.over():
                self.rec["skipped"]["trials"] = self.budget.why
                break
            size = len(row["body"]["steps"])
            before = len(record.trials(self.db, row["id"]))
            out = trials.evaluate(self.db, row["id"], self.now, cfg=self.cfg, db_path=self.db_path,
                                  stop=lambda size=size: not self.budget.operations(size))
            ran = len(record.trials(self.db, row["id"])) - before
            counts["skills"] += int(ran > 0)
            counts["trials"] += ran
            self.note("tried", row["id"])
            if out["state"] == "eligible":
                counts["eligible"] += 1
                self.note("eligible", row["id"])
            elif out["state"] == "retired":
                counts["retired"] += 1
                self.note("retired", row["id"])
            elif out["evidence"].get("replay_only") and not self.budget.over():
                self.note("stalled", row["id"])            # nothing left to try: counted for INSUFFICIENT_NIGHTS
        return counts

    # (d) promote
    def _promote(self) -> dict:
        from ..instance import learning_gate as gate
        from . import learn

        def room(_db, operations):         # what a version that replaces one in use must show is tried here
            if operations and not self.budget.operations(operations):
                raise learn.Spent()
        done = []
        for row in sorted(record.skills(self.db, state="eligible"), key=lambda r: (r["created_at"], r["id"])):
            if gate.tier(self.db, gate.skill_change(self.db, row), now=self.now).tier != "automatic" \
                    or not skills.home_only(self.db, row) or (row.get("evidence") or {}).get("replay_only"):
                continue
            if learn.take_over(self.db, row, self.now, room, stop=self.budget.over):
                continue
            try:
                skills.promote(self.db, row["id"], self.now, by="validated")
            except Conflict:
                continue
            done.append(row["id"])
            self.note("promoted", row["id"])
        return {"promoted": len(done)}

    # (e) demotion, decay, insufficient
    def _retire(self) -> dict:
        counts = {"demoted": 0, "decayed": 0, "insufficient": 0}
        for row in record.skills(self.db, state="active"):
            uses = row["live_passed"] + row["live_failed"]
            if row["live_streak_failed"] >= skills.DEMOTE_STREAK or (
                    uses >= skills.DEMOTE_USES
                    and trials.wilson_upper(row["live_passed"], uses) < self.cfg.promotion_floor):
                try:
                    skills.demote(self.db, row["id"], self.now, reason="live_failure", restore=True)
                except Conflict:
                    continue
                counts["demoted"] += 1
                self.note("demoted", row["id"])
                continue
            last = self.db.execute("SELECT max(finished_at) FROM nervous_episodes WHERE skill_id=?",
                                   (row["id"],)).fetchone()[0]
            unused = self.now - max(last or 0.0, row["state_at"])
            idle = DECAY_HALF_LIVES * self.cfg.retention_half_life_days * DAY
            if unused >= idle and not INACTIVITY_RETIRES:
                if self._review_idle(row["id"], idle):
                    counts["inactive"] = counts.get("inactive", 0) + 1
                    self.note("inactive", row["id"])
            elif unused >= idle:
                with record.transaction(self.db):
                    ledger = record.add_ledger(self.db, change=skills.change_words(row),
                                               evidence=skills.evidence_of(row) | {"unused_days": int(unused // DAY)},
                                               decision="revert", decided_by="gate", now=self.now)
                    record.move_skill(self.db, row["id"], "active", "retired", "decayed", self.now, ledger_id=ledger)
                    skills.set_aside_built_on(self.db, self.now)
                counts["decayed"] += 1
                self.note("decayed", row["id"])
        nights = stalled_nights(self.db, self.now, set(self.lists.get("stalled", ())))
        for skill_id, days in sorted(nights.items()):
            if len(days) < INSUFFICIENT_NIGHTS:
                continue
            row = record.skill(self.db, skill_id)
            if row is None or row["state"] != "proposed":
                continue
            with record.transaction(self.db):
                record.count_skill(self.db, skill_id, self.now, evidence=(row["evidence"] or {}) | {
                    "insufficient": 1, "nights": len(days)})
                record.move_skill(self.db, skill_id, "proposed", "retired", "trial_failed", self.now)
            counts["insufficient"] += 1
            self.note("insufficient", skill_id)
        return counts

    def _review_idle(self, skill_id: str, idle: float) -> bool:
        """Open a review of an idle skill, once in each such stretch of time, and not while another is due."""
        if not record.present(self.db, "nervous_reviews"):
            return False
        held = record.reviews(self.db, skill_id=skill_id)
        if any(r["state"] == "due" or r["trigger_word"] == "inactive" and r["opened_at"] > self.now - idle for r in held):
            return False
        record.add_review(self.db, skill_id, "inactive", self.now)
        return True

    # regress
    def _regress(self) -> dict:
        counts = {"replayed": 0, "failed": 0, "eligible_checked": 0, "regression_failed": 0}
        for row in record.skills(self.db, state="active"):
            if self.budget.over():
                self.rec["skipped"]["regress"] = self.budget.why
                return counts
            newest = next((e for e in (row["body"] or {}).get("sources", ())
                           if record.episode(self.db, e) is not None), None)
            if newest is None:
                continue
            counts["replayed"] += 1
            if not trials.replay(self.db, row["body"], newest)[0]:
                counts["failed"] += 1
                self.note("replay_failed", row["id"])
        for row in record.skills(self.db, state="eligible"):
            if self.budget.over():
                self.rec["skipped"]["regress"] = self.budget.why
                break
            newest_active = self.db.execute(
                "SELECT max(state_at) FROM nervous_skills WHERE state='active' AND env_class=? AND lineage<>?",
                (row["env_class"], row["lineage"])).fetchone()[0]
            last = self.db.execute("SELECT max(at) FROM nervous_trials WHERE skill_id=? AND kind='regression'",
                                   (row["id"],)).fetchone()[0]
            if newest_active is None or (last is not None and last >= newest_active):
                continue
            counts["eligible_checked"] += 1
            if trials.regression(self.db, row, self.now):
                try:
                    record.move_skill(self.db, row["id"], "eligible", "retired", "regression_failed", self.now)
                except (Conflict, NotFound):
                    continue
                counts["regression_failed"] += 1
                self.note("retired", row["id"])
        return counts

    # (f) routes
    def _routes(self) -> dict:
        half = self.cfg.retention_half_life_days * DAY
        columns = record.ROUTE_KEY + record.ROUTE_VALUES
        rows = self.db.execute(f"SELECT {', '.join(columns)} FROM nervous_routes WHERE updated_at <= ?",
                               (self.now - ROUTE_DECAY_AGE,)).fetchall()
        with record.transaction(self.db):
            for r in rows:
                row = dict(zip(columns, r))
                factor = 0.5 ** ((self.now - row["updated_at"]) / half)
                record.put_route(self.db, tuple(row[k] for k in record.ROUTE_KEY),
                                 {"s": row["s"] * factor, "f": row["f"] * factor, "n": row["n"],
                                  "latency_ms": row["latency_ms"], "tokens": row["tokens"], "updated_at": self.now})
        return {"decayed": len(rows)}

    # (g) regulate
    def _regulate(self) -> dict:
        out = regulation.step(self.db, self.now)
        counts = {"settled": len(out["settled"]), "reverted": len(out["reverted"]) + sum(
            1 for s in out["settled"] if s["state"] == "reverted"), "changed": int(out["change"] is not None)}
        self.rec["regulation"] = out["word"]
        if out["change"] is not None:
            self.note("policies", out["change"]["policy"])
        return counts

    # (h) foresight
    def _foresight(self) -> dict:
        from ..foresight import learn as foresight_learn
        out = foresight_learn.consolidation_pass(self.db, self.now, live_skills=live_skills(self.db),
                                                 stop=self.budget.over)
        if out["stopped"]:
            self.rec["skipped"]["foresight"] = self.budget.why
        return {k: out[k] for k in foresight_learn.PASS_KEYS}


# ---- what is due -----------------------------------------------------------------------------------------------------

def _records(db, since: float, path: str):
    """(created_at, the value at `path` of the record) of the pass records since `since`, oldest first."""
    for at, text in db.execute("SELECT created_at, detail FROM web_events WHERE kind='decision' AND task_id IS NULL "
                               f"AND created_at>=? AND json_extract(detail,'$.nervous.{path}') IS NOT NULL "
                               "ORDER BY created_at, id", (since,)):
        try:
            yield at, json.loads(text)["nervous"][path]
        except (ValueError, KeyError, TypeError):
            continue


def due(db, now: float, cfg) -> list[tuple[str, str, str]]:
    """(intent_class, env_class, replay category) of the classes `skills.due` names that have a qualifying episode
    finished after the class was last tried (pass records), best first by the replay weights."""
    pairs = skills.due(db, cfg)
    if not pairs:
        return []
    tried = {}
    for at, classes in _records(db, 0.0, "classes"):
        for item in classes:
            if isinstance(item, list) and len(item) == 3:
                tried[(item[0], item[1])] = at
    weights = dict(cfg.replay_weights)
    rows = []
    for intent_class, env_class in pairs:
        newest = db.execute(
            "SELECT max(finished_at) FROM nervous_episodes WHERE intent_class=? AND env_class=? AND outcome='verified' "
            "AND channel=? AND reflex=0 AND device='home'", (intent_class, env_class, skills.SOURCE_CHANNEL)).fetchone()[0]
        if newest is None or ((intent_class, env_class) in tried and newest <= tried[(intent_class, env_class)]):
            continue
        failed = db.execute("SELECT 1 FROM nervous_episodes WHERE intent_class=? AND env_class=? AND outcome IN "
                            "('failed','unverified') AND finished_at>=? LIMIT 1",
                            (intent_class, env_class, now - FAILURE_DAYS * DAY)).fetchone() is not None
        novel = db.execute("SELECT 1 FROM nervous_skills WHERE intent_class=? AND env_class=? LIMIT 1",
                           (intent_class, env_class)).fetchone() is None
        rows.append([intent_class, env_class, newest, float(failed), float(novel)])
    order = sorted(rows, key=lambda r: -r[2])
    for rank, r in enumerate(order):
        r.append(1.0 - rank / (len(order) - 1) if len(order) > 1 else 1.0)
    out = []
    for intent_class, env_class, newest, failed, novel, recent in rows:
        parts = {"failure": weights["failure"] * failed, "novelty": weights["novelty"] * novel,
                 "recency": weights["recency"] * recent}
        category = max(config.REPLAY_KEYS, key=lambda k: (parts[k], -config.REPLAY_KEYS.index(k)))
        out.append((-sum(parts.values()), -newest, intent_class, env_class, category if parts[category] else "recency"))
    return [(ic, ec, cat) for _s, _n, ic, ec, cat in sorted(out)]


def stalled_nights(db, now: float, tonight=()) -> dict:
    """{proposed skill id: the UTC days whose pass records found it stalled}, tonight's (`tonight`: found stalled by
    the pass under way) included."""
    proposed = {r["id"]: r["created_at"] for r in record.skills(db, state="proposed")}
    if not proposed:
        return {}
    out: dict = {}
    for at, ids in _records(db, min(proposed.values()), "stalled"):
        for skill_id in ids if isinstance(ids, list) else ():
            if skill_id in proposed:
                out.setdefault(skill_id, set()).add(record.day_of(at))
    for skill_id in tonight:
        if skill_id in proposed:
            out.setdefault(skill_id, set()).add(record.day_of(now))
    return out


# ---- the record --------------------------------------------------------------------------------------------------------

def _write(db, now: float, rec: dict) -> None:
    from ..webcortex import state
    with record.transaction(db):
        state.log_event(db, None, "decision", {"nervous": rec}, now)


def last_pass(db) -> dict | None:
    """The newest pass record, or None."""
    row = db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
                     "json_extract(detail,'$.nervous.pass') IS NOT NULL ORDER BY created_at DESC, id DESC "
                     "LIMIT 1").fetchone()
    return None if row is None else json.loads(row[0])["nervous"]


# ---- the background pass (Sleep off) -----------------------------------------------------------------------------------

def run_pass(db, now: float, budget: Budget, *, parts=PASS_PARTS, where="background", cfg=None, db_path=None,
             cycle=None, step=None, only=None, write=True) -> dict:
    """One bounded pass over `parts` (in PARTS order) and its record (written unless `write` is False). Idempotent:
    a second pass finds the classes tried, the trials recorded and the moves made. Returns the record."""
    cfg = config.load(db).config if cfg is None else cfg
    run = _Pass(db, now, budget, where, cfg, cycle=cycle, step=step, db_path=db_path, only=only)
    rec = run.run([p for p in PARTS if p in parts])
    rec["wrote"] = bool(write and (where != "background" or run.busy()))
    if rec["wrote"]:
        _write(db, now, {k: v for k, v in rec.items() if k != "wrote"})
    return rec


def background_pass(db, now: float, *, stop=None, clock=time.monotonic, db_path=None, seconds=None, parts=PASS_PARTS,
                    ledger=None) -> dict:
    """SPEC 14.2: the background activity while Sleep is off (the caller, the research worker's idle branch, asks
    Sleep's setting and passes the owner's activity as `stop`). Returns {"ran": bool, "skipped": word, "record"}; with
    no live grant (or damaged or halted settings), with quiet on, within BACKGROUND_EVERY of the last pass, or beside an
    action task nothing is written at all. `parts`, `ledger`: the caller's (rest/work.py `hourly`) while Rest is on."""
    why = why_not(db, now)
    if why is not None:
        return {"ran": False, "skipped": why}
    if not background.allowed(db, "nervous.consolidate")[0]:
        return {"ran": False, "skipped": "quiet"}
    if now - store.counter(db, BACKGROUND_COUNTER) < BACKGROUND_EVERY:
        return {"ran": False, "skipped": "not_due"}
    if acting(db):
        return {"ran": False, "skipped": "act_task"}
    cfg = config.load(db).config
    with store.write(db):
        db.execute("INSERT INTO counters(name, value) VALUES(?, ?) ON CONFLICT(name) DO UPDATE SET "
                   "value=excluded.value", (BACKGROUND_COUNTER, int(now)))

    def halt() -> bool:
        return bool((stop is not None and stop()) or not background.allowed(db, "nervous.consolidate")[0]
                    or acting(db) or not present(db, now))
    budget = Budget(BACKGROUND_SECONDS if seconds is None else seconds, cfg.night_operations, halt, clock, ledger)
    rec = run_pass(db, now, budget, parts=parts, cfg=cfg, db_path=db_path)
    return {"ran": True, "skipped": budget.why, "record": rec}


# ---- the Sleep sub-steps ---------------------------------------------------------------------------------------------

def review(db, now: float) -> dict:
    """`nervous.review` (pure; writes nothing): the action episodes of the last day by outcome, and the refusals."""
    n, done, failed = db.execute("SELECT count(*), coalesce(sum(outcome='verified'),0), coalesce(sum(outcome IN "
                                 "('failed','refused')),0) FROM nervous_episodes WHERE finished_at>=?",
                                 (now - DAY,)).fetchone()
    refused = db.execute("SELECT count(*) FROM nervous_steps WHERE decision='refused' AND at>=?",
                         (now - DAY,)).fetchone()[0]
    return {"n": n, "done": done, "failed": failed, "refused": refused}


def _result(step: str, rec: dict) -> dict:
    """Sleep's step result of a sub-step's pass record (counts only, in sleep's registered words)."""
    parts = rec.get("parts", {})
    if step == "nervous.induce":
        return {"n": parts.get("induce", {}).get("classes", 0), "made": parts.get("induce", {}).get("induced", 0)}
    if step.startswith("nervous.trial."):
        tried = parts.get("trials", {})
        return {"n": tried.get("trials", 0), "done": tried.get("eligible", 0) + tried.get("retired", 0),
                "waiting_for_you": tried.get("asked", 0)}
    if step == "nervous.promote":
        return {"promoted": parts.get("promote", {}).get("promoted", 0)}
    if step == "nervous.regress":
        regress = parts.get("regress", {})
        return {"n": regress.get("replayed", 0) + regress.get("eligible_checked", 0),
                "failed": regress.get("failed", 0) + regress.get("regression_failed", 0)}
    if step == "nervous.explore":
        tried = parts.get("explore", {})
        return {"n": tried.get("practised", 0), "failed": tried.get("errors", 0) + tried.get("refused", 0)}
    if step == "nervous.regulate":
        regulate = parts.get("regulate", {})
        return {"made": regulate.get("changed", 0), "reverted": regulate.get("reverted", 0)}
    return {"n": 0}


def sleep_probe(db, cycle_id: str, step: str) -> dict | None:
    """The probe of a nervous Sleep sub-step: its result when its pass record exists, else None."""
    row = db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
                     "json_extract(detail,'$.nervous.cycle')=? AND json_extract(detail,'$.nervous.step')=? "
                     "ORDER BY id DESC LIMIT 1", (cycle_id, step)).fetchone()
    return None if row is None else _result(step, json.loads(row[0])["nervous"])


def _next_trial_skill(db, now: float, cycle_id: str) -> str | None:
    """The oldest proposed skill whose place is still granted and that no earlier trial sub-step of this cycle
    tried."""
    tried = set()
    for (text,) in db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
                              "json_extract(detail,'$.nervous.cycle')=?", (cycle_id,)):
        tried.update(json.loads(text)["nervous"].get("tried", ()))
    for row in sorted(record.skills(db, state="proposed"), key=lambda r: (r["created_at"], r["id"])):
        if row["id"] not in tried and row["body"] is not None and _granted(db, now, row["environment"]):
            return row["id"]
    return None


def sleep_step(db, cycle_id: str, step: str, now: float, *, stop=None, clock=time.monotonic, without=()) -> dict:
    """The body of a nervous Sleep sub-step (STEP_PARTS) in cycle `cycle_id`: its pass, its record (which its probe
    finds), and Sleep's result. {"skipped": "gate_closed"} (nothing written) once a grant, the settings or a halt
    closed it during the night. `without`: the parts left out, which growth does while Rest is on (sleep/phases.py)."""
    if step == "nervous.review":
        return review(db, now) if present(db, now) else {"skipped": "gate_closed"}
    if step not in STEP_PARTS:
        raise ValueError(f"no nervous sub-step {step}")
    if not present(db, now):
        return {"skipped": "gate_closed"}
    done = sleep_probe(db, cycle_id, step)
    if done is not None:
        return done
    only = None
    if step.startswith("nervous.trial."):
        skill_id = _next_trial_skill(db, now, cycle_id)
        only = {skill_id} if skill_id else set()
    budget = Budget(STEP_SECONDS[step], None, stop, clock)
    rec = run_pass(db, now, budget, parts=[p for p in STEP_PARTS[step] if p not in without], where="sleep",
                   cycle=cycle_id, step=step, only=only)
    return _result(step, rec)


__all__ = ["BACKGROUND_ACTIVITY", "BACKGROUND_COUNTER", "BACKGROUND_EVERY", "BACKGROUND_SECONDS", "Budget",
           "DECAY_HALF_LIVES", "INDUCE_CLASSES", "INSUFFICIENT_NIGHTS", "PARTS", "PASS_PARTS",
           "STEP_PARTS", "TRIAL_SECONDS", "active", "acting", "background_pass", "due", "exploring", "foresight_on",
           "last_pass", "live_skills", "present", "review", "run_pass", "sleep_probe", "sleep_step", "stalled_nights",
           "validated", "why_not"]
