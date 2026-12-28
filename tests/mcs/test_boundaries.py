"""The package boundary of MCS (ARCHITECTURE 2, 6.4), by an AST and SQL-string scan in the manner of
tests/webcortex/test_imagined_quarantine.py.

The rules are tables. A lane that adds a module to neuroscifi.mcs adds its row to MODULES (what of neuroscifi it
may import, as ARCHITECTURE 2 allows it), to PURE if it touches no database, to WRITES with the MCS tables it owns,
and to HOOKS for a product module that imports it; the scans below do not change. Every module of the package must
have a row, so a new module cannot slip past them."""
import ast
from pathlib import Path
import re

import pytest

import neuroscifi

SRC = Path(neuroscifi.__file__).parent

# Every module of neuroscifi.mcs, and the neuroscifi modules it may import (exact names or packages).
MODULES = {
    "mcs/__init__.py": set(),
    "mcs/contracts.py": set(),
    "mcs/registry.py": {"neuroscifi.mcs.contracts"},
    # Wave 4 lane 4-A: the arithmetic, and its readers (table, candidate): the belief path's tallies and change
    # detection, and the scope digest
    "mcs/plasticity.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.registry", "neuroscifi.mcs.lineage",
                          "neuroscifi.instance.beliefs",
                          "neuroscifi.instance.store"},    # Wave 4 lane 4-A part 3: active() reads the setting
    # Wave 4 lane 4-A part 3: the deficiency sweep (the only writer of mcs_deficiencies)
    "mcs/diagnose.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.registry", "neuroscifi.mcs.lineage",
                        "neuroscifi.mcs.plasticity", "neuroscifi.mcs.ledger", "neuroscifi.instance.store"},
    "mcs/lineage.py": {"neuroscifi.mcs.contracts", "neuroscifi.instance.store"},     # Wave 1 lane 1-A
    # Wave 1 lane 1-B: the belief path's counting rule and reading error (reading.next), the adapters' Web Cortex reads
    "mcs/ledger.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.lineage", "neuroscifi.instance.store",
                      "neuroscifi.instance.beliefs", "neuroscifi.webcortex.evolution"},
    # Wave 1 lane 1-C: the registries and surfaces (read only, but for the owner's setting in cli.py)
    "mcs/competence.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.ledger"},
    "mcs/status.py": {"neuroscifi.mcs.competence", "neuroscifi.mcs.contracts", "neuroscifi.mcs.ledger",
                      "neuroscifi.mcs.lineage", "neuroscifi.instance.store",
                      "neuroscifi.mcs.registry"},       # Wave 4 lane 4-C: the plasticity view (the default index)
    "mcs/cli.py": {"neuroscifi.mcs.competence", "neuroscifi.mcs.contracts", "neuroscifi.mcs.ledger",
                   "neuroscifi.mcs.status", "neuroscifi.instance.store", "neuroscifi.instance.errors",
                   "neuroscifi.resources.shared",
                   # Wave 4 lane 4-C: the owner's commands of section 15, and `session` (sweep, step, sentinel)
                   "neuroscifi.mcs.diagnose", "neuroscifi.mcs.homeostasis", "neuroscifi.mcs.lifecycle",
                   "neuroscifi.mcs.lineage", "neuroscifi.mcs.plasticity", "neuroscifi.mcs.registry",
                   "neuroscifi.mcs.sentinel", "neuroscifi.mcs.session",
                   "neuroscifi.mcs.promotion",       # promotion.TRUST, the sentence printed after `promote`
                   "neuroscifi.instance.beliefs"},   # beliefs.preview (7.11)
    # Wave 4 lane 4-C (Correction 48): the one pass the CLI and the arms call, and the root of the look's pinned files:
    # only what one pass needs
    "mcs/session.py": {"neuroscifi.mcs.diagnose", "neuroscifi.mcs.lifecycle", "neuroscifi.mcs.sentinel"},
    # Wave 4 lane 4-C: the limits (read only), the lifecycle, the sentinel (section 2; the sentinel's lineage import,
    # for scope digests only, is beyond section 2's list: reported)
    "mcs/homeostasis.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.plasticity", "neuroscifi.mcs.registry"},
    "mcs/lifecycle.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.diagnose", "neuroscifi.mcs.homeostasis",
                         "neuroscifi.mcs.lineage", "neuroscifi.mcs.plasticity", "neuroscifi.mcs.registry",
                         "neuroscifi.mcs.promotion",   # 12.4: the checks a look ledger must pass before `promote`
                         "neuroscifi.instance.beliefs", "neuroscifi.instance.executive", "neuroscifi.instance.store",
                         "neuroscifi.instance.errors", "neuroscifi.webcortex.strategies"},
    # Wave 4 (Correction 48): the promotion check of 12.4. It reads the look ledger and the look tool's committed
    # verify report as strictly as the look tool does, and never imports neuroscifi.acceptance; it writes nothing.
    "mcs/promotion.py": {"neuroscifi.mcs.contracts"},
    "mcs/sentinel.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.registry", "neuroscifi.mcs.ledger",
                        "neuroscifi.mcs.lineage", "neuroscifi.instance.beliefs", "neuroscifi.instance.executive",
                        "neuroscifi.instance.store"},
}
# Pure modules: no database, no file, no SQL, no process; only these standard-library modules.
PURE = {"mcs/__init__.py", "mcs/contracts.py", "mcs/registry.py", "mcs/plasticity.py"}
# The database readers a pure module may hold (ARCHITECTURE 2 gives plasticity.py its readers in Wave 4), by the
# name of the top-level function. The purity rules apply to everything else in the module, which besides may refer
# to no neuroscifi module but those of PURE_USES and may not call a reader: so the arithmetic is pure, provably, and
# only the named functions read. A reader is added here by name, never by exempting a file.
READERS = {"mcs/plasticity.py": {"_counts", "_scored", "_read", "table", "candidate", "_in_force", "_active", "active",
                                    "profiles", "exclusions"}}
PURE_USES = {"neuroscifi.mcs.contracts", "neuroscifi.mcs.registry"}
PURE_STDLIB = {"__future__", "dataclasses", "decimal", "fractions", "hashlib", "json", "math", "numbers", "types",
               "typing"}
PURE_CALLS = {"open", "eval", "exec", "compile", "__import__", "execute", "executemany", "executescript", "commit",
              "write_text", "write_bytes", "connect"}
# No MCS module imports these (section 2): the measurement side, and the inference gateway (no model is called).
NEVER = ("neuroscifi.acceptance", "neuroscifi.inference")
# The one text that may name a NEVER package: the command the owner is told to type before `nsf mcs promote`
# (12.4, Correction 48: promotion needs the look tool's verify report). Only this exact string constant, only in the
# module named; the module still may not import the package, and any other string naming it is a problem.
COMMAND_TEXT = {"mcs/cli.py": {"python -m neuroscifi.acceptance.mcs.seal verify"}}
# The MCS tables each module may INSERT into, UPDATE or DELETE from (section 2: none on a table it does not own).
# Wave 4 lane 4-C0: lineage deletes a forgotten scope's rows of migration 23, carries the live holds into a restored
# copy, and raises mcs_counts' removed_by_forget (ARCHITECTURE 3.3 names lifecycle.py the only writer of mcs_counts:
# reported, the forget's own count cannot be written by lifecycle in the forget's transaction).
WRITES: dict[str, set] = {"mcs/lineage.py": {"mcs_predictions", "mcs_refs", "mcs_deficiencies", "mcs_proposals",
                                             "mcs_profiles", "mcs_holds", "mcs_counts"},
                          "mcs/ledger.py": {"mcs_predictions", "mcs_refs"},
                          "mcs/diagnose.py": {"mcs_deficiencies"},
                          # Wave 4 lane 4-C: the lifecycle's tables (3.3); the sentinel's hold and rollback revision,
                          # with the applied proposal's move and its count that the database's order of 12.2 needs;
                          # the owner's pause and resume (3.3: `nsf mcs pause` writes a hold, `resume` clears it)
                          "mcs/lifecycle.py": {"mcs_proposals", "mcs_profiles", "mcs_counts"},
                          "mcs/sentinel.py": {"mcs_holds", "mcs_profiles", "mcs_proposals", "mcs_counts"},
                          "mcs/cli.py": {"mcs_holds"}}
# Calls no MCS module makes (section 2), and calls only the named modules make.
FORBIDDEN = {"neuroscifi.instance.rules.register", "neuroscifi.webcortex.state.set_config", "neuroscifi.background.cli",
             "neuroscifi.instance.evidence.observe", "neuroscifi.webcortex.consolidate.run",
             "neuroscifi.webcortex.knowledge.decide"}
ONLY = {"neuroscifi.instance.store.set_config": {"mcs/cli.py"},
        "neuroscifi.webcortex.strategies.record": {"mcs/lifecycle.py"}}
# The learner side: may not import the sentinel or name its table (section 2).
NOT_SENTINEL = {"mcs/plasticity.py", "mcs/diagnose.py", "mcs/lifecycle.py"}
# Product packages that may import neuroscifi.mcs only through the hooks named in ARCHITECTURE 2 (governance and
# checkpoints: lineage; beliefs: plasticity.profiles; executive: ledger.emit), each listed here with the MCS module
# it imports when the lane that wires it adds it. Wired: governance and checkpoints (Wave 1 lane 1-A), the executive
# (Wave 1 lane 1-B).
PRODUCT = ("instance", "webcortex", "resources", "sleep", "learning", "nervous", "foresight", "growth", "rest")
HOOKS: dict[str, set] = {"instance/governance.py": {"neuroscifi.mcs.lineage"},
                         "instance/checkpoints.py": {"neuroscifi.mcs.lineage"},
                         "instance/executive.py": {"neuroscifi.mcs.ledger"},
                         # Wave 4 lane 4-B: the belief hook reads plasticity.profiles (ARCHITECTURE 7.8)
                         "instance/beliefs.py": {"neuroscifi.mcs.plasticity"}}
# Sleep (docs/sleep/ARCHITECTURE.md, "connect") reads MCS through these read-only hooks only, from any of its files:
# the competence registry, its calibration and retention, the sentinel's check and M1's standing (mcs/status.py,
# without its cleanup, which writes). It never calls sentinel.enforce, session.once or anything else of MCS.
SLEEP_HOOKS = {"neuroscifi.mcs.competence.registry", "neuroscifi.mcs.competence.calibration",
               "neuroscifi.mcs.competence.retention", "neuroscifi.mcs.sentinel.check", "neuroscifi.mcs.status"}
SLEEP_NEVER = {"neuroscifi.mcs.status.cleanup"}
SLEEP_MODULES = {"neuroscifi.mcs.competence", "neuroscifi.mcs.sentinel", "neuroscifi.mcs.status"}
# The learning cycle (RECURSIVE) keeps to the same rules as sleep: these read-only hooks, from any of its files.
READ_ONLY_PACKAGES = ("sleep", "learning", "nervous", "foresight", "growth", "rest")
# ... except these, whose hook set is empty: the nervous system imports nothing of MCS (NERVOUS SPEC 2.2 R1), nor
# does foresight (PREDICTIVE directive 3: its tables are its own, MCS may read them from outside),
# nor do growth and rest (CONTINUAL).
HOOKLESS = ("nervous", "foresight", "growth", "rest")
# Besides them, the learning cycle's estimates use MCS's own arithmetic, imported and never copied (spec RECURSIVE
# 15.11): the 90 % Wilson interval and the forecast bins of the competence registry, and the ledger's Brier score with
# its decomposition. Pure functions of the numbers handed in; from learning/estimate.py only (RECURSIVE R3-A1).
LEARNING_ARITHMETIC = {"learning/estimate.py": {"neuroscifi.mcs.competence._wilson", "neuroscifi.mcs.competence.BINS",
                                                "neuroscifi.mcs.ledger.score"}}
# The modules at the top of the package (outside PRODUCT) that may import neuroscifi.mcs, and which of it: the
# self-description's `development` section (Wave 1 lane 1-C). `cli.py` names `neuroscifi.mcs.cli` in COMMAND_MODULES
# (a string it imports by name), and imports nothing of MCS itself.
TOP_HOOKS: dict[str, set] = {"self_description.py": {"neuroscifi.mcs.status"}}

SQL = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|PRAGMA|ATTACH|REPLACE)\s", re.IGNORECASE)
# The table of a write, bare, quoted ("t", `t`, [t]) or schema-qualified (main.t).
SQL_WRITE = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM|REPLACE\s+INTO)\s+"
                       r"(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)", re.IGNORECASE)


def _package(rel):
    return "neuroscifi." + ".".join(Path(rel).with_suffix("").parts[:-1]) if Path(rel).parent != Path(".") \
        else "neuroscifi"


def _resolve(base, name):
    """base.name when base is a package (a name imported from a package is taken as its module, whether or not the
    module exists yet), else base (the name is an attribute of a module)."""
    return f"{base}.{name}" if SRC.parent.joinpath(*base.split(".")).is_dir() else base


def bindings(source, rel):
    """{local name: qualified neuroscifi or standard-library name} of a module's imports, and the list of every
    module it imports (qualified)."""
    names, imported = {}, []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.append(alias.name)
                names[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else \
                    alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = _package(rel).split(".")
                parts = parts[:len(parts) - (node.level - 1)]
                base = ".".join(parts + ([node.module] if node.module else []))
            else:
                base = node.module
            for alias in node.names:
                target = _resolve(base, alias.name) if base.startswith("neuroscifi") else base
                imported.append(target)
                names[alias.asname or alias.name] = target if target != base else f"{base}.{alias.name}"
    return names, imported


def qualify(node, names):
    """The qualified name of a bound name or of a dotted chain of attributes rooted at one (`neuroscifi.mcs.registry
    .ENVELOPE` after `import neuroscifi.mcs.registry`; `instance.store.set_config` after `from .. import instance`),
    else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name) and node.id in names:
        return ".".join([names[node.id], *reversed(parts)])
    return None


def references(source, names, exact=()):
    """Every qualified name a module refers to through its imports: each bound name and each dotted chain of
    attributes on one, and getattr(x, "name") with a constant name as x.name. A chain whose whole name is one of
    `exact` is that name only: the module it starts from is not also counted for it."""
    found, covered = [], set()
    for node in ast.walk(ast.parse(source)):
        name = qualify(node, names) if isinstance(node, (ast.Name, ast.Attribute)) and id(node) not in covered \
            else None
        if name:
            found.append(name)
            if name in exact:
                inner = node
                while isinstance(inner, ast.Attribute):
                    inner = inner.value
                    covered.add(id(inner))
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "getattr" and len(node.args) >= 2:
            target = qualify(node.args[0], names)
            if target and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                found.append(f"{target}.{node.args[1].value}")
    return found


def _holds(name, guarded):
    """Whether `name` is a guarded name or a module or package holding one."""
    return any(g == name or g.startswith(name + ".") for g in guarded)


def evasions(source, names, guarded):
    """Ways round a scan of qualified names, on a name in `guarded` or a module holding one: rebinding it to a new
    local name (`r = registry`), and reaching it by a computed name (getattr with a non-constant name, vars(),
    __dict__, setattr, delattr, object.__setattr__ or object.__delattr__)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            target = qualify(node.value, names) if isinstance(node.value, (ast.Name, ast.Attribute)) else None
            if target and _holds(target, guarded):
                found.append(f"rebinds {target}")
        elif isinstance(node, ast.Attribute) and node.attr == "__dict__":
            target = qualify(node.value, names)
            if target and _holds(target, guarded):
                found.append(f"reaches {target}.__dict__")
        elif isinstance(node, ast.Call) and node.args:
            func = node.func
            called = func.id if isinstance(func, ast.Name) else (
                f"object.{func.attr}" if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                and func.value.id == "object" else None)
            target = qualify(node.args[0], names) if isinstance(node.args[0], (ast.Name, ast.Attribute)) else None
            if not target or not (_holds(target, guarded) or _within(target, guarded)):
                continue
            if called in ("setattr", "delattr", "vars", "object.__setattr__", "object.__delattr__"):
                found.append(f"{called}({target}, ...)")
            elif called == "getattr" and not (len(node.args) >= 2 and isinstance(node.args[1], ast.Constant)):
                found.append(f"getattr({target}, <computed>)")
    return found


def strings(source):
    """Every string constant of a module but its docstrings (prose may say "update" or "select")."""
    tree = ast.parse(source)
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings]


def _within(name, allowed):
    return any(name == a or name.startswith(a + ".") for a in allowed)


def pure_part(source, readers):
    """The module's source without its top-level reader functions (`readers`, names), and the readers found."""
    tree = ast.parse(source)
    found = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and node.name in readers}
    tree.body = [node for node in tree.body
                 if not (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in readers)]
    return ast.unparse(tree), found


def mcs_problems(rel, source, modules=MODULES, readers=READERS):
    """What a module of neuroscifi.mcs does against section 2 (`modules`: the MODULES table to read its row from;
    `readers`: the READERS table)."""
    problems = []
    names, imported = bindings(source, rel)
    pure, found = pure_part(source, readers.get(rel, set())) if rel in PURE else (source, set())
    if rel in PURE:
        for name in references(pure, names):
            if name.startswith("neuroscifi") and not _within(name, PURE_USES):
                problems.append(f"pure part uses {name}")
        called = {node.id for node in ast.walk(ast.parse(pure)) if isinstance(node, ast.Name)}
        problems += [f"pure part calls the reader {name}" for name in sorted(called & found)]
    for module in imported:
        if _within(module, NEVER):
            problems.append(f"imports {module}")
        elif module.startswith("neuroscifi") and not _within(module, modules.get(rel, set())):
            problems.append(f"imports {module}, not in its MODULES row")
        elif rel in PURE and not module.startswith("neuroscifi") and module.split(".")[0] not in PURE_STDLIB:
            problems.append(f"pure module imports {module}")
    for name in references(source, names):
        if _within(name, FORBIDDEN):
            problems.append(f"uses {name}")
        for only, allowed in ONLY.items():
            if _within(name, (only,)) and rel not in allowed:
                problems.append(f"uses {name}, allowed only in {sorted(allowed)}")
    problems += evasions(source, names, FORBIDDEN | set(ONLY))
    for text in strings(source):
        for package in NEVER:
            if package in text and text not in COMMAND_TEXT.get(rel, set()):
                problems.append(f"names {package}")
        for table in SQL_WRITE.findall(text):
            if table not in WRITES.get(rel, set()):
                problems.append(f"writes {table}")
        if rel in PURE and SQL.search(text) and text in strings(pure):
            problems.append(f"pure module carries SQL: {text[:60]!r}")
        if rel in NOT_SENTINEL and "mcs_holds" in text:
            problems.append("names mcs_holds")
    if rel in NOT_SENTINEL and any(_within(m, ("neuroscifi.mcs.sentinel",)) for m in imported):
        problems.append("imports the sentinel")
    if rel in PURE:
        for node in ast.walk(ast.parse(pure)):
            if isinstance(node, ast.Call):
                func = node.func
                called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
                if called in PURE_CALLS:
                    problems.append(f"pure module calls {called}")
            elif isinstance(node, ast.arg) and node.arg == "db":
                problems.append("pure module takes a db")
    return problems


REGISTRY = "neuroscifi.mcs.registry"


def registry_assignments(source, rel):
    """Ways a module outside registry.py could change neuroscifi.mcs.registry (6.4): an assignment to or deletion
    of anything reached through it (a dotted chain of any length), the evasions above, and naming its module path in
    a string (sys.modules, importlib)."""
    if rel == "mcs/registry.py":
        return []
    names, _ = bindings(source, rel)
    found = []
    for node in ast.walk(ast.parse(source)):
        targets = []
        if isinstance(node, (ast.Assign, ast.Delete)):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        for target in targets:
            for sub in ast.walk(target):
                name = qualify(sub, names) if isinstance(sub, ast.Attribute) else None
                if name and name.startswith(REGISTRY + "."):
                    found.append(f"assigns {name}")
    found += evasions(source, names, {REGISTRY})
    found += [f"names {REGISTRY}" for text in strings(source) if REGISTRY in text]
    return found


def _sources(folder):
    return {str(p.relative_to(SRC)): p.read_text() for p in sorted((SRC / folder).rglob("*.py"))}


# ---- the tables -----------------------------------------------------------------------------------------------------

def test_every_mcs_module_has_a_row():
    present = set(_sources("mcs"))
    assert present == set(MODULES), "a module of neuroscifi.mcs needs a MODULES row (and PURE/WRITES if they apply)"
    assert PURE <= set(MODULES)
    assert set(WRITES) <= set(MODULES)
    for row in MODULES.values():
        assert all(m.startswith("neuroscifi.") and not _within(m, NEVER) for m in row)
    assert all(Path(path).parts[0] in PRODUCT for path in HOOKS)


# ---- the scans ------------------------------------------------------------------------------------------------------

def test_mcs_modules_keep_to_section_2():
    problems = {rel: mcs_problems(rel, source) for rel, source in _sources("mcs").items()}
    assert {rel: found for rel, found in problems.items() if found} == {}


def test_no_product_module_imports_mcs_except_the_named_hooks():
    offenders = {}
    for package in PRODUCT:
        for rel, source in _sources(package).items():
            _, imported = bindings(source, rel)
            used = {m for m in imported if _within(m, ("neuroscifi.mcs",))}
            allowed = set() if package in HOOKLESS else SLEEP_MODULES | SLEEP_HOOKS if package in \
                READ_ONLY_PACKAGES else HOOKS.get(rel, set())
            allowed |= {name.rsplit(".", 1)[0] for name in LEARNING_ARITHMETIC.get(rel, ())}     # the import
            if used - allowed:
                offenders[rel] = sorted(used)
    assert offenders == {}


def test_sleep_reaches_mcs_only_through_its_read_only_hooks():
    """Each name of MCS a sleep or learning module refers to is one of SLEEP_HOOKS (or within mcs/status.py, but
    never its cleanup), reached by a plain name: no rebinding, no computed name."""
    offenders = {}
    for rel, source in {k: v for package in READ_ONLY_PACKAGES for k, v in _sources(package).items()}.items():
        wrong = read_only_offenders(source, rel)
        if wrong:
            offenders[rel] = sorted(wrong)
    assert offenders == {}


def read_only_offenders(source, rel):
    """The names of MCS a sleep or learning module reaches outside SLEEP_HOOKS and, for its file, the exact names of
    LEARNING_ARITHMETIC, with every evasion of the scan on those modules (rebinding, computed getattr, vars...)."""
    names, _ = bindings(source, rel)
    exact = LEARNING_ARITHMETIC.get(rel, set())
    used = {n for n in references(source, names, exact) if _within(n, ("neuroscifi.mcs",))}
    if rel.partition("/")[0] in HOOKLESS:                   # no name of MCS at all
        return used | set(evasions(source, names, SLEEP_MODULES))
    wrong = {n for n in used if n not in SLEEP_MODULES and not _within(n, SLEEP_HOOKS) or _within(n, SLEEP_NEVER)}
    wrong -= exact
    return wrong | set(evasions(source, names, SLEEP_MODULES | {n.rsplit(".", 1)[0] for n in exact}))


@pytest.mark.parametrize("source, caught", [
    ("from ..mcs import ledger\n\ndef f(rows):\n    return ledger.score(rows)\n", set()),
    ("from ..mcs import competence\n\ndef f(k, n):\n    return competence._wilson(k, n), competence.BINS\n", set()),
    ("from ..mcs import ledger\n\ndef f(db):\n    return getattr(ledger, 'emit')(db)\n",
     {"neuroscifi.mcs.ledger", "neuroscifi.mcs.ledger.emit"}),
    ("from ..mcs import ledger\n\ndef f(db, name):\n    return getattr(ledger, name)(db)\n",
     {"neuroscifi.mcs.ledger", "getattr(neuroscifi.mcs.ledger, <computed>)"}),
    ("from ..mcs import ledger\n\nscore = ledger\n", {"neuroscifi.mcs.ledger", "rebinds neuroscifi.mcs.ledger"}),
    ("from ..mcs import ledger\n\ndef f(db):\n    return ledger.emit(db)\n",
     {"neuroscifi.mcs.ledger", "neuroscifi.mcs.ledger.emit"}),
])
def test_the_learning_arithmetic_allowance_is_its_exact_names_only(source, caught):
    """learning/estimate.py may use competence._wilson, competence.BINS and ledger.score, and nothing else of
    mcs.ledger: not the bare module, not a getattr, not a rebinding."""
    assert read_only_offenders(source, "learning/estimate.py") == caught


@pytest.mark.parametrize("source, bad", [
    ("from ..mcs import sentinel\n\ndef f(db, now):\n    return sentinel.enforce(db, [], now)\n",
     "neuroscifi.mcs.sentinel.enforce"),
    ("from ..mcs import status\n\ndef f(db, now):\n    return status.cleanup(db, now)\n",
     "neuroscifi.mcs.status.cleanup"),
    ("from ..mcs import competence\n\ndef f(db):\n    return competence.registry(db)\n", None),
])
def test_the_sleep_hook_scan_catches(source, bad):
    names, _ = bindings(source, "sleep/phases.py")
    used = {n for n in references(source, names) if _within(n, ("neuroscifi.mcs",))}
    wrong = {n for n in used if n not in SLEEP_MODULES and not _within(n, SLEEP_HOOKS) or _within(n, SLEEP_NEVER)}
    assert wrong == ({bad} if bad else set())


def test_mcs_imports_nothing_of_learning():
    """The MCS observes the learning cycle from outside (spec RECURSIVE 15.11): no module of neuroscifi.mcs imports
    neuroscifi.learning, and the learning package exists to be scanned."""
    assert _sources("learning")
    offenders = {}
    for rel, source in _sources("mcs").items():
        _, imported = bindings(source, rel)
        used = {m for m in imported if _within(m, ("neuroscifi.learning",))}
        if used:
            offenders[rel] = sorted(used)
    assert offenders == {}


def test_no_top_level_module_imports_mcs_except_the_named_hooks():
    offenders = {}
    for path in sorted(SRC.glob("*.py")):
        rel = str(path.relative_to(SRC))
        _, imported = bindings(path.read_text(), rel)
        used = {m for m in imported if _within(m, ("neuroscifi.mcs",))}
        if used - TOP_HOOKS.get(rel, set()):
            offenders[rel] = sorted(used)
    assert offenders == {}
    assert all((SRC / rel).is_file() for rel in TOP_HOOKS)


def test_nothing_assigns_to_the_registry_outside_it():
    offenders = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = str(path.relative_to(SRC))
        found = registry_assignments(path.read_text(), rel)
        if found:
            offenders[rel] = found
    assert offenders == {}


# ---- the scans can fail ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("source, expected", [
    ("from ..acceptance.mcs import rule\n", "imports neuroscifi.acceptance.mcs.rule"),
    ("from ..inference import gateway\n", "imports neuroscifi.inference.gateway"),
    ("import neuroscifi.inference\n", "imports neuroscifi.inference"),
    ("from ..instance import executive\n", "imports neuroscifi.instance.executive, not in its MODULES row"),
    ("import sqlite3\n", "pure module imports sqlite3"),
    ("import os\n", "pure module imports os"),
    ("Q = 'SELECT a FROM evidence'\n", "pure module carries SQL"),
    ("Q = 'insert into mcs_profiles VALUES (1)'\n", "writes mcs_profiles"),
    ("Q = 'INSERT INTO \"evidence\" VALUES (1)'\n", "writes evidence"),
    ("Q = 'UPDATE `beliefs` SET x=1'\n", "writes beliefs"),
    ("Q = 'DELETE FROM [main].[evidence]'\n", "writes evidence"),
    ("Q = 'INSERT OR REPLACE INTO main.\"evidence\" VALUES (1)'\n", "writes evidence"),
    ("import importlib\nM = importlib.import_module('neuroscifi.inference.gateway')\n", "names neuroscifi.inference"),
    ("def f(db):\n    return 1\n", "pure module takes a db"),
    ("def f(x):\n    return open(x)\n", "pure module calls open"),
    ("def f(c):\n    c.execute('x')\n", "pure module calls execute"),
    ("Q = 'mcs_holds'\n", "names mcs_holds"),
    ("from . import sentinel\n", "imports the sentinel"),
])
def test_the_mcs_scan_catches(source, expected):
    found = mcs_problems("mcs/plasticity.py", source)
    assert any(f.startswith(expected) for f in found), found


@pytest.mark.parametrize("source, expected", [
    ("from ..instance import rules\nrules.register(1, 2, 3, created_by='x')\n", "uses neuroscifi.instance.rules.register"),
    ("from ..webcortex.knowledge import decide\ndecide(1, 2, True, 3)\n", "uses neuroscifi.webcortex.knowledge.decide"),
    ("from ..instance import store\nstore.set_config(1, {})\n", "uses neuroscifi.instance.store.set_config, allowed"),
    ("from ..webcortex import strategies as s\ns.record(1)\n", "uses neuroscifi.webcortex.strategies.record, allowed"),
    ("from .. import instance\ninstance.store.set_config(1, {})\n", "uses neuroscifi.instance.store.set_config"),
    ("import neuroscifi.instance.store\nneuroscifi.instance.store.set_config(1, {})\n",
     "uses neuroscifi.instance.store.set_config"),
    ("from ..instance import store\ngetattr(store, 'set_config')(1, {})\n", "uses neuroscifi.instance.store.set_config"),
    ("from ..instance import store\nname = 'set_' + 'config'\ngetattr(store, name)(1, {})\n",
     "getattr(neuroscifi.instance.store, <computed>)"),
    ("from ..instance import store\nvars(store)['set_config'](1, {})\n", "vars(neuroscifi.instance.store, ...)"),
    ("from ..instance import store\nstore.__dict__['set_config'](1, {})\n", "reaches neuroscifi.instance.store.__dict__"),
    ("from ..instance import store\ns = store\ns.set_config(1, {})\n", "rebinds neuroscifi.instance.store"),
    ("from ..webcortex import knowledge\nf = knowledge.decide\n", "rebinds neuroscifi.webcortex.knowledge.decide"),
])
def test_the_call_scan_catches(source, expected):
    found = mcs_problems("mcs/ledger.py", source, {"mcs/ledger.py": {"neuroscifi.instance", "neuroscifi.webcortex"}})
    assert any(f.startswith(expected) for f in found), found


_ROW = {"mcs/plasticity.py": {"neuroscifi.mcs.contracts", "neuroscifi.mcs.registry", "neuroscifi.instance.beliefs"}}
_READ = {"mcs/plasticity.py": {"table"}}


@pytest.mark.parametrize("source, expected", [
    ("from ..instance import beliefs\ndef scores(a, b):\n    return beliefs._fresh(b, a)\n",
     "pure part uses neuroscifi.instance.beliefs._fresh"),
    ("def table(db):\n    return 1\ndef scores(a, b):\n    return table(None)\n", "pure part calls the reader table"),
    ("def scores(a, b):\n    return 'SELECT a FROM evidence'\n", "pure module carries SQL"),
    ("def _counts(db):\n    return db.execute('SELECT 1')\n", "pure module takes a db"),     # not named a reader
    ("class Reader:\n    def table(self, db):\n        return 1\n", "pure module takes a db"),   # top level only
    ("from ..instance import beliefs\nTALLY = beliefs._aggregate\n", "pure part uses neuroscifi.instance.beliefs"),
])
def test_the_purity_scan_catches_outside_the_named_readers(source, expected):
    found = mcs_problems("mcs/plasticity.py", source, _ROW, _READ)
    assert any(f.startswith(expected) for f in found), found


def test_a_named_reader_may_read():
    source = ("from ..instance import beliefs\n"
              "def table(db):\n    return db.execute('SELECT 1 FROM epochs'), beliefs.changes(db, 'e')\n")
    assert mcs_problems("mcs/plasticity.py", source, _ROW, _READ) == []


def test_the_hook_scan_resolves_relative_imports():
    _, imported = bindings("from ..mcs import plasticity\nfrom ..mcs.plasticity import estimate\n",
                           "instance/beliefs.py")
    assert imported == ["neuroscifi.mcs.plasticity", "neuroscifi.mcs.plasticity"]


@pytest.mark.parametrize("source", [
    "from ..mcs import registry\nregistry.ENVELOPE = None\n",
    "import neuroscifi.mcs.registry\nneuroscifi.mcs.registry.ENVELOPE = None\n",
    "from .. import mcs\nmcs.registry.BAND = 0.0\n",
    "from ..mcs import registry\nr = registry\nr.ENVELOPE = None\n",
    "from ..mcs import registry\nobject.__setattr__(registry.ENVELOPE, 'open_odds', 3)\n",
    "from ..mcs import registry\nvars(registry)['ENVELOPE'] = None\n",
    "from ..mcs import registry\nregistry.__dict__['ENVELOPE'] = None\n",
    "from ..mcs import registry\nname = 'ENVELOPE'\nsetattr(registry, name, None)\n",
    "import sys\nsys.modules['neuroscifi.mcs.registry'].ENVELOPE = None\n",
    "from ..mcs import registry\nregistry.PARAMETERS['x'] = None\n",
    "from ..mcs import registry as r\nr.PARAMETERS = {}\n",
    "import neuroscifi.mcs.registry as reg\nreg.DEFAULT_VARIANT += 'x'\n",
    "from ..mcs import registry\nsetattr(registry, 'ENVELOPE', None)\n",
    "from ..mcs import registry\ndel registry.EXCLUDED\n",
])
def test_the_registry_scan_catches(source):
    assert registry_assignments(source, "instance/beliefs.py")


def test_reading_the_registry_is_not_an_assignment():
    source = ("from ..mcs import registry\nm0 = registry.ENVELOPE.pool_strength\n"
              "step = getattr(registry.ENVELOPE, 'step')\nx = registry.variant('V1')\n")
    assert registry_assignments(source, "instance/beliefs.py") == []


def test_only_lineage_ends_a_proposal():
    """PREREGISTRATION Correction 46, B1: a proposal becomes `ended` only when a reading leaves its epoch, by
    mcs/lineage.py in the forget's transaction, never by the lifecycle or a command. The database holds the row's
    shape at that transition (schema mcs_proposals_ended_as_registered); which module writes it is held here: no
    product module but mcs/lineage.py writes the state `ended` of mcs_proposals (lane 4-C0)."""
    writes = re.compile(r"UPDATE\s+mcs_proposals\s+SET\b[^;]*?'ended'", re.I | re.S)
    found = {rel for rel, text in _sources(".").items() if writes.search(text)}
    assert found == {"mcs/lineage.py"}


_BELIEFS = "neuroscifi.instance.beliefs"
HARNESS = "neuroscifi.acceptance.mcs"


def _text(node):
    """The value of a string constant, or of a + of string constants and an f-string of constant parts, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left), _text(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.FormattedValue) and node.conversion == -1 and node.format_spec is None:
        return _text(node.value)
    if isinstance(node, ast.JoinedStr):
        parts = [_text(v) for v in node.values]
        return None if None in parts else "".join(parts)
    return None


# The one store to beliefs allowed outside acceptance/mcs/: RECURSIVE-1's threshold_grid comparator (acceptance/
# learning/arms.py, in its child only) sets the change test's threshold, a module constant read inside beliefs' own
# _detect, which no wrapper outside beliefs can reach. Exactly `beliefs.CHANGE_THRESHOLD = ...` (a plain assignment of
# that one attribute), from that one file; every other store and every evasion form is still caught there.
ALLOWED_BELIEFS_STORES = {"acceptance/learning/arms.py": frozenset({"CHANGE_THRESHOLD"})}


def resolver_problems(source, rel):
    """What lets a module select a benchmark resolver (lane 4-B): naming the installer or its variable, in code or in
    any string (a + of constants and an f-string included); naming the beliefs module in a string (sys.modules[...],
    importlib); storing to an attribute of beliefs (ALLOWED_BELIEFS_STORES apart), or reaching it through getattr /
    setattr / delattr / vars / __dict__, under any name it is bound to (an import alias, `b = beliefs`, a dotted
    chain)."""
    allowed = ALLOWED_BELIEFS_STORES.get(rel, frozenset())
    tree = ast.parse(source)
    names, _ = bindings(source, rel)
    aliases = {local for local, target in names.items() if target == _BELIEFS}
    grown = True
    while grown:                                    # b = beliefs; c = b
        grown = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _is_beliefs(node.value, names, aliases):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id not in aliases:
                        aliases.add(target.id)
                        grown = True
    found = [w for w in ("benchmark_resolver", "BENCHMARK_RESOLVER") if w in source]
    for node in ast.walk(tree):
        text = _text(node)
        if text is not None:
            if "benchmark_resolver" in text.lower():
                found.append(f"a string names the benchmark resolver ({text!r})")
            if re.fullmatch(r"[\w.]*instance\.beliefs", text):
                found.append(f"a string names the beliefs module ({text!r})")
        if _imported_by_name(node, names) and any("beliefs" in (_text(c) or "") for c in ast.walk(node)):
            found.append("imports beliefs by name")             # fromlist included
        if isinstance(node, ast.Call) and any(_is_beliefs(a, names, aliases) for a in node.args):
            found.append("passes the beliefs module to a call")  # attrgetter(name)(beliefs) and the like
        if isinstance(node, ast.Subscript) and any("beliefs" in (_text(c) or "") for c in ast.walk(node.slice)) and (
                qualify(node.value, names) == "sys.modules" or
                (isinstance(node.value, ast.Call) and getattr(node.value.func, "id", None) in ("globals", "vars"))):
            found.append("looks the beliefs module up by name")
        targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else \
            [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else []
        for target in targets:
            if isinstance(target, (ast.Attribute, ast.Subscript)) and _is_beliefs(target.value, names, aliases):
                if not (type(node) is ast.Assign and len(node.targets) == 1 and isinstance(target, ast.Attribute)
                        and target.attr in allowed):
                    found.append("stores to beliefs")
        if isinstance(node, ast.Attribute) and node.attr == "__dict__" and _is_beliefs(node.value, names, aliases):
            found.append("beliefs.__dict__")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
                node.func.id in ("getattr", "setattr", "delattr", "vars") and node.args and \
                _is_beliefs(node.args[0], names, aliases):
            found.append(f"{node.func.id}(beliefs, ...)")
    return found


def _imported_by_name(node, names):
    """Whether `node` is a call of importlib.import_module or __import__ with an argument."""
    return isinstance(node, ast.Call) and bool(node.args) and (
        (isinstance(node.func, ast.Name) and node.func.id == "__import__") or
        qualify(node.func, names) == "importlib.import_module" or
        (isinstance(node.func, ast.Name) and names.get(node.func.id) == "importlib.import_module"))


def _is_beliefs(node, names, aliases):
    return (isinstance(node, ast.Name) and node.id in aliases) or \
        (isinstance(node, (ast.Name, ast.Attribute)) and qualify(node, names) == _BELIEFS)


def test_only_the_measurement_harness_installs_a_benchmark_resolver():
    """EVALUATION_PLAN 3.1 (lane 4-B): an arm's benchmark-only resolver is installed by
    beliefs.install_benchmark_resolver, only in an arm's child process (the measurement harness's own), and nothing
    under src/neuroscifi outside acceptance/mcs/ can select one (resolver_problems; the scan is shown to catch each
    form below). The scan is a tripwire against accidents, not a proof: a module determined to reach the installer
    (built names, objects passed around, exec) can evade a static scan. The belief hook calls plasticity.profiles and
    reads nothing else of MCS but the grid's names (ARCHITECTURE 7.8)."""
    named = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = str(path.relative_to(SRC))
        if rel.startswith("acceptance/mcs/") or rel == "instance/beliefs.py":
            continue
        found = resolver_problems(path.read_text(), rel)
        if found:
            named[rel] = found
    assert named == {}
    for evasion in (
            "from . import beliefs as _b\ngetattr(_b, 'install_' + 'benchmark' + '_resolver')(print)\n",
            "from . import beliefs\n_b = beliefs\nf = getattr(_b, NAME)\n",
            "import sys\nsys.modules['neuroscifi.instance.beliefs'].__dict__['x'](print)\n",
            "import importlib\nm = importlib.import_module('neuroscifi.' + 'instance.beliefs')\n",
            "from .. import instance\ninstance.beliefs.READING_ERROR = 0.3\n",
            "import neuroscifi.instance.beliefs as nb\nvars(nb)['_BENCH' + 'MARK_RESOLVER']\n",
            "from . import beliefs\nb = beliefs\nc = b\nc.READING_ERROR = 0.3\n",
            "from . import beliefs\nbeliefs.__dict__.get('x')\n",
            "name = f'install_{\"benchmark\"}_resolver'\n",
            "from . import beliefs\ndel beliefs.READING_ERROR\n",
            "import operator\nfrom . import beliefs\noperator.attrgetter(NAME)(beliefs)\n",
            "import sys\nm = sys.modules[PKG + '.beliefs']\n",
            "from . import beliefs\nm = globals()['beliefs']\n",
            "m = __import__('neuroscifi.instance', fromlist=['beliefs']).beliefs\n"):
        assert resolver_problems(evasion, "instance/x.py"), evasion
        absolute = evasion.replace("from . import", "from neuroscifi.instance import").replace(
            "from .. import", "from neuroscifi import")         # the same form, written from outside instance/
        for rel in ALLOWED_BELIEFS_STORES:          # the allowance opens no evasion in the file it is granted to
            assert resolver_problems(absolute, rel), (rel, absolute)
    assert resolver_problems("from . import beliefs\nbeliefs.compute(db, 'e')\nx = beliefs.READING_ERROR\n",
                             "instance/x.py") == []


def test_the_learning_comparator_stores_only_the_change_threshold_to_beliefs():
    """ALLOWED_BELIEFS_STORES: acceptance/learning/arms.py may assign beliefs.CHANGE_THRESHOLD and nothing else; the
    same line anywhere else is caught, and every other store from that file is caught."""
    rel = "acceptance/learning/arms.py"
    head = "def install():\n    from neuroscifi.instance import beliefs\n"
    assert resolver_problems(head + "    beliefs.CHANGE_THRESHOLD = 2.0\n", rel) == []
    assert resolver_problems(head + "    beliefs.CHANGE_THRESHOLD = 2.0\n", "acceptance/learning/x.py")
    assert resolver_problems(head + "    beliefs.CHANGE_THRESHOLD = 2.0\n", "instance/x.py")
    for line in ("beliefs.READING_ERROR = 0.3", "beliefs.CHANGE_THRESHOLD += 1", "del beliefs.CHANGE_THRESHOLD",
                 "beliefs.CHANGE_THRESHOLD: float = 2.0", "beliefs.CHANGE_THRESHOLD = beliefs.READING_ERROR = 0.3",
                 "b = beliefs\n    b.READING_ERROR = 0.3", "setattr(beliefs, 'CHANGE_THRESHOLD', 2.0)",
                 "beliefs.__dict__['CHANGE_THRESHOLD'] = 2.0", "vars(beliefs)['CHANGE_THRESHOLD'] = 2.0",
                 "beliefs.install_benchmark_resolver(print)"):
        assert resolver_problems(f"{head}    {line}\n", rel), line
    source = (SRC / rel).read_text()
    assert resolver_problems(source, rel) == []
    assert resolver_problems(source, "instance/x.py") == ["stores to beliefs"]
    used = {node.attr for node in ast.walk(ast.parse((SRC / "instance/beliefs.py").read_text()))
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "plasticity"}
    assert used == {"profiles", "Profile", "GRID", "DEFAULT", "PARAMETER"}


def test_no_product_module_imports_the_measurement_package():
    """Lane 4-B, LOW 5: no module under src/neuroscifi outside acceptance/ imports the measurement harness
    neuroscifi.acceptance.mcs (where the only installer of a benchmark resolver lives), by an import statement, by an
    import of neuroscifi.acceptance's `mcs`, or by importlib / __import__ with its name. mcs/cli.py holds the command
    TEXT "python -m neuroscifi.acceptance.mcs.seal verify", a string the owner types, which is not an import; the other
    packages of neuroscifi.acceptance (the doctor that `nsf setup` runs) are not the harness."""
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = str(path.relative_to(SRC))
        if rel.startswith("acceptance/"):
            continue
        source = path.read_text()
        _, imported = bindings(source, rel)
        bad = [name for name in imported if name == HARNESS or name.startswith(HARNESS + ".")]
        names, _ = bindings(source, rel)
        bad += [_text(node.args[0]) for node in ast.walk(ast.parse(source)) if _imported_by_name(node, names) and
                (_text(node.args[0]) or "").lstrip(".").startswith(("acceptance.mcs", HARNESS))]
        if bad:
            found[rel] = bad
    assert found == {}
    for evasion in ("from neuroscifi.acceptance.mcs import seal\n", "import neuroscifi.acceptance.mcs.arms\n",
                    "from ..acceptance import mcs\n", "from ..acceptance.mcs import arms as a\n",
                    "import importlib\nimportlib.import_module('neuroscifi.acceptance.' + 'mcs.arms')\n"):
        names, imported = bindings(evasion, "mcs/x.py")
        texts = [_text(node.args[0]) for node in ast.walk(ast.parse(evasion)) if _imported_by_name(node, names)]
        assert any(n.startswith(HARNESS) for n in imported + texts), evasion
    _, imported = bindings("from .acceptance import doctor\n", "setup_cli.py")
    assert not any(n.startswith(HARNESS) for n in imported)


def test_only_the_owner_s_command_text_may_name_the_measurement_package():
    """COMMAND_TEXT: the exact command string in cli.py passes; the same string in another module, a longer or
    shorter string naming the package, and an import of it all stay problems."""
    text = next(iter(COMMAND_TEXT["mcs/cli.py"]))
    assert not [p for p in mcs_problems("mcs/cli.py", f"C = {text!r}\n") if p.startswith("names")]
    assert "names neuroscifi.acceptance" in mcs_problems("mcs/status.py", f"C = {text!r}\n")
    for other in (text + " --all", "neuroscifi.acceptance.mcs.seal", "run " + text):
        assert "names neuroscifi.acceptance" in mcs_problems("mcs/cli.py", f"C = {other!r}\n"), other
    assert any(p.startswith("imports neuroscifi.acceptance")
               for p in mcs_problems("mcs/cli.py", "from neuroscifi.acceptance.mcs import seal\n"))

