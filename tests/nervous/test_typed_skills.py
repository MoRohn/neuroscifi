"""A skill is learned from, and used by, requests on the typed route (the product's default). A verified typed task keeps
what its calls did, so its class is induced, tried and put in use as any; a later typed request finds the skill by its
goal, and only when it is asked in the words, and for the kind of names, the skill was learned from. Everything else runs
the ordinary way. The rules that also hold on the plan interface (the words, the kinds of names, a use counts only when
the task ends verified) are tested here too. A scripted model plays the model."""
import json

import pytest

from nervous_loopkit import grant
from nervous_typedkit import (FOLDERS, PAIRS, Dies, Person, absent, exists, folder, make, move, plan_folder,
                              plan_rename, read, renaming, there, write)
from neuroscifi.nervous import (config, grants, intent, learn, loop, predicates, record, reflex, skills,
                                 typed)

RENAMES = [renaming(a, b) for a, b in PAIRS]
MAKES = [folder(name) for name in FOLDERS]


def _into(name, place="archive"):
    """(request, files, goal, calls) of a move into a folder that is there."""
    return f"Move {name} to {place}/{name}", [name, f"{place}/kept.md"], [exists(f"{place}/{name}"), absent(name)], \
        [move(name, f"{place}/{name}")]


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


# ---- the whole chain -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("asks, new, verb, parameters", [
    (RENAMES, renaming("old.txt", "new.txt"), "organize", {"path": "notes.txt", "to": "ideas.txt"}),
    (MAKES, folder("letters"), "create", {"path": "reports"}),
    ([_into(a) for a, _b in PAIRS], _into("old.txt"), "organize", {"path": "notes.txt", "to": "archive/notes.txt"}),
])
def test_three_typed_requests_become_a_skill_that_carries_the_fourth(me, asks, new, verb, parameters):
    done = [me.ask(*a) for a in asks]
    assert [(d.outcome, d.episode["channel"], d.fired) for d in done] == [("verified", "independent", False)] * 3
    # what each task's calls did is kept: one intention per call, counted from 0
    assert [(it["verb"], it["parameters"]) for it in done[0].plan["intentions"]] == [(verb, parameters)]
    assert [s["intention"]["i"] for s in done[0].steps] == [0]
    me.sleep()
    (row,) = record.skills(me.db)
    assert row["state"] == "active" and row["reason"] == "validated" and row["trials_failed"] == 0
    kinds = [t["kind"] for t in record.trials(me.db, row["id"]) if t["passed"]]
    assert kinds.count("sandbox") >= config.NervousConfig().trial_variants
    fourth = me.ask(*new[:3], [])                                       # the scripted model has no call to offer
    assert (fourth.outcome, fourth.fired, fourth.episode["skill_id"]) == ("verified", True, row["id"])
    assert fourth.calls == 1 and fourth.calls < min(d.calls for d in done)     # the check proposal alone
    assert me.uses(row) == (1, 0) and fourth.quiet == []
    assert skills.material(me.db, fourth.episode) is None or fourth.episode["reflex"] == 1
    assert fourth.plan["intentions"] == []                              # a skill's run is not material for a skill


def test_a_skill_learned_on_the_plan_interface_carries_a_typed_request(me):
    for a, b in PAIRS:
        assert me.ask_plan(*plan_rename(a, b)).outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    out = me.ask(*renaming("old.txt", "new.txt")[:3], [])
    assert (out.outcome, out.fired, out.calls) == ("verified", True, 1) and me.uses(row) == (1, 0)


def test_a_skill_learned_on_the_typed_route_carries_a_plan_request(me):
    row = me.learn(RENAMES)
    said, files, plan, _turns = plan_rename("old.txt", "new.txt")
    out = me.ask_plan(said, files, plan)
    assert (out.outcome, out.fired, out.calls) == ("verified", True, 1) and me.uses(row) == (1, 0)


def test_a_later_step_is_told_the_new_name(me):
    """Move, then read back: one value stands in two calls and is given to both."""
    asks = [(said, files, goal, [*calls, read(goal[0]["path"])]) for said, files, goal, calls in RENAMES]
    assert me.learn(asks)["verbs"] == ["organize", "discover"]
    out = me.ask(*renaming("old.txt", "new.txt")[:3], [])
    assert (out.outcome, out.fired) == ("verified", True), out.events
    assert [(s["op"], s["args"]["path"]) for s in out.steps] == [("move_path", "old.txt"), ("read_file", "new.txt")]


LOOKED = [(said, [*files, "sub/kept.md"], goal, [("list_folder", {"path": "sub"}), *calls])
          for said, files, goal, calls in RENAMES]


def test_a_skill_with_a_value_the_goal_does_not_name_stays_quiet(me, monkeypatch):
    """A folder looked at first is a parameter of the skill; no goal says which folder, and none is guessed. (Such a skill
    is only one that an earlier build left: it is not induced any more, CONTINUAL L27, below.)"""
    row = _never_runs(me, monkeypatch, LOOKED)
    said, files, goal, calls = renaming("old.txt", "new.txt")
    out = me.ask(said, [*files, "sub/kept.md"], goal, calls)
    assert out.outcome == "verified" and not out.fired and me.uses(row) == (0, 0)
    assert skills.goal_bindings(row["body"], goal) == []


# ---- near matches stay quiet -------------------------------------------------------------------------------------------

GOAL = [exists("new.txt"), absent("old.txt")]
NEAR = {
    "one more check": ("Rename old.txt to new.txt and leave index.txt", GOAL + [exists("index.txt")], None),
    "one check fewer": ("Copy old.txt to new.txt", [exists("new.txt")], None),
    "sort": ("Sort the lines of old.txt into new.txt and remove old.txt", GOAL, "words"),
    "write": ("Create new.txt with the word hello in it and remove old.txt", GOAL, "words"),
    "two parts": ("Create an empty file new.txt. Remove old.txt.", GOAL, "words"),
    "put": ("Make a new new.txt and remove old.txt", GOAL, "words"),
    "swapped": ("Create new.txt. Then delete old.txt.", GOAL, "words"),
    "the other way round": ("Rename new.txt to old.txt", GOAL, "words"),
}


@pytest.mark.parametrize("name", NEAR)
def test_a_request_near_a_rename_is_not_carried_by_it(me, name):
    row = me.learn(RENAMES)
    said, goal, rule = NEAR[name]
    out = me.ask(said, ["old.txt"], goal, [])
    assert not out.fired and out.episode["skill_id"] is None and me.uses(row) == (0, 0)
    assert (me.ws / "old.txt").read_text() == "old.txt body\n" and not (me.ws / "new.txt").exists()
    assert out.quiet == ([] if rule is None else [("near_match", row["id"], rule)])


@pytest.mark.parametrize("goal", [exists, there])
@pytest.mark.parametrize("trained, said, name, rule", [
    ("Create a folder named {}", "Create a file named letters.txt", "letters.txt", "words"),
    ("Create a folder named {}", "Create an empty file named letters.txt", "letters.txt", "words"),
    ("Create a folder named {}", "Create letters.txt", "letters.txt", "words"),
    ("Create a folder named {}", "Create a file named letters", "letters", "words"),
    ("Create {}", "Create letters.txt", "letters.txt", "words"),        # no word for a folder: nothing is admitted
    ("Create {}", "Create .env", ".env", "words"),
])
def test_a_folder_skill_never_makes_a_folder_where_a_file_was_asked(me, trained, said, name, rule, goal):
    row = me.learn([folder(x, trained) for x in FOLDERS])
    out = me.ask(said, [], [goal(name)], [write(name, "")])
    assert not out.fired and (me.ws / name).is_file() and me.uses(row) == (0, 0)
    # a goal that says a file is no goal of this skill; where the model's goal says a folder, the words hold it back
    assert out.quiet == ([] if goal is exists else [("near_match", row["id"], rule)])


def test_a_rename_learned_on_files_is_not_used_on_a_folder(me):
    """The thing is there already, so its kind is seen: a folder named as the files were."""
    row = me.learn([(said, [*files, "sub/kept.md"], goal, calls) for said, files, goal, calls in RENAMES])
    out = me.ask("Rename old.txt to new.txt", ["old.txt/inside.md", "a.md"], GOAL, [move("old.txt", "new.txt")])
    assert not out.fired and me.uses(row) == (0, 0) and (me.ws / "new.txt" / "inside.md").is_file()
    # the skill's own first look refuses it; the kinds of the sources' names refuse it too, on their own
    seen = skills.seen(me.db, out.episode["initial_digest"])
    bound, sources = {"p1": "old.txt", "p2": "new.txt"}, skills.told(me.db, row["body"])
    assert not skills._shaped(row["body"], sources, bound, seen)
    assert skills._shaped(row["body"], sources, dict(bound, p1="gone.txt"), seen)       # not there: nothing to compare


def test_the_event_of_a_near_match_holds_no_word_of_the_request(me):
    row = me.learn(RENAMES)
    out = me.ask(NEAR["sort"][0], ["old.txt"], GOAL, [])
    (event,) = [d for _k, d in out.events if d.get("phase") == "reflex"]
    assert event == {"phase": "reflex", "quiet": "near_match", "skill": row["id"], "rule": "words"}
    assert event["rule"] in skills.QUIET


# ---- what a skill admits: a new kind of name joins it, a new wording does not ---------------------------------------

def _grown(me, first, ask, again):
    """`ask` is refused, runs the ordinary way and is learned; `again`, of the same kind, is then carried."""
    before = me.ask(*ask)
    assert before.outcome == "verified" and not before.fired, before.events
    assert [q[0] for q in before.quiet] == ["near_match"]
    still = me.ask(*again)
    assert not still.fired                               # one verified episode alone admits nothing: induction does
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert row["lineage"] == first["lineage"] and row["version"] > first["version"]
    assert row["body_digest"] == first["body_digest"]    # the same procedure, asked in one more way
    assert me.skill(first)["state"] == "superseded" and before.episode["id"] in row["body"]["sources"]
    out = me.ask(*again[:3], [])
    assert (out.outcome, out.fired) == ("verified", True), out.events
    return row


def test_a_new_wording_joins_no_skill_at_the_next_induction(me):
    """CONTINUAL L24 (owner decision D-C6): one verified task in other words teaches the skill nothing."""
    first = me.learn(RENAMES)
    said = "Please rename the file {} to {}"
    taught = me.ask(*renaming("old.txt", "new.txt", said))
    assert taught.outcome == "verified" and taught.quiet == [("near_match", first["id"], "words")]
    me.sleep("cycle-2")
    (row,) = record.skills(me.db)
    assert row["id"] == first["id"] and taught.episode["id"] not in row["body"]["sources"] + row["body"]["held"]
    again = me.ask(*renaming("memo.txt", "letter.txt", said))
    assert not again.fired and again.outcome == "verified" and again.quiet == taught.quiet
    assert me.ask(*renaming("plan.txt", "goal.txt")[:3], []).fired and me.uses(row) == (1, 0)


def test_with_the_constant_on_a_new_wording_joins_the_skill_as_it_did(me, monkeypatch):
    """The switched-off path still works; nothing in the product turns it on."""
    assert skills.WORDING_GROWTH is False
    monkeypatch.setattr(skills, "WORDING_GROWTH", True)
    first = me.learn(RENAMES)
    said = "Please rename the file {} to {}"
    row = _grown(me, first, renaming("old.txt", "new.txt", said), renaming("memo.txt", "letter.txt", said))
    old_words = me.ask(*renaming("plan.txt", "goal.txt")[:3], [])
    assert old_words.fired and me.uses(row) == (2, 0)     # what it admitted before, it still does
    me.sleep("cycle-3")
    assert len(record.skills(me.db)) == 2                 # nothing new was asked: no further version


def test_a_new_kind_of_name_joins_the_skill_at_the_next_induction(me):
    first = me.learn(RENAMES)
    refused = me.ask(*renaming("a.md", "b.md"))
    assert refused.quiet == [("near_match", first["id"], "shape")]
    _grown(me, first, renaming("c.md", "d.md"), renaming("e.md", "f.md"))
    assert me.ask(*renaming("plan.txt", "goal.txt")[:3], []).fired


def test_each_of_many_wordings_becomes_a_skill_of_its_own(me):
    """Three lessons each (skill_k): the wordings learned before stay as they are."""
    first = me.learn(RENAMES)
    wordings = ["Please rename {} to {}", "Rename the file {} to {}", "Now rename {} to {}", "Rename my {} to {}"]
    for k, said in enumerate(wordings):
        for n in range(3):
            assert me.ask(*renaming(f"a{k}{n}.txt", f"b{k}{n}.txt", said)).outcome == "verified"
        me.sleep(f"cycle-{k + 2}")
    rows = record.skills(me.db)
    assert [r["state"] for r in rows] == ["active"] * 5 and len({r["lineage"] for r in rows}) == 5
    assert {r["body_digest"] for r in rows} == {first["body_digest"]} and me.skill(first)["version"] == 1
    for k, said in enumerate(["Rename {} to {}", *wordings]):
        assert me.ask(*renaming(f"x{k}.txt", f"y{k}.txt", said)[:3], []).fired, said


# ---- two bindings, two skills ------------------------------------------------------------------------------------------

def _two_folders(a, b, calls=None):
    return f"Create the folders {a} and {b}", [], [there(a), there(b)], calls or [make(a), make(b)]


def test_the_words_say_which_value_is_which(me):
    row = me.learn([_two_folders(a, b) for a, b in (("reports", "drafts"), ("archive", "letters"), ("bills", "maps"))])
    out = me.ask(*_two_folders("songs", "films")[:3], [])
    assert out.fired and out.outcome == "verified" and me.uses(row) == (1, 0)
    assert [s["args"]["path"] for s in out.steps] == ["songs", "films"]


def test_two_renames_in_one_request_are_bound_by_their_order(me):
    def two(a, b, c, d):
        return f"Rename {a} to {b} and {c} to {d}", [a, c], [exists(b), absent(a), exists(d), absent(c)], \
            [move(a, b), move(c, d)]
    me.learn([two(*(f"{x}{n}.txt" for x in "abcd")) for n in range(1, 4)])
    out = me.ask(*two("a4.txt", "b4.txt", "c4.txt", "d4.txt")[:3], [])
    assert out.fired and out.outcome == "verified"
    assert [(s["args"]["path"], s["args"]["to"]) for s in out.steps] == [("a4.txt", "b4.txt"), ("c4.txt", "d4.txt")]


def test_a_binding_the_words_leave_open_is_never_guessed(me):
    pairs = (("reports", "drafts"), ("archive", "letters"), ("bills", "maps"))
    row = me.learn([_two_folders(*p) for p in pairs])
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(reflexes=False), me.clock(), by="owner_cli")
    for a, b in (("tapes", "disks"), ("birds", "trees"), ("cups", "plates")):       # made in the other order
        assert me.ask(*_two_folders(a, b, [make(b), make(a)])).outcome == "verified"
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(), me.clock(), by="owner_cli")
    me.sleep("cycle-2")
    other = next(r for r in record.skills(me.db, state="active") if r["id"] != row["id"])
    out = me.ask(*_two_folders("songs", "films"))
    assert not out.fired and out.outcome == "verified"
    assert sorted(out.quiet) == sorted(("near_match", r["id"], "ambiguous") for r in (row, other))


def test_two_skills_that_both_fit_leave_the_task_to_the_model(me):
    me.learn(RENAMES)
    for n in range(3):                                  # the same request, done with a look at the result
        with_read = renaming(f"m{n}.txt", f"n{n}.txt")
        with record.transaction(me.db):
            config.write_row(me.db, config.NervousConfig(reflexes=False), me.clock(), by="owner_cli")
        assert me.ask(*with_read[:3], [*with_read[3], read(f"n{n}.txt")]).outcome == "verified"
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(), me.clock(), by="owner_cli")
    me.sleep("cycle-2")
    active = {r["id"] for r in record.skills(me.db, state="active")}
    assert len(active) == 2
    out = me.ask(*renaming("old.txt", "new.txt"))
    assert not out.fired and out.outcome == "verified"
    assert {q[1] for q in out.quiet} == active and {q[2] for q in out.quiet} == {"ambiguous"}


# ---- stop and resume ---------------------------------------------------------------------------------------------------

def _pair(a, b, c, d):
    return f"Rename {a} to {b} and {c} to {d}", [a, c], [exists(b), absent(a), exists(d), absent(c)], \
        [move(a, b), move(c, d)]


def _pairs(n):
    return _pair(*(f"{x}{n}.txt" for x in "abcd"))


def test_a_task_cut_in_the_middle_is_the_same_material_as_a_whole_one(me):
    whole, cut = me.ask(*_pairs(1)), me.ask(*_pairs(2), dies_after=1)
    late = me.ask(*_pairs(3), dies_after=2)
    assert [x.outcome for x in (whole, cut, late)] == ["verified"] * 3
    for x in (whole, cut, late):
        assert [s["intention"]["i"] for s in x.steps] == [0, 1]
        assert [it["parameters"]["path"][0] for it in x.plan["intentions"]] == ["a", "c"]
        assert x.episode["intent_class"] == whole.episode["intent_class"]       # the targets' roles are kept
    me.sleep()
    assert [r["state"] for r in record.skills(me.db)] == ["active"]


def test_the_history_of_a_resumed_task_keeps_the_role_of_each_target(me):
    out = me.ask(*renaming("old.txt", "new.txt"))
    assert [loop._step_history(s)["role"] for s in out.steps] == ["file"]


def test_a_task_that_already_acted_never_starts_a_skill(me):
    row = me.learn([_pairs(n) for n in range(1, 4)])
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(reflexes=False), me.clock(), by="owner_cli")

    def switch_on(_messages):
        with record.transaction(me.db):
            config.write_row(me.db, config.NervousConfig(), me.clock(), by="owner_cli")
        raise Dies()
    out = me.ask(*_pairs(4), dies_after=1, dying=switch_on)      # the skills are on again when the task comes back
    assert out.outcome == "verified" and not out.fired and me.uses(row) == (0, 0)


@pytest.mark.parametrize("when", ["between", "during"])
def test_a_stop_in_the_middle_of_a_skill_counts_neither_way(me, monkeypatch, when):
    row = me.learn([_pairs(n) for n in range(1, 4)])
    real, seen = loop.Loop.execute, []

    def execute(self, pending):
        seen.append(pending.n)
        if len(seen) == 2 and when == "during":         # cancelled after the step was decided, before it ran
            me.db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (self.task_id,))
        real(self, pending)
        if len(seen) == 1 and when == "between":
            me.db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (self.task_id,))
    monkeypatch.setattr(loop.Loop, "execute", execute)
    out = me.ask(*_pairs(4)[:3], [])
    assert out.fired and out.outcome == "cancelled"
    assert me.uses(row) == (0, 0) and me.skill(row)["live_streak_failed"] == 0


def test_a_skill_cut_off_and_finished_by_the_model_is_neither_credited_nor_learned_from(me, monkeypatch):
    row = me.learn([_pairs(n) for n in range(1, 4)])
    real, seen = skills.resolve, []

    def resolve(selector, p):
        seen.append(selector)
        if len(seen) == 2:
            raise Dies()
        return real(selector, p)
    monkeypatch.setattr(skills, "resolve", resolve)
    said, files, goal, calls = _pairs(4)
    out = me.ask(said, files, goal, calls[1:], dies_after=0)
    assert out.outcome == "verified" and [s["op"] for s in out.steps] == ["move_path"] * 2
    assert me.uses(row) == (0, 0) and out.plan["intentions"] == []


def test_a_skill_that_fails_hands_over_what_it_did(me, monkeypatch):
    row = me.learn([_pairs(n) for n in range(1, 4)])
    real, seen = skills.resolve, []

    def resolve(selector, p):
        seen.append(selector)
        return (False, None) if len(seen) == 2 else real(selector, p)
    monkeypatch.setattr(skills, "resolve", resolve)
    said, files, goal, calls = _pairs(4)
    out = me.ask(said, files, goal, calls[1:])
    assert out.fired and out.outcome == "verified" and me.uses(row) == (0, 1)
    first = next(r for r in out.gateway.requests if r["purpose"] == loop.STEP_PURPOSE)
    told = json.loads(first["messages"][1]["content"])["done_before"]
    assert [(t["how"], t["path"], t["check"]) for t in told] == [("move", "a4.txt", "pass")]


# ---- a use counts only when the task ends verified ---------------------------------------------------------------------

@pytest.mark.parametrize("interface", ["typed", "plan"])
def test_a_use_that_does_not_end_verified_is_not_credited(me, monkeypatch, interface):
    """The skill's steps, its post and the goal all pass, then the coverage check finds a part of the request that
    nothing checked: the task is `unverified`, which is no success of the skill (nor its failure)."""
    for a, b in PAIRS:
        assert (me.ask(*renaming(a, b)) if interface == "typed" else me.ask_plan(*plan_rename(a, b))).outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    monkeypatch.setattr(loop.verify, "uncovered", lambda *_a, **_k: ["a part"])
    said, files, plan, _turns = plan_rename("old.txt", "new.txt")
    out = me.ask_plan(said, files, plan) if interface == "plan" else me.ask(said, files, plan["goal"], [])
    assert out.fired and out.outcome == "unverified" and (me.ws / "new.txt").exists()
    assert me.uses(row) == (0, 0)


# ---- the plan interface: the words and the kind of the names ----------------------------------------------------------

@pytest.mark.parametrize("trained, said, name, rule", [
    ("Create a folder named {}", "Create a file named {}", "letters.txt", "words"),
    ("Create a folder named {}", "Create a file named {}", "letters", "words"),        # no ending: only the words tell
    ("Create {}", "Create {}", "letters.txt", "words"),                      # no word for a folder: nothing is admitted
])
def test_the_plan_interface_makes_no_folder_where_a_file_was_asked(me, trained, said, name, rule):
    """On 05ee925e each of these made a folder and ended `verified`."""
    for x in FOLDERS:
        assert me.ask_plan(*plan_folder(x, trained)).outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    out = me.ask_plan(*plan_folder(name, said)[:3])
    assert not out.fired and not (me.ws / name).is_dir() and me.uses(row) == (0, 0)
    assert out.outcome != "verified" and out.quiet == [("near_match", row["id"], rule)]
    said, files, plan, _turns = plan_folder("letters", trained)
    assert me.ask_plan(said, files, plan).fired is ("folder" in trained)     # a folder asked as before is still its own


# ---- the skill tools ----------------------------------------------------------------------------------------------------

def _offered(out):
    return [t["function"]["name"] for r in out.gateway.requests for t in r.get("tools") or ()
            if t["function"]["name"].startswith("skill_")]


@pytest.mark.parametrize("said, src, dst, offered", [
    ("Rename {} to {}", "old.txt", "new.txt", True),
    ("Sort the lines of {} into {} and remove the first", "old.txt", "new.txt", False),
    ("Rename {} to {}", "old.md", "new.md", False),
])
def test_a_skill_tool_is_offered_only_for_the_words_and_names_it_admits(me, said, src, dst, offered):
    row = me.learn(RENAMES)
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(reflexes=False), me.clock(), by="owner_cli")
    _said, files, plan, turns = plan_rename(src, dst)
    out = me.ask_plan(said.format(src, dst), files, plan, turns)
    assert not out.fired and set(_offered(out)) == ({f"skill_{row['lineage']}"} if offered else set())


def test_a_typed_task_is_offered_no_skill_tool_even_after_a_skill_stopped(me, monkeypatch):
    """The loop then holds the skill's verified intentions; its plan still has none, so nothing matches it."""
    me.learn([_pairs(n) for n in range(1, 4)])
    real, seen, held = skills.resolve, [], []

    def resolve(selector, p):
        seen.append(selector)
        return (False, None) if len(seen) == 2 else real(selector, p)
    monkeypatch.setattr(skills, "resolve", resolve)
    attempt = reflex.attempt

    def attempted(self):
        word = attempt(self)
        self.tried.clear()                              # not merely "already tried"
        held.append((len(self.intentions), reflex.tools(self), reflex.use(self, self.skill_id)["outcome"]))
        return word
    monkeypatch.setattr(reflex, "attempt", attempted)
    said, files, goal, calls = _pairs(4)
    out = me.ask(said, files, goal, calls[1:])
    assert out.outcome == "verified" and held == [(1, [], "not_applicable")] and _offered(out) == []


# ---- no new authority --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("limit, word", [("grant", "risk_above_grant"), ("request", "risk_above_objective")])
def test_a_skill_found_by_the_goal_does_only_what_the_task_may_do(me, limit, word):
    row = me.learn(RENAMES)
    if limit == "grant":
        grants.revoke(me.db, me.grant, me.clock(), by="owner_cli")
        grant(me.db, now=me.clock(), environment="files", scope_value=str(me.ws), risk_max="reversible")
    out = me.ask(*renaming("old.txt", "new.txt")[:3], [], **({"ceiling": "reversible"} if limit == "request" else {}))
    assert out.fired                                                    # it was chosen, and every step was decided
    assert [(s["decision"], s["refusal"], s["result"]) for s in out.steps] == [("refused", word, "not_performed")]
    assert (me.ws / "old.txt").exists() and not (me.ws / "new.txt").exists()
    assert out.outcome != "verified" and me.uses(row)[0] == 0


# ---- what cannot be learned, and what stays as it was ------------------------------------------------------------------

def _as_before(me, *done):
    """The rows of these tasks as a build before this one left them: a typed plan without intentions."""
    for d in done:
        me.db.execute("UPDATE web_tasks SET checkpoint=json_set(checkpoint, '$.plan_body.intentions', json('[]')) "
                      "WHERE id=?", (d.task,))


def test_one_class_that_cannot_be_induced_does_not_stop_the_others(me):
    renamed = [me.ask(*a) for a in RENAMES]
    old = [me.ask(*MAKES[0]) for _ in range(3)]          # the newest, so its class is tried first
    _as_before(me, *old)
    me.sleep()
    (words,) = me.words_of_passes()
    assert [w[2] for w in words] == ["not_inducible", "induced"]
    assert words[0][0] == old[0].episode["intent_class"] and words[1][0] == renamed[0].episode["intent_class"]
    assert "not_inducible" in skills.WORDS
    me.clock.advance(86400)
    me.sleep("cycle-2")
    assert len(me.words_of_passes()) == 1                # the same evidence is not tried again


def test_old_typed_rows_stay_as_they_are_and_do_not_hold_new_ones_back(me):
    old = [me.ask(*a) for a in MAKES]
    _as_before(me, *old)
    me.sleep()
    assert record.skills(me.db) == []
    new = [me.ask(*folder(x)) for x in ("bills", "maps", "songs")]
    assert [d.outcome for d in new] == ["verified"] * 3
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert not {d.episode["id"] for d in old} & set(row["body"]["sources"])
    assert [me.seen(d.task).plan["intentions"] for d in old] == [[]] * 3


def test_a_task_that_did_not_end_verified_keeps_no_calls(me):
    said, files, goal, calls = renaming("old.txt", "new.txt")
    out = me.ask("Rename old.txt to new.txt and tell Anna", files, goal, calls)
    assert out.outcome == "unverified" and out.plan["intentions"] == []


# ---- the stated limits -------------------------------------------------------------------------------------------------

def _many(count, checks):
    names = [f"f{n:02d}" for n in range(count)]
    return "Create the folders " + " ".join(names), [], [there(x) for x in names[:checks]], [make(x) for x in names]


def test_a_goal_of_more_than_four_checks_is_not_looked_up(me):
    row = me.learn(MAKES)
    five = _many(5, 5)
    out = me.ask(*five)
    assert out.quiet == [("limit", None, "goal_size")] and me.uses(row) == (0, 0)
    assert me.ask(*_many(4, 4)).quiet == [] and skills.MAX_GOAL_FOUND == 4


@pytest.mark.parametrize("count, kept", [(11, True), (12, False)])
def test_at_most_eleven_verified_calls_are_kept(me, count, kept):
    names = [f"f{n:02d}" for n in range(count)]
    out = me.ask("Create the folders " + " ".join(names), [], [there(x) for x in names], [make(x) for x in names])
    assert out.outcome == "verified" and len(out.steps) == count and typed.MAX_CALLS == 11
    assert len(out.plan["intentions"]) == (count if kept else 0)
    said = [d["not_kept"] for _k, d in out.events if "not_kept" in d]
    assert said == ([] if kept else ["too_many_calls"])


@pytest.mark.parametrize("environment", ["terminal", "service"])
def test_only_a_files_place_looks_a_skill_up_by_its_goal(me, environment):
    row = me.learn(RENAMES)
    body = dict(row["body"], environment=environment)
    roles = [(s["target"] or {}).get("role") or "none" for s in body["steps"]]
    body["intent_class"] = intent.intent_class(environment, body["verbs"], roles)
    other = skills.propose(me.db, body, me.clock())
    record.move_skill(me.db, other, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, other, me.clock())
    out = me.ask(*renaming("old.txt", "new.txt"))
    percept = skills.seen(me.db, out.episode["initial_digest"])
    plan = {"intentions": [], "goal": GOAL, "objective": "Rename old.txt to new.txt"}
    assert skills.applicable(me.db, environment, percept, plan) is None
    assert skills.quiet(me.db, environment, percept, plan) == [(None, "place")]
    assert skills.applicable(me.db, "files", percept, plan)[0]["id"] == row["id"]


# ---- the pieces --------------------------------------------------------------------------------------------------------

def test_the_masked_words_of_a_request():
    bound = {"p1": "a.txt", "p2": "a.txt.bak"}
    same = skills.masked("Rename a.txt to a.txt.bak", bound)
    assert same == skills.masked("  rename x.md   to y.md. ", {"p1": "x.md", "p2": "y.md"})
    assert same != skills.masked("Rename a.txt.bak to a.txt", bound)
    assert same != skills.masked("Rename the a.txt to a.txt.bak", bound)
    assert same != skills.masked("Rename A.TXT to a.txt.bak", bound)            # another name is not this value
    assert same != skills.masked("Rename a.txt to a.txt.bak?", bound)


def test_a_goal_binds_a_skills_post_both_ways(me):
    body = me.learn(RENAMES)["body"]
    assert skills.goal_bindings(body, list(reversed(GOAL))) == [{"p1": "old.txt", "p2": "new.txt"}]
    assert skills.goal_bindings(body, GOAL[:1]) == [] and skills.goal_bindings(body, GOAL + GOAL[:1]) == []
    assert skills.goal_bindings(body, [exists("new.txt"), absent("../old.txt")]) == []       # the parameter's type
    assert skills.goal_bindings(body, []) == []


# ---- a goal that leaves out a name the request gives (CONTINUAL L27) -----------------------------------------------------

LOCKED = [(f"Make a folder named {name}; then make {path} read-only", [path], [there(name)],
           [make(name), ("set_permissions", {"path": path, "change": "read_only"})])
          for name, path in zip(FOLDERS, ("a.txt", "b.txt", "c.txt"))]


def _never_runs(me, monkeypatch, asks=LOCKED):
    """A skill of that kind in use, as a build before the rule left it."""
    with monkeypatch.context() as before:
        before.setattr(skills, "_unchecked", lambda *_a: False)
        return me.learn(asks)


@pytest.mark.parametrize("asks", [LOCKED, LOOKED], ids=["made read-only", "looked at first"])
def test_a_skill_whose_goal_leaves_out_one_of_its_names_is_not_induced(me, asks):
    done = [me.ask(*a) for a in asks]
    assert [d.outcome for d in done] == ["verified"] * 3
    me.sleep()
    assert record.skills(me.db) == []
    assert [w[2] for (w,) in me.words_of_passes()] == ["goal_incomplete"]


def test_a_skill_whose_goal_names_everything_is_induced_as_before(me):
    row = me.learn(RENAMES)
    assert {p["name"] for p in row["body"]["params"]} == {n for q in row["body"]["post"] for n in predicates.placeholders(q)}
    assert me.ask(*renaming("old.txt", "new.txt")[:3], []).fired


def test_a_skill_in_use_that_can_never_run_is_set_aside_by_its_review(me, monkeypatch):
    row = _never_runs(me, monkeypatch)
    assert not me.ask(*LOCKED[0]).fired
    (due,) = learn.due_reviews(me.db, me.clock())
    assert due["skill"] == row["id"] and [r["trigger_word"] for r in record.reviews(me.db)] == ["evidence_changed"]
    word = learn.review(me.db, due["review"], me.clock(), db_path=me.path, stop=lambda: False, guard=lambda *_a: None)
    assert word == "quarantine" and me.skill(row)["state"] == "quarantined"


def test_a_skill_in_use_that_can_never_run_is_set_aside_by_the_recheck(me, monkeypatch):
    row = _never_runs(me, monkeypatch)
    assert skills.recheck(me.db, me.clock(), [], set()) == 1
    assert (me.skill(row)["state"], me.skill(row)["reason"]) == ("quarantined", "restore")
    assert [r["trigger_word"] for r in record.reviews(me.db, state="due")] == ["restore"]


def test_a_skill_learned_on_the_plan_interface_needs_no_name_in_its_goal(me):
    """There a skill is found by the plan's intentions, which name every parameter."""
    for a, b in PAIRS:
        said, files, plan, turns = plan_rename(a, b)
        assert me.ask_plan(said, files, dict(plan, goal=[exists(b)]), turns).outcome == "verified"
    me.sleep()
    assert [w[2] for (w,) in me.words_of_passes()] == ["induced"]
    (row,) = record.skills(me.db)
    assert {n for q in row["body"]["post"] for n in predicates.placeholders(q)} < {p["name"] for p in row["body"]["params"]}
    assert not skills._unfit(me.db, row)
