"""The security review's attacks on the unreleased nervous code (lane S1), each as a test: a model-chosen value that
presses Enter, a chord ending in Enter, a mail client's Send button, a server echoing a secret, a glob that backtracks,
nouns read as verbs, a server started before any decision, page-declared control facts, a secret smuggled in as a
parameter, and the low findings (L1-L7, X1, X2)."""
import itertools

import pytest

from neuroscifi.nervous import authority, intent, vocab
from neuroscifi.nervous.levels import valid_key

from nervous_testkit import T0, Env, Op, individual, url


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _grant_row(**kw):
    values = {"id": "ng_" + "0" * 32, "device": "home", "environment": "web", "scope_kind": "domain",
              "scope_value": "example.org", "risk_max": "irreversible", "origins": ("cli",), "network": False,
              "live_session": False, "budget": {}, "detail": {}, "created_at": T0, "created_by": "owner_cli"}
    values.update(kw)
    return authority.Grant(**values)


WEB = Env(kind="web")
DESKTOP = Env(kind="desktop")


# ---- H1: a typed parameter holding a line break presses Enter ------------------------------------------------------

@pytest.mark.parametrize("brk", ["\n", "\r", "\x0b", "\x0c"])
def test_a_typed_parameter_with_a_line_break_submits(brk):
    op = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="param", value_ref="msg",
            args={"value": f"hello{brk}there"}, targets=(url("https://example.org/f"),))
    assert authority.classify(op, WEB) == "outward"
    plain = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="param",
               value_ref="msg", args={"value": "hello there"}, targets=(url("https://example.org/f"),))
    assert authority.classify(plain, WEB) == "reversible"


def test_every_typed_string_is_read_for_a_line_break():
    for args, source, ref in (({"text": "a\nb"}, "none", None), ({}, "text", "a\rb"),
                              ({"nested": ["x", {"y": "a\nb"}]}, "none", None)):
        op = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source=source, value_ref=ref,
                args=args)
        assert authority.classify(op, WEB) == "outward", args


@pytest.mark.parametrize("value", ["hello\nthere", "hello\tthere", "a\x00b", "a\x1bb", "a\x7fb", "a\rb"])
def test_check_plan_refuses_a_parameter_with_a_control_character(value):
    plan = {"intentions": [{"verb": "edit", "object": "message", "parameters": {"msg": value}}], "goal": []}
    assert intent.check_plan(plan, "Edit the message to say hello there") == "c"
    fine = {"intentions": [{"verb": "edit", "object": "message", "parameters": {"msg": "hello there"}}], "goal": []}
    assert intent.check_plan(fine, "Edit the message to say hello there") is None


# ---- H2: every chord ending in Enter submits -----------------------------------------------------------------------

ENTERS = ("Enter", "Return", "KP_Enter")


def _chords():
    """Every chord `key_chord` accepts, built from the closed KEYS list (at most three parts)."""
    for n in (1, 2, 3):
        for parts in itertools.permutations(vocab.KEYS, n):
            chord = "+".join(parts)
            if authority.key_chord(chord):
                yield chord


def test_every_buildable_chord_ending_in_enter_submits():
    chords = [c for c in _chords() if c.split("+")[-1] in ENTERS]
    assert "Control+Enter" in chords and "Meta+Enter" in chords and "Control+Shift+Enter" in chords
    for chord in chords:
        for op in (Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key",
                      value_ref=chord),
                   Op(kind="key_press", level="input", verb="edit", how="press_key", value_source="key",
                      value_ref=chord, args={"key": chord})):
            assert authority.classify(op, WEB) == "outward", chord
    tab = Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="Shift+Tab")
    assert authority.classify(tab, WEB) == "persistent"


def test_the_providers_know_no_enter_alias_authority_does_not():
    """The key names the providers accept are exactly the chords authority reads (no `NumpadEnter`, no `\\n`)."""
    for alias in ("NumpadEnter", "KP_Enter", "Return", "\n", "\r", "Control+NumpadEnter", "Control+\n"):
        assert not valid_key(alias) and not authority.key_chord(alias)
    for chord in _chords():
        assert valid_key(chord)
    from neuroscifi.nervous.levels import input_wlr
    assert input_wlr.KEYSYMS["Enter"] == "Return"
    with pytest.raises(ValueError):
        input_wlr.key_argv("NumpadEnter")


@pytest.mark.parametrize("key", ["Control+Enter", "Meta+Enter", "Shift+Enter", "Alt+Enter", "KP_Enter", "Return"])
def test_a_chord_ending_in_enter_in_args_alone_submits(key):
    op = Op(kind="key_press", level="input", verb="edit", how="press_key", args={"key": key})
    assert authority.classify(op, WEB) == "outward"


def test_the_web_session_presses_only_chords_of_keys():
    from neuroscifi.nervous.levels import structure_web

    class Page:
        pressed = []

        class keyboard:
            @staticmethod
            def press(value):
                Page.pressed.append(value)

    session = object.__new__(structure_web.Session)
    session.page = Page
    session.reset = lambda: None
    session.settle = lambda ms: None
    session.dispose = lambda snap: None
    session.facts = lambda: {}
    op = Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="x")
    op.target = None
    with pytest.raises(structure_web._Failed):
        session.act(op, "NumpadEnter", (), 1000)
    assert Page.pressed == []
    session.act(op, "Control+Enter", (), 1000)
    assert Page.pressed == ["Control+Enter"]
