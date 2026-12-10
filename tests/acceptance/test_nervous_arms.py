"""The evaluator's arms (lane N12): what each one switches, its own scratch individual's settings, the examples
switch, and the pass between blocks through `nervous.consolidate.run_pass`."""
import time

import pytest

from neuroscifi.acceptance.nervous import arms
from neuroscifi.acceptance.nervous.bench import common
from neuroscifi.instance import store
from neuroscifi.nervous import experience


def test_the_five_arms_switch_what_they_say():
    a = arms.arms()
    assert tuple(a) == arms.ARM_NAMES == ("learning_off", "examples_only", "routing_only", "skills_validated", "full")
    off = a["learning_off"]
    assert (off.policy.routing, off.policy.skills, off.policy.learning, off.examples, off.consolidate) == \
        ("fixed", False, False, False, False)
    assert a["examples_only"].examples and not a["examples_only"].policy.skills
    assert a["routing_only"].policy.routing == "learned" and not a["routing_only"].examples
    assert [n for n, arm in a.items() if arm.promotion == "validated"] == ["skills_validated"]
    assert a["full"].promotion == "owner" and a["full"].consolidate and a["full"].policy.skills
    with pytest.raises(ValueError):
        arms.get("no_such_arm")


def test_examples_off_only_for_arms_without_examples():
    saved = experience.examples
    with arms.examples_off(arms.get("learning_off")):
        assert experience.examples("anything") == []
    assert experience.examples is saved
    with arms.examples_off(arms.get("full")):
        assert experience.examples is saved


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    store.create(path, time.time()).close()
    return path


def test_setup_writes_the_arms_settings_through_the_owners_command(individual):
    arms.setup(arms.get("skills_validated"), individual)
    shown = common.owner(["nervous", "config", "show"], individual)
    text = repr(shown)
    assert "validated" in text and "500" in text


def test_the_pass_between_blocks_is_the_products_own(individual):
    db = store.open_existing(individual)
    try:
        out = arms.consolidate(db, individual, time.time(), seconds=30)
    finally:
        db.close()
    assert out["ran"] == "consolidate.run_pass"
    assert "induce" in out["record"]["parts"] and "trials" in out["record"]["parts"]
