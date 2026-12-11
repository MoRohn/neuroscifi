"""A demonstration recorder that keeps privacy: the owner shows a task once, and the product keeps what was done,
not what was typed (OpenAdapt's recording idea, tech-research section 3, realised natively: each step carries the
element it acted on as a descriptor (role, name, position among equals, relative anchors), never pixels, and a value
becomes a parameter slot). The output is one episode-shaped record, `source: "demonstration"`, `provided_by:
"owner"`.

Two recorders:
- `WebRecorder(provider, env)`: a page of the web structure level's own Playwright session (levels/structure_web.py:
  the granted origins only, the same isolation). `start()` installs a capture-phase listener in the page's main
  frame and an exposed binding with a random name; on each TRUSTED event (`isTrusted`: produced by an input device,
  never by page script) the listener runs the structure level's own walk (structure_web.WALK) and reports the event's
  element, so the step's handle and descriptor are the ones the structure level will see later. Recorded:
  - a click on an element that can be activated or toggled (`activate`, `toggle`);
  - text entered into a field (`enter_text`; consecutive input into one field is one step);
  - an option chosen in a select (`choose`);
  - a key from RECORDED_KEYS (Enter, Tab, Escape, arrows, Home, End, PageUp, PageDown, F1-F12), with its modifiers;
    a FIELD_KEYS key inside a text field or a select is not a step (the field's resulting value or choice is), and
    a click a key raised right after a recorded key (Enter's implicit form submission, `detail` 0) is not either.
  A character key is never recorded: the field's resulting value is, and only as a parameter. A password field, or a
  field whose autocomplete marks it sensitive (structure_web.SENSITIVE_AUTOCOMPLETE), is never read: the walk returns
  no value for it, and the step's value is the slot `{"secret": NAME}`, the owner's secret store being where such a
  value lives. Other values become `{"param": NAME}`, their example kept in `parameters` after `hygiene.redact`
  (a card number or token typed into an ordinary field is replaced by its marker).
  Frames other than the main frame are not recorded (their handles would not be the main walk's); events the page
  makes itself are not recorded; a page can call the binding by its name, so a report is accepted only from the main
  frame, checked for shape, and every name passes the injection scan (a flagged name is withheld).
- `WorkspaceRecorder(env, context)`: a terminal or files environment. The owner's operations go through the cli
  level (levels/cli.py: its containment, its sandbox for commands) via `do(how, ...)`, and each is recorded with the
  predicates that passed after it.

What it never does (the boundary, also in docs/nervous/ASSIMILATION.md): no desktop-wide capture, no screen or video
recording, no keylogging (no key outside RECORDED_KEYS, no character, nothing outside the one page or the one
workspace), no recording without `start()`, nothing written anywhere by this module: the caller decides where the
record goes.

The record (`SCHEMA`): {"schema", "source": "demonstration", "provided_by": "owner", "environment", "env_id",
"env_class", "objective", "verbs", "parameters": {slot: example}, "secrets": [slot...], "steps": [step...], "goal":
[predicate...], "initial": percept JSON, "final": percept JSON, "outcome": "demonstrated", "started_at",
"finished_at", "dropped"}. A step has the skill body's step shape (SPEC 11.2): {"n", "verb", "how", "level", "op",
"target": {"role", "name", "nth", "h", "anchors"} or null, "value": null | {"param"} | {"secret"} | {"key"} | text,
"expect": [predicate...]} plus "url" (web, redacted) or "args" (workspace). `expect` and `goal` hold only predicates
that pass on the final percept (`verify.evaluate`); role selectors, not handles, so they survive a page that
re-renders.

For the skills lane: call `validate(record)`; it returns the record's steps (raising ValueError on a record that is
not a demonstration of this schema, whose predicates do not parse, or whose percepts do not load), ready for
11.2.1's alignment beside verified episodes.
"""

from __future__ import annotations

import json
import re
import secrets as _secrets
import threading
import time

from .. import hygiene, percept, predicates, verify
from ..intent import Intention
from ..levels import cli as cli_level
from ..levels import structure_web as web
from ..levels import valid_key
from ..vocab import KEY_MODIFIERS, VERB_HOWS, VERBS

SCHEMA = "nsf.nervous.demonstration/1"
SOURCE = "demonstration"
RECORDED_KEYS = ("Enter", "Tab", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "PageUp",
                 "PageDown", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12")
FIELD_KEYS = ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", "PageUp", "PageDown")
DEFAULT_VERB = {"activate": "navigate", "toggle": "select", "choose": "select", "enter_text": "edit",
                "press_key": "navigate", "go_to": "navigate", "read": "discover", "write": "edit",
                "make_dir": "organize", "move": "organize", "remove": "organize", "run": "transform"}
EVENT_KINDS = ("click", "input", "change", "key")
MAX_STEPS = 200
MAX_ANCHORS = 3
_SLUG = re.compile(r"[^a-z0-9]+")

LISTENER = """(() => {
  if (window !== window.top || window['__FLAG__']) return;
  window['__FLAG__'] = true;
  const walk = __WALK__;
  const opts = __OPTS__;
  const KEYS = new Set(__KEYS__);
  const MODS = __MODS__;
  const report = (kind, start, extra) => {
    const send = window['__BINDING__'];
    if (typeof send !== 'function') return;
    const out = walk(opts);
    let el = start, index = -1;
    while (el && index < 0) {
      index = out.els.indexOf(el);
      el = el.parentElement || (el.getRootNode && el.getRootNode().host) || null;
    }
    if (index < 0) return;
    send(Object.assign({kind, index, records: out.data.records, url: location.href}, extra || {}));
  };
  const origin = (e) => (e.composedPath && e.composedPath()[0]) || e.target;
  for (const kind of ['input', 'change']) {
    document.addEventListener(kind, (e) => { if (e.isTrusted) report(kind, origin(e)); }, true);
  }
  document.addEventListener('click', (e) => {
    if (e.isTrusted) report('click', origin(e), {keyed: e.detail === 0});
  }, true);
  document.addEventListener('keydown', (e) => {
    if (!e.isTrusted || !KEYS.has(e.key)) return;
    const held = MODS.filter((m) => e.getModifierState(m));
    report('key', origin(e), {key: held.concat([e.key]).join('+')});
  }, true);
})();"""


def _slug(text: str | None, fallback: str) -> str:
    slug = _SLUG.sub("_", (text or "").casefold()).strip("_")[:24].strip("_")
    return slug if slug and slug[0].isalpha() else fallback


class _Slots:
    """Parameter slots: one per field (by handle), names unique, examples redacted."""

    def __init__(self):
        self.names: dict[str, str] = {}
        self.parameters: dict[str, str] = {}
        self.secrets: list[str] = []

    def slot(self, key: str, label: str | None, fallback: str) -> str:
        if key not in self.names:
            base, n = _slug(label, fallback), 1
            name = base
            while name in self.names.values():
                n += 1
                name = f"{base}_{n}"
            self.names[key] = name
        return self.names[key]

    def param(self, key, label, example: str) -> dict:
        name = self.slot(key, label, "value")
        self.parameters[name] = hygiene.redact(example)[0]
        return {"param": name}

    def secret(self, key, label) -> dict:
        name = self.slot(key, label, "secret")
        if name not in self.secrets:
            self.secrets.append(name)
        self.parameters.pop(name, None)
        return {"secret": name}


def _selector(target: dict | None) -> dict | None:
    if not target or not target.get("role"):
        return None
    out = {"role": target["role"]}
    if target.get("name"):
        out["name"] = target["name"]
        if target.get("nth"):
            out["nth"] = target["nth"]
    return out


def _passing(candidates, final, before=None, files=None) -> list[dict]:
    out = []
    for pred in candidates:
        try:
            pred = predicates.parse(pred, literal=True)
        except predicates.PredicateError:
            continue
        if pred not in out and verify.evaluate(pred, before, final, files=files) == "pass":
            out.append(pred)
    return out


def _verb_of(how: str, verb: str | None) -> str:
    return verb if verb in VERBS and how in VERB_HOWS[verb] else DEFAULT_VERB[how]


def _record(env, objective, verb, steps, slots, goal, initial, final, started_at, finished_at, dropped) -> dict:
    for step in steps:
        step["verb"] = _verb_of(step["how"], verb)
    verbs = [verb] if verb in VERBS else sorted({s["verb"] for s in steps})
    return {"schema": SCHEMA, "source": SOURCE, "provided_by": "owner", "environment": env.kind, "env_id": env.id,
            "env_class": initial.env_class, "objective": hygiene.clean(objective or "")[0][:500], "verbs": verbs,
            "parameters": dict(slots.parameters), "secrets": list(slots.secrets), "steps": steps,
            "goal": goal[:predicates.MAX_GOAL], "initial": initial.to_json(), "final": final.to_json(),
            "outcome": "demonstrated", "started_at": started_at, "finished_at": finished_at, "dropped": dropped}


# ---- web ------------------------------------------------------------------------------------------------------------
class WebRecorder:
    """Records the owner's trusted events on one page of the web structure level's session (module docstring)."""

    def __init__(self, provider: web.StructureWeb, env):
        self.provider, self.env = provider, env
        self.binding = "nsf_" + _secrets.token_hex(8)
        self.steps: list[dict] = []
        self.slots = _Slots()
        self.dropped = 0
        self.recording = False
        self.initial: percept.Percept | None = None
        self.started_at: float | None = None
        self._lock = threading.Lock()
        self._page = None

    def start(self) -> percept.Percept:
        """Installs the listener and returns the starting percept; recording runs until `stop`."""
        session = self.provider.session(self.env)
        opts = {"sensitive": list(web.SENSITIVE_AUTOCOMPLETE), "maxVisit": web.MAX_VISIT,
                "maxRecords": web.MAX_RECORDS, "maxText": 0, "minBlock": web.MIN_BLOCK, "maxName": web.MAX_NAME}
        script = (LISTENER.replace("__WALK__", web.WALK).replace("__BINDING__", self.binding)
                  .replace("__FLAG__", self.binding + "_on").replace("__KEYS__", json.dumps(RECORDED_KEYS))
                  .replace("__MODS__", json.dumps(KEY_MODIFIERS)).replace("__OPTS__", json.dumps(opts)))

        def attach(s):
            self._page = s.page
            s.page.expose_binding(self.binding, self._on_event)
            s.page.add_init_script(script)
            s.page.evaluate(script)
        session.run(attach, timeout=self.provider._timeout())
        self.initial = self.provider.perceive(self.env)
        self.started_at = time.time()
        self.recording = True
        return self.initial

    def _on_event(self, source, payload):
        """The binding (on the session's thread): one report from the page; never raises into the page."""
        try:
            if not self.recording or source.get("frame") is not self._page.main_frame:
                raise ValueError("not recording, or not the main frame")
            self._take(payload)
        except Exception:
            with self._lock:
                self.dropped += 1

    def _take(self, payload) -> None:
        if not isinstance(payload, dict) or payload.get("kind") not in EVENT_KINDS:
            raise ValueError("not a report")
        index, records, url = payload.get("index"), payload.get("records"), payload.get("url")
        if not isinstance(index, int) or not isinstance(records, list) or not 0 <= index < len(records) \
                or len(records) > web.MAX_RECORDS or not isinstance(url, str):
            raise ValueError("a report names one element of its walk")
        frame = {"records": records, "texts": [], "cut": False, "offset": (0, 0), "parent": None, "iframe": None}
        entities = web._entities([frame], self.provider._secrets())[0]
        item = next((e for e in entities if e["key"] == (0, index)), None)
        if item is None:
            raise ValueError("the element is outside the walk")
        record = item["record"]
        role, kind = record["role"], payload["kind"]
        control = web._control(record)
        hows = web.hows_of(role, control)
        secret = bool(record.get("secret"))
        step = None
        with self._lock:
            last = self.steps[-1] if self.steps else None
        if kind == "click" and payload.get("keyed") is True and last is not None and last["how"] == "press_key":
            return                                   # the click a key raised (Enter's implicit submission)
        if kind == "click" and "toggle" in hows:
            on = "checked" in record["states"]
            step = {"how": "toggle", "op": "check" if on else "uncheck", "value": None, "checked": on}
        elif kind == "click" and "activate" in hows:
            step = {"how": "activate", "op": "click", "value": None}
            if role == "link" and web._http(control.get("href")):
                step["href"] = control["href"]
        elif kind == "input" and "enter_text" in hows:
            step = {"how": "enter_text", "op": "fill"}
        elif kind == "change" and "choose" in hows:
            step = {"how": "choose", "op": "select_option"}
        elif kind == "key":
            key = payload.get("key")
            if not valid_key(key) or key.split("+")[-1] not in RECORDED_KEYS:
                raise ValueError("not a recorded key")
            if key.split("+")[-1] in FIELD_KEYS and {"choose", "enter_text"} & set(hows):
                return                               # moving inside a field: its resulting value is the step
            step = {"how": "press_key", "op": "press", "value": {"key": key}}
        if step is None:
            return                                   # a click on text, a focus: nothing the owner did to the task
        name, flagged = item["name"], bool(item["name"]) and hygiene.flagged(item["name"])
        target = {"role": role, "name": None if flagged else name, "nth": item["path"][-1][2], "h": item["h"],
                  "anchors": [] if flagged else _anchors(item, entities)}
        if flagged:
            target["withheld"] = True
        if step["how"] == "press_key" and "press_key" not in hows and "activate" not in hows:
            target = None                            # a key pressed on the page, not on a control
        with self._lock:
            if step["how"] in ("enter_text", "choose"):
                if secret:
                    step["value"] = self.slots.secret(item["h"], name)
                else:
                    value = record.get("value")
                    if not isinstance(value, str):
                        raise ValueError("a field without a readable value")
                    step["value"] = self.slots.param(item["h"], name, value)
                    step["example"] = value
            last = self.steps[-1] if self.steps else None
            if last is not None and step["how"] == "enter_text" and last["how"] == "enter_text" \
                    and last["target"] and last["target"]["h"] == item["h"]:
                last.update(step)                    # more input into the same field: still one step
                return
            if len(self.steps) >= MAX_STEPS:
                raise ValueError("too many steps")
            step.update(n=len(self.steps) + 1, verb=None, level="structure", target=target,
                        url=web._redact_url(url), expect=[])
            self.steps.append(step)

    def stop(self, objective: str, verb: str | None = None) -> dict:
        """Ends the recording and returns the record (module docstring)."""
        final = self.provider.perceive(self.env)    # the reports raised so far arrive while the page is walked
        self.recording = False
        with self._lock:
            steps = [dict(s) for s in self.steps]
        if self.initial is None:
            raise ValueError("the recording was not started")
        goal: list[dict] = []
        for step in steps:
            selector = _selector(step["target"])
            example, href, checked = step.pop("example", None), step.pop("href", None), step.pop("checked", None)
            candidates = []
            if selector is not None and step["how"] in ("enter_text", "choose") and isinstance(example, str):
                candidates.append({"p": "value_equals", "target": selector, "value": example})
            if selector is not None and checked:
                candidates.append({"p": "state_has", "target": selector, "state": "checked"})
            if href is not None:
                candidates.append({"p": "url_matches", "pattern": href[:predicates.MAX_PATTERN]})
            step["expect"] = _passing(candidates, final)
            goal += [p for p in step["expect"] if p not in goal]
        before = {e.h: e for e in self.initial.entities}
        for e in final.entities:
            text = e.value or e.name
            if e.role in ("status", "alert") and text and before.get(e.h) != e and not hygiene.flagged(text):
                goal += _passing([{"p": "text_contains", "target": {"role": e.role}, "text": text[:200]}], final)
        return _record(self.env, objective, verb, steps, self.slots, goal, self.initial, final, self.started_at,
                       time.time(), self.dropped)


def _anchors(item, entities) -> list[list]:
    """Up to MAX_ANCHORS named things the element sits in or after: named ancestors (innermost first), then the
    nearest heading before it in document order."""
    out = [[role, name] for role, name, _k in reversed(item["path"][:-1]) if name][:MAX_ANCHORS - 1]
    before = [e for e in entities if e["key"] < item["key"] and e["record"]["role"] == "heading" and e["name"]]
    if before and not hygiene.flagged(before[-1]["name"]):
        out.append(["heading", before[-1]["name"]])
    return [a for a in out if not hygiene.flagged(a[1])][:MAX_ANCHORS]


# ---- workspace ------------------------------------------------------------------------------------------------------
class WorkspaceRecorder:
    """Records the owner's file operations and commands in one terminal or files environment (module docstring)."""

    HOWS = ("read", "write", "make_dir", "move", "remove", "run")

    def __init__(self, env, context=None):
        self.env, self.cli = env, cli_level.CliProvider(context)
        reason = self.cli.available(env)
        if reason is not None:
            raise ValueError(reason)
        self.slots = _Slots()
        self.steps: list[dict] = []
        self.initial = self.cli.perceive(env)
        self.started_at = time.time()
        self._files: dict = {}

    def do(self, how: str, *, path: str | None = None, to: str | None = None, text: str | None = None,
           command: str | None = None, verb: str | None = None):
        """Performs one operation through the cli level and records it; returns its Effect. ValueError when the
        level will not ground it (outside the workspace, a refused command, a write in a terminal)."""
        if how not in self.HOWS:
            raise ValueError(f"a workspace step is one of {', '.join(self.HOWS)}")
        if len(self.steps) >= MAX_STEPS:
            raise ValueError("too many steps")
        before = self.cli.perceive(self.env)
        params = {k: v for k, v in (("path", path), ("to", to)) if v is not None}
        intention = Intention(len(self.steps), _verb_of(how, verb), path or command or "", params)
        value = command if how == "run" else text
        op = self.cli.ground(intention, how, None, value, before)
        if op is None:
            raise ValueError("the cli level does not ground this operation here")
        effect = self.cli.perform(op, self.env, stop=lambda: False)
        after = self.cli.perceive(self.env)
        paths = [p["path"] for p in op.predicates if "path" in p]
        files = verify.read_files(self.env.root, paths) if paths else None
        step = {"n": len(self.steps) + 1, "verb": None, "how": how, "level": "cli", "op": op.kind,
                "target": None, "value": None, "args": {k: op.args[k] for k in ("path", "to", "argv") if k in op.args},
                "result": effect.result, "expect": []}
        if path is not None:
            entity = next((e for e in after.entities + before.entities if e.name == op.args.get("path")), None)
            step["target"] = {"role": entity.role if entity else "file", "name": op.args.get("path"), "nth": 0,
                              "h": entity.h if entity else None, "anchors": []}
        if how == "write":
            step["value"] = self.slots.param(op.args["path"], op.args["path"].rsplit("/", 1)[-1], text)
        elif how == "run":
            step["value"] = hygiene.redact(command)[0]
        if effect.result == "performed":
            step["expect"] = _passing(op.predicates, after, before, files)
            self._files.update(files or {})
        self.steps.append(step)
        return effect

    def stop(self, objective: str, verb: str | None = None) -> dict:
        final = self.cli.perceive(self.env)
        files = verify.read_files(self.env.root, sorted({p["path"] for s in self.steps for p in s["expect"]
                                                          if "path" in p}))
        goal: list[dict] = []
        for step in self.steps:
            for pred in _passing(step["expect"], final, files=files):
                if pred not in goal:
                    goal.append(pred)
        return _record(self.env, objective, verb, [dict(s) for s in self.steps], self.slots, goal, self.initial,
                       final, self.started_at, time.time(), 0)


# ---- the record -----------------------------------------------------------------------------------------------------
def validate(record) -> list[dict]:
    """The steps of a demonstration record, after checking it (module docstring); ValueError otherwise."""
    if not isinstance(record, dict) or record.get("schema") != SCHEMA or record.get("source") != SOURCE \
            or record.get("provided_by") != "owner":
        raise ValueError(f"not a {SCHEMA} record provided by the owner")
    steps = record.get("steps")
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValueError("a demonstration has a list of steps")
    try:
        initial, final = percept.Percept.from_json(record["initial"]), percept.Percept.from_json(record["final"])
        predicates.validate(record.get("goal") or [], limit=predicates.MAX_GOAL, literal=True)
        for n, step in enumerate(steps, 1):
            if step.get("n") != n or step.get("how") not in DEFAULT_VERB or step.get("verb") not in VERBS:
                raise ValueError(f"step {n} is not a step")
            predicates.validate(step.get("expect") or [], literal=True)
            value = step.get("value")
            if isinstance(value, dict) and "secret" in value and value["secret"] in record.get("parameters", {}):
                raise ValueError("a secret slot has no example")
    except (KeyError, TypeError, predicates.PredicateError) as error:
        raise ValueError(f"the demonstration does not load ({type(error).__name__}: {error})") from None
    if initial.env_kind != record.get("environment") or final.env_kind != record.get("environment"):
        raise ValueError("the percepts are of another environment")
    return steps


__all__ = ["DEFAULT_VERB", "LISTENER", "RECORDED_KEYS", "SCHEMA", "SOURCE", "WebRecorder", "WorkspaceRecorder",
           "validate"]
