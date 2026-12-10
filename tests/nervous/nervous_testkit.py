"""What the nervous record's tests share (lane N2): an individual, a folder to grant, stand-ins for lane N1's
`levels.Operation` and `levels.Environment` with exactly the attributes authority reads (AMENDMENTS A8), a task
context, and `decide` with every availability check answered "available" unless a test says otherwise."""
from dataclasses import dataclass, field

from neuroscifi.instance import store
from neuroscifi.nervous import authority, grants

T0 = 1_800_000_000.0
DAY = 86_400.0
DEVICE = "0123456789abcdef"            # a device digest (16 hex) that is not this machine


def individual(tmp_path, name="i.sqlite"):
    path = tmp_path / name
    return store.create(path, T0), path


@dataclass
class Op:
    """lane N1's levels.Operation, as far as authority reads it."""
    kind: str = "write_file"
    level: str = "cli"
    verb: str = "edit"
    how: str = "write"
    intention: int = 0
    targets: tuple = ()
    args: dict = field(default_factory=dict)
    value_source: str = "none"
    value_ref: object = None
    needs_network: bool = False


@dataclass
class Env:
    """lane N1's levels.Environment, as far as authority reads it."""
    kind: str = "files"
    device: str = "home"
    detail: dict = field(default_factory=dict)


def path(value):
    return {"kind": "path", "value": str(value)}


def url(value):
    return {"kind": "url", "value": value}


def argv(*words):
    return {"kind": "argv", "value": list(words)}


def task(**kw):
    values = {"task_id": "11111111-2222-3333-4444-555555555555", "origin": "cli", "family": None,
              "objective_digest": "0" * 64, "ceiling": "persistent", "intentions": {0: "edit"}}
    values.update(kw)
    return authority.TaskContext(**values)


def available(**kw):
    """decide's keyword arguments with the provider and the sandbox available and no secret held."""
    out = {"level_reason": lambda op, env: None, "sandbox_reason": lambda: None, "secret_names": ()}
    out.update(kw)
    return out


def grant(db, now=T0, **spec):
    """One grant written by the owner's writer; returns its id."""
    return grants.grant(db, spec, now, by="owner_cli")


def decide(db, op, env, now=T0 + 5, the_task=None, **kw):
    return authority.decide(db, the_task or task(), op, env, now, **available(**kw))
