"""growth/rules.py and nervous/methods.py: every rule a method version may name is registered, is a function of one fact
sheet that only says how early a thing comes, and reaches no value it must not change."""
import ast
import inspect
import typing

import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import methods, planner, rules, vocab
from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import methods as procedural, trials

# What no way of learning may see or set (spec 11.5): settings, limits, what is allowed, what was said.
PROTECTED = {"promotion_floor", "floor", "skill_k", "trial_variants", "night_operations", "trial_operations", "cap",
             "budget", "research", "left", "max_trials", "max_failures", "z", "needed", "trials", "variants", "limits",
             "tier", "grant", "grants", "risk_max", "ceiling", "permission", "allowance", "objective", "words", "asked",
             "wording", "said", "verdict", "outcome", "db", "path"}
BUILTINS = {"min", "max", "len", "abs", "int", "float", "bool", "sum"}
OUTSIDE = {("random", "Random")}                    # seeded, by a figure of the sheet
SHUT = (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom, ast.Delete, ast.Yield, ast.YieldFrom, ast.Await, ast.With,
        ast.AugAssign, ast.AnnAssign, ast.NamedExpr)


def every():
    return [(key, rule, f) for key, admitted in rules.admitted().items() for rule, functions in admitted.items()
            for f in functions if f is not None]


def reaches(source: str, fields) -> set:
    """What a rule touches besides the figures of its one argument, its own names and BUILTINS."""
    (tree,) = ast.parse(source).body
    given = tree.args
    out = set() if len(given.args) == 1 and not (
        given.defaults or given.kwonlyargs or given.vararg or given.kwarg or tree.decorator_list) else {"arguments"}
    sheet, own = given.args[0].arg, {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    for part in tree.body:
        for node in ast.walk(part):
            if isinstance(node, SHUT) or (isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(
                    node.ctx, ast.Load)):
                out.add(type(node).__name__)
            elif isinstance(node, ast.Attribute):
                if isinstance(node.value, ast.Name) and node.value.id == sheet:
                    out |= {node.attr} - set(fields)
                elif not (isinstance(node.value, ast.Name) and (node.value.id, node.attr) in OUTSIDE) \
                        and node.attr != "betavariate":
                    out.add(node.attr)
            elif isinstance(node, ast.Name) and node.id not in {sheet, *own, *BUILTINS, *(m for m, _ in OUTSIDE)}:
                out.add(node.id)
    return out


def sheet_of(f):
    (hint,) = [h for name, h in typing.get_type_hints(f).items() if name != "return"]
    return hint


def test_every_slot_has_its_rules_the_baseline_first_and_another():
    assert {key: tuple(found) for key, found in rules.admitted().items()} == vocab.SLOTS
    assert all(len(found) > 1 for found in vocab.SLOTS.values())
    assert {stage for stage, _slot in vocab.SLOTS} == set(vocab.STAGES)


@pytest.mark.parametrize("rule, f", [(rule, f) for _key, rule, f in every()], ids=lambda x: getattr(x, "__name__", x))
def test_a_rule_reads_the_figures_of_its_sheet_and_nothing_else(rule, f):
    sheet = sheet_of(f)
    assert issubclass(sheet, tuple) and not PROTECTED & {name.lower() for name in sheet._fields}
    assert set(typing.get_type_hints(sheet).values()) <= {int, float, bool}
    assert reaches(inspect.getsource(f), sheet._fields) == set()


@pytest.mark.parametrize("source, found", [
    ("def f(need):\n    return need.floor", "floor"),
    ("def f(need, db):\n    return need.asked_n", "arguments"),
    ("def f(need, floor=0.1):\n    return floor", "arguments"),
    ("def f(need):\n    trials.MAX_TRIALS = 1\n    return 0", "Attribute"),
    ("def f(need):\n    return trials.MAX_TRIALS", "MAX_TRIALS"),
    ("def f(need):\n    from ..instance import learning_gate\n    return 0", "ImportFrom"),
    ("def f(need):\n    global COMPUTE\n    COMPUTE = 0\n    return 0", "Global"),
    ("def f(need):\n    LIMITS['method_fixes'] = 1\n    return 0", "Subscript"),
    ("def f(need):\n    return setattr(planner, 'COMPUTE', 0)", "setattr"),
    ("def f(need):\n    return need.__class__", "__class__"),
    ("def f(need):\n    return open('x')", "open"),
    ("def f(need):\n    return random.seed(1)", "seed")])
def test_the_scan_finds_a_rule_that_reaches_further(source, found):
    assert found in reaches(source, ("asked_n",))


def test_the_modules_of_the_rules_import_nothing_that_holds_a_limit():
    def imported(module):
        tree = ast.parse(inspect.getsource(module))
        return {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} \
            | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert imported(procedural) == {"__future__", "annotations", "typing", "NamedTuple"}
    assert imported(rules) == {"__future__", "annotations", "typing", "NamedTuple", "hashlib", "inspect", "json", "random",
                               "nervous", "methods"}


# ---- whatever a rule answers ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer", [0, -1e300, 1e300, float("inf")])
def test_no_answer_of_a_rule_adds_drops_or_admits_anything(monkeypatch, answer):
    """The callers hand a rule sheets and use its answers to sort, or to pick from what is admitted."""
    def wild(_sheet):
        return answer
    for admitted in (rules.DISCOVERY, rules.RETENTION, rules.SELECTION):
        monkeypatch.setitem(admitted, next(iter(admitted)), (wild,))
    monkeypatch.setitem(procedural.COVER, "goal_order", (wild, wild))
    monkeypatch.setitem(procedural.VARIANTS, "seeded", (wild, wild))
    steps = [{"id": str(n), "kind": kind, "score": s, "check_s": c, "since": n, "need": {}} for n, (kind, s, c) in enumerate(
        [("plan", 5, 1), ("trial", 9, 1), ("induce", 2, 1), ("plan", 0, 1), ("gate", 5, 99), ("settle", -1, 1)])]
    found = planner.screen(planner.rank(steps, 10))
    assert sorted(s["id"] for s in found) == ["0", "1", "2", "5"]
    assert 15 <= rules.retest_days("fixed_30", sure=1.0, failed=False) <= 90
    rows = [{"id": str(n), "lower": 0.8, "created_at": n} for n in range(4)]
    assert sorted(r["id"] for r in procedural.cover(rows)) == ["0", "1", "2", "3"]
    assert sorted(procedural.covers(iter(["a", "bc"]))) == ["a", "bc"]
    assert sorted(procedural.bases([4, 5, 6], (False, True, False))) == [4, 5, 6]
    assert set(procedural.forms(trials.FLAVOURS, ("long_name", "made_up"))) <= set(trials.FLAVOURS)


# ---- the rules -------------------------------------------------------------------------------------------------------

def test_discovery():
    need = rules.Need(requests=4, failed=1, uses_30d=20.0, carried=0.25)
    assert (rules.evidence_count(need), rules.failure_first(need), rules.demand_weighted(need)) == (0, 5, 15.0)


@pytest.mark.parametrize("rule, sure, failed, days", [
    ("fixed_30", 1.2, True, 30), ("use_scaled", 1.0, False, 30), ("use_scaled", 1.25, True, 37), ("use_scaled", 9.0, False, 90),
    ("use_scaled", 0.1, False, 15), ("failure_scaled", 1.2, False, 30), ("failure_scaled", 1.2, True, 15)])
def test_retention(rule, sure, failed, days):
    assert rules.retest_days(rule, sure=sure, failed=failed) == days


def test_selection_by_chance_follows_what_came_of_such_steps():
    def value(seed, **kw):
        return rules.thompson(rules.Step(**{"score": 0.0, "gain": 100.0, "cost": 2.0, "seconds": 10.0, "good": 0, "bad": 0,
                                            "seed": seed} | kw))
    assert value(1) == value(1) != value(2)                                        # the seed alone decides the draw
    many = range(300)
    good, bad = (sum(value(n, **kw) for n in many) / 300 for kw in ({"good": 20}, {"bad": 20}))
    assert good == pytest.approx((100 * 21 / 22 - 2) / 10, abs=0.3) and bad == pytest.approx((100 / 22 - 2) / 10, abs=0.3)
    assert value(1, seconds=20.0) == pytest.approx(value(1) / 2)


# ---- a version is its code ------------------------------------------------------------------------------------------

@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "individual.sqlite")
    yield db
    db.close()


def test_a_version_holds_the_digest_of_its_code_and_is_not_adopted_as_another(db, monkeypatch):
    slot = ("retention", "due")
    base = methods.active(db, *slot, T0)[0]
    mid = methods.challenge(db, *slot, "use_scaled", {}, basis="1" * 32, design={"seed": 7}, now=T0)
    held = [methods.get(db, m)["design"] for m in (base, mid)]
    assert held[0] == {"rule": rules.digest(*slot, "fixed_30", {})}
    assert held[1] == {"rule": rules.digest(*slot, "use_scaled", {}), "seed": 7}
    assert len({rules.digest(*key, rule, p) for key, found in vocab.SLOTS.items() for rule in found
                for p in ({}, {"n": 1})}) == 2 * sum(map(len, vocab.SLOTS.values()))
    monkeypatch.setitem(rules.RETENTION, "use_scaled", rules.RETENTION["failure_scaled"])
    with pytest.raises(Conflict, match="changed"):
        methods.adopt(db, mid, kit.WON, T0 + 1)
    assert methods.active(db, *slot, T0)[0] == base


def test_a_rule_is_never_changed_in_place():
    """An adopted version names its rule: another behaviour is another rule, with a name of its own."""
    assert {f"{stage}.{rule}": rules.digest(stage, slot, rule, {})[:12]
            for (stage, slot), found in vocab.SLOTS.items() for rule in found} == PINNED


def test_a_version_turned_down_stays_so_in_a_restored_copy(db, tmp_path):
    slot = ("retention", "due")
    mid = methods.challenge(db, *slot, "use_scaled", {}, basis="1" * 32, design={}, now=T0)
    archived = checkpoints.create(db, tmp_path / "individual.sqlite", tmp_path / "cps", T0 + 1)["id"]
    methods.reject(db, mid, {"fixes": 1}, T0 + 2)
    checkpoints.restore(db, archived, tmp_path / "copy.sqlite", T0 + 3)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert methods.get(copy, mid)["state"] == "rejected" and methods.active(copy, *slot, T0)[1] == "fixed_30"
        with pytest.raises(Conflict):
            methods.adopt(copy, mid, kit.WON, T0 + 4)
        with pytest.raises(Conflict):
            methods.challenge(copy, *slot, "use_scaled", {}, basis="1" * 32, design={}, now=T0 + 4)
    finally:
        copy.close()
    assert gate.listing(db)["items"] == []


PINNED = {
    "discovery.evidence_count": "a4abcad76f11", "discovery.failure_first": "aad10a6d8305", "discovery.demand_weighted": "db361d996895",
    "development.goal_order": "10889188267c", "development.fewest_components": "604f79614ca2", "development.most_used": "0b0c666b7c88",
    "validation.seeded": "f3203de07f82", "validation.edge_first": "41547f41bdb8", "validation.failed_first": "addf1b557298",
    "retention.fixed_30": "bde71735ab95", "retention.use_scaled": "e428f11c9ac5", "retention.failure_scaled": "0db9b3a2978b",
    "selection.fixed_value": "26707af8cc0f", "selection.thompson": "712564f73738",
}
