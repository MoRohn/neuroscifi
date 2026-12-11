"""The `Provider` protocol, `Operation`, `Target`, `Effect`, `available_providers(env)` and the provider registry
(NERVOUS SPEC section 9.1, AMENDMENTS A4, A8 and C1).

- A provider module (`nervous/levels/<name>.py`, `nervous/organs/<name>.py`) holds a module-level `PROVIDERS` list of
  factories. A factory carries the provider's `level` and `environments` as attributes (a class with those class
  attributes is one) and is called as `factory(context=context)`, `context` being the runner's services or None.
  A provider module imports optional packages inside its functions, so importing it never fails for a missing extra:
  `available` reports the absence instead.
- There is no directory scan and no import by a computed name. PROVIDER_MODULES is a literal tuple of module names
  (relative to `nervous`), and `providers()` imports each by a literal statement inside the function, in the same
  order. A lane that adds a provider adds its name to the tuple and its import line to `providers()` (N3, N4, N14,
  N13 in that order). At W1 both are empty and `providers()` is `[]`.
- `registry()` maps `(level, environment kind)` to the factories registered for it, in PROVIDER_MODULES order.
  `available_providers(env)` returns the providers whose `available(env)` is None, in LEVELS order, and closes the
  others; `availability(env)` gives every provider with its reason.
- An `Operation` carries what authority decides on (AMENDMENTS A8: `kind`, `level`, `verb`, `how`, `intention`,
  `targets`, `args`, `value_source`, `value_ref`, `needs_network`) and, from section 9.1, the acted-on handle
  `target`, the grounder's deterministic `predicates` and whether it is `idempotent`. Its value is a reference
  (A4): `value_source` is a VALUE_SOURCES word and `value_ref` the parameter, secret or key name, the entity handle,
  or the model's literal text, or a derived reference (lane N18, `derived.parse`); None exactly when the source is
  `none`. A key is a KEYS chord (`valid_key`).
- `ground` is deterministic and returns None when it cannot pick exactly one target (refuse, don't guess). `perform`
  returns an `Effect` whose error is one of EFFECT_ERRORS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Protocol, runtime_checkable

from .. import derived
from ..environments import Environment
from ..intent import Intention
from ..percept import Percept
from ..vocab import (ENVIRONMENT_KINDS, HOW, KEY_MODIFIERS, KEYS, LEVELS, OPERATIONS, STEP_RESULTS, TARGET_KINDS,
                     VALUE_SOURCES, VERBS)

EFFECT_ERRORS = ("timeout", "not_found", "detached", "exit_nonzero", "refused_by_server", "crashed")
MAX_CHORD = 3
PROVIDER_MODULES: tuple[str, ...] = ("levels.cli", "levels.api_mcp", "levels.api_http",
                                     "levels.structure_web", "levels.input_web", "levels.structure_atspi",
                                     "levels.structure_ax", "levels.input_wlr", "levels.input_mac",
                                     "levels.mobile", "organs.mobilerun", "organs.appium", "levels.vision",
                                     "organs.cua")
_HEX12 = re.compile(r"[0-9a-f]{12}")
_NAME = re.compile(r"[A-Za-z0-9_.\-]{1,64}")
MAX_TEXT_VALUE = 2000


def valid_key(chord: str) -> bool:
    """A `press_key` value: KEYS joined by "+", at most three, modifiers first and at most one other key."""
    if not isinstance(chord, str):
        return False
    parts = chord.split("+")
    if not 1 <= len(parts) <= MAX_CHORD or any(p not in KEYS for p in parts):
        return False
    others = [p for p in parts if p not in KEY_MODIFIERS]
    return len(set(parts)) == len(parts) and len(others) <= 1 and (not others or parts[-1] == others[0])


@dataclass(frozen=True)
class Target:
    """A typed target an operation reaches, read by the scope checks."""
    kind: str                            # TARGET_KINDS
    value: str | tuple[str, ...]         # a URL, an absolute path, an argv tuple, a server, application or package

    def __post_init__(self):
        if self.kind not in TARGET_KINDS:
            raise ValueError(f"a target's kind is one of {', '.join(TARGET_KINDS)}")
        if self.kind == "argv":
            if not isinstance(self.value, tuple) or not self.value or any(not isinstance(a, str) for a in self.value):
                raise ValueError("an argv target is a non-empty tuple of strings")
        elif not isinstance(self.value, str) or not self.value:
            raise ValueError("a target's value is a non-empty string")


@dataclass(frozen=True)
class Operation:
    kind: str                            # OPERATIONS[level]
    level: str                           # LEVELS
    verb: str                            # VERBS, the cited intention's
    how: str                             # HOW
    intention: int                       # the cited intention's index
    targets: tuple[Target, ...]          # every URL / path / argv / server / application / package it reaches
    args: dict = field(hash=False)       # redacted form for the record; secrets by reference
    value_source: str = "none"           # VALUE_SOURCES
    value_ref: str | None = None         # the parameter / secret / key name, entity handle, or literal text
    needs_network: bool = False
    target: str | None = None            # the handle acted on (section 9.1)
    predicates: tuple[dict, ...] = ()    # the grounder's deterministic postconditions
    idempotent: bool = False

    def __post_init__(self):
        if self.level not in LEVELS or self.kind not in OPERATIONS[self.level]:
            raise ValueError("an operation's kind is one of OPERATIONS[level]")
        if self.verb not in VERBS or self.how not in HOW:
            raise ValueError("an operation's verb is a VERBS word and its how a HOW word")
        if not isinstance(self.intention, int) or isinstance(self.intention, bool) or self.intention < 0:
            raise ValueError("an operation cites an intention by its index")
        if not isinstance(self.targets, tuple) or any(not isinstance(t, Target) for t in self.targets):
            raise ValueError("targets is a tuple of Target")
        if not isinstance(self.args, dict):
            raise ValueError("args is a dict")
        if self.value_source not in VALUE_SOURCES:
            raise ValueError(f"value_source is one of {', '.join(VALUE_SOURCES)}")
        if (self.value_source == "none") != (self.value_ref is None):
            raise ValueError("value_ref is None exactly when value_source is none")
        ref = self.value_ref
        if self.value_source in ("param", "secret") and not (isinstance(ref, str) and _NAME.fullmatch(ref)):
            raise ValueError("a param or secret value names it")
        if self.value_source == "entity" and not (isinstance(ref, str) and _HEX12.fullmatch(ref)):
            raise ValueError("an entity value names a handle")
        if self.value_source == "key" and not valid_key(ref):
            raise ValueError("a key value is a chord of KEYS")
        if self.value_source == "derived" and derived.parse(ref) is None and derived.parse_content(ref) is None:
            raise ValueError("a derived value names one of DERIVED_TRANSFORMS or DERIVED_CONTENT")
        if self.value_source == "text" and not (isinstance(ref, str) and len(ref) <= MAX_TEXT_VALUE):
            raise ValueError(f"a text value is at most {MAX_TEXT_VALUE} characters")
        if not isinstance(self.needs_network, bool) or not isinstance(self.idempotent, bool):
            raise ValueError("needs_network and idempotent are bools")
        if self.target is not None and not (isinstance(self.target, str) and _HEX12.fullmatch(self.target)):
            raise ValueError("target is a handle or None")
        if not isinstance(self.predicates, tuple) or any(not isinstance(p, dict) for p in self.predicates):
            raise ValueError("predicates is a tuple of dicts")


@dataclass(frozen=True)
class Effect:
    result: str                          # STEP_RESULTS
    error: str | None                    # EFFECT_ERRORS
    ms: int
    facts: dict = field(default_factory=dict, hash=False)   # e.g. {"exit_status": 0}
    undo: dict | None = field(default=None, hash=False)     # rollback note (section 6.3)

    def __post_init__(self):
        if self.result not in STEP_RESULTS:
            raise ValueError(f"an effect's result is one of {', '.join(STEP_RESULTS)}")
        if self.error is not None and self.error not in EFFECT_ERRORS:
            raise ValueError(f"an effect's error is one of {', '.join(EFFECT_ERRORS)}")
        if self.result == "error" and self.error is None:
            raise ValueError("an error effect names its error")
        if not isinstance(self.ms, int) or isinstance(self.ms, bool) or self.ms < 0:
            raise ValueError("ms is an integer >= 0")
        if not isinstance(self.facts, dict) or (self.undo is not None and not isinstance(self.undo, dict)):
            raise ValueError("facts is a dict and undo a dict or None")


@runtime_checkable
class Provider(Protocol):
    level: str
    environments: tuple[str, ...]

    def available(self, env: Environment) -> str | None: ...

    def perceive(self, env: Environment) -> Percept: ...

    def ground(self, intention: Intention, how: str, target: str | None, value: str | None,
               percept: Percept) -> Operation | None: ...

    def perform(self, op: Operation, env: Environment, *, stop) -> Effect: ...

    def close(self) -> None: ...


def providers() -> list:
    """Every factory of every module of PROVIDER_MODULES, in that order. Each module is imported by a literal
    statement here, one line per module (for example `from . import cli as _cli` then `modules.append(_cli)`)."""
    modules: list = []
    from . import cli as _cli
    modules.append(_cli)
    from . import api_mcp as _api_mcp
    modules.append(_api_mcp)
    from . import api_http as _api_http
    modules.append(_api_http)
    from . import structure_web as _structure_web
    modules.append(_structure_web)
    from . import input_web as _input_web
    modules.append(_input_web)
    from . import structure_atspi as _structure_atspi
    modules.append(_structure_atspi)
    from . import structure_ax as _structure_ax
    modules.append(_structure_ax)
    from . import input_wlr as _input_wlr
    modules.append(_input_wlr)
    from . import input_mac as _input_mac
    modules.append(_input_mac)
    from . import mobile as _mobile
    modules.append(_mobile)
    from ..organs import mobilerun as _mobilerun
    modules.append(_mobilerun)
    from ..organs import appium as _appium
    modules.append(_appium)
    from . import vision as _vision
    modules.append(_vision)
    from ..organs import cua as _cua
    modules.append(_cua)
    found = []
    for module in modules:
        found.extend(module.PROVIDERS)
    return found


def _check_factory(factory) -> None:
    level = getattr(factory, "level", None)
    kinds = getattr(factory, "environments", None)
    if not callable(factory) or level not in LEVELS or not isinstance(kinds, tuple) or not kinds \
            or any(k not in ENVIRONMENT_KINDS for k in kinds):
        raise ValueError(f"provider factory {factory!r} needs a LEVELS level and ENVIRONMENT_KINDS environments")


def registry(factories=None) -> dict:
    """(level, environment kind) -> tuple of factories, from `providers()` (or the given factories)."""
    table: dict = {}
    for factory in providers() if factories is None else factories:
        _check_factory(factory)
        for kind in factory.environments:
            table.setdefault((factory.level, kind), []).append(factory)
    return {key: tuple(value) for key, value in table.items()}


def availability(env: Environment, *, context=None, factories=None) -> list:
    """[(provider, reason or None)] for every provider registered for `env.kind`, in LEVELS order."""
    # --- N13 (SPEC 15.5): a place on an enrolled device is served at home by the mesh's remote provider, which
    # delegates each operation to the device; the device runs its own providers (it passes `factories`).
    if factories is None and env.device != "home":
        from ..mesh import delegate as _delegate
        return _delegate.availability(env, context=context)
    # --- end N13
    table = registry(factories)
    out = []
    for level in LEVELS:
        for factory in table.get((level, env.kind), ()):
            provider = factory(context=context)
            out.append((provider, provider.available(env)))
    return out


def available_providers(env: Environment, *, context=None, factories=None) -> list:
    """The providers whose `available(env)` is None, in LEVELS order; the others are closed."""
    out = []
    for provider, reason in availability(env, context=context, factories=factories):
        if reason is None:
            out.append(provider)
        else:
            provider.close()
    return out


__all__ = ["EFFECT_ERRORS", "Effect", "Environment", "MAX_CHORD", "Operation", "PROVIDER_MODULES", "Provider",
           "Target", "availability", "available_providers", "providers", "registry", "valid_key"]
