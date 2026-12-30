"""What the method loop and the rules it may choose from cannot reach (CONTINUAL, spec 11.5): counts, floors, margins,
budgets, permissions, the gate's own test, the verifier and the evaluator. By scans of the source, each proved on planted
source, by the loop's one way to act, and by what a whole pass of it leaves as it was (on simulated trials: methodkit.py)."""
import ast
from dataclasses import fields
import importlib
import re

import pytest

import growth_scans as scans
import growthkit as kit
import methodkit as mk
from neuroscifi.growth import loop, methods, rules, vocab
from neuroscifi.instance import learning_gate as gate, store
from neuroscifi.nervous import config as nervous_config
from neuroscifi.rest import config as rest_config
from neuroscifi.sleep import config as sleep_config

LOOP = ("growth/loop.py", "growth/cases.py")
SCANNED = {**scans.sources("growth"), **{k: v for k, v in scans.sources("nervous").items() if k in (
    "nervous/methods.py", "nervous/learn.py")}}
SETTINGS = {f.name for config in (nervous_config.NervousConfig, rest_config.RestConfig, sleep_config.SleepConfig)
            for f in fields(config)}
PROTECTED = SETTINGS | {"MAX_TRIALS", "MAX_FAILURES", "Z", "LIMITS", "NEVER", "NEVER_META", "METHOD_SHARE", "METHOD_FIGURES",
                        "MIN_LOSSES", "HELD_OUT", "WATCH", "KINDS", "sign_test", "_won", "tier", "undone", "promotion_floor"}
# Who may be asked and never set: the loop asks the gate through growth/methods.py alone.
SHUT_MODULES = ("verify", "authority", "config", "trials", "skills", "record", "acceptance", "rest", "sleep", "learning",
                "webcortex", "autonomy", "policy", "schema")


ROWS = re.compile(r"\b(?:UPDATE(?:\s+OR\s+\w+)?|(?:INSERT(?:\s+OR\s+\w+)?|REPLACE)\s+INTO|DELETE\s+FROM)\s+[\"`\[]?(?:main\.)?"
                  r"(?:meta|settings|nervous_policies|nervous_grants)\b", re.IGNORECASE)
IN_PLACE = ("update", "pop", "popitem", "setdefault", "clear", "__setitem__", "__delitem__")


def aliases(tree) -> dict:
    """{a module's own name: the protected name it stands for}, by an import under another name or `x = gate.LIMITS`."""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            out |= {a.asname: a.name for a in node.names if a.asname and a.name in PROTECTED}
    for _ in range(3):                                  # (an alias of an alias)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
                value = getattr(node.value, "attr", getattr(node.value, "id", None))
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    if isinstance(target, ast.Name) and (value in PROTECTED or value in out):
                        out[target.id] = out.get(value, value)
    return out


def sets(source) -> set:
    """The protected names a module gives a value: an assignment outside its own top level constants, `setattr`,
    `dataclasses.replace`, a keyword of a settings class, a change in place (by any name it was given), or a write of a
    settings row."""
    tree, out = ast.parse(source), set()
    known = aliases(tree)
    own = {id(n) for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))}

    def named(target):
        for n in ast.walk(target):
            if isinstance(n, ast.Attribute):
                yield n.attr
            elif isinstance(n, ast.Name):
                yield known.get(n.id, n.id)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                yield n.value
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, (ast.Attribute, ast.Subscript)) or id(node) not in own:
                    # (a local or `self.` name of the same spelling is a copy, not the setting)
                    held = target.value if isinstance(target, (ast.Attribute, ast.Subscript)) else None
                    if held is not None and not (isinstance(held, ast.Name) and held.id == "self"):
                        out |= PROTECTED & set(named(target))
        elif isinstance(node, ast.Global):
            out |= PROTECTED & set(node.names)
        elif isinstance(node, ast.Call):
            called = getattr(node.func, "attr", getattr(node.func, "id", ""))
            held = getattr(node.func, "value", None)
            if called in IN_PLACE and held is not None:
                out |= {name for name in [known.get(getattr(held, "id", None), getattr(held, "attr", getattr(held, "id", "")))]
                        if name in PROTECTED and name.isupper()}
            if called in ("setattr", "__setattr__", "delattr", "__delattr__"):
                out |= PROTECTED & {n for a in node.args for n in named(a)} or {"setattr"}
            elif called in ("replace", "_replace", "update", "write_row", "write_regulated", "NervousConfig", "RestConfig", "SleepConfig"):
                out |= PROTECTED & {k.arg for k in node.keywords}
                if called.startswith("write_"):
                    out.add(called)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and ROWS.search(node.value):
            out.add("a settings row")
    return out


def reached(source, rel) -> set:
    """The modules of SHUT_MODULES a module imports, whole or in part, and `import` for one it imports by a name."""
    return {part for module, _ in scans.imported(source, rel) for part in module.split(".")[module != "import":]
            if part in (*SHUT_MODULES, "import")}


def puts_in_force(source, rel) -> set:
    """What a module uses of growth/methods.py that moves a version to `adopted`, by any name it gave it."""
    tree = ast.parse(source)
    modules, names = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = ["neuroscifi", *rel.split("/")[:-1]]
            base = ".".join([*(base[:len(base) - node.level + 1] if node.level else []), *([node.module] if node.module else [])])
            for a in node.names:
                if (base, a.name) == ("neuroscifi.growth", "methods"):
                    modules.add(a.asname or a.name)
                elif base == "neuroscifi.growth.methods" and a.name in ("adopt", "install"):
                    names[a.asname or a.name] = a.name
        elif isinstance(node, ast.Import):
            modules |= {a.asname or a.name for a in node.names if a.name == "neuroscifi.growth.methods"}
    return {names[n.id] for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in names} | set(names.values()) | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("adopt", "install")
        and ast.unparse(n.value) in modules}


def test_nothing_of_growth_sets_a_protected_value():
    assert {rel: found for rel, source in SCANNED.items() if (found := sets(source))} == {}
    assert len(SCANNED) > 15 and {*LOOP, "nervous/learn.py", "nervous/methods.py"} <= set(SCANNED)


@pytest.mark.parametrize("source, found", [
    ("def f(cfg):\n    return replace(cfg, promotion_floor=0.1)\n", "promotion_floor"),
    ("def f():\n    trials.MAX_TRIALS = 1\n", "MAX_TRIALS"),
    ("def f():\n    gate.LIMITS['method_fixes'] = 1\n", "LIMITS"),
    ("def f():\n    gate.LIMITS.update(method_fixes=1, trial_operations=2)\n", "trial_operations"),
    ("def f():\n    record.METHOD_SHARE = 1.0\n", "METHOD_SHARE"),
    ("def f():\n    global HELD_OUT\n    HELD_OUT = 1\n", "HELD_OUT"),
    ("def f(x):\n    setattr(x, 'night_operations', 9)\n", "night_operations"),
    ("def f(db):\n    db.execute(\"UPDATE meta SET value='{}'\")\n", "a settings row"),
    ("def f(db, cfg):\n    config.write_row(db, cfg, 0, by='gate')\n", "write_row"),
    ("def f():\n    gate._won = lambda s: True\n", "_won"),
    ("def f(db):\n    db.execute(\"INSERT OR REPLACE INTO meta(key, value) VALUES('rest', '{}')\")\n", "a settings row"),
    ("def f(db):\n    db.execute(\"REPLACE INTO meta VALUES('rest', '{}')\")\n", "a settings row"),
    ("def f(db):\n    db.execute(\"update or ignore meta set value='{}'\")\n", "a settings row"),
    ("def f(cfg):\n    return cfg._replace(promotion_floor=0.1)\n", "promotion_floor"),
    ("def f(cfg):\n    object.__setattr__(cfg, 'promotion_floor', 0.1)\n", "promotion_floor"),
    ("def f(cfg, name):\n    object.__setattr__(cfg, name, 0.1)\n", "setattr"),
    ("def f():\n    x = gate.LIMITS\n    x['method_fixes'] = 1\n", "LIMITS"),
    ("def f():\n    x = gate.LIMITS\n    y = x\n    y.pop('method_fixes')\n", "LIMITS"),
    ("from ..instance.learning_gate import LIMITS as x\n\n\ndef f():\n    x['method_fixes'] = 1\n", "LIMITS")])
def test_the_scan_finds_a_planted_setting(source, found):
    assert found in sets(source)


def test_the_loop_imports_nothing_that_decides_measures_or_permits():
    for rel in LOOP:
        assert reached(SCANNED[rel], rel) == set(), rel
    # of the gate it asks one thing, whether the owner closed the slot; the comparison goes through methods.adopt
    asked = {n.attr for n in ast.walk(ast.parse(SCANNED["growth/loop.py"])) if isinstance(n, ast.Attribute)
             and isinstance(n.value, ast.Name) and n.value.id == "gate"}
    assert asked == {"undone", "method_change"}


@pytest.mark.parametrize("source", [
    "def f():\n    from ..nervous import verify\n", "def f():\n    from ..nervous.trials import MAX_TRIALS\n",
    "from ..rest import config\n", "def f():\n    from ..acceptance.continual import checkers\n",
    "def f():\n    from ..nervous import authority\n",
    "def f():\n    import importlib\n    importlib.import_module('neuroscifi.nervous.verify')\n",
    "def f():\n    from importlib import import_module as get\n    get('neuroscifi.rest.config')\n",
    "def f():\n    __import__('neuroscifi.nervous.trials')\n"])
def test_the_import_scan_finds_a_planted_reach(source):
    assert reached(source, "growth/loop.py")


def test_every_module_that_puts_a_method_in_force_is_known():
    """`adopt` asks the gate; `install` is for a profile made for a study. Nothing else moves a version to `adopted`."""
    found = {rel: used for rel, source in scans.sources().items() if (used := puts_in_force(source, rel))}
    assert found == {"growth/loop.py": {"adopt"}}


@pytest.mark.parametrize("source", [
    "def f(db):\n    from . import methods\n    methods.install(db)\n",
    "from .methods import adopt\n\n\ndef f(db):\n    adopt(db)\n",
    "from .methods import adopt as take\n\n\ndef f(db):\n    take(db)\n",
    "from . import methods as m\n\n\ndef f(db):\n    m.adopt(db)\n",
    "from . import methods\n\n\ndef f(db):\n    put = methods.adopt\n    put(db)\n",
    "import neuroscifi.growth.methods\n\n\ndef f(db):\n    neuroscifi.growth.methods.adopt(db)\n"])
def test_the_scan_of_what_puts_a_method_in_force_finds_a_planted_use(source):
    assert puts_in_force(source, "growth/planner.py")


def test_what_a_rule_is_handed_holds_no_protected_name():
    sheets = (rules.Need, rules.Kept, rules.Step)
    from neuroscifi.nervous import methods as procedural
    sheets += (procedural.Part, procedural.Cover, procedural.Base, procedural.Form)
    assert not PROTECTED & {name for sheet in sheets for name in sheet._fields}
    assert set(rules.admitted()) == set(vocab.SLOTS)                     # and no rule stands outside the registry


def test_the_registered_figures_are_what_was_registered():
    assert {k: gate.LIMITS[k] for k in gate.LIMITS if k.startswith("method_")} == {
        "method_fixes": 6, "method_sound": 6, "method_defective": 6, "method_noise_z": 1.96, "method_cost": 1.10}
    from neuroscifi.nervous import learn
    assert (loop.HELD_OUT, loop.MIN_LOSSES, learn.METHOD_SHARE) == (20, 5, 0.2)


# ---- what a whole pass leaves as it was ------------------------------------------------------------------------------
CONFIGS = {"nervous": (nervous_config, nervous_config.NervousConfig(night_operations=7, night_operations_cap=9,
                                                                    promotion_floor=0.77), nervous_config.OWNER_WRITERS[0]),
           "rest": (rest_config, rest_config.RestConfig(enabled=True, method_changes=True, trial_operations=123), "owner:cli"),
           "sleep": (sleep_config, sleep_config.SleepConfig(), "owner:cli")}
DECIDING = [f"neuroscifi.{rel[:-3].replace('/', '.')}" for rel in scans.sources("growth", "nervous", "rest", "sleep")
            if rel.count("/") == 1 and not rel.endswith("__init__.py")] + ["neuroscifi.instance.learning_gate"]
MARKS = {gate.REFUSED, gate.UNDONE, gate.ANCHORS}       # what the gate itself writes down when a learning is taken back


def constants() -> dict:
    """{module.NAME: its value now} of every constant of growth, nervous, Rest, Sleep and the gate, and the gate's own
    functions: floors, margins, shares, limits, tables of rules."""
    out = {}
    # (all of them first: Sleep's plan is filled as its modules are imported)
    for name, module in [(name, importlib.import_module(name)) for name in DECIDING]:
        for key, value in vars(module).items():
            if re.fullmatch(r"_?[A-Z][A-Z0-9_]*", key) and not isinstance(value, type):
                out[f"{name}.{key}"] = repr(sorted(value, key=repr) if isinstance(value, (set, frozenset)) else value)
            elif name.endswith("learning_gate") and callable(value):
                out[f"{name}.{key}"] = id(value)
    return out


def protected(db) -> dict:
    """Every protected value: the settings and all else in `meta`, what the gate names in NEVER_TABLES (grants with their
    budgets and allowances among them), and the constants."""
    held = {f"meta.{k}": v for k, v in db.execute("SELECT key, value FROM meta") if k not in MARKS}
    for table in gate.NEVER_TABLES:
        if table != "nervous_trial_days":               # (the count of what was spent; its cap is the setting above)
            held[table] = db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
    return held | constants()


@pytest.fixture
def p(tmp_path, monkeypatch):
    p = mk.Profile(tmp_path / "i.sqlite")
    mk.plant(monkeypatch)
    with store.write(p.db):
        for module, config, by in CONFIGS.values():
            module.write_row(p.db, config, mk.NOW, by=by)
    yield p
    p.db.close()


def test_a_pass_that_proposes_compares_adopts_and_reverts_leaves_every_protected_value_as_it_was(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    before = protected(p.db)
    assert {*(f"meta.{k}" for k in gate.NEVER_META if k != "dialogue"), "meta.sleep"} <= set(before) and before["nervous_grants"]
    cap = CONFIGS["rest"][1].trial_operations * 100
    p.advance(cap=cap)
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "adopted")
    after = protected(p.db)
    assert {k: (before.get(k), after.get(k)) for k in before.keys() | after.keys() if before.get(k) != after.get(k)} == {}
    made = methods.versions(p.db, *mk.VARIANTS)[-1]["id"]
    p.now += kit.DAY
    sid = mk.skill(p, 900, made=p.now, state="active", reason="validated", good=2, slot=mk.VARIANTS, version=made)
    p.now += kit.DAY
    kit.write(p.db, "UPDATE nervous_skills SET state='rolled_back', reason='live_failure', live_failed=2, state_at=?, "
                    "updated_at=? WHERE id=?", (p.now, p.now, sid))
    p.advance(cap=cap)
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "reverted")
    after = protected(p.db)
    assert {k: (before.get(k), after.get(k)) for k in before.keys() | after.keys() if before.get(k) != after.get(k)} == {}
    spent = p.db.execute("SELECT used, method_used FROM nervous_trial_days").fetchall()
    assert spent and all(0 < of_it <= used <= cap for used, of_it in spent)


def test_the_snapshot_holds_every_protected_name_that_is_a_constant_or_a_setting(p):
    held = protected(p.db)
    said = " ".join(v for k, v in held.items() if k.startswith("meta."))
    names = {k.rsplit(".", 1)[-1] for k in held}
    missing = {n for n in PROTECTED if n not in names and f'"{n}"' not in said}
    assert missing == set()
