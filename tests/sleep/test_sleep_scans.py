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
FORBIDDEN_MODULES = {module for module, _ in FORBIDDEN_CALLS}
SQL_CALLS = ("execute", "executemany", "executescript")


def _tree(path):
    return ast.parse(path.read_text(), filename=str(path))


def _package(path):
    return "neuroscifi." + ".".join(path.relative_to(SRC).parent.parts) if path.parent != SRC else "neuroscifi"


def _base(node, package):
    """The module an ImportFrom reads from, relative imports resolved against `package`."""
    if not node.level:
        return node.module or ""
    parts = package.split(".")
    return ".".join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else []))


def _imports(path):
    """Every module a file imports (relative imports resolved), with the names it takes from each."""
    out = []
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            out += [(alias.name, None) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            out += [(_base(node, _package(path)), alias.name) for alias in node.names]
    return out


def _bindings(tree, package):
    """Each name an import binds -> the dotted path it stands for (aliases resolved: `import a.b as c` binds c to
    a.b, `import a.b` binds a to a, `from a import b as c` binds c to a.b)."""
    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else \
                    alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound[alias.asname or alias.name] = f"{_base(node, package)}.{alias.name}"
    return bound


def _dotted(node, bound):
    """The dotted path an expression names through the imports (attribute chains and getattr with a literal name
    followed), or None."""
    if isinstance(node, ast.Name):
        return bound.get(node.id)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value, bound)
        return f"{base}.{node.attr}" if base else None
    if _is_getattr(node) and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
        base = _dotted(node.args[0], bound)
        return f"{base}.{node.args[1].value}" if base else None
    return None


def _is_getattr(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" \
        and len(node.args) >= 2


def _forbidden(dotted):
    parts = dotted.split(".")
    return parts[-1] == "set_config" or tuple(parts[-2:]) in FORBIDDEN_CALLS


def _literal_sql(node):
    """A string literal, an f-string, or a concatenation of those: SQL whose words are all in the source."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and _literal_sql(node.left) \
        and _literal_sql(node.right)


def violations(source, package="neuroscifi.sleep"):
    """What section 3 forbids in one file of sleep/: a call of FORBIDDEN_CALLS or set_config however it is reached
    (an import of it, an alias, an attribute chain, getattr with a literal name, getattr with a computed name on a
    forbidden module), and SQL passed to execute/executemany/executescript that is not a literal (so the table scan
    cannot miss a table). Each as "line: what"."""
    tree = ast.parse(source)
    bound = _bindings(tree, package)
    found = [f"{node.lineno}: imports {path}" for node in ast.walk(tree)
             if isinstance(node, (ast.Import, ast.ImportFrom))
             for name, path in _bindings(ast.Module(body=[node], type_ignores=[]), package).items()
             if _forbidden(path)]
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            dotted = _dotted(node, bound)
            if node.attr == "set_config" or dotted and _forbidden(dotted):
                found.append(f"{node.lineno}: calls {dotted or node.attr}")
        elif _is_getattr(node):
            dotted = _dotted(node, bound)
            target = _dotted(node.args[0], bound)
            if dotted and _forbidden(dotted):
                found.append(f"{node.lineno}: calls {dotted}")
            elif not dotted and target and target.split(".")[-1] in FORBIDDEN_MODULES:
                found.append(f"{node.lineno}: getattr with a computed name on {target}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in SQL_CALLS:
            if not node.args or not _literal_sql(node.args[0]):
                found.append(f"{node.lineno}: {node.func.attr} of SQL that is not a literal")
    return found


def _modules(path):
    return {f"{m}.{n}" if n and (SRC.parent / Path(*f"{m}.{n}".split("."))).with_suffix(".py").exists()
            or n and (SRC.parent / Path(*f"{m}.{n}".split("."))).is_dir() else m for m, n in _imports(path)}


def test_the_scans_read_the_package():
    assert {p.name for p in SLEEP} >= {"cycle.py", "admit.py", "foreground.py", "cli.py", "refs.py", "config.py",
                                       "window.py", "phases.py", "agenda.py", "snapshot.py", "report.py"}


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
    # importlib.resources only, in report.py only, to read the one data file shipped in this package (16: phase E's
    # verdicts): files() of the literal package name and no other attribute of it
    allowed = {("importlib", "resources")} if path.name == "report.py" else set()
    assert not [(m, n) for m, n in _imports(path) if m.split(".")[0] in ("importlib", "imp", "runpy", "pkgutil",
                                                                         "zipimport") and (m, n) not in allowed]
    assert {(m, n) for m, n in _imports(path) if m.split(".")[0] == "importlib"} == allowed
    if allowed:
        tree = _tree(path)
        bound = _bindings(tree, _package(path))
        used = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                and (_dotted(n.value, bound) or "").startswith("importlib")]
        assert used and all(n.attr == "files" for n in used)
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and any(n.func is u for u in used)]
        assert calls and all([ast.literal_eval(a) for a in c.args] == ["neuroscifi.sleep"] for c in calls)
    calls = [n for n in ast.walk(_tree(path)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert not [c for c in calls if c.func.id in ("__import__", "exec", "eval", "compile")]


# What sleep may call in the measurement core (16, S1-C rule 6): competence's registry, calibration and retention,
# the sentinel's check and the status views; and in the orchestrator: queue a task as recheck.submit does (prepare,
# duplicate, the in-transaction day's count, insert), find it by its tag, read it, cancel it. Nothing else.
MCS_READS = {"neuroscifi.mcs.competence." + n for n in ("registry", "calibration", "retention", "EXTERNAL_FAMILIES")} \
    | {"neuroscifi.mcs.sentinel.check", "neuroscifi.mcs.status.plasticity_view"}
ORCHESTRATOR_CALLS = {"neuroscifi.webcortex.orchestrator." + n for n in (
    "prepare", "duplicate", "_within_task_count", "insert", "by_request", "get", "cancel", "screen")}


def _reached(source, package, prefix):
    """The dotted names below `prefix` a source reaches: attribute chains AND plain names bound by `from ... import
    name` (S1C_REVIEW M5), aliases resolved through the imports."""
    tree = ast.parse(source)
    bound = _bindings(tree, package)
    return {d for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))
            for d in [_dotted(n, bound)] if d and d.startswith(prefix) and d.count(".") > prefix.count(".")}


def reach_violations(source, package="neuroscifi.sleep"):
    """What rule 6 forbids sleep to reach: an MCS name outside MCS_READS, an orchestrator name outside
    ORCHESTRATOR_CALLS, a webcortex function that launches research (submit, launch, idle, reflect, run) other than
    recheck.submit."""
    found = sorted(_reached(source, package, "neuroscifi.mcs.") - MCS_READS)
    found += sorted(_reached(source, package, "neuroscifi.webcortex.orchestrator.") - ORCHESTRATOR_CALLS)
    found += sorted(d for d in _reached(source, package, "neuroscifi.webcortex.")
                    if d.rsplit(".", 1)[-1] in ("submit", "launch", "idle", "reflect", "run")
                    and d != "neuroscifi.webcortex.recheck.submit" and d not in found)
    return found


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleep_reads_mcs_only_through_its_read_functions_and_queues_only_as_recheck_does(path):
    assert reach_violations(path.read_text(), _package(path)) == []
    assert not [m for m in _modules(path) if m.startswith("neuroscifi.acceptance")]


@pytest.mark.parametrize("source", [
    # the reviewer's three planted calls (S1C_REVIEW M5), and their attribute forms
    "from ..webcortex.orchestrator import submit as queue\n\ndef f(db):\n    queue(db, 'x', 0)\n",
    "from ..webcortex.autonomy import idle\n\ndef f(db):\n    idle(db, 0)\n",
    "from ..mcs.competence import record\n\ndef f(db):\n    record(db)\n",
    "from ..webcortex import orchestrator\n\ndef f(db):\n    orchestrator.submit(db, 'x', 0)\n",
    "from ..webcortex import autonomy as a\n\ndef f(db):\n    a.idle(db, 0)\n",
    "from ..mcs import competence\n\ndef f(db):\n    competence.record(db)\n",
    "from ..webcortex.scheduler import run\n\ndef f(db):\n    run(db)\n",
])
def test_the_reach_scan_catches_a_planted_call(source):
    assert reach_violations(source)


def test_the_reach_scan_passes_what_sleep_may_reach():
    source = ("from ..webcortex import orchestrator, recheck\nfrom ..mcs.competence import registry\n\n"
              "def f(db, pick, admitted, now):\n    orchestrator.prepare(db, 'x', now)\n"
              "    recheck.submit(db, pick, admitted, now)\n    registry(db, as_of=now)\n")
    assert reach_violations(source) == []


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
def test_sleep_calls_none_of_the_forbidden_functions_and_passes_only_literal_sql(path):
    taken = {n for m, n in _imports(path) if n}
    assert "set_config" not in taken and not {name for _, name in FORBIDDEN_CALLS} & taken
    assert violations(path.read_text(), _package(path)) == []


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
        assert "refs.checked(value, strict=True)" in ast.unparse(writer)
    if path.name == "cli.py":
        assert not SQL_WRITE.search(path.read_text())                     # it prints JSON; it writes no SQL


@pytest.mark.parametrize("source", [
    # the reviewer's two planted violations
    "from ..webcortex import strategies as strat\n\ndef f(db):\n    strat.record(db)\n",
    "def f(db):\n    table = 'web_feedback'\n    db.execute('UPDATE ' + table + \" SET effect='x'\")\n",
    # and the other ways to reach a forbidden function or hide a table
    "from ..mcs import sentinel\n\ndef f(db, now):\n    sentinel.enforce(db, [], now)\n",
    "import neuroscifi.webcortex.strategies as s\n\ndef f(db):\n    s.record(db)\n",
    "import neuroscifi.webcortex.strategies\n\ndef f(db):\n    neuroscifi.webcortex.strategies.record(db)\n",
    "from .. import webcortex\n\ndef f(db):\n    webcortex.strategies.record(db)\n",
    "from ..webcortex.strategies import record as keep\n\ndef f(db):\n    keep(db)\n",
    "from ..webcortex import strategies\n\ndef f(db):\n    getattr(strategies, 'record')(db)\n",
    "from ..webcortex import strategies\n\ndef f(db, name):\n    getattr(strategies, name)(db)\n",
    "from .. import webcortex\n\ndef f(db):\n    getattr(webcortex, 'consolidate').run(db)\n",
    "def f(db, sql):\n    db.executescript(sql)\n",
    "def f(db, rows):\n    db.executemany(f'INSERT INTO sleep_steps VALUES (?)' if rows else rows, rows)\n",
])
def test_the_scans_catch_a_planted_violation(source):
    """The self-test calls the real scan (violations) on planted source."""
    assert violations(source)


def test_the_scan_passes_clean_source():
    source = ("from ..webcortex import strategies as strat\nfrom . import refs\n\ndef f(db):\n"
              "    strat.top(db)\n    refs.checked({})\n    db.execute('SELECT 1 FROM ' + 'meta')\n"
              "    db.execute(f'SELECT {1}')\n")
    assert violations(source) == []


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


@pytest.mark.parametrize("value", [
    {"subject": "Is my divorce lawyer cheating me? see knowledge 12"},
    {"note": "a plain sentence: with a colon"},
    ["Work_Done"],
    {"Subject": 1},
    {"x" * 65: 1},
    {"word": ""},
])
def test_checked_strict_refuses_free_text_in_values_and_keys(value):
    """16.15: every string in a step result, `spent` or a report is a fixed word or a whole reference."""
    assert "free_text" in refs.WORDS
    with pytest.raises(ValueError, match="free_text"):
        refs.checked(value, strict=True)


def test_checked_strict_allows_fixed_words_references_and_plain_values():
    value = {"tasks": [f"task:{TASK}", "knowledge:3", "sla_" + "b" * 32], "closing": "work_done",
             "phase": "close", "accepted": 3, "money": 0.5, "exceeded": True, "stop": None, "seen": 1.5}
    assert refs.checked(value, strict=True) is value
    with pytest.raises(ValueError, match="bare_id"):                      # the other rules still hold
        refs.checked([CLAIM], strict=True)
