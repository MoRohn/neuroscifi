"""`nsf growth`: the read-only views of the learning process in plain words, and the owner's undo through the learning
gate. The learning is a real one: three typed requests of one wording, a Rest period, a skill in use (scripted model)."""
import json
import re

import pytest

import chainkit as ck
import growthkit as kit
from neuroscifi import cli
from neuroscifi.growth import cli as growth_cli, methods, process, view
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, learning_gate, schema, store
from neuroscifi.nervous import record, skills, vocab as nervous_vocab


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    world.rested()
    ck.in_use_once(world)
    monkeypatch.setattr(growth_cli, "_now", lambda: world.clock())
    return world


@pytest.fixture
def nsf(world, capsys):
    def nsf(*argv, db=None):
        code = cli.main(["growth", *argv, "--db", str(db or world.path)])
        said = capsys.readouterr()
        return code, json.loads(said.out) if "--json" in argv and code == 0 else said.out + said.err
    return nsf


def stored(db):
    """Every stored row (the CLI's own mark that the person typed a command needs a terminal, which a test lacks)."""
    return list(db.iterdump())


def test_list_says_what_was_learned_in_plain_words_and_writes_nothing(world, nsf):
    before = stored(world.db)
    code, said = nsf("list")
    ident = world.opportunity["id"]
    assert code == 0 and "Learned:" in said
    assert f"  {ident}  A procedure to organize in your folders.\n" in said
    assert "nsf growth undo" in said
    assert nsf("list", "--json")[1]["items"][0]["group"] == "learned"
    assert stored(world.db) == before


def test_show_gives_why_it_was_noticed_and_counts_but_no_request_words(world, nsf):
    before = stored(world.db)
    code, said = nsf("show", world.opportunity["id"])
    assert code == 0
    assert "in use." in said and "because you asked for this more than once and it worked." in said
    assert "It rests on 3 checked examples." in said
    assert "tried it on copies" in said and "did the last check" in said
    assert f"To take it back: nsf growth undo {world.opportunity['id']}" in said
    assert not any(name in said for pair in ck.RENAMES for name in pair)
    assert stored(world.db) == before


def test_methods_says_that_no_way_of_learning_was_changed(world, nsf):
    before = stored(world.db)
    assert nsf("methods") == (0, view.NO_METHOD_CHANGE + "\n")
    assert stored(world.db) == before


def test_methods_lists_every_version_with_its_state_and_how_to_take_back_the_one_in_use(world, nsf):
    slot = ("development", "cover")
    base = methods.active(world.db, *slot, kit.T0)[0]
    used, down = (methods.challenge(world.db, *slot, rule, {}, basis="1" * 32, design={}, now=kit.T0)
                  for rule in ("fewest_components", "most_used"))
    methods.adopt(world.db, used, kit.WON, kit.T0)
    methods.reject(world.db, down, {}, kit.T0)
    before = stored(world.db)
    code, said = nsf("methods")
    assert code == 0 and f"nsf learned undo {used}" in said and f"{down}  " in said and "turned down" in said
    found = {v["id"]: v for v in nsf("methods", "--json")[1]["versions"]}
    assert {i: v["state"] for i, v in found.items() if i in (base, used, down)} == {
        base: "superseded", used: "adopted", down: "rejected"}
    assert found[used]["code"] == methods.get(world.db, used)["design"]["rule"] and found[used]["parent"] == base
    assert stored(world.db) == before
    learning_gate.undo(world.db, used, kit.T0 + 1)
    said = nsf("methods")[1]
    assert said.startswith(view.NO_METHOD_CHANGE) and "taken back" in said and "nsf learned undo" not in said


def test_an_unknown_id_is_one_line_and_exit_1(world, nsf):
    code, said = nsf("show", "go_" + "0" * 32)
    assert code == 1 and said.startswith("nsf growth show: ") and said.count("\n") == 1
    assert nsf("undo", "go_" + "0" * 32)[0] == 1
    code, said = nsf("undo", "db_abc")
    assert code == 2 and "nsf learned" in said


def test_nothing_to_show_on_a_new_individual(tmp_path, capsys):
    db = store.create(tmp_path / "n.sqlite", 1_800_000_000.0)
    db.close()
    assert cli.main(["growth", "list", "--db", str(tmp_path / "n.sqlite")]) == 0
    assert capsys.readouterr().out.strip() == growth_cli.EMPTY


def test_undo_goes_through_the_learning_gate_and_nothing_brings_it_back(world, nsf, monkeypatch):
    seen, real = [], learning_gate.undo
    monkeypatch.setattr(learning_gate, "undo", lambda db, ident, now: seen.append(ident) or real(db, ident, now))
    (skill,) = world.skills()
    code, said = nsf("undo", world.opportunity["id"])
    assert code == 0 and said.startswith("Undone: A procedure:") and "not learned again" in said
    assert seen == [skill["id"]] and world.skills()[0]["state"] == "rolled_back"
    assert learning_gate.tier(world.db, learning_gate.skill_change(world.db, world.skills()[0])).reason == "undone"
    code, said = nsf("undo", world.opportunity["id"])
    assert code == 2 and "nothing in use" in said
    listed = nsf("list")[1]
    assert "Left alone:" in listed and "You took it back." in listed and "Learned:" not in listed


def twin(world):
    """A second skill in use that does what the learned one does."""
    (skill,) = world.skills()
    with store.write(world.db):
        ident = skills.propose(world.db, skill["body"], world.clock(), lineage="e" * 16)
        record.move_skill(world.db, ident, "proposed", "eligible", "trials_passed", world.clock())
        record.move_skill(world.db, ident, "eligible", "active", "validated", world.clock())
    return ident


def test_undo_says_that_another_skill_that_does_the_same_stays_in_use(world, nsf):
    other = twin(world)
    code, said = nsf("undo", world.opportunity["id"])
    assert code == 0 and said.startswith("Undone: A procedure:")
    assert said.splitlines()[-1] == learning_gate.STILL and record.skill(world.db, other)["state"] == "active"
    assert "keeps working. If it is ever set aside, it will not come back by itself until you allow it again." in said


def test_undo_says_nothing_of_another_skill_when_none_is_in_use(world, nsf):
    assert learning_gate.STILL not in nsf("undo", world.opportunity["id"])[1]


def test_an_undo_stays_undone_after_a_restore_of_an_older_checkpoint(world, nsf, tmp_path):
    archived = checkpoints.create(world.db, world.path, tmp_path / "cps", world.clock())["id"]
    assert nsf("undo", world.opportunity["id"])[0] == 0
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(world.db, archived, dest, world.clock() + 100)
    copy = store.open_existing(dest)
    try:
        assert not copy.execute("SELECT 1 FROM nervous_skills WHERE state='active'").fetchone()
    finally:
        copy.close()


def test_a_waiting_piece_of_work_says_why_it_waits(tmp_path, monkeypatch, capsys):
    db = kit.individual(tmp_path / "w.sqlite")
    kit.task(db, 1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    growth.update(db, oid, kit.T0, hold="grant")
    shown = view.item(db, growth.get(db, oid))
    db.close()
    assert shown["group"] == "noticed" and shown["why"] == view.WHY["grant"]


def test_a_closed_possibility_says_why_it_was_left_alone(tmp_path):
    db = kit.individual(tmp_path / "w.sqlite")
    kit.task(db, 1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    process.close(db, oid, "rejected", "no_transfer", kit.T0)
    shown = view.item(db, growth.get(db, oid))
    db.close()
    assert (shown["group"], shown["state"], shown["why"]) == ("left", "left alone", view.WHY["no_transfer"])


def test_every_fixed_reason_word_has_one_plain_sentence():
    gate = re.findall(r'Decision\("\w+", "(\w+)"\)', open(learning_gate.__file__).read())
    words = {*gate, *schema.GROWTH_HOLDS, *nervous_vocab.SKILL_REASONS, *skills.WORDS, *process.UNSUPPORTED,
             *(why for _, why in process._ENDS.values()), "step_failed", "cut_off", "forgotten", "undone", "revoked", "expired",
             "not_home_only", "refused_source", "no_sandbox_trials"}
    assert len(gate) > 8 and words <= set(view.WHY)
    assert all(said.endswith(".") and "_" not in said and said.count(". ") == 0 for said in view.WHY.values())
    assert set(view.STATES) == set(schema.GROWTH_STATES) and set(view.NEEDS) == set(schema.GROWTH_SOURCES_OF_NEED)
    assert set(view.KINDS) == set(schema.GROWTH_KINDS) and set(view.STEPS) == set(schema.GROWTH_STEP_KINDS)
    assert set(view.STAGES) == set(schema.GROWTH_STAGES)
