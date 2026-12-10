"""Keyboard injection through `wtype` on wlroots compositors, behind a `live_session` grant (NERVOUS SPEC section 9.6).

`wtype` sends keys to whatever window has focus in your desktop session. So this provider:
- is available only when the environment's grant has `live_session = 1` (the desktop Environment carries it as
  `detail["live_session"]`, copied from the grant row by whoever builds the Environment), `WAYLAND_DISPLAY` is set and
  `wtype` is on PATH; otherwise `available()` gives the first missing one as its reason;
- before every operation re-reads the focused application through AT-SPI (`focused_application`) and returns
  `not_performed` with `facts["refused"] = "out_of_scope"` when it is not the granted application (or cannot be read);
- builds an argv list (never a shell): `["wtype", "--", text]` for `type_text`; for `key_press` each modifier is
  pressed with `-M`, the key sent with `-k <keysym>`, and the modifiers released with `-m` in reverse order;
- types text in chunks of at most CHUNK characters and reads the focus again (and the cancel) before each chunk:
  focus can move between a check and the keys, so at most one chunk can land elsewhere; when focus has moved the
  typing stops with an `error` Effect (`detached`) whose facts say how many characters went out (`typed`), and a
  cancel between chunks stops it the same way (`crashed`, `stopped`), as the web level reports one (review L1);
- never types a secret (`value_source` "secret"): `ground` gives no Operation for one and `perform` refuses it with
  `facts["refused"] = SECRET_REFUSED` without asking the secret store, because a moved focus would send it to
  another window (review L1);
- does no pointer operation: wtype sends keys only. A pointer operation returns `not_performed` with
  `facts["reason"] = POINTER_REASON`, and `ground` gives no Operation for a pointer how (`activate`, `choose`,
  `toggle`).

The runner (`context["runner"](argv, timeout) -> exit status`), the environment mapping (`context["environ"]`), the
PATH lookup (`context["which"]`) and the focus reader (`context["focused"]() -> application name or None`) are
injectable; tests use fakes and never execute wtype (SPEC section 18.4). Permission is not decided here: authority
refuses an `input` operation on a grant without `live_session` (`live_session_not_granted`) before it reaches
`perform`; `available()` only reports what this machine can do.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time

from .. import percept
from . import Effect, Operation, Target, valid_key

TIMEOUT = 10.0
MAX_TYPE = 2000
POINTER_REASON = "no pointer injector is installed (wtype sends keys only)"
SECRET_REFUSED = "secret_not_typed"
CHUNK = 64
POINTER_KINDS = ("pointer_click", "pointer_move", "scroll", "touch_tap", "touch_swipe")
MODIFIERS = {"Control": "ctrl", "Alt": "alt", "Shift": "shift", "Meta": "logo"}
KEYSYMS = {"Enter": "Return", "Tab": "Tab", "Escape": "Escape", "Backspace": "BackSpace", "Delete": "Delete",
           "Space": "space", "ArrowUp": "Up", "ArrowDown": "Down", "ArrowLeft": "Left", "ArrowRight": "Right",
           "Home": "Home", "End": "End", "PageUp": "Prior", "PageDown": "Next",
           "Control": "Control_L", "Alt": "Alt_L", "Shift": "Shift_L", "Meta": "Super_L",
           **{f"F{i}": f"F{i}" for i in range(1, 13)}}


def key_argv(chord: str) -> list[str]:
    """The wtype argv of one KEYS chord ("Control+Shift+Enter" -> -M ctrl -M shift -k Return -m shift -m ctrl)."""
    if not valid_key(chord):
        raise ValueError("a key is a chord of KEYS")
    parts = chord.split("+")
    mods, key = (parts[:-1], parts[-1])
    argv = ["wtype"]
    for mod in mods:
        argv += ["-M", MODIFIERS[mod]]
    argv += ["-k", KEYSYMS[key]]
    for mod in reversed(mods):
        argv += ["-m", MODIFIERS[mod]]
    return argv


def text_argv(text: str) -> list[str]:
    if not isinstance(text, str) or not text or len(text) > MAX_TYPE:
        raise ValueError(f"typed text is 1 to {MAX_TYPE} characters")
    return ["wtype", "--", text]


def _run(argv: list[str], timeout: float) -> int:
    """The real runner: wtype as an argv list, no shell, no input, bounded."""
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=timeout, check=False)
    return done.returncode


def focused_application(source=None) -> str | None:
    """The name of the application holding the focused accessible, or None when it cannot be read. Reads the
    desktop's applications and returns the first whose frame or window has the `active` state."""
    from . import structure_atspi
    source = source if source is not None else structure_atspi._atspi()
    if source is None:
        return None
    try:
        desktop = source.get_desktop(0)
    except Exception:
        return None
    if desktop is None:
        return None
    for app in structure_atspi._children(desktop):
        for frame in structure_atspi._children(app):
            if structure_atspi._role(frame) in structure_atspi.FRAME_ROLES and \
                    "active" in structure_atspi.state_names(frame):
                return structure_atspi._name(app)
    return None


def _typed(text, typed: int) -> dict:
    """The `typed` fact of a type_text Effect (how many characters went out), nothing for a key press."""
    return {} if text is None else {"typed": typed}


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


class WlrInput:
    """The `input` level in a `desktop` environment: keys through wtype into the granted, focused application."""
    level = "input"
    environments = ("desktop",)

    def __init__(self, context=None):
        self._context = context

    def _application(self, env) -> str | None:
        name = (env.detail or {}).get("application")
        return name if isinstance(name, str) and name.strip() else None

    def available(self, env) -> str | None:
        try:
            if env.kind != "desktop":
                return "wtype acts in desktop environments only"
            if self._application(env) is None:
                return "the desktop environment needs an application grant"
            live = (env.detail or {}).get("live_session")
            if type(live) is not int or live != 1:     # the grant column's integer 1, nothing that merely equals it
                return "keyboard input into your desktop session needs a grant with live_session"
            environ = _opt(self._context, "environ", os.environ)
            if not environ.get("WAYLAND_DISPLAY"):
                return "no Wayland session is running here (WAYLAND_DISPLAY is not set)"
            which = _opt(self._context, "which", shutil.which)
            if not which("wtype"):
                return "wtype is not installed"
            return None
        except Exception as error:               # available never raises
            return f"keyboard input cannot be checked here ({type(error).__name__})"

    def unavailable(self, kind: str) -> str | None:
        """The reason an operation kind cannot run here, or None for the keyboard kinds."""
        return POINTER_REASON if kind in POINTER_KINDS else None

    def perceive(self, env) -> percept.Percept:
        """The input level reads through the AT-SPI reader (wtype has nothing to read)."""
        from .structure_atspi import AtspiStructure
        reader = AtspiStructure(self._context)
        try:
            return reader.perceive(env)
        finally:
            reader.close()

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "desktop" or how not in ("press_key", "enter_text"):
            return None                          # no pointer: wtype sends keys only
        application = p.facts.get("application")
        if not isinstance(application, str) or not application:
            return None
        if target is not None and p.entity(target) is None:
            return None
        if isinstance(value, str):
            value = {"text": value}
        if not isinstance(value, dict) or len(value) != 1:
            return None
        (source, ref), = value.items()
        if not isinstance(ref, str):
            return None
        args: dict = {"application": application}
        if how == "press_key":
            if source != "key" or not valid_key(ref):
                return None
            kind, args["key"] = "key_press", ref
        else:
            if source == "param":
                literal = intention.parameters.get(ref)
                if not isinstance(literal, str) or not literal:
                    return None
                args["value"] = literal
            elif source == "entity":
                e = p.entity(ref)
                if e is None or e.value is None or "secret" in e.states or ref in (p.flags.get("injection") or ()):
                    return None
                args["value"] = e.value
            elif source != "text" or not ref:   # never a secret (L1)
                return None
            kind = "type_text"
        try:
            return Operation(kind, self.level, intention.verb, how, intention.i, (Target("application", application),),
                             args, source, ref, target=target)
        except ValueError:
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop():
            return Effect("not_performed", None, 0)
        if op.level != self.level:
            return Effect("not_performed", None, 0)
        if op.kind in POINTER_KINDS:
            return Effect("not_performed", None, 0, {"reason": POINTER_REASON})
        if op.kind not in ("key_press", "type_text"):
            return Effect("not_performed", None, 0)
        if op.kind == "type_text" and op.value_source == "secret":
            return Effect("not_performed", None, 0, {"refused": SECRET_REFUSED})
        reason = self.available(env)
        if reason is not None:
            return Effect("not_performed", None, ms(), {"reason": reason})
        application = self._application(env)
        if any(t.kind != "application" or t.value != application for t in op.targets):
            return Effect("not_performed", None, ms(), {"refused": "out_of_scope"})
        try:
            if op.kind == "key_press":
                chunks, text = [key_argv(op.value_ref)], None
            else:
                text = op.value_ref if op.value_source == "text" else op.args.get("value")
                if not isinstance(text, str):
                    return Effect("error", "not_found", ms(), {"value": "unavailable"})
                text_argv(text)                  # the whole text's bounds
                chunks = [text_argv(text[i:i + CHUNK]) for i in range(0, len(text), CHUNK)]
        except ValueError:
            return Effect("error", "not_found", ms())
        focused = _opt(self._context, "focused")
        runner = _opt(self._context, "runner", _run)
        typed = 0
        for argv in chunks:
            if stop():
                if typed:
                    return Effect("error", "crashed", ms(), {"application": application, "stopped": True,
                                                             "typed": typed})
                return Effect("not_performed", None, ms())
            try:
                now = focused() if callable(focused) else focused_application(_opt(self._context, "atspi"))
            except Exception:
                now = None
            if now != application:               # wtype types into whatever has focus: only the granted app
                if typed:
                    return Effect("error", "detached", ms(), {"application": application, "refused": "out_of_scope",
                                                              "focused": now, "typed": typed})
                return Effect("not_performed", None, ms(), {"refused": "out_of_scope", "focused": now})
            try:
                status = runner(argv, TIMEOUT)
            except subprocess.TimeoutExpired:
                return Effect("error", "timeout", ms(), {"application": application, **_typed(text, typed)})
            except OSError:
                return Effect("error", "crashed", ms(), {"application": application, **_typed(text, typed)})
            if status != 0:
                return Effect("error", "exit_nonzero", ms(), {"application": application, "exit_status": status,
                                                              **_typed(text, typed)})
            typed += len(argv[-1]) if text is not None else 0
        return Effect("performed", None, ms(), {"application": application, "exit_status": 0,
                                                **_typed(text, typed)})

    def close(self) -> None:
        pass


PROVIDERS = [WlrInput]

__all__ = ["CHUNK", "KEYSYMS", "MODIFIERS", "POINTER_KINDS", "POINTER_REASON", "PROVIDERS", "SECRET_REFUSED",
           "TIMEOUT", "WlrInput",
           "focused_application", "key_argv", "text_argv"]
