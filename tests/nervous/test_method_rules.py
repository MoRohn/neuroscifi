"""nervous/methods.py: in which order components, covers, starting places and forms of names are taken (CONTINUAL, spec
11.1), and that compose.compose takes another cover under another rule."""
import pytest

import composekit as kit
from neuroscifi.nervous import compose, methods, record
from nervous_typedkit import make, move


def row(name, lower, at, passed=0, failed=0):
    return {"id": name, "lower": lower, "created_at": at, "live_passed": passed, "live_failed": failed}


ROWS = [row("a", 0.8, 1, 1, 8), row("b", 0.9, 2, 5), row("c", None, 0), row("d", 0.9, 1, 3, 2), row("e", 0.8, 1)]


@pytest.mark.parametrize("rule, first", [("goal_order", "dbaec"), ("fewest_components", "dbaec"), ("most_used", "adbec")])
def test_the_order_of_the_components(rule, first):
    """most_used: nine uses, then five each (the surer or older first), then the unused by how sure they are."""
    assert "".join(r["id"] for r in methods.cover(ROWS, rule)) == first


def test_the_order_of_the_covers():
    found = ["abc", "de", "fgh", "ij"]
    assert list(methods.covers(iter(found), "goal_order")) == list(methods.covers(iter(found), "most_used")) == found
    assert list(methods.covers(iter(found), "fewest_components")) == ["de", "ij", "abc", "fgh"]


def test_the_places_and_the_names_a_trial_takes():
    every, corrected = ("w", "x", "y", "z"), (False, True, False)
    assert methods.bases("abc", corrected) == methods.bases("abc", corrected, "edge_first") == ["a", "b", "c"]
    assert methods.bases("abc", corrected, "failed_first") == ["b", "a", "c"]
    for rule in ("seeded", "failed_first"):
        assert methods.forms(every, ("y", "x", "not one"), rule) == ["x", "y"] and methods.forms(every, (), rule) == []
    assert methods.forms(every, ("y",), "edge_first") == ["y", "w", "x", "z"]


# ---- on the skills of a taught individual ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    taught = kit.Asked(learned, tmp_path)
    yield taught
    taught.db.close()


def into(name):
    """A new folder and a file moved into it, asked for as one thing."""
    return f"Create a folder named {name} and move {name}.txt to {name}/{name}.txt", {f"{name}.txt": "x\n", **kit.KEEP}, \
        [kit.there(name), *kit.renamed(f"{name}.txt", f"{name}/{name}.txt")], \
        [make(name), move(f"{name}.txt", f"{name}/{name}.txt")]


def test_the_fewest_components_are_two_where_the_goals_order_takes_three(me):
    known = {r["id"] for r in record.skills(me.db, state="active")}
    for name in ("trip", "work", "home"):
        done = me.ask(*into(name))
        assert (done.outcome, done.fired) == ("verified", False), done.events
    me.sleep("cycle-into")
    (both,) = {r["id"] for r in record.skills(me.db, state="active")} - known
    me.sql("UPDATE nervous_skills SET lower=0.99 WHERE id!=?", both)
    goal = [kit.there("trips"), *kit.renamed("a.txt", "trips/a.txt"), kit.there("other")]
    env_class = record.skill(me.db, both)["env_class"]
    parts = {rule: [pin["skill"] for pin in compose.compose(me.db, goal, "files", env_class, rule=rule)["uses"]]
             for rule in methods.COVER}
    three = [me.named["folder"], me.named["folder"], me.named["rename"]]
    assert sorted(parts["goal_order"]) == sorted(parts["most_used"]) == sorted(three)
    assert sorted(parts["fewest_components"]) == sorted([both, me.named["folder"]])
