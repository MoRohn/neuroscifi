"""What the method loop and the rules it may choose from cannot reach (CONTINUAL, spec 11.5): counts, floors, margins,
budgets, permissions, the gate's own test, the verifier and the evaluator. By scans of the source, each proved on planted
source, and by the loop's one way to act."""
import ast
from dataclasses import fields
import re

import pytest

import growth_scans as scans
from neuroscifi.growth import loop, rules, vocab
from neuroscifi.instance import learning_gate as gate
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


def sets(source) -> set:
    """The protected names a module gives a value: an assignment outside its own top level constants, `setattr`,
    `dataclasses.replace`, a keyword of a settings class, a change in place, or an UPDATE of a settings row."""
    tree, out = ast.parse(source), set()
    own = {id(n) for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))}

    def named(target):
        for n in ast.walk(target):
            if isinstance(n, ast.Attribute):
                yield n.attr
            elif isinstance(n, ast.Name):
                yield n.id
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
            if called == "setattr":
                out |= PROTECTED & {n for a in node.args for n in named(a)} or {"setattr"}
            elif called in ("replace", "update", "write_row", "write_regulated", "NervousConfig", "RestConfig", "SleepConfig"):
                out |= PROTECTED & {k.arg for k in node.keywords}
                if called.startswith("write_"):
                    out.add(called)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(
                r"\b(UPDATE|INSERT INTO|DELETE FROM)\s+(meta|settings|nervous_policies|nervous_grants)\b", node.value):
            out.add("a settings row")
    return out


def reached(source, rel) -> set:
    """The modules of SHUT_MODULES a module imports, whole or in part."""
    return {part for module, _ in scans.imported(source, rel) for part in module.split(".")[1:] if part in SHUT_MODULES}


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
    ("def f():\n    gate._won = lambda s: True\n", "_won")])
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
    "def f():\n    from ..nervous import authority\n"])
def test_the_import_scan_finds_a_planted_reach(source):
    assert reached(source, "growth/loop.py")


def test_every_module_that_puts_a_method_in_force_is_known():
    """`adopt` asks the gate; `install` is for a profile made for a study. Nothing else moves a version to `adopted`."""
    callers = {rel for rel, source in scans.sources().items() for n in ast.walk(ast.parse(source))
               if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("adopt", "install")
               and getattr(getattr(n.func, "value", None), "id", "") == "methods"}
    assert callers <= {"growth/loop.py"}
    assert "methods.install" not in SCANNED["growth/loop.py"]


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
