"""Linux AT-SPI reader through `gi.repository.Atspi` (NERVOUS SPEC section 9.4, "AT-SPI").

A `desktop` environment is one application named by its grant (`detail.application`, the scope value of SPEC 6.1:
the accessible application's name, exact). The reader turns that application's accessibility tree into a percept and
acts on it through the tree only (Action and EditableText interfaces); a pointer is never used.

- Tree source: an object with `get_desktop(0)` returning the desktop accessible, as the `Atspi` module has. The
  product uses `gi.repository.Atspi` (imported inside `_atspi`, so importing this module never needs PyGObject); tests
  inject `FakeAtspi` over recorded trees through the context key `atspi`. Nothing else in this module talks to a bus.
- `available(env)`: "the desktop environment needs an application grant" without one; "gi is not installed" when
  PyGObject with Atspi 2.0 cannot be imported in this Python; "the accessibility bus is not running" when the desktop
  cannot be read; "APP is not running" when no child of the desktop has the granted name.
- Percept: the walk from the application, depth <= MAX_DEPTH, nodes <= MAX_NODES, entities <= 400 (when more nodes
  were walked, the interactive and named ones first, then the named, then the rest; kept in tree order; an entity's
  parent is its nearest kept ancestor):
  - role = `get_role_name()` lowercased with spaces turned into `_` (`push button` -> `push_button`);
  - name; value from the Text interface (at most 2000 characters, only for an editable node or a text role) or the
    Value interface; a `password_text` node's text is never read (value None, state `secret`);
  - states from the StateSet mapped onto ENTITY_STATES (`checked`, `editable`, `expanded`, `focused`, `required`,
    `selected` as named; `invalid_entry` -> `invalid`; not `enabled`/`sensitive` -> `disabled`; not `showing` or not
    `visible` -> `hidden`);
  - no box: Wayland gives no global coordinates;
  - affordances: an action named click, press or activate -> `activate`; toggle (or a check box / toggle button /
    radio button / check or radio menu item) -> `toggle`; an editable node -> `enter_text` (levels `structure`, and
    `input` for an editable node, which a keyboard reaches);
  - facts: `application`, and `window` (the name of the application's active frame, window or dialog, else its first).
- Handles: the path from the application node down, each step `(role, name, k)` with `k` the node's index among its
  earlier siblings with the same role and name (SPEC 7.3).
- Operations: `do_action` (the Action interface, by action name in ACTION_ORDER; the first present is used), `set_text`
  (`EditableText.set_text_contents`) and `read`. Every operation's target is `Target("application", name)`. Values
  follow AMENDMENTS A4 (a secret resolved only inside `perform` from the context's `secret` callable).
- `record(node)` turns a live tree into the fixture form tests replay (`tests/nervous/fixtures/atspi/*.json`); the
  host-only recorder `tests/nervous/host/atspi_probe.py` uses it on a throwaway application, never on the owner's.
"""

from __future__ import annotations

import functools
import re
import time

from .. import environments, percept, predicates
from ..vocab import VERB_HOWS
from . import Effect, Operation, Target, valid_key

LEVEL = "structure"
MAX_DEPTH = 30
MAX_NODES = 2000
MAX_TEXT = 2000
ACTION_ORDER = ("click", "press", "activate", "toggle")
TOGGLE_ROLES = ("check_box", "toggle_button", "radio_button", "check_menu_item", "radio_menu_item", "switch")
TEXT_ROLES = ("text", "entry", "spin_button", "password_text", "terminal", "editbar")
VALUE_ROLES = ("slider", "spin_button", "progress_bar", "scroll_bar", "level_bar", "dial")
FRAME_ROLES = ("frame", "window", "dialog", "alert", "file_chooser")
SCHEMA = "nsf.nervous.atspi-tree/1"
_NAMED_STATES = {"checked": "checked", "editable": "editable", "expanded": "expanded", "focused": "focused",
                 "required": "required", "selected": "selected", "invalid_entry": "invalid", "invalid": "invalid"}
_ROLE_CHARS = re.compile(r"[^a-z0-9_.\-]")


def role_word(name) -> str:
    word = _ROLE_CHARS.sub("", str(name or "unknown").strip().lower().replace(" ", "_").replace("-", "_"))
    word = word.lstrip("_.-") or "unknown"
    return word[:64]


def _nick(state) -> str:
    for attribute in ("value_nick", "value_name"):
        value = getattr(state, attribute, None)
        if isinstance(value, str) and value:
            return value.lower().removeprefix("atspi_state_").replace("-", "_")
    return str(state).lower().replace("-", "_")


def state_names(node) -> set[str]:
    try:
        stateset = node.get_state_set()
        return {_nick(s) for s in stateset.get_states()} if stateset is not None else set()
    except Exception:
        return set()


def entity_states(names: set[str], role: str) -> tuple[str, ...]:
    out = {_NAMED_STATES[n] for n in names if n in _NAMED_STATES}
    if names and not ({"enabled", "sensitive"} & names):
        out.add("disabled")
    if names and not ({"showing", "visible"} <= names):
        out.add("hidden")
    if role == "password_text":
        out.add("secret")
    return tuple(sorted(out))


def actions_of(node) -> list[str]:
    try:
        iface = node.get_action_iface()
        if iface is None:
            return []
        return [str(iface.get_action_name(i) or "").lower() for i in range(iface.get_n_actions())]
    except Exception:
        return []


def _editable(node) -> bool:
    try:
        return node.get_editable_text_iface() is not None
    except Exception:
        return False


def _interface_method(obj, interface: str, name: str):
    """`obj.<name>` as the GInterface `interface` defines it. Atspi.Accessible has a deprecated `get_text()` (no
    arguments, returning the Text interface) that hides `Atspi.Text.get_text(start, end)` (measured with Atspi 2.62:
    "Atspi.Accessible.get_text() takes exactly 1 argument (3 given)")."""
    for cls in type(obj).__mro__:
        if cls.__name__ == interface and cls.__module__.startswith("gi."):
            return functools.partial(getattr(cls, name), obj)
    return getattr(obj, name)


def _text(node) -> str | None:
    try:
        iface = node.get_text_iface()
        if iface is None:
            return None
        count = min(int(iface.get_character_count()), MAX_TEXT)
        return str(_interface_method(iface, "Text", "get_text")(0, count) or "")
    except Exception:
        return None


def _value(node) -> str | None:
    try:
        iface = node.get_value_iface()
        if iface is None:
            return None
        value = iface.get_current_value()
        return format(float(value), "g")
    except Exception:
        return None


def _children(node) -> list:
    try:
        count = int(node.get_child_count())
    except Exception:
        return []
    out = []
    for i in range(count):
        try:
            child = node.get_child_at_index(i)
        except Exception:
            child = None
        if child is not None:
            out.append(child)
    return out


def _name(node) -> str | None:
    try:
        name = node.get_name()
    except Exception:
        return None
    return str(name)[:200] if name else None


def _role(node) -> str:
    try:
        return role_word(node.get_role_name())
    except Exception:
        return "unknown"


def hows_of(role: str, actions, editable: bool) -> tuple[str, ...]:
    hows = set()
    if {"click", "press", "activate"} & set(actions):
        hows.add("activate")
    if "toggle" in actions or (role in TOGGLE_ROLES and actions):
        hows |= {"toggle", "activate"}
    if editable:
        hows.add("enter_text")
    return tuple(sorted(hows))


def walk(app) -> tuple[list[dict], bool]:
    """The application's nodes in tree order (depth <= MAX_DEPTH, at most MAX_NODES), each {"node", "parent" (index
    or None), "role", "name", "path"}, and whether a cap cut the walk."""
    out: list[dict] = []
    cut = False
    counts: dict = {}
    stack = [(app, None, 0)]
    while stack:
        if len(out) >= MAX_NODES:
            cut = True
            break
        node, parent, depth = stack.pop()
        role, name = _role(node), _name(node)
        k = counts.get((parent, role, name), 0)                 # earlier siblings with the same role and name
        counts[(parent, role, name)] = k + 1
        base = out[parent]["path"] if parent is not None else ()
        out.append({"node": node, "parent": parent, "role": role, "name": name, "path": base + ((role, name, k),)})
        kids = _children(node)
        if depth >= MAX_DEPTH:
            cut = cut or bool(kids)
            continue
        index = len(out) - 1
        for child in reversed(kids):
            stack.append((child, index, depth + 1))
    return out, cut


def _secret_value(role: str) -> bool:
    return role == "password_text"


def _choose(items: list[dict], limit: int) -> set[int]:
    """Indexes kept when more than `limit` nodes were walked: interactive and named first, then named, then the rest."""
    if len(items) <= limit:
        return set(range(len(items)))

    def rank(i):
        item = items[i]
        interactive = bool(item["actions"]) or item["editable"]
        return (0 if interactive and item["name"] else 1 if item["name"] else 2, i)
    return set(sorted(range(len(items)), key=rank)[:limit])


def find_application(desktop, name: str):
    for child in _children(desktop):
        if _name(child) == name:
            return child
    return None


def describe(items: list[dict]) -> None:
    """Adds the read parts (actions, editable, states, value) to walked items in place; never reads a secret's text."""
    for item in items:
        node, role = item["node"], item["role"]
        item["actions"] = actions_of(node)
        item["editable"] = _editable(node)
        item["states"] = state_names(node)
        value = None
        if not _secret_value(role):
            if role in VALUE_ROLES:
                value = _value(node)
            if value is None and (item["editable"] or role in TEXT_ROLES):
                value = _text(node)
        item["value"] = value


def window_of(app) -> str | None:
    frames = [c for c in _children(app) if _role(c) in FRAME_ROLES]
    active = [f for f in frames if "active" in state_names(f)]
    chosen = (active or frames or [None])[0]
    return _name(chosen) if chosen is not None else None


def build(env, app, items: list[dict], *, application: str, at: float, ms: int, secrets=(),
          cut: bool = False) -> percept.Percept:
    builder = percept.Builder("desktop", env.id, env.device, secrets=secrets)
    kept = _choose(items, percept.MAX_ENTITIES)
    handles: dict = {}
    for i, item in enumerate(items):
        if i not in kept:
            continue
        parent = item["parent"]
        while parent is not None and parent not in handles:
            parent = items[parent]["parent"]
        role = item["role"]
        states = entity_states(item["states"] | ({"editable"} if item["editable"] else set()), role)
        h = builder.entity(item["path"], role, item["name"], item["value"], states=states,
                           parent=handles.get(parent) if parent is not None else None, box=None,
                           secret=_secret_value(role))
        if h is None:
            continue
        handles[i] = h
        hows = hows_of(role, item["actions"], item["editable"])
        if hows:
            levels = ("input", "structure") if item["editable"] else ("structure",)
            builder.affordance(h, tuple(v for v, allowed in VERB_HOWS.items() if set(allowed) & set(hows)), levels)
    builder.fact("application", application)
    builder.fact("window", window_of(app))
    return builder.build(env_class=environments.class_of(builder), at=at,
                         cost={"ms": int(ms), "bytes": 0, "tokens": 0}, truncated=cut or len(kept) < len(items))


def record(node, *, depth: int = 0, budget: list | None = None) -> dict:
    """The fixture form of a live (or fake) tree: {"role", "name", "states", "actions", "editable", "text", "value",
    "children"}; a password text node's text is never recorded."""
    budget = budget if budget is not None else [MAX_NODES]
    budget[0] -= 1
    role_name = str(node.get_role_name() or "")
    role = role_word(role_name)
    editable = _editable(node)
    out = {"role": role_name, "name": _name(node), "states": sorted(state_names(node)), "actions": actions_of(node),
           "editable": editable, "text": None, "value": None, "children": []}
    if not _secret_value(role):
        if role in VALUE_ROLES:
            out["value"] = _value(node)
        if editable or role in TEXT_ROLES:
            out["text"] = _text(node)
    if depth < MAX_DEPTH:
        for child in _children(node):
            if budget[0] <= 0:
                break
            out["children"].append(record(child, depth=depth + 1, budget=budget))
    return out


def _atspi():
    """The real tree source, or None when PyGObject with Atspi 2.0 is not importable here."""
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except (ImportError, ValueError):
        return None
    Atspi.init()                             # 0 on the first call, 1 when already initialized; idempotent
    return Atspi


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


class AtspiStructure:
    """The `structure` level in a `desktop` environment, through AT-SPI."""
    level = "structure"
    environments = ("desktop",)

    def __init__(self, context=None):
        self._context = context

    def _source(self):
        injected = _opt(self._context, "atspi")
        return injected if injected is not None else _atspi()

    def _secrets(self):
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        return tuple(values or ())

    def _app(self, env):
        """(application node, None) or (None, the reason)."""
        name = (env.detail or {}).get("application")
        if not isinstance(name, str) or not name.strip():
            return None, "the desktop environment needs an application grant"
        source = self._source()
        if source is None:
            return None, "gi is not installed"
        try:
            desktop = source.get_desktop(0)
        except Exception:
            desktop = None
        if desktop is None:
            return None, "the accessibility bus is not running"
        app = find_application(desktop, name)
        if app is None:
            return None, f"{name} is not running"
        return app, None

    def available(self, env) -> str | None:
        try:
            if env.kind != "desktop":
                return "the AT-SPI reader acts in desktop environments only"
            return self._app(env)[1]
        except Exception as error:               # available never raises
            return f"the accessibility tree cannot be checked here ({type(error).__name__})"

    def _read(self, env):
        app, reason = self._app(env)
        if app is None:
            raise LookupError(reason)
        items, cut = walk(app)
        describe(items)
        return app, items, cut

    def perceive(self, env) -> percept.Percept:
        started = time.monotonic()
        app, items, cut = self._read(env)
        clock = _opt(self._context, "clock")
        at = float(clock()) if callable(clock) else time.time()
        return build(env, app, items, application=env.detail["application"], at=at,
                     ms=int((time.monotonic() - started) * 1000), secrets=self._secrets(), cut=cut)

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "desktop" or how not in ("activate", "toggle", "enter_text", "read"):
            return None
        application = p.facts.get("application")
        if not isinstance(application, str) or not application:
            return None
        roles = {e.h: e for e in p.entities}
        able = {a.h for a in p.affordances if how == "read" or how in _hows_of_affordance(a, roles.get(a.h))}
        flagged = set(p.flags.get("injection") or ())
        entity = None
        if target is not None:
            entity = p.entity(target)
            if entity is None or (how != "read" and entity.h not in able):
                return None
        else:
            obj = (intention.object or "").strip()
            candidates = [e for e in p.entities if e.name and e.h not in flagged and (how == "read" or e.h in able)]
            words = obj.casefold().split()
            for matches in (lambda e: e.name == obj, lambda e: e.name.casefold() == obj.casefold(),
                            lambda e: bool(words) and _contains(e.name.casefold().split(), words)):
                found = [e for e in candidates if matches(e)]
                if found:
                    if len(found) != 1:
                        return None
                    entity = found[0]
                    break
            if entity is None and how != "read":
                return None
        source, ref, literal = "none", None, None
        if how == "enter_text":
            got = _value_source(value, intention, p)
            if got is None or got[0] not in ("param", "secret", "entity", "text"):
                return None
            source, ref, literal = got
        elif value is not None:
            return None
        kind = {"activate": "do_action", "toggle": "do_action", "enter_text": "set_text", "read": "read"}[how]
        args: dict = {"application": application}
        preds = []
        if entity is not None:
            args.update(handle=entity.h, role=entity.role, name=(entity.name or "")[:200])
        if source in ("param", "entity"):
            args["value"] = literal
        if kind == "set_text" and source != "secret":
            preds.append({"p": "value_equals", "target": {"h": entity.h}, "value": literal})
        if how == "toggle" and "checked" not in entity.states:
            preds.append({"p": "state_has", "target": {"h": entity.h}, "state": "checked"})
        try:
            return Operation(kind, self.level, intention.verb, how, intention.i, (Target("application", application),),
                             args, source, ref, target=entity.h if entity is not None else None,
                             predicates=tuple(predicates.parse(x, literal=True) for x in preds),
                             idempotent=kind in ("read", "set_text"))
        except (ValueError, predicates.PredicateError):
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop():
            return Effect("not_performed", None, 0)
        if op.level != self.level or op.kind not in ("do_action", "set_text", "read"):
            return Effect("not_performed", None, 0)
        value = None
        if op.kind == "set_text":
            if op.value_source == "secret":
                resolve = _opt(self._context, "secret")
                value = resolve(op.value_ref) if callable(resolve) else None
            elif op.value_source in ("param", "entity"):
                value = op.args.get("value")
            elif op.value_source == "text":
                value = op.value_ref
            if not isinstance(value, str):
                return Effect("error", "not_found", ms(), {"value": "unavailable"})
        try:
            app, items, _cut = self._read(env)
        except LookupError:
            return Effect("error", "detached", ms())
        facts = {"application": env.detail.get("application"), "window": window_of(app)}
        if op.kind == "read":
            return Effect("performed", None, ms(), facts)
        node = next((it["node"] for it in items if percept.handle("desktop", it["path"]) == op.target), None)
        if node is None:
            return Effect("error", "not_found", ms(), facts)
        try:
            if op.kind == "do_action":
                names = actions_of(node)
                name = next((n for n in ACTION_ORDER if n in names), None)
                if name is None:
                    return Effect("error", "not_found", ms(), facts)
                done = node.get_action_iface().do_action(names.index(name))
                facts["action"] = name
            else:
                done = node.get_editable_text_iface().set_text_contents(value)
        except Exception:
            return Effect("error", "detached", ms(), facts)
        if not done:
            return Effect("error", "refused_by_server", ms(), facts)
        return Effect("performed", None, ms(), facts)

    def close(self) -> None:
        pass


def _hows_of_affordance(a, entity) -> set[str]:
    """The reader's hows an affordance stands for: `activate` when its verbs include navigate (only an action gives
    that verb), `toggle` for a toggle role, `enter_text` for an editable entity (the percept's `editable` state)."""
    out = set()
    if entity is None:
        return out
    if "navigate" in a.verbs:
        out.add("activate")
    if entity.role in TOGGLE_ROLES and "select" in a.verbs:
        out.add("toggle")
    if "editable" in entity.states:
        out.add("enter_text")
    return out


def _contains(haystack, needle) -> bool:
    n = len(needle)
    return any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def _value_source(value, intention, p):
    if value is None:
        return "none", None, None
    if isinstance(value, str):
        value = {"text": value}
    if not isinstance(value, dict) or len(value) != 1:
        return None
    (kind, ref), = value.items()
    if not isinstance(ref, str):
        return None
    if kind == "param":
        literal = intention.parameters.get(ref)
        return ("param", ref, literal) if isinstance(literal, str) else None
    if kind == "secret":
        return "secret", ref, None
    if kind == "entity":
        e = p.entity(ref)
        if e is None or ref in (p.flags.get("injection") or ()) or e.value is None or "secret" in e.states:
            return None
        return "entity", ref, e.value
    if kind == "text":
        return "text", ref, ref
    if kind == "key":
        return ("key", ref, ref) if valid_key(ref) else None
    return None


PROVIDERS = [AtspiStructure]

__all__ = ["ACTION_ORDER", "AtspiStructure", "MAX_DEPTH", "MAX_NODES", "PROVIDERS", "SCHEMA", "actions_of", "build",
           "describe", "entity_states", "find_application", "hows_of", "record", "role_word", "state_names", "walk",
           "window_of"]
