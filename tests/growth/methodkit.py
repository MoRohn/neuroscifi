"""Planted histories for the tests of the method loop: what a way of learning did over some months, written as rows, half
of them for the finding of a fault and half held out, and the loop run over them. The faulty rules are registered here
only. Every row is a development case: nothing here says how well anybody learns.

What rests on simulated trials: everything a test says of a comparison of `validation.variants` or `development.cover`
after `plant`, which puts stubs that already know which rule catches which fault in the place of `learn.rehearse`,
`learn.rehearse_whole` and `learn.size_whole`. That is, for those two slots: every fix, break, adoption and rejection, the
cost ratios, what a budget or an interruption leaves of a comparison, and each revert, review and restored copy that
starts from an adoption (test_method_loop.py, test_method_compare.py, test_method_budget.py, test_method_revert.py,
test_method_example.py and the pass of test_growth_protected.py). They show what the loop, the ledgers and the gate
make of such answers, not that a trial gives them. The three other slots run no trial: their cases are judged by the
product's own rules, on planted rows. Real trials: test_method_real.py (a comparison of `validation.variants` to its
verdict, both ways) and the last two tests of test_method_compare.py (single rehearsals). No comparison of
`development.cover` has run on real trials."""
import json
from datetime import timezone

import growthkit as kit
import processkit as pk
from neuroscifi.growth import cases, forecasts, loop, methods, process, queue, rules, steps, view, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate
from neuroscifi.nervous import learn, methods as procedural, trials

DAY = kit.DAY
NOW = kit.T0 + 200 * DAY
COVER, VARIANTS = ("development", "cover"), ("validation", "variants")
RANK, DUE, NEXT = ("discovery", "rank"), ("retention", "due"), ("selection", "rank")


def least_asked(need):
    return -need.requests


def ninety(kept):
    return 90


def lowest(step):
    return -step.score


# slot -> (the name of a rule nobody would admit, what the registry holds for it)
FAULTY = {RANK: ("least_asked", (least_asked,)), COVER: ("weakest", (min, None)), VARIANTS: ("careless", (None, lambda form: False)),
          DUE: ("ninety", (ninety,)), NEXT: ("lowest", (lowest,))}


def register(monkeypatch, slot):
    """Admit the slot's faulty rule, for this test."""
    name, functions = FAULTY[slot]
    table = {RANK: rules.DISCOVERY, DUE: rules.RETENTION, NEXT: rules.SELECTION, COVER: procedural.COVER,
             VARIANTS: procedural.VARIANTS}[slot]
    monkeypatch.setitem(table, name, functions)
    monkeypatch.setitem(vocab.SLOTS, slot, (*vocab.SLOTS[slot], name))
    monkeypatch.setitem(gate.METHODS, name, "A planted fault")
    monkeypatch.setitem(view.RULES, name, "a planted fault")
    if slot in (COVER, VARIANTS):                       # (a lambda and a builtin have no source of their own)
        real = rules.digest
        monkeypatch.setattr(rules, "digest", lambda stage, s, rule, params: "f" * 64 if rule == name else real(
            stage, s, rule, params))
    return name


def put_in_force(db, slot, rule, now=kit.T0):
    """As if adopted before the watch began: the row alone."""
    mid = methods.challenge(db, *slot, rule, {}, basis="1" * 32, design={}, now=now)
    methods.adopt(db, mid, kit.WON, now)
    return mid


class Profile:
    """One individual, its clock, and numbers handed out so that each case falls in the half asked for."""

    def __init__(self, path):
        self.path = path
        self.db = kit.individual(path)
        pk.grant(self.db)
        self.now = NOW
        self.n = 100

    def number(self, slot, held: bool) -> int:
        while True:
            self.n += 1
            if cases.half(self.db, *slot, f"{self.n:016x}") == held:
                return self.n

    def advance(self, *, methods=True, cap=100_000, left=600.0, seconds=120.0, mode="rest", owner_ref=kit.PERIOD,
                holder=kit.OWNER, **kw):
        return steps.advance(self.db, holder=holder, clock=lambda: process.Clock(self.now, self.now, kit.BOOT),
                             left=left if callable(left) else lambda: left, cap=cap, tz=timezone.utc, mode=mode,
                             seconds=seconds, owner_ref=owner_ref, db_path=self.path, methods=methods, **kw)

    def days(self, n, **kw):
        for _ in range(n):
            self.now += DAY
            self.advance(**kw)

    def states(self, slot):
        return [(v["rule"], v["state"]) for v in methods.versions(self.db, *slot)]

    def rule(self, slot):
        return methods.active(self.db, *slot, self.now)[1]

    @property
    def changes(self):
        """The opportunities to change a way of learning, oldest first."""
        return [o for o in reversed(growth.opportunities(self.db, limit=10_000)) if o["kind"] == "method"]

    def reviews(self):
        return self.db.execute("SELECT skill_id, trigger_word, state FROM nervous_reviews ORDER BY rowid").fetchall()


# ---- the rows --------------------------------------------------------------------------------------------------------

def skill(p, n, *, made, state="superseded", reason="superseded_by_version", good=0, bad=0, at=None, version=None, slot=None,
          body=None, planted=None, lineage=None, number=1):
    """A version of a lineage of its own (`n`), or version `number` of `lineage`, with what its uses came to; linked to `version` of `slot`."""
    at = made if at is None else at
    body = body or {"schema": "skill1", "environment": "files", "env_class": kit.CLASS, "intent_class": f"{n:016x}",
                    "verbs": ["organize"], "params": [],
                    "steps": [{"i": 0, "verb": "organize", "level": "cli", "op": "move_path", "expect": []}], "pre": [], "post": [], "uses": [], "sources": [], "held": []}
    kit.write(p.db, "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, "
              "verbs, body, body_digest, support, origin_device, live_passed, live_failed, created_at, state_at, updated_at) "
              "VALUES(?, ?, ?, ?, ?, 'files', ?, ?, '[\"organize\"]', ?, ?, 2, 'home', ?, ?, ?, ?, ?)",
              (kit.skill_id(n), lineage or f"{n:016x}", number, state, reason, kit.CLASS, f"{n:016x}", json.dumps(body), f"{n:064x}", good,
               bad, made, at, at))
    if version:
        with growth.transaction(p.db):
            methods.link(p.db, kit.skill_id(n), *slot, version)
    if planted:
        PLANTED[kit.skill_id(n)] = planted
    return kit.skill_id(n)


def request(p, effect_n, at, *, outcome="verified"):
    p.n_requests = getattr(p, "n_requests", 0) + 1
    n = 1_000_000 + p.n_requests
    kit.write(p.db, "INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
                    "VALUES(?, 'put it there', 'act', 'completed', 'cli', ?, ?)", (kit.task_id(n), at, at))
    kit.write(p.db, "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
              "objective_digest, ceiling, initial_digest, started_at, outcome, channel, finished_at) VALUES(?, ?, 'task', "
              "'home', 'files', ?, ?, '[\"create\"]', ?, 'persistent', ?, ?, ?, ?, ?)",
              (kit.episode_id(n), kit.task_id(n), kit.CLASS, f"{effect_n:016x}", "0" * 64, "1" * 64, at - 5, outcome,
               "independent" if outcome == "verified" else "none", at))
    return kit.episode_id(n)


def opportunity(p, n, at, *, kind="atomic", end="promote", reason="", skill_id=None, methods_=None, asked=2):
    """An acquisition that ended; `end`: promote, or rejected."""
    evidence = [("episode", request(p, n, at - (k + 1) * DAY)) for k in range(asked)]
    oid = kit.opportunity(p.db, evidence, now=at, kind=kind, effect_class=f"{n:016x}")
    kit.walk(p.db, oid, "screened", now=at)
    growth.advance(p.db, oid, "screened", "planned", at, methods=methods_ or {})
    if skill_id:
        growth.add_ref(p.db, "opportunity", oid, "subject", "skill", skill_id)
    if end == "promote":
        kit.walk(p.db, oid, "building", "testing", "gated", now=at)
        growth.decide(p.db, oid, "promote", "validated", at)
        kit.walk(p.db, oid, "active", "lapsed", now=at)
    else:
        growth.decide(p.db, oid, "rejected", reason or "trial_failed", at)
        kit.walk(p.db, oid, "rejected", now=at)
    return oid


def decision(p, n, at, *, chosen, passed, slot=None, version=None, kind="atomic"):
    """One choice of a step: `chosen` and `passed`, each {score, end, later: requests in the two weeks after}."""
    took = {}
    for key, of, number, asked in (("chosen", chosen, n, 2), ("passed", passed, 5_000_000 + n, 3)):
        oid = opportunity(p, number, at, kind=kind, end=of["end"], asked=asked, methods_={"_".join(slot): f"method:{version}"} if version else {})
        took[key] = (oid, queue.add(p.db, oid, "plan", 1, {}, at))
        for k in range(of["later"]):
            request(p, number, at + (k + 1) * DAY)
    forecasts.commit(p.db, kind="step_choice", subject=took["chosen"][1], check_word="step_finished", now=at,
                     expires_at=at + DAY, probability=0.9, inputs={"score": chosen["score"]}, version="fixed_value",
                     alternatives=[{"step": f"step:{took['passed'][1]}", "kind": "plan", "score": passed["score"]},
                                   {"way": "wait", "score": 0}], choice="plan", opportunity_id=took["chosen"][0])
    for _, step in took.values():
        kit.write(p.db, "UPDATE growth_steps SET state='cancelled', finished_at=? WHERE id=?", (at, step))
    return took["chosen"][0]


# ---- one case of each stage ------------------------------------------------------------------------------------------

PLANTED = {}                                            # skill -> what it cannot do; set by `skill`, read by `_run`


def of(p, slot, lost: bool, held: bool, version, *, at=None, planted=None):
    """One case of a slot in the half asked for, made with `version`: the ref of it."""
    at = p.now - 20 * DAY if at is None else at
    n = p.number(slot, held)
    if slot == VARIANTS:
        return "skill", skill(p, n, made=at, at=at + DAY, slot=slot, version=version, planted=planted or (
            "edge" if lost else None), **({"state": "rolled_back", "reason": "live_failure", "good": 1, "bad": 2} if lost
                                          else {"good": 3}))
    if slot == DUE:
        made = at - (40 if lost else 90) * DAY
        sid = skill(p, n, made=made, at=made + (40 if lost else 90) * DAY, slot=slot, version=version, **(
            {"state": "rolled_back", "reason": "live_failure", "good": 8, "bad": 2} if lost else {"good": 9}))
        fid = forecasts.commit(p.db, kind="hypothesis", subject=sid, check_word="delayed_success", now=made,
                               due_at=made + 90 * DAY, expires_at=made + 400 * DAY, probability=0.9,
                               inputs={"after_s": int(90 * DAY)}, version="ninety")
        if lost:                                        # (it failed long before the check it was given)
            kit.write(p.db, "UPDATE nervous_skills SET updated_at=? WHERE id=?", (at, sid))
        else:
            forecasts.resolve(p.db, fid, "hit", made + 90 * DAY)
        return "skill", sid
    if slot == COVER:
        sid = skill(p, n, made=at, slot=slot, version=version, **({"state": "retired", "reason": "trial_failed"} if lost
                                                                  else {"good": 2}))
        oid = opportunity(p, n, at, kind="composite", end="rejected" if lost else "promote", skill_id=sid)
        if lost:
            PLANTED[oid] = "weakest"
        return "opportunity", oid
    if slot == NEXT:                                    # the lower score was taken; it came to nothing, or it did not
        chosen, passed = {"score": 1.0, "end": "rejected" if lost else "promote", "later": 0}, {
            "score": 9.0, "end": "promote", "later": 0}
    else:                                               # what was asked for less often was built first, or it was not
        chosen, passed = {"score": 9.0, "end": "promote", "later": 4}, {"score": 1.0, "end": "promote", "later": 0}
        if lost:
            chosen, passed = passed, chosen
    return "opportunity", decision(p, n, at, chosen=chosen, passed=passed, slot=slot, version=version)


def history(p, slot, version, *, probes=5, losses=10, sound=10, planted_lost=None, **kw):
    """`probes` losses for finding the fault; `losses` and `sound` held out."""
    return {"probes": [of(p, slot, True, False, version, planted=planted_lost, **kw) for _ in range(probes)],
            "losses": [of(p, slot, True, True, version, planted=planted_lost, **kw) for _ in range(losses)],
            "sound": [of(p, slot, False, True, version, **kw) for _ in range(sound)]}


def plant(monkeypatch):
    """What a trial on a copy shows of the planted skills, without a copy: one with the fault "edge" fails under each of
    the awkward names, one with "early" in the first trials of a place that `failed_first` takes first, one with "plain"
    under every admitted rule."""
    PLANTED.clear()
    ran = []

    def rehearse(db, skill_id, v, now, *, db_path, variants):
        ran.append((skill_id, v, variants))
        fault = PLANTED.get(skill_id)
        if fault == "edge":
            return not (variants == "edge_first" and 3 <= v < 3 + len(trials.FLAVOURS))
        if fault == "plain":
            return variants == "careless"
        return not (fault == "early" and variants == "failed_first" and v < 6)

    def rehearse_whole(db, episode_ids, cover, v, now, *, db_path):
        oid = next(o for (o,) in db.execute("SELECT owner_id FROM growth_refs WHERE owner_kind='opportunity' AND ref=?",
                                            (episode_ids[0],)))
        ran.append((oid, v, cover))
        return not (PLANTED.get(oid) == cover and v == 0)
    monkeypatch.setattr(learn, "rehearse", rehearse, raising=False)
    monkeypatch.setattr(learn, "rehearse_whole", rehearse_whole, raising=False)
    monkeypatch.setattr(learn, "size_whole", lambda db, episode_ids, cover: 1, raising=False)
    monkeypatch.setattr(loop, "_ran", ran, raising=False)
    return ran
