"""Day 1 package 5 item 5 (UAT-08): recognising an action. A request about the person's own files is an action without
a listed opening verb and without the folder's name when one place fits; two or more ask which, never `no_grant`.
Reading ("how many PDFs ...") is an action on an allowed place. A path inside an allowed folder is not private data.
Without any allowed place the reply says to allow a folder first. Remarks and questions about the world stay what
they are, a look-up is never an action (package 1), and conversation without a model agrees with recognition."""
import types

import pytest

from nervous_loopkit import T0, Clock
from neuroscifi import cli
from neuroscifi.console import server
from neuroscifi.dialogue import turn
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import authority, intent, loop
from neuroscifi.webcortex import orchestrator, state

FILES = [{"kind": "files", "name": "workspace"}]
ACTIONS = ("How many PDFs are in my downloads?", "how many PDFs do I have", "What's in report.pdf?",
           "Rename notes.txt to ideas.txt", "Could you tidy up my downloads folder", "Delete my old invoices",
           "sort the lines of ~/workspace/list.txt", "Which of my photos are from 2019?")
NOT_ACTIONS = ("I love my photos", "My report.pdf is ready.", "What documents does a passport need?",
               "How many files does the Linux kernel have?", "How many moons does Jupiter have?", "Make me laugh",
               "Send my love to mom", "the photos from the trip were great", "What is a .pdf file?",
               "Is example.com safe?", "I moved my photos yesterday", "Thanks, that folder looks great")


@pytest.mark.parametrize("text", ACTIONS)
def test_a_request_about_ones_own_files_is_an_action_with_one_folder_allowed(text):
    assert intent.act_cue(text, FILES), text


@pytest.mark.parametrize("text", NOT_ACTIONS)
def test_remarks_and_questions_about_the_world_stay_what_they_are(text):
    assert not intent.act_cue(text, FILES), text


def test_without_a_files_place_a_request_that_names_no_place_is_not_an_action():
    assert not intent.act_cue("How many PDFs are in my downloads?", [{"kind": "web", "name": "example.org"}])
    assert intent.act_cue("Rename notes.txt to ideas.txt in workspace", FILES)        # the rule before package 5


class Product:
    """One scratch individual with web research on and kind choice by the rules (no model is asked)."""

    def __init__(self, tmp_path):
        self.clock = Clock(T0 + 10)
        self.path = tmp_path / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": True, "kind_choice": False}, T0)
        self.tmp = tmp_path

    def folder(self, name):
        ws = self.tmp / name
        ws.mkdir(parents=True)
        assert cli.main(["nervous", "grant", "files", str(ws), "--up-to", "persistent", "--db", str(self.path)]) == 0
        return ws

    def submit(self, objective, **body):
        c = types.SimpleNamespace(db=self.db, now=self.clock(), path=self.path, server=None)
        return server._web_submit(c, (), {}, {"objective": objective, **body})

    def route(self, objective):
        return loop.route(self.db, {"objective": objective, "budget": {}}, self.clock())


@pytest.fixture
def product(tmp_path, monkeypatch):
    monkeypatch.setattr("neuroscifi.nervous.cli._now", lambda: T0 + 5)
    p = Product(tmp_path)
    try:
        yield p
    finally:
        p.db.close()


def test_a_read_request_on_the_only_folder_is_queued_as_an_action(product):
    product.folder("workspace")
    task = product.submit("How many PDFs are in my documents?")
    assert state.task(product.db, task["id"])["mode"] == "act", task
    assert product.route("How many PDFs are in my documents?")[0] is not None


def test_with_two_folders_the_task_asks_which_one_and_never_says_no_grant(product):
    product.folder("workspace")
    product.folder("archive")
    task = product.submit("Rename notes.txt to ideas.txt")
    assert state.task(product.db, task["id"])["mode"] == "act", task
    grant, word, meant = product.route("Rename notes.txt to ideas.txt")
    assert (grant, word) == (None, "place_unclear") and sorted(meant) == ["archive on your machine",
                                                                         "workspace on your machine"]
    assert product.route("Turn the music down")[1] == "no_grant"       # nothing about files: no question either


def test_a_path_inside_an_allowed_folder_picks_that_folder_and_is_not_private_data(product):
    outer = product.folder("workspace")
    inner = product.folder("workspace/projects")
    (inner / "list.txt").write_text("b\na\n")
    product.folder("archive")
    asked = f"Sort the lines of {inner}/list.txt"
    grant, word, _ = product.route(asked)
    assert word is None and grant.scope_value == str(inner)          # the deepest folder holding it
    task = product.submit(asked)
    assert task.get("kind") != "refused" and state.task(product.db, task["id"])["mode"] == "act", task
    assert product.route(f"Sort the lines of {outer}/x.txt")[0].scope_value == str(outer)
    elsewhere = product.submit(f"Sort the lines of {product.tmp}/elsewhere/list.txt")
    assert elsewhere["kind"] == "refused" and elsewhere["kinds"] == ["file_path"]     # outside every allowed folder


def test_a_look_up_is_never_an_action_and_keeps_its_path_private(product):
    ws = product.folder("workspace")
    task = product.submit("How many PDFs are in my documents?", route="research")
    assert state.task(product.db, task["id"])["mode"] != "act"
    refused = product.submit(f"What is in {ws}/notes.txt?", route="research")
    assert refused["kind"] == "refused"


class NoCall:
    """A model that is set up and must not be asked: the reply is code's."""

    def __getattr__(self, name):
        raise AssertionError(f"the model was asked ({name})")


def test_without_any_allowed_place_the_reply_says_to_allow_a_folder_first(product):
    said = turn.answer(product.db, "Rename notes.txt to ideas.txt", product.clock(), surface="console",
                       gateway=NoCall())
    assert said["said"] == turn.ALLOW_FIRST and said["link"] == {"href": "#places", "label": "Allowed places"}
    assert "Allow a folder first" in said["said"]
    for other in ("I love my photos", "How many moons does Jupiter have?", "Can you set a timer for ten minutes?"):
        assert turn._allow_first(product.db, "owner", other, "console", None, None, product.clock()) is None, other
    no_model = turn.answer(product.db, "Rename notes.txt to ideas.txt", product.clock() + 1, surface="console")
    assert no_model["said"] != turn.ALLOW_FIRST                   # without a model its own sentence comes first
    product.folder("workspace")         # with a place, the console gives the request to the action path first
    assert orchestrator.asks_for_action(product.db, "Rename notes.txt to ideas.txt", product.clock(), origin="console")


def test_conversation_without_a_model_never_sends_a_question_about_ones_files_to_the_web():
    assert not turn.for_research_without_model("How many photos do I have in my pictures?")
    assert not turn.for_research_without_model("Which of my photos are from 2019?")
    assert turn.for_research_without_model("How many moons does Jupiter have?")


def test_an_origin_the_place_is_not_offered_to_gets_no_path_exception(product):
    ws = product.folder("workspace")
    found = orchestrator.screen(product.db, f"Sort {ws}/list.txt", state.get_config(product.db))
    assert [f["kind"] for f in found] == ["file_path"]              # the screen itself is unchanged
    from neuroscifi.nervous import intake
    assert intake.inside_place(product.db, "console", None, f"{ws}/list.txt", product.clock())
    assert not intake.inside_place(product.db, "curiosity", None, f"{ws}/list.txt", product.clock())
    assert not intake.inside_place(product.db, "console", "family-x", f"{ws}/list.txt", product.clock())
    with pytest.raises(ValidationError):
        orchestrator.submit(product.db, f"Sort {ws}/list.txt", product.clock(), origin="curiosity")
    assert authority.load(product.db)


def test_a_path_inside_an_allowed_folder_stays_private_for_anything_but_an_action_on_it(product):
    """The lead's condition: the path passes the screen only for an action on that folder, never for a web search."""
    ws = product.folder("workspace")
    for objective, mode in ((f"Where do files like {ws}/notes.txt come from?", "quick_lookup"),
                            (f"{ws}/notes.txt was a good idea", None)):
        with pytest.raises(ValidationError, match="private data"):
            orchestrator.submit(product.db, objective, product.clock(), mode=mode, origin="console")
    task = orchestrator.submit(product.db, f"Sort the lines of {ws}/notes.txt", product.clock(), origin="console")
    assert state.task(product.db, task["id"])["mode"] == "act"


# Day 1 package 5, round 2 (the lead's item 3): two ordinary requests were not recognised; these new counter-examples
# must stay conversation or research even with a folder offered.
ROUND2_ACTIONS = ["put the jpg files into a folder named photos", "in meeting.txt change Monday to Tuesday",
                  "move all the png images into pictures", "inside notes.md, replace teh with the"]
ROUND2_NOT_ACTIONS = [
    "how do I move the jpg files on a mac?", "what's the best way to compress the png images for a website?",
    "put the kettle on", "change my mind about Tuesday, it's fine", "in Paris, change trains at Lyon station?",
    "in chess, move the knight first?", "can you explain what a .txt file is", "the pdf files from the conference were great",
    "rename the band to something cooler, any ideas?", "copy editing tips for a novel", "in summary, change is hard",
    "sort the planets by size", "move on to the next topic", "write a poem about the sea",
    "make a list of good names for a cat", "open the window, it's hot", "convert 5 miles to km",
    "in my experience, change takes time", "list the largest cities in Peru", "remove the stain from a shirt how",
    "why do jpg files lose quality?", "are the jpg files on a camera compressed?", "in theory, delete means gone",
    # round 3 (development examples, round 2): a question for the agent's view or a how-to names a file and stays talk
    "what do you think about naming files like report.txt?", "how should I name notes.txt files?",
    "why is my budget.xlsx so slow to open?", "should I keep backup.zip or delete it?",
    "is it ok to rename photos.zip later?", "how do I open a .pages file?"]


@pytest.mark.parametrize("text", ROUND2_ACTIONS)
def test_round2_requests_are_actions_where_a_folder_is_offered(text):
    assert intent.act_cue(text, [{"kind": "files", "name": "Documents"}]), text


@pytest.mark.parametrize("text", ROUND2_NOT_ACTIONS)
def test_round2_counter_examples_stay_conversation_or_research(text):
    assert not intent.act_cue(text, [{"kind": "files", "name": "Documents"}]), text


# The lead's bounds of 2026-12-16: ordinary change phrases read `persistent` (never more) in verb position, not after
# a bare "to"; every counter-example still reads `observe` and stays conversation.
PLAIN_CHANGES = ["get rid of blank.txt", "please get rid of the empty files in my downloads",
                 "turn people.csv into a json file called people.json", "Get rid of old.txt for good",
                 "open notes.md, then turn it into notes.html", "can you get rid of draft.txt?"]
NOT_PLAIN_CHANGES = [
    "how do I get rid of ants", "did it turn into rain", "she told me to get rid of it",
    "how can I get rid of hiccups?", "what is the best way to get rid of weeds", "I want to get rid of my old car someday",
    "the caterpillar will turn into a butterfly", "when does water turn into ice?", "it might turn into a long night",
    "why did the milk turn into yoghurt", "my brother wants to get rid of his piano", "is it hard to get rid of a cold?",
    "they never get rid of anything", "we could not get rid of the smell", "the road takes a turn into the valley",
    "turn left into the car park", "did the meeting turn into an argument?", "how to turn a hobby into a job",
    "tips to get rid of clutter at home", "she helped him get rid of the bad habit", "can pumpkins turn into carriages?",
    "does rust turn into dust", "the plan did not turn into anything", "turn into the next street",
    "glad to get rid of that cold"]


@pytest.mark.parametrize("text", PLAIN_CHANGES)
def test_ordinary_change_phrases_read_as_a_change_and_never_further(text):
    assert intent.ceiling(text) == "persistent", text
    assert intent.act_cue(text, [{"kind": "files", "name": "Documents"}]), text


@pytest.mark.parametrize("text", NOT_PLAIN_CHANGES)
def test_the_same_words_out_of_verb_position_still_read_as_observing(text):
    assert intent.ceiling(text) == "observe", text
    assert not intent.act_cue(text, [{"kind": "files", "name": "Documents"}]), text
