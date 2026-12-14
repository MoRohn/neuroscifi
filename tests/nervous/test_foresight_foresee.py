"""The pure adapter nervous/foresee.py (PREDICTIVE lane action 2): the views a grant offers, chosen by shape and risk
never by name; what a reading shows of a write; what the readings settle; the cue words."""
from neuroscifi.foresight import relations
from neuroscifi.nervous import foresee

ONE = {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}
ALL = {"type": "object", "properties": {"status": {"type": "string"}}}
WRITE = {"type": "object", "properties": {"name": {"type": "string"}, "fields": {"type": "object"}},
         "required": ["name", "fields"]}
LISTED = {"list_items": {"usable": True, "schema": ALL}, "get_item": {"usable": True, "schema": ONE},
          "fresh_item": {"usable": True, "schema": ONE}, "update_item": {"usable": True, "schema": WRITE},
          "broken_view": {"usable": False, "schema": ONE}}
RISKS = {"list_items": "observe", "get_item": "observe", "fresh_item": "observe", "update_item": "persistent",
         "broken_view": "observe"}


def test_the_views_are_the_granted_readers_by_shape_and_the_final_reader_is_the_loops():
    found = foresee.views(LISTED, RISKS, acting="update_item")
    assert [v.tool for v in found] == ["list_items", "fresh_item", "get_item"]
    assert foresee.final_reader(found) == foresee.View("list_items", None)
    assert foresee.instinct_order(found, found[0]) == found
    # a reader the grant does not declare at observe is no view, whatever its name says
    assert [v.tool for v in foresee.views(LISTED, dict(RISKS, fresh_item="persistent"))] == ["list_items", "get_item"]
    ones = foresee.views({"get_item": LISTED["get_item"]}, RISKS)
    assert foresee.final_reader(ones) == foresee.View("get_item", "name")
    assert foresee.final_reader(foresee.views({k: LISTED[k] for k in ("get_item", "fresh_item")}, RISKS)) is None
    assert foresee.choice_word(found[0], found[0]) == "fresh_read"
    assert foresee.choice_word(found[1], found[0]) == "other_view"
    a, b = foresee.view_class("a" * 64, "get_item"), foresee.view_class("b" * 64, "get_item")
    assert len(a) == 16 and a != b and relations.key(a, "other_view")


def test_what_a_reading_shows_of_an_update_a_move_a_removal_and_an_addition():
    update = {"name": "Mug", "fields": {"qty": 4}}
    before = {"name": "Mug", "qty": 2, "shelf": "A"}
    assert foresee.written(update) == ("Mug", "update", {"qty": 4})
    assert foresee.shows(update, [{"name": "mug", "qty": 4, "shelf": "A"}], whole=False) == "changed"
    assert foresee.shows(update, [before], whole=False, before=before) == "old"
    assert foresee.shows(update, [{"name": "Mug", "qty": 9, "shelf": "A"}], whole=False, before=before) == "other"
    assert foresee.shows(update, [{"name": "Mug", "qty": 9, "shelf": "A"}], whole=False) == "old"
    receipt = [{"name": "Mug", "last_change": {"tool": "update_item", "answer": {"updated": True}}}]
    assert foresee.shows(update, receipt, whole=False) == "not_shown"
    assert foresee.echoes(receipt[0], {"updated": True}) and not foresee.echoes(before, {"updated": True})
    move = {"name": "Mug", "list": "archive"}
    assert foresee.written(move) == ("Mug", "update", {"list": "archive"})
    assert foresee.shows(move, [{"name": "Mug", "list": "archive"}], whole=True) == "changed"
    remove = {"name": "Mug"}
    assert foresee.shows(remove, [{"name": "Mug", "qty": 2}], whole=True) == "old"
    assert foresee.shows(remove, [{"name": "Cup", "qty": 2}], whole=True) == "changed"
    assert foresee.shows(remove, [], whole=False) == "changed"
    add = {"fields": {"name": "Bowl", "qty": 1}}
    assert foresee.written(add)[1] == "add"
    assert foresee.shows(add, [{"name": "Bowl", "qty": 1}], whole=True) == "changed"
    assert foresee.shows(add, [{"name": "Cup", "qty": 1}], whole=True) == "old"


def test_what_the_readings_settle():
    assert foresee.settle({}) == ("unknown", False)
    assert foresee.settle({"get_item": "not_shown"}) == ("unknown", False)
    assert foresee.settle({"list_items": "old", "get_item": "old"}) == ("not_landed", False)
    # a reading that shows the written value outweighs one that still shows the old value; both disagree all the same
    assert foresee.settle({"list_items": "old", "fresh_item": "changed"}) == ("landed", True)
    # the owner's authoritative view decides
    assert foresee.settle({"list_items": "changed", "get_item": "old"}, "get_item") == ("not_landed", True)
    # a demoted view counts only when nothing else read the record, and its disagreement is no contradiction
    assert foresee.settle({"list_items": "old", "fresh_item": "changed"}, demoted={"list_items"}) == ("landed", False)
    assert foresee.settle({"list_items": "old"}, demoted={"list_items"}) == ("not_landed", False)
    assert foresee.settle({"list_items": "other"}) == ("changed_outside", False)


def test_the_cue_words():
    assert foresee.cues(acknowledged=True).words == ("acknowledged_only", "redundant_confirmation")
    assert foresee.cues(acknowledged=True, independent=True).words == ("independent_observation",)
    assert foresee.cues(contradiction=True, stale=True, common_origin=True, risk="reversible").words == (
        "common_origin", "contradiction", "redundant_confirmation", "reversible", "stale")
    assert foresee.cues(risk="persistent").words == ()
    assert foresee.arguments_of('{"name": "Mug"}') == {"name": "Mug"} and foresee.arguments_of("[1]") is None
