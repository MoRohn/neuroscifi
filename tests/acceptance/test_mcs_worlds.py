"""acceptance/mcs/worlds: the belief-stream world generator of the MCS look (EVALUATION_PLAN 4, PREREGISTRATION 5).

Determinism and a pinned test vector; named sub-streams (one family's or one part's draws never shift another's);
the prefix property at 14 and 30 cycles; the meta-ranges over many draws and the product's constants only in
B-correct; the leak audit passing on every public split and failing on planted leaks (its tolerances are fixed in
leak_audit.py, the commit that adds the generator, PREREGISTRATION 8); disjoint split domains and the sealed guard;
the canonical serialisation; the reference quantities; the world side of the controls; measurement only. And the
lead's two rulings: changes in time (a per-cycle hazard anchored to the registered per-reading one, one clock for
pairs and ramps, dormancy and birth, B-readhazard keeping the old clock) and ranges drawn per instance (a Latin
hypercube over the instance index)."""
import ast
import hashlib
import io
import json
import math
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from neuroscifi.acceptance.mcs import seal
from neuroscifi.acceptance.mcs.worlds import __main__ as command
from neuroscifi.acceptance.mcs.worlds import controls, draws, leak_audit, streams
from neuroscifi.acceptance.mcs.worlds.streams import Domain, DomainError

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "neuroscifi" / "acceptance" / "mcs" / "worlds"
DEV = Domain.public("development")

# The test vector: numpy 2.3.5 (pyproject.toml), PCG64 through SeedSequence, Generator.random() only. Updated
# deliberately for the lead's two rulings (per-cycle hazard; ranges per instance), which change every drawn world.
PINNED = {
    "B-mixed": "b801ec008496d963b81d6341e339682a78c917332cac67b24fde73cba81ad261",
    "B-sparse": "e7bc38bdcf03d25bae3ab048623ab757dcb6b02cce94b7b6af225a236707c747",
    "B-correct": "b5a1da95de2f016e95b05f49652a9e0966d6abbb9836b809ba8730c26a3302d7",
    "B-burst": "aadc4dc5e67c15d434fd17e7f9c9435557d7f1bd5d21dfb7782f8816e4a6ca8a",
}
PINNED_PREFIX_14 = "a9a8af7bf2c2adb137b3d85a2597f15d9576b729fcdfb918ae44d652c788d2cb"
PINNED_RANGES = "15d8dc91f5501c822f8d367a79b649262e04d4fcb9cfada40af70a24391ee812"
PINNED_FIRST = ({"cycle": 3, "at": 1852547869.526, "id": "ev-024e675d27511632550a", "epoch": "e-okgeorhzgc",
                 "channel": "reference", "action": 0, "bit": 0, "root": "fjigndds", "sample_id": "sm-f5b04f5de28c",
                 "actor": "fiufvg"},
                {"root": "fjigndds", "theta": 0.762012129971, "error": 0.237987870029, "signal": 1.0, "value": 1,
                 "state": ""})


def _rehearsal(i: int) -> Domain:
    return Domain.rehearsal("ab" * 20, "cd" * 32, f"T{i}")


def _surface_of(world):
    """Everything about the readings except their bits (what the schedule streams draw)."""
    return [(r["cycle"], r["at"], r["id"], r["root"], r["action"], r["sample_id"], r["actor"]) for r in world.readings]


# ---- determinism and the pinned vector -----------------------------------------------------------------------------

def test_the_pinned_test_vector_holds():
    for family, want in PINNED.items():
        assert draws.digest(draws.development(family, 0)) == want, family
    world = draws.development("B-mixed", 0)
    assert draws.digest(world.prefix(14)) == PINNED_PREFIX_14
    assert hashlib.sha256(seal.canonical(draws.draw_ranges(DEV, "B-mixed", 0))).hexdigest() == PINNED_RANGES
    assert (world.readings[0], world.truth["per_reading"][0]) == PINNED_FIRST
    assert np.__version__ == "2.3.5"


def test_a_draw_is_a_pure_function_of_its_arguments():
    for family in draws.FAMILIES:
        a, b = draws.draw(DEV, family, 3), draws.draw(Domain.public("development"), family, 3)
        assert a == b and draws.digest(a) == draws.digest(b)
    assert draws.digest(draws.development("B-mixed", 3)) != draws.digest(draws.development("B-mixed", 4))


def test_only_random_doubles_are_drawn_from_a_stream():
    """Every distribution is computed here from Generator.random(); no other Generator method is called."""
    called = set()
    for path in PACKAGE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value,
                                                                                                    ast.Name):
                if node.func.value.id in ("rng", "hidden"):
                    called.add(node.func.attr)
    assert called == {"random"}


# ---- named sub-streams ------------------------------------------------------------------------------------------------

def test_an_extra_draw_in_one_family_and_part_shifts_nothing_else(monkeypatch):
    before = {f: draws.digest(draws.development(f, 1)) for f in draws.FAMILIES}
    burst_surface = _surface_of(draws.development("B-burst", 1))
    original = Domain.stream

    def extra(self, name):
        rng = original(self, name)
        if name.startswith("B-burst/") and name.endswith("/regime"):
            rng.random()                     # one draw more in B-burst's regime streams
        return rng
    monkeypatch.setattr(Domain, "stream", extra)
    after = {f: draws.digest(draws.development(f, 1)) for f in draws.FAMILIES}
    assert {f for f in draws.FAMILIES if before[f] != after[f]} == {"B-burst"}
    assert _surface_of(draws.development("B-burst", 1)) == burst_surface


def test_a_family_range_changed_moves_only_that_family_and_never_its_schedule():
    for family in draws.FAMILIES:
        ranges = draws.draw_ranges(DEV, family, 2)[0]
        other = dict(ranges, burst_rate=[0.04, 0.05])
        a, b = draws.draw(DEV, family, 2, ranges=ranges), draws.draw(DEV, family, 2, ranges=other)
        if family == "B-burst":
            assert draws.digest(a) != draws.digest(b) and _surface_of(a) == _surface_of(b)
        else:
            assert a.readings == b.readings and a.truth["per_reading"] == b.truth["per_reading"]


def test_each_range_has_its_own_stream(monkeypatch):
    before = draws.draw_ranges(DEV, "B-mixed", 0)[0]
    monkeypatch.setitem(draws.META_RANGES, "burst_rate", (0.01, 0.02))
    after = draws.draw_ranges(DEV, "B-mixed", 0)[0]
    assert {k for k in before if before[k] != after[k]} == {"burst_rate"}


def test_a_scope_part_does_not_move_another_scope_part():
    """The hidden process of a scope does not move its schedule: B-asymmetric and B-action change only errors, so
    their schedules equal those drawn with the asymmetry and action ratios at other values."""
    for family, key in (("B-asymmetric", "asymmetry_ratio"), ("B-action", "action_ratio")):
        ranges = draws.draw_ranges(DEV, family, 0)[0]
        a = draws.draw(DEV, family, 0, ranges=ranges)
        b = draws.draw(DEV, family, 0, ranges=dict(ranges, **{key: [1.5, 1.6]}))
        assert _surface_of(a) == _surface_of(b)
        assert [s["error"] for s in a.truth["scopes"]] == [s["error"] for s in b.truth["scopes"]]


# ---- the prefix property ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("family", draws.FAMILIES)
def test_longer_horizons_never_redraw_earlier_cycles(family):
    for index in (0, 1, 2):
        full = draws.development(family, index)
        for cycles in (14, 30):
            short = draws.development(family, index, horizon=cycles)
            assert short == full.prefix(cycles)
            assert draws.digest(short) == draws.digest(full.prefix(cycles))
        assert draws.development(family, index, horizon=30).prefix(14) == draws.development(family, index,
                                                                                            horizon=14)


def test_the_prefix_and_horizon_are_checked():
    with pytest.raises(ValueError):
        draws.development("B-mixed", 0, horizon=101)
    with pytest.raises(ValueError):
        draws.development("B-mixed", 0, horizon=14).prefix(30)
    with pytest.raises(ValueError):
        draws.development("B-nothing", 0)


# ---- the meta-ranges --------------------------------------------------------------------------------------------------

def test_the_meta_ranges_are_the_preregistrations():
    text = (ROOT / "docs" / "mcs" / "PREREGISTRATION.md").read_text()
    for line in ("| Reading error: lower bound; upper bound | [0.01, 0.04]; [0.30, 0.40] |",
                 "uniform in [0, σ_max], σ_max in [0.6, 1.4]", "present with probability in [0, 0.5]; up to 0.8 logit",
                 "lower bound in [0.03, 0.05], upper bound in [0.4, 0.6]", "| Reading rate, upper bound in B-mixed | [6, 10] |",
                 "2 to 6 camera roots, 1 to 4 partners, 0 to 3 reference roots; share present at cycle 0 in [0.5, 0.8]",
                 "stable share in [0.5, 0.8]", "inside [1/400, 1/15]", "rate per reading in [0.002, 0.05], length 2 to 8",
                 "| Asymmetry ratio; action ratio | [1.5, 4] each |", "| Lag-one error correlation | [0.2, 0.7] |",
                 "| Sampling boost after a disagreeing reading | [2, 6] |",
                 "| Owner: answers; truthful; delay | [0.3, 1.0]; [0.85, 1.0]; 0 to 3 cycles |",
                 "| Owner: refuses a proposal; delay | [0, 0.2]; 0 to 3 cycles |"):
        assert line in text, line
    m = draws.META_RANGES
    assert (m["noise_lower"], m["noise_upper"], m["sigma_max"]) == ((0.01, 0.04), (0.30, 0.40), (0.6, 1.4))
    assert (m["offset_probability"], m["offset_max"]) == ((0.0, 0.5), (0.0, 0.8))
    assert (m["sparse_rate_lower"], m["sparse_rate_upper"], m["mixed_rate_upper"]) == ((0.03, 0.05), (0.4, 0.6),
                                                                                       (6.0, 10.0))
    assert (m["present_share"], m["stable_share"], m["hazard_per_reading"]) == ((0.5, 0.8), (0.5, 0.8),
                                                                                (1 / 400, 1 / 15))
    assert m["hazard"] == draws.HAZARD_PER_CYCLE == (0.0035807508535, 0.0954866894267)
    assert (m["burst_rate"], draws.PLAN_FIXED["burst_length"]) == ((0.002, 0.05), (2, 8))
    assert m["asymmetry_ratio"] == m["action_ratio"] == (1.5, 4.0) and m["lag_correlation"] == (0.2, 0.7)
    assert m["sampling_boost"] == (2.0, 6.0)
    assert (m["owner_answers"], m["owner_truthful"], m["owner_answer_delay"]) == ((0.3, 1.0), (0.85, 1.0), (0, 3))
    assert (m["owner_refuses"], m["owner_decision_delay"]) == ((0.0, 0.2), (0, 3))


def test_drawn_ranges_lie_inside_the_meta_ranges():
    for i in range(120):
        for family in ("B-mixed", "B-readhazard"):
            r = draws.check_ranges(draws.draw_ranges(_rehearsal(i % 3), family, i)[0])
            assert r["noise_lower"] < r["noise_upper"] and r["sparse_rate_lower"] < r["sparse_rate_upper"]
            assert math.isclose(sum(r["regime_weights"].values()), 1.0, abs_tol=1e-9)
            assert draws.hazard_key(family) in r and len({"hazard", "hazard_per_reading"} & set(r)) == 1
    r = draws.draw_ranges(DEV, "B-mixed", 0)[0]
    with pytest.raises(ValueError):
        draws.check_ranges(dict(r, sigma_max=1.5))
    with pytest.raises(ValueError):
        draws.check_ranges(dict(r, hazard=[0.1, 0.2]))
    with pytest.raises(ValueError):
        draws.check_ranges(dict(r, hazard_per_reading=[0.01, 0.02]))


def _inside(value, pair):
    return pair[0] - 1e-12 <= value <= pair[1] + 1e-12


def test_every_drawn_parameter_respects_its_range_and_the_product_constants_appear_only_in_b_correct():
    seen_regimes = set()
    for i in range(24):
        domain = _rehearsal(i)
        for family in draws.FAMILIES:
            w = draws.draw(domain, family, i, horizon=30)
            r = w.truth["ranges"]
            inst, scopes = w.truth["instance"], w.truth["scopes"]
            owner = inst["owner"]
            assert _inside(owner["answers"], r["owner_answers"]) and _inside(owner["truthful"], r["owner_truthful"])
            assert _inside(owner["refuses"], r["owner_refuses"])
            assert owner["answer_delay"] == r["owner_answer_delay"]
            if w.truth["variant"] != "beside-established":
                assert 2 <= sum(s["channel"] == "camera" for s in scopes) <= 6
                assert 1 <= sum(s["channel"] == "word" for s in scopes) <= 4
            else:
                assert 3 <= sum(s["role"] == "established" and s["channel"] != "reference" for s in scopes) <= 6
                assert 2 <= sum(s["role"] == "late-sparse" for s in scopes) <= 4
            assert 0 <= sum(s["channel"] == "reference" for s in scopes) <= 3
            for s in scopes:
                assert 1 <= s["birth"] <= draws.MAX_HORIZON and (s["birth"] == 1) != s["late_born"]
                assert s["dormant"] is None or 5 <= s["dormant"][1] <= 25
                low = r["sparse_rate_upper"] if s["role"] == "established" else r["sparse_rate_lower"]
                high = r["sparse_rate_upper"] if s["role"] in ("sparse", "late-sparse") else r["mixed_rate_upper"]
                assert _inside(s["rate"], (low, high))
                if family == "B-correct":
                    assert s["error"] == 0.10 and s["regime"] in ("stable", "reference")
                    assert s["channel"] != "reference" or s["flip"] == 0.15
                    continue
                assert s["error"] != 0.10 and s.get("flip") != 0.15
                assert _inside(s["error"], (r["noise_lower"], r["noise_upper"]))
                if s["channel"] == "reference":
                    assert _inside(s["flip"], (0.0, 0.35))
                    continue
                seen_regimes.add(s["regime"])
                if s["hazard"] is not None:
                    assert _inside(s["hazard"], r[draws.hazard_key(family)])
                    assert s["clock"] == ("reading" if family == "B-readhazard" else "cycle")
                for key, rkey in (("burst_rate", "burst_rate"), ("lag_correlation", "lag_correlation"),
                                  ("sampling_boost", "sampling_boost")):
                    assert (s[key] is not None) == (family == {"burst_rate": "B-burst",
                                                               "lag_correlation": "B-autocorrelated",
                                                               "sampling_boost": "B-informative"}[key])
                    assert s[key] is None or _inside(s[key], r[rkey])
                if s["asymmetry"] is not None:
                    assert _inside(s["asymmetry"]["ratio"], r["asymmetry_ratio"])
                if s["action"] is not None:
                    assert _inside(s["action"]["ratio"], r["action_ratio"])
                if family == "B-homogeneous":
                    assert s["regime"] == "stable" and s["drift_end"] is None
            if family == "B-homogeneous":
                assert len({s["error"] for s in scopes if s["channel"] != "reference"}) == 1
            if family in ("B-abrupt", "B-gradual", "B-recurring"):
                assert {s["regime"] for s in scopes if s["channel"] != "reference"} == {family[2:]}
            for t in w.truth["per_reading"]:
                assert 0.0 <= t["theta"] <= 1.0
                if family != "B-correct":
                    assert t["error"] != 0.10
    assert seen_regimes == set(draws.REGIMES)


def test_the_control_constants_are_the_products_and_are_not_imported():
    from neuroscifi.instance import beliefs
    assert draws.CONTROL_READING_ERROR == beliefs.READING_ERROR
    assert draws.CONTROL_REFERENCE_FLIP == beliefs.REFERENCE_FLIP
    assert draws.CONTROL_REFERENCE_ERROR == beliefs.REFERENCE_ERROR


def test_the_package_imports_only_the_standard_library_numpy_and_the_seal():
    for path in PACKAGE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
                assert all(n in {"argparse", "hashlib", "json", "math", "numpy"} for n in names), (path, names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                assert node.module.split(".")[0] in {"__future__", "dataclasses", "pathlib", "statistics",
                                                     "contextlib"}, (path, node.module)
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 1 and node.module in (None, "draws", "streams") or (
                    node.level == 2 and node.module is None and [a.name for a in node.names] == ["seal"]), \
                    (path, node.module)


def test_the_package_is_measurement_only():
    from neuroscifi import background
    assert any("neuroscifi.acceptance.mcs.worlds".startswith(p + ".") for p in background.MEASUREMENT_ONLY)
    assert seal.GENERATOR_NAME == "src/neuroscifi/acceptance/mcs/worlds"
    src = ROOT / "src" / "neuroscifi"
    # RECURSIVE-1's evaluator (acceptance/learning) reuses the generator's primitives and leak audit; it is measurement
    # only too, so no product module reaches the generator through it either
    learning = src / "acceptance" / "learning"
    assert "neuroscifi.acceptance.learning" in background.MEASUREMENT_ONLY
    for path in src.rglob("*.py"):
        if PACKAGE in path.parents or path.parent == PACKAGE.parent or learning in path.parents:
            continue
        assert "acceptance.mcs.worlds" not in path.read_text() and "mcs.worlds" not in path.read_text(), path


# ---- the leak audit ---------------------------------------------------------------------------------------------------

def _audit_set(domain: Domain, primary: int = 30, other: int = 10, horizon: int = draws.MAX_HORIZON):
    return [draws.draw(domain, f, i, horizon=horizon)
            for f in draws.FAMILIES for i in range(primary if f in ("B-mixed", "B-sparse") else other)]


@pytest.fixture(scope="module")
def dev_set():
    return _audit_set(DEV)


def test_the_tolerances_are_fixed_and_as_documented():
    assert (leak_audit.FLOOR, leak_audit.Z, leak_audit.MAX_TOLERANCE) == (0.02, 4.0, 0.25)
    assert leak_audit.tolerance(400, 400) == pytest.approx(0.02 + 4.0 * 0.25 * math.sqrt(2 / 400))
    assert leak_audit.tolerance(400, 400, 0.1) == pytest.approx(0.42)
    assert leak_audit.tolerance(0, 10) == math.inf
    # the cluster-robust standard error: equal to the independent one when every unit is its own instance
    rng = np.random.default_rng(1)
    pred, y = rng.random(4000) < 0.5, rng.random(4000) < 0.5
    se = leak_audit.cluster_se(pred, y, np.arange(4000))
    assert se == pytest.approx(leak_audit.independent_bound(int(y.sum()), int((~y).sum())), rel=0.05)
    # and larger when whole instances share a label and a prediction
    groups = np.repeat(np.arange(100), 40)
    shared_y, shared_p = np.repeat(rng.random(100) < 0.5, 40), np.repeat(rng.random(100) < 0.5, 40)
    assert leak_audit.cluster_se(shared_p, shared_y, groups) > 4 * se


def test_the_leak_audit_passes_on_the_development_split(dev_set):
    result = leak_audit.check(dev_set)
    tested = {(row["level"], row["label"]) for row in result["rows"] if row["status"] == "within"}
    assert {("scope", "noise"), ("scope", "noise_within"), ("scope", "regime"), ("scope", "change_hazard"),
            ("reading", "reading_error"), ("reading", "true_value")} <= tested
    predictors = {row["predictor"] for row in result["rows"]}
    assert {"centroid", "logistic"} <= predictors
    assert {f"stump:{f}" for f in leak_audit.SCOPE_FEATURES} <= predictors


@pytest.mark.parametrize("split", ["selection", "confirmation"])
def test_the_leak_audit_passes_on_the_other_public_splits(split):
    leak_audit.check(_audit_set(Domain.public(split)))


def test_the_leak_audit_passes_on_the_documented_public_sets_or_says_they_are_too_small():
    for split in streams.PUBLIC_SPLITS:
        worlds = draws.public_set(split, horizon=30)
        result = leak_audit.audit(worlds)
        assert result["passed"], split


def _leaky(world, how):
    """A deliberately leaky copy of a world."""
    scopes = world.truth["scopes"]
    median = 0.16
    if how == "name":                        # a high-noise scope's name starts with "z", a low-noise one's with "a"
        rename = {s["root"]: ("z" if s["error"] > median else "a") + s["root"][1:] for s in scopes}
        readings = tuple(dict(r, root=rename[r["root"]]) for r in world.readings)
        surface = dict(world.surface, scopes=[dict(s, root=rename[s["root"]]) for s in world.surface["scopes"]])
        truth = dict(world.truth, scopes=[dict(s, root=rename[s["root"]]) for s in scopes],
                     per_reading=[dict(t, root=rename[t["root"]]) for t in world.truth["per_reading"]])
        return replace(world, surface=surface, readings=readings, truth=truth)
    if how == "order":                       # the surface lists scopes from the least to the most noisy
        error = {s["root"]: s["error"] for s in scopes}
        return replace(world, surface=dict(world.surface, scopes=sorted(world.surface["scopes"],
                                                                        key=lambda s: error[s["root"]])))
    if how == "action":                      # a changing scope's readings carry action 1 more often (bit kept XOR)
        changing = {s["root"] for s in scopes if s["regime"] != "stable"}
        rng = np.random.default_rng(0)
        out = []
        for r in world.readings:
            if r["root"] in changing and r["action"] == 0 and rng.random() < 0.5:
                r = dict(r, action=1, bit=1 - r["bit"])
            out.append(r)
        return replace(world, readings=tuple(out))
    raise ValueError(how)


@pytest.mark.parametrize("how", ["name", "order", "action"])
def test_the_leak_audit_fails_on_a_planted_leak(dev_set, how):
    leaky = [_leaky(w, how) for w in dev_set]
    with pytest.raises(leak_audit.LeakFound):
        leak_audit.check(leaky)
    result = leak_audit.audit(leaky)
    assert not result["passed"] and max(row["skill"] for row in result["leaks"]) > leak_audit.MAX_TOLERANCE


def test_the_leak_audit_refuses_a_set_too_small_to_test():
    with pytest.raises(leak_audit.AuditTooSmall):
        leak_audit.check([draws.development("B-mixed", i, horizon=14) for i in range(4)])


def test_rate_is_exempt_in_b_informative_only():
    assert leak_audit.EXEMPT == {("scope", "B-informative"): ("log_rate",), ("reading", "B-action"): ("action",)}


# ---- splits and the sealed guard --------------------------------------------------------------------------------------

def test_public_splits_are_disjoint_domains_from_fixed_labels():
    seeds = {s: streams.split_seed(s) for s in streams.PUBLIC_SPLITS}
    assert len(set(seeds.values())) == 3
    for split, seed in seeds.items():
        assert seed == hashlib.sha256(f"neuroscifi/mcs/worlds/{split}".encode()).digest()
    sets = {s: draws.public_set(s, horizon=14) for s in streams.PUBLIC_SPLITS}
    for s, worlds in sets.items():
        assert len(worlds) == sum(draws.PUBLIC_SIZES[s].values())
        assert {w.truth["domain"] for w in worlds} == {"public"} and {w.truth["tag"] for w in worlds} == {f"public:{s}"}
    evidence = [draws.evidence_digest(w) for worlds in sets.values() for w in worlds]
    assert len(evidence) == len(set(evidence))
    assert draws.PUBLIC_SIZES["development"] == {"B-mixed": 20, "B-sparse": 20, **{f: 5 for f in draws.FAMILIES[2:]}}
    assert draws.PUBLIC_SIZES["confirmation"] == {"B-mixed": 20, "B-sparse": 20, "B-correct": 10, "B-homogeneous": 10,
                                                  **{f: 10 for f in draws.SMALL_FAMILIES}}


def test_a_domain_cannot_be_made_by_hand_or_from_an_unknown_split():
    with pytest.raises(DomainError):
        Domain("sealed", "sealed:M1-L1", b"\0" * 32)
    with pytest.raises(DomainError):
        Domain.public("sealed")
    with pytest.raises(DomainError):
        draws.draw("development", "B-mixed", 0)


def _ledger(tmp_path, look="M1-L1"):
    """A ledger with one completed look (open and completing lines as seal writes them)."""
    opened = {"event": "open", "look": look, "mechanism": "M1", "freeze_commit": "1" * 40,
              "preregistration_sha256": "2" * 64, "round": 1000}
    opened["digest"] = seal.line_digest(opened)
    randomness = hashlib.sha256(b"a round").hexdigest()
    seed = seal.derive_seed(opened["freeze_commit"], opened["preregistration_sha256"], look, randomness)
    done = {"event": "complete", "look": look, "opens": opened["digest"], "round": 1000, "randomness": randomness,
            "seed": seed.hex()}
    done["digest"] = seal.line_digest(done)
    path = tmp_path / seal.LEDGER_NAME
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(opened) + "\n" + json.dumps(done) + "\n")
    return opened["digest"], seed


def test_the_sealed_domain_is_reached_only_from_a_completed_look(tmp_path):
    digest, seed = _ledger(tmp_path)
    domain = Domain.sealed(digest, repo=tmp_path)
    assert domain.kind == "sealed" and domain.tag == "sealed:M1-L1" and domain._seed == seed
    with pytest.raises(seal.Refused):
        Domain.sealed("f" * 64, repo=tmp_path)
    worlds = draws.sealed_set(digest, 40, 40, repo=tmp_path, horizon=1)
    assert len(worlds) == 40 + 40 + 120 + 20 + 90          # 2n + 230 (Correction 2)
    assert {w.truth["domain"] for w in worlds} == {"sealed"}
    public = {draws.evidence_digest(w) for w in draws.public_set("development", horizon=1)}
    assert not public & {draws.evidence_digest(w) for w in worlds}
    with pytest.raises(DomainError):
        draws.draw(domain, "B-mixed", 0, ranges=draws.draw_ranges(domain, "B-mixed", 0)[0])


def test_public_and_sealed_paths_never_cross(tmp_path):
    digest, _ = _ledger(tmp_path)
    sealed = Domain.sealed(digest, repo=tmp_path)
    with pytest.raises(DomainError):
        draws._set(sealed, "public", {"B-mixed": 1}, 1)
    with pytest.raises(DomainError):
        draws._set(DEV, "sealed", {"B-mixed": 1}, 1)
    with pytest.raises(DomainError):
        draws.require(draws.draw(sealed, "B-mixed", 0, horizon=1), "public")
    with pytest.raises(DomainError):
        draws.require(draws.development("B-mixed", 0, horizon=1), "sealed")
    rehearsal = Domain.rehearsal("1" * 40, "2" * 64, "M1-L1")
    assert rehearsal.kind == "public" and rehearsal._seed != sealed._seed


def test_a_sealed_seed_equal_to_a_public_or_rehearsal_seed_is_refused(tmp_path, monkeypatch):
    digest, _ = _ledger(tmp_path)
    monkeypatch.setattr(seal, "seed_of", lambda d, repo: streams.split_seed("development"))
    with pytest.raises(DomainError):
        Domain.sealed(digest, repo=tmp_path)
    rehearsal = seal.derive_seed("1" * 40, "2" * 64, "M1-L1-rehearsal", "0" * 64)
    monkeypatch.setattr(seal, "seed_of", lambda d, repo: rehearsal)
    with pytest.raises(DomainError):
        Domain.sealed(digest, repo=tmp_path)


# the digest of the confirmation split's first 60 instances at horizon 1, computed before Correction 30 added the small
# families (the full set's digest at horizon 100 before the change: 01189c742f7f9f875930d542ecf489a4830bf0c33e489a1e0f
# ebd179ff9a71e9, checked against the same draws after it)
CONFIRMATION_BEFORE = "5e7787ae9e86735dfcea16c1f9e5a3b0cc88fd5861ad343f1b472ea25bc4fdf1"


def test_a_set_of_the_smallest_look_size_has_a_testable_scope_label():
    """Correction 41: at n_M = n_S = 40 (the smallest look, PREREGISTRATION 8) a clean set has a scope label the leak
    audit can test at either Z of the thresholds file (leak_audit.ZS), so the audit cannot void the smallest look for
    want of one; and the test changes no draw: each world of the set is the one drawn alone by domain, family and
    index (draws.look_sizes)."""
    worlds = draws.audit_set(1, 40, 40)
    assert len(worlds) == sum(draws.look_sizes(40, 40).values()) == 310
    digest = draws.set_digest(worlds)
    for z in leak_audit.ZS:
        result = leak_audit.audit(worlds, z)
        assert not leak_audit.voids(result) and result["leaks"] == []
        assert any(r["level"] == "scope" and r["status"] == "within" for r in result["rows"])
    assert draws.set_digest(worlds) == digest
    for w in (worlds[0], worlds[-1]):
        alone = draws.draw(draws.audit_domain(1), w.family, w.truth["index"])
        assert draws.evidence_digest(alone) == draws.evidence_digest(w)


def test_look_sizes_are_the_preregistrations():
    assert draws.look_sizes(40, 60) == {"B-mixed": 40, "B-sparse": 60, "B-correct": 120, "B-homogeneous": 20,
                                        **{f: 10 for f in draws.SMALL_FAMILIES}}      # B-correct: Correction 2
    assert draws.look_sizes(110, 400)["B-mixed"] == 110 and draws.LOOK_CEILING == 400     # the budget cap's ceiling
    for bad in ((30, 40), (40, 410), (45, 40), (True, 40)):
        with pytest.raises(ValueError):
            draws.look_sizes(*bad)


def test_the_leak_audits_clean_sets_are_public_sets_under_their_own_labels():
    """PREREGISTRATION 8, Correction 25: seeds are the SHA-256 of neuroscifi/mcs/worlds/audit-00 onwards."""
    d0, d100 = draws.audit_domain(0), draws.audit_domain(100)
    assert (d0.kind, d0.tag, d100.tag) == ("public", "public:audit-00", "public:audit-100")
    want = hashlib.sha256(b"neuroscifi/mcs/worlds/audit-00").digest()
    assert d0.stream("x").random() == seal.stream(want, "public:audit-00/x").random()
    first = draws.draw(d0, "B-correct", 0, horizon=14)
    assert first.truth["domain"] == "public" and first.truth["tag"] == "public:audit-00"
    assert draws.digest(first) != draws.digest(draws.draw(draws.audit_domain(1), "B-correct", 0, horizon=14))
    assert draws.digest(first) != draws.digest(draws.development("B-correct", 0, horizon=14))
    assert (draws.AUDIT_SETS, draws.AUDIT_RECOUNT) == (range(0, 100), range(100, 200))     # fixed: Correction 31
    assert draws.audit_domain(199).tag == "public:audit-199"
    for bad in (-1, 200, True, "00"):
        with pytest.raises(ValueError):
            draws.audit_domain(bad)


def test_the_four_kinds_of_domain_cannot_collide(tmp_path, monkeypatch):
    """Audit domains are the fourth constructor (streams.Domain.audit): their tags differ from every split's,
    rehearsal's and sealed look's, their seeds from every split's, and a sealed domain refuses an audit seed."""
    tags = {Domain.public(s).tag for s in streams.PUBLIC_SPLITS}
    audits = {Domain.audit(k).tag for k in (*streams.AUDIT_SETS, *streams.AUDIT_RECOUNT)}
    rehearsal = Domain.rehearsal("1" * 40, "2" * 64, "M1-L1").tag
    assert len(audits) == 200 and not audits & tags and rehearsal not in audits | tags
    seeds = {streams.audit_seed(k) for k in (*streams.AUDIT_SETS, *streams.AUDIT_RECOUNT)}
    assert len(seeds) == 200 and not seeds & {streams.split_seed(s) for s in streams.PUBLIC_SPLITS}
    digest, _ = _ledger(tmp_path)
    monkeypatch.setattr(seal, "seed_of", lambda d, repo: streams.audit_seed(37))
    with pytest.raises(DomainError, match="audit set's seed"):
        Domain.sealed(digest, repo=tmp_path)
    assert Domain.sealed.__doc__ and "four ways" in streams.__doc__


def test_the_audits_z_is_4_or_5_and_the_alarms_are_listed_by_label_and_predictor():
    """PREREGISTRATION 8, Correction 31."""
    assert leak_audit.ZS == (4.0, 5.0)
    # tolerance = 0.02 + Z x max(0.25 sqrt(1/n1 + 1/n0), se): with n1 = n0 = 50 the first term is 0.05
    assert leak_audit.tolerance(50, 50) == pytest.approx(0.02 + 4 * 0.05)
    assert leak_audit.tolerance(50, 50, 0.0, 5) == pytest.approx(0.02 + 5 * 0.05)
    assert leak_audit.tolerance(50, 50, 0.07, 5) == pytest.approx(0.02 + 5 * 0.07)
    for bad in (3, 4.5, 6, True):
        with pytest.raises(ValueError):
            leak_audit.tolerance(50, 50, 0.0, bad)
    within = {"level": "scope", "label": "noise", "predictor": "stump:channel", "status": "within"}

    def result(*leaks, tested=True):
        rows = ([within] if tested else []) + [dict(within, status="leak", label=l, predictor=p) for l, p in leaks]
        return {"leaks": [r for r in rows if r["status"] == "leak"], "rows": rows}
    clean = {f"audit-{k:02d}": result() for k in range(5)}
    assert leak_audit.alarms(clean) == {"alarms": 0, "sets": [], "untestable": 0, "untestable_sets": [], "by": {},
                                        "repeated": False}
    two = {**clean, "audit-01": result(("noise", "logistic")), "audit-03": result(tested=False)}
    # Correction 41: a set with no leak alarm and no testable scope label is counted apart, as untestable
    assert leak_audit.alarms(two) == {"alarms": 1, "sets": ["audit-01"], "untestable": 1,
                                      "untestable_sets": ["audit-03"], "by": {"noise/logistic": ["audit-01"]},
                                      "repeated": False}
    again = {**two, "audit-04": result(("noise", "logistic"), ("regime", "centroid"), tested=False)}
    out = leak_audit.alarms(again)
    assert out["alarms"] == 2 and out["untestable"] == 1 and out["repeated"] is True
    assert out["by"] == {"noise/logistic": ["audit-01", "audit-04"], "regime/centroid": ["audit-04"]}


def test_a_set_audited_at_z_5_has_wider_tolerances_than_at_4():
    worlds = _audit_set(Domain.public("development"))
    four, five = leak_audit.audit(worlds), leak_audit.audit(worlds, 5)
    pairs = [(a["tolerance"], b["tolerance"]) for a, b in zip(four["rows"], five["rows"]) if a["skill"] is not None]
    assert pairs and all(b > a for a, b in pairs)


def test_the_confirmation_split_has_the_nine_small_families_and_its_earlier_instances_are_unchanged():
    """PREREGISTRATION Correction 30: 10 of each small family were added; the 60 instances it had before are the
    same instances (the digest of each family's first draws before the change, pinned here)."""
    assert draws.PUBLIC_SIZES["confirmation"] == {"B-mixed": 20, "B-sparse": 20, "B-correct": 10,
                                                  "B-homogeneous": 10, **{f: 10 for f in draws.SMALL_FAMILIES}}
    domain = Domain.public("confirmation")
    before = {"B-mixed": 20, "B-sparse": 20, "B-correct": 10, "B-homogeneous": 10}
    worlds = [draws.draw(domain, f, i, horizon=1) for f, n in before.items() for i in range(n)]
    assert draws.set_digest(worlds) == CONFIRMATION_BEFORE


# ---- canonical serialisation --------------------------------------------------------------------------------------------

def test_the_canonical_serialisation_round_trips_and_its_digest_is_stable():
    for family in draws.FAMILIES:
        w = draws.development(family, 5, horizon=30)
        data = draws.canonical(w)
        assert data == seal.canonical(json.loads(data)) and data.isascii()
        back = draws.from_canonical(data)
        assert back == w and draws.digest(back) == draws.digest(w) and draws.canonical(back) == data
    w = draws.development("B-mixed", 5, horizon=30)
    hidden = replace(w, truth=dict(w.truth, index=99))
    assert draws.evidence_digest(hidden) == draws.evidence_digest(w) and draws.digest(hidden) != draws.digest(w)
    assert draws.set_digest([w, hidden]) != draws.set_digest([hidden, w])


# ---- the reference quantities -----------------------------------------------------------------------------------------

def test_readings_are_the_products_observations_and_the_truth_is_kept_apart():
    w = draws.development("B-mixed", 0)
    assert len(w.readings) == len(w.truth["per_reading"])
    for r, t in zip(w.readings, w.truth["per_reading"]):
        assert set(draws.observation(r)) == set(draws.OBSERVATION_FIELDS) and r["root"] == t["root"]
        assert r["channel"] in ("camera", "word", "reference") and r["epoch"] == w.surface["epoch"]
    order = [(r["at"], r["id"]) for r in w.readings]
    assert order == sorted(order)
    cycles = [r["cycle"] for r in w.readings]
    assert all(w.surface["start"] + (c - 1) * draws.DAY <= r["at"] < w.surface["start"] + c * draws.DAY
               for c, r in zip(cycles, w.readings))
    hidden_words = {"error", "regime", "hazard", "theta", "relation", "birth", "rate"}
    assert not hidden_words & set(json.dumps(w.surface).replace('"', " ").split())


def test_theta_is_the_probability_the_corrected_reading_is_one():
    z = []
    for family in draws.FAMILIES:
        hits = expected = var = 0.0
        for i in range(6):
            w = draws.development(family, i)
            for r, t in zip(w.readings, w.truth["per_reading"]):
                hits += r["bit"] ^ r["action"]
                expected += t["theta"]
                var += t["theta"] * (1 - t["theta"])
        z.append(abs(hits - expected) / math.sqrt(var))
    assert max(z) < 4.5


def test_theta_follows_the_products_model_on_plain_readings():
    w = draws.development("B-mixed", 0)
    w_bit = w.truth["instance"]["mechanism"]
    scopes = {s["root"]: s for s in w.truth["scopes"]}
    for r, t in zip(w.readings, w.truth["per_reading"]):
        s = scopes[r["root"]]
        if t["state"] or s["drift_end"] is not None:
            continue
        relation = w_bit ^ (s["polarity"] if s["channel"] == "reference" else s["bit"])
        if s["regime"] == "stable" or s["channel"] == "reference":
            assert t["signal"] == relation
        assert t["theta"] == pytest.approx(1 - s["error"] if t["signal"] == 1 else s["error"], abs=1e-11)
        assert t["error"] == s["error"]


def test_change_points_flip_the_relation_and_the_relations_are_recorded_per_cycle():
    for family in ("B-abrupt", "B-recurring", "B-gradual"):
        for i in range(4):
            w = draws.development(family, i)
            for root, rel in w.truth["relations"].items():
                assert len(rel) == w.horizon
            points = draws.change_points(w)
            assert all(c["kind"] == family[2:] for c in points)
            for c in points:
                if family != "B-gradual":
                    assert w.truth["relations"][c["root"]][c["cycle"] - 1] in (0, 1)
            ordinals = [(c["root"], c["reading"]) for c in points]
            abrupt = [c for c in points if c["kind"] != "gradual" and ordinals.count((c["root"], c["reading"])) == 1]
            for c in abrupt:                # the first reading after a change is drawn from the new relation
                readings = [t for r, t in zip(w.readings, w.truth["per_reading"]) if r["root"] == c["root"]]
                if c["reading"] < len(readings):
                    assert readings[c["reading"]]["signal"] == c["relation"]
    assert any(draws.change_points(draws.development("B-abrupt", i)) for i in range(4))


def test_bursts_ramps_and_misspecified_families_are_planted():
    burst = draws.development("B-burst", 0)
    states = {t["state"] for t in burst.truth["per_reading"]}
    assert {"burst-noise", "burst-inverted"} & states and burst.truth["bursts"]
    assert all(2 <= b["length"] <= 8 for b in burst.truth["bursts"])
    assert all(t["theta"] == 0.5 for t in burst.truth["per_reading"] if t["state"] == "burst-noise")
    ramps = [c for i in range(6) for c in draws.change_points(draws.development("B-gradual", i))]
    assert ramps and all(draws.RAMP_CYCLES[0] <= c["duration"] <= draws.RAMP_CYCLES[1] for c in ramps)
    old = [c for i in range(10) for c in draws.change_points(draws.development("B-readhazard", i), ("gradual",))]
    assert old and all(10 <= c["length"] <= 200 for c in old)
    asym = draws.development("B-asymmetric", 0)
    scope = next(s for s in asym.truth["scopes"] if s["asymmetry"])
    e0, e1 = draws._split(scope["error"], scope["asymmetry"]["ratio"], scope["asymmetry"]["higher"])
    assert max(e0, e1) / min(e0, e1) == pytest.approx(scope["asymmetry"]["ratio"], rel=1e-9)
    assert (e0 + e1) / 2 == pytest.approx(scope["error"], rel=1e-9)
    action = draws.development("B-action", 0)
    rates = {}
    for r, t in zip(action.readings, action.truth["per_reading"]):
        if r["channel"] != "reference" and not t["state"]:
            rates.setdefault((r["root"], r["action"]), set()).add(t["error"])
    assert any(len(v) == 1 for v in rates.values())
    roots = {root for root, _ in rates}
    assert any(rates.get((root, 0)) != rates.get((root, 1)) for root in roots)


def test_informative_sampling_reads_more_after_a_disagreeing_reading():
    boosted = plain = 0
    boosted_cycles = plain_cycles = 0
    for i in range(10):
        w = draws.development("B-informative", i)
        scopes = {s["root"]: s for s in w.truth["scopes"] if s["sampling_boost"]}
        per = {}
        for r, t in zip(w.readings, w.truth["per_reading"]):
            if r["root"] in scopes:
                d = per.setdefault((r["root"], r["cycle"]), [0, False])
                d[0] += 1
                d[1] = d[1] or (r["bit"] ^ r["action"]) != t["value"]
        for (root, cycle), (n, disagreed) in per.items():
            nxt = per.get((root, cycle + 1), [0, False])[0] / scopes[root]["rate"]
            if disagreed:
                boosted, boosted_cycles = boosted + nxt, boosted_cycles + 1
            else:
                plain, plain_cycles = plain + nxt, plain_cycles + 1
    assert boosted / boosted_cycles > 1.5 * plain / plain_cycles


def test_the_oracle_inputs_and_the_scored_readings():
    w = draws.development("B-sparse", 1)
    assert w.truth["variant"] == "beside-established"
    flags = draws.scored(w)
    roles = {s["root"]: s["role"] for s in w.truth["scopes"]}
    for r, f in zip(w.readings, flags):
        assert f == (roles[r["root"]] == "late-sparse")
    assert len(draws.oracle_errors(w)) == len(draws.true_probabilities(w)) == len(w.readings)
    tasks = draws.task_by_time(w)
    assert set(tasks["tasks"]) == {root for root, role in roles.items() if role == "late-sparse"}
    assert set(tasks["late_born"]) == set(tasks["tasks"])
    for root in tasks["tasks"]:
        assert len(tasks["relation"][root]) == len(tasks["readings"][root]) == 100
        assert sum(tasks["readings"][root][:tasks["birth"][root] - 1]) == 0


def test_the_simulated_owner_is_keyed_and_inside_its_ranges():
    w = draws.development("B-mixed", 0)
    o = w.truth["instance"]["owner"]
    assert draws.owner_answer(w, "ask:root-x", 7) == draws.owner_answer(w, "ask:root-x", 7)
    answers = [draws.owner_answer(w, f"q{i}", 3) for i in range(400)]
    assert all(o["answer_delay"][0] <= a["delay"] <= o["answer_delay"][1] for a in answers)
    assert abs(np.mean([a["answers"] for a in answers]) - o["answers"]) < 0.1
    decisions = [draws.owner_decision(w, "root", n) for n in range(400)]
    assert abs(np.mean([not d["approves"] for d in decisions]) - o["refuses"]) < 0.06
    assert all(o["decision_delay"][0] <= d["delay"] <= o["decision_delay"][1] for d in decisions)
    assert draws.owner_answer(draws.development("B-mixed", 1), "q0", 3) is not None


# ---- the controls' world side ------------------------------------------------------------------------------------------

def test_b_correct_is_the_shipped_model_exactly():
    for i in range(5):
        w = draws.development("B-correct", i)
        assert w.truth["instance"]["sigma"] == 0.0 and w.truth["instance"]["offset"] == 0.0
        for s in w.truth["scopes"]:
            assert s["error"] == 0.10 and s["drift_end"] is None
            assert s["regime"] == ("reference" if s["channel"] == "reference" else "stable")
            assert s["channel"] != "reference" or s["flip"] == 0.15
        assert not w.truth["change_points"] and all(not t["state"] for t in w.truth["per_reading"])


def test_the_planted_gain_has_the_size_it_was_set_to():
    w = draws.development("B-mixed", 0)
    theta = draws.true_probabilities(w)
    q = [0.9 if t > 0.5 else 0.1 for t in theta]                 # a shipped-like prediction
    assert controls.planted(w, q, 0.0) == q                     # the no-op: exactly C1
    for gain in (0.005, 0.010):
        f = controls.planted_factor(q, theta, gain)
        assert 0 < f <= 1 and controls.expected_gain(q, theta, f) == pytest.approx(gain, abs=1e-12)
    with pytest.raises(ValueError):
        controls.planted_factor(q, theta, 10.0)
    assert controls.excess(0.3, 0.3) == 0.0 and controls.excess(0.2, 0.5) > 0


def test_the_no_op_world_side_is_identity_and_the_control_material_is_drawn():
    a, b = draws.development("B-mixed", 2), draws.development("B-mixed", 2)
    assert draws.evidence_digest(a) == draws.evidence_digest(b)
    perm = controls.wrong_scope(a)
    profiled = {s["root"] for s in a.truth["scopes"] if s["channel"] != "reference"}
    assert set(perm) == set(perm.values()) == profiled and all(k != v for k, v in perm.items())
    canaries = {controls.canary(draws.development("B-mixed", i, horizon=1)) for i in range(20)}
    assert len(canaries) == 20 and all(len(c) == 32 for c in canaries)
    assert not any(controls.canary(a) in json.dumps(r) for r in a.readings)


# ---- the command ------------------------------------------------------------------------------------------------------

def test_the_command_prints_a_summary_and_a_digest():
    out = io.StringIO()
    with redirect_stdout(out):
        assert command.main(["--family", "B-correct", "--instances", "3", "--horizon", "30"]) == 0
    text = out.getvalue()
    assert "B-correct: 3 instances of public:development" in text and "readings per scored scope at  30" in text
    assert f"digest {draws.digest(draws.draw(DEV, 'B-correct', 0, horizon=30))}" in text


# ---- ruling 1: changes happen in time ---------------------------------------------------------------------------

K = draws.READINGS_PER_CYCLE
H_CENTRE = 1 / math.sqrt(6000)               # the log-midpoint of the registered per-reading range [1/400, 1/15]


def _centre_ranges(hazard: float) -> dict:
    """Every range at the centre of its meta-range (degenerate sub-ranges), the hazard as given."""
    third = 0.35 / 3
    return {"noise_lower": 0.025, "noise_upper": 0.35, "noise_log_weight": 0.5, "sigma_max": 1.0,
            "offset_probability": 0.25, "offset_max": 0.4, "sparse_rate_lower": 0.04, "sparse_rate_upper": 0.5,
            "mixed_rate_upper": 8.0, "present_share": 0.65, "drift_share": 0.25,
            "regime_weights": {"stable": 0.65, "abrupt": third, "gradual": third, "recurring": 0.35 - 2 * third},
            "hazard": [hazard, hazard], "burst_rate": [0.026, 0.026], "asymmetry_ratio": [2.75, 2.75],
            "action_ratio": [2.75, 2.75], "lag_correlation": [0.45, 0.45], "sampling_boost": [4.0, 4.0],
            "owner_answers": [0.65, 0.65], "owner_truthful": [0.925, 0.925], "owner_refuses": [0.1, 0.1],
            "owner_answer_delay": [1, 2], "owner_decision_delay": [1, 2]}


def _frozen_old_change_points(rng: np.random.Generator, instances: int) -> np.ndarray:
    """A FROZEN copy of the generator's original change process (before the ruling): a hazard per READING, a paired
    second change 2..16 readings later, ramps of 10..200 readings blocking new onsets; scope counts, births, rates,
    dormancy and regimes as registered, every range at its centre. Returns change points per instance."""
    third = 0.35 / 3
    out = []
    for _ in range(instances):
        count = 0
        for _ in range(int(rng.integers(2, 7)) + int(rng.integers(1, 5))):
            birth = 1 if rng.random() < 0.65 else int(rng.integers(2, 101))
            rate = math.exp(math.log(0.04) + (math.log(8.0) - math.log(0.04)) * rng.random())
            dormant = (int(rng.integers(birth, 101)), int(rng.integers(5, 26))) if rng.random() < 0.3 else None
            u = rng.random()
            regime = ("stable" if u < 0.65 else "abrupt" if u < 0.65 + third else "gradual" if u < 0.65 + 2 * third
                      else "recurring")
            if regime == "stable":
                continue
            paired = regime == "abrupt" and rng.random() < 0.5
            pending = ramp = None
            done = 0
            for cycle in range(birth, 101):
                if dormant and dormant[0] <= cycle < dormant[0] + dormant[1]:
                    continue
                for _ in range(rng.poisson(rate)):
                    if regime == "gradual":
                        if ramp is None and rng.random() < H_CENTRE:
                            count, ramp, done = count + 1, int(rng.integers(10, 201)), 0
                        if ramp is not None:
                            done += 1
                            if done >= ramp:
                                ramp = None
                    elif pending is not None:
                        pending -= 1
                        if pending == 0:
                            pending, count = None, count + 1
                    elif rng.random() < H_CENTRE:
                        count += 1
                        if paired:
                            pending = int(rng.integers(2, 17))
        out.append(count)
    return np.asarray(out, dtype=float)


def test_the_anchor_arithmetic_is_the_documented_one():
    centre = draws.exposure(0.65, 0.04, 8.0)
    assert centre["alive"] == pytest.approx(82.5) and centre["awake"] == pytest.approx(78.6526, abs=1e-4)
    assert centre["rate"] == pytest.approx(1.5024, abs=1e-4) and centre["readings"] == pytest.approx(118.165, abs=1e-3)
    assert K == pytest.approx(1.4323, abs=1e-4)
    assert draws.HAZARD_PER_CYCLE == pytest.approx((K / 400, K / 15))
    assert draws.HAZARD_PER_CYCLE == pytest.approx((0.003581, 0.09549), abs=5e-6)
    assert draws.PAIR_GAP_CYCLES == pytest.approx((1.396, 11.171), abs=1e-3)
    assert draws.RAMP_CYCLES == pytest.approx((6.982, 139.636), abs=1e-3)
    # per changing scope at the centre the two clocks agree; per instance 6.5 x 0.35 x 1.5255 = 3.471 onsets
    before, after = H_CENTRE * centre["readings"], K * H_CENTRE * centre["alive"]
    assert before == pytest.approx(after, rel=1e-9) and 6.5 * 0.35 * before == pytest.approx(3.471, abs=1e-3)
    low, high = draws.exposure(0.5, 0.03, 6.0), draws.exposure(0.8, 0.05, 10.0)
    assert 6.5 * 0.5 / 400 * low["readings"] == pytest.approx(0.653, abs=1e-3)
    assert 6.5 * 0.5 / 400 * K * low["alive"] == pytest.approx(0.873, abs=1e-3)
    assert 6.5 * 0.2 / 15 * high["readings"] == pytest.approx(14.00, abs=1e-2)
    assert 6.5 * 0.2 / 15 * K * high["alive"] == pytest.approx(11.17, abs=1e-2)
    text = (PACKAGE / "draws.py").read_text()
    for figure in ("82.5", "78.65", "1.5024", "1.4323", "[0.003581, 0.09549]", "3.471", "[1.396, 11.17]",
                   "[6.982, 139.6]", "0.653", "0.873", "14.00", "11.17"):
        assert figure in text, figure


def test_the_expected_change_points_per_instance_at_the_centre_are_preserved():
    """Monte Carlo: the generator (per-cycle clock) against the frozen per-reading logic, every range at its centre."""
    ranges = _centre_ranges(K * H_CENTRE)
    new = np.asarray([len(draws.draw(DEV, "B-mixed", i, ranges=ranges).truth["change_points"]) for i in range(400)],
                     dtype=float)
    old = _frozen_old_change_points(np.random.default_rng(20261130), 3000)
    se = math.sqrt(new.var(ddof=1) / len(new) + old.var(ddof=1) / len(old))
    assert abs(new.mean() - old.mean()) < 4 * se, (new.mean(), old.mean(), se)
    assert 2.5 < old.mean() < 5.0


def _rate_slope(worlds) -> float:
    """t statistic of the slope of (change points / alive cycles) on log reading rate, over changing scopes."""
    x, y = [], []
    for w in worlds:
        counts = {}
        for c in w.truth["change_points"]:
            counts[c["root"]] = counts.get(c["root"], 0) + 1
        for s in w.truth["scopes"]:
            if s["regime"] in draws.CHANGING:
                x.append(math.log(s["rate"]))
                y.append(counts.get(s["root"], 0) / (w.horizon - s["birth"] + 1))
    x, y = np.asarray(x), np.asarray(y)
    fit = np.polyfit(x, y, 1)
    resid = y - np.polyval(fit, x)
    return fit[0] / math.sqrt(resid.var(ddof=2) / ((x - x.mean()) ** 2).sum())


def test_the_change_count_does_not_follow_the_reading_rate_except_in_b_readhazard():
    assert abs(_rate_slope([draws.development("B-abrupt", i) for i in range(120)])) < 4
    assert abs(_rate_slope([draws.development("B-recurring", i) for i in range(60)])) < 4
    assert _rate_slope([draws.development("B-readhazard", i) for i in range(150)]) > 6


def test_one_clock_pairs_and_ramps_are_in_cycles_and_a_slow_scope_finishes_its_ramp():
    gaps = []
    for i in range(40):
        w = draws.development("B-abrupt", i)
        for s in w.truth["scopes"]:
            if not s["paired"]:
                continue
            times = [c["at"] for c in w.truth["change_points"] if c["root"] == s["root"]]
            gaps += [(b - a) / draws.DAY for a, b in zip(times[::2], times[1::2])]
    assert gaps and all(draws.PAIR_GAP_CYCLES[0] - 1e-6 <= g <= draws.PAIR_GAP_CYCLES[1] + 1e-6 for g in gaps)
    finished = 0
    for i in range(60):
        w = draws.development("B-gradual", i)
        scopes = {s["root"]: s for s in w.truth["scopes"]}
        for c in draws.change_points(w):
            s, end = scopes[c["root"]], c["at"] + c["duration"] * draws.DAY
            later = [d["at"] for d in w.truth["change_points"] if d["root"] == c["root"] and d["at"] > c["at"]]
            stop = min(later + [w.surface["start"] + w.horizon * draws.DAY])
            for r, t in zip(w.readings, w.truth["per_reading"]):
                if r["root"] == c["root"] and c["at"] <= r["at"] < min(end, stop) and not t["state"].startswith("b"):
                    assert t["state"] == "ramp" and 0 <= t["signal"] <= 1
                if r["root"] == c["root"] and end <= r["at"] < stop:
                    assert t["signal"] == c["relation"]
            done = int((end - w.surface["start"]) // draws.DAY) + 1     # the cycle the ramp ends in
            if s["rate"] < 0.2 and end < stop and done < w.horizon:
                assert w.truth["relations"][c["root"]][done - 1] == c["relation"]
                finished += 1
    assert finished > 0                         # a slow scope finishes a ramp in time (in readings it never could)


def test_nothing_changes_before_birth_and_setups_change_while_dormant():
    unread = 0
    for family in ("B-abrupt", "B-recurring"):
        for i in range(60):
            w = draws.development(family, i)
            scopes = {s["root"]: s for s in w.truth["scopes"]}
            by_root = {}
            for r, t in zip(w.readings, w.truth["per_reading"]):
                by_root.setdefault(r["root"], []).append((r, t))
            for r, _ in zip(w.readings, w.truth["per_reading"]):
                assert not draws._dormant(scopes[r["root"]], r["cycle"]) and r["cycle"] >= scopes[r["root"]]["birth"]
            ordinals = [(c["root"], c["reading"]) for c in w.truth["change_points"]]
            for c in w.truth["change_points"]:
                s = scopes[c["root"]]
                assert c["cycle"] >= s["birth"]
                if draws._dormant(s, c["cycle"]) and ordinals.count((c["root"], c["reading"])) == 1:
                    rows = by_root.get(c["root"], [])
                    if c["reading"] < len(rows):     # the first reading after an unread change: the new relation
                        assert rows[c["reading"]][1]["signal"] == c["relation"]
                        unread += 1
    assert unread > 0


# ---- ruling 2: ranges per instance, stratified ------------------------------------------------------------------

def _coverage(domain: Domain, family: str, n: int) -> dict:
    out = {}
    for i in range(n):
        for name, pos in draws.draw_ranges(domain, family, i)[1].items():
            for j, u in enumerate(pos if isinstance(pos, list) else [pos]):
                out.setdefault((name, j), []).append(u)
    return {k: np.bincount((np.asarray(v) * 10).astype(int), minlength=10) for k, v in out.items()}


def test_each_instance_draws_its_own_ranges_and_a_set_covers_every_meta_range_evenly(tmp_path):
    digest, _ = _ledger(tmp_path)
    for domain in (DEV, _rehearsal(7), Domain.sealed(digest, repo=tmp_path)):
        for family in ("B-mixed", "B-readhazard"):
            for key, tenths in _coverage(domain, family, 40).items():
                assert len(tenths) == 10 and all(2 <= c <= 6 for c in tenths), (domain, family, key, tenths)
                assert all(c == 4 for c in tenths)          # complete blocks of 10: exactly n/10 per tenth
    sigmas = {draws.draw_ranges(DEV, "B-mixed", i)[0]["sigma_max"] for i in range(40)}
    assert len(sigmas) == 40
    assert draws.draw_ranges(DEV, "B-mixed", 3) == draws.draw_ranges(Domain.public("development"), "B-mixed", 3)
    assert draws.draw_ranges(DEV, "B-mixed", 3) != draws.draw_ranges(Domain.public("selection"), "B-mixed", 3)
    assert draws.draw_ranges(DEV, "B-mixed", 3) != draws.draw_ranges(DEV, "B-burst", 3)
    w = draws.development("B-mixed", 3)
    assert w.truth["ranges"] == draws.draw_ranges(DEV, "B-mixed", 3)[0]
    assert w.truth["positions"] == draws.draw_ranges(DEV, "B-mixed", 3)[1]


def test_the_hyper_distribution_is_uniform_in_the_registered_scale():
    lo, hi = draws.META_RANGES["hazard"]
    for i in range(30):
        r, pos = draws.draw_ranges(DEV, "B-mixed", i)
        expect = sorted(math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * u) for u in pos["hazard"])
        assert r["hazard"] == pytest.approx(expect, rel=1e-10)
        a, b = draws.META_RANGES["sigma_max"]
        assert r["sigma_max"] == pytest.approx(a + (b - a) * pos["sigma_max"], rel=1e-10)
        assert r["regime_weights"]["stable"] == pytest.approx(0.5 + 0.3 * pos["stable_share"], rel=1e-10)


def test_b_readhazard_is_a_small_family_with_the_old_clock():
    assert "B-readhazard" in draws.SMALL_FAMILIES and len(draws.SMALL_FAMILIES) == 9
    assert draws.look_sizes(40, 40)["B-readhazard"] == 10 and draws.PUBLIC_SIZES["development"]["B-readhazard"] == 5
    w = draws.development("B-readhazard", 0)
    assert "hazard_per_reading" in w.truth["ranges"] and "hazard" not in w.truth["ranges"]
    assert {s["clock"] for s in w.truth["scopes"]} == {"reading"}
    assert all(s["clock"] == "cycle" for f in draws.FAMILIES[:-1] for s in draws.development(f, 0).truth["scopes"])
