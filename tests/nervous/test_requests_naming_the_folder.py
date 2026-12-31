"""Requests that name the allowed folder itself ("in the garden folder", its whole path): carried out inside it, never
in a second folder of the same name that the model's path made, and never "checked" when the place is not certain
(nervous/placed.py). A scripted model writes the paths the real one wrote on 2026-12-31."""
import json
import os

import pytest

from nervous_loopkit import Scripted, T0, act, act_task, call, events, grant, handle, individual, rows, run
from neuroscifi.nervous import intent, loop, placed, record
from neuroscifi.nervous.policy import ORIGINAL, Policy
from neuroscifi.webcortex import state

TYPED = Policy(interface="typed")
DONE = [call("done", outcome="completed", say="Done.")]
ROOT = "/x/p/garden"
FLAT = {"plan.txt": "h", "shed": "dir"}
SAME = FLAT | {"garden": "dir", "garden/plan.txt": "h"}


@pytest.fixture
def garden(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "p" / "garden"
    (ws / "shed").mkdir(parents=True)
    (ws / "plan.txt").write_text("water on Monday\n")
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    try:
        yield db, path, ws
    finally:
        db.close()


def ask(world, said, goal, calls, **task):
    db, path, ws = world
    task_id = act_task(db, said, **task)
    gateway = Scripted({"goal": goal}, [[call(name, **arguments)] for name, arguments in calls] + [DONE, DONE])
    run(db, path, task_id, gateway, policy=TYPED)
    task = state.task(db, task_id)
    return task["result"]["action"], gateway, task


def tree(ws):
    return sorted(str(p.relative_to(ws)) for p in ws.rglob("*"))


def make(path):
    return "make_folder", {"path": path}


def move(src, dst):
    return "move_file", {"from": src, "to": dst}


def there(path):
    return {"p": "folder_exists", "path": path}


def moved(src, dst):
    return {"p": "moved", "from": src, "to": dst}


# ---- the rule, on words alone ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said, listing, how, paths", [
    ("Make a folder called x in folder garden.", FLAT, "place", {"garden/x": "x", "x": "x", "garden": "."}),
    ("In the Garden folder, rename plan.txt to b.txt.", FLAT, "place", {"Garden/plan.txt": "plan.txt"}),
    ("Rename plan.txt to b.txt.", FLAT, "place", {"garden/b.txt": "b.txt", "shed/garden/b.txt": None}),
    ("Rename plan.txt in garden to b.txt.", SAME, "unclear", {"garden/plan.txt": None, "plan.txt": "plan.txt"}),
    ("Rename plan.txt to b.txt.", SAME, "unsaid", {"garden/plan.txt": None, "plan.txt": "plan.txt"}),
    ("Rename /x/p/garden/plan.txt to b.txt.", SAME, "place", {"garden/plan.txt": "plan.txt"}),
    ("Make a folder called x in /x/p/garden/garden.", SAME, "inner", {"garden/x": "garden/x"}),
    ("Make a folder called x in garden/garden.", SAME, "inner", {"garden/garden/x": "garden/x"}),
    ("Make a folder called x in the garden folder in garden.", SAME, "inner", {"garden/x": "garden/x"}),
    ("Make a folder called garden in the garden folder.", FLAT, "inner", {"garden": "garden",
                                                                          "garden/garden": "garden"}),
    ("Rename shed to garden.", FLAT, "inner", {"garden": "garden"}),
    ("Rename garden/plan.txt to garden/b.txt.", FLAT, "place", {"garden/b.txt": "b.txt"}),
    ("Make a folder x in the garden folder in shed.", FLAT | {"shed/garden": "dir"}, "unclear", {"garden/x": None}),
    ("Make a folder x in garden/garden.", SAME | {"garden/garden": "dir"}, "unclear", {"garden/garden/x": None}),
])
def test_the_words_decide_what_the_folders_own_name_means(said, listing, how, paths):
    found = placed.read(said, "garden", [ROOT], listing)
    assert found.how == how, found
    assert {p: found.at(p) for p in paths} == paths


def test_a_path_the_request_writes_whole_is_read_as_a_path_in_the_folder():
    one = placed.read("Rename /x/p/garden/plan.txt to /x/p/garden/b.txt.", "garden", [ROOT], FLAT)
    assert one.words == "Rename plan.txt to b.txt." and one.outside == ()
    assert placed.read("In /x/p/garden, make a folder x.", "garden", [ROOT], FLAT).words == "In garden, make a folder x."
    for untouched in ('Write "/x/p/garden/plan.txt" into b.txt.', "Move /x/p/garden/../kitchen/a.txt here.",
                      "Move /x/p/garden-old/a.txt here.", "Move /x/p/garden.bak/a.txt here."):
        found = placed.read(untouched, "garden", [ROOT], FLAT)
        assert found.words == untouched, untouched
        assert found.outside or '"' in untouched, untouched


def test_reading_a_path_never_takes_it_out_of_the_folder():
    """Only a leading part is ever taken off a path with no "..", so the result is the path or its tail."""
    for said, listing in (("in garden", FLAT), ("in garden", SAME), ("in garden/garden", SAME), ("x", SAME)):
        found = placed.read(said, "garden", [ROOT], listing)
        for path in ("a", "garden", "garden/a", "garden/garden/a", "shed/garden/a", "kitchen/a", "Garden/a/b"):
            out = found.at(path)
            assert out is None or out == "." or path.endswith(out) and not out.startswith("/") and ".." not in out
        goal = found.goal({"p": "file_exists", "path": "garden/../../kitchen/a"}, lambda _p: None)
        assert goal["path"] == "garden/../../kitchen/a"               # left as written: the grammar refuses it


# ---- carried out where the request says --------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["Make a new folder called receipts in folder garden.",
                                  "Make a new folder called receipts in the garden folder.",
                                  "Make a new folder called receipts in garden.",
                                  "In the garden folder, make a folder called receipts."])
def test_a_folder_asked_for_in_the_allowed_folder_is_made_in_it_and_not_in_a_second_one(garden, said):
    """The three of 2026-12-31 that ended "verified" with garden/garden/receipts made."""
    action, gateway, task = ask(garden, said, [there("garden/receipts")], [make("garden/receipts")])
    assert tree(garden[2]) == ["plan.txt", "receipts", "shed"]
    assert action["outcome"] == "verified", task["result"]
    assert [c["subject"] for c in action["checked"]] == ["receipts"]


def test_a_file_named_with_the_folders_own_name_first_is_found(garden):
    """The ten of 2026-12-31 that were refused: "garden/plan.txt" was not found in garden."""
    action, _gateway, task = ask(garden, "Rename plan.txt in folder garden to monday.txt.",
                                 [moved("garden/plan.txt", "garden/monday.txt")],
                                 [move("garden/plan.txt", "garden/monday.txt")])
    assert action["outcome"] == "verified", task["result"]
    assert tree(garden[2]) == ["monday.txt", "shed"]


def test_a_move_to_the_allowed_folder_itself_keeps_the_files_name(garden):
    ws = garden[2]
    (ws / "shed" / "stock.txt").write_text("paint\n")
    action, _gateway, task = ask(garden, "Move stock.txt from the shed to garden.",
                                 [moved("shed/stock.txt", "garden")], [move("shed/stock.txt", "garden")])
    assert action["outcome"] == "verified", task["result"]
    assert (ws / "stock.txt").read_text() == "paint\n" and not (ws / "garden").exists()


def test_a_request_with_the_folders_whole_path_is_carried_out_and_checked(garden):
    """0 of 7 such requests ended verified before."""
    ws = garden[2]
    action, _gateway, task = ask(garden, f"Rename {ws}/plan.txt to {ws}/monday.txt.",
                                 [moved(f"{ws}/plan.txt", f"{ws}/monday.txt")],
                                 [move(f"{ws}/plan.txt", f"{ws}/monday.txt")])
    assert action["outcome"] == "verified", task["result"]
    action, _gateway, task = ask(garden, f"In {ws}, make a folder named archive.", [there("garden/archive")],
                                 [make("archive")])
    assert action["outcome"] == "verified", task["result"]
    assert tree(ws) == ["archive", "monday.txt", "shed"]


def test_the_models_are_told_the_folders_name_and_that_paths_start_inside_it(garden):
    _action, gateway, _task = ask(garden, "Make a folder called x in garden.", [there("x")], [make("x")])
    note = loop.PLACE_NOTE.replace("NAME", "garden")
    for request in gateway.requests[:2]:                    # the check proposal and the first step
        assert json.loads(request["messages"][1]["content"])["place"]["paths"] == note
    assert "water on Monday" not in json.dumps(gateway.requests[0]["messages"])


def test_the_plan_interface_reads_the_folders_name_the_same_way(garden):
    db, path, ws = garden
    task_id = act_task(db, "Rename plan.txt in garden to monday.txt")
    plan = {"intentions": [{"verb": "organize", "object": "garden/plan.txt", "expect": [],
                            "parameters": {"path": "garden/plan.txt", "to": "garden/monday.txt"}}],
            "goal": [moved("garden/plan.txt", "garden/monday.txt")]}
    gateway = Scripted(plan, [lambda m: [act(0, "move", handle(m, "plan.txt"))], [call("finish", summary="done")]])
    out = run(db, path, task_id, gateway, policy=ORIGINAL)
    assert out["result"]["action"]["outcome"] == "verified", events(db, task_id)
    assert tree(ws) == ["monday.txt", "shed"]
    assert loop.PLACE_NOTE.replace("NAME", "garden") in gateway.requests[0]["messages"][0]["content"]


# ---- a second folder of the same name ----------------------------------------------------------------------------------

def test_two_folders_of_one_name_and_words_that_do_not_say_which_end_in_a_question(garden):
    db, _path, ws = garden
    (ws / "garden").mkdir()
    (ws / "garden" / "plan.txt").write_text("the other plan\n")
    before = tree(ws)
    action, gateway, _task = ask(garden, "Rename plan.txt in the garden folder to monday.txt.",
                                 [moved("plan.txt", "monday.txt")], [move("plan.txt", "monday.txt")])
    assert (action["outcome"], action["reason"]) == ("refused", "place_unclear")
    assert tree(ws) == before and gateway.requests == []            # nothing done, and no model asked to guess
    (question,) = rows(db, "pending")
    assert "holds another folder of the same name" in question["question"]


def test_the_requests_words_choose_between_two_folders_of_one_name(garden):
    ws = garden[2]
    (ws / "garden").mkdir()
    action, _gateway, task = ask(garden, "Make a folder called x in the garden folder inside garden.",
                                 [there("garden/x")], [make("garden/x")])
    assert action["outcome"] == "verified" and (ws / "garden" / "x").is_dir(), task["result"]
    action, _gateway, task = ask(garden, f"Make a folder called y in {ws}.", [there("garden/y")], [make("garden/y")])
    assert action["outcome"] == "verified" and (ws / "y").is_dir() and not (ws / "garden" / "y").exists(), task["result"]
    action, _gateway, task = ask(garden, "Make a folder called z in the garden folder inside garden.",
                                 [there("z")], [make("z")])         # the wrong one of the two
    assert action["outcome"] == "unverified", task["result"]


def test_a_new_folder_of_the_same_name_is_made_when_asked_for(garden):
    action, _gateway, task = ask(garden, "Make a folder called garden in the garden folder.", [there("garden")],
                                 [make("garden")])
    assert action["outcome"] == "verified" and tree(garden[2]) == ["garden", "plan.txt", "shed"], task["result"]


def test_what_goes_in_a_new_folder_of_the_same_name_is_not_said_to_be_checked(garden):
    """"write note.txt in garden, and make a folder called garden": `garden/note.txt` may be either one."""
    action, _gateway, task = ask(garden, "Write hello into note.txt in garden and make a folder called garden there.", [
        {"p": "same_text", "path": "garden/note.txt", "text": "hello"}, there("garden")],
        [("write_file", {"path": "garden/note.txt", "content": "hello"})])
    assert action["outcome"] == "unverified", task["result"]


# ---- never "checked" by construction -----------------------------------------------------------------------------------

def test_a_result_in_a_second_folder_is_never_checked_even_when_no_path_was_corrected(garden, monkeypatch):
    """The last gate alone: with the reading of paths switched off, the model's wrong path is made and its check holds,
    and the task still does not end verified."""
    monkeypatch.setattr(placed.Placed, "at", lambda self, path, looks=False: path)
    monkeypatch.setattr(placed.Placed, "goal", lambda self, pred, inside: pred)
    monkeypatch.setattr(placed.Placed, "fault", lambda self, pred: None)
    action, _gateway, task = ask(garden, "Make a new folder called receipts in folder garden.",
                                 [there("garden/receipts")], [make("garden/receipts")])
    assert (garden[2] / "garden" / "receipts").is_dir()
    assert action["outcome"] == "unverified", task["result"]


@pytest.mark.parametrize("said, outcome", [
    ("Make a folder called receipts in the kitchen folder.", "unverified"),     # `kitchen` is no folder of the place
    ("Make a folder called receipts in kitchen.", "unverified"),
    ("Put a folder called receipts into the kitchen folder.", "unverified"),
    ("Put a folder called receipts into kitchen.", "verified"),                 # a destination it may have to make
    ("Make a folder called receipts in a new folder kitchen.", "verified"),
    ("Make a folder called kitchen and a folder called receipts in it.", "verified"),
    ("Make the folders kitchen and kitchen/receipts.", "verified")])
def test_a_folder_the_request_takes_to_be_there_and_was_not_is_never_checked(garden, said, outcome):
    action, _gateway, task = ask(garden, said, [there("kitchen/receipts")], [make("kitchen/receipts")])
    assert (garden[2] / "kitchen" / "receipts").is_dir() and action["outcome"] == outcome, task["result"]


def test_a_result_for_a_path_outside_the_allowed_folder_is_never_checked(garden, tmp_path):
    other = tmp_path / "p" / "kitchen"
    other.mkdir()
    said = f"Make a folder called x in {other}."
    action, _gateway, task = ask(garden, said, [there(str(other).lstrip("/") + "/x")],
                                 [make(str(other).lstrip("/") + "/x")])
    assert action["outcome"] != "verified" and list(other.iterdir()) == [], task["result"]


def test_a_text_the_request_writes_as_a_whole_path_is_not_checked_as_a_short_one(garden):
    ws = garden[2]
    action, _gateway, task = ask(garden, f"Write {ws}/plan.txt into index.txt.",
                                 [{"p": "same_text", "path": "index.txt", "text": "plan.txt"}],
                                 [("write_file", {"path": "index.txt", "content": "plan.txt"})])
    assert action["outcome"] != "verified", task["result"]


# ---- the boundaries stay ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["../kitchen/x", "garden/../../kitchen/x", "/etc/x", "garden/out/x", "KITCHEN/x"])
def test_no_reading_of_a_path_reaches_outside_the_allowed_folder(garden, tmp_path, path):
    ws, other = garden[2], tmp_path / "p" / "kitchen"
    other.mkdir()
    os.symlink(other, ws / "out")
    path = path.replace("KITCHEN", str(other))
    action, _gateway, task = ask(garden, "Make a folder called x in garden, in kitchen or in out.", [there("x")],
                                 [make(path)])
    assert list(other.iterdir()) == [] and not os.path.exists("/etc/x")
    assert action["outcome"] != "verified" and tree(ws) == ["out", "plan.txt", "shed"], task["result"]


def test_a_link_with_the_folders_own_name_is_not_followed_out(garden, tmp_path):
    ws, other = garden[2], tmp_path / "p" / "kitchen"
    other.mkdir()
    os.symlink(other, ws / "garden")
    action, _gateway, _task = ask(garden, "Make a folder called x in the garden folder.", [there("garden/x")],
                                  [make("garden/x")])
    assert action["reason"] == "place_unclear" and list(other.iterdir()) == []


def test_a_missing_file_is_still_refused_and_no_other_file_is_taken_for_it(garden):
    ws = garden[2]
    (ws / "shed" / "plans.txt").write_text("other\n")
    before = tree(ws)
    action, _gateway, task = ask(garden, "Rename list.txt in the garden folder to monday.txt.",
                                 [moved("garden/list.txt", "garden/monday.txt")],
                                 [move("shed/plans.txt", "garden/monday.txt")])
    assert (action["outcome"], action["reason"]) == ("refused", "target_absent") and tree(ws) == before
    assert '"list.txt" was not found in garden' in task["result"]["answer"][0]["text"]


def test_a_corrected_path_is_decided_by_the_grant_like_any_other(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "garden"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="observe")
    action, _gateway, _task = ask((db, path, ws), "Make a folder called x in garden.", [there("garden/x")],
                                  [make("garden/x")])
    assert action["outcome"] == "refused" and tree(ws) == []
    (step,) = [s for s in record.steps(db, action["episode"]) if s["op"] == "make_dir"]
    assert (step["decision"], step["refusal"], step["risk"]) == ("refused", "risk_above_grant", "persistent")
    db.close()


# ---- which of the allowed folders --------------------------------------------------------------------------------------

@pytest.mark.parametrize("said, place", [
    ("Make a folder named trips in folder b and put books.txt in it.", "b"),
    ("Make a new folder called receipts in folder a.", "a"), ("Rename x.txt in a to y.txt.", "a"),
    ("Make a folder called x in the one folder.", "one"), ("Write one line into x.txt in b.", "b"),
    ("Move x.txt from folder a to folder b.", None), ("Make a folder called trips.", None)])
def test_a_folder_named_by_an_ordinary_word_is_meant_only_where_the_words_name_it(tmp_path, said, place):
    db, _path = individual(tmp_path)
    for name in ("a", "b", "one"):
        (tmp_path / name).mkdir()
        grant(db, environment="files", scope_value=str(tmp_path / name), risk_max="persistent")
    found, word, _meant = loop.route(db, {"objective": said}, T0 + 1)
    assert (loop.place_name(found) if found is not None else None) == place, word
    db.close()


def test_the_ordinary_words_change_nothing_for_any_other_name():
    for said in ("Tidy garden", "the garden photos", "garden: sort it", "Rename garden.txt"):
        assert placed.names_place("garden", said) == intent._whole_word("garden", said)
