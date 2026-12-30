"""Which typed requests a composite in use is used for (CONTINUAL, spec 6.6): only one whose whole goal is its components'
and whose every clause is in words its component was learned from; and only while the gate allows it. Anything else is the
model's, as before. The setting for Rest is off throughout."""
import json

import pytest

from neuroscifi.instance import learning_gate as gate, store
from neuroscifi.nervous import compose, record, skills
from neuroscifi.rest import config as rest

import composekit as kit
from composekit import KEEP, column_of, ini_value, renamed, rows_as_json, swap, trip
from nervous_typedkit import absent, exists, make, move, there, write

TABLE = "name,email\nAnn,ann@example.org\nBo,bo@example.org\n"


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    yield asked
    asked.db.close()


def carried(me, whole, ask):
    said, files, goal, _calls = ask
    out = me.ask(said, files, goal, [])                     # the scripted model has no call to offer
    assert (out.outcome, out.fired, out.episode["skill_id"]) == ("verified", True, whole["id"]), out.events
    assert out.calls == 1                                   # the goal; none for a step
    return out


def by_the_model(me, ask, quiet=None):
    before = [(r["id"], r["state"], r["live_passed"], r["live_failed"]) for r in record.skills(me.db)]
    out = me.ask(*ask)
    assert (out.outcome, out.fired, out.episode["skill_id"]) == ("verified", False, None), out.events
    assert out.calls > 1 and [(r["id"], r["state"], r["live_passed"], r["live_failed"]) for r in record.skills(me.db)] == before
    if quiet is not None:
        assert out.quiet == quiet
    return out


# ---- what it is used for -----------------------------------------------------------------------------------------------

def test_a_request_two_skills_do_together_takes_one_model_call_with_rest_off(me):
    assert not rest.load(me.db).config.enabled
    model = by_the_model(me, trip())
    assert model.calls == 4                                 # its goal, two steps, and the end
    whole = me.in_use()
    out = carried(me, whole, trip())
    assert (me.ws / "trips").is_dir() and me.texts() == {"b.txt": "one\n", "index.txt": "index.txt\n", **KEEP}
    assert [(s["op"], s["verdict"]) for s in out.steps] == [("make_dir", "pass"), ("move_path", "pass")]


@pytest.mark.parametrize("said", [
    "Create a folder named trips and rename a.txt to b.txt", "Rename a.txt to b.txt and create a folder named trips.",
    "create a folder named trips, then rename a.txt to b.txt", "Create a folder named trips; Rename a.txt to b.txt"])
def test_the_clauses_may_stand_in_any_order_with_any_join(me, said):
    carried(me, me.in_use(), trip(said))


@pytest.mark.parametrize("pair, said, files, made", [
    ("the rows as json and a column of one table",
     "Write the rows of t.csv as JSON into t.json and extract the email column of t.csv into m.txt", {"t.csv": TABLE},
     {"m.txt": "ann@example.org\nbo@example.org\n"}),
    ("a setting and a rename", "Set port in the [server] section of s.ini to 91, then rename u.txt to v.txt",
     {"s.ini": "[server]\nport = 80\n", "u.txt": "u\n"}, {"s.ini": "[server]\nport = 91\n", "v.txt": "u\n"})])
def test_composites_that_write_are_used_on_other_names(me, pair, said, files, made):
    goal = {"t.csv": [rows_as_json("t.csv", "t.json"), column_of("t.csv", "m.txt")],
            "s.ini": [ini_value("s.ini", "91"), *renamed("u.txt", "v.txt")]}[next(iter(files))]
    carried(me, me.in_use(me.body(pair)), (said, {**files, **KEEP}, goal, []))
    assert made.items() <= me.texts().items()


def test_a_file_moved_into_the_folder_made_on_the_way(me):
    whole = me.in_use(me.body("make a folder and move a file into it"))
    carried(me, whole, trip("Create a folder named x and rename q.txt to x/q.txt", "x", "q.txt", "x/q.txt"))
    # the same words for a file that stays outside: that is not the procedure that was tried
    by_the_model(me, trip(), [])


def test_a_path_in_the_folder_made_is_not_for_a_composite_tried_apart(me):
    me.in_use()
    by_the_model(me, trip("Create a folder named x and rename q.txt to x/q.txt", "x", "q.txt", "x/q.txt"), [])


def test_three_skills_and_every_one_of_them_asked_for(me):
    goal = [there("trips"), absent("x.txt"), *renamed("a.txt", "b.txt")]
    whole = me.in_use(me.compose(goal))
    files, calls = {"a.txt": "one\n", "x.txt": "two\n", **KEEP}, swap("")[3]
    assert len(whole["body"]["uses"]) == 3
    carried(me, whole, ("Delete x.txt, rename a.txt to b.txt and create a folder named trips", files, goal, []))
    out = me.ask("Create a folder named trips and rename a.txt to b.txt", files, goal, [make("trips"), calls[1]])
    assert not out.fired and out.quiet == [("near_match", whole["id"], "words")]        # nothing asks for the removal


# ---- two ways to read one goal ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["Delete x.txt and rename a.txt to b.txt", "Rename a.txt to b.txt, then delete x.txt"])
def test_the_words_settle_which_file_became_which(me, said):
    whole = me.in_use(me.body("delete a file and rename another"))
    assert len(skills.goal_bindings(whole["body"], swap(said)[2])) == 2     # the goal alone does not
    carried(me, whole, swap(said))
    assert me.texts() == {"b.txt": "one\n", "index.txt": "index.txt\n", **KEEP}


def test_the_other_reading_is_taken_when_the_words_say_it(me):
    whole = me.in_use(me.body("delete a file and rename another"))
    carried(me, whole, swap("Delete a.txt and rename x.txt to b.txt"))
    assert me.texts()["b.txt"] == "two\n"


@pytest.mark.parametrize("said", ["Rename one of a.txt and x.txt to b.txt and delete the other",
                                  "Rename a.txt to b.txt and delete the other file, x.txt"])
def test_words_that_do_not_say_which_leave_it_to_the_model(me, said):
    whole = me.in_use(me.body("delete a file and rename another"))
    out = me.ask(*swap(said))
    assert not out.fired and out.quiet == [("near_match", whole["id"], "words")] and me.texts()["b.txt"] == "one\n"


def test_two_readings_that_both_hold_use_none(me, monkeypatch):
    whole = me.in_use(me.body("delete a file and rename another"))
    monkeypatch.setattr(skills, "_worded", lambda *a: True)
    monkeypatch.setattr(skills, "plan_said", lambda *a: {"intentions": []})
    by_the_model(me, swap("Delete x.txt and rename a.txt to b.txt"), [("near_match", whole["id"], "ambiguous")])


# ---- requests near one ------------------------------------------------------------------------------------------------

NEAR = {
    "a word more": ("Create a folder named trips and carefully rename a.txt to b.txt", [], [], "words"),
    "other words": ("Make a folder called trips and rename a.txt to b.txt", [], [], "words"),
    "a file, not a folder": ("Create a file named trips and rename a.txt to b.txt", [], [], "words"),
    "no join": ("Create a folder named trips. Rename a.txt to b.txt", [], [], "words"),
    "a clause no check is about": ("Create a folder named trips and rename a.txt to b.txt and open it", [], [], "words"),
    "a third clause": ("Create a folder named trips and rename a.txt to b.txt and leave index.txt", [], [], "words"),
    "the other way round": ("Create a folder named trips and rename b.txt to a.txt", [], [], "words"),
    "one more check": ("Create a folder named trips and rename a.txt to b.txt", [exists("index.txt")], [], None),
    "one more thing to do": ("Create a folder named trips and rename a.txt to b.txt and create a file named c.txt",
                             [exists("c.txt")], [write("c.txt", "c\n")], None)}


@pytest.mark.parametrize("name", NEAR)
def test_a_request_near_one_is_left_to_the_model(me, name):
    whole = me.in_use()
    said, more, calls, rule = NEAR[name]
    _said, files, goal, done = trip()
    out = me.ask(said, files, goal + more, done + calls)
    assert not out.fired and [s["op"] for s in out.steps][:2] == ["make_dir", "move_path"]
    assert out.quiet == ([] if rule is None else [("near_match", whole["id"], rule)])
    assert (me.row(whole["id"])["live_passed"], me.row(whole["id"])["live_failed"]) == (0, 0)


def test_a_goal_that_leaves_a_check_out_is_not_covered(me):
    me.in_use()
    said, files, goal, calls = trip()
    assert not me.ask(said, files, goal[:2], calls).fired


def test_words_no_check_answers_for_hold_it_back(me, monkeypatch):
    """The coverage check stands on its own: words the lessons had, but no check covers."""
    from neuroscifi.nervous import verify
    whole, real = me.in_use(), verify.uncovered
    monkeypatch.setattr(verify, "uncovered", lambda objective, passed, **kw: real(objective, [], **kw) or ["trips"])
    out = me.ask(*trip())
    assert not out.fired and out.quiet == [("near_match", whole["id"], "words")]


@pytest.mark.parametrize("files, folder, src, dst, rule", [
    ({"a.csv": "k\n"}, "trips", "a.csv", "b.csv", "shape"),                 # its lessons renamed texts
    ({"a.txt": "one\n"}, "keep", "a.txt", "b.txt", None)])                  # the folder is there already
def test_a_place_or_a_name_that_is_not_as_in_the_lessons(me, files, folder, src, dst, rule):
    whole = me.in_use()
    said = f"Create a folder named {folder} and rename {src} to {dst}"
    out = me.ask(said, {**files, **KEEP}, [there(folder), *renamed(src, dst)], [move(src, dst)])
    assert not out.fired and out.quiet == ([] if rule is None else [("near_match", whole["id"], rule)])


def test_a_single_skill_goes_before_a_composite_and_one_in_doubt_leaves_neither(me, monkeypatch):
    me.in_use()
    seen = []
    monkeypatch.setattr(compose, "fitting", lambda *a, **kw: seen.append(1) or (None, []))
    one = me.ask("Rename a.txt to b.txt", {"a.txt": "one\n", **KEEP}, renamed("a.txt", "b.txt"), [])
    assert one.fired and one.episode["skill_id"] == me.named["rename"] and seen == []
    monkeypatch.setattr(skills, "quiet", lambda *a, **kw: [(me.named["rename"], "ambiguous")])
    assert not me.ask(*trip()).fired and seen == []


# ---- the gate is asked first --------------------------------------------------------------------------------------------

def undone(me, whole):
    gate.undo(me.db, whole["id"], me.clock())


def part_undone(me, whole):
    gate.undo(me.db, me.named["rename"], me.clock())
    assert me.row(whole["id"])["state"] == "quarantined"            # it left use with its part


def part_refused(me, whole):
    with store.write(me.db):
        gate.refuse(me.db, f"skill.{me.row('rename')['lineage']}")
    assert me.row(whole["id"])["state"] == "active"                 # its row does not say so


def part_set_aside(me, whole):
    skills.demote(me.db, me.named["folder"], me.clock(), reason="live_failure")
    assert me.row(whole["id"])["state"] == "quarantined"


def part_moved(me, whole):
    record.move_skill(me.db, me.named["folder"], "active", "quarantined", "review", me.clock())
    assert me.row(whole["id"])["state"] == "active"                 # its row does not say so


def set_aside(me, whole):
    skills.demote(me.db, whole["id"], me.clock(), reason="live_failure")


def part_replaced(me, _whole):
    body = json.loads(json.dumps(me.row("folder")["body"]))
    body["steps"][0]["expect"] = []
    newer = skills.propose(me.db, body, me.clock(), lineage=me.row("folder")["lineage"])
    record.move_skill(me.db, newer, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, newer, me.clock())


def pin_unresolved(me, _whole):
    me.sql("UPDATE nervous_skills SET state='retired', reason='source_forgotten', body=NULL WHERE id=?", me.named["folder"])


def without_trials(me, whole):
    me.sql("DELETE FROM nervous_trials WHERE skill_id=?", whole["id"])


def part_without_trials(me, _whole):
    me.sql("DELETE FROM nervous_trials WHERE skill_id=?", me.named["rename"])


@pytest.mark.parametrize("lost", [undone, part_undone, part_refused, part_set_aside, part_moved, set_aside,
                                  part_replaced, pin_unresolved, without_trials, part_without_trials])
def test_a_composite_that_no_longer_stands_is_not_used(me, lost):
    whole = me.in_use()
    carried(me, whole, trip())
    lost(me, whole)
    by_the_model(me, trip(), [])


def test_a_composite_that_waits_for_its_trials_is_not_used(me):
    me.tried()
    by_the_model(me, trip(), [])


def test_undone_by_the_owner_it_stays_so(me):
    whole = me.in_use()
    undone(me, whole)
    me.sleep("cycle-9")
    by_the_model(me, trip(), [])


# ---- what holds it back shows ------------------------------------------------------------------------------------------

def test_the_event_of_a_near_match_holds_no_word_of_the_request(me):
    whole = me.in_use()
    out = me.ask(NEAR["other words"][0], *trip()[1:])
    assert [d for _k, d in out.events if d.get("phase") == "reflex"] == [
        {"phase": "reflex", "quiet": "near_match", "skill": whole["id"], "rule": "words"}]


def test_the_plan_interface_is_given_no_composite(me):
    """By a plan of the composite's own verbs, too."""
    whole = me.in_use()
    base = compose.bases(me.db, whole["body"])[0]
    assert skills.applicable(me.db, "files", None if not base else skills.Seen(
        {"env": {"class": me.env_class}, "facts": {"files": base["files"]}, "entities": []}), base["plan"]) is None


# ---- what a study's arm leaves out -----------------------------------------------------------------------------------------

def test_each_switch_leaves_out_its_own_and_nothing_else(me):
    whole = me.in_use()
    one = "Rename a.txt to b.txt", {"a.txt": "one\n", **KEEP}, renamed("a.txt", "b.txt"), [move("a.txt", "b.txt")]

    def fired(*off):
        return tuple(me.ask(*ask, ablate=off).episode["skill_id"] for ask in (trip(), one))
    atomic = me.named["rename"]
    assert fired() == (whole["id"], atomic)
    assert fired("composites") == (None, atomic)
    assert fired("typed_skills") == (whole["id"], None)
    assert fired("composites", "typed_skills") == (None, None)
    assert fired("anticipation", "discovery") == (whole["id"], atomic)
    assert fired(whole["lineage"]) == (None, atomic)
    assert fired(me.row("rename")["lineage"]) == (None, None)       # the skill, and what is built on it
    assert fired(me.row("folder")["lineage"]) == (None, atomic)


def test_the_switch_is_refused_on_the_live_profile_before_anything_is_written(me, monkeypatch, tmp_path):
    from nervous_loopkit import act_task, run
    from neuroscifi.instance import scratch
    from neuroscifi.instance.errors import ValidationError
    task_id = act_task(me.db, trip()[0])
    monkeypatch.setattr(scratch, "_own", lambda: [str(tmp_path).casefold()])
    before = me.db.total_changes
    with pytest.raises(ValidationError, match="own profile"):
        run(me.db, me.path, task_id, None, clock=me.clock, ablate=("composites",))
    assert me.db.total_changes == before
