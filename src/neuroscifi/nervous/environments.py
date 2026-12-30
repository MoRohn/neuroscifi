"""`Environment` (kind, id, device, grant), `env_class` (the affordance signature, NERVOUS SPEC section 12.3) and the
workspace paths. Pure.

- An environment's id is `"<kind>:<grant id>"` for `web`, `files` and `terminal`, `"service:<server>"` for an MCP
  server, and the like; `device` is `"home"` or a device digest; `root` is the workspace (files) or cwd (terminal);
  `detail` is the grant's detail (never a secret).
- `env_class = sha256(canonical_json([environment, sorted([role, sorted verbs, bucket(count)] for each (role, verbs)
  group of interactive entities)]))[:16]`, with `bucket(c)` = `"1"`, `"2-4"`, `"5+"`. An interactive entity is one
  with an affordance that names at least one verb. Two applications offering the same kinds of controls in the same
  amounts share a class. `signature` is the feature set (the `[role, verbs, bucket]` triples) kept for routing.
- `within(root, target)`: the realpath rule of section 6.1. `realpath(target)` equals `realpath(root)` or lies under
  it; symlinks are resolved first; a target that does not exist is matched by its resolved parent.
- `workspace(db_path)` is `<db parent>/<db stem>.nervous/workspace`, the default sandbox workspace (D-N1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re

from . import percept
from .vocab import ENVIRONMENT_KINDS

_DIGEST = re.compile(r"[0-9a-f]{16}")       # a device digest: nodes.device_digest, as nervous_grants.device
ROOTED = ("files", "terminal")


@dataclass(frozen=True)
class Environment:
    kind: str                   # ENVIRONMENT_KINDS
    id: str                     # "web:<grant id>", "files:<grant id>", "terminal:<grant id>", "service:<server>", ...
    device: str                 # "home" or a device digest
    grant_id: str
    root: str | None = None     # workspace / cwd for files and terminal
    detail: dict = field(default_factory=dict, hash=False)   # provider-specific, from the grant (no secrets)

    def __post_init__(self):
        if self.kind not in ENVIRONMENT_KINDS:
            raise ValueError(f"unknown environment kind {self.kind!r}")
        if not isinstance(self.id, str) or not self.id:
            raise ValueError("an environment has an id")
        if self.device != "home" and not (isinstance(self.device, str) and _DIGEST.fullmatch(self.device)):
            raise ValueError("a device is 'home' or a device digest")
        if not isinstance(self.grant_id, str) or not self.grant_id:
            raise ValueError("an environment names its grant")
        if self.kind in ROOTED and (not isinstance(self.root, str) or not os.path.isabs(self.root)):
            raise ValueError(f"a {self.kind} environment has an absolute root")
        if self.root is not None and not isinstance(self.root, str):
            raise ValueError("root is a path or None")
        if not isinstance(self.detail, dict):
            raise ValueError("detail is a dict")


def bucket(count: int) -> str:
    return "1" if count <= 1 else "2-4" if count <= 4 else "5+"


def signature(environment: str, entities, affordances) -> list[list]:
    """The `[role, verbs, bucket]` triples of the interactive entities, sorted."""
    roles = {e.h: e.role for e in entities}
    groups: dict[tuple, int] = {}
    for a in affordances:
        if a.verbs and a.h in roles:
            key = (roles[a.h], tuple(sorted(a.verbs)))
            groups[key] = groups.get(key, 0) + 1
    return sorted([role, list(verbs), bucket(n)] for (role, verbs), n in groups.items())


def env_class(environment: str, entities, affordances) -> str:
    """The affordance signature's 16-hex digest (section 12.3)."""
    if environment not in ENVIRONMENT_KINDS:
        raise ValueError(f"unknown environment kind {environment!r}")
    return percept.sha256(percept.canonical_json([environment, signature(environment, entities, affordances)]))[:16]


def class_of(builder: percept.Builder) -> str:
    """The class of the percept a Builder holds, for `Builder.build(env_class=...)`."""
    return env_class(builder.env_kind, builder.entities, builder.affordances)


def within(root: str, target: str) -> bool:
    """The realpath rule: `target` resolves to `root` or under it. A target that does not exist is matched by its
    resolved parent. One that can be no path (a NUL byte, a lone surrogate, no text) is within nothing."""
    try:
        base = os.path.realpath(root)
        path = os.path.join(base, target) if not os.path.isabs(target) else target
        real = os.path.realpath(path)
        if not os.path.lexists(path):
            real = os.path.join(os.path.realpath(os.path.dirname(os.path.normpath(path))), os.path.basename(path))
    except (TypeError, ValueError):
        return False
    return real == base or real.startswith(base.rstrip(os.sep) + os.sep)


def nervous_dir(db_path) -> Path:
    """`<db parent>/<db stem>.nervous`, the sidecar folder beside the individual."""
    path = Path(db_path)
    return path.parent / f"{path.stem}.nervous"


def workspace(db_path) -> Path:
    return nervous_dir(db_path) / "workspace"


def provider_context(db_path) -> dict:
    """The context keys the levels read about where the individual lives (review L6): `db_path`, `sidecar_root`
    (the cli and MCP levels keep captures there and hide it), `root` (the web level's captures and profiles: the
    same folder) and `hide` (the database's folder and the sidecar folder, which no sandbox may show). It carries no
    `decided`: what holds it has decided nothing, so the MCP level starts no server for it."""
    side = str(nervous_dir(db_path))
    return {"db_path": str(db_path), "sidecar_root": side, "root": side,
            "hide": (os.path.dirname(os.path.abspath(str(db_path))), side)}


__all__ = ["Environment", "ROOTED", "bucket", "class_of", "env_class", "nervous_dir", "provider_context", "signature",
           "within", "workspace"]
