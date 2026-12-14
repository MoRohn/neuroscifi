"""Security review of the foresight consumer (lane fix, S1-S5): what may be settled as "did not land", how the owner's
answer picks a view, a correction that cannot be stored never refuses the answer, labels from a server's titles, and
the reading reused by the final check."""
from types import SimpleNamespace

import pytest

from neuroscifi.nervous import foresee, forethought, verify

RECORD = {"name": "INV-1", "status": "draft"}


def _consumer(records=(RECORD,)):
    fs = object.__new__(forethought.Forethought)
    fs.loop = SimpleNamespace(baseline=SimpleNamespace(records={verify.ALL: list(records)}))
    fs.writes = {}
    fs.demoted = lambda views, final: set()
    fs.authoritative = lambda: (None, None)
    fs.shifted = lambda title: False
    return fs


def _op(tool, arguments):
    return SimpleNamespace(args={"tool": tool, "arguments": arguments})


@pytest.mark.parametrize("tool, arguments, risk, settles", [
    ("update_invoice", {"name": "INV-1", "fields": {"status": "paid"}}, "persistent", True),    # the encounter shape
    ("update_invoice", {"name": "INV-1", "fields": {"status": "paid"}}, "reversible", True),
    ("update_invoice", {"name": "INV-1", "fields": {"status": "paid"}}, "outward", False),      # sends something out
    ("update_invoice", {"name": "INV-1", "fields": {"status": "paid"}}, None, False),           # risk unknown
    ("send_invoice", {"name": "INV-1"}, "persistent", False),            # only a name: a removal by its shape
    ("delete_invoice", {"name": "INV-1"}, "persistent", False),
    ("add_invoice", {"fields": {"due": "2026-01-02"}}, "persistent", False),    # an add whose value may be reformatted
    ("update_invoice", {"name": "INV-9", "fields": {"status": "paid"}}, "persistent", False),   # no such record
])
def test_only_an_update_of_a_named_field_of_an_existing_record_may_be_settled(tool, arguments, risk, settles):
    fs = _consumer()
    w = fs.register(_op(tool, arguments), None, 1, risk)
    assert w.settles is settles


@pytest.mark.parametrize("tool, arguments", [
    ("send_invoice", {"name": "INV-1"}),
    ("add_invoice", {"fields": {"due": "2026-01-02"}}),
])
def test_an_old_value_after_a_removal_or_an_add_is_uncertain_and_never_did_not_land(tool, arguments):
    fs = _consumer()
    w = fs.register(_op(tool, arguments), None, 1, "persistent")
    w.readings = {"list_invoices": "old"}
    views = [foresee.View("list_invoices", None)]
    assert fs.failed(w, views) is False
    assert fs.settled(w, views) == ("unknown", False)          # the decision record resolves unknown, not action_failure


def test_the_same_old_value_after_an_idempotent_update_still_settles_did_not_land():
    fs = _consumer()
    w = fs.register(_op("update_invoice", {"name": "INV-1", "fields": {"status": "paid"}}), None, 1, "persistent")
    w.readings = {"list_invoices": "old"}
    views = [foresee.View("list_invoices", None)]
    assert fs.failed(w, views) is True
    assert fs.settled(w, views) == ("not_landed", False)


class _Described:
    def __init__(self, described):
        self._d = described

    def listed(self, env):
        return {}

    def described(self, env):
        return self._d


def _labelled(described):
    fs = object.__new__(forethought.Forethought)
    fs.loop = SimpleNamespace(env=None, s=SimpleNamespace(secrets={}, providers={}))
    fs.provider = lambda: _Described(described)
    return fs, fs.labels(list(described))


def test_a_short_title_or_the_questions_own_role_words_are_never_offered_as_a_label():
    fs, got = _labelled({"a": {"title": "t"}, "b": {"title": "The usual list"}, "c": {"title": "Invoice store"}})
    assert got == {"a": "view 1", "b": "view 2", "c": "Invoice store"}
    assert fs.said["a"] == "“view 1” (“t”)"             # the server's title shown after the number
    assert fs.said["b"] == "“view 2” (“The usual list”)"
    assert fs.said["c"] == "“Invoice store”"


def test_the_answer_is_a_number_a_label_or_a_tool_name_and_nothing_else():
    offered = [["view 1", "list_t"], ["Invoice store", "get_invoice"]]
    assert forethought.chosen_view(offered, "I don't know") is None          # held a "t" in the old rule
    assert forethought.chosen_view(offered, "the invoice store, I think") is None
    assert forethought.chosen_view(offered, "1") == "list_t"
    assert forethought.chosen_view(offered, " INVOICE store. ") == "get_invoice"
    assert forethought.chosen_view(offered, "Get_Invoice") == "get_invoice"
    assert forethought.chosen_view(offered, "view 1") == "list_t"
    assert forethought.chosen_view(offered, "3") is None and forethought.chosen_view(offered, "0") is None


def test_the_question_numbers_its_choices():
    fs, labels = _labelled({"a": {"title": "Invoice store"}, "b": {"title": "ab"}})
    w = forethought.Write("update_invoice", {}, "INV-1", "update", 1)
    fs.views = lambda acting=None: []
    text = fs.views_details(w, [("a", "changed"), ("b", "old")], labels, values=False)
    assert text.endswith("Which one is right for this place? Answer 1 or 2: 1 for “Invoice store”, "
                         "2 for “view 2” (“ab”).")


def test_a_view_the_store_cannot_keep_still_has_its_answer_accepted_and_no_correction_made(tmp_path):
    from test_foresight_failsafe import _asked          # the encounter with the owner's question pending
    from neuroscifi.foresight import config as fconfig
    from neuroscifi.foresight import store as fstore
    from neuroscifi.instance import executive
    db, qid, first = _asked(tmp_path)
    try:
        rows = db.execute("SELECT id, detail FROM web_events WHERE kind='decision'").fetchall()
        (row, detail), = [(i, d) for i, d in rows if forethought.QUESTION_PHASE in d]
        upper = detail.replace("fresh_", "Fresh_")         # a tool name may hold capitals; a stored word may not
        assert upper != detail
        db.execute("UPDATE web_events SET detail=? WHERE id=?", (upper, row))
        db.commit()
        out = executive.resolve(db, qid, "1", 2e9)
        assert out["resolved_at"] is not None
        assert out["web"]["correction"] is None and out["web"]["view"].startswith("Fresh_")
        assert fstore.corrections(db, fconfig.scope_key(db, "service", first.workspace)) == []
    finally:
        db.close()


def test_format_characters_never_reach_a_label_or_a_value_shown_to_the_owner():
    fs, got = _labelled({"a": {"title": "Invoice‮ store​"}})
    assert got["a"] == "Invoice store" and fs.said["a"] == "“Invoice store”"
    assert forethought._short("pa‮id‍ now") == "paid now"


def test_two_titles_that_render_alike_are_not_offered_as_two_names():
    fs, got = _labelled({"a": {"title": "Invoice store"}, "b": {"title": "Invoice​ store"},
                         "c": {"title": "Invoice store"}, "d": {"title": "Ledger"}})
    assert got == {"a": "view 1", "b": "view 2", "c": "view 3", "d": "Ledger"}
    assert fs.said["b"] == "“view 2” (“Invoice store”)"
    assert forethought.chosen_view([[got["a"], "a"], [got["b"], "b"]], "invoice store") is None


def test_a_reading_made_before_the_last_performed_write_is_never_reused():
    loop = SimpleNamespace(db=None, n=3)
    fs = forethought.Forethought(loop, "active", ("instinct",))
    fs.changes = 1
    fs.keep("list_x", {}, ([{"a": 1}], None))                    # read at step 3
    assert fs.reused("list_x", {}) == ([{"a": 1}], None)         # no write since: reused
    fs.last_write_n = 5                                           # a write act was made at step 5
    assert fs.reused("list_x", {}) is None                       # the reading is older than it
    loop.n = 5
    fs.keep("list_x", {}, ([{"a": 2}], None))                    # read again at step 5, after the write
    assert fs.reused("list_x", {}) == ([{"a": 2}], None)
    loop.n = 6
    assert fs.reused("list_x", {}) == ([{"a": 2}], None)


def test_after_a_performed_write_the_step_is_the_oldest_a_kept_reading_may_be():
    loop = SimpleNamespace(db=None, n=4)
    fs = forethought.Forethought(loop, "active", ("instinct",))
    fs.is_write = lambda op: True
    pending = SimpleNamespace(op=None, effect=SimpleNamespace(result="not_performed"), n=4)
    fs.after_write(pending, None, None)
    assert (fs.changes, fs.last_write_n) == (0, 0)               # a refused act is no write
    pending.effect = SimpleNamespace(result="error")
    fs.after_write(pending, None, None)
    assert (fs.changes, fs.last_write_n) == (1, 4)
