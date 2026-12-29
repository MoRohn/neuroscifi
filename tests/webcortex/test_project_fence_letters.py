"""The project fence and small additions to a kept name (projects._parted, _readings): digits or capitals set against a name of
eight letters, a possessive ending inside one, and letters written above others. Every way out: a client's search
(`Server.call("web_search")`), the requests of a task (`prepare`) and its planned queries (`screen(fence=True)`)."""
import pytest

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
