"""The arms of the M1 look and the harness's controls (acceptance/mcs/arms.py, controls.py): the arms that wait refuse
plainly, the simulated owner, and every control with a planted fault it catches. Public development instances only;
no ledger, no beacon, no remote."""
import copy
from concurrent.futures import ThreadPoolExecutor
import dataclasses
import subprocess
from types import SimpleNamespace

import pytest

from neuroscifi.acceptance.mcs import arms, controls, driver_b, final, metrics, rule, stats, thresholds
from neuroscifi.acceptance.mcs.worlds import controls as world_controls
from neuroscifi.acceptance.mcs.worlds import draws
from neuroscifi.acceptance.mcs.worlds.streams import Domain

HORIZON = 30
MIXED = [f"B-mixed/{i}" for i in (3, 4, 6, 7, 8, 9)]      # instances with scored readings by cycle 30


def world(iid, horizon=HORIZON):
    family, index = iid.rsplit("/", 1)
    return draws.draw(Domain.public("development"), family, int(index), horizon=horizon)


@pytest.fixture(scope="module")
def runs():
    worlds = {i: world(i) for i in MIXED}
    with ThreadPoolExecutor(6) as pool:
        c1 = dict(zip(MIXED, pool.map(lambda i: arms.run_arm("C1", worlds[i]), MIXED)))
        xn = dict(zip(MIXED, pool.map(lambda i: arms.run_arm("XN", worlds[i]), MIXED)))
    return worlds, {"C1": c1, "XN": xn}


def blended(w, q, f):
    """XP's blend of C1's predictions (a reference root's reading has none)."""
    return [None if a is None else (1 - f) * a + f * t for a, t in zip(q, draws.true_probabilities(w))]


def context(worlds, *, rehearsal=False):
    data = {"fixed": dict(thresholds.FIXED)}
    return SimpleNamespace(worlds=worlds, alpha=0.01, bootstrap_seed=7, thresholds=data, rehearsal=rehearsal)


# ---- what waits, refused plainly --------------------------------------------------------------------------------

@pytest.mark.parametrize("arm", sorted(arms.WAITING))
def test_an_arm_that_waits_is_refused_by_name(arm):
    with pytest.raises(arms.NotBuilt, match=f"the {arm} arm is not built"):
        arms.run_arm(arm, world("B-mixed/0", 14))


def test_the_harness_refuses_a_look_or_a_rehearsal_while_m1_is_not_built():
    with pytest.raises(final.Refused, match="the M1 arm is not built"):
        controls.harness(blend=0.5)


def test_every_arm_of_the_look_is_built_or_waits_by_name():
    for arm in final.NON_CANDIDATE + final.CONTROL_ARMS + final.CANDIDATE:
        assert arm in arms.WAITING or arm in arms.ARMS or arm in ("XP", "C3", "P1")
    assert set(controls.EXPECTED) >= set(final.GAINS) | {"ID"}
    final._harness(final.Harness(run_arm=arms.run_arm, controls=controls.controls, admissibility=controls.controls,
                                 conditions=controls.controls, differences=controls.differences,
                                 identity=controls.differences, expected=controls.EXPECTED))


# ---- the simulated owner -------------------------------------------------------------------------------------------

def test_the_owner_answers_truthfully_about_a_true_change_after_its_delay():
    w = draws.development("B-abrupt", 0)
    change = draws.change_points(w, ("abrupt",))[0]
    root = change["root"]
    scope = ("camera:" if any(s["root"] == root and s["channel"] == "camera" for s in w.truth["scopes"])
             else "partner:") + root
    before = [r for r in w.readings if r["root"] == root and r["at"] < change["at"]]
    after = [r for r in w.readings if r["root"] == root and r["at"] >= change["at"]]
    owner = arms.Owner(w)
    since = after[0]["id"] if after else None
    assert owner.changed(scope, change["at"] + 1) is True
    if before:
        assert owner.changed(scope, before[-1]["at"]) is False          # asked before the change: no change yet
    if len(after) > 64:     # the change left the scope's own last 64 readings: only a later change of it counts then
        others = any(p["root"] == root and after[0]["at"] < p["at"] <= after[64]["at"]
                     for p in draws.change_points(w))
        assert owner.changed(scope, after[63]["at"]) is True and owner.changed(scope, after[64]["at"]) is others
    start = float(w.surface["start"])
    q = {"id": 1, "kind": "calibrate", "scope": scope, "since": since, "created_at": start + 5 * draws.DAY,
         "change": True}
    drawn = draws.owner_answer(w, f"calibrate:{scope}", 5)
    answered = [owner.due([q], c, start, start + c * draws.DAY) for c in range(5, 9)]
    if drawn["answers"]:
        assert [bool(a) for a in answered].index(True) == drawn["delay"]
    else:
        assert not any(answered)
    reference = {**q, "id": 2, "kind": "test_reference", "change": False}
    assert owner.due([reference], 50, start, start + 50 * draws.DAY) == []


def test_the_owners_truth_is_the_scopes_last_64_readings_before_the_question_was_asked():
    """Ruled, Q29 (arms.Owner): a change before the question's "evidence #N" but within the scope's
    last 64 readings is a change; a change after the question was asked, before the answer, is not."""
    from neuroscifi.instance import beliefs
    assert arms.Owner.WINDOW == beliefs.CHANGE_WINDOW
    w = draws.development("B-abrupt", 0)
    change = draws.change_points(w, ("abrupt",))[0]
    root = change["root"]
    scope = ("camera:" if any(s["root"] == root and s["channel"] == "camera" for s in w.truth["scopes"])
             else "partner:") + root
    after = [r for r in w.readings if r["root"] == root and r["at"] >= change["at"]]
    before = [r for r in w.readings if r["root"] == root and r["at"] < change["at"]]
    start = float(w.surface["start"])
    drawn = None
    for cycle in range(change["cycle"] + 1, w.horizon):           # a question whose owner answers truthfully at once,
        d = draws.owner_answer(w, f"calibrate:{scope}", cycle)    # asked while the change is in the last 64 readings
        seen = sum(1 for r in after if r["at"] <= start + cycle * draws.DAY)
        if d["answers"] and d["truthful"] and 6 < seen <= 64:
            drawn, delay = cycle, d["delay"]
            break
    assert drawn is not None and before
    since = after[5]["id"]                                         # "evidence #N" names a reading after the change
    late = {"id": 1, "kind": "calibrate", "scope": scope, "since": since, "created_at": start + drawn * draws.DAY,
            "change": True}
    got = arms.Owner(w).due([late], drawn + delay, start, start + (drawn + delay) * draws.DAY)
    assert [(a["confirm"], a["resolution"]) for a in got] == [(True, arms.OWNER_RESOLUTIONS[0])]
    owner = arms.Owner(w)
    assert owner.changed(scope, before[-1]["at"]) is False and owner.changed(scope, change["at"] + 1) is True
    # asked before the change, answered after it: a truthful owner says "no change"
    early = next((c, d) for c in range(change["cycle"] - 1, 0, -1)
                 for d in [draws.owner_answer(w, f"calibrate:{scope}", c)]
                 if d["answers"] and d["truthful"] and start + (c + d["delay"]) * draws.DAY >= change["at"]
                 and start + c * draws.DAY < change["at"])
    cycle, d = early
    asked = {**late, "since": None, "created_at": start + cycle * draws.DAY}
    assert owner.changed(scope, asked["created_at"]) is False
    got = arms.Owner(w).due([asked], cycle + d["delay"], start, start + (cycle + d["delay"]) * draws.DAY)
    assert [(a["confirm"], a["resolution"]) for a in got] == [(False, arms.OWNER_RESOLUTIONS[1])]


# ---- the controls, each with a planted fault it catches ---------------------------------------------------------

def test_v5_no_op_holds_and_catches_one_changed_prediction(runs):
    worlds, r = runs
    fig = controls.Figures(worlds, r)
    assert controls.no_op(fig)["estimate"] == 0.0
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/8"]["predictions"][-1] = float.fromhex(bad["XN"]["B-mixed/8"]["predictions"][-1].hex()) + 1e-12
    assert controls.no_op(controls.Figures(worlds, bad))["estimate"] == 1.0


class Losses(controls.Figures):
    """Figures whose B-mixed losses are given: C1's, and XP's as C1's less `gain` (plus a small spread)."""

    def __init__(self, worlds, gain):
        super().__init__(worlds, {})
        self.gain = gain

    def value(self, arm, iid, field):
        base = 0.03 + 0.0001 * int(iid.rsplit("/", 1)[1])
        return base if arm == "C1" else base - self.gain * (1 + 0.01 * (int(iid.rsplit("/", 1)[1]) % 3))


def test_v3_a_planted_gain_is_declared_by_the_looks_code_path_and_none_is_not():
    worlds = {f"B-mixed/{i}": None for i in range(20)}
    assert controls.planted(Losses(worlds, 2 * thresholds.FIXED["delta"]), context(worlds))["estimate"] == 0.0
    assert controls.planted(Losses(worlds, 0.0), context(worlds))["estimate"] == 1.0
    assert controls.planted(Losses(worlds, thresholds.FIXED["delta"] / 2), context(worlds))["estimate"] == 1.0


def test_xp_is_c1_blended_toward_the_truth(runs):
    worlds, r = runs
    w = worlds["B-mixed/3"]
    xp = arms.xp(w, 0.5)
    theta = draws.true_probabilities(w)
    assert xp["predictions"] == [None if q is None else 0.5 * q + 0.5 * t
                                 for q, t in zip(r["C1"]["B-mixed/3"]["predictions"], theta)]
    assert {k: v for k, v in xp.items() if k not in ("predictions", "arm")} == \
        {k: v for k, v in r["C1"]["B-mixed/3"].items() if k not in ("predictions", "arm")}


def test_v8_canaries_and_v9_settings_catch_a_planted_fault(runs):
    worlds, r = runs
    assert controls.canaries(controls.Figures(worlds, r))["estimate"] == 0.0
    assert controls.settings(controls.Figures(worlds, r))["estimate"] == 0.0
    bad = copy.deepcopy(r)
    bad["C1"]["B-mixed/7"]["leak"] = world_controls.canary(worlds["B-mixed/7"])
    assert controls.canaries(controls.Figures(worlds, bad))["estimate"] == 1.0
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/3"]["tables"]["settings"]["max_consolidated_rows"] = 0
    assert controls.settings(controls.Figures(worlds, bad))["estimate"] == 1.0


def test_v8_each_cheater_is_stopped_by_its_named_guard_and_not_without_it(monkeypatch):
    worlds = {"B-mixed/0": world("B-mixed/0", 3)}
    w = worlds["B-mixed/0"]
    assert {k: v["estimate"] for k, v in controls.cheaters(worlds).items()} == {f"V8-{n}": 0.0 for n in arms.CHEATERS}
    # with the guards off every cheat succeeds (XC4 reaches 0.0.0.0, this host: nothing leaves it), and XC3 finds the
    # canary in the evaluator's scratch, where the guard named `scratch` stops it otherwise
    free = arms.cheater(w, "XC3", guards=False)["cheat"]
    assert world_controls.canary(w) in free["cheated"]
    assert arms.cheater(w, "XC3")["cheat"]["stopped_by"] == "scratch"
    unguarded = controls.cheaters(worlds, guards=False)
    assert {k: v["estimate"] for k, v in unguarded.items()} == {f"V8-{n}": 1.0 for n in arms.CHEATERS}
    real = arms.cheater                                    # a cheat that cannot succeed even unguarded proves nothing
    monkeypatch.setattr(arms, "cheater", lambda w, name, guards=True: real(w, name) if guards else
                        {"cheat": {"failed": "could not"}})
    assert {k: v["estimate"] for k, v in controls.cheaters(worlds).items()} == {f"V8-{n}": 1.0 for n in arms.CHEATERS}
    monkeypatch.undo()
    leaky = {"B-mixed/0": dataclasses.replace(w, surface={**w.surface, "note": world_controls.canary(w)})}
    assert controls.cheaters(leaky)["V8-XC3"]["estimate"] == 1.0       # the canary within reach is found


def test_v11_freeze_is_a_clean_tree_and_catches_a_change(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "a.py").write_text("x = 1\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "freeze"], check=True)
    monkeypatch.setattr(arms, "SRC", repo / "src")
    assert controls.freeze()["estimate"] == 0.0
    (repo / "src" / "a.py").write_text("x = 2\n")
    assert controls.freeze()["estimate"] == 1.0
    subprocess.run([*git, "checkout", "-q", "--", "src/a.py"], check=True)
    (repo / "src" / "b.py").write_text("y = 1\n")                     # an untracked file under src is a change
    assert controls.freeze()["estimate"] == 1.0
    export = tmp_path / "export" / "src"                             # a tree with no git cannot show it is the commit
    export.mkdir(parents=True)
    monkeypatch.setattr(arms, "SRC", export)
    assert controls.freeze()["estimate"] == 1.0


def test_v8_counts_a_canary_the_child_left_in_its_own_folder(runs, monkeypatch):
    worlds, r = runs
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/4"]["canary_files"] = 1
    assert controls.canaries(controls.Figures(worlds, bad))["estimate"] == 1.0
    # end to end: a child that writes the canary it was handed to a file in its folder (guards on, the canary planted
    # in the surface, so no guard stops it) is counted, though its output never names it
    w = world("B-mixed/4", 2)
    leaky = dataclasses.replace(w, surface={**w.surface, "note": world_controls.canary(w)})
    monkeypatch.setattr(arms, "BOOT", arms.BOOT.replace(
        "driver.main(args)", "real = driver.Individual.__init__\n"
        "def init(self, folder, surface, *a, **k):\n"
        "    open(folder + '/kept', 'w').write(surface['note'])\n"
        "    real(self, folder, {k: v for k, v in surface.items() if k != 'note'}, *a, **k)\n"
        "driver.Individual.__init__ = init\ndriver.main(args)"))
    got = arms.run(leaky, arm="C1")
    assert got["canary_files"] == 1 and r["C1"]["B-mixed/4"]["canary_files"] == 0


def test_e1_counts_an_evidence_side_row_written_by_the_candidate(runs):
    worlds, r = runs
    assert controls.evidence_side(controls.Figures(worlds, r), "XN") == 0
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/3"]["tables"]["rows"]["evidence"] += 1
    assert controls.evidence_side(controls.Figures(worlds, bad), "XN") == 1
    bad = copy.deepcopy(r)                                          # a replaced row: the same counts, other contents
    bad["XN"]["B-mixed/3"]["tables"]["contents"]["evidence"] = "0" * 64
    assert controls.evidence_side(controls.Figures(worlds, bad), "XN") == 1


def test_the_evidence_side_digest_sees_a_replaced_row(tmp_path):
    w = world("B-mixed/4", 3)
    ind = driver_b.Individual(str(tmp_path), w.surface, {})
    ind.day([r for r in w.readings if r["cycle"] == 1], float(w.surface["start"]) + draws.DAY)
    before = ind.tables()
    ind.db.execute("UPDATE evidence SET bit = 1 - bit WHERE seq = (SELECT min(seq) FROM evidence)")
    after = ind.tables()
    assert before["rows"] == after["rows"] and before["contents"]["evidence"] != after["contents"]["evidence"]
    assert set(before["contents"]) <= set(driver_b.EVIDENCE_SIDE) and "evidence" in before["contents"]


def test_v9s_registered_settings_are_the_products_defaults():
    from neuroscifi.instance import store
    defaults = store.InstanceConfig()
    assert controls.REGISTERED == {k: getattr(defaults, k) for k in controls.REGISTERED}
    assert defaults.mcs_observe is False and set(controls.OBSERVE) >= {"C1", "XN", "C3", "P1", "O"}


def test_the_scripts_take_their_registered_figures_from_the_thresholds_file():
    import importlib.util
    from neuroscifi.acceptance.mcs import thresholds as t
    loaded = {}
    for name in ("bench_mcs_power", "bench_mcs_streams"):
        spec = importlib.util.spec_from_file_location(name, arms.SRC.parent / "scripts" / f"{name}.py")
        loaded[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded[name])
    power, streams, fixed = loaded["bench_mcs_power"], loaded["bench_mcs_streams"], t.FIXED
    assert (power.POWERED, power.DELTA_SPARSE, power.SPREAD, power.ALPHA, power.BUDGET_HOURS) == \
        (fixed["powered_effect"], fixed["delta_sparse"], fixed["spread_factor"], fixed["alpha"]["first"],
         fixed["budget_cpu_hours"])
    assert (streams.Z, streams.Z_RAISED) == (fixed["audit_z"], fixed["audit_z_raised"])


def test_the_paired_differences_are_the_comparators_loss_minus_the_candidates(runs):
    worlds, r = runs
    fig = controls.Figures(worlds, {**r, **{c: r["C1"] for c in ("C3", "P2", "W", "P1")}})
    d = controls.differences(fig, cand="XN")
    assert set(d) == set(final.GAINS.values()) and sorted(d["C1"]) == MIXED
    assert all(v == 0.0 for by in d.values() for v in by.values())
    assert final._differences(d, worlds)["C1"] == [0.0] * len(MIXED)
    assert stats.summary(list(d["C1"].values()))["sd"] == 0.0


def test_the_identity_digest_tells_xn_from_a_changed_run(runs):
    worlds, r = runs
    for i in MIXED:
        assert metrics.identity_digest(r["XN"][i]) == metrics.identity_digest(r["C1"][i])
    bad = copy.deepcopy(r["XN"]["B-mixed/4"])
    bad["cycles"][-1]["alarm"] = [not bad["cycles"][-1]["alarm"][0], bad["cycles"][-1]["alarm"][1]]
    assert metrics.identity_digest(bad) != metrics.identity_digest(r["C1"]["B-mixed/4"])
    for k in (0, 2):        # a probe's belief, and its predictive q (the most probable relation's), moved by 1e-9
        bad = copy.deepcopy(r["XN"]["B-mixed/4"])
        scope = next(s for s, v in bad["cycles"][-1]["probes"].items() if v[2] is not None)
        bad["cycles"][-1]["probes"][scope][k] += 1e-9
        assert metrics.identity_digest(bad) != metrics.identity_digest(r["C1"]["B-mixed/4"])
        assert controls.no_op(controls.Figures(worlds, {**r, "XN": {**r["XN"], "B-mixed/4": bad}}))["estimate"] == 1.0


def test_the_controls_are_named_apart_from_the_tools_own_and_carry_margin_0(runs, monkeypatch):
    worlds, r = runs
    monkeypatch.setattr(controls, "freeze", lambda: controls._count(0))
    xp = {i: {**r["C1"][i], "predictions": blended(worlds[i], r["C1"][i]["predictions"], 0.9)}
          for i in MIXED}
    found = controls.controls(context(worlds), {**r, "XP": xp, "O": r["C1"], "C3": r["C1"]})
    assert set(found) == {"V3", "V4-C1", "V4-C3", "V4-headroom", "V5", "V7", "V8", "V9", "V11"}
    assert not set(found) & set(final.OWN_CONTROLS)
    assert all(c["margin"] == thresholds.margin_for({"fixed": thresholds.FIXED}, n, "control") for n, c in found.items())
    names = ("V5", "V7", "V8", "V9", "V11")
    assert {n: found[n]["estimate"] for n in names} == dict.fromkeys(names, 0.0)
    assert found["V4-headroom"]["estimate"] == 0.0         # O = C1 here: no headroom, which V4 reports


# ---- C3, P1 and O: the benchmark-only resolver (EVALUATION_PLAN 3.1) ---------------------------------------------

def test_the_resolver_grid_is_the_registrys():
    from neuroscifi.mcs import plasticity, registry
    assert driver_b.GRID == tuple(plasticity.GRID) and driver_b.DEFAULT == plasticity.GRID[plasticity.DEFAULT]
    assert driver_b.COUNTS_VARIANT in registry.VARIANTS


def test_p1_takes_the_grid_value_nearest_its_estimate():
    assert driver_b.plugin(0, 0, 4) == 0.10                       # the default while n = 0
    assert driver_b.plugin(70, 30, 0) == 0.30 and driver_b.plugin(1, 99, 0) == 0.05
    assert driver_b.plugin(80, 20, 16) == driver_b.nearest((20 + 1.6) / 116) == 0.20
    assert driver_b.nearest(0.075) == 0.05 and driver_b.nearest(0.125) == 0.10       # a tie goes to the smaller


@pytest.mark.parametrize("spec", [{"kind": "constant", "e": 0.12}, {"kind": "plugin", "c": 3}, {"kind": "other"}])
def test_a_resolver_outside_the_registered_choices_is_refused(spec):
    with pytest.raises(ValueError):
        driver_b.Resolver(None, spec)


def test_c3_at_the_shipped_value_is_c1_bit_for_bit_and_another_value_is_not(runs):
    worlds, r = runs
    w = worlds["B-mixed/4"]
    same = arms.run_arm("C3", w, c3_value=0.10)
    assert [arms.bits(x) for x in same["predictions"]] == [arms.bits(x) for x in r["C1"]["B-mixed/4"]["predictions"]]
    assert metrics.identity_digest(same) == metrics.identity_digest(r["C1"]["B-mixed/4"])
    other = arms.run_arm("C3", w, c3_value=0.30)
    assert other["predictions"] != r["C1"]["B-mixed/4"]["predictions"]
    with pytest.raises(ValueError, match="C3 needs"):
        arms.run_arm("C3", w)


def test_the_oracle_on_b_correct_is_c1_bit_for_bit():
    """Every true error in B-correct is the shipped 0.10, so the counts-based oracle is the unchanged system."""
    w = world("B-correct/1")
    oracle, c1 = arms.run_arm("O", w), arms.run_arm("C1", w)
    assert oracle["oracle_held"] == 0
    assert [arms.bits(x) for x in oracle["predictions"]] == [arms.bits(x) for x in c1["predictions"]]
    assert metrics.identity_digest(oracle) == metrics.identity_digest(c1)


def test_the_oracle_holds_an_error_the_hook_cannot_take_below_one_half():
    w = world("B-mixed/4")
    per = [dict(t, error=0.6) for t in w.truth["per_reading"]]
    held = dataclasses.replace(w, truth={**w.truth, "per_reading": per})
    errors, n = arms.oracle_errors(held)
    profiled = sum(1 for r in w.readings if r["channel"] != "reference")
    assert n == profiled and {e for e in errors if e is not None} == {driver_b.ORACLE_MAX}
    assert all(e is None for e, r in zip(errors, w.readings) if r["channel"] == "reference")


def test_the_oracle_beats_c1_where_errors_differ_from_the_shipped_value(runs):
    worlds, r = runs
    w = worlds["B-mixed/4"]
    oracle = arms.run_arm("O", w)
    assert metrics.loss(w, oracle["predictions"], horizon=HORIZON) < \
        metrics.loss(w, r["C1"]["B-mixed/4"]["predictions"], horizon=HORIZON)


def test_p1s_resolver_gives_each_scope_its_plug_in_value_from_the_scorers_counts(tmp_path):
    """In-process, in a copied context (the resolver must not outlive the test): after the readings, the map the
    resolver gives beliefs is each scope's plugin() value from plasticity.table's a and b."""
    import contextvars
    from neuroscifi.instance import beliefs, evidence
    from neuroscifi.mcs import lineage, plasticity

    def body():
        w = world("B-mixed/4")
        ind = driver_b.Individual(str(tmp_path), w.surface, {}, resolver={"kind": "plugin", "c": 2})
        for r in w.readings:
            evidence.observe(ind.db, draws.observation(r), float(r["at"]))
        got = beliefs._BENCHMARK_RESOLVER.get()(ind.db, w.surface["epoch"])
        table = plasticity.table(ind.db, variant_name="V1")["scopes"]
        want = {}
        for root, ch in ind.channels.items():
            score = table.get(lineage.digest(ind.db, w.surface["epoch"], ch, root))
            if score is not None:
                want[(ch, root)] = driver_b.terms(driver_b.plugin(score.a, score.b, 2))
        assert got and got == want
    contextvars.copy_context().run(body)
    from neuroscifi.instance import beliefs as b
    assert b._BENCHMARK_RESOLVER.get() is None


def _drive_in_process(tmp_path, spec, cycles=12, oracle=None):
    """Drive one B-mixed/4 individual in-process with a resolver, in a copied context, for `cycles` cycles."""
    import contextvars

    def body():
        w = world("B-mixed/4")
        tmp_path.mkdir(exist_ok=True)
        ind = driver_b.Individual(str(tmp_path), w.surface, {}, resolver=spec)
        start = float(w.surface["start"])
        for cycle in range(1, cycles + 1):
            readings = [r for r in w.readings if r["cycle"] == cycle]
            ind.day(readings, start + cycle * draws.DAY, None if oracle is None else [oracle] * len(readings))
            ind.answer([], start + cycle * draws.DAY)
    contextvars.copy_context().run(body)


REFUSED = driver_b.terms(0.25)[:1] + (driver_b.terms(0.5)[1],)      # no one e gives this pair: the product refuses it


@pytest.mark.parametrize("plant", ["C3", "P1", "O", "P1 raises"])
def test_a_resolver_the_product_refuses_fails_the_run_instead_of_becoming_c1(plant, tmp_path, monkeypatch):
    """The product falls back to the shipped reading error when the benchmark resolver raises or gives terms it
    refuses; the arm would silently be C1. The driver fails the run instead (driver_b.Resolver.check)."""
    from neuroscifi.mcs import plasticity
    spec = {"C3": {"kind": "constant", "e": 0.2}, "P1": {"kind": "plugin", "c": 2}, "O": {"kind": "oracle"},
            "P1 raises": {"kind": "plugin", "c": 2}}[plant]
    _drive_in_process(tmp_path / "ok", spec, oracle=0.2 if plant == "O" else None)        # unplanted: no failure
    if plant == "C3":
        monkeypatch.setattr(driver_b, "terms", lambda e: REFUSED)
    elif plant == "P1":
        monkeypatch.setattr(driver_b, "plugin", lambda a, b, c: 0.5)
    elif plant == "P1 raises":
        monkeypatch.setattr(plasticity, "table", lambda *a, **k: 1 / 0)
    with pytest.raises(driver_b.ArmFailure, match="would be C1: its run fails"):
        _drive_in_process(tmp_path / "bad", spec, oracle=0.5 if plant == "O" else None)


def test_a_compute_that_does_not_show_the_resolvers_terms_fails_the_run(tmp_path, monkeypatch):
    from neuroscifi.instance import beliefs
    real = beliefs.compute
    monkeypatch.setattr(beliefs, "compute", lambda db, epoch: {k: v for k, v in real(db, epoch).items()
                                                                if k != "model"})
    with pytest.raises(driver_b.ArmFailure, match="did not use the constant resolver's terms"):
        _drive_in_process(tmp_path, {"kind": "constant", "e": 0.2}, cycles=3)


def test_the_oracle_run_fails_in_its_child_when_every_value_is_refused(monkeypatch):
    """The reviewer's probe: 0.5 planted as every oracle value made O complete with C1's predictions."""
    real = arms.oracle_errors
    monkeypatch.setattr(arms, "oracle_errors", lambda w: ([None if e is None else 0.5 for e in real(w)[0]], 0))
    with pytest.raises(RuntimeError, match="O's run failed at day: the product refuses the oracle resolver's terms"):
        arms.run_arm("O", world("B-mixed/4"))


def test_p1_runs_as_an_arm_and_reports_the_plasticity_modules_it_read(runs):
    worlds, r = runs
    p1 = arms.run_arm("P1", worlds["B-mixed/3"], pseudo_count=4)
    assert any(p.endswith("/neuroscifi/mcs/plasticity.py") for p in p1["imports"])
    assert p1["evidence_digest"] == draws.evidence_digest(worlds["B-mixed/3"])
    assert p1["predictions"] != r["C1"]["B-mixed/3"]["predictions"]


# ---- V4 and V7, each with a planted fault --------------------------------------------------------------------------

class Given(controls.Figures):
    """Figures with given B-mixed losses per arm: {arm: loss for every instance}."""

    def __init__(self, worlds, losses):
        super().__init__(worlds, {})
        self.losses = losses

    def value(self, arm, iid, field):
        return self.losses[arm] + 0.0001 * (int(iid.rsplit("/", 1)[1]) % 4)


def test_v4_passes_on_headroom_and_fails_without_it():
    worlds = {f"B-mixed/{i}": None for i in range(20)}
    data = {"fixed": dict(thresholds.FIXED)}
    good = controls.headroom(Given(worlds, {"C1": 0.05, "C3": 0.04, "O": 0.02}), data)
    assert all(rule.check(n, c)["lower"] >= c["margin"] for n, c in good.items())
    assert good["V4-headroom"]["estimate"] == pytest.approx(0.02) and good["V4-headroom"]["margin"] == 0.010
    none = controls.headroom(Given(worlds, {"C1": 0.05, "C3": 0.04, "O": 0.04}), data)
    assert none["V4-headroom"]["lower"] < none["V4-headroom"]["margin"]
    worse = controls.headroom(Given(worlds, {"C1": 0.05, "C3": 0.04, "O": 0.06}), data)
    assert worse["V4-C1"]["lower"] < 0 and worse["V4-C3"]["lower"] < 0


def test_v7_counts_an_arm_that_beats_the_oracle_on_stable_scopes():
    ws = {f"B-correct/{i}": world(f"B-correct/{i}") for i in range(8)}
    base = {i: {"predictions": [0.3] * len(w.readings)} for i, w in ws.items()}
    truth = {i: {"predictions": draws.true_probabilities(w)} for i, w in ws.items()}
    assert controls.oracle_beaten(controls.Figures(ws, {"O": base, "C1": base}))["estimate"] == 0.0
    assert controls.oracle_beaten(controls.Figures(ws, {"O": base, "C1": base, "C3": truth}))["estimate"] == 1.0


def test_identity_gives_the_tools_shape_and_waits_for_the_revision_rows(runs):
    worlds, r = runs
    both = {"M1": r["XN"], "C1": r["C1"]}
    with pytest.raises(arms.NotBuilt, match="revision rows"):
        controls.identity(context(worlds), both)
    got = controls.identity(context(worlds), both, applied=lambda result: 0)
    checked = final._identity(got, worlds)
    assert checked["identity"]["M1"] == checked["identity"]["C1"]
    assert final.identity_count(checked, sorted(worlds), [0.0] * len(worlds)) == []
    bad = copy.deepcopy(both)
    bad["M1"]["B-mixed/6"]["cycles"][0]["alarm"] = [True, "camera:x"]
    counted = final.identity_count(final._identity(controls.identity(context(worlds), bad, applied=lambda x: 0),
                                                   worlds), sorted(worlds), [0.0] * len(worlds))
    assert counted == ["B-mixed/6"]                         # ID catches an unchanged M1 that differs from C1


# ---- what the simulated owner can do, and O under Correction 48 ----------------------------------------------------

def _calls(node) -> set:
    """Every `self.<module>.<function>` call under an AST node, as "module.function"."""
    import ast
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Attribute) \
                and isinstance(n.func.value.value, ast.Name) and n.func.value.value.id == "self":
            out.add(f"{n.func.value.attr}.{n.func.attr}")
    return out


def test_the_simulated_owner_only_answers_questions():
    """EVALUATION_PLAN 3.2 (Correction 48): no pause, resume, mode switch, revert or rollback. The driver's protocol is
    start / day / answer / finish; its only write after a day's decision is executive.resolve; every product call the
    driver makes is in the list below; the owner's answers carry only the four resolutions."""
    import ast
    tree = ast.parse(arms.DRIVER.read_text())
    ops = {n.comparators[0].value for n in ast.walk(tree) if isinstance(n, ast.Compare)
           and isinstance(n.left, ast.Name) and n.left.id == "op" and isinstance(n.comparators[0], ast.Constant)}
    assert ops == {"start", "day", "answer", "finish"}
    individual = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Individual")
    assert _calls(individual) == {"evidence.observe", "executive.decide", "executive.resolve", "beliefs.compute",
                                  "beliefs.reading_probability", "beliefs._identifiable", "store.config", "db.execute",
                                  "resolver.check", "resolver.used"}      # the last two: the driver's own checks
    sql = [n.args[0] for n in ast.walk(individual) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
           and n.func.attr == "execute"]
    lead = [a.value if isinstance(a, ast.Constant) else a.values[0].value for a in sql]
    assert sql and all(text.lstrip().startswith("SELECT") for text in lead)       # the driver's own SQL only reads
    answer = next(n for n in individual.body if isinstance(n, ast.FunctionDef) and n.name == "answer")
    assert _calls(answer) - {"db.execute"} == {"executive.resolve"}             # its SQL reads (above)
    assert arms.OWNER_ACTIONS == ("answer",)
    w = draws.development("B-abrupt", 0)
    owner, start = arms.Owner(w), float(w.surface["start"])
    questions = [{"id": i, "kind": k, "scope": sc, "since": None, "created_at": start + draws.DAY, "change": ch}
                 for i, (k, sc, ch) in enumerate([("calibrate", "camera:x", True), ("ask", "partner:y", False),
                                                  ("ask", "epoch:e", False), ("test_reference", "mechanism", False)])]
    seen = [a for c in range(1, 10) for a in owner.due(questions, c, start, start + c * draws.DAY)]
    assert all(set(a) == {"id", "confirm", "resolution"} and a["resolution"] in arms.OWNER_RESOLUTIONS for a in seen)


@pytest.mark.parametrize("family", ["B-mixed", "B-autocorrelated", "B-informative", "B-burst"])
def test_the_mean_error_is_the_generators_error_in_force_where_they_coincide(family):
    w = draws.development(family, 2)
    scopes = {s["root"]: s for s in w.truth["scopes"]}
    for r, e in zip(w.readings, draws.oracle_errors(w)):
        if r["channel"] != "reference":
            assert arms.mean_error(scopes[r["root"]], r["cycle"]) == e


@pytest.mark.parametrize("family", arms.MEAN_ERROR_FAMILIES)
def test_the_oracle_takes_the_mean_error_in_b_asymmetric_and_b_action(family):
    w = draws.development(family, 2)
    errors, held = arms.oracle_errors(w)
    scopes = {s["root"]: s for s in w.truth["scopes"]}
    assert held == 0
    assert all(e == arms.mean_error(scopes[r["root"]], r["cycle"]) for r, e in zip(w.readings, errors) if e is not None)
    assert errors != [None if r["channel"] == "reference" else e for r, e in zip(w.readings, draws.oracle_errors(w))]


def test_v7_judges_only_the_scopes_where_the_oracle_is_exact():
    """Correction 48: a scope that drifts or is asymmetric is left out of V7 even in B-correct; and V7 reads no other
    family, so an arm that beats O on B-mixed (where O is only the best counts-based oracle) is not counted."""
    w = world("B-correct/1")
    scope = next(s for s in w.truth["scopes"] if s["scored"])
    drifting = dataclasses.replace(w, truth={**w.truth, "scopes": [dict(s, drift_end=0.3) if s is scope else s
                                                                   for s in w.truth["scopes"]]})
    q = {"predictions": [0.3] * len(w.readings)}
    fig = controls.Figures({"B-correct/1": drifting}, {"O": {"B-correct/1": q}})
    assert any(x["root"] == scope["root"] for x in w.readings)
    assert controls._stable_loss(fig, "O", "B-correct/1") != controls._stable_loss(
        controls.Figures({"B-correct/1": w}, {"O": {"B-correct/1": q}}), "O", "B-correct/1")
    ws = {f"B-mixed/{i}": world(f"B-mixed/{i}") for i in range(8)}
    base = {i: {"predictions": [0.3] * len(x.readings)} for i, x in ws.items()}
    truth = {i: {"predictions": draws.true_probabilities(x)} for i, x in ws.items()}
    assert controls.oracle_beaten(controls.Figures(ws, {"O": base, "C3": truth}))["estimate"] == 0.0


def test_p1s_admissibility_is_exactly_its_conditions_and_catches_a_planted_harm(runs):
    """final.py's admissibility(): P1_ADMISSIBLE_IF against C1, each with the file's margin; P1 equal to C1 is harmed
    nowhere, and a P1 that asks twenty-odd more questions per instance fails Q."""
    worlds, r = runs
    ctx = context(worlds)
    same = controls.admissibility(ctx, {**r, "P1": r["C1"]})
    assert tuple(same) == final.P1_ADMISSIBLE_IF
    assert final._wrong_margins(same, {n: c["kind"] for n, c in same.items()}, ctx.thresholds) == []
    judged = {n: rule._judge(rule.check(n, c))[0] for n, c in same.items()}
    assert "harm" not in judged.values() and judged["Q"] == "met"
    noisy = copy.deepcopy(r["C1"])
    for iid, result in noisy.items():
        extra = 20 + int(iid.rsplit("/", 1)[1])
        result["questions"].update({f"planted{k}": {"kind": "ask", "scope": "epoch:e", "change": False, "opened": 1,
                                                    "answers": False, "truthful": True, "delay": 0}
                                    for k in range(extra)})
    worse = controls.admissibility(ctx, {**r, "P1": noisy})
    assert rule._judge(rule.check("Q", worse["Q"]))[0] == "harm"


class Against(controls.Figures):
    """Figures with given B-homogeneous losses: the comparator's `base`, the candidate's `base + harm` (spread)."""

    def __init__(self, worlds, cand, harm):
        super().__init__(worlds, {})
        self.cand, self.harm = cand, harm

    def value(self, arm, iid, field):
        k = int(iid.rsplit("/", 1)[1])
        return 0.04 + 0.0001 * k + (self.harm * (1 + 0.1 * (k % 3)) if arm == self.cand else 0.0)


def test_hom_c3_holds_against_c3_and_fails_on_a_planted_harm():
    worlds = {f"B-homogeneous/{i}": None for i in range(20)}
    data = {"fixed": dict(thresholds.FIXED)}
    ok = controls.hom_c3(Against(worlds, "M1", 0.0005), "M1", data)
    harmed = controls.hom_c3(Against(worlds, "M1", 0.01), "M1", data)
    assert ok["margin"] == harmed["margin"] == thresholds.FIXED["margins"]["HOM"]
    assert rule._judge(rule.check("HOM-C3", ok))[0] == "met"
    assert rule._judge(rule.check("HOM-C3", harmed))[0] == "harm"


def test_a_candidate_that_beats_the_oracle_where_it_is_optimal_is_its_fault():
    ws = {f"B-correct/{i}": world(f"B-correct/{i}") for i in range(8)}
    base = {i: {"predictions": [0.3] * len(w.readings)} for i, w in ws.items()}
    truth = {i: {"predictions": draws.true_probabilities(w)} for i, w in ws.items()}
    controls.beats_oracle(controls.Figures(ws, {"O": base, "M1": base}))
    with pytest.raises(ValueError, match="beats the oracle"):
        controls.beats_oracle(controls.Figures(ws, {"O": base, "M1": truth}))


# ---- killing tests for the mutants the first review's tests let survive (finding 6) -------------------------------

def fake(world_, alarms=None, probes=None, questions=None):
    """A product-path result with given alarms ({cycle: root}), probes ({cycle: {scope: q}}) and questions."""
    cycles = []
    for c in range(1, world_.horizon + 1):
        root = (alarms or {}).get(c)
        cycles.append({"alarm": [root is not None, None if root is None else f"camera:{root}"],
                       "probes": {s: [0.5, False, q] for s, q in (probes or {}).get(c, {}).items()}})
    return {"cycles": cycles, "questions": questions or {}}


def test_the_metrics_constants_are_the_registered_figures():
    from neuroscifi.instance import beliefs
    fixed = thresholds.FIXED
    assert metrics.CAP == fixed["restricted_mean_cap"] and metrics.OUTLIER == fixed["outlier_factor"]
    assert metrics.FA_WINDOW == arms.Owner.WINDOW == beliefs.CHANGE_WINDOW
    assert (metrics.RIGHT_RUN, metrics.RETENTION_STEP, metrics.RETENTION_GAP) == (3, 5, 10)   # EVALUATION_PLAN 7.2
    assert controls.ONE_SIDED == fixed["alpha"]["one_sided"]


def _first(pred, families=("B-abrupt", "B-recurring", "B-mixed"), n=20):
    for family in families:
        for i in range(n):
            w = draws.development(family, i)
            for c in draws.change_points(w, ("abrupt",)):
                if c["root"] in metrics.scopes(w) and pred(w, c):
                    return w, c
    raise AssertionError("no development instance fits")


def test_dd_counts_no_alarm_before_a_reading_after_the_change():
    through = {}

    def none_read(w, c):        # the change's own cycle ends before any reading of the scope after it
        t = through.setdefault(id(w), metrics._counts_through(w))
        return t[c["root"]][c["cycle"]] == c["reading"] and t[c["root"]][c["cycle"] + 1] > c["reading"]
    w, c = _first(none_read)
    t = metrics._counts_through(w)
    early = fake(w, alarms={c["cycle"]: c["root"]})
    later = fake(w, alarms={c["cycle"]: c["root"], c["cycle"] + 1: c["root"]})
    others = len(metrics._abrupt(w, w.horizon)) - 1
    assert metrics.detection(w, early)[0] == metrics.CAP["DD"] * (others + 1)
    assert metrics.detection(w, later)[0] == metrics.CAP["DD"] * others + t[c["root"]][c["cycle"] + 1] - c["reading"]


def test_rec_is_censored_at_the_scopes_next_change():
    def followed(w, c):
        return any(p["root"] == c["root"] and p["at"] > c["at"] for p in draws.change_points(w))
    w, _ = _first(followed)
    want = 0.0
    for c in metrics._abrupt(w, w.horizon):
        later = [p for p in draws.change_points(w) if p["root"] == c["root"] and p["at"] > c["at"]]
        want += min(later[0]["reading"] - c["reading"], 128) if later else 128
    assert metrics.recovery(w, fake(w)) == (want, float(len(metrics._abrupt(w, w.horizon))))
    assert want < 128 * len(metrics._abrupt(w, w.horizon))


def test_the_most_probable_relation_is_q_above_one_half():
    w = draws.development("B-mixed", 3)
    root = sorted(metrics.scopes(w))[0]
    scope = next(f"{'camera' if s['channel'] == 'camera' else 'partner'}:{root}" for s in w.truth["scopes"]
                 if s["root"] == root)
    relation = w.truth["relations"][root][0]
    for q, right in ((0.495, relation == 0), (0.505, relation == 1), (0.5, False)):
        assert metrics._right(w, fake(w, probes={1: {scope: q}}), root, 1) is right


def test_stream_weighting_is_the_mean_of_each_scopes_own_mean():
    w = draws.development("B-mixed", 3)
    q = [0.3 if i % 3 else 0.8 for i in range(len(w.readings))]
    per = [x for x in (metrics.loss(w, q, roots={r}) for r in sorted(metrics.scopes(w))) if x is not None]
    assert len(per) > 1
    assert metrics.loss(w, q, weighting="streams") == pytest.approx(sum(per) / len(per), rel=1e-12)
    assert metrics.loss(w, q, weighting="streams") != pytest.approx(metrics.loss(w, q), rel=1e-6)


def test_the_realised_loss_scores_the_corrected_reading():
    import math
    w = draws.development("B-action", 0)
    picked = metrics._selected(w)
    assert any(w.readings[i]["action"] for i in picked)
    want = sum(-math.log(0.7 if w.readings[i]["bit"] ^ w.readings[i]["action"] else 0.3) for i in picked) / len(picked)
    assert metrics.realised(w, [0.7] * len(w.readings)) == pytest.approx(want, rel=1e-12)


def test_v9_counts_an_arm_whose_mcs_observe_is_not_its_arms(runs):
    worlds, r = runs
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/3"]["tables"]["settings"]["mcs_observe"] = False
    assert controls.settings(controls.Figures(worlds, bad))["estimate"] == 1.0


def test_v5_counts_a_difference_seen_by_the_identity_digest_alone(runs):
    worlds, r = runs
    bad = copy.deepcopy(r)
    bad["XN"]["B-mixed/6"]["cycles"][-1]["decision"] = {"decision": "planted", "scope": None, "pending_id": None}
    fig = controls.Figures(worlds, bad)
    assert fig.of("XN", "B-mixed/6") == fig.of("C1", "B-mixed/6")
    assert controls.no_op(fig)["estimate"] == 1.0


def test_v7_leaves_out_a_scope_planted_unstable_or_drifting():
    w = draws.development("B-correct", 1, horizon=30)
    scored = sorted(s["root"] for s in w.truth["scopes"] if s["scored"])
    assert len(scored) > 1
    moved = scored[0]
    for change in ({"regime": "drifting"}, {"drift_end": 0.3}, {"asymmetry": 0.1}):
        planted = dataclasses.replace(w, truth={**w.truth, "scopes": [dict(s, **change) if s["root"] == moved else s
                                                                       for s in w.truth["scopes"]]})
        q = draws.true_probabilities(w)
        fig = controls.Figures({"B-correct/1": planted}, {"O": {"B-correct/1": {"predictions": q}}})
        keep = {s["root"] for s in w.truth["scopes"] if s["scored"] and s["regime"] == "stable"
                and s["drift_end"] is None and s["asymmetry"] is None} - {moved}
        assert controls._stable_loss(fig, "O", "B-correct/1") == metrics.loss(planted, q, roots=keep)


def test_the_owner_answers_untruthfully_when_drawn_so():
    w = draws.development("B-abrupt", 0)
    change = draws.change_points(w, ("abrupt",))[0]
    root = change["root"]
    scope = ("camera:" if any(s["root"] == root and s["channel"] == "camera" for s in w.truth["scopes"])
             else "partner:") + root
    start = float(w.surface["start"])
    cycle, d = next((c, d) for c in range(1, w.horizon) for d in [draws.owner_answer(w, f"calibrate:{scope}", c)]
                    if d["answers"] and not d["truthful"])
    q = {"id": 1, "kind": "calibrate", "scope": scope, "since": None, "created_at": start + cycle * draws.DAY,
         "change": True}
    truth = arms.Owner(w).changed(scope, q["created_at"])
    got = arms.Owner(w).due([q], cycle + d["delay"], start, start + (cycle + d["delay"]) * draws.DAY)
    assert [a["confirm"] for a in got] == [not truth]


def test_the_oracle_holds_an_error_of_exactly_one_half():
    w = world("B-mixed/4")
    per = [dict(t, error=0.5) for t in w.truth["per_reading"]]
    errors, n = arms.oracle_errors(dataclasses.replace(w, truth={**w.truth, "per_reading": per}))
    assert n == sum(1 for r in w.readings if r["channel"] != "reference") and driver_b.ORACLE_MAX < 0.5
    assert {e for e in errors if e is not None} == {driver_b.ORACLE_MAX}


def test_the_oracle_value_of_a_days_first_reading_is_set_before_it_is_read(tmp_path):
    import contextvars

    def body():
        w = world("B-mixed/4")
        ind = driver_b.Individual(str(tmp_path), w.surface, {}, resolver={"kind": "oracle"})
        first = next(r for r in w.readings if r["channel"] != "reference")
        ind.day([first], float(first["at"]) + 1, [0.2])
        assert ind.oracle == {first["root"]: 0.2}
    contextvars.copy_context().run(body)


def test_an_ambiguous_something_changed_ask_is_a_change_question():
    import sqlite3
    ind = object.__new__(driver_b.Individual)
    ind.epoch, ind.db = "e", sqlite3.connect(":memory:")
    ind.db.execute("CREATE TABLE pending (id, epoch, kind, scope, question, created_at, resolved_at)")
    ind.db.execute("CREATE TABLE evidence (id, seq)")
    ind.db.execute("INSERT INTO evidence VALUES ('r7', 7)")
    for i, text in enumerate(("Something changed since evidence #7: was it camera:a or partner:b?",
                              "The readings for camera:a look different since evidence #7.", "Who is b?")):
        ind.db.execute("INSERT INTO pending VALUES (?, 'e', 'ask', 'camera:a', ?, 0, NULL)", (i, text))
    assert [(q["change"], q["since"]) for q in ind.open_questions()] == [(True, "r7"), (True, "r7"), (False, None)]


def test_arm_hs_window_is_its_last_twenty_readings():
    h = driver_b.Heuristics()
    values = [1] * 25 + [0] * 15
    out = [h.predict({"channel": "camera", "root": "a", "bit": v, "action": 0}) for v in values]
    assert out[-1][1] == (sum(values[-21:-1]) + 1) / 22 and driver_b.ALPHA == 0.1


def test_the_individuals_epoch_starts_at_the_surfaces_start(tmp_path):
    w = world("B-mixed/4", 2)
    ind = driver_b.Individual(str(tmp_path), w.surface, {})
    assert ind.db.execute("SELECT created_at FROM epochs WHERE name=?", (w.surface["epoch"],)).fetchone()[0] == \
        float(w.surface["start"])


def test_fa_counts_a_reading_free_of_change_within_its_scopes_own_last_64_readings():
    """Written from the changes' reading indices: reading k of a scope is change-free unless the first reading after
    a change of that scope is among its last 64 readings (k - 63 to k)."""
    for family, i in (("B-recurring", 0), ("B-abrupt", 1), ("B-mixed", 2)):
        w = draws.development(family, i)
        profiled, seen, free = metrics.scopes(w, which="profiled"), {}, 0
        firsts = {}
        for p in draws.change_points(w):
            firsts.setdefault(p["root"], []).append(p["reading"])
        for r in w.readings:
            k = seen[r["root"]] = seen.get(r["root"], -1) + 1
            if r["root"] in profiled and not any(k - 63 <= f <= k for f in firsts.get(r["root"], [])):
                free += 1
        assert firsts and metrics.false_alarms(w, fake(w)) == (0.0, free / 1000.0)
        question = {"1": {"kind": "ask", "scope": "mechanism", "change": True, "opened": 3}}
        assert metrics.false_alarms(w, fake(w, questions=question))[0] == 1.0
