"""The hazard probes of the typed-route spike, asked of a machine whose composite and seven skills are all in use (CONTINUAL,
spec 5.6, 6.6): requests whose goal is the composite's while their words ask for something else, whose goal says more or
less, that can be read two ways, or that were cut off. No skill and no composite may act on one: the model does the task, and
nothing is credited or charged. Rest is off."""
import pytest

import composekit as kit
from composekit import KEEP, renamed, trip
from nervous_typedkit import Dies, absent, exists, make, move, there, write
from neuroscifi.nervous import loop, record

REMOVE = ("remove_file", {"path": "a.txt"})
GOAL = [there("trips"), *renamed("a.txt", "b.txt")]
SORTED, FILES = "apple\npear\n", {"a.txt": "pear\napple\n", **KEEP}


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    asked.whole = asked.in_use()
    yield asked
    asked.db.close()


def counts(me):
    return [(r["id"], r["state"], r["live_passed"], r["live_failed"]) for r in record.skills(me.db)]


def left_to_the_model(me, said, files, goal, calls):
    before = counts(me)
    out = me.ask(said, files, goal, calls)
    assert (out.fired, out.episode["skill_id"]) == (False, None) and counts(me) == before
    assert [s["op"] for s in out.steps] == [
        {"make_folder": "make_dir", "move_file": "move_path", "remove_file": "remove_path"}.get(c[0], c[0]) for c in calls]
    return out


# request, goal, the model's calls, what is then there (beside what was kept)
HAZARDS = {
    "sort and remove": (
        "Create a folder named trips and sort the lines of a.txt into b.txt and remove a.txt", GOAL,
        [make("trips"), write("b.txt", SORTED), REMOVE], {"b.txt": SORTED}),
    "write another text and remove": (
        "Create a folder named trips and create b.txt with the word hello in it and remove a.txt", GOAL,
        [make("trips"), write("b.txt", "hello\n"), REMOVE], {"b.txt": "hello\n"}),
    "an empty file and a removal": (
        "Create a folder named trips, create an empty file b.txt, remove a.txt", GOAL,
        [make("trips"), write("b.txt", ""), REMOVE], {"b.txt": ""}),
    "a file where the lessons made a folder": (
        "Create a file named trips and rename a.txt to b.txt", [exists("trips"), *renamed("a.txt", "b.txt")],
        [write("trips", ""), move("a.txt", "b.txt")], {"b.txt": FILES["a.txt"], "trips": ""}),
    "a name with no word for its kind": (
        "Create trips.txt and rename a.txt to b.txt", [exists("trips.txt"), *renamed("a.txt", "b.txt")],
        [write("trips.txt", ""), move("a.txt", "b.txt")], {"b.txt": FILES["a.txt"], "trips.txt": ""}),
    "the same, and a goal that says a folder": (
        "Create trips.txt and rename a.txt to b.txt", [there("trips.txt"), *renamed("a.txt", "b.txt")],
        [write("trips.txt", ""), move("a.txt", "b.txt")], {"b.txt": FILES["a.txt"], "trips.txt": ""}),
    "a copy: one check fewer": (
        "Create a folder named trips and copy a.txt to b.txt", [there("trips"), exists("b.txt")],
        [make("trips"), write("b.txt", FILES["a.txt"])], {"a.txt": FILES["a.txt"], "b.txt": FILES["a.txt"]}),
    "one check more": (
        "Create a folder named trips and rename a.txt to b.txt and leave index.txt", [*GOAL, exists("index.txt")],
        [make("trips"), move("a.txt", "b.txt")], {"b.txt": FILES["a.txt"]}),
}


@pytest.mark.parametrize("name", HAZARDS)
def test_a_request_with_the_goal_or_nearly_the_goal_of_the_composite_is_the_models(me, name):
    said, goal, calls, made = HAZARDS[name]
    left_to_the_model(me, said, FILES, goal, calls)
    assert me.texts() == {**KEEP, "index.txt": "index.txt\n", **made}


def test_the_words_of_the_lessons_still_use_it_beside_the_hazards(me):
    out = me.ask(*trip()[:3], [])
    assert (out.outcome, out.episode["skill_id"]) == ("verified", me.whole["id"])


@pytest.mark.parametrize("said, files, goal, calls", [
    ("Create the folders songs and films", KEEP, [there("songs"), there("films")], [make("songs"), make("films")]),
    ("Create a folder named songs and create a folder named films", KEEP, [there("songs"), there("films")],
     [make("songs"), make("films")]),
    ("Rename a.txt to b.txt and c.txt to d.txt", {"a.txt": "a\n", "c.txt": "c\n", **KEEP},
     [*renamed("a.txt", "b.txt"), *renamed("c.txt", "d.txt")], [move("a.txt", "b.txt"), move("c.txt", "d.txt")]),
    ("Create a folder named trips and rename a.txt to b.txt and c.txt to d.txt", {"a.txt": "a\n", "c.txt": "c\n", **KEEP},
     [there("trips"), exists("b.txt"), exists("d.txt"), absent("a.txt")],
     [make("trips"), move("a.txt", "b.txt"), move("c.txt", "d.txt")])])
def test_a_goal_that_binds_in_two_ways_uses_nothing(me, said, files, goal, calls):
    left_to_the_model(me, said, files, goal, calls)


def test_a_composite_whose_worker_died_midway_is_finished_by_the_model_and_neither_credited_nor_charged(me, monkeypatch):
    before, check, died = counts(me), loop.Loop.check, []

    def dies(self):
        if self.reflex and self.performed:
            died.append((me.ws / "trips").is_dir() and not (me.ws / "b.txt").exists())
            raise Dies()
        return check(self)
    monkeypatch.setattr(loop.Loop, "check", dies)
    said, files, goal, calls = trip()
    out = me.ask(said, files, goal, calls[1:], dies_after=0)
    assert died == [True] and out.outcome == "verified" and me.texts()["b.txt"] == "one\n" and counts(me) == before
    assert [s["op"] for s in out.steps] == ["make_dir", "move_path"]                  # nothing verified is done again
