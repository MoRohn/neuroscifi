"""The boundaries of the foresight package (PREDICTIVE directive 3, spec 1.1-1.2), by AST walks over src/, each scan
proved on planted source: foresight imports nothing of the packages it informs or that observe it, its pure modules
import no database module (the standard library and NumPy only, and each other), and no module outside
src/neuroscifi/foresight/ writes a foresight_ table or a foresight meta key."""
import ast
from pathlib import Path
import re
import sys

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
FORESIGHT = SRC / "foresight"
FORBIDDEN = ("nervous", "webcortex", "mcs", "learning", "sleep", "acceptance", "console", "pocket", "voice",
             "growth", "rest")
PURE = ("relations", "scorer", "estimate", "predictor", "select", "deliberate", "instinct")
STORE_SIDE = ("config", "store", "learn")
# The modules outside foresight/ that may name a foresight table in a writing statement: the migration that defines
# the tables and their forget triggers.
TABLE_SQL = {"instance/schema.py"}
# ... and that may name foresight's meta keys: the forget rules' settings register (a description, no write) and the
# checkpoints' carried rows (a restore copies the owner's current mode into the copy, as for every carried setting).
# The five-night evaluator's settings snapshot reads the mode with a SELECT and writes nothing (the test below holds it).
META_KEYS = {"instance/forget_rules.py", "instance/checkpoints.py", "acceptance/continual/live.py"}
KEYS = ("foresight.mode", "foresight.salt")
WRITE = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+"
                   r"[\"`\[]?foresight_\w+", re.IGNORECASE)


def _sources(root, skip=None):
    return {p.relative_to(SRC).as_posix(): p.read_text() for p in sorted(root.rglob("*.py"))
            if skip is None or skip not in p.parents}


def imported(source, rel):
    """Every module an import statement names, relative imports resolved, at any depth (a lazy import counts)."""
    package = ["neuroscifi", *Path(rel).parent.parts]
    out = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            out.add(module)
            if not node.module:
                out |= {f"{module}.{a.name}" for a in node.names}
            elif node.level:
                out |= {f"{module}.{a.name}" for a in node.names if f"{module}.{a.name}".count(".") == 2}
    out.discard("__future__")
    return out


def forbidden_imports(source, rel):
    return sorted(m for m in imported(source, rel)
                  if any(m == f"neuroscifi.{p}" or m.startswith(f"neuroscifi.{p}.") for p in FORBIDDEN))


def impure_imports(source, rel):
    """What a pure module imports beyond the standard library (sqlite3 excluded), NumPy and the other pure modules."""
    allowed_stdlib = set(sys.stdlib_module_names) - {"sqlite3"}
    pure = {f"neuroscifi.foresight.{m}" for m in PURE} | {"neuroscifi.foresight"}
    out = []
    for m in imported(source, rel):
        top = m.split(".")[0]
        if m in pure or (top in allowed_stdlib and top != "neuroscifi") or top == "numpy":
            continue
        out.append(m)
    return sorted(out)


def _strings(source):
    """Every string constant (f-string pieces included)."""
    return [n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def writes(source):
    """(foresight tables written, foresight meta keys named) by the string constants of one module."""
    strings = _strings(source)
    tables = sorted({m.group(0).split()[-1].strip("\"`[") for s in strings for m in WRITE.finditer(s)})
    keys = sorted({k for s in strings for k in KEYS if k in s})
    return tables, keys


# ---- the scans ------------------------------------------------------------------------------------------------------

def test_the_package_has_the_modules_scanned():
    assert {p.stem for p in FORESIGHT.glob("*.py")} == {"__init__", *PURE, *STORE_SIDE}


def test_foresight_imports_nothing_of_the_forbidden_packages():
    found = {rel: forbidden_imports(source, rel) for rel, source in _sources(FORESIGHT).items()}
    assert {rel: bad for rel, bad in found.items() if bad} == {}


def test_the_pure_modules_import_no_database_module():
    found = {rel: impure_imports(source, rel) for rel, source in _sources(FORESIGHT).items()
             if Path(rel).stem in PURE or Path(rel).stem == "__init__"}
    assert len(found) == len(PURE) + 1 and {rel: bad for rel, bad in found.items() if bad} == {}


def test_no_module_outside_foresight_writes_its_tables_or_keys():
    tables, keys = {}, {}
    for rel, source in _sources(SRC, skip=FORESIGHT).items():
        t, k = writes(source)
        if t and rel not in TABLE_SQL:
            tables[rel] = t
        if k and rel not in META_KEYS:
            keys[rel] = k
    assert tables == {} and keys == {}
    assert writes((SRC / "instance/schema.py").read_text())[0]                       # the scan sees the migration
    assert writes((SRC / "instance/checkpoints.py").read_text())[1] == ["foresight.mode"]


def test_the_five_night_snapshot_only_reads_the_mode():
    source = (SRC / "acceptance/continual/live.py").read_text()
    assert writes(source) == ([], ["foresight.mode"])
    assert not re.search(r"\b(?:INSERT|REPLACE|UPDATE|DELETE)\b[^\n]*\bmeta\b", source, re.IGNORECASE)


# ---- the scans, proved on planted source ----------------------------------------------------------------------------

@pytest.mark.parametrize("source, bad", [
    ("from ..nervous import record\n", ["neuroscifi.nervous", "neuroscifi.nervous.record"]),
    ("def f():\n    from neuroscifi.mcs import ledger\n", ["neuroscifi.mcs"]),
    ("import neuroscifi.webcortex.state as s\n", ["neuroscifi.webcortex.state"]),
    ("from .. import learning\n", ["neuroscifi.learning"]),
    ("from ..instance import store\nfrom . import relations\n", []),
    ("from ..sleeper import x\n", []),
])
def test_the_forbidden_import_scan_catches(source, bad):
    assert forbidden_imports(source, "foresight/store.py") == bad


@pytest.mark.parametrize("source, bad", [
    ("import sqlite3\n", ["sqlite3"]),
    ("from ..instance import store\n", ["neuroscifi.instance", "neuroscifi.instance.store"]),
    ("from . import store\n", ["neuroscifi.foresight.store"]),
    ("from .config import mode\n", ["neuroscifi.foresight.config"]),
    ("def f():\n    import requests\n", ["requests"]),
    ("import math, hashlib\nimport numpy as np\nfrom . import relations\nfrom .estimate import Cell\n", []),
])
def test_the_pure_import_scan_catches(source, bad):
    assert impure_imports(source, "foresight/scorer.py") == bad


@pytest.mark.parametrize("source, tables, keys", [
    ('db.execute("INSERT INTO foresight_assoc(id) VALUES(?)", (x,))\n', ["foresight_assoc"], []),
    ('db.execute("insert or replace into foresight_versions VALUES(1)")\n', ["foresight_versions"], []),
    ('q = f"UPDATE foresight_decisions SET chosen={c!r}"\n', ["foresight_decisions"], []),
    ('db.execute("DELETE FROM \\"foresight_corrections\\" WHERE 1")\n', ["foresight_corrections"], []),
    ('db.execute("INSERT INTO meta(key, value) VALUES(\'foresight.mode\', ?)")\n', [], ["foresight.mode"]),
    ('KEY = "foresight.salt"\n', [], ["foresight.salt"]),
    ('db.execute("SELECT * FROM foresight_decisions")\n', [], []),
    ('db.execute("UPDATE foresighted SET x=1")\n', [], []),
])
def test_the_write_scan_catches(source, tables, keys):
    assert writes(source) == (tables, keys)
