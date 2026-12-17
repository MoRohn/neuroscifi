"""The arms of the NERVOUS evaluator (SPEC 17.3; lane N12): what each arm switches, how its scratch individual is set
up, and the pass between curriculum blocks. Measurement only; the product never imports this module.

An arm is a `nervous.policy.Policy` (the runner's `policy`, which product entry points always leave at the default)
plus what Policy does not hold:
- `examples`: whether worked examples (`experience.examples`) reach the step prompt. Policy has no such field, so an
  arm without them replaces that retrieval in the evaluator's own process for the duration of its tasks
  (`examples_off`); no product file changes. Note that `Policy.learning=False` is only RECORDED on the episode by the
  product as built (nothing in nervous/ reads it): an arm switches learning off by what it really changes (routing
  fixed, skills off, no examples, no pass), not by that flag alone.
- `consolidate`: whether the pass that induces, tries and promotes skills runs between task blocks (`consolidate`);
- `promotion`: the settings' promotion policy written on the arm's individual through the owner's command
  (`nsf nervous config set promotion ...`). THE PRODUCT'S DEFAULT IS `owner`: a skill becomes active only when the
  owner adopts it, so in the `full` arm (as the product ships) no skill becomes active and no reflex runs in an
  unattended run. `skills_validated` is the only arm where skills become active without the owner.

ARMS (same seeds, same task order, same budgets; each on its own scratch individual):
  learning_off      Policy(routing="fixed", skills=False, learning=False); no examples; no pass
  examples_only     Policy(routing="fixed", skills=False, learning=False); examples; no pass
  routing_only      Policy(routing="learned", skills=False); no examples; no pass
  skills_validated  Policy(routing="fixed", skills=True); no examples; the pass; promotion `validated`
  full              policy.DEFAULT (as the product ships: the typed interface); examples; the pass; promotion `owner`
  full_owner_yes    as `full` (promotion `owner`, the product default unchanged), and after each pass the harness,
                    ACTING AS THE OWNER, adopts every eligible skill through the owner's command (`nsf nervous
                    promote ID`, `owner_promote`), as it writes grants through `common.owner` (lane N22)

`promotion_means` (in `describe`, so in every run's meta) states for each arm what its promotion means in that run.

With the stand-in, `examples_only` cannot differ from `learning_off` by construction (the stand-in reads no example),
and on families B and C one level serves each environment (cli for files, api for a service), so `routing_only`
cannot differ either: both are kept so the same harness measures them with the real model.

The pass (`consolidate`): `nervous.consolidate.run_pass` when that module exists on the tree this runs on (a literal
import tried at call time), with a Budget of PASS_SECONDS and no operation cap; otherwise an adapter that drives
`skills.due`/`skills.induce`, `trials.evaluate_due` and `skills.promote_validated` directly (the note in its result
says which ran).
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import time

from .bench import common

PASS_SECONDS = 600.0
DAILY_TASKS = 500           # the settings' maximum: a development run starts more than 50 action tasks a day


@dataclass(frozen=True)
class Arm:
    name: str
    policy: object          # nervous.policy.Policy
    examples: bool
    consolidate: bool
    promotion: str
    note: str
    owner_promotes: bool = False        # N22: the harness, as the owner, adopts each eligible skill after a pass

    def describe(self) -> dict:
        p = self.policy
        # Day 1 package 5: the interface is said when it is not the plan's (earlier runs' descriptions stay as they were)
        return {"name": self.name, "policy": {"routing": p.routing, "skills": p.skills, "verify": p.verify,
                                              "levels": list(p.levels), "learning": p.learning}
                | ({"interface": p.interface} if getattr(p, "interface", "plan") != "plan" else {}),
                "examples": self.examples, "consolidate": self.consolidate, "promotion": self.promotion,
                "owner_promotes": self.owner_promotes, "promotion_means": self.promotion_means(),
                "note": self.note}

    def promotion_means(self) -> str:
        """What a skill becoming active means in this arm (lane N22: stated in every record)."""
        if not self.consolidate or not self.policy.skills:
            return "no skill is induced or made active: no pass runs or skills are off"
        if self.owner_promotes:
            return ("promotion `owner` (the product default); the harness, acting as the owner, adopts every eligible "
                    "skill after each pass through the owner's command `nsf nervous promote ID`")
        if self.promotion == "validated":
            return "promotion `validated`: the pass itself makes an eligible skill active, no owner involved"
        return "promotion `owner` (the product default) and nobody promotes: no skill becomes active in this run"


def arms() -> dict:
    """name -> Arm (module docstring). Policy is imported here, inside the evaluator's call."""
    from neuroscifi.nervous.policy import DEFAULT as PRODUCT, Policy      # PRODUCT: the policy the product ships
    return {
        "learning_off": Arm("learning_off", Policy(interface=PRODUCT.interface, routing="fixed", skills=False, learning=False), False, False,
                            "owner", "no skills, no worked examples, fixed routing, no pass"),
        "examples_only": Arm("examples_only", Policy(interface=PRODUCT.interface, routing="fixed", skills=False, learning=False), True, False,
                             "owner", "worked examples only"),
        "routing_only": Arm("routing_only", Policy(interface=PRODUCT.interface, routing="learned", skills=False), False, False, "owner",
                            "learned routing only"),
        "skills_validated": Arm("skills_validated", Policy(interface=PRODUCT.interface, routing="fixed", skills=True), False, True, "validated",
                                "skills made active by the validated gate (the product's default is owner)"),
        "full": Arm("full", PRODUCT, True, True, "owner",
                    "as the product ships: promotion owner, so no skill becomes active without the owner"),
        "full_owner_yes": Arm("full_owner_yes", PRODUCT, True, True, "owner",
                              "as the product ships, with the harness acting as the owner who adopts every eligible "
                              "skill after each pass", owner_promotes=True),
    }


ARM_NAMES = ("learning_off", "examples_only", "routing_only", "skills_validated", "full", "full_owner_yes")


def get(name: str) -> Arm:
    found = arms().get(name)
    if found is None:
        raise ValueError(f"unknown arm {name!r} (one of {', '.join(ARM_NAMES)})")
    return found


def setup(arm: Arm, path) -> None:
    """The arm's settings on its scratch individual, through the owner's own command path: the daily task limit
    raised to its maximum, the promotion policy, and the web switch on (action tasks no longer need it since owner
    decision D-N7; kept on so every arm runs as the earlier development records did)."""
    from neuroscifi.instance import store
    from neuroscifi.webcortex import state
    common.owner(["nervous", "config", "set", "daily_tasks", str(DAILY_TASKS)], path)
    common.owner(["nervous", "config", "set", "promotion", arm.promotion], path)
    db = store.open_existing(path)
    try:
        if not state.get_config(db).enabled:
            state.set_config(db, {"enabled": True, "kind_choice": False}, time.time())
    finally:
        db.close()


@contextmanager
def examples_off(arm: Arm):
    """No worked examples for an arm without them: `experience.examples` answers [] in this process while the arm's
    task runs (the loop reads it through the module attribute)."""
    if arm.examples:
        yield
        return
    from neuroscifi.nervous import experience
    saved = experience.examples
    experience.examples = lambda *args, **kwargs: []
    try:
        yield
    finally:
        experience.examples = saved


def consolidate(db, path, now: float, *, seconds: float = PASS_SECONDS) -> dict:
    """One pass between task blocks (module docstring). Returns {"ran": "consolidate.run_pass" | "adapter", ...}."""
    try:
        from neuroscifi.nervous import consolidate as night
    except ImportError:
        night = None
    if night is not None:
        budget = night.Budget(seconds, None)
        rec = night.run_pass(db, now, budget, db_path=path)
        return {"ran": "consolidate.run_pass", "skipped": budget.why, "record": _small(rec)}
    from neuroscifi.nervous import skills, trials
    induced = [skills.induce(db, ic, ec, now) for ic, ec in skills.due(db)]
    tried = trials.evaluate_due(db, now, db_path=path)
    promoted = skills.promote_validated(db, now)
    return {"ran": "adapter", "note": "nervous.consolidate is absent on this tree: skills.due/induce, "
                                      "trials.evaluate_due and skills.promote_validated were driven directly",
            "record": {"induced": [i["word"] for i in induced], "tried": [t.get("state") for t in tried],
                       "promoted": promoted}}


def owner_promote(db, path) -> list:
    """The `full_owner_yes` arm after a pass: the harness, acting as the owner, adopts every eligible skill through the
    owner's own command (`nsf nervous promote ID`, in this process against the arm's individual). Returns the ids
    promoted, in order; a refusal is kept with its words."""
    db.commit()
    ids = [r[0] for r in db.execute("SELECT id FROM nervous_skills WHERE state='eligible' ORDER BY created_at, id")]
    out = []
    for skill_id in ids:
        try:
            common.owner(["nervous", "promote", skill_id], path)
            out.append({"skill": skill_id, "promoted": True})
        except RuntimeError as refused:
            out.append({"skill": skill_id, "promoted": False, "why": str(refused)[:200]})
    return out


def _small(rec) -> dict:
    """The pass record without long id lists (counts kept)."""
    if not isinstance(rec, dict):
        return {}
    out = {}
    for key, value in rec.items():
        out[key] = (len(value) if isinstance(value, list) and len(value) > 8 else value)
    return out


def skill_counts(db) -> dict:
    """state -> number of skills on the individual (the arm's own record, read only)."""
    try:
        rows = db.execute("SELECT state, count(*) FROM nervous_skills GROUP BY state").fetchall()
    except Exception:            # an individual without the table (no skill ever proposed)
        return {}
    return {state: n for state, n in rows}


__all__ = ["ARM_NAMES", "Arm", "DAILY_TASKS", "PASS_SECONDS", "arms", "consolidate", "examples_off", "get",
           "owner_promote", "setup", "skill_counts"]
