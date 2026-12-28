"""The continual-learning evaluator's boundary: `neuroscifi.acceptance.continual` imports the standard library and itself,
nothing of the product, and no product module imports it. Each scan is shown to find a planted violation."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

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
