"""`Policy`: the frozen execution policy (routing mode, skills on, verification on, allowed levels, learning on)
(NERVOUS SPEC section 17.3). Only its default is reachable from product entry points: the evaluator passes the other
arms to `runner.run` in its child process.

| Arm | Policy |
|---|---|
| `full` | the default: `routing="learned", skills=True, verify=True, levels=LEVELS, learning=True` |
| `learning_off` | `learning=False` |
| `no_skills` | `skills=False` |
| `no_routing` | `routing="fixed"` |
| `no_verify` | `verify=False` |
| `lowest_level` | `levels=("input",)` |

`levels` is kept in LEVELS order. An episode stores `to_json()`: None for the policy every episode before Day 1 ran
under (`ORIGINAL`, interface `plan`), else the canonical JSON (with `interface` once it is not `plan`).

Day 1 package 5 (UAT-07): `interface` is how the model acts in a files, terminal or service place. `plan` (the
closed plan and the `act` tool, nervous/channels.py) or `typed` (plain tools with their own arguments, each call an
ordinary operation of the loop, and the goal check proposed from the request alone; nervous/typed.py). Owner
decision O-2: the default becomes `typed` only once its gate passes (the change is the one default below).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json

from .vocab import LEVELS

ROUTING_MODES = ("learned", "fixed")
INTERFACES = ("plan", "typed")


@dataclass(frozen=True)
class Policy:
    routing: str = "learned"
    skills: bool = True
    verify: bool = True
    levels: tuple[str, ...] = LEVELS
    learning: bool = True
    interface: str = "plan"

    def __post_init__(self):
        if self.routing not in ROUTING_MODES:
            raise ValueError(f"routing is one of {', '.join(ROUTING_MODES)}")
        if self.interface not in INTERFACES:
            raise ValueError(f"interface is one of {', '.join(INTERFACES)}")
        for name in ("skills", "verify", "learning"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} is a bool")
        levels = tuple(self.levels) if isinstance(self.levels, (tuple, list)) else None
        if not levels or len(set(levels)) != len(levels) or any(lv not in LEVELS for lv in levels):
            raise ValueError(f"levels is a non-empty set of {', '.join(LEVELS)}")
        object.__setattr__(self, "levels", tuple(lv for lv in LEVELS if lv in levels))

    def is_default(self) -> bool:
        return self == DEFAULT

    def to_json(self) -> str | None:
        """None for ORIGINAL, else canonical JSON (the episode's `policy` column); `interface` is written only when it
        is not `plan`, so every policy stored before Day 1 reads back the same."""
        if self == ORIGINAL:
            return None
        data = asdict(self) | {"levels": list(self.levels)}
        if self.interface == "plan":
            del data["interface"]
        return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str | None) -> Policy:
        if text is None:
            return ORIGINAL
        data = json.loads(text)
        if not isinstance(data, dict) or set(data) - {"interface"} != {"routing", "skills", "verify", "levels",
                                                                        "learning"}:
            raise ValueError("a stored policy names exactly routing, skills, verify, levels and learning (and "
                             "interface)")
        return cls(**data)


ORIGINAL = Policy(interface="plan")
# Day 1 package 5, decision O-2: the product acts through the typed interface (its gate: 238/344 with every zero held,
# docs/release/day1-2026-12-16/evidence/actions). A bare Policy() keeps "plan", which the scripted stand-in tests speak.
DEFAULT = Policy(interface="typed")

__all__ = ["DEFAULT", "INTERFACES", "ORIGINAL", "Policy", "ROUTING_MODES"]
