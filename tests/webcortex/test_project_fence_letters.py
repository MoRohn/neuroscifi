"""The project fence and small additions to a kept name (projects._parted, _readings): digits or capitals set against a name of
eight letters, a possessive ending inside one, and letters written above others. Every way out: a client's search
(`Server.call("web_search")`), the requests of a task (`prepare`) and its planned queries (`screen(fence=True)`)."""
import pytest

from neuroscifi.webcortex import projects
import test_project_fence
from test_project_fence_page_text import ways
from test_project_fence_tokens import client, db, individual  # noqa: F401

SAID = {
    "anna": "The bid of Anna Bell is late.",
    "camel": "The bid of AcmeQuil is late.",
    "digits": "The plan is quil2027 now.",
    "date": "The offer of 2026-11-03 is late.",
    "holding": "The bid of Jensen Holding is late.",
    "muller": "The bid of Jorg Muller is late.",
    "german": "The bid of J\u00f6rg M\u00fcller is late.",
}


def item(db, statement, project=None):  # noqa: F811
    return test_project_fence.item(db, statement, project, provenance="user_asserted")


def around(words):
    return f"where to find {words} explained"


# ---- a name of eight letters with something set against it -------------------------------------------------------------

@pytest.mark.parametrize("kept, words", [
    ("anna", "anna-bell2"), ("anna", "Anna_Bell2027.pdf"), ("anna", "Anna BellCEO"), ("anna", "2027Anna Bell"),
    ("anna", "CEOAnna Bell"), ("anna", "ANNA BELLoffer"), ("anna", "Anna Bells2"), ("anna", "Anna%20Bell2"),
    ("anna", "annaBell2"), ("anna", "Anna B\u00e9ll2"), ("camel", "Acme Quil7"), ("camel", "acme-quil7"),
    ("digits", "quil-2027a"), ("digits", "xQuil 2027"), ("date", "20261103T10"), ("date", "v2026-11-03b")])
def test_a_name_of_eight_letters_is_refused_with_digits_or_capitals_set_against_it(db, client, kept, words):  # noqa: F811
    item(db, SAID[kept], "atlas")
    assert ways(db, client, around(words)) == (False, False, False)


@pytest.mark.parametrize("kept, words", [
    ("anna", "Susanna Bellamy"), ("anna", "hosanna bells"), ("anna", "vienna belle"),
    ("camel", "acme quilts"), ("digits", "quil 20271"), ("date", "120261103"),
    ("date", "the number 2026110312")])
def test_letters_that_only_run_on_are_still_sent(db, client, kept, words):  # noqa: F811
    item(db, SAID[kept], "atlas")
    assert ways(db, client, around(words)) == (True, True, True)


def test_a_standing_item_frees_only_the_words_it_says(db, client):  # noqa: F811
    item(db, SAID["anna"], "atlas")
    item(db, "The ferry Anna Bell2 sails in summer.")
    assert ways(db, client, around("Anna Bell2")) == (True, True, True)
    assert ways(db, client, around("Anna Bell")) == (False, False, False)
    assert ways(db, client, around("Anna Bell3")) == (False, False, False)


# ---- a possessive ending inside a name, and letters above letters ------------------------------------------------------

@pytest.mark.parametrize("kept, words", [
    ("holding", "Jen's en Holding"), ("holding", "Jen\u2019s en Holding"), ("holding", "JEN'S EN HOLDING"),
    ("holding", "Jen&#39;s en Holding"), ("holding", "Jen%27s-en-Holding"), ("holding", "Jensen's Holding's"),
    ("holding", "Jen's en HoldingAG"),
    ("holding", "J\u0364ns\u0364n Holding"), ("holding", "J\\u0364ns\\u0364n Holding"), ("holding", "J%CD%A4ns%CD%A4n Holding"),
    ("holding", "Jensen Hold\u0365ng"), ("holding", "Je\u0364nsen Holding"), ("muller", "Jorg Mu\u0364ller"),
    ("german", "Jo\u0364rg Mu\u0364ller"), ("anna", "\u0363nna Bell"), ("anna", "Anna Bell\u0364")])
def test_a_name_is_refused_with_an_apostrophe_or_a_small_letter_above_in_it(db, client, kept, words):  # noqa: F811
    item(db, SAID[kept], "atlas")
    assert ways(db, client, around(words)) == (False, False, False)


def test_the_letters_that_stand_above_others_are_read_as_letters():
    assert "".join(map(chr, range(0x363, 0x370))).translate(projects._ABOVE) == "aeioucdhmrtvx"
    assert "\u0301\u0308".translate(projects._ABOVE) == "\u0301\u0308"


@pytest.mark.parametrize("words", ["what is the phantom's mask", "the model's price", "how to read the author's last page"])
def test_an_ordinary_possessive_is_still_sent(db, client, words):  # noqa: F811
    item(db, "The bid for the Tesla Model S of Jensen Holding is late.", "atlas")
    assert ways(db, client, words) == (True, True, True)


def test_a_standing_item_frees_a_possessive_as_it_writes_it(db, client):  # noqa: F811
    item(db, "The bid of Jensen Holdings is late.", "atlas")
    item(db, "Jensen's Holding builds ferries.")
    assert ways(db, client, around("Jensen's Holding"))[1:] == (True, True)      # (the client's has most of the item's words)
    assert ways(db, client, around("Jen's en Holding")) == (False, False, False)


# ---- the name of a project itself --------------------------------------------------------------------------------------

def called(db, project):  # noqa: F811
    """A project of that name, whose one item says nothing of it."""
    test_project_fence.item(db, "The bridge is late.", project)


@pytest.mark.parametrize("project, words", [
    ("anna bell", "anna-bell2"), ("anna bell", "Anna_Bell2027.pdf"), ("anna bell", "Anna BellCEO"),
    ("anna bell", "2027Anna Bell"), ("anna bell", "CEOAnnaBell"), ("anna bell", "Anna's Bell"), ("anna bell", "Anna Bell's"),
    ("anna bell", "Anna%20Bell2"), ("anna bell", "\u0363nna Bell"), ("jens bell", "Jen's Bell"),
    ("quillon harbour", "quillon-harbour2"), ("quillon harbour", "Quillon HarbourCEO"), ("jensen holding", "Jen's en Holding")])
def test_the_name_of_a_project_is_refused_with_digits_or_capitals_set_against_it(db, client, project, words):  # noqa: F811
    called(db, project)
    assert projects.holds_name(db, around(words))
    assert ways(db, client, around(words)) == (False, False, False)


@pytest.mark.parametrize("project, words", [
    ("anna bell", "Susanna Bell"), ("anna bell", "Anna Bella"), ("anna bell", "annabelle"), ("quillon harbour", "Quillon Harbourside"),
    # shorter names, as whole words only
    ("atlas", "Atlas2"), ("atlas", "AtlasCEO"), ("ann bell", "ann-bell2"), ("go", "GoPro"), ("model s", "the model's price")])
def test_the_name_of_a_project_is_not_found_in_longer_words_nor_a_short_one_in_parts(db, client, project, words):  # noqa: F811
    called(db, project)
    assert not projects.holds_name(db, around(words))
    assert ways(db, client, around(words)) == (True, True, True)


@pytest.mark.parametrize("project, words", [
    ("anna's kitchen", "Anna's Kitchen"), ("anna's kitchen", "anna's-kitchen2"), ("anna's kitchen", "annas kitchen"),
    ("anna's kitchen", "Annas_Kitchen.pdf"), ("anna's kitchen", "anna s kitchen"), ("anna's kitchen", "AnnasKitchen"),
    ("anna's kitchen", "Anna\u2019s_Kitchen"), ("anna's kitchen", "Anna%27s-Kitchen2"), ("anna\u2019s kitchen", "annas-kitchen"),
    ("o'brien", "OBrien"), ("o'brien", "O-Brien"), ("bo's bar", "bo's-bar"), ("bo's bar", "Bos Bar"), ("bo's bar", "BO'S_BAR"),
    ("anna's c++", "annas c++"), ("anna's c++", "Anna's C++"), ("the bells' inn", "the-bells-inn")])
def test_the_name_of_a_project_with_an_apostrophe_is_refused_with_and_without_it(db, client, project, words):  # noqa: F811
    called(db, project)
    assert projects.holds_name(db, around(words))
    assert ways(db, client, around(words)) == (False, False, False)


@pytest.mark.parametrize("project, words", [
    ("anna's kitchen", "Susannas Kitchen"), ("anna's kitchen", "Annas Kitchenware"), ("anna's kitchen", "a kitchen of Anna"),
    ("bo's bar", "Bos Barn"), ("bo's bar", "Bos Bar2"), ("o'brien", "OBriens")])
def test_the_name_of_a_project_with_an_apostrophe_is_not_found_in_longer_words(db, client, project, words):  # noqa: F811
    called(db, project)
    assert not projects.holds_name(db, around(words))
    assert ways(db, client, around(words)) == (True, True, True)
