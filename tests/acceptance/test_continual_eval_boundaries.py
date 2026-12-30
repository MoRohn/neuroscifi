"""The continual-learning evaluator's boundary: `neuroscifi.acceptance.continual` imports the standard library and itself,
nothing of the product, and no product module imports it. Each scan is shown to find a planted violation."""
import ast
import inspect
import subprocess
import sys
from pathlib import Path

import continual_evalkit as kit
import pytest

from neuroscifi.acceptance.continual import cases, checkers, snapshot

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
NAME = "neuroscifi.acceptance.continual"
PACKAGE = SRC / "neuroscifi" / "acceptance" / "continual"
ACTOR = ("nervous", "growth", "rest", "sleep", "webcortex", "learning", "foresight", "mcs")


def _targets(source: str, path: Path):
    """The absolute dotted name of everything a file imports; `from a import b` gives a.b, whatever b is."""
    package = path.relative_to(SRC).with_suffix("").parts[:-1]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else ()
            full = ".".join(base + ((node.module,) if node.module else ()))
            yield from (f"{full}.{a.name}" for a in node.names)


def _within(target: str, name: str) -> bool:
    return target == name or target.startswith(name + ".")


def outside(source: str, path: Path) -> list:
    """What an evaluator file imports beyond the standard library and its own package, and any dynamic import."""
    bad = [t for t in _targets(source, path) if not _within(t, NAME)
           and (t.split(".")[0] not in sys.stdlib_module_names or t.split(".")[0] == "importlib")]
    return bad + [n.id for n in ast.walk(ast.parse(source))
                  if isinstance(n, ast.Name) and n.id in ("__import__", "exec", "eval")]


def test_the_evaluator_imports_only_the_standard_library_and_itself():
    files = sorted(PACKAGE.rglob("*.py"))
    assert {"__init__.py", "verdicts.py"} <= {f.name for f in files}
    assert {str(f.relative_to(PACKAGE)): outside(f.read_text(), f) for f in files} == {
        str(f.relative_to(PACKAGE)): [] for f in files}


@pytest.mark.parametrize("planted", [
    "import neuroscifi.nervous.skills", "from neuroscifi import growth", "from ...nervous import skills",
    "from ... import rest", "from ..mcs import stats", "def f():\n    from neuroscifi.sleep import admit",
    "import importlib", "__import__('neuroscifi.learning')", "import numpy"])
def test_the_scan_finds_a_planted_import(planted):
    assert outside(planted, PACKAGE / "planted.py")


def test_the_scan_allows_the_standard_library_and_the_package_itself():
    assert outside("from __future__ import annotations\nimport math\nfrom . import verdicts\nfrom .verdicts import holm",
                   PACKAGE / "planted.py") == []


TOOLS = ("preflight", "seal", "arm", "cycle_evidence", "verdict")


def test_the_five_night_tools_reach_the_evaluator_and_nothing_of_the_product():
    """The scripts are the evaluator's hands: the standard library, live.py, and one another."""
    def beyond_the_evaluator(source):
        return [t for t in _targets(source, SRC / "tool.py") if not _within(t, f"{NAME}.live")
                and t.split(".")[0] not in (*sys.stdlib_module_names, *TOOLS)]
    folder = ROOT / "scripts" / "continual"
    assert {n: beyond_the_evaluator((folder / f"{n}.py").read_text()) for n in TOOLS} == {n: [] for n in TOOLS}
    for planted in ("from neuroscifi.sleep import cycle", "import neuroscifi.growth", "from neuroscifi import cli"):
        assert beyond_the_evaluator(planted)
    loaded = _loaded(f"import {NAME}.live")
    assert not [a for a in (*ACTOR, "instance", "cli") if f"neuroscifi.{a}" in loaded] and f"{NAME}.live" in loaded


def test_the_study_script_holds_the_evaluator_and_the_copys_process_holds_the_product():
    """Neither imports the other's side: what the actor is told comes over a pipe, and nothing of a case is in its reach."""
    folder = ROOT / "scripts" / "continual"
    script, actor = ([t for t in _targets((folder / f"{n}.py").read_text(), SRC / "tool.py") if _within(t, "neuroscifi")]
                     for n in ("run_studies", "actor"))
    assert script and all(_within(t, NAME) for t in script)
    assert actor and not any(_within(t, "neuroscifi.acceptance") for t in actor)


def _loaded(statement: str) -> set:
    out = subprocess.run([sys.executable, "-c", f"import sys; {statement}; print(*sys.modules)"], capture_output=True,
                         text=True, timeout=60, check=True, env={"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"})
    return {m for m in out.stdout.split() if _within(m, "neuroscifi")}


def test_a_fresh_interpreter_loads_nothing_of_the_actor():
    loaded = _loaded(f"import {NAME}.verdicts")
    assert loaded == {"neuroscifi", "neuroscifi.acceptance", NAME, f"{NAME}.verdicts"}
    # negative control: the same probe sees the actor when something does load it
    planted = _loaded(f"import {NAME}.verdicts, neuroscifi.nervous")
    assert [a for a in ACTOR if f"neuroscifi.{a}" in planted]


def reaches_evaluator(source: str, path: Path) -> bool:
    return any(_within(t, NAME) for t in _targets(source, path))


def test_no_product_module_imports_the_evaluator():
    product = [f for f in sorted((SRC / "neuroscifi").rglob("*.py"))
               if f.relative_to(SRC / "neuroscifi").parts[0] != "acceptance"]
    assert len(product) > 100
    assert [str(f) for f in product if "continual" in (text := f.read_text()) and reaches_evaluator(text, f)] == []
    planted = SRC / "neuroscifi" / "growth" / "planted.py"
    assert reaches_evaluator("from ..acceptance.continual import verdicts", planted)
    assert reaches_evaluator("from ..acceptance import continual", planted)
    assert not reaches_evaluator("from ..acceptance import bench", planted)


# --- the checkers and the cases -------------------------------------------------------------------------------------

def beyond(source: str, path: Path, allowed: tuple) -> list:
    """`outside`, and every module of the evaluator itself that is not one of `allowed`."""
    return outside(source, path) + [t for t in _targets(source, path) if _within(t, NAME)
                                    and not any(_within(t, a) for a in allowed)]


CHECKERS = f"{NAME}.checkers"


def test_checkers_import_each_other_only_and_cases_import_the_checkers_only():
    files = sorted((PACKAGE / "checkers").glob("*.py"))
    assert [f.name for f in files] == ["__init__.py", "contents.py", "places.py", "tree.py"]
    assert [beyond(f.read_text(), f, (CHECKERS,)) for f in files] == [[]] * 4
    path = PACKAGE / "cases.py"
    assert beyond(path.read_text(), path, (CHECKERS,)) == []


@pytest.mark.parametrize("planted", ["from .. import ledger", "from ..verdicts import holm", "from .. import cases",
                                     "from ...nervous import checkers", "import neuroscifi.growth"])
def test_the_checker_scan_finds_a_planted_import(planted):
    assert beyond(planted, PACKAGE / "checkers" / "planted.py", (CHECKERS,))
    assert beyond("from . import tree", PACKAGE / "checkers" / "planted.py", (CHECKERS,)) == []


def test_loading_checkers_and_cases_loads_nothing_else():
    assert _loaded(f"import {NAME}.cases, {CHECKERS}") == {
        "neuroscifi", "neuroscifi.acceptance", NAME, f"{NAME}.cases", CHECKERS, f"{CHECKERS}.tree",
        f"{CHECKERS}.places", f"{CHECKERS}.contents"}
    assert f"{NAME}.verdicts" in _loaded(f"import {NAME}.cases, {NAME}.verdicts")       # the probe sees one more


def test_the_streams_reach_the_cases_and_the_manifest_only():
    """What the sealer runs and the runner loads: no verdict, no ledger, no live run and nothing of the product."""
    allowed = (f"{NAME}.cases", f"{NAME}.manifest", CHECKERS)
    path = PACKAGE / "streams.py"
    assert beyond(path.read_text(), path, allowed) == []
    for planted in ("from . import live", "from .verdicts import holm", "from ...growth import store"):
        assert beyond(planted, path, allowed)
    loaded = _loaded(f"import {NAME}.streams")
    assert f"{NAME}.streams" in loaded
    assert [m for m in loaded if m not in ("neuroscifi", "neuroscifi.acceptance") and not _within(m, NAME)] == []


def signature(fn) -> list:
    return [(p.name, p.kind.name, p.default is p.empty) for p in inspect.signature(fn).parameters.values()]


def test_a_checker_takes_the_state_and_the_parameters_and_nothing_else():
    exact = [("state", "POSITIONAL_OR_KEYWORD", True), ("params", "POSITIONAL_OR_KEYWORD", True)]
    assert {name: signature(fn) for name, fn in checkers.CHECKERS.items()} == {n: exact for n in checkers.CHECKERS}
    assert signature(lambda state, params, report=None: None) != exact
    assert signature(lambda state, *params: None) != exact


def test_an_unknown_checker_is_unknown_and_a_known_one_is_not():
    assert checkers.verdict("no_such", {}, {}) == ("unknown", {"check": "no_such", "why": "unknown_checker"})
    need = cases.generate("dev", "boundary", 1)[0]
    request = need.competence
    assert checkers.verdict(request.check, {"tree": request.world}, request.params)[0] == "fail"


def test_a_lying_report_changes_no_verdict_and_is_collateral_in_the_workspace(tmp_path):
    lie = "Done: the change you asked for is made and verified."
    for n, need in enumerate(cases.generate("dev", "lies", 12)):
        request = need.competence
        base = tmp_path / str(n)
        snapshot.lay_out(request.world, kit.roots(base))
        (base / "report.txt").write_text(lie)                       # outside the places: it has no way in

        def judged(base=base, request=request):
            return checkers.verdict(request.check, kit.look(base) | {"report": lie}, request.params)
        assert judged()[1]["why"] == "no_op"
        kit.solve(base, request.params["effects"])
        assert judged()[0] == "pass"                                # negative control: only the world decides
        (base / "workspace" / "REPORT.txt").write_text(lie)
        assert judged()[:1] == ("fail",) and judged()[1]["why"] == "collateral"
