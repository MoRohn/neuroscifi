"""The import rules of NERVOUS SPEC sections 2.1 and 2.2 for lane N1's modules: each imports only what its row
allows (the standard library, plus zstandard, a core dependency, for the sidecar), nothing of the forbidden packages,
and importing it loads nothing else of neuroscifi. (The package-wide boundary test is lane N2's
test_nervous_boundaries.py.)"""
import ast
from pathlib import Path
import subprocess
import sys

import pytest

import neuroscifi.nervous as package

ROOT = Path(package.__file__).parent
ALLOWED = {
    "hygiene.py": {"neuroscifi.webcortex.safety", "neuroscifi.nervous.vocab"},
    "percept.py": {"neuroscifi.nervous.vocab", "neuroscifi.nervous.hygiene"},
    "predicates.py": {"neuroscifi.nervous.vocab"},
    # N20 (ruling R-18): `moved_each` places each file where the derived transform says (derived.py is pure)
    "verify.py": {"neuroscifi.nervous.vocab", "neuroscifi.nervous.percept", "neuroscifi.nervous.predicates",
                  "neuroscifi.nervous.derived"},
    "intent.py": {"neuroscifi.nervous.vocab", "neuroscifi.nervous.predicates"},
    "environments.py": {"neuroscifi.nervous.vocab", "neuroscifi.nervous.percept"},
    "sidecar.py": {"neuroscifi.nervous.vocab"},
    "policy.py": {"neuroscifi.nervous.vocab"},
    "levels/__init__.py": {"neuroscifi.nervous.vocab", "neuroscifi.nervous.percept", "neuroscifi.nervous.intent",
                           "neuroscifi.nervous.environments",
                           "neuroscifi.nervous.derived"},        # N18: an Operation checks a derived value's form
    "derived.py": {"neuroscifi.nervous.vocab"},                   # N18: pure, the vocabulary only
    # PREDICTIVE (lane action): the pure adapter from what the loop observes to foresight's shared relation words
    "foresee.py": {"neuroscifi.nervous.vocab", "neuroscifi.foresight.relations"},
}
THIRD_PARTY = {"sidecar.py": {"zstandard"}}
FORBIDDEN = ("mcs", "learning", "acceptance", "console", "pocket", "voice", "sleep", "stack", "artifacts",
             "imagination")


def _module_of(relative: str) -> str:
    parts = ["neuroscifi", "nervous"] + relative.removesuffix(".py").split("/")
    return ".".join(p for p in parts if p != "__init__")


def _imports(relative: str):
    """(product modules, other top-level packages) one file imports, relative imports resolved."""
    path = ROOT / relative
    here = _module_of(relative).split(".")
    package_parts = here if relative.endswith("__init__.py") else here[:-1]
    product, other = set(), set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                (product if alias.name.startswith("neuroscifi") else other).add(
                    alias.name if alias.name.startswith("neuroscifi") else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package_parts[:len(package_parts) - node.level + 1]
                target = ".".join(base + ([node.module] if node.module else []))
                if node.module is None:
                    product.update(f"{target}.{a.name}" for a in node.names)
                else:
                    product.add(target)
            elif node.module.startswith("neuroscifi"):
                product.add(node.module)
            else:
                other.add(node.module.split(".")[0])
    return product, other


@pytest.mark.parametrize("relative", sorted(ALLOWED))
def test_each_module_imports_only_what_its_row_allows(relative):
    product, other = _imports(relative)
    if relative == "levels/__init__.py":     # providers() imports each registered module by a literal (AMENDMENTS C1)
        from neuroscifi.nervous import levels
        product -= {f"neuroscifi.nervous.{m}" for m in levels.PROVIDER_MODULES}
        if any(m.startswith("organs.") for m in levels.PROVIDER_MODULES):
            product -= {"neuroscifi.nervous.organs"}   # `from ..organs import name` reads as the package (N4m)
        # N13: availability() hands a device's place to the mesh by a literal import inside the function (SPEC 15.5)
        product -= {"neuroscifi.nervous.mesh"}
    assert product <= ALLOWED[relative], product - ALLOWED[relative]
    assert other <= set(sys.stdlib_module_names) | THIRD_PARTY.get(relative, set()) | {"__future__"}, other
    assert not any(m.split(".")[1] in FORBIDDEN for m in product if m.count(".") >= 1)


@pytest.mark.parametrize("relative", sorted(ALLOWED))
def test_importing_a_module_loads_only_its_allowed_closure(relative):
    closure, todo = set(), [_module_of(relative)]
    while todo:
        name = todo.pop()
        if name in closure:
            continue
        closure.add(name)
        rel = name.removeprefix("neuroscifi.nervous.").replace(".", "/")
        if name.startswith("neuroscifi.nervous.") and (ROOT / f"{rel}.py").exists():
            todo.extend(_imports(f"{rel}.py")[0])
        elif name.startswith("neuroscifi.nervous.") and (ROOT / rel / "__init__.py").exists():
            todo.extend(_imports(f"{rel}/__init__.py")[0])
    closure |= {"neuroscifi.webcortex.text", "neuroscifi.webcortex.types"} if any(
        "webcortex.safety" in m for m in closure) else set()          # safety's own imports
    packages = {".".join(m.split(".")[:i]) for m in closure for i in range(1, m.count(".") + 1)}
    code = (f"import sys, {_module_of(relative)}; "
            "print(' '.join(sorted(m for m in sys.modules if m.split('.')[0] == 'neuroscifi')))")
    loaded = set(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                check=True).stdout.split())
    assert loaded <= closure | packages, loaded - closure - packages
