"""nervous/environments.py (NERVOUS SPEC sections 9.1, 12.3, 6.1): `Environment`, the affordance signature
`env_class`, the realpath rule `within`, and the workspace path."""
import hashlib
import json
import os

import pytest

from neuroscifi.nervous import environments as en, percept


def build(controls, kind="web"):
    b = percept.Builder(kind, f"{kind}:ng_1")
    for i, (role, name, verbs) in enumerate(controls):
        h = b.entity([(role, name, i)], role, name)
        if verbs is not None:
            b.affordance(h, verbs, ["structure"])
    return b


def test_env_class_formula():
    b = build([("button", "Save", ["select"]), ("button", "Cancel", ["select"]), ("textbox", "Name", ["edit"]),
               ("heading", "Title", None), ("link", "x", [])])
    signature = [["button", ["select"], "2-4"], ["textbox", ["edit"], "1"]]
    assert en.signature("web", b.entities, b.affordances) == signature
    text = json.dumps(["web", signature], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert en.class_of(b) == hashlib.sha256(text.encode()).hexdigest()[:16]


def test_two_applications_with_the_same_controls_share_a_class():
    a = build([("button", "Save", ["select"]), ("textbox", "Name", ["edit"])])
    b = build([("textbox", "Titel", ["edit"]), ("button", "Speichern", ["select"])])
    c = build([("button", "Save", ["select"])] * 5 + [("textbox", "Name", ["edit"])])
    assert en.class_of(a) == en.class_of(b) != en.class_of(c)
    assert en.class_of(build([("button", "Save", ["select"])], kind="desktop")) != \
        en.class_of(build([("button", "Save", ["select"])]))
    assert [en.bucket(n) for n in (1, 2, 4, 5, 50)] == ["1", "2-4", "2-4", "5+", "5+"]


def test_environment_fields():
    env = en.Environment("files", "files:ng_1", "home", "ng_1", "/work", {"trash": 1})
    assert hash(env) == hash(en.Environment("files", "files:ng_1", "home", "ng_1", "/work", {"other": 2}))
    en.Environment("web", "web:ng_1", "a" * 16, "ng_1")                  # a device digest (16 hex, N13)
    for args in (("moon", "x", "home", "g"), ("web", "", "home", "g"), ("web", "x", "phone", "g"),
                 ("web", "x", "a" * 64, "g"), ("files", "x", "home", "g"), ("terminal", "x", "home", "g", "relative/dir")):
        with pytest.raises(ValueError):
            en.Environment(*args)


def test_within_resolves_links_and_missing_targets(tmp_path):
    root = tmp_path / "ws"
    (root / "sub").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    os.symlink(tmp_path / "outside", root / "escape")
    assert en.within(str(root), str(root))
    assert en.within(str(root), "sub/new-file.txt")                       # a missing target: its parent
    assert en.within(str(root), str(root / "sub"))
    assert not en.within(str(root), "escape/x")                           # through a link out of the root
    assert not en.within(str(root), "../outside")
    assert not en.within(str(root), str(tmp_path / "ws-other"))           # a sibling sharing the prefix
    assert not en.within(str(root), "/etc/passwd")


def test_workspace_path(tmp_path):
    assert en.workspace(tmp_path / "ada.sqlite") == tmp_path / "ada.nervous" / "workspace"


@pytest.mark.parametrize("target", ["a\x00b", "\x00", "sub/\x00", "/etc/a\x00b", "a\ud800b", None, 7, b"sub"])
def test_a_name_that_can_be_no_path_is_within_nothing(tmp_path, target):
    assert en.within(str(tmp_path), target) is False
    assert en.within(str(tmp_path) + "\x00", "sub") is False
