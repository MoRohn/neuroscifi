"""Search with reused states in one practice environment, against independent best-of-N (spec RECURSIVE 6 "Search with
reused states", 15.4; the source's design as docs/learning/RESEARCH_ASSESSMENT.md 2.1 takes it from TTT-Discover).

The problem is ONE practice environment (learning/practice.py environment(): pure data with its own truth) and a
policy of `learned-v1` (learning/policy.py numbers). A solution is a sequence of actions: at each decision the policy
would score (a branch point: learned-v1's candidate decided, in a region of learning/rule.py), one of the actions
allowed there; every other day is rules-v1's, as in the product. Its value is the episode's utility under a cost vector
(practice.reward, or another function of the same contract handed in).

Episode lives an environment day by day on an in-memory individual exactly as practice.run does (the simulated
owner's answers, the requested reference revealed at the start of a day, the day's readings, one decision), one day
at a time, so that a decision can be forced (a candidate whose only non-zero number is the forced action's bias is
made active for that day: the action wins wherever it is allowed) and the individual can be copied (branch(): the
sqlite backup API into a new in-memory database). A test holds Episode equal to practice.run record for record.

A STATE is the individual just before a branch point's decision: the stream prefix (the day) and the extra
observations received so far (the reference readings served, the questions asked and answered, the change points
confirmed: the rows of the evidence, pending and changepoints tables). Its digest is the sha256 of those rows' fixed
fields; two action sequences that leave the same rows (an act and a defer write nothing either later decision reads)
reach the same state. A state's assessment is computed ONCE, when it is first reached, and kept by its digest: the
allowed actions, the rollout policy's scores on them, the action it takes, and the copy of the individual. A branch
restarts from that copy (a backup), never from day 0.

The search (search()) keeps an archive of at most `nodes` states (when it is full, the kept state of lowest Q with
nothing left to try there makes room; when there is none such, a new state is not kept). It first lives the episode by the rollout policy
(greedy, deterministic): every branch state it passes is kept with its assessment. Then, while the budget holds the
days left of another episode, it picks the kept state with the largest
    Q(s) + PUCT x spread x P(s) x sqrt(1 + episodes lived) / (1 + N(s))
among those with an action not yet tried there and fewer than `depth` forced actions on their way: Q(s) is the BEST
return of the episodes that passed through s (the source takes the maximum, not the mean), P(s) the rank prior (the
archive ranked by Q, weight 1 / (rank + 1), normalised), N(s) the episodes through s, spread the archive's range of Q
(at least 1, so that the constant means the same at any scale). From a copy of s it forces the untried action that the
rollout policy ranks highest there and lives on to the end by the rollout policy, every new branch state offered to the
archive, the return carried back as a maximum to every kept state on the way. The budget is in simulated decisions
(each day decided is one, rollouts included); copies are counted apart (`reused`: an episode restarted from a kept
state, `transpositions`: a state reached again by another way, found by its digest).

The comparator (best_of_n()) at EQUAL simulated decisions: independent episodes from day 0, the policy sampled at
temperature 1 (practice.run with sample=True), as many as the budget holds.

Both report two numbers apart: the BEST VERIFIED result (the best episode found, lived again from day 0 by its
action sequence and scored by both the reward handed in and learning/verify.py's utility: `verified` only when the
replay gives the same records' score and verify agrees with it) and the TYPICAL success (the mean return of every
episode the method lived: rollouts for the search, the samples for best-of-N). Utilities are per decision (the
episode's total over its days). With `cells` (practice `own`, RECURSIVE R4-B experiments weighted: the parent's cell
on each day of this variant) an episode's return is its utility weighted by the environment's table, each day by the
PARENT's cell (practice.reward's `cells`), times its days, so that every episode is weighed alike; verify's agreement
is still checked on the unweighted total (verify knows no table). Without it, as before.

Novelty words (spec 6): every result says `new_to_this_individual`; agree() makes it `reproduced` when an independent
second run (another seed or method) reaches a best verified result within REPRODUCED_WITHIN of the first's. The two
wider words of NOVELTY exist as values only: nothing in this package sets them (a test holds that), since a wider
claim needs a dated prior-art search and replication outside, done by a person.

Imports nothing of acceptance/: the environments are the product's own generator's.
"""

from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from ..instance import executive, store
from . import features, policy, practice, verify

NOVELTY = ("new_to_this_individual", "reproduced", "new_solution_to_known_task", "candidate_original")
SET_BY_SYSTEM = NOVELTY[:2]         # the only novelty words any code path here sets
PUCT = 1.0                          # the exploration constant of the selection rule
NODES = 64                          # kept states of one search, at most
DEPTH = 6                           # branch points a path fixes below the first, at most
BUDGET = 600                        # simulated decisions of one search or best-of-N by default
REPRODUCED_WITHIN = 0.05            # utility per decision: a second run's best within this of the first's agrees
_HOLD = "keeps its open request"    # learned-v1's reason when it keeps a request open (rule.py): not a choice
_N = features.SIZE
_BIAS = len(policy.ACTIONS) * _N


def forced(action) -> tuple:
    """The numbers whose choice is `action` wherever it is allowed (its bias 1, every other number 0)."""
    p = [0.0] * policy.SIZE
    p[_BIAS + policy.ACTIONS.index(action)] = 1.0
    return policy.check(p)


# ---- one episode, a day at a time ---------------------------------------------------------------------------------------

class Episode:
    """`env` lived day by day under learned-v1 with `params` active (module doc). feed() brings the day's inputs;
    decide() makes its decision (forced, by other numbers, or by the active ones) and returns its record; branch()
    copies the individual. `assist`: a day on which the reference reading drawn ahead for it (or the next one drawn)
    is revealed free, uncharged (the curriculum's assistance; None: none)."""

    def __init__(self, env, params, *, assist=None, _copy=None):
        self.env, self.assist = env, assist
        self.T = env["design"]["horizon"]
        if _copy is not None:
            return
        self.db, self.gap = practice._born(env, policy.check(params))
        self.active = policy.digest(params)
        self.day, self.decisions = 1, 0
        self.seen = sum(len(today) for today in env.get("warmup") or ())      # spec 20.2: the warm-up's readings
        self.confirmed, self.served_ids, self.requests = set(), set(), set()
        self.records, self.choices = [], []
        self.fed = False
        self.served = False

    # -- the copy ---------------------------------------------------------------------------------------------------
    def branch(self) -> "Episode":
        other = Episode(self.env, None, assist=self.assist, _copy=True)
        other.db = store.connect(":memory:")        # the product's connection settings (foreign keys, triggers)
        self.db.backup(other.db)
        other.gap, other.active = self.gap, self.active
        other.day, other.seen, other.decisions = self.day, self.seen, self.decisions
        other.confirmed, other.served_ids, other.requests = set(self.confirmed), set(self.served_ids), set(self.requests)
        other.records, other.choices = [dict(r) for r in self.records], list(self.choices)
        other.fed, other.served = self.fed, self.served
        return other

    def close(self):
        self.db.close()

    @property
    def over(self) -> bool:
        return self.day > self.T

    # -- the day --------------------------------------------------------------------------------------------------------
    def feed(self):
        """The day's inputs before its decision, as practice.run brings them."""
        if self.fed or self.over:
            return
        env, day, db = self.env, self.day, self.db
        base = practice.START + (day - 1) * practice.DAY
        if env["owner"][day - 1]:
            practice._owner_answers(db, env, day, self.confirmed, base + 60)
        open_requests = [r[0] for r in db.execute("SELECT id FROM pending WHERE epoch=? AND resolved_at IS NULL "
                                                  "AND kind='test_reference'", (practice.EPOCH,)).fetchall()]
        reference = env["references"][day - 1]
        self.served = False
        if open_requests and reference is not None:
            practice._observe(db, reference, base + 120)
            self.served_ids.update(open_requests)
            self.served = True
        if self.assist is not None and day == self.assist and not self.served:
            free = next((r for r in env["references"][day - 1:] if r is not None), None)
            if free is not None:
                practice._observe(db, dict(free, id=f"pa-{day}"), base + 150)
        for k, reading in enumerate(env["days"][day - 1]):
            practice._observe(db, reading, base + 3600 + k * 60)
        self.today = len(env["days"][day - 1]) + int(self.served)
        self.seen += self.today
        self.fed = True

    def decide(self, params=None, *, force=None) -> dict:
        """The day's decision: by the numbers of `force`d action, else by `params`, else by the active numbers.
        Returns the day's record (practice.run's form) with "branch" (learned-v1's candidate decided it, and not by
        keeping an open request) and, for a branch, "x", "allowed" and "action"."""
        self.feed()
        db, day = self.db, self.day
        base = practice.START + (day - 1) * practice.DAY
        target = forced(force) if force is not None else params
        if target is not None and policy.digest(target) != self.active:
            practice._activate(db, self.gap, target, base + practice.DAY - 1)
            self.active = policy.digest(target)
        last = db.execute("SELECT coalesce(max(id), 0) FROM pending").fetchone()[0]
        with store.write(db):
            out, assessed = executive._decide(db, practice.EPOCH, practice.START + day * practice.DAY, True, None,
                                              with_assessment=True)
        new = db.execute("SELECT id, kind FROM pending WHERE epoch=? AND id>?", (practice.EPOCH, last)).fetchall()
        questions = sum(1 for _, kind in new if kind in ("ask", "calibrate"))
        self.requests.update(pid for pid, kind in new if kind == "test_reference")
        ended = [pid for pid in out["closed_pending"] + out["expired_pending"]
                 if pid in self.requests and pid not in self.served_ids]
        scored = "learned-v1, candidate" in out["reason"]
        record = {"day": day, "decision": out["decision"], "scored": scored,
                  "scopes": practice._scopes(assessed) if out["decision"] == "act" and assessed else [],
                  "questions": questions, "served": self.served, "unserved": len(ended),
                  "readings": self.today, "seen": self.seen, "branch": False} \
            | practice._situation(db, practice.START + day * practice.DAY)       # the day's cell (spec 20.2)
        if scored and _HOLD not in out["reason"]:
            decision_id = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
            row = db.execute("SELECT features, allowed, action, stratum FROM learning_traces WHERE decision_id=? "
                             "ORDER BY rowid DESC LIMIT 1", (decision_id,)).fetchone()
            if row is not None:
                record |= {"branch": True, "x": tuple(json.loads(row[0])),
                           "allowed": tuple(a for a in policy.ACTIONS if a in json.loads(row[1])), "action": row[2],
                           "stratum": row[3]}
        self.served_ids.update(ended)
        self.records.append(record)
        self.day += 1
        self.decisions += 1
        self.fed = False
        return record

    def finish(self) -> list:
        """The records once the episode is over: a request still open counted unserved on the last day."""
        if not self.over:
            raise ValueError("the episode is not over")
        still = [pid for (pid,) in self.db.execute("SELECT id FROM pending WHERE epoch=? AND resolved_at IS NULL AND "
                                                    "kind='test_reference'", (practice.EPOCH,))
                 if pid not in self.served_ids]
        out = [dict(r) for r in self.records]
        if out:
            out[-1]["unserved"] += len(still)
        return out

    # -- the state ------------------------------------------------------------------------------------------------------
    def digest(self) -> str:
        """The state's digest (module doc): the day and the rows of what was observed, asked and confirmed."""
        db = self.db
        rows = [self.day,
                [r[0] for r in db.execute("SELECT id FROM evidence ORDER BY id")],
                db.execute("SELECT kind, scope, resolved_at IS NULL FROM pending ORDER BY id").fetchall(),
                db.execute("SELECT scope, since_seq, confirmed FROM changepoints ORDER BY id").fetchall()
                if _has(db, "changepoints") else []]
        return hashlib.sha256(json.dumps(rows, separators=(",", ":"), default=list).encode()).hexdigest()


def _has(db, table) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


# ---- scoring ------------------------------------------------------------------------------------------------------------

def verify_input(records, env) -> tuple:
    """(day records, truth) in learning/verify.py's input form, from practice records of `env`."""
    days, truth = [], []
    t = env["truth"]
    for r in records:
        d = r["day"]
        scopes = []
        if r["decision"] == "act":
            for scope, bit, p in r["scopes"]:
                p = min(1.0, max(0.0, p))       # the beliefs' rounding can pass 1 by an ulp
                p_one = p if bit == 1 else 1.0 - p
                scopes.append((scope, p_one, r["seen"] if scope == "mechanism" else 1))
        days.append({"decisions": [(r["decision"], tuple(scopes))], "new_questions": int(r["questions"]),
                     "reference_served": bool(r["served"]), "requests_unserved": int(r["unserved"]),
                     "readings": bool(r["readings"])})
        w = t["w"][d - 1]
        truth.append({"mechanism": w} | {f"camera:{c}": w ^ t["s"][c][d - 1] for c in env["cameras"]})
    return days, truth


def _return(records, env, costs, reward, cells) -> float:
    """An episode's return (module doc): the reward's total, or with `cells` its weighted utility times its days."""
    if cells is None:
        return reward(records, env, costs)["total"]
    return reward(records, env, costs, None, cells)["utility"] * len(records)


def scored(records, env, costs, reward=practice.reward, cells=None) -> dict:
    """The episode's return (module doc) and its total by verify.utility, each also per decision; `raw_utility` the
    reward's unweighted total per decision, which `agree` compares with verify's."""
    raw = reward(records, env, costs)["total"]
    total = raw if cells is None else _return(records, env, costs, reward, cells)
    days, truth = verify_input(records, env)
    checked = verify.utility(days, truth, practice.costs_of(costs))
    n = len(records) or 1
    return {"total": total, "utility": total / n, "verify": checked, "verify_utility": checked / n,
            "raw_utility": raw / n, "agree": math.isclose(raw, checked, rel_tol=1e-9, abs_tol=1e-9)}


def live(env, params, plan=(), *, assist=None) -> list:
    """`env` lived from day 0 with `params`, the decision of each (day, action) of `plan` forced: the records."""
    fixed = dict(plan)
    ep = Episode(env, params, assist=assist)
    try:
        while not ep.over:
            ep.decide(params, force=fixed.get(ep.day))
        return ep.finish()
    finally:
        ep.close()


# ---- the search -----------------------------------------------------------------------------------------------------------

def _prior(scores, allowed) -> dict:
    ranked = sorted(allowed, key=lambda a: (-scores[a], policy.TIE_ORDER.index(a)))
    weights = {a: 1.0 / (i + 1) for i, a in enumerate(ranked)}
    total = sum(weights.values())
    return {a: w / total for a, w in weights.items()}


class _Search:
    def __init__(self, env, params, costs, reward, budget, nodes, depth, c, cells=None):
        self.env, self.params, self.costs, self.reward = env, policy.check(params), costs, reward
        self.cells = cells
        self.budget, self.most, self.depth, self.c = budget, nodes, depth, c
        self.archive, self.spent, self.reused, self.transpositions = {}, 0, 0, 0
        self.returns = []           # (total, plan) of every episode lived to its end

    def total(self, records) -> float:
        return _return(records, self.env, self.costs, self.reward, self.cells)

    def offer(self, snap, record, plan, path):
        """A state reached before a branch point's decision (`record`, decided by the rollout policy): its key, kept
        with its assessment (computed once) while the archive has room; a state kept already is not kept twice."""
        key = snap.digest()
        if key in self.archive:
            self.transpositions += 1
            snap.close()
            return key
        if len(self.archive) >= self.most:          # full: room is made by the worst state nothing is left to try at
            spent = [k for k, n in self.archive.items() if not self.open(n)]
            if not spent:
                snap.close()
                return None
            gone = min(spent, key=lambda k: self.archive[k]["Q"])
            self.archive.pop(gone)["state"].close()
        scores = policy.scores(self.params, record["x"])
        self.archive[key] = {"state": snap, "day": record["day"], "allowed": record["allowed"],
                             "prior": _prior(scores, record["allowed"]), "tried": {record["action"]},
                             "plan": tuple(plan), "path": tuple(path), "Q": -math.inf, "N": 0}
        return key

    def live(self, ep, plan, path, first=None):
        """Live `ep` to its end: `first` forced at its day (when given), then the rollout policy; every branch state
        on the way offered to the archive. The episode's total is carried back to every kept state it passed."""
        passed = []
        while not ep.over:
            if first is not None:
                ep.decide(force=first)
                first = None
            else:
                snap = ep.branch()
                record = ep.decide(self.params)
                if record["branch"]:
                    key = self.offer(snap, record, plan, tuple(path) + tuple(passed))
                    if key is not None:
                        passed.append(key)
                else:
                    snap.close()
            self.spent += 1
        records = ep.finish()
        ep.close()
        total = self.total(records)
        self.returns.append((total, tuple(plan)))
        for key in tuple(path) + tuple(passed):
            if key in self.archive:
                node = self.archive[key]
                node["Q"] = max(node["Q"], total)
                node["N"] += 1
        return total

    def open(self, node) -> bool:
        """Whether a branch may restart from `node`: an action not yet tried there, and room for one more forced
        action on its way."""
        return len(node["plan"]) < self.depth and any(a not in node["tried"] for a in node["allowed"])

    def choose(self):
        """The kept state to branch from (module doc), or None when none is left."""
        open_ = [n for n in self.archive.values() if self.open(n)]
        if not open_:
            return None
        ranked = sorted(self.archive.values(), key=lambda n: -n["Q"])
        weight = {id(n): 1.0 / (i + 1) for i, n in enumerate(ranked)}
        norm = sum(weight.values())
        values = [n["Q"] for n in self.archive.values()]
        spread = max(1.0, max(values) - min(values))
        root = math.sqrt(1 + len(self.returns))
        return max(open_, key=lambda n: (n["Q"] + self.c * spread * weight[id(n)] / norm * root / (1 + n["N"]),
                                         -n["day"]))

    def run(self):
        while True:
            node = self.choose()
            if node is None or self.spent + self.env["design"]["horizon"] - node["day"] + 1 > self.budget:
                return
            action = max((a for a in node["allowed"] if a not in node["tried"]),
                         key=lambda a: (node["prior"][a], -policy.TIE_ORDER.index(a)))
            node["tried"].add(action)
            self.reused += 1
            key = next(k for k, v in self.archive.items() if v is node)
            self.live(node["state"].branch(), node["plan"] + ((node["day"], action),), node["path"] + (key,),
                      first=action)


def search(env, params, *, budget=BUDGET, costs="V1", nodes=NODES, depth=DEPTH, c=PUCT, reward=practice.reward,
           assist=None, cells=None) -> dict:
    """The search with reused states on `env` for `params` (module doc) within `budget` simulated decisions; `cells`
    the parent's cell on each day (module doc)."""
    started = time.process_time()
    s = _Search(env, params, costs, reward, budget, nodes, depth, c, cells)
    if s.spent + env["design"]["horizon"] <= budget:
        s.live(Episode(env, params, assist=assist), (), ())
        s.run()
    for node in s.archive.values():
        node["state"].close()
    return _result(env, params, costs, reward, s.returns, s.spent, started, assist,
                   {"nodes": len(s.archive), "reused": s.reused, "transpositions": s.transpositions}, cells)


def best_of_n(env, params, *, budget=BUDGET, costs="V1", seed=0, reward=practice.reward, cells=None) -> dict:
    """Independent episodes from day 0, the policy sampled at temperature 1, as many as `budget` holds; `cells` the
    parent's cell on each day (module doc)."""
    started = time.process_time()
    cost = env["design"]["horizon"]
    returns, spent, k = [], 0, 0
    while spent + cost <= budget:
        rng = np.random.default_rng([int(seed), k])
        lived = practice.run(env, params, sample=True, rng=rng)
        returns.append((_return(lived["records"], env, costs, reward, cells), ("sample", int(seed), k)))
        spent += lived["counters"]["decisions"]
        k += 1
    return _result(env, params, costs, reward, returns, spent, started, None, {"episodes": k}, cells)


def _replay(env, params, plan, assist):
    if plan and plan[0] == "sample":
        return practice.run(env, params, sample=True, rng=np.random.default_rng([plan[1], plan[2]]))["records"]
    return live(env, params, plan, assist=assist)


def _result(env, params, costs, reward, returns, spent, started, assist, extra, cells=None) -> dict:
    T = env["design"]["horizon"]
    if not returns:
        return {"best": None, "typical": None, "episodes": 0, "decisions": spent, "updates": 0,
                "cpu_seconds": round(time.process_time() - started, 3), "novelty": NOVELTY[0]} | extra
    total, plan = max(returns, key=lambda r: r[0])
    again = scored(_replay(env, params, plan, assist), env, costs, reward, cells)
    best = {"utility": total / T, "total": total, "plan": [list(p) for p in plan] if plan and plan[0] != "sample"
            else list(plan), "verify_utility": again["verify_utility"],
            "verified": math.isclose(again["total"], total, rel_tol=1e-9, abs_tol=1e-9) and again["agree"]}
    return {"best": best, "typical": sum(r[0] for r in returns) / len(returns) / T, "episodes": len(returns),
            "decisions": spent, "updates": 0, "cpu_seconds": round(time.process_time() - started, 3),
            "novelty": NOVELTY[0]} | extra


def agree(first, second) -> dict:
    """`first` with its novelty `reproduced` when the independent `second` run's best verified result lies within
    REPRODUCED_WITHIN of it (both verified); else `first` unchanged."""
    a, b = first.get("best"), second.get("best")
    if a and b and a["verified"] and b["verified"] and abs(a["utility"] - b["utility"]) <= REPRODUCED_WITHIN:
        return dict(first, novelty=NOVELTY[1])
    return first


__all__ = ["BUDGET", "DEPTH", "NODES", "NOVELTY", "PUCT", "REPRODUCED_WITHIN", "SET_BY_SYSTEM", "Episode", "agree",
           "best_of_n", "forced", "live", "scored", "search", "verify_input"]
