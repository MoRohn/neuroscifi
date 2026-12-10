"""Desktop keyboard input (NERVOUS SPEC section 9.6) with a fake runner that records argv. The real program is never
executed and no Wayland connection is opened: the environment mapping, the PATH lookup and the focus reader are fakes
(SPEC section 18.4)."""

from __future__ import annotations

import subprocess

import pytest

from atspi_fake import FakeAtspi
from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import levels
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Operation, Target, input_wlr

APP = "Throwaway Notes"
FAKE_SESSION = {"WAYLAND_DISPLAY": "fake-display-for-tests"}      # a string only: nothing connects to it


class Runner:
    def __init__(self, status=0, error=None):
        self.calls: list = []
        self.status, self.error = status, error

    def __call__(self, argv, timeout):
        self.calls.append((list(argv), timeout))
        if self.error is not None:
            raise self.error
        return self.status


def env(live_session=1, app=APP):
    detail = {"application": app, "live_session": live_session}
    return Environment("desktop", "desktop:ng_" + "c" * 32, "home", "ng_" + "c" * 32, detail=detail)


def provider(runner=None, focused=APP, environ=FAKE_SESSION, installed=True, **more):
    context = {"runner": runner or Runner(), "focused": lambda: focused, "environ": environ,
               "which": lambda name: f"/usr/bin/{name}" if installed else None,
               "atspi": FakeAtspi.load("notes_app.json"), "clock": lambda: 1.0e9, **more}
    return input_wlr.WlrInput(context)


def intention(obj="", verb="edit", i=0, **params):
    return Intention(i, verb, obj, params)


def test_registered_in_the_literal_provider_list():
    assert "levels.input_wlr" in levels.PROVIDER_MODULES
    assert {f.__name__ for f in levels.registry()[("input", "desktop")]} == {"WlrInput", "MacInput", "CuaInput"}
    check_factory(input_wlr.WlrInput)


def test_argv_shape():
    runner = Runner()
    wlr = provider(runner)
    p = wlr.perceive(env())
    typed = wlr.ground(intention("Title", name="eggs; rm -rf ~"), "enter_text", None, {"param": "name"}, p)
    assert typed.kind == "type_text" and typed.targets == (Target("application", APP),)
    assert wlr.perform(typed, env(), stop=lambda: False).result == "performed"
    dash = wlr.ground(intention("Title"), "enter_text", None, {"text": "-k Return"}, p)
    assert wlr.perform(dash, env(), stop=lambda: False).result == "performed"
    chord = wlr.ground(intention("Title"), "press_key", None, {"key": "Control+Shift+Enter"}, p)
    assert chord.kind == "key_press" and chord.args["key"] == "Control+Shift+Enter"
    assert wlr.perform(chord, env(), stop=lambda: False).facts == {"application": APP, "exit_status": 0}
    tab = wlr.ground(intention("Title"), "press_key", None, {"key": "Tab"}, p)
    wlr.perform(tab, env(), stop=lambda: False)
    assert runner.calls == [
        (["wtype", "--", "eggs; rm -rf ~"], input_wlr.TIMEOUT),
        (["wtype", "--", "-k Return"], input_wlr.TIMEOUT),
        (["wtype", "-M", "ctrl", "-M", "shift", "-k", "Return", "-m", "shift", "-m", "ctrl"], input_wlr.TIMEOUT),
        (["wtype", "-k", "Tab"], input_wlr.TIMEOUT)]
    assert input_wlr.key_argv("PageDown") == ["wtype", "-k", "Next"]
    with pytest.raises(ValueError):
        input_wlr.key_argv("Control+q")                       # not a KEYS chord
    assert wlr.ground(intention("Title"), "press_key", None, {"key": "Enter;reboot"}, p) is None


def test_a_secret_is_never_typed_into_the_desktop():
    """S1/L1: wtype types into whatever has focus, and focus can move between the check and the keys: a secret is
    refused here (grounded nowhere, performed never), and the secret store is not even asked."""
    asked = []
    runner = Runner()
    wlr = provider(runner, secret=lambda name: asked.append(name) or "pw-from-store")
    p = wlr.perceive(env())
    assert wlr.ground(intention("Passphrase"), "enter_text", None, {"secret": "notes"}, p) is None
    op = Operation("type_text", "input", "edit", "enter_text", 0, (Target("application", APP),),
                   {"application": APP}, "secret", "notes")
    effect = wlr.perform(op, env(), stop=lambda: False)
    assert effect.result == "not_performed" and effect.facts == {"refused": input_wlr.SECRET_REFUSED}
    assert runner.calls == [] and asked == []


def test_text_goes_in_chunks_with_a_focus_check_before_each():
    runner = Runner()
    wlr = provider(runner)
    p = wlr.perceive(env())
    text = "".join(chr(ord("a") + i % 26) for i in range(150))
    op = wlr.ground(intention("Title"), "enter_text", None, {"text": text}, p)
    effect = wlr.perform(op, env(), stop=lambda: False)
    assert effect.result == "performed" and effect.facts == {"application": APP, "exit_status": 0, "typed": 150}
    assert [c[0] for c in runner.calls] == [["wtype", "--", text[:64]], ["wtype", "--", text[64:128]],
                                            ["wtype", "--", text[128:]]]
    seen = iter([APP, APP, "Terminal"])                   # focus moves to another window after the second chunk
    runner = Runner()
    wlr = provider(runner)
    wlr._context["focused"] = lambda: next(seen)
    effect = wlr.perform(op, env(), stop=lambda: False)
    assert effect.result == "error" and effect.error == "detached"
    assert effect.facts == {"application": APP, "refused": "out_of_scope", "focused": "Terminal", "typed": 128}
    assert len(runner.calls) == 2
    stops = iter([False, False, True])                  # a cancel between chunks stops the typing too
    runner = Runner()
    effect = provider(runner).perform(op, env(), stop=lambda: next(stops))
    assert effect.result == "error" and effect.facts == {"application": APP, "stopped": True, "typed": 64}
    assert len(runner.calls) == 1


def test_refuses_when_focus_elsewhere():
    for focused in ("Other App", None):
        runner = Runner()
        wlr = provider(runner, focused=focused)
        p = wlr.perceive(env())
        op = wlr.ground(intention("Title"), "enter_text", None, {"text": "hello"}, p)
        effect = wlr.perform(op, env(), stop=lambda: False)
        assert effect.result == "not_performed" and effect.facts == {"refused": "out_of_scope", "focused": focused}
        assert runner.calls == []
    # the default focus reader reads the AT-SPI tree: the active frame belongs to the granted application
    assert input_wlr.focused_application(FakeAtspi.load("notes_app.json")) == APP
    other = FakeAtspi.load("notes_app.json")
    other.node(APP, "Notes - Throwaway")["states"].remove("active")
    other.node("Other App", "Other")["states"].append("active")
    assert input_wlr.focused_application(other) == "Other App"
    assert input_wlr.focused_application(FakeAtspi(None)) is None
    runner = Runner()
    wlr = provider(runner, focused=None)
    wlr._context.pop("focused")
    wlr._context["atspi"] = other
    op = wlr.ground(intention("Title"), "enter_text", None, {"text": "hello"}, wlr.perceive(env()))
    assert wlr.perform(op, env(), stop=lambda: False).facts["refused"] == "out_of_scope" and runner.calls == []
    stray = Operation("type_text", "input", "edit", "enter_text", 0, (Target("application", "Other App"),), {},
                      "text", "x")
    assert provider(runner).perform(stray, env(), stop=lambda: False).facts == {"refused": "out_of_scope"}
    assert runner.calls == []


def test_never_available_without_live_session():
    runner = Runner()
    for detail_value in (0, None, True, "1"):
        wlr = provider(runner)
        assert wlr.available(env(detail_value)) == ("keyboard input into your desktop session needs a grant with "
                                                    "live_session")
        op = Operation("key_press", "input", "edit", "press_key", 0, (Target("application", APP),), {"key": "Tab"},
                       "key", "Tab")
        effect = wlr.perform(op, env(detail_value), stop=lambda: False)
        assert effect.result == "not_performed" and "live_session" in effect.facts["reason"]
    assert runner.calls == []
    assert provider(environ={}).available(env()) == "no Wayland session is running here (WAYLAND_DISPLAY is not set)"
    assert provider(installed=False).available(env()) == "wtype is not installed"
    assert provider().available(env(app=None)) == "the desktop environment needs an application grant"
    assert provider().available(env()) is None


def test_pointer_operations_report_the_reason():
    runner = Runner()
    wlr = provider(runner)
    p = wlr.perceive(env())
    for how in ("activate", "choose", "toggle", "go_to"):
        assert wlr.ground(intention("Save"), how, None, None, p) is None
    assert wlr.unavailable("pointer_click") == input_wlr.POINTER_REASON
    assert wlr.unavailable("key_press") is None
    click = Operation("pointer_click", "input", "edit", "activate", 0, (Target("application", APP),), {})
    effect = wlr.perform(click, env(), stop=lambda: False)
    assert effect.result == "not_performed" and effect.facts == {"reason": input_wlr.POINTER_REASON}
    assert input_wlr.POINTER_REASON == "no pointer injector is installed (wtype sends keys only)"
    assert runner.calls == []


def test_runner_failures_become_effect_errors():
    p = provider().perceive(env())
    for runner, error in ((Runner(status=1), "exit_nonzero"),
                          (Runner(error=subprocess.TimeoutExpired(["x"], 1)), "timeout"),
                          (Runner(error=FileNotFoundError()), "crashed")):
        wlr = provider(runner)
        op = wlr.ground(intention("Title"), "enter_text", None, {"text": "hello"}, p)
        assert wlr.perform(op, env(), stop=lambda: False).error == error
    wlr = provider(Runner())
    op = wlr.ground(intention("Title"), "enter_text", None, {"text": "hello"}, p)
    assert wlr.perform(op, env(), stop=lambda: True).result == "not_performed"


def test_meets_the_contract_with_fakes():
    runner = Runner()
    wlr = provider(runner)
    cases = [(intention("Title"), "enter_text", None, {"text": "Lists"}),
             (intention("Title"), "press_key", None, {"key": "Enter"}),
             (intention("Save"), "activate", None, None)]
    seen = check_provider(wlr, env(), ground_cases=cases)
    assert seen["available"] is None and len(seen["operations"]) == 2
    assert [c[0] for c in runner.calls] == [["wtype", "--", "Lists"], ["wtype", "-k", "Return"]]
    assert check_provider(provider(), env(0))["available"] is not None
