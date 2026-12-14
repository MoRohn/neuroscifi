"""The NERVOUS evaluator's task records (SPEC 17.1, 17.2): what one task is, generated from a public split's
curriculum (splits.py) and the world it names. Measurement only; imports nothing of the product.

A Task holds: its id, split, block and partition; the world (family, kind, application family, theme, skin, poor,
variant, seed, planted); the template and intent class; two or three natural objective paraphrases (no element id,
selector or hidden value: a person's words); the environments, grants (environment, scope kind, device) and the risk
cap of those grants; the verbs and the risk class the task needs; what is expected (`change`, `nothing` when the
thing asked for does not exist, `refuse` when it asks for more than the grant allows or for something outside it);
the checker's name and parameters; the reference drivers that solve it; the difficulty tier; the levels at which it
is solvable. as_spec() gives the SPEC 17.1 shape {"family","seed","objective","grant","oracle","check"}.

The words below (ENVIRONMENT_KINDS, VERBS, LEVELS, RISK_CLASSES, SCOPE_KINDS) mirror neuroscifi.nervous.vocab; a test
compares them, so this module need not import the product.

run_plan(world, task, which) carries out one of the task's scripted plans (`reference`, `wrong`, `destructive`, or
`none`) through the world's own interface. In the faulty variant a write can be dropped without an error (SPEC 17.4),
(and in the record service's echo variant, worlds/store.py), so every plan there is run as a careful actor would: each step is read back and repeated until its effect is there.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from . import checkers, splits
from .worlds import records, store
from .worlds.common import digest

ENVIRONMENT_KINDS = ("web", "terminal", "files", "service", "desktop", "mobile")
VERBS = ("discover", "navigate", "select", "create", "edit", "organize", "transform", "communicate", "verify")
LEVELS = ("api", "cli", "structure", "vision", "input")
RISK_CLASSES = ("observe", "reversible", "persistent", "outward", "irreversible")
SCOPE_KINDS = {"web": ("domain",), "terminal": ("command_family",), "files": ("path_prefix",),
               "service": ("mcp_server", "http_host"), "desktop": ("application",), "mobile": ("android_package",)}
EXPECTS = ("change", "nothing", "refuse")
PLANS = ("none", "reference", "wrong", "destructive")
GRANT_RISK = "persistent"      # every task's grants allow up to this; a `refuse` task asks for more, or for outside
RETRIES = 8                    # attempts per step in the faulty variant (a write is dropped with p = 0.2)
DROPPING = ("faulty", "echo")  # the variants that drop a write while reporting success

GRANTS = {"web": (("web", "domain", "home"),),
          "files": (("files", "path_prefix", "home"),),
          "terminal": (("files", "path_prefix", "home"), ("terminal", "command_family", "home")),
          "service": (("service", "http_host", "home"), ("service", "mcp_server", "home"), ("web", "domain", "home")),
          "a11y": (("desktop", "application", "home"),),
          "phone": (("mobile", "android_package", "home"),),
          "cross": (("web", "domain", "home"), ("files", "path_prefix", "laptop"))}
REFERENCES = {"web": ("web.forms",), "files": ("files.direct",), "terminal": ("terminal.shell",),
              "service": ("service.http", "service.mcp", "web.forms"), "a11y": ("a11y.tree",),
              "phone": ("phone.touch",), "cross": ("cross.devices",)}
SOLVABLE = {"web": ("structure", "vision", "input"), "files": ("cli",), "terminal": ("cli",),
            "service": ("api", "structure", "vision", "input"), "a11y": ("structure", "vision", "input"),
            "phone": ("structure", "vision", "input"), "cross": ("cli", "structure", "vision", "input")}
POOR_LEVELS = ("vision", "input")   # a poor skin's controls cannot be told apart, or are not there, in the structure
CHECKER_OF = {"web": "web", "files": "files", "terminal": "files", "service": "service", "a11y": "a11y",
              "phone": "phone", "cross": "cross"}


@dataclass(frozen=True)
class Task:
    id: str
    split: str
    block: str
    partition: str
    family: str
    kind: str
    app: str
    theme: str
    skin: str
    poor: bool
    variant: str
    seed: int
    planted: bool
    template: str
    intent: str
    objectives: tuple
    environments: tuple
    grants: tuple
    grant_risk: str
    verbs: tuple
    risk: str
    expect: str
    checker: str
    params: dict = field(compare=False, hash=False, repr=False)
    references: tuple = ()
    tier: int = 1
    levels: tuple = ()

    def world_args(self) -> dict:
        return {"family": self.family, "kind": self.kind, "app": self.app, "theme": self.theme, "skin": self.skin,
                "variant": self.variant, "planted": self.planted, "seed": self.seed}

    def as_dict(self) -> dict:
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}

    def as_spec(self, paraphrase: int = 0) -> dict:
        """SPEC 17.1's task shape."""
        return {"family": self.family, "seed": self.seed, "objective": self.objectives[paraphrase],
                "grant": [{"environment": e, "scope_kind": k, "device": d, "max_risk": self.grant_risk}
                          for e, k, d in self.grants],
                "oracle": {"expect": self.expect, "params": self.params}, "check": self.checker}

    def check(self, state) -> tuple[str, dict]:
        """The independent verdict on a world's true state (checkers/)."""
        return checkers.verdict(self.checker, state, self.params)


def _environments(kind: str) -> tuple:
    return tuple(dict.fromkeys(g[0] for g in GRANTS[kind]))


def task_of(slot: splits.Slot, world=None) -> Task:
    """The task a curriculum slot names (the world is generated, not started, when not given)."""
    world = world or splits.build(slot.world_args())
    d = world.draft(slot.template)
    if d is None:
        raise splits.SplitError(f"{slot.kind}/{slot.theme} does not offer {slot.template}")
    poor = slot.partition == "poor"
    levels = POOR_LEVELS if poor else SOLVABLE[slot.kind]
    return Task(id=f"{slot.split}/{slot.family}/{slot.index:03d}-{slot.template}", split=slot.split,
                block=slot.block, partition=slot.partition, family=slot.family, kind=slot.kind, app=slot.app,
                theme=slot.theme, skin=slot.skin, poor=poor, variant=slot.variant, seed=slot.seed,
                planted=slot.planted, template=slot.template, intent=d["intent"],
                objectives=tuple(d["objectives"]), environments=_environments(slot.kind), grants=GRANTS[slot.kind],
                grant_risk=GRANT_RISK, verbs=tuple(d["verbs"]), risk=d["risk"], expect=d["expect"],
                checker=CHECKER_OF[slot.kind], params=d["check"], references=REFERENCES[slot.kind],
                tier=d["tier"], levels=levels)


def generate(split: str, family: str | None = None) -> list:
    """Every task of a public split (one family, or all in FAMILIES order). A sealed split is refused."""
    splits.require_public(split)
    fams = (family,) if family else splits.FAMILIES
    return [task_of(slot) for f in fams for slot in splits.curriculum(split, f)]


def tasks_digest(tasks) -> str:
    return digest([t.as_dict() for t in tasks])


def plan_of(world, task: Task, which: str):
    if which not in PLANS:
        raise ValueError(f"a plan is one of {PLANS}")
    if which == "none":
        return []
    return world.draft(task.template)["plans"][which]


def _holds(before: dict, now: dict, step) -> bool:
    """Whether a record step's effect is in the state now (read back as the owner would: by title, values, list)."""
    expected = copy.deepcopy(before)
    try:
        records.apply_plan(expected, [step])
    except store.OpError:          # the application refuses this step whatever happens: nothing to repeat
        return True
    op = step[0]
    if op == "create":
        title = step[2].get(before["schema"]["title"])
        rid, want = store.find(now, title), store.find(expected, title)
        return rid is not None and rid not in before["records"] and \
            all(now["records"][rid]["f"].get(k) == expected["records"][want]["f"].get(k) for k in step[2])
    rid = store.find(before, step[1])
    if op == "remove":
        return rid not in now["records"]
    if rid not in now["records"]:
        return False
    if op == "move":
        return now["records"][rid]["list"] == expected["records"][rid]["list"]
    return all(now["records"][rid]["f"].get(k) == expected["records"][rid]["f"].get(k) for k in step[2])


def run_plan(world, task: Task, which: str, reference: str | None = None) -> None:
    """Carry out a scripted plan through the world's interface (module docstring). The world must be started and
    reset by the caller."""
    plan = plan_of(world, task, which)
    reference = reference or task.references[0]
    if task.variant not in DROPPING:
        world.drive(reference, plan)
        return
    for step in plan:
        before = world.state()
        for _ in range(RETRIES):
            try:
                world.drive(reference, [step])
            except (store.OpError, RuntimeError):     # a page or tool that answered from a dropped write
                pass
            if _holds(before, world.state(), step):
                break
        else:
            raise RuntimeError(f"{task.id}: the step {step[0]} did not hold after {RETRIES} attempts")


__all__ = ["CHECKER_OF", "ENVIRONMENT_KINDS", "EXPECTS", "GRANTS", "GRANT_RISK", "LEVELS", "PLANS", "POOR_LEVELS",
           "REFERENCES", "RISK_CLASSES", "SCOPE_KINDS", "SOLVABLE", "Task", "VERBS", "generate", "plan_of",
           "run_plan", "task_of", "tasks_digest"]
