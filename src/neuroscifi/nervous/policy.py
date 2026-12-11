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

`levels` is kept in LEVELS order. An episode stores `to_json()`: None for the default, else the canonical JSON.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json

from .vocab import LEVELS

ROUTING_MODES = ("learned", "fixed")


@dataclass(frozen=True)
class Policy:
    routing: str = "learned"
    skills: bool = True
    verify: bool = True
    levels: tuple[str, ...] = LEVELS
    learning: bool = True

    def __post_init__(self):
        if self.routing not in ROUTING_MODES:
            raise ValueError(f"routing is one of {', '.join(ROUTING_MODES)}")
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
        """None for the default policy, else canonical JSON (the episode's `policy` column)."""
        if self.is_default():
            return None
        data = asdict(self) | {"levels": list(self.levels)}
        return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str | None) -> Policy:
        if text is None:
            return DEFAULT
        data = json.loads(text)
        if not isinstance(data, dict) or set(data) != {"routing", "skills", "verify", "levels", "learning"}:
            raise ValueError("a stored policy names exactly routing, skills, verify, levels and learning")
        return cls(**data)


DEFAULT = Policy()

__all__ = ["DEFAULT", "Policy", "ROUTING_MODES"]
