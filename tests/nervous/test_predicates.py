"""nervous/predicates.py (NERVOUS SPEC section 7.5): the grammar round trip, unknown keys refused, `bind` with missing
and extra parameters, the limits and the fixed error words."""
import json

import pytest

from neuroscifi.nervous import percept, predicates as pr, vocab

H = "0123456789ab"
GOOD = [
    {"p": "exists", "target": {"h": H}},
    {"p": "absent", "target": {"role": "dialog"}},
    {"p": "value_equals", "target": {"role": "textbox", "name": "Name"}, "value": "Ada"},
    {"p": "value_equals", "target": {"role": "spinbutton", "nth": 2}, "value": 3.5},
    {"p": "value_equals", "target": {"h": H}, "value": True},
    {"p": "value_equals", "target": {"h": H}, "value": None},
    {"p": "text_contains", "target": "page", "text": "Saved", "case": True},
    {"p": "text_contains", "target": {"role": "status", "name_contains": "sav"}, "text": "ok"},
    {"p": "state_has", "target": {"h": H}, "state": "checked"},
    {"p": "url_matches", "pattern": "https://example.org/*?x=?"},
    {"p": "file_exists", "path": "notes/a.txt"},
    {"p": "folder_exists", "path": "notes"},
    {"p": "file_absent", "path": "b.txt"},
    {"p": "file_digest", "path": "a", "sha256": "f" * 64},
    {"p": "file_contains", "path": "a.md", "text": "# Title"},
    {"p": "exit_status", "equals": 0},
    {"p": "count_delta", "target": {"role": "row"}, "delta": -1},
    {"p": "field_equals", "path": "items[0].name", "value": {"a": [1, "x", None]}},
    {"p": "field_equals", "path": "count", "value": 3, "via": "notes.list"},
]


def error(pred, **kw):
    with pytest.raises(pr.PredicateError) as caught:
        pr.parse(pred, **kw)
    return caught.value.word


def test_grammar_round_trip():
    for pred in GOOD:
        parsed = pr.parse(pred)
        text = pr.dumps(parsed)
        assert pr.parse(json.loads(text)) == parsed
        assert pr.parse(text) == parsed                              # the JSON text parses too
        assert pr.dumps(pr.parse(json.loads(text))) == text
        assert text == json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert pr.parse({"p": "text_contains", "target": "page", "text": "x", "case": False}) == \
        {"p": "text_contains", "target": "page", "text": "x"}           # the default is dropped
    assert set(pr.NAMES) == {"exists", "absent", "value_equals", "text_contains", "state_has", "url_matches",
                             "file_exists", "folder_exists", "file_absent", "file_digest", "file_contains", "exit_status",
                             "count_delta", "field_equals"} | set(vocab.RELATIONS)      # N20: ruling R-18
    assert pr.RELATIONS == vocab.RELATIONS                       # predicates.py imports nothing: the two held equal


def test_unknown_keys_refused():
    assert error({"p": "exists", "target": {"h": H}, "extra": 1}) == "bad_argument"
    assert error({"p": "exists", "target": {"h": H, "role": "button"}}) == "bad_selector"
    assert error({"p": "exists", "target": {"role": "button", "label": "x"}}) == "bad_selector"
    assert error({"p": "teleport", "target": {"h": H}}) == "unknown_predicate"
    assert error({"target": {"h": H}}) == "unknown_predicate"
    assert error({"p": "exists"}) == "bad_selector"
    assert error({"p": "url_matches"}) == "bad_argument"


@pytest.mark.parametrize("pred,word", [
    ({"p": "exists", "target": {"h": "XYZ"}}, "bad_selector"),
    ({"p": "exists", "target": {"role": "Button"}}, "bad_selector"),
    ({"p": "exists", "target": {"role": "button", "nth": 1001}}, "bad_selector"),
    ({"p": "exists", "target": {"role": "button", "nth": True}}, "bad_selector"),
    ({"p": "exists", "target": {"role": "button", "name": "n" * 201}}, "bad_selector"),
    ({"p": "exists", "target": "page"}, "bad_selector"),
    ({"p": "text_contains", "target": "page", "text": ""}, "bad_argument"),
    ({"p": "text_contains", "target": "page", "text": "t" * 201}, "bad_argument"),
    ({"p": "state_has", "target": {"h": H}, "state": "pressed"}, "bad_argument"),
    ({"p": "url_matches", "pattern": "u" * 401}, "bad_argument"),
    ({"p": "file_exists", "path": "/etc/passwd"}, "bad_argument"),
    ({"p": "file_exists", "path": "a/../../b"}, "bad_argument"),
    ({"p": "file_exists", "path": ""}, "bad_argument"),
    ({"p": "file_digest", "path": "a", "sha256": "F" * 64}, "bad_argument"),
    ({"p": "exit_status", "equals": "0"}, "bad_argument"),
    ({"p": "count_delta", "target": {"h": H}, "delta": 1001}, "bad_argument"),
    ({"p": "field_equals", "path": "a..b", "value": 1}, "bad_argument"),
    ({"p": "value_equals", "target": {"h": H}, "value": float("inf")}, "bad_argument"),
    ({"p": "value_equals", "target": {"h": H}, "value": [1]}, "bad_argument"),
    ({"p": "exists", "target": {"h": H}, "via": "no spaces allowed"}, "bad_argument"),
])
def test_bad_arguments_have_fixed_words(pred, word):
    assert error(pred) == word
    assert word in pr.ERRORS


def test_limits():
    step = [{"p": "exit_status", "equals": 0}] * 32
    assert len(pr.validate(step)) == 32
    with pytest.raises(pr.PredicateError) as caught:
        pr.validate(step + step[:1])
    assert caught.value.word == "too_many"
    with pytest.raises(pr.PredicateError):
        pr.validate(step[:17], limit=pr.MAX_GOAL)
    assert pr.MAX_STEP == 32 and pr.MAX_GOAL == 16 and pr.MAX_NTH == 1000 and pr.MAX_NAME == 200


def test_placeholders_only_inside_a_skill_body():
    template = {"p": "value_equals", "target": {"role": "textbox", "name": "{field}"}, "value": "{value}"}
    assert error(template) == "unbound_parameter"
    assert pr.parse(template, template=True) == template
    assert pr.placeholders(template) == {"field", "value"}
    assert pr.parse({"p": "file_exists", "path": "{folder}/{name}.txt"}, template=True)
    assert error({"p": "file_exists", "path": "/{x}"}, template=True) == "bad_argument"


def test_bind():
    template = {"p": "value_equals", "target": {"role": "textbox", "name": "{field}"}, "value": "{value}"}
    bound = pr.bind(template, {"field": "Name", "value": "Ada", "unused": "ignored"})        # extra: ignored
    assert bound == {"p": "value_equals", "target": {"role": "textbox", "name": "Name"}, "value": "Ada"}
    assert pr.parse(bound) == bound
    with pytest.raises(pr.PredicateError) as caught:
        pr.bind(template, {"field": "Name"})                                                # missing
    assert caught.value.word == "unbound_parameter"
    with pytest.raises(pr.PredicateError):
        pr.bind(template, {"field": "Name", "value": 3})                                    # not a string
    # one pass: a value that looks like a placeholder stays text, and is read literally afterwards
    literal = pr.bind(template, {"field": "Name", "value": "{field}"})
    assert literal["value"] == "{field}"
    assert pr.parse(literal, literal=True) == literal
    with pytest.raises(pr.PredicateError):
        pr.bind({"p": "file_exists", "path": "{p}"}, {"p": "../../etc/passwd"})            # bound text is checked
    with pytest.raises(pr.PredicateError):
        pr.bind({"p": "text_contains", "target": "page", "text": "{t}"}, {"t": "x" * 201})
    assert pr.bind({"p": "exit_status", "equals": 0}, {}) == {"p": "exit_status", "equals": 0}


def test_states_are_the_percept_states():
    assert pr.STATES == percept.ENTITY_STATES
