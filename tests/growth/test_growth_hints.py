"""What a hint from outside may change: which variants of a sandbox trial come first. Never how many, never the floor,
never what counts as evidence."""
import pytest

import chainkit as ck
import lookkit as lk
from neuroscifi.growth import discovery
from neuroscifi.growth import store as growth
from neuroscifi.nervous import learn, skills, trials, vocab
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from test_typed_derived import CHAINS

FLAVOURS = ("space_in_name", "unicode_name", "leading_dot", "long_name")


@pytest.fixture
def web():
    w = FixtureWeb().start()
    yield w
    w.stop()


@pytest.fixture
def world(tmp_path, monkeypatch):
    assert hasattr(trials, "FLAVOURS"), "a trial takes no flavour"
    w = lk.world(tmp_path, monkeypatch)
    yield w
    w.db.close()


def proposed(world, flavours):
    world.three()
    intent, env = next((e["intent_class"], e["env_class"]) for e in [world.rename(3).episode])
    made = skills.induce(world.db, intent, env, world.clock())
    return made["skill"], trials.evaluate(world.db, made["skill"], world.clock(), db_path=world.path, flavours=flavours)


def sandbox(world):
    return [t for t in world.trials("sandbox")]


@pytest.mark.parametrize("flavour", FLAVOURS)
def test_a_sound_skill_passes_each_flavour_in_as_many_trials_as_without(world, flavour):
    _skill, out = proposed(world, (flavour,))
    ran = sandbox(world)
    first = [t["detail"]["variant"] for t in ran if "flavour" in t["detail"]]
    assert out["state"] == "eligible" and all(t["passed"] for t in ran)
    assert len(first) == 1 and trials.FLAVOURS[next(t["detail"]["flavour"] for t in ran if "flavour" in t["detail"])] \
        == flavour
    assert len(world.trials()) - len(world.trials("regression")) == out["evidence"]["needed"] == 16
    assert [t["detail"]["variant"] for t in ran] == list(range(len(ran)))


KINDS = {"make_dir": [ck.typed.folder(name) for name in ck.typed.FOLDERS]} | {k: CHAINS[k][0] for k in
                                                                              vocab.DERIVED_CONTENT}


@pytest.mark.parametrize("effect", KINDS)
def test_every_kind_of_sound_skill_passes_every_flavour(world, effect):
    done = [world.ask(*lesson).episode for lesson in KINDS[effect]]
    assert learn.effect(world.db, [e["id"] for e in done]) == effect
    made = skills.induce(world.db, done[0]["intent_class"], done[0]["env_class"], world.clock())
    out = trials.evaluate(world.db, made["skill"], world.clock(), db_path=world.path, flavours=FLAVOURS)
    ran = sandbox(world)
    assert out["state"] == "eligible" and all(t["passed"] for t in ran)
    assert len([t for t in ran if "flavour" in t["detail"]]) == len(FLAVOURS)


def test_the_flavours_come_first_among_the_renamed_variants_and_each_once(world):
    skill, _ = proposed(world, FLAVOURS)
    sources = len(world.skills()[0]["body"]["sources"]) + len(world.skills()[0]["body"]["held"])
    assert [t["detail"]["variant"] for t in sandbox(world) if "flavour" in t["detail"]] == list(
        range(sources, sources + len(FLAVOURS)))


def test_a_flavour_changes_the_name_and_no_flavour_changes_nothing(world):
    _skill, _ = proposed(world, ())
    row = world.skills()[0]
    base = trials._bases(world.db, row["body"])[0]
    plain = trials.variant(row["body"], row["body_digest"], base, 9, 3)
    assert trials.variant(row["body"], row["body_digest"], base, 9, 3, "") == plain
    names = {f: str(trials.variant(row["body"], row["body_digest"], base, 9, 3, f)[0]) for f in FLAVOURS}
    assert len({str(plain[0]), *names.values()}) == 5
    assert trials.variant(row["body"], row["body_digest"], base, 0, 3, "long_name") == \
        trials.variant(row["body"], row["body_digest"], base, 0, 3)                   # a source stays as it was
    assert not any("flavour" in t["detail"] for t in sandbox(world))


def test_a_word_that_is_no_flavour_is_passed_over(world):
    _skill, out = proposed(world, ("crlf", "rm -rf /"))
    assert out["state"] == "eligible" and not any("flavour" in t["detail"] for t in sandbox(world))


def again(world):
    """Three later requests that move a file in another way: a skill of those is tried."""
    for n in range(3):
        assert world.rename(n).outcome == "verified"
    return lk.advance(world)


def test_a_hint_is_tried_first_when_the_same_is_tried_again_and_the_floor_is_the_same(world, monkeypatch, web):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    lk.looked(world, web, {lk.MANUAL: lk.SAYS})
    before = len(world.trials())
    again(world)
    active = world.skills("active")
    assert len(active) == 1, [s["state"] for s in world.skills()]
    ran = ck.record.trials(world.db, active[0]["id"])
    flavoured = {trials.FLAVOURS[t["detail"]["flavour"]] for t in ran if "flavour" in t["detail"]}
    assert flavoured == {"space_in_name", "unicode_name"} and len(world.trials()) > before
    assert len([t for t in ran if t["kind"] != "regression"]) == 16 and all(t["passed"] for t in ran)
    assert [s["status"] for s in discovery.sources(world.db)] == ["used"]
    # what the skill rests on are the person's own requests, never the source
    assert all(kind == "episode" for o in growth.opportunities(world.db)
               for _role, kind, _ref in growth.refs(world.db, "opportunity", o["id"], "evidence"))


def test_a_hint_cannot_save_a_skill_that_fails(world, monkeypatch, web):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    lk.looked(world, web, {lk.MANUAL: lk.SAYS})
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))
    again(world)
    assert world.skills("active") == [] and {s["state"] for s in world.skills()} == {"retired"}
