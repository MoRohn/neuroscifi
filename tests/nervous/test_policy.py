"""nervous/policy.py (NERVOUS SPEC section 17.3): the default is the `full` arm, every arm of the table is a valid
Policy, the stored form is None for the default and canonical JSON otherwise, and bad values are refused."""
import pytest

from neuroscifi.nervous import vocab
from neuroscifi.nervous.policy import DEFAULT, ORIGINAL, Policy

ARMS = {
    "full": Policy(interface="plan"),
    "learning_off": Policy(learning=False),
    "no_skills": Policy(skills=False),
    "no_routing": Policy(routing="fixed"),
    "no_verify": Policy(verify=False),
    "lowest_level": Policy(levels=("input",)),
}


def test_default_is_the_full_arm():
    # Day 1 package 5: the stored None is the policy every earlier episode ran under (interface `plan`), whatever the
    # default's interface is (owner decision O-2 flips it once its gate passes)
    assert DEFAULT == Policy(routing="learned", skills=True, verify=True, levels=vocab.LEVELS, learning=True,
                             interface="typed")      # O-2: its gate passed (evidence/actions)
    assert DEFAULT.is_default() and Policy.from_json(DEFAULT.to_json()) == DEFAULT
    assert ORIGINAL == Policy(interface="plan") and ORIGINAL.to_json() is None and Policy.from_json(None) == ORIGINAL


def test_the_typed_interface_is_stored_and_read_back():
    typed = Policy(routing="fixed", skills=False, learning=False, interface="typed")
    assert '"interface":"typed"' in typed.to_json() and Policy.from_json(typed.to_json()) == typed
    assert Policy.from_json(Policy(interface="typed").to_json()) == Policy(interface="typed")
    with pytest.raises(ValueError):
        Policy(interface="free")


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
