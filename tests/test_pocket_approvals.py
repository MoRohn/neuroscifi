"""A phone and the owner's standing choices about approvals (owner's request of 2026-12-14, instance/approvals.py): a
phone not marked as the owner's, and one marked as the owner's, may never skip a type of approval going forward. The
Pocket server has no route that saves a choice or answers a question (404), and its voice route refuses the option
with 403; after every attempt no choice is saved, and a question the owner is asked stays asked."""

import pytest

from neuroscifi.instance import approvals
from neuroscifi.webcortex import scheduler
from test_pocket_research import Spark

ATTEMPTS = (("approvals", {"type": "monitor.proposal", "skip": True}),
            ("approvals_set", {"type": "monitor.proposal", "skip": True}),
            ("pending_resolve", {"id": 1, "resolution": "yes", "confirm": True, "skip_forward": True}),
            ("resolve", {"id": 1, "resolution": "yes", "confirm": True, "skip_forward": True}))


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.mark.parametrize("marked", [False, True])
def test_a_phone_cannot_skip_an_approval_going_forward(spark, marked):
    status, mine = spark.req("pair", {"code": "invite"})
    assert status == 201
    phone = mine["key"]
    if marked:
        assert spark.server.store.own(spark.server.store.label(phone), on=True) is True
    with spark.owner() as db:
        asked = scheduler.monitor_add(db, "numpy releases", 1.8e9, interval=7200, authorized_by="pocket:" + "ab" * 8)
    for route, body in ATTEMPTS:
        assert spark.req(route, body, phone)[0] == 404, route
    status, _ = spark.req("voice_confirm", {"session": "x", "id": "y", "accept": True, "skip_forward": True}, phone)
    assert status == 403
    with spark.owner() as db:
        assert all(not row["skip"] for row in approvals.listing(db))
        assert db.execute("SELECT count(*) FROM approval_choices").fetchone()[0] == 0
        assert db.execute("SELECT resolved_at FROM pending WHERE id=?", (asked["pending_id"],)).fetchone() == (None,)
