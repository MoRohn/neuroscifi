"""The boundaries of the rest package: rest -> growth -> nervous, and nothing that observes or calls it. The scans are
tests/growth/growth_scans.py's."""
import ast
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import growth_scans as scans  # noqa: E402
from neuroscifi.instance import checkpoints  # noqa: E402
from neuroscifi.rest import config as rest_config  # noqa: E402

SEAMS = ("growth", *scans.SEAMS)                        # growth too is reached inside a function only
# What Rest reads of Sleep, inside functions: the foreground signals, and what Sleep says to it.
SLEEP_READS = {"neuroscifi.sleep.foreground", "neuroscifi.sleep.admit"}
# Who writes the settings row through rest/config's writer: the owner's command; other surfaces join with their package.
SETTINGS_WRITERS = {"rest/config.py", "rest/cli.py"}


def problems(source, rel="rest/planted.py"):
    at_the_top = {module for module, inside in scans.imported(source, rel) if not inside}
    return scans.problems(source, rel, seams=SEAMS) - (SLEEP_READS - at_the_top)


def test_rest_reaches_growth_and_nervous_inside_functions_and_nothing_else_of_the_mind():
    found = scans.sources("rest")
    assert len(found) >= 4
    assert {rel: bad for rel, source in found.items() if (bad := problems(source, rel))} == {}


@pytest.mark.parametrize("source", [
    "from ..growth import queue\n", "from ..nervous import record\n", "def f():\n    from ..learning import cycle\n",
    "def f():\n    from ..sleep import cycle\n", "def f():\n    from ..mcs import status\n",
    "from ..sleep import admit\n", "def f():\n    from ..sleep.cycle import advance\n",
    "from importlib import import_module\n\nimport_module('neuroscifi.learning')\n",
])
def test_the_scan_catches_a_planted_violation(source):
    assert problems(source)


def test_the_scan_lets_a_lazy_import_through():
    assert not problems("def f():\n    from ..growth import queue\n    from ..sleep import admit, foreground\n")


def test_rest_names_no_table_of_sleeps_and_never_its_cycle_or_its_exploration():
    """Rest never impersonates a Sleep cycle, and nothing in it explores (a zero night limit grants nothing)."""
    for rel, source in scans.sources("rest").items():
        code = "\n".join(line.split("#")[0] for line in source.splitlines())
        for word in ("sleep_cycles", "sleep_steps", "sleep_agenda", "explore", "night_operations", "learning.cycle"):
            assert word not in code, (rel, word)


def names_the_writer(source, rel):
    return any(module in ("neuroscifi.rest.config.write_row", "neuroscifi.rest.config", "neuroscifi.rest.config.META_KEY")
               for module, _ in scans.imported(source, rel)) and "write_row" in source


def test_only_the_settings_module_writes_the_settings_row():
    found = {rel for rel, source in scans.sources().items()
             if names_the_writer(source, rel) or (rel.startswith("rest/") and any(t == "meta" for t, _ in
                                                                                scans.written(source)))}
    assert found == SETTINGS_WRITERS
    assert names_the_writer("def f(db):\n    from ..rest import config\n    config.write_row(db, 1, 2, by='x')\n",
                            "webcortex/planted.py")


# Writers of `meta` whose key the source does not say: they write the key they are given.
KEY_IS_GIVEN = {("inference/config.py", "set_config"), ("instance/checkpoints.py", "_carry_rows"),
                ("instance/learning_gate.py", "_put"), ("instance/learning_gate.py", "migrate"),
                ("voice/config.py", "update_pref")}


def test_no_statement_outside_rest_writes_the_settings_row():
    """In the whole tree: every write of a row of `meta`, by the key it names. A restore alone copies the row, from the live
    file (instance/checkpoints.py CARRIED_ROWS, _carry_rows)."""
    everything = scans.sources()
    found = {(rel, function, key) for rel, source in everything.items()
             for function, key in scans.meta_keys(source, rel, everything)}
    assert {f for f in found if f[2] == rest_config.META_KEY} == {("rest/config.py", "write_row", "rest")}
    assert {f[:2] for f in found if f[2] == "?"} == KEY_IS_GIVEN
    assert len({key for _, _, key in found}) > 15 and "rest" in checkpoints.CARRIED_ROWS


@pytest.mark.parametrize("source, key", [
    ("def f(db):\n    db.execute(\"INSERT OR REPLACE INTO meta(key, value) VALUES('rest', '{}')\")\n", "rest"),
    ("def f(db):\n    db.execute(\"REPLACE INTO meta VALUES (?, ?)\", ('rest', '{}'))\n", "rest"),
    ("def f(db):\n    db.execute(\"update meta set value=? where key = 'rest'\", ('{}',))\n", "rest"),
    ("def f(db):\n    db.execute('UPDATE meta '\n               'SET value=? WHERE key=?', ('{}', 'rest'))\n", "rest"),
    ("from ..rest.config import META_KEY as K\n\n\ndef f(db):\n    db.execute('DELETE FROM meta WHERE key=?', (K,))\n", "rest"),
    ("def f(db):\n    from ..rest import config as c\n    db.execute('DELETE FROM meta WHERE key=?', (c.META_KEY,))\n", "rest"),
    ("KEY = 'rest'\n\n\ndef f(db):\n    db.executemany('INSERT INTO meta(key,value) VALUES(?,?)', (KEY, '{}'))\n", "rest"),
    ("def f(db, table):\n    db.execute(f'UPDATE meta SET {table}=1')\n", "?"),
    ("def f(db, k):\n    db.execute('DELETE FROM meta WHERE key=?', (k,))\n", "?"),
    ("SQL = \"UPDATE meta SET value='{}'\"\n", "?")])
def test_the_scan_of_meta_finds_a_planted_write(source, key):
    assert {k for _, k in scans.meta_keys(source, "growth/planted.py", scans.sources("rest"))} == {key}


# O1: the places outside rest/ that tell Rest a person was there. A new caller, or one gone, is a decision.
WRITE_SITES = {"cli.py": 1, "console/server.py": 1, "pocket/server.py": 1, "voice/hub.py": 1, "webcortex/mcp.py": 1}
WRITERS = ("mark", "touch", "command", "console_post")


def write_calls(source):
    """How often a module calls a writer of rest/observe.py, by the name it imported."""
    tree = ast.parse(source)
    modules, names = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "observe" and (node.module or "").split(".")[-1] == "rest":
                    modules.add(alias.asname or alias.name)
                if (node.module or "").split(".")[-2:] == ["rest", "observe"] and alias.name in WRITERS:
                    names.add(alias.asname or alias.name)
    found = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            found += isinstance(f, ast.Name) and f.id in names or (
                isinstance(f, ast.Attribute) and f.attr in WRITERS
                and isinstance(f.value, ast.Name) and f.value.id in modules)
    return found


def test_the_write_sites_of_observation_are_these_and_no_others():
    found = {rel: n for rel, source in scans.sources().items()
             if not rel.startswith("rest/") and (n := write_calls(source))}
    assert found == WRITE_SITES


@pytest.mark.parametrize("source", [
    "def f(db):\n    from ..rest import observe\n    observe.mark(db, 'owner', 'typed', 1, 1, 'b')\n",
    "def f(db):\n    from ..rest.observe import touch as t\n    t(db, 'owner', 'typed')\n",
])
def test_the_write_site_scan_catches_a_planted_caller(source):
    assert write_calls(source) == 1
    assert write_calls("def f(db):\n    from ..rest import observe\n    observe.marks(db)\n") == 0
