"""V1 K5 (audit C4): an owner assertion that shares its subject with a live owner item, below the supersession
similarity, asks once whether it replaces it; it is never applied silently. "Shares its subject" (spec section 5, Also):
the same key tokens (claims.claim_key, which already leaves out numbers and units) once the tokens that differ are
set aside, read here as at most one differing token on each side (the value) and at least two left (the subject).
Audit reproduction: "Reports for project Atlas use metric units" then "Project Atlas reports use imperial units":
both stayed accepted and nothing was asked."""
import pytest

from neuroscifi.instance import executive, governance
from neuroscifi.webcortex import knowledge
from test_consolidate import T0, open_db

METRIC = "Reports for project Atlas use metric units"
IMPERIAL = "Project Atlas reports use imperial units"


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def _open(db):
    return db.execute("SELECT id, scope, question FROM pending WHERE resolved_at IS NULL ORDER BY id").fetchall()


def _status(db, kid):
    item = knowledge.row(db, kid)
    return item["status"], item["superseded_by"]


def test_an_assertion_on_the_subject_of_an_owner_item_asks_once_whether_it_replaces_it(db):
    first = knowledge.assert_fact(db, METRIC, T0)
    second = knowledge.assert_fact(db, IMPERIAL, T0 + 1)
    assert second["status"] == "accepted" and second["superseded"] is None
    assert second["asked"]["replaces"] == first["id"]
    (pid, scope, question), = _open(db)
    assert scope == f"web:replaces:{second['id']}:{first['id']}"
    assert f"«{IMPERIAL}»" in question and f"knowledge #{first['id']} «{METRIC}»" in question
    assert _status(db, first["id"]) == ("accepted", None)                    # never applied silently
    assert knowledge.assert_fact(db, IMPERIAL, T0 + 2)["status"] == "unchanged" and len(_open(db)) == 1   # once
    out = executive.resolve(db, pid, "yes, it replaces it", T0 + 3, confirm=True)
    assert out["web"] == {"kind": "replaces", "id": second["id"], "replaced": first["id"], "status": "superseded"}
    assert _status(db, first["id"]) == ("superseded", second["id"])
    assert _status(db, second["id"]) == ("accepted", None)
    assert knowledge.review_outcome(db, {"scope": scope}) is True


def test_answering_no_keeps_both_as_they_are(db):
    first = knowledge.assert_fact(db, METRIC, T0)
    second = knowledge.assert_fact(db, IMPERIAL, T0 + 1)
    (pid, scope, _), = _open(db)
    out = executive.resolve(db, pid, "no, both hold", T0 + 2, confirm=False)
    assert out["web"]["status"] == "kept" and _open(db) == []
    assert _status(db, first["id"]) == ("accepted", None) and _status(db, second["id"]) == ("accepted", None)
    assert knowledge.review_outcome(db, {"scope": scope}) is False


@pytest.mark.parametrize("other", ["Project Zephyr reports use imperial units",
                                   "Reports for project Atlas are due on Friday"])
def test_an_assertion_on_another_subject_asks_nothing(db, other):
    knowledge.assert_fact(db, METRIC, T0)
    out = knowledge.assert_fact(db, other, T0 + 1)
    assert out["status"] == "accepted" and "asked" not in out and _open(db) == []


def test_web_knowledge_on_the_subject_is_not_asked_about(db):
    """Only a live owner item is asked about (web knowledge on the subject has its own review)."""
    first = knowledge.assert_fact(db, METRIC, T0)
    knowledge.reject(db, first["id"], T0 + 1)
    assert "asked" not in knowledge.assert_fact(db, IMPERIAL, T0 + 2) and _open(db) == []


def test_forgetting_either_item_rewrites_the_question(db):
    first = knowledge.assert_fact(db, METRIC, T0)
    knowledge.assert_fact(db, IMPERIAL, T0 + 1)
    (pid, _, _), = _open(db)
    governance.forget_knowledge(db, first["id"], T0 + 2)
    question = db.execute("SELECT question, resolved_at FROM pending WHERE id=?", (pid,)).fetchone()
    assert "Atlas" not in question[0] and question[1] is not None
