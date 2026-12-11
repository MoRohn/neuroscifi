"""nervous/verify.py (NERVOUS SPEC sections 7.6, 7.7): evaluation of each predicate (absent entities and facts give
`unknown`), the verdict rules, unexpected changes, the error formula, the channel table, the independent file read,
and that the agent's own statement is never evidence."""
import ast
import hashlib
import inspect
import os
from pathlib import Path

import pytest

from neuroscifi.nervous import environments, percept, verify as vf
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.levels import Operation


def web(items, *, url="http://127.0.0.1:8000/a", text=(), env_id="web:ng_1"):
    """items: (key, role, name, value, states, parent key)."""
    b = percept.Builder("web", env_id)
    handles = {}
    for key, role, name, value, states, parent in items:
        handles[key] = b.entity([(role, key, 0)], role, name, value, states=states, parent=handles.get(parent),
                                secret="secret" in states)
    for i, t in enumerate(text):
        b.block([("p", None, i)], t)
    if url is not None:
        b.fact("url", url)
    return b.build(env_class=environments.class_of(b), at=0.0), handles


BASE = [("form", "form", "Profile", None, (), None),
        ("name", "textbox", "Name", "Ada  Lovelace", (), "form"),
        ("age", "spinbutton", "Age", "36.0", (), "form"),
        ("ok", "checkbox", "Subscribed", "true", ("checked",), "form"),
        ("pw", "textbox", "Password", None, ("secret",), "form"),
        ("r1", "row", "Row one", None, (), None)]


def ev(pred, after, before=None, **kw):
    return vf.evaluate(pred, before, after, **kw)


def test_selectors_and_entity_predicates():
    p, h = web(BASE)
    assert ev({"p": "exists", "target": {"h": h["name"]}}, p) == "pass"
    assert ev({"p": "exists", "target": {"h": "0" * 12}}, p) == "fail"
    assert ev({"p": "exists", "target": {"role": "textbox", "name": "Name"}}, p) == "pass"
    assert ev({"p": "exists", "target": {"role": "textbox", "name": "name"}}, p) == "fail"         # exact name
    assert ev({"p": "exists", "target": {"role": "textbox", "name_contains": "PASS"}}, p) == "pass"
    assert ev({"p": "exists", "target": {"role": "textbox", "nth": 1}}, p) == "pass"
    assert ev({"p": "exists", "target": {"role": "textbox", "nth": 2}}, p) == "fail"
    assert ev({"p": "absent", "target": {"role": "dialog"}}, p) == "pass"
    assert ev({"p": "value_equals", "target": {"h": h["name"]}, "value": "Ada Lovelace"}, p) == "pass"
    assert ev({"p": "value_equals", "target": {"h": h["age"]}, "value": 36}, p) == "pass"
    assert ev({"p": "value_equals", "target": {"h": h["age"]}, "value": 36.0000001}, p) == "fail"
    assert ev({"p": "value_equals", "target": {"h": h["ok"]}, "value": True}, p) == "pass"
    assert ev({"p": "value_equals", "target": {"h": h["pw"]}, "value": "hunter2"}, p) == "unknown"
    assert ev({"p": "value_equals", "target": {"role": "dialog"}, "value": "x"}, p) == "fail"       # absent entity
    assert ev({"p": "state_has", "target": {"h": h["ok"]}, "state": "checked"}, p) == "pass"
    assert ev({"p": "state_has", "target": {"h": h["name"]}, "state": "checked"}, p) == "fail"
    assert ev({"p": "text_contains", "target": "page", "text": "lovelace"}, p) == "pass"
    assert ev({"p": "text_contains", "target": "page", "text": "lovelace", "case": True}, p) == "fail"
    assert ev({"p": "text_contains", "target": {"h": h["r1"]}, "text": "one"}, p) == "pass"


def test_facts_needed_but_not_captured_are_unknown():
    p, _ = web(BASE, url=None)
    assert ev({"p": "url_matches", "pattern": "*"}, p) == "unknown"
    assert ev({"p": "file_digest", "path": "a", "sha256": "0" * 64}, p) == "unknown"
    assert ev({"p": "file_exists", "path": "a"}, p) == "unknown"
    assert ev({"p": "exit_status", "equals": 0}, p) == "unknown"
    assert ev({"p": "field_equals", "path": "a", "value": 1}, p) == "unknown"
    assert ev({"p": "count_delta", "target": {"role": "row"}, "delta": 1}, p) == "unknown"   # no before
    assert ev({"p": "exists", "target": {"role": "row"}}, None) == "unknown"                  # no fresh percept


def test_url_glob():
    p, _ = web(BASE, url="https://example.org/a/b?x=1")
    assert ev({"p": "url_matches", "pattern": "https://example.org/*"}, p) == "pass"
    assert ev({"p": "url_matches", "pattern": "https://example.org/a/b?x=?"}, p) == "pass"
    assert ev({"p": "url_matches", "pattern": "https://example.org/a"}, p) == "fail"
    assert ev({"p": "url_matches", "pattern": "https://example.org/[a]/*"}, p) == "fail"   # brackets are literal
    assert vf.glob_match("a.c", "a.c") and not vf.glob_match("a.c", "abc")


def test_count_delta_and_field_equals():
    before, _ = web(BASE)
    after, _ = web(BASE + [("r2", "row", "Row two", None, (), None)])
    assert ev({"p": "count_delta", "target": {"role": "row"}, "delta": 1}, after, before) == "pass"
    assert ev({"p": "count_delta", "target": {"role": "row"}, "delta": 0}, after, before) == "fail"
    b = percept.Builder("service", "service:notes")
    b.fact("result", {"items": [{"name": "a", "n": 2}], "ok": True})
    s = b.build(env_class="0" * 16, at=0.0)
    assert ev({"p": "field_equals", "path": "items[0].n", "value": 2.0}, s) == "pass"
    assert ev({"p": "field_equals", "path": "ok", "value": 1}, s) == "fail"            # a bool is not a number
    assert ev({"p": "field_equals", "path": "items[3].n", "value": 2}, s) == "fail"    # absent path


def files_percept(files):
    b = percept.Builder("files", "files:ng_1")
    for path, content in files.items():
        b.entity(path, "file", path, content)
    b.fact("files", {p: hashlib.sha256(c.encode()).hexdigest() for p, c in files.items()})
    return b.build(env_class="0" * 16, at=0.0)


def test_file_predicates_on_a_files_percept():
    p = files_percept({"a.txt": "hello world"})
    digest = hashlib.sha256(b"hello world").hexdigest()
    assert ev({"p": "file_exists", "path": "a.txt"}, p) == "pass"
    assert ev({"p": "file_absent", "path": "b.txt"}, p) == "pass"
    assert ev({"p": "file_digest", "path": "a.txt", "sha256": digest}, p) == "pass"
    assert ev({"p": "file_contains", "path": "a.txt", "text": "world"}, p) == "pass"
    assert ev({"p": "file_contains", "path": "b.txt", "text": "world"}, p) == "fail"


def test_independent_file_read(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "a.txt").write_text("hello world")
    (root / "d").mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("outside")
    os.symlink(outside, root / "link.txt")
    read = vf.read_files(str(root), ["a.txt", "d", "missing.txt", "link.txt"])
    assert read["a.txt"]["sha256"] == hashlib.sha256(b"hello world").hexdigest()
    assert read["d"]["dir"] and read["missing.txt"] is None and read["link.txt"] == "outside"
    p, _ = web(BASE)                               # a web percept: only the independent read can decide
    assert ev({"p": "file_contains", "path": "a.txt", "text": "world"}, p, files=read) == "pass"
    assert ev({"p": "file_absent", "path": "missing.txt"}, p, files=read) == "pass"
    assert ev({"p": "file_exists", "path": "d"}, p, files=read) == "pass"
    assert ev({"p": "file_digest", "path": "d", "sha256": "0" * 64}, p, files=read) == "fail"
    assert ev({"p": "file_exists", "path": "link.txt"}, p, files=read) == "unknown"     # never read through


def test_the_independent_read_never_follows_a_link_swapped_in_after_a_check(tmp_path, monkeypatch):
    """S1/L5: the read walks from the root's descriptor with O_NOFOLLOW, one component at a time, so no check can be
    raced: the path as the check saw it is the path that is opened. The race is simulated by a realpath that sees
    nothing (what a check made before the swap would have seen)."""
    root = tmp_path / "ws"
    (root / "d").mkdir(parents=True)
    (root / "d" / "in.txt").write_text("inside")
    (root / "a.txt").write_text("hello")
    outside = tmp_path / "secret.txt"
    outside.write_text("outside")
    os.symlink(outside, root / "swapped.txt")
    os.symlink(tmp_path, root / "up")                          # a folder link on the way
    os.symlink(root / "a.txt", root / "inner.txt")              # a link, even to a file inside, is never read through
    os.mkfifo(root / "pipe")
    monkeypatch.setattr(os.path, "realpath", lambda path, **kw: os.path.abspath(path))
    read = vf.read_files(str(root), ["swapped.txt", "up/secret.txt", "inner.txt", "d/in.txt", "a.txt/x", "../a",
                                     "/etc/hostname", "d/../a.txt", "pipe", ""])
    assert read["swapped.txt"] == "outside" and read["up/secret.txt"] == "outside" and read["inner.txt"] == "outside"
    assert read["d/in.txt"]["text"] == "inside" and read["d/../a.txt"]["text"] == "hello"
    assert read["a.txt/x"] is None and read["pipe"] is None
    assert read["../a"] == "outside" and read["/etc/hostname"] == "outside" and read[""]["dir"] is True


def test_verdict_rules():
    p, h = web(BASE)
    ok = {"p": "exists", "target": {"h": h["name"]}}
    bad = {"p": "exists", "target": {"role": "dialog"}}
    unknown = {"p": "exit_status", "equals": 0}
    assert vf.verify([ok], [], p, p, channel="independent").verdict == "pass"
    assert vf.verify([ok, bad, unknown], [], p, p, channel="same_channel").verdict == "fail"
    assert vf.verify([ok, unknown], [], p, p, channel="same_channel").verdict == "unknown"
    assert vf.verify([], [], p, p, channel="same_channel").verdict == "unknown"
    result = vf.verify([ok], [bad, ok], p, p, channel="same_channel")
    assert result.failed == (1,) and result.channel == "same_channel"                    # step then goal indexes
    assert vf.verify([ok], [], p, None, channel="none").verdict == "unknown"
    with pytest.raises(ValueError):
        vf.verify([ok], [], p, p, channel="trust_me")


def test_unexpected_counts_only_uncovered_salient_changes():
    before, h = web(BASE)
    after, h2 = web([("form", "form", "Profile", None, (), None),
                     ("name", "textbox", "Name", "Grace", (), "form"),          # the operation's target: covered
                     ("age", "spinbutton", "Age", "36.0", (), "form"),
                     ("ok", "checkbox", "Subscribed", "false", (), "form"),     # salient, uncovered
                     ("pw", "textbox", "Password", None, ("secret",), "form"),
                     ("r1", "row", "Row one", None, (), None),
                     ("al", "alert", "Saved", None, (), None),                 # salient, covered by a predicate
                     ("gen", "generic", "noise", None, (), None)],             # not salient
                    url="http://127.0.0.1:8000/b", text=("a new paragraph of text",))   # url: covered by navigate?
    preds = [{"p": "exists", "target": {"role": "alert", "name": "Saved"}}]
    result = vf.verify(preds, [], before, after, channel="same_channel", target=h["name"], op="fill")
    assert result.unexpected == 2                                       # the checkbox and the url
    result = vf.verify(preds, [], before, after, channel="same_channel", target=h["name"], op="navigate")
    assert result.unexpected == 1                                       # facts.url after navigate is covered
    result = vf.verify(preds + [{"p": "url_matches", "pattern": "*"}], [], before, after, channel="same_channel",
                       target=h["form"], op="fill")
    assert result.unexpected == 0                                       # the form's subtree and the url fact


def test_error_formula():
    before, h = web(BASE)
    after, _ = web(BASE[:-1] + [("al", "alert", "Boom", None, (), None)])
    preds = [{"p": "exists", "target": {"h": h["name"]}}, {"p": "exists", "target": {"role": "dialog"}},
             {"p": "absent", "target": {"role": "menu"}}]
    result = vf.verify(preds, [], before, after, channel="same_channel")
    # failed 1 (the dialog), unexpected 2 (the row removed, the alert added): (1 + 2) / (3 + 2)
    assert result.failed == (1,) and result.unexpected == 2 and result.error == 0.6
    assert vf.verify([], [], before, before, channel="none").error == 0.0
    third = vf.verify(preds[:1] * 2 + preds[1:2], [], before, before, channel="none")
    assert third.error == round(1 / 3, 4) == 0.3333


def test_finish_summary_is_never_evidence():
    params = set(inspect.signature(vf.verify).parameters) | set(inspect.signature(vf.evaluate).parameters)
    assert params == {"step_predicates", "goal", "before", "after", "channel", "target", "op", "files", "pred"}
    assert not any(word in name for name in params for word in ("summary", "statement", "claim", "report"))
    before, h = web(BASE)
    goal = [{"p": "exists", "target": {"role": "alert", "name": "Done"}}]
    # the "agent" says it finished; the percept is all that counts
    assert vf.verify([], goal, before, before, channel="independent").verdict == "fail"
    tree = ast.parse(Path(vf.__file__).read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
        {a.arg for n in ast.walk(tree) if isinstance(n, ast.arguments) for a in n.args + n.kwonlyargs}
    assert not {"summary", "finish", "statement"} & names


class Op:
    def __init__(self, level, kind):
        self.level, self.kind = level, kind


def env(kind, **detail):
    root = "/tmp" if kind in ("files", "terminal") else None
    return Environment(kind, f"{kind}:ng_1", "home", "ng_1", root, detail)


FILE = [{"p": "file_exists", "path": "a"}]
DOM = [{"p": "exists", "target": {"role": "button"}}]


@pytest.mark.parametrize("op,environment,preds,available,expected", [
    (Op("input", "pointer_click"), env("web"), DOM, {"structure", "input"}, ("independent", "structure", False)),
    # R-12 (lane N17): a fresh look by a level that reads the place itself (a DOM, a tree, a screen) is another
    # operation than the act, so these four rows are `independent` (they were `same_channel`)
    (Op("input", "pointer_click"), env("web"), DOM, {"input"}, ("independent", "input", False)),
    (Op("structure", "click"), env("web"), DOM, {"structure", "api"}, ("independent", "api", False)),
    (Op("structure", "click"), env("web"), FILE, {"structure", "cli"}, ("independent", "cli", False)),
    (Op("structure", "click"), env("web"), DOM + FILE, {"structure", "cli", "api"}, ("independent", "structure",
                                                                                     False)),
    (Op("structure", "click"), env("web"), DOM, {"structure"}, ("independent", "structure", False)),
    (Op("structure", "do_action"), env("desktop"), FILE, {"structure", "cli"}, ("independent", "cli", False)),
    (Op("input", "key_press"), env("desktop"), DOM, {"input", "cli"}, ("independent", "input", False)),
    (Op("cli", "write_file"), env("files"), FILE, {"cli"}, ("independent", None, True)),
    (Op("cli", "run"), env("terminal"), [{"p": "exit_status", "equals": 0}], {"cli"}, ("same_channel", "cli",
                                                                                       False)),
    # R-12: the loop never calls a predicate's `via` tool, so the call's own answer is what is read: `same_channel`
    # (it was `independent`)
    (Op("api", "mcp_call"), env("service", tool_risks={"notes.list": "observe"}),
     [{"p": "field_equals", "path": "n", "value": 1, "via": "notes.list"}], {"api"}, ("same_channel", "api", False)),
    (Op("api", "mcp_call"), env("service", tool_risks={"notes.add": "outward"}),
     [{"p": "field_equals", "path": "n", "value": 1, "via": "notes.add"}], {"api"}, ("same_channel", "api", False)),
    (Op("structure", "click"), env("web"), DOM, set(), ("none", None, False)),
])
def test_channel_table(op, environment, preds, available, expected):
    r = vf.channel_for(op, preds, environment, available)
    assert (r.channel, r.level, r.local_files) == expected


def test_channel_for_takes_a_real_operation():
    op = Operation("click", "structure", "select", "activate", 0, (), {})
    assert vf.channel_for(op, DOM, env("web"), {"structure"}).channel == "independent"          # R-12
    op = Operation("mcp_call", "api", "edit", "call", 0, (), {"tool": "notes.add"})
    assert vf.channel_for(op, [], env("service"), {"api"}).channel == "same_channel"


def test_weakest_channel():
    assert vf.weakest(["independent", "same_channel"]) == "same_channel"
    assert vf.weakest(["independent"]) == "independent"
    assert vf.weakest(["independent", "none"]) == "none" and vf.weakest([]) == "none"
