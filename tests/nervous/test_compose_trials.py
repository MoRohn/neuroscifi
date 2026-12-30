"""The whole of a composite is tried, gated and stored as one skill (CONTINUAL, spec 6.4, 6.5, 6.7): its own passed
sandbox trials, what stops its promotion and its use, and what a forget, an undo or a restore does to it."""
from contextlib import closing
import copy

import pytest

from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.instance.errors import Conflict, NotFound
from neuroscifi.nervous import compose, learn, record, skills, trials
from neuroscifi.nervous.mesh import sync
from neuroscifi.webcortex.signing import SparkKey

import composekit as kit
from composekit import BUILT, CFG, PAIRS, column_of, counted
from test_nervous_s2b import _device, _files


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    taught = kit.Taught(learned, tmp_path)
    yield taught
    taught.db.close()


def refused(me, skill_id):
    with pytest.raises(Conflict) as no:
        skills.promote(me.db, skill_id, me.clock(), by="validated", cfg=CFG)
    assert me.row(skill_id)["state"] == "eligible"
    return str(no.value).split(":")[0]


# ---- trials ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pair", BUILT)
def test_the_whole_passes_its_own_recorded_sandbox_trials(me, pair):
    parts = [me.row(n)["trials_passed"] for n in PAIRS[pair][1]]
    word, row = me.tried(me.body(pair))
    ran = record.trials(me.db, row["id"])
    sandbox = [t for t in ran if t["kind"] == "sandbox"]
    assert word == "eligible", ran
    assert len(sandbox) == 16 and all(t["passed"] for t in sandbox) and not [t for t in ran if t["kind"] == "replay"]
    assert {(t["detail"]["components"], t["detail"]["collateral"], t["detail"]["reached"] == t["detail"]["steps"])
            for t in sandbox} == {(2, 0, True)}
    assert [me.row(n)["trials_passed"] for n in PAIRS[pair][1]] == parts


def test_a_base_is_one_listing_for_all_with_a_name_inside_the_folder_that_is_made(me):
    body = me.body("make a folder and move a file into it")
    bases = trials._bases(me.db, body)
    assert 1 < len(bases) <= 8
    for base in bases:
        bound = skills.bindings(body, base["plan"])
        assert bound["p3"].startswith(bound["p1"] + "/") and bound["p1"] not in base["files"]
        assert base["files"][bound["p2"]] and base["params"][(1, "to")] == bound["p3"]
        plan, files = trials.variant(body, "d" * 64, base, len(bases), len(bases))
        moved = skills.bindings(body, plan)
        assert not set(moved.values()) & set(bound.values()) and moved["p2"] in files


def test_two_components_that_read_one_file_get_it_once_with_every_word_in_it(me):
    body = me.compose([column_of("p.csv", "m.txt"), column_of("p.csv", "n.txt", "city")])
    base = trials._bases(me.db, body)[0]
    for v in range(12):
        plan, files = trials.variant(body, "d" * 64, base, v, 1)
        bound = skills.bindings(body, plan)
        head = trials.contents(body, plan, files, f"s:{v}")[bound["p1"]].splitlines()[0].split(",")
        assert {bound[p["name"]] for p in body["params"] if p["type"] == "text"} <= set(head)


def test_one_skill_used_twice_is_tried_on_two_files(me):
    body = me.compose([counted("a.txt", "b.txt"), counted("c.txt", "d.txt", "bo")])
    assert me.names(body) == ("count", "count") and me.tried(body)[0] == "eligible"


def test_a_component_whose_result_does_not_hold_when_it_ends_fails_the_trial_there(me, monkeypatch):
    body = me.body()
    base = trials._bases(me.db, body)[0]
    real = trials._post

    def second(post, *rest):
        return ["fail"] if len(post) == 2 else real(post, *rest)
    monkeypatch.setattr(trials, "_post", second)
    skill_id = me.proposed(body)
    trials.sandbox(me.db, me.row(skill_id), 0, me.path, me.clock(), [base])
    (ran,) = record.trials(me.db, skill_id)
    assert (ran["passed"], ran["failed_step"], ran["detail"]["components"]) == (0, 2, 1)


def test_a_component_with_nothing_left_to_do_fails_the_trial(me):
    body = me.body("sorted lines and a new folder")
    base = copy.deepcopy(trials._bases(me.db, body)[0])
    base["files"][skills.bindings(body, base["plan"])["p3"]] = "dir"
    skill_id = me.proposed(body)
    trials.sandbox(me.db, me.row(skill_id), 0, me.path, me.clock(), [base])
    (ran,) = record.trials(me.db, skill_id)
    assert not ran["passed"] and ran["detail"]["trivial"] == 1


def test_a_composite_without_a_base_is_not_eligible(me, monkeypatch):
    monkeypatch.setattr(compose, "bases", lambda db, body: [])
    assert me.tried()[0] == "insufficient"


def test_a_composite_in_use_fails_no_other_skill(me):
    whole = me.in_use()
    assert all(trials.replay(me.db, whole["body"], e)[0] for e in whole["body"]["sources"])
    assert trials.regression(me.db, me.row("sort"), me.clock()) == 0


# ---- the gate --------------------------------------------------------------------------------------------------------

def test_the_gate_puts_the_whole_in_use_beside_its_components(me):
    row = me.in_use()
    assert (row["state"], row["reason"]) == ("active", "validated")
    assert {me.row(n)["state"] for n in me.named} == {"active"}


def test_too_few_passes_of_the_whole_are_not_made_up_by_its_components(me):
    skill_id = me.proposed()
    record.move_skill(me.db, skill_id, "proposed", "eligible", "trials_passed", me.clock())
    assert refused(me, skill_id) == "no_sandbox_trials"
    for _ in range(CFG.trial_variants):                     # passes that do not say every component ran
        record.add_trial(me.db, skill_id, "sandbox", "sandbox", True, None, {"steps": 2, "reached": 2}, me.clock())
    assert refused(me, skill_id) == "incomplete_run"


def test_passes_that_do_not_reach_the_floor_are_not_enough(me):
    skill_id = me.proposed()
    record.move_skill(me.db, skill_id, "proposed", "eligible", "trials_passed", me.clock())
    for _ in range(CFG.trial_variants):
        record.add_trial(me.db, skill_id, "sandbox", "sandbox", True, None,
                         {"steps": 2, "reached": 2, "components": 2, "collateral": 0}, me.clock())
    assert refused(me, skill_id) == "incomplete_run"


@pytest.mark.parametrize("lacks", ["trials", "lessons", "independence"])
def test_a_component_without_support_of_its_own_blocks_promotion(me, lacks):
    _word, row = me.tried()
    part = me.named["folder"]
    if lacks == "trials":
        me.sql("DELETE FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", part)
    else:                                                   # (rows no code writes: the trigger that says so is dropped)
        for (name,) in me.db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND "
                                     "sql LIKE '%outcome is written once%'").fetchall():
            me.sql(f"DROP TRIGGER {name}")
        what = "channel='same_channel'" if lacks == "independence" else "outcome='unverified'"
        for lesson in record.skill_sources(me.db, part)[:2]:
            me.sql(f"UPDATE nervous_episodes SET {what} WHERE id=?", lesson)
    assert refused(me, row["id"]) == "component_unsupported"


def test_a_component_not_in_use_blocks_promotion_and_use(me):
    whole = me.in_use()
    assert compose.standing(me.db, whole["body"]) == ""
    _word, row = me.tried(me.body("sorted lines and a new folder"))
    skills.demote(me.db, me.named["folder"], me.clock(), reason="live_failure")
    assert refused(me, row["id"]) == "component_inactive"
    assert compose.standing(me.db, whole["body"]) == "component_inactive"


def test_a_component_with_a_newer_version_is_pinned_no_more_for_promotion_but_still_resolves(me):
    _word, row = me.tried()
    part = me.row("folder")
    body = copy.deepcopy(part["body"])
    body["steps"][0]["expect"] = []
    newer = skills.propose(me.db, body, me.clock(), lineage=part["lineage"])
    record.move_skill(me.db, newer, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, newer, me.clock())
    assert me.row("folder")["state"] == "superseded"
    assert refused(me, row["id"]) == "component_inactive" and compose.standing(me.db, row["body"]) == ""


def test_a_component_the_owner_took_back_refuses_the_composite_for_good(me):
    whole = me.in_use()
    _word, waits = me.tried(me.body("sorted lines and a new folder"))
    gate.undo(me.db, me.named["folder"], me.clock())
    assert gate.tier(me.db, gate.skill_change(me.db, me.row(whole["id"]))).reason == "undone"
    assert compose.standing(me.db, whole["body"]) == "undone" and refused(me, waits["id"]) == "undone"
    assert me.compose(PAIRS["sorted lines and a new folder"][0]).word == "no_cover"


def test_a_composite_the_owner_took_back_does_not_return(me):
    whole = me.in_use()
    gate.undo(me.db, whole["id"], me.clock())
    body = me.body()
    assert me.proposed(body) is None                                              # nor as another version of it
    again = me.proposed(body, lineage="e" * 16)
    assert gate.tier(me.db, gate.skill_change(me.db, me.row(again))).reason == "undone"
    assert {me.row(n)["state"] for n in me.named} == {"active"}                   # its components stay


def test_a_composite_that_does_what_a_skill_in_use_does_is_a_duplicate(me):
    whole = me.in_use()
    _word, row = me.tried(me.body(), again=True, lineage="e" * 16)
    assert refused(me, row["id"]) == "duplicate"
    assert learn.promote(me.db, row["id"], me.clock(), lambda db, n: None) == ("inactive", "duplicate")
    assert [(r["skill_id"], r["trigger_word"]) for r in record.reviews(me.db, state="due")] == [
        (row["id"], "near_duplicate")]
    assert me.row(whole["id"])["state"] == "active"


def test_a_duplicate_composite_is_retired_once_and_not_made_again_while_the_other_is_in_use(me):
    whole = me.in_use()
    _word, row = me.tried(me.body(), again=True, lineage="e" * 16)
    learn.promote(me.db, row["id"], me.clock(), lambda db, n: None)
    (due,) = record.reviews(me.db, state="due")
    word = learn.review(me.db, due["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=lambda db, n: None)
    assert word == "retire"
    assert (me.row(row["id"])["state"], me.row(row["id"])["reason"]) == ("retired", "consolidated")
    assert record.reviews(me.db, skill_id=row["id"])[0]["other"] == whole["id"]
    assert me.row(whole["id"])["state"] == "active"
    assert learn.promote(me.db, row["id"], me.clock(), lambda db, n: None) == ("rejected", "consolidated")
    assert record.reviews(me.db, state="due") == []
    assert me.proposed(me.body(), lineage="e" * 16) is None
    record.move_skill(me.db, whole["id"], "active", "quarantined", "review", me.clock())
    assert me.proposed(me.body(), lineage="e" * 16) is not None


def test_a_version_that_is_no_duplicate_any_more_when_it_is_looked_at_waits_as_it_was(me):
    whole = me.in_use()
    _word, row = me.tried(me.body(), again=True, lineage="e" * 16)
    learn.promote(me.db, row["id"], me.clock(), lambda db, n: None)
    skills.demote(me.db, whole["id"], me.clock(), reason="live_failure")
    (due,) = record.reviews(me.db, skill_id=row["id"], state="due")
    assert learn.review(me.db, due["id"], me.clock(), db_path=me.path, stop=lambda: False,
                        guard=lambda db, n: None) == "keep"
    assert me.row(row["id"])["state"] == "eligible"
    assert learn.promote(me.db, row["id"], me.clock(), lambda db, n: None)[0] == "promote"


# ---- it does not fire here, and leaves with what it rests on -----------------------------------------------------------

def test_a_composite_is_not_chosen_for_a_request(me):
    whole = me.in_use()
    base = trials._bases(me.db, whole["body"])[0]
    seen = skills.Seen({"env": {"class": me.env_class}, "facts": {"files": base["files"]}, "entities": [
        {"h": f"{n:012x}", "role": "file", "name": name} for n, name in enumerate(base["files"])]})
    goal = skills.bind_all(whole["body"]["post"], skills.bindings(whole["body"], base["plan"]))
    asked = []
    for plan in (base["plan"], {"goal": goal, "objective": "x"}):
        found = skills.applicable(me.db, "files", seen, plan, veto=lambda row: asked.append(row["id"]))
        assert found is None
    assert whole["id"] not in asked


def test_a_composite_is_not_copied_to_a_paired_device(me):
    whole, now = me.in_use(), me.clock()
    laptop = _device(me.db, 1, "laptop")
    record.put_advert(me.db, laptop, {"levels": {"files": ["cli"]}}, now)
    _files(me.db, "/srv/elsewhere/docs", device=laptop)
    sent = sync.copies_for(me.db, record.device(me.db, laptop), {}, SparkKey.load_or_create(me.path.parent / "home.key"), now)
    lineages = {c["lineage"] for c in sent["skills"]}
    assert me.row("folder")["lineage"] in lineages and whole["lineage"] not in lineages


def test_forgetting_a_lesson_of_a_component_takes_the_composite_with_it(me):
    whole = me.in_use()
    lesson = record.skill_sources(me.db, me.named["rename"])[0]
    task = record.episode(me.db, lesson)["task_id"]
    governance.forget_research(me.db, task, me.clock())
    row = me.row(whole["id"])
    assert (row["state"], row["reason"], row["body"]) == ("retired", "source_forgotten", None)


def test_a_restore_never_brings_back_a_composite_whose_component_was_undone(me, tmp_path):
    whole = me.in_use()
    archived = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]

    def restored(name):
        checkpoints.restore(me.db, archived, tmp_path / name, me.clock() + 100)
        with closing(store.open_existing(tmp_path / name)) as there:
            return record.skill(there, whole["id"])["state"], compose.standing(there, whole["body"])
    assert restored("a.sqlite") == ("active", "")
    gate.undo(me.db, me.named["folder"], me.clock())
    assert restored("b.sqlite") == ("quarantined", "undone")


def test_a_component_whose_body_is_no_longer_the_pinned_one_is_set_aside_by_a_restore(me, tmp_path):
    body = me.body()
    body["uses"][0]["digest"] = "0" * 64
    skill_id = me.proposed(body)
    record.move_skill(me.db, skill_id, "proposed", "eligible", "trials_passed", me.clock())
    assert refused(me, skill_id) == "widens" and compose.standing(me.db, body) == "unresolved"
    with pytest.raises(Conflict, match="^widens: "):
        skills.promote(me.db, skill_id, me.clock())
    record.move_skill(me.db, skill_id, "eligible", "active", "owner", me.clock())     # even one the owner adopted before
    archived = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    checkpoints.restore(me.db, archived, tmp_path / "c.sqlite", me.clock() + 100)
    with closing(store.open_existing(tmp_path / "c.sqlite")) as there:
        assert record.skill(there, skill_id)["state"] == "quarantined"


def test_a_waiting_composite_with_an_undone_part_is_taken_back_itself(me):
    """So that allowing the part again does not bring the whole along."""
    _word, row = me.tried()
    part = me.row("folder")
    gate.undo(me.db, part["id"], me.clock())
    assert gate.undo(me.db, row["id"], me.clock())["undone"] == row["id"]
    assert (me.row(row["id"])["state"], me.row(row["id"])["reason"]) == ("retired", "owner")
    with store.write(me.db):
        gate.allow(me.db, f"skill.{part['lineage']}", f"contract.{skills.contract_of(part)}")
    assert gate.undone(me.db, gate.skill_change(me.db, me.row(row["id"])))


def test_a_replaced_composite_with_an_undone_part_is_taken_back_itself(me):
    whole = me.in_use()
    record.move_skill(me.db, whole["id"], "active", "superseded", "superseded_by_version", me.clock())
    gate.undo(me.db, me.named["folder"], me.clock())
    assert gate.undo(me.db, whole["id"], me.clock())["undone"] == whole["id"]
    with pytest.raises(NotFound):
        gate.undo(me.db, whole["id"], me.clock())


# ---- the owner's own promotion ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("why", ["component_unsupported", "duplicate", "incomplete_run"])
def test_the_owner_cannot_put_in_use_a_composite_that_would_never_run(me, why):
    """`compose.fitting` asks every composite what the gate asks, whoever promoted it: so it is refused, and says why."""
    if why == "incomplete_run":
        skill_id = me.proposed()
        record.move_skill(me.db, skill_id, "proposed", "eligible", "trials_passed", me.clock())
        for _ in range(CFG.trial_variants):
            record.add_trial(me.db, skill_id, "sandbox", "sandbox", True, None, {"steps": 2, "reached": 2}, me.clock())
    else:
        skill_id = me.tried()[1]["id"]
    if why == "component_unsupported":
        me.sql("DELETE FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", me.named["folder"])
    if why == "duplicate":
        other = skills.propose(me.db, me.row(skill_id)["body"], me.clock(), lineage="e" * 16)
        for old, new, reason in (("proposed", "eligible", "trials_passed"), ("eligible", "active", "validated")):
            record.move_skill(me.db, other, old, new, reason, me.clock())
    marks = record._refusals(me.db)
    with pytest.raises(Conflict, match=f"^{why}: ") as no:
        skills.promote(me.db, skill_id, me.clock(), cfg=CFG)
    assert "owner may promote" not in str(no.value)
    assert me.row(skill_id)["state"] == "eligible" and record._refusals(me.db) == marks


def test_the_owner_may_still_put_in_use_a_composite_they_took_back_when_it_can_run(me):
    _word, row = me.tried()
    gate.refuse(me.db, gate.skill_change(me.db, row))
    assert refused(me, row["id"]) == "undone"
    skills.promote(me.db, row["id"], me.clock(), cfg=CFG)
    assert me.row(row["id"])["state"] == "active" and skills._unsupported(me.db, me.row(row["id"]), CFG) is None


def test_no_refusal_of_a_composite_says_that_the_owner_may_promote_it(me):
    skill_id = me.proposed()
    record.move_skill(me.db, skill_id, "proposed", "eligible", "trials_passed", me.clock())
    with pytest.raises(Conflict, match="^no_sandbox_trials: ") as no:
        skills.promote(me.db, skill_id, me.clock(), by="validated", cfg=CFG)
    assert "owner may promote" not in str(no.value)
