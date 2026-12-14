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
