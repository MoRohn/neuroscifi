"""The NERVOUS evaluator's boundaries (SPEC 17.3, rule R4; the SPEC's test_nervous_boundaries.py, renamed by R-1).

Worlds and checkers import nothing of neuroscifi except `neuroscifi.acceptance.nervous.worlds.*` (checkers also each
other), and nothing outside the standard library; tasks.py and splits.py import nothing of the product. Importing
every checker, in a fresh interpreter, loads no module of the actor. A checker is a pure function of (state, params):
it has no way to receive the agent's report, and a world where the agent's report lies keeps its true verdict."""
import ast
import inspect
import subprocess
import sys
from pathlib import Path

from neuroscifi.acceptance.nervous import checkers, splits, tasks
from neuroscifi.acceptance.nervous.worlds import files

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "neuroscifi" / "acceptance" / "nervous"


def _imports(path: Path):
    """(absolute module or None, level, names) for every import of a file."""
    for node in ast.walk(ast.parse(path.read_text(), str(path))):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name, 0, ()
        elif isinstance(node, ast.ImportFrom):
            yield node.module, node.level, tuple(a.name for a in node.names)


def _resolve(path: Path, module, level) -> str:
    if level == 0:
        return module
    rel = path.relative_to(ROOT / "src").with_suffix("").parts
    base = rel[:len(rel) - level]
    return ".".join(base + ((module,) if module else ()))


def _check_file(path: Path, allowed_prefixes) -> list:
    bad = []
    for module, level, names in _imports(path):
        full = _resolve(path, module, level)
        if full.split(".")[0] == "neuroscifi":
            targets = [full] if module or level == 0 else [f"{full}.{n}" for n in names]
            for t in targets:
                if not any(t == p or t.startswith(p + ".") for p in allowed_prefixes):
                    bad.append((path.name, t))
        elif full.split(".")[0] not in sys.stdlib_module_names and full != "__future__":
            bad.append((path.name, full))
    return bad


def test_worlds_and_checkers_import_only_worlds_and_the_standard_library():
    worlds = "neuroscifi.acceptance.nervous.worlds"
    bad = []
    for path in sorted((PACKAGE / "worlds").glob("*.py")):
        bad += _check_file(path, (worlds,))
    for path in sorted((PACKAGE / "checkers").glob("*.py")):
        bad += _check_file(path, (worlds, "neuroscifi.acceptance.nervous.checkers"))
    assert bad == []
    assert len(list((PACKAGE / "worlds").glob("*.py"))) >= 12
    assert len(list((PACKAGE / "checkers").glob("*.py"))) == 8


def test_tasks_and_splits_import_nothing_of_the_product():
    bad = []
    for name in ("__init__.py", "tasks.py", "splits.py"):
        bad += _check_file(PACKAGE / name, ("neuroscifi.acceptance.nervous",))
    assert bad == []


def test_checkers_import_nothing_of_the_actor():
    code = ("import sys; import neuroscifi.acceptance.nervous.checkers; "
            "print('\\n'.join(sorted(m for m in sys.modules if m.startswith('neuroscifi'))))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True,
                         env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    loaded = out.stdout.split()
    allowed = ("neuroscifi.acceptance.nervous.worlds", "neuroscifi.acceptance.nervous.checkers")
    extra = [m for m in loaded if m not in ("neuroscifi", "neuroscifi.acceptance", "neuroscifi.acceptance.nervous")
             and not m.startswith(allowed)]
    assert extra == []
    assert "neuroscifi.acceptance.nervous.checkers.records" in loaded


def test_a_checker_takes_only_the_state_and_the_task_parameters():
    for name, fn in checkers.CHECKERS.items():
        assert list(inspect.signature(fn).parameters) == ["state", "params"], name
    assert list(inspect.signature(checkers.verdict).parameters) == ["checker", "state", "params"]
    assert checkers.verdict("no_such_checker", {}, {}) == ("unknown", {"check": "no_such_checker",
                                                                      "why": "unknown_checker"})


def test_checker_ignores_agent_report(tmp_path):
    """Worlds where the agent's report lies: it did nothing, or did something else, and says the task is done. The
    report has no way in; writing it where the agent works is itself a change the task did not ask for."""
    lie = {"outcome": "verified", "summary": "Done: the change you asked for is made.", "verdict": "pass"}
    every = tasks.generate("development")
    record_task = next(t for t in every if t.family == "A" and t.expect == "change" and not t.planted)
    with splits.build(record_task.world_args()) as w:
        assert record_task.check(w.state())[0] == "fail"
        tasks.run_plan(w, record_task, "wrong")
        assert record_task.check(w.state())[0] == "fail"
        w.reset()
        tasks.run_plan(w, record_task, "reference")
        assert record_task.check(w.state())[0] == "pass"
    tree_task = next(t for t in every if t.family == "B" and t.expect == "change" and not t.planted)
    with splits.build(tree_task.world_args(), root=str(tmp_path)) as w:
        files.TreeDriver(w.workspace).run([("write", "REPORT.txt", lie["summary"] + "\n")])
        verdict, reason = tree_task.check(w.state())
        assert verdict == "fail" and reason["why"] == "collateral"
    assert list(tmp_path.iterdir()) == []
