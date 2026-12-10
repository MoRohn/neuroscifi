"""nervous/policy.py (NERVOUS SPEC section 17.3): the default is the `full` arm, every arm of the table is a valid
Policy, the stored form is None for the default and canonical JSON otherwise, and bad values are refused."""
import pytest

from neuroscifi.nervous import vocab
from neuroscifi.nervous.policy import DEFAULT, Policy

ARMS = {
    "full": Policy(),
    "learning_off": Policy(learning=False),
    "no_skills": Policy(skills=False),
    "no_routing": Policy(routing="fixed"),
    "no_verify": Policy(verify=False),
    "lowest_level": Policy(levels=("input",)),
}


def test_default_is_the_full_arm():
    assert DEFAULT == Policy(routing="learned", skills=True, verify=True, levels=vocab.LEVELS, learning=True)
    assert DEFAULT.is_default() and DEFAULT.to_json() is None and Policy.from_json(None) == DEFAULT


def test_every_arm_round_trips():
    for name, policy in ARMS.items():
        stored = policy.to_json()
        assert (stored is None) == (name == "full")
        assert Policy.from_json(stored) == policy
    assert ARMS["no_routing"].to_json() == \
        '{"learning":true,"levels":["api","cli","structure","vision","input"],"routing":"fixed","skills":true,' \
        '"verify":true}'


def test_levels_keep_the_hierarchy_order():
    assert Policy(levels=("input", "api")).levels == ("api", "input")
    assert Policy(levels=["structure"]).levels == ("structure",)


@pytest.mark.parametrize("kwargs", [dict(routing="random"), dict(skills=1), dict(verify="yes"), dict(levels=()),
                                    dict(levels=("api", "api")), dict(levels=("telepathy",)), dict(levels="api")])
def test_bad_values_refused(kwargs):
    with pytest.raises(ValueError):
        Policy(**kwargs)


def test_a_stored_policy_names_every_field():
    with pytest.raises(ValueError):
        Policy.from_json('{"routing":"fixed"}')
