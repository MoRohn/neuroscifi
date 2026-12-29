"""What a study's arm may leave out (instance/ablation.py): words that only take something away, refused on the account's own
profile however it is spelled, and given by no command, page, voice or network surface."""
import ast
import json
import os
from pathlib import Path
import pwd
import sqlite3

import pytest

from neuroscifi.growth import methods
from neuroscifi.instance import ablation, scratch as own_profile, store
from neuroscifi.instance.errors import ValidationError

ACCOUNT_RECORD = own_profile._account_record           # (tests/conftest.py puts an empty place there in every test)
SRC = Path(ablation.__file__).resolve().parents[1]
# who may say the words: the helper, what reads them, and the evaluator
MAY = {"instance/ablation.py", "nervous/runner.py", "nervous/loop.py", "nervous/reflex.py", "nervous/compose.py",
       "growth/steps.py"}
OTHER = {"webcortex/strategies.py"}         # reads the field `ablate` of a recorded evaluation run, which is no switch
READS_ONLY = {"nervous/reflex.py", "nervous/compose.py"}        # they name the module in a docstring, and use `loop.off`


def profile(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    return store.create(path, 1_800_000_000.0)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return tmp_path / "home"


def refused(words, db, *paths):
    with pytest.raises(ValidationError) as no:
        ablation.checked(words, db, *paths)
    return str(no.value)


def test_the_words_are_closed_and_each_takes_something_away(tmp_path, home):
    db = profile(tmp_path / "s.sqlite")
    assert ablation.checked((), db) == frozenset()
    for word in (*ablation.WORDS, "0123456789abcdef"):
        assert ablation.checked([word], db) == {word}
    for bad in (["all"], ["on"], ["composites=1"], ["-composites"], "composites", [None], [1], ["0123456789ABCDEF"], [""]):
        refused(bad, db)
    db.close()


def test_the_account_s_own_profile_is_refused_however_it_is_spelled(tmp_path, home, monkeypatch):
    own = home / ".local" / "share" / "neuroscifi" / "neuro.sqlite"
    db = profile(own)
    assert "own profile" in refused(["composites"], db)
    assert ablation.checked((), db) == frozenset()              # the product's own path: nothing is left out
    link = tmp_path / "elsewhere"
    link.symlink_to(own.parent)
    through = sqlite3.connect(link / "neuro.sqlite")
    assert "own profile" in refused(["composites"], through)
    second = tmp_path / "second.sqlite"
    os.link(own, second)                                        # another name of the same file
    other = sqlite3.connect(second)
    assert "no file of its own" in refused(["composites"], other)
    scratch = profile(tmp_path / "scratch.sqlite")
    assert "own profile" in refused(["composites"], scratch, own)       # any name the caller has for it counts
    assert "own profile" in refused(["composites"], scratch, "~/.local/share/neuroscifi/neuro.sqlite")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    moved = profile(tmp_path / "data" / "neuroscifi" / "neuro.sqlite")
    assert "own profile" in refused(["composites"], moved)
    for held in (db, through, other, scratch, moved):
        held.close()


def test_the_accounts_home_counts_whatever_home_says(tmp_path, home, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(own_profile.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_dir=str(tmp_path / "account")))
    db = profile(tmp_path / "account" / ".local" / "share" / "neuroscifi" / "neuro.sqlite")
    assert "own profile" in refused(["discovery"], db)
    db.close()


def recorded(folder, db):
    """A setup record in `folder` that names `db`, as `nsf setup` writes it."""
    path = folder / "neuroscifi" / "setup.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"version": 2, "db": str(db)}), encoding="utf-8")
    path.chmod(0o600)
    return path


@pytest.mark.parametrize("named_by", ["NSF_DB", "the account's record", "the record XDG_CONFIG_HOME leads to"])
def test_the_profile_the_account_uses_elsewhere_is_refused_by_every_name(tmp_path, home, monkeypatch, named_by):
    live, other = tmp_path / "disk" / "me.sqlite", profile(tmp_path / "other.sqlite")
    db = profile(live)
    assert ablation.checked(["composites"], db) == {"composites"}               # nothing names it yet
    if named_by == "NSF_DB":
        monkeypatch.setenv("NSF_DB", str(live))
    elif named_by == "the account's record":
        record = recorded(tmp_path / "account" / ".config", live)
        monkeypatch.setattr(own_profile, "_account_record", lambda: record)
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        recorded(tmp_path / "config", live)
    assert "own profile" in refused(["composites"], db)
    with pytest.raises(ValidationError, match="own profile"):
        methods.install(db, [], 1.0)
    link, second = tmp_path / "link.sqlite", tmp_path / "second.sqlite"
    link.symlink_to(live)
    through = sqlite3.connect(link)
    assert "own profile" in refused(["composites"], through)
    assert "own profile" in refused(["composites"], other, link)                # any name the caller has for it counts
    os.link(live, second)
    linked = sqlite3.connect(second)
    assert "own profile" in refused(["composites"], linked)
    assert ablation.checked(["composites"], other) == {"composites"}            # another file is still a scratch one
    for held in (db, through, linked, other):
        held.close()


def test_a_live_profile_named_through_a_link_is_the_file_it_leads_to(tmp_path, home, monkeypatch):
    db = profile(tmp_path / "disk" / "me.sqlite")
    (tmp_path / "me").symlink_to(tmp_path / "disk")
    monkeypatch.setenv("NSF_DB", str(tmp_path / "me" / "me.sqlite"))
    assert "own profile" in refused(["composites"], db)
    db.close()


def test_a_record_that_names_none_or_is_not_the_accounts_refuses_nothing(tmp_path, home, monkeypatch):
    db = profile(tmp_path / "s.sqlite")
    record = recorded(tmp_path / "account" / ".config", tmp_path / "gone.sqlite")
    monkeypatch.setattr(own_profile, "_account_record", lambda: record)
    monkeypatch.setenv("NSF_DB", "")
    assert ablation.checked(["composites"], db) == {"composites"}
    for damaged in ("{", "[]", '{"version": 2}', '{"version": 2, "db": 7}'):
        record.write_text(damaged, encoding="utf-8")
        assert ablation.checked(["composites"], db) == {"composites"}
    db.close()


def test_the_accounts_record_is_looked_for_in_the_password_databases_home(tmp_path, monkeypatch):
    """The path alone: nothing under it is opened."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    assert ACCOUNT_RECORD() == Path(pwd.getpwuid(os.getuid()).pw_dir) / ".config" / "neuroscifi" / "setup.json"


def test_a_profile_whose_file_is_not_known_is_refused():
    assert "not known" in refused(["composites"], sqlite3.connect(":memory:"))


# ---- nobody else says them -----------------------------------------------------------------------------------------------

def says(source):
    """The lines of a module that name the switch: a name, an attribute, a parameter, a keyword or a key of its own."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        names = {getattr(node, key, None) for key in ("id", "attr", "arg", "name")}
        names |= {node.value} if isinstance(node, ast.Constant) and isinstance(node.value, str) else set()
        names |= set((getattr(node, "module", None) or "").split(".")) if isinstance(node, ast.ImportFrom) else set()
        if {"ablate", "ablation"} & names:
            found.add(getattr(node, "lineno", 0))
        if isinstance(node, ast.Call) and any(k.arg is None for k in node.keywords) \
                and ast.unparse(node.func).endswith(("Setup", "steps.advance")):
            found.add(node.lineno)                              # (a `**` could carry it unseen)
    return sorted(found)


def modules():
    return {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8") for p in sorted(SRC.rglob("*.py"))}


def test_no_surface_of_the_product_names_the_switch():
    found = {rel for rel, source in modules().items() if says(source) and not rel.startswith("acceptance/")}
    # rest/work.py hands its own caller's keywords on; what those are is read below. The helper itself only defines it
    assert found - {"rest/work.py"} == MAY - READS_ONLY - {"instance/ablation.py"} | OTHER
    assert modules()["webcortex/strategies.py"].count("ablate") == 1
    tree = ast.parse(modules()["rest/work.py"])
    given = {k.arg for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_advance"
             for k in n.keywords}
    assert given == {"mode", "owner_ref", "sleep_step", "seconds", "night"}
    others = [rel for rel, source in modules().items() if rel != "rest/work.py" and "work._advance" in source]
    assert others == []


def test_what_reads_the_words_makes_none():
    """In the two modules between, the set is the loop's own; no page or script of the console, Pocket or site names it."""
    for rel in READS_ONLY:
        assert says(modules()[rel]) == []
    pages = [p for p in SRC.rglob("*") if p.suffix in (".js", ".mjs", ".html") and "node_modules" not in p.parts]
    assert pages and not [p for p in pages if "ablate" in p.read_text(encoding="utf-8", errors="replace")]


@pytest.mark.parametrize("source", [
    "runner.run(db, t, s, ablate=body['ablate'])\n", "from ..instance import ablation\n",
    "from ..instance.ablation import checked\n", "def f(*, ablate=()):\n    pass\n", "setup.ablate = ('composites',)\n",
    "setattr(setup, 'ablate', x)\n", "args = {'ablate': x}\n", "loop.Setup(db, p, **given)\n", "steps.advance(db, **given)\n"])
def test_the_scan_finds_the_ways_to_name_it(source):
    assert says(source)


def test_the_callers_of_a_task_pass_no_keywords_of_their_callers():
    """nervous.runner.run takes the switch by name only: each product call of it says its keywords out."""
    calls = [(rel, sorted(k.arg or "**" for k in node.keywords)) for rel, source in modules().items()
             if not rel.startswith("acceptance/") and "nervous" in source for node in ast.walk(ast.parse(source))
             if isinstance(node, ast.Call) and ast.unparse(node.func) in ("runner.run", "nervous_runner.run")]
    assert calls and not [c for c in calls if {"**", "ablate"} & set(c[1])], calls
