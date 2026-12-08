"""The rules of sleep spec section 3, each by a scan of the source (S1-B2), and the references helper (sleep/refs.py)
every writer of sleep's JSON columns goes through."""
import ast
from pathlib import Path
import re

import pytest

import neuroscifi
from neuroscifi.sleep import refs

SRC = Path(neuroscifi.__file__).resolve().parent
SLEEP = sorted((SRC / "sleep").glob("*.py"))
# SQL as this code writes it (upper-case keywords; an upsert's "DO UPDATE SET" names no table)
SQL_WRITE = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|(?<!DO )UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM|REPLACE\s+INTO)\s+"
                       r"[\"`\[]?(\w+)")
WRITABLE = {"sleep_cycles", "sleep_steps", "sleep_agenda", "sleep_snapshots", "meta"}
FORBIDDEN_CALLS = {("evidence", "observe"), ("knowledge", "decide"), ("consolidate", "run"), ("strategies", "record"),
                   ("session", "once"), ("sentinel", "enforce")}
# The one function per file that may turn a value into JSON text: cycle._dumps (through refs.checked) for the three
# JSON columns; config.dump and config.budget_digest for the setting row; the CLI's --json output (it writes nothing).
JSON_WRITERS = {"cycle.py": {"_dumps"}, "config.py": {"dump", "budget_digest"}, "cli.py": {"_handler", "run"}}


def _tree(path):
    return ast.parse(path.read_text(), filename=str(path))


def _imports(path):
    """Every module a file imports (relative imports resolved), with the names it takes from each."""
    out = []
    package = "neuroscifi." + ".".join(path.relative_to(SRC).parent.parts) if path.parent != SRC else "neuroscifi"
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            out += [(alias.name, None) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".")
                base = ".".join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else []))
            out += [(base, alias.name) for alias in node.names]
    return out


def _modules(path):
    return {f"{m}.{n}" if n and (SRC.parent / Path(*f"{m}.{n}".split("."))).with_suffix(".py").exists()
            or n and (SRC.parent / Path(*f"{m}.{n}".split("."))).is_dir() else m for m, n in _imports(path)}


def test_the_scans_read_the_package():
    assert {p.name for p in SLEEP} >= {"cycle.py", "admit.py", "foreground.py", "cli.py", "refs.py", "config.py",
                                       "window.py"}


@pytest.mark.parametrize("path", [SRC / "instance" / "store.py", SRC / "instance" / "schema.py",
                                  *sorted((SRC / "mcs").glob("*.py"))], ids=lambda p: p.name)
def test_mcs_store_and_schema_never_import_sleep(path):
    assert not [m for m in _modules(path) if m == "neuroscifi.sleep" or m.startswith("neuroscifi.sleep.")]


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleep_imports_no_measurement_and_no_model_and_only_literal_imports(path):
    modules = _modules(path)
    assert not [m for m in modules if m.startswith("neuroscifi.acceptance")]
    assert not [m for m in modules if m.startswith("neuroscifi.inference") and m != "neuroscifi.inference.ledger"]
    assert not [m for m in modules if m.startswith(("neuroscifi.voice", "neuroscifi.webcortex.bench"))]
    assert not [m for m in modules if m.split(".")[0] in ("importlib", "imp", "runpy", "pkgutil", "zipimport")]
    calls = [n for n in ast.walk(_tree(path)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert not [c for c in calls if c.func.id in ("__import__", "exec", "eval", "compile")]


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleep_reads_no_path_of_the_repository(path):
    text = path.read_text()
    assert "__file__" not in text and "webcortex/bench" not in text and "parents[" not in text


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleep_writes_only_its_own_tables_and_never_with_insert_or_replace(path):
    strings = [n.value for n in ast.walk(_tree(path)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    strings += ["".join(v.value for v in n.values if isinstance(v, ast.Constant)) for n in ast.walk(_tree(path))
                if isinstance(n, ast.JoinedStr)]
    written = {m.group(1).lower() for s in strings for m in SQL_WRITE.finditer(s)}
    assert written <= WRITABLE, written
    assert not [s for s in strings if re.search(r"\bOR\s+REPLACE\b|\bREPLACE\s+INTO\b", s, re.I)]


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleep_calls_none_of_the_forbidden_functions(path):
    tree = _tree(path)
    taken = {n for m, n in _imports(path) if n}
    assert "set_config" not in taken and not {name for _, name in FORBIDDEN_CALLS} & taken
    bound = {}
    for m, n in _imports(path):
        bound[n or m.split(".")[0]] = f"{m}.{n}" if n else m
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr != "set_config", f"{path.name}:{node.lineno}"
            if isinstance(node.value, ast.Name) and node.value.id in bound:
                module = bound[node.value.id].rsplit(".", 1)[-1]
                assert (module, node.attr) not in FORBIDDEN_CALLS, f"{path.name}:{node.lineno}"


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_json_text_is_made_only_by_the_one_writer_of_each_file(path):
    """The three JSON columns (sleep_cycles.spent and .report, sleep_steps.result) are written only through
    cycle._dumps, which passes the value through refs.checked."""
    allowed = JSON_WRITERS.get(path.name, set())
    tree = _tree(path)
    for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        dumps = [n for n in ast.walk(function) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr in ("dumps", "dump") and getattr(n.func.value, "id", None) == "json"]
        if dumps:
            assert function.name in allowed, f"{path.name}: {function.name} makes JSON text"
    if path.name == "cycle.py":
        writer = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_dumps")
        assert "refs.checked(value)" in ast.unparse(writer)
    if path.name == "cli.py":
        assert not SQL_WRITE.search(path.read_text())                     # it prints JSON; it writes no SQL


def test_the_scans_catch_a_forbidden_call(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("from ..mcs import sentinel\n\ndef f(db, now):\n    sentinel.enforce(db, [], now)\n")
    tree = ast.parse(bad.read_text())
    found = [(n.value.id, n.attr) for n in ast.walk(tree) if isinstance(n, ast.Attribute)]
    assert ("sentinel", "enforce") in found and ("sentinel", "enforce") in FORBIDDEN_CALLS


# ---- sleep/refs.py ----------------------------------------------------------------------------------------------------------

TASK = "123e4567-e89b-42d3-a456-426614174000"
CLAIM = "0123456789abcdef01234567"


@pytest.mark.parametrize("kind, id, text", [
    ("knowledge", 12, "knowledge:12"), ("hypothesis", "7", "hypothesis:7"), ("prediction", 3, "prediction:3"),
    ("feedback", 99, "feedback:99"), ("claim", CLAIM, f"claim:{CLAIM}"),
    ("task", TASK, f"task:{TASK}")])
def test_ref_writes_each_kinds_reference(kind, id, text):
    assert refs.ref(kind, id) == text and refs.is_ref(text)


@pytest.mark.parametrize("kind, id, word", [
    ("memory", 1, "ref_bad_kind"), ("knowledge", 0, "ref_bad_id"), ("knowledge", "01", "ref_bad_id"),
    ("knowledge", True, "ref_bad_id"), ("knowledge", 2 ** 63, "ref_bad_id"), ("task", TASK.upper(), "ref_bad_id"),
    ("task", "x", "ref_bad_id"), ("claim", "abc", "ref_bad_id"), ("claim", "knowledge-4-0", "ref_bad_id"),
    ("hypothesis", -1, "ref_bad_id")])
def test_ref_refuses_a_bad_kind_or_id(kind, id, word):
    with pytest.raises(ValueError, match=word):
        refs.ref(kind, id)


def test_the_shapes_are_the_schemas():
    from neuroscifi.instance import schema
    assert set(refs.KINDS) == set(schema.SLEEP_REF_TABLES) == set(schema.SLEEP_REF_ID)
    assert all(refs._SHAPES[k].pattern == schema.SLEEP_REF_ID[k] for k in refs.KINDS)


def test_is_ref_knows_whole_references_and_agenda_ids_only():
    assert refs.is_ref("sla_" + "a" * 32)
    for text in ("knowledge:", "knowledge:x", "task:skipped", "accepted", "knowledge:1 ", " knowledge:1", 7, None):
        assert not refs.is_ref(text)


@pytest.mark.parametrize("value, word", [
    ({"note": "submitted task:" + TASK}, "embedded_ref"),
    (["knowledge:accepted"], "embedded_ref"),
    ({"task:skipped": 1}, "ref_key"),
    ({"knowledge:1": 1}, "ref_key"),
    ({"sla_" + "a" * 32: 1}, "ref_key"),
    ({1: "x"}, "bad_key"),
    ([TASK], "bare_id"),
    ({"claim": CLAIM}, "bare_id"),
    ({"from": "imagined:3"}, "foreign_ref"),
    (["artifact-12"], "foreign_ref"),
    ({"imagined:x": 1}, "foreign_ref"),
    ([float("nan")], "bad_number"),
    ({"set": {1, 2}}, "bad_type"),
    ((1, 2), "bad_type"),
    (b"bytes", "bad_type"),
])
def test_checked_refuses_what_a_forget_would_miss_or_destroy(value, word):
    assert word in refs.WORDS
    with pytest.raises(ValueError, match=word):
        refs.checked(value)


def test_checked_allows_references_words_and_counts_and_limits_the_depth():
    value = {"tasks": [f"task:{TASK}", "knowledge:3", "sla_" + "b" * 32], "accepted": 3, "share": 0.5, "on": True,
             "none": None, "note": "a plain sentence: with a colon"}
    assert refs.checked(value) is value
    deep = []
    for _ in range(refs.MAX_DEPTH):
        deep = [deep]
    assert refs.checked(deep) is deep
    with pytest.raises(ValueError, match="too_deep"):
        refs.checked([deep])
