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
    assert tuple(a) == arms.ARM_NAMES == ("learning_off", "examples_only", "routing_only", "skills_validated", "full",
                                          "full_owner_yes")                  # N22: full_owner_yes added
    yes = a["full_owner_yes"]
    assert (yes.promotion, yes.owner_promotes, yes.policy, yes.examples, yes.consolidate) == \
        ("owner", True, a["full"].policy, True, True)
    assert [n for n, arm in a.items() if arm.owner_promotes] == ["full_owner_yes"]
    assert all(arm.describe()["promotion_means"] for arm in a.values())
    assert "nobody promotes" in a["full"].promotion_means() and "acting as the owner" in yes.promotion_means()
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


def test_owner_promote_adopts_each_eligible_skill_through_the_owners_command(individual, monkeypatch):
    """N22: the full_owner_yes arm's step after a pass runs `nsf nervous promote ID` for each eligible skill (and only
    those), as the owner would; nothing is promoted on an individual without one."""
    db = store.open_existing(individual)
    try:
        assert arms.owner_promote(db, individual) == []
    finally:
        db.close()

    class Listed:                       # an individual whose skill table lists two eligible skills
        def __init__(self):
            self.asked = []

        def commit(self):
            pass

        def execute(self, sql, *args):
            self.asked.append(sql)
            return [("nk_a",), ("nk_b",)]
    said = []

    def owner(argv, path):
        said.append(argv)
        if argv[-1] == "nk_b":
            raise RuntimeError("refused: not eligible")
        return {}
    monkeypatch.setattr(common, "owner", owner)
    listed = Listed()
    assert arms.owner_promote(listed, individual) == [{"skill": "nk_a", "promoted": True},
                                                      {"skill": "nk_b", "promoted": False,
                                                       "why": "refused: not eligible"}]
    assert said == [["nervous", "promote", "nk_a"], ["nervous", "promote", "nk_b"]]
    assert "state='eligible'" in listed.asked[0]


def test_the_pass_between_blocks_is_the_products_own(individual):
    db = store.open_existing(individual)
    try:
        out = arms.consolidate(db, individual, time.time(), seconds=30)
    finally:
        db.close()
    assert out["ran"] == "consolidate.run_pass"
    assert "induce" in out["record"]["parts"] and "trials" in out["record"]["parts"]
