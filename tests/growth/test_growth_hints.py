"""What a hint from outside may change: which variants of a sandbox trial come first. Never how many, never the floor,
never what counts as evidence."""
import pytest

import chainkit as ck
import lookkit as lk
from neuroscifi.growth import cli, discovery, steps, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, governance, store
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


def learned(world):
    """The newest acquisition."""
    return next(o for o in growth.opportunities(world.db) if o["kind"] == "atomic")


def hinting(db, need):
    return [r for r in growth.refs(db, "opportunity", need["id"]) if r[1] == "source"]


def test_the_source_of_a_hint_is_kept_with_the_acquisition_it_was_tried_for_and_shown(world, monkeypatch, web, capsys):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    first = learned(world)
    lk.looked(world, web, {lk.MANUAL: lk.SAYS})
    again(world)
    need, (source,) = learned(world), discovery.sources(world.db)
    assert need["state"] == "active" and hinting(world.db, need) == [("hint", "source", source["id"])]
    assert hinting(world.db, first) == []                                       # (nothing hinted at was tried for it)
    assert {k for r, k, _ in growth.refs(world.db, "opportunity", need["id"]) if r == "evidence"} == {"episode"}
    shown = view.show(world.db, need["id"])
    assert shown["rests_on"] == {"episode": 3}
    (said,) = shown["sources"]
    assert (said["url"], said["asked_in"], said["read_in"]) == (source["url"], "rest", "rest")
    class Args:
        id, json = need["id"], False
    lines = cli._cmd_show(world.db, Args, world.clock())[1]
    assert [line for line in lines if source["url"] in line] == [
        f"Outside source: {source['url']} (licence unknown), looked for while you were away and read while you were away. "
        "It only decided which made-up cases were tried first. What was learned rests on your own requests, not on it."]


@pytest.mark.parametrize("says", ["A csv file with crlf line ends and a byte order mark moves files in a folder too."])
def test_a_source_whose_hint_changed_no_trial_is_not_kept_with_it(world, monkeypatch, web, says):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    lk.looked(world, web, {lk.MANUAL: ["The python manual for move files lists the edge cases of a folder.", says]})
    again(world)
    (source,) = discovery.sources(world.db)
    assert source["hints"] and source["status"] == "provisional"
    assert learned(world)["state"] == "active" and hinting(world.db, learned(world)) == []


def test_a_worker_that_died_after_the_trials_still_leaves_the_source_with_them(world, monkeypatch, web):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    lk.looked(world, web, {lk.MANUAL: lk.SAYS})
    real = steps.outside.tried

    def dies(*args, **kw):
        raise ck.Killed()
    monkeypatch.setattr(steps.outside, "tried", dies)
    with pytest.raises(ck.Killed):
        again(world)
    monkeypatch.setattr(steps.outside, "tried", real)
    world.machine.awake(600)
    lk.advance(world)
    assert learned(world)["state"] == "active" and len(hinting(world.db, learned(world))) == 1


def test_a_forgotten_source_leaves_the_acquisition_and_no_restore_brings_it_back(world, monkeypatch, web, tmp_path):
    lk.failed(world, monkeypatch)
    lk.allow(world)
    lk.looked(world, web, {lk.MANUAL: lk.SAYS})
    again(world)
    kept = checkpoints.create(world.db, world.path, tmp_path / "cp", world.clock())
    checkpoints.restore(world.db, kept["id"], tmp_path / "kept.sqlite", world.clock() + 1)
    governance.forget_research(world.db, lk.tasks(world)[0]["id"], world.clock() + 2)
    need = learned(world)
    assert hinting(world.db, need) == [] and need["state"] == "active"          # (its own evidence is all there)
    checkpoints.restore(world.db, kept["id"], tmp_path / "after.sqlite", world.clock() + 3)
    for name, n in (("kept", 1), ("after", 0)):
        copy = store.open_existing(tmp_path / f"{name}.sqlite")
        try:
            assert len(hinting(copy, need)) == len(discovery.sources(copy)) == n
        finally:
            copy.close()
