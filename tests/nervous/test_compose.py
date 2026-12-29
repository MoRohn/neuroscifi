"""Composites (CONTINUAL, spec 6.1 to 6.3): which skills in use cover a goal, what is refused, the flat pinned body, and
what the learning gate computes of its reach. Nothing here runs one."""
import copy
import json
from types import SimpleNamespace

import pytest

from neuroscifi.instance import learning_gate as gate
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import compose, intent, methods, record, skills, trials

import composekit as kit
from composekit import BUILT, PAIRS, absent, column_of, counted, exists, ini_value, renamed, rows_as_json, sorted_unique, there


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    taught = kit.Taught(learned, tmp_path)
    yield taught
    taught.db.close()


def listing(**files):
    return SimpleNamespace(facts={"files": {k.replace("_", "."): v for k, v in files.items()}})


# ---- cover -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pair", PAIRS)
def test_each_development_pair_is_built_from_the_skills_it_needs_or_refused_by_its_word(me, pair):
    goal, want = PAIRS[pair]
    out = me.compose(goal)
    if isinstance(want, str):
        assert isinstance(out, compose.Refusal) and out.word == want
    else:
        assert isinstance(out, dict), out
        assert (out["schema"], me.names(out)) == ("nsf.nervous.skill/2", want)


@pytest.mark.parametrize("goal", [
    [there("trips"), exists("b.txt")],                                           # (a rename also says what is gone)
    [there("trips")],                                                            # one skill does it: no composite
    [], [there(n) for n in "abcde"],                                             # nothing, and more than four checks
    [there("trips"), {"p": "file_contains", "path": "a.txt", "text": "x"}],
    [there("trips"), {"p": "no_such_check"}]])
def test_a_goal_the_skills_do_not_cover_exactly_is_no_cover(me, goal):
    assert me.compose(goal) == compose.Refusal("no_cover")


def test_another_kind_or_class_of_place_has_no_components(me):
    goal = PAIRS[BUILT[0]][0]
    assert compose.compose(me.db, goal, "web", me.env_class).word == "no_cover"
    assert compose.compose(me.db, goal, "files", "0" * 16).word == "no_cover"


@pytest.mark.parametrize("state", ["rolled_back", "retired"])
def test_only_skills_in_use_are_components(me, state):
    getattr(skills, {"rolled_back": "demote", "retired": "retire"}[state])(me.db, me.named["folder"], me.clock())
    assert me.compose(PAIRS["sorted lines and a new folder"][0]) == compose.Refusal("no_cover")


def test_the_surest_component_comes_first(me):
    rows = [{"id": "a", "lower": 0.8, "created_at": 1}, {"id": "b", "lower": 0.9, "created_at": 2},
            {"id": "c", "lower": None, "created_at": 0}, {"id": "d", "lower": 0.9, "created_at": 1}]
    assert [r["id"] for r in methods.cover(rows)] == ["d", "b", "a", "c"]


# ---- what does not fit together --------------------------------------------------------------------------------------

@pytest.mark.parametrize("goal", [
    [rows_as_json("p.csv", "p.json"), column_of("p.json", "m.txt")],             # json into a reader of csv
    [counted("n.txt", "c.txt"), sorted_unique("c.txt", "s.txt")],                # a number into a reader of lines
    [ini_value("app.ini"), sorted_unique("app.ini", "s.txt")],                   # a settings file into one
    [column_of("p.csv", "m.txt"), rows_as_json("m.txt", "p.json")],              # lines into a reader of csv
    [sorted_unique("a.txt", "b.txt"), sorted_unique("b.txt", "a.txt")],          # a cycle
    [column_of("p.csv", "m.txt"), sorted_unique("p.csv", "s.txt")]])             # one file read as csv and as lines
def test_a_reader_of_one_form_never_follows_a_writer_of_another(me, goal):
    assert me.compose(goal).word == "incompatible"
    assert me.compose(goal[::-1]).word == "incompatible"


@pytest.mark.parametrize("goal", [
    [column_of("p.csv", "m.txt"), sorted_unique("n.txt", "m.txt")],              # two writers of one path
    [*renamed("a.txt", "b.txt"), sorted_unique("n.txt", "./b.txt")],             # the same, one spelled otherwise
    [there("trips"), sorted_unique("n.txt", "trips")],
    [column_of("p.csv", "m.txt"), absent("m.txt")],                              # one removes what the other makes
    [column_of("p.csv", "m.txt"), absent("p.csv")],                              # or what the other's check reads
    [*renamed("a.txt", "b.txt"), absent("a.txt")],                               # gone twice
    [sorted_unique("n.txt", "keep/s.txt"), absent("keep")]])                     # the folder it is made in
def test_conflicting_effects_are_refused(me, goal):
    assert me.compose(goal).word == "conflict"


def test_a_place_that_lacks_what_a_component_needs_is_an_unmet_precondition(me):
    goal = PAIRS["make a folder and rename a file"][0]
    assert me.compose(goal, percept=listing(index_txt="0")) == compose.Refusal("unmet_pre")
    assert isinstance(me.compose(goal, percept=listing(a_txt="0")), dict)


def test_a_file_is_not_moved_into_a_folder_nobody_makes(me):
    goal = [*renamed("a.txt", "trips/a.txt"), absent("x.txt")]
    assert me.compose(goal, percept=listing(a_txt="0", x_txt="0")) == compose.Refusal("unmet_pre")
    assert isinstance(me.compose(goal, percept=listing(a_txt="0", x_txt="0", trips="dir")), dict)


def test_what_makes_a_folder_comes_before_what_goes_into_it_whatever_the_goals_order(me):
    goal = [*renamed("a.txt", "trips/a.txt"), there("trips")]
    assert me.names(me.compose(goal)) == ("folder", "rename")
    assert me.names(me.compose([*renamed("a.txt", "b.txt"), there("trips")])) == ("rename", "folder")


# ---- the body --------------------------------------------------------------------------------------------------------

def test_the_body_is_flat_and_pins_each_component(me):
    body = me.body("make a folder and move a file into it")
    folder, rename = me.row("folder"), me.row("rename")
    assert body["uses"] == [
        {"skill": folder["id"], "lineage": folder["lineage"], "version": folder["version"], "digest": folder["body_digest"],
         "inputs": {"p1": "p1"}, "verbs": [0, 0], "steps": [0, 0], "post": [0, 0]},
        {"skill": rename["id"], "lineage": rename["lineage"], "version": rename["version"], "digest": rename["body_digest"],
         "inputs": {"p1": "p2", "p2": "p3"}, "verbs": [1, 1], "steps": [1, 1], "post": [1, 2]}]
    assert body["params"] == [
        {"name": "p1", "type": "path", "i": 0, "key": "path", "also": [], "under": None},
        {"name": "p2", "type": "path", "i": 1, "key": "path", "also": [], "under": None},
        {"name": "p3", "type": "path", "i": 1, "key": "to", "also": [], "under": "p1"}]
    assert (body["verbs"], [s["op"] for s in body["steps"]]) == (["create", "organize"], ["make_dir", "move_path"])
    assert body["post"] == [{"p": "folder_exists", "path": "{p1}"}, *(
        p for p in ({"p": "file_exists", "path": "{p3}"}, {"p": "file_absent", "path": "{p2}"}))]
    assert body["pre"] == [{"p": "exists", "target": {"name": "{p2}", "role": "file"}}] and body["held"] == []
    lessons = {e for r in (folder, rename) for e in record.skill_sources(me.db, r["id"])}
    assert set(body["sources"]) == lessons and len(lessons) == 6
    assert body["intent_class"] == intent.intent_class("files", ["create", "organize"], ["none", "file"])


def test_a_path_two_components_read_is_one_parameter_and_words_are_never_shared(me):
    body = me.body("the rows as json and a column of one table")
    assert body["params"][0] == {"name": "p1", "type": "path", "i": 0, "key": "path", "also": [[2, "path"]], "under": None}
    plan = {"intentions": [{"parameters": {"path": "p.csv"}}, {"parameters": {"path": "p.json"}},
                           {"parameters": {"path": "p.csv"}}, {"parameters": {"column": "email", "path": "m.txt"}}]}
    assert set(skills.bindings(body, plan).values()) == {"p.csv", "p.json", "email", "m.txt"}
    plan["intentions"][2]["parameters"]["path"] = "other.csv"
    assert skills.bindings(body, plan) is None
    twice = me.compose([counted("a.txt", "b.txt"), counted("c.txt", "d.txt")])          # one word, asked of two files
    assert [p["type"] for p in twice["params"]].count("text") == 2


def test_a_name_is_bound_only_inside_the_folder_it_was_built_for(me):
    body = me.body("make a folder and move a file into it")
    plan = {"intentions": [{"parameters": {"path": "x"}}, {"parameters": {"path": "a.txt", "to": "x/a.txt"}}]}
    assert skills.bindings(body, plan) == {"p1": "x", "p2": "a.txt", "p3": "x/a.txt"}
    plan["intentions"][1]["parameters"]["to"] = "xy/a.txt"
    assert skills.bindings(body, plan) is None


def test_the_lineage_is_of_the_set_of_components_and_never_an_atomic_skills(me):
    body, other = me.body(), me.body("sorted lines and a new folder")
    first = me.proposed(body)
    row = me.row(first)
    assert (row["lineage"], row["version"], row["state"]) == (compose.lineage_of2(body), 1, "proposed")
    turned = me.compose([*renamed("a.txt", "b.txt"), there("trips")])
    assert compose.lineage_of2(dict(turned, intent_class=body["intent_class"])) == row["lineage"]
    assert len({row["lineage"], compose.lineage_of2(other), skills._class_lineage(body)}) == 3
    assert me.proposed(body) is None                                                       # the same body once
    repinned = copy.deepcopy(body)
    repinned["uses"][0]["digest"] = "0" * 64
    assert skills.digest_of(repinned) != skills.digest_of(body)


def _uses(n, **fields):
    def change(body):
        body["uses"][n].update(fields)
    return change


def _param(n, **fields):
    def change(body):
        body["params"][n].update(fields)
    return change


@pytest.mark.parametrize("change", [
    lambda b: b.update(uses=b["uses"][:1]), lambda b: b.update(uses=b["uses"] * 3), lambda b: b.update(uses=[]),
    _uses(0, steps=[0, 1]), _uses(1, steps=[2, 2]), _uses(1, verbs=[0, 1]), _uses(0, post=[0, 1]), _uses(0, inputs={}),
    _uses(0, inputs={"p1": "p9"}), _uses(0, digest="x"), _uses(0, lineage=None), _uses(0, extra=1),
    _param(0, also=[[7, "path"]]), _param(0, also=[[0, "path"]]), _param(0, also=None), _param(0, under="p2"),
    _param(1, under="p9"), lambda b: b.update(held=b["sources"][:1]), lambda b: b.update(environment="web"),
    lambda b: b.update(steps=b["steps"] * 6), lambda b: b.pop("pre"), lambda b: b["params"][0].pop("also"),
    lambda b: b.update(schema="nsf.nervous.skill/1")])
def test_a_body_of_another_shape_is_refused(me, change):
    body = me.body()
    assert skills.check_body(copy.deepcopy(body)) == body
    change(body)
    with pytest.raises(ValidationError):
        skills.check_body(body)


def test_a_pinned_composite_is_accepted_as_schema_2(me):
    row = me.row(me.proposed())
    change = gate.skill_change(me.db, row)
    assert compose.privilege_gained(me.db, row["body"]) == "" and change.widens is False
    assert gate.tier(me.db, change).tier == "automatic"


# ---- privilege -------------------------------------------------------------------------------------------------------

def _step(n, **fields):
    def change(body):
        body["steps"][n].update(fields)
    return change


def _shares_a_word(body):
    """The word counted in one file becomes the name of the file another component writes."""
    word, path = body["params"][1], body["params"][-1]
    assert (word["type"], path["type"]) == ("text", "path")
    body["params"].pop()
    word["also"] = [[path["i"], path["key"]]]
    body.update(json.loads(json.dumps(body).replace("{" + path["name"] + "}", "{" + word["name"] + "}")))
    body["uses"][1]["inputs"] = {k: word["name"] if v == path["name"] else v for k, v in body["uses"][1]["inputs"].items()}


GAINS = {
    "operation": ("make a folder and rename a file", _step(1, op="write_file")),
    "how": ("make a folder and rename a file", _step(1, how="write")),
    "value": ("make a folder and rename a file", _step(1, value={"secret": "TOKEN"})),
    "a key": ("make a folder and rename a file", _step(1, value={"key": "Enter"})),
    "derived": ("sorted lines and a new folder", _step(1, value={"derived": "rows_as_json"})),
    "literal": ("make a folder and rename a file", _step(1, target={"role": "file", "name": "secret.txt"})),
    "literal expected": ("make a folder and rename a file",
                         lambda b: b["steps"][1]["expect"].append({"p": "file_absent", "path": "etc/x"})),
    "literal promised": ("make a folder and rename a file", lambda b: b["post"][0].update(path="elsewhere")),
    "effect": ("make a folder and rename a file", lambda b: b["post"][2].update(path="{p1}")),
    "step": ("make a folder and rename a file", lambda b: b["steps"][1]["expect"].pop()),
    "precondition": ("make a folder and rename a file", lambda b: b.update(pre=[])),
    "feeds": ("words", _shares_a_word),
    "unresolved": ("make a folder and rename a file", _uses(0, digest="0" * 64)),
    "malformed": ("make a folder and rename a file", _uses(0, inputs={})),
    "a path outside": ("make a folder and rename a file",
                       lambda b: b["steps"][1]["expect"].append({"p": "file_absent", "path": "/etc/x"}))}
WORD = {"how": "operation", "a key": "value", "derived": "value", "literal expected": "literal",
        "literal promised": "literal", "a path outside": "malformed"}


@pytest.mark.parametrize("gain", GAINS)
def test_a_composite_that_gains_a_privilege_is_never_promoted(me, gain):
    pair, change = GAINS[gain]
    body = me.compose([counted("n.txt", "c.txt"), *renamed("a.txt", "b.txt")]) if pair == "words" else me.body(pair)
    body = copy.deepcopy(body)
    change(body)
    assert compose.privilege_gained(me.db, body) == WORD.get(gain, gain)
    row = me.row(me.proposed()) | {"body": body}
    assert gate.skill_change(me.db, row).widens is True
    assert gate.tier(me.db, gate.skill_change(me.db, row)) == gate.Decision("never", "widens")


@pytest.mark.parametrize("other", [{"env_class": "0" * 16}, {"environment": "terminal"}])
def test_a_component_of_another_kind_of_place_gains_a_privilege(me, monkeypatch, other):
    body, real = me.body(), compose.pinned
    monkeypatch.setattr(compose, "pinned", lambda db, pin: real(db, pin) | (
        other if pin["skill"] == me.named["folder"] else {}))
    assert compose.privilege_gained(me.db, body) == "place"


def test_a_component_not_drawn_from_this_machine_is_refused(me, monkeypatch):
    body, real = me.body(), skills.home_only
    monkeypatch.setattr(skills, "home_only", lambda db, row: row["id"] != me.named["folder"] and real(db, row))
    assert compose.privilege_gained(me.db, body) == "not_home"
    assert me.compose(PAIRS["make a folder and rename a file"][0]) == compose.Refusal("privilege", "not_home")


def test_a_widened_composite_with_passed_trials_is_not_put_in_use(me, monkeypatch):
    word, row = me.tried()
    assert word == "eligible"
    monkeypatch.setattr(compose, "privilege_gained", lambda db, body: "operation")
    with pytest.raises(Conflict, match="^widens:"):
        skills.promote(me.db, row["id"], me.clock(), by="validated", cfg=kit.CFG)
    assert me.row(row["id"])["state"] == "eligible"


def test_atomic_bodies_are_read_as_before(me):
    row = me.row("rename")
    assert gate.skill_change(me.db, row).widens is False and "also" not in str(row["body"]["params"])
    with pytest.raises(ValidationError):
        skills.check_body(dict(row["body"], uses=[{"skill": row["id"]}]))
    assert len(trials._bases(me.db, row["body"])) == 3
