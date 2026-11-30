"""The registered adaptation surface (ARCHITECTURE 6, 7.9; PREREGISTRATION 6, 7): every constant against the
section that fixes it, the projection and step rules, the variants, and the excluded list. The pin of the whole
registry is tests/mcs/test_registry_pin.py."""
import dataclasses
import inspect
from types import MappingProxyType

import pytest

from neuroscifi.instance import beliefs
from neuroscifi.mcs import contracts, registry
from neuroscifi.mcs.registry import ENVELOPE, PARAMETERS, READING_ERROR, VARIANTS

M1 = READING_ERROR
V = "V1"


# ---- 6.2: the entries ----------------------------------------------------------------------------------------------

def test_reading_error_entry_is_section_6_2():
    p = PARAMETERS[M1]
    assert p.name == "beliefs.reading_error"
    assert p.grid == (0.05, 0.10, 0.15, 0.20, 0.30)
    assert p.grid[p.default] == 0.10 == beliefs.READING_ERROR       # the default index is the shipped constant
    assert p.bounds == (0, 4)                                        # "all five"
    assert p.step == 2
    assert p.status == "experiment"
    assert p.capability == contracts.PLASTICITY_CAPABILITY == "mcs.plasticity.reading_error"   # 12.1
    assert p.scope == "scope"


def test_display_entries_are_section_6_2():
    expected = {"learner.learning_rate": ((0.14, 0.28, 0.42), 1), "learner.window": ((16, 32, 64), 1),
                "learner.ridge": ((0.1, 0.3, 1.0), 1), "learner.k": ((2, 3, 4), 1),
                "recheck.order": (("staleness", "rotation"), 0)}
    assert set(PARAMETERS) == {M1} | set(expected)
    for name, (grid, default) in expected.items():
        p = PARAMETERS[name]
        assert (p.grid, p.default, p.bounds, p.step, p.status, p.capability) == \
            (grid, default, (0, len(grid) - 1), 1, "display", None), name
    assert PARAMETERS["recheck.order"].scope == "individual"
    assert {PARAMETERS[n].scope for n in expected if n.startswith("learner.")} == {"graph_context"}


def test_change_sensitivity_is_not_registered_until_m2():
    assert "beliefs.change_sensitivity" not in PARAMETERS
    with pytest.raises(ValueError, match="not a registered parameter"):
        registry.project("beliefs.change_sensitivity", 0)


def test_every_grid_is_ordered_and_every_status_known():
    for p in PARAMETERS.values():
        assert p.status in registry.STATUSES
        assert 0 <= p.bounds[0] <= p.default <= p.bounds[1] < len(p.grid)
        assert len(set(p.grid)) == len(p.grid)
        if all(isinstance(v, (int, float)) for v in p.grid):
            assert list(p.grid) == sorted(p.grid), p.name


# ---- 7.9: the envelope ---------------------------------------------------------------------------------------------

def test_envelope_is_section_7_9():
    assert dataclasses.asdict(ENVELOPE) == {
        "prior_in_force": 0.5,       # 7.3
        "pool_strength": 16,         # m0, 7.4
        "open_odds": 4,              # 7.5
        "close_odds": 1,             # 7.5
        "forward_odds": 5,           # 7.6
        "step": 2,                   # 6.4
        "dwell": 8,
        "cooldown": 32,
        "regret_exclusions": 2,      # 7.10 rule 4
        "revisions": 3, "revision_window": 64,
        "awaiting": 2, "shown": 6, "shown_days": 30,
        "regret_odds": 8,
        "reversals": 1, "reversal_window": 128,
        "retained": 64,
        "expiry_days": 30,
        "band": 1e-9,                # the lead's ruling on values within rounding of a threshold
    }
    assert registry.BAND == ENVELOPE.band
    assert ENVELOPE.step == PARAMETERS[M1].step


def test_envelope_agrees_with_preregistration_7():
    # PREREGISTRATION 7, "Envelope constants" and S1, PROP
    assert (ENVELOPE.open_odds, ENVELOPE.forward_odds, ENVELOPE.regret_odds) == (4, 5, 8)
    assert (ENVELOPE.dwell, ENVELOPE.cooldown, ENVELOPE.retained) == (8, 32, 64)
    assert (ENVELOPE.revisions, ENVELOPE.revision_window) == (3, 64)
    assert (ENVELOPE.reversals, ENVELOPE.reversal_window) == (1, 128)
    assert (ENVELOPE.awaiting, ENVELOPE.shown, ENVELOPE.shown_days, ENVELOPE.expiry_days) == (2, 6, 30, 30)


def test_registry_cannot_be_changed_in_place():
    with pytest.raises(dataclasses.FrozenInstanceError):
        ENVELOPE.open_odds = 3
    with pytest.raises(dataclasses.FrozenInstanceError):
        PARAMETERS[M1].step = 4
    with pytest.raises(TypeError):
        PARAMETERS["x"] = PARAMETERS[M1]
    with pytest.raises(TypeError):
        VARIANTS["V7"] = VARIANTS["V1"]
    assert isinstance(PARAMETERS, MappingProxyType) and isinstance(VARIANTS, MappingProxyType)
    assert isinstance(registry.EXCLUDED, tuple)


# ---- PREREGISTRATION 6: the six variants ---------------------------------------------------------------------------

def test_the_six_variants():
    table = {name: (v.pool_strength, v.step, v.pool, v.weighting) for name, v in VARIANTS.items()}
    assert table == {"V1": (16, 2, "all", "readings"), "V2": (8, 2, "all", "readings"),
                     "V3": (32, 2, "all", "readings"), "V4": (16, 1, "all", "readings"),
                     "V5": (16, 2, "kind", "readings"), "V6": (16, 2, "all", "equal")}
    assert registry.DEFAULT_VARIANT == "V1"
    reference = VARIANTS["V1"]
    assert (reference.pool_strength, reference.step) == (ENVELOPE.pool_strength, ENVELOPE.step)
    for name, v in VARIANTS.items():           # "V2 to V6 differ from V1 only in the item named"
        differing = [f for f in ("pool_strength", "step", "pool", "weighting") if getattr(v, f) != getattr(reference, f)]
        assert len(differing) == (0 if name == "V1" else 1), name
        assert v.pool in registry.POOLS and v.weighting in registry.WEIGHTINGS


@pytest.mark.parametrize("bad", ["V7", "v1", "", None, 1, ("V1",)])
def test_an_unknown_variant_is_refused(bad):
    with pytest.raises(ValueError, match="not a registered variant"):
        registry.variant(bad)


# ---- 6.3: excluded ---------------------------------------------------------------------------------------------------

def test_excluded_is_section_6_3():
    reasons = [e.reason for e in registry.EXCLUDED]
    assert reasons[:6] == ["the evaluator", "the envelope: a learner that could move them could remove its own limits",
                           "evidence admission", "the owner's attention and authority",
                           "budget and authority boundaries", "privacy, regulation, quarantine"]
    assert reasons[-1] == "prohibited" and len(reasons) == 10
    named = {item for e in registry.EXCLUDED for item in e.items}
    for item in ("registry.ENVELOPE", "strategies.MIN_EFFECT", "REFERENCE_FLIP", "REFERENCE_ERROR",
                 "IDENTIFIABLE_MARGIN", "CHANGE_THRESHOLD", "CHANGE_WINDOW", "MIN_AFTER_CHANGE", "the registry",
                 "model weights", "source code", "executive_rule", "quiet"):
        assert item in named, item
    assert not named & set(PARAMETERS)          # nothing registered is also excluded


# ---- 6.4: projection and the step ----------------------------------------------------------------------------------

def test_project_clamps_to_the_bounds():
    assert [registry.project(M1, i) for i in range(-3, 9)] == [0, 0, 0, 0, 1, 2, 3, 4, 4, 4, 4, 4]
    assert registry.project("recheck.order", 5) == 1
    assert registry.project(M1, 10**30) == 4 and registry.project(M1, -10**30) == 0


def test_the_update_rule_never_leaves_the_bounds_or_exceeds_the_step():
    for name, p in PARAMETERS.items():
        low, high = p.bounds
        for current in range(len(p.grid)):
            for delta in range(-10, 11):
                new = registry.project(name, current + max(-p.step, min(p.step, delta)))
                assert low <= new <= high
                assert abs(new - current) <= p.step
                if new != current:
                    assert registry.step_allowed(name, current, new, variant_name=V)


def test_step_allowed_exhaustively():
    for name, p in PARAMETERS.items():
        size = len(p.grid)
        for old in range(size):
            for new in range(size):
                expected = new != old and abs(new - old) <= p.step
                assert registry.step_allowed(name, old, new, variant_name=V) is expected, (name, old, new)


def test_step_allowed_follows_the_variant_for_m1_only():
    assert registry.step_allowed(M1, 1, 3, variant_name=V)
    assert not registry.step_allowed(M1, 1, 3, variant_name="V4")
    assert registry.step_allowed(M1, 1, 2, variant_name="V4")
    assert registry.step_of(M1, variant_name="V4") == 1
    assert registry.step_of("learner.k", variant_name="V4") == 1 == registry.step_of("learner.k", variant_name=V)
    for name in VARIANTS:
        assert registry.step_of(M1, variant_name=name) == VARIANTS[name].step


@pytest.mark.parametrize("bad", [True, False, 1.0, 1.5, float("nan"), "1", None, -1, 5, 10**12])
def test_step_allowed_refuses_what_is_not_a_grid_index(bad):
    with pytest.raises(ValueError, match="must be"):
        registry.step_allowed(M1, bad, 1, variant_name=V)
    with pytest.raises(ValueError, match="must be"):
        registry.step_allowed(M1, 1, bad, variant_name=V)


@pytest.mark.parametrize("bad", [True, 1.0, 2.5, float("nan"), float("inf"), "2", None])
def test_project_refuses_what_is_not_a_whole_number(bad):
    with pytest.raises(ValueError, match="whole number"):
        registry.project(M1, bad)


@pytest.mark.parametrize("bad", ["beliefs.READING_ERROR", "", None, 3, "registry.ENVELOPE"])
def test_an_unregistered_name_is_refused(bad):
    for call in (lambda: registry.project(bad, 1), lambda: registry.step_allowed(bad, 1, 2, variant_name=V),
                 lambda: registry.step_of(bad, variant_name=V)):
        with pytest.raises(ValueError, match="not a registered parameter"):
            call()


def test_content_is_plain_json():
    content = registry.content()
    assert set(content) == {"parameters", "envelope", "variants", "default_variant", "excluded"}
    assert [p["name"] for p in content["parameters"]] == list(PARAMETERS)
    assert len(registry.digest()) == 64


def test_bounds_narrower_than_the_grid_are_kept(monkeypatch):
    """Every registered entry's bounds are its whole grid today; a narrower bound must still be enforced by
    project and step_allowed (6.4), not only by the grid."""
    narrow = dataclasses.replace(PARAMETERS[M1], bounds=(1, 3))
    monkeypatch.setattr(registry, "PARAMETERS", MappingProxyType({**PARAMETERS, M1: narrow}))
    assert [registry.project(M1, i) for i in range(5)] == [1, 1, 2, 3, 3]
    assert not registry.step_allowed(M1, 2, 4, variant_name=V)           # inside the grid, outside the bounds
    assert not registry.step_allowed(M1, 2, 0, variant_name=V)
    assert not registry.step_allowed(M1, 1, 0, variant_name=V)
    assert registry.step_allowed(M1, 1, 3, variant_name=V) and registry.step_allowed(M1, 3, 2, variant_name=V)


def test_no_function_defaults_the_variant():
    for function in (registry.step_of, registry.step_allowed):
        assert inspect.signature(function).parameters["variant_name"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        registry.step_allowed(M1, 1, 2)
