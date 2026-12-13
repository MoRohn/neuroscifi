"""Settle attribution (V1 K12, brief 3.5, spec 5.5): when a prediction fails, exactly one cause class, from recorded
facts only (no model, no wording).

`attribute(facts)` is the rule. The facts, each read from stored rows or None when no row says:
  sources           the decisive sources (the claims that made the prediction fail), each with
                    `present`     a row of that claim, or of a source at the same address, was retrieved at or before the
                                  decision (the prediction's creation): the source was held when the decision was made;
                    `dated_after` the source's publication date is after the decision (True), at or before it (False),
                                  unknown (None); without a publication date a claim about an event after the decision
                                  counts as dated after it (its writing cannot precede the event).
  plan_lacked_step  the plan of the action the prediction rests on had no step for what failed
  step_failed       a step of that action failed
  readback          how the predicted thing was checked: 'independent', 'same_channel' (one origin group, or the
                    action's own channel) or 'none' (no read-back)
Precedence, first match wins:
  1. a decisive source was held at the decision                  -> interpretation (the claim was there and misread)
  2. one was absent then but dated at or before the decision     -> retrieval (it existed and was not found)
  3. every decisive source is dated after the decision           -> change_in_world
  4. the plan lacked the step                                    -> planning
  5. a step failed                                               -> execution
  6. the read-back was absent or same-channel                    -> verification
  7. otherwise                                                   -> undetermined
Sources come first: a source dated after the decision clears every component (the world changed), and a source that
existed then names the component that missed it; with mixed or unknown dates (1-3 do not apply) the component facts
decide. A prediction about knowledge or a hypothesis rests on no action, so for those planning and execution are
never established (None) and are not reached from a stored prediction today; the rule keeps them for one that does.

`knowledge_attribution` and `hypothesis_attribution` gather the facts of a failed web prediction; the result is stored
in the prediction's detail ("attribution": cause, facts, records) by predictions.check and evolution.observe, and shown
by `nsf explain --prediction ID`. It holds ids, times, booleans and fixed words only."""
from __future__ import annotations

from ..instance.errors import NotFound

CAUSES = ("retrieval", "interpretation", "planning", "execution", "verification", "change_in_world", "undetermined")
READBACKS = ("independent", "same_channel", "none")


def attribute(facts) -> str:
    """The one cause class of a failed prediction (module docstring)."""
    sources = facts.get("sources") or []
    if any(s.get("present") for s in sources):
        return "interpretation"
    if any(s.get("dated_after") is False for s in sources):
        return "retrieval"
    if sources and all(s.get("dated_after") is True for s in sources):
        return "change_in_world"
    if facts.get("plan_lacked_step"):
        return "planning"
    if facts.get("step_failed"):
        return "execution"
    if facts.get("readback") in ("none", "same_channel"):
        return "verification"
    return "undetermined"


def _source(db, claim_id, decided_at) -> dict | None:
    """The facts of one decisive claim (its earliest row), or None when no row of it is held."""
    rows = db.execute("SELECT source_id, canonical_url, published_at, event_at, retrieved_at FROM web_claims WHERE id=? "
                      "ORDER BY retrieved_at, rowid", (str(claim_id),)).fetchall()
    if not rows:
        return None
    source_id, url, published, event, retrieved = rows[0]
    present = retrieved is not None and retrieved <= decided_at
    if not present and url:
        present = db.execute("SELECT 1 FROM web_sources WHERE canonical_url=? AND retrieved_at<=? LIMIT 1",
                             (url, decided_at)).fetchone() is not None
    published = min((r[2] for r in rows if r[2] is not None), default=None)
    if published is not None:
        after = published > decided_at
    elif event is not None and event > decided_at:
        after = True
    else:
        after = None
    return {"claim_id": str(claim_id), "source_id": source_id, "present": bool(present), "dated_after": after,
            "published_at": published, "retrieved_at": retrieved}


def _readback(verification) -> str | None:
    """'independent' / 'same_channel' / 'none' from a verification record's independent origin groups; None when the
    record does not say (an item kept under an older policy)."""
    if not isinstance(verification, dict):
        return None
    groups = (verification.get("independent_groups") or {}).get("supporting")
    if groups is None:
        return "none" if not verification else None
    return "independent" if groups >= 2 else "same_channel" if groups == 1 else "none"


def _result(db, pred, claim_ids, verification) -> dict:
    decided_at = pred["created_at"]
    sources = [s for s in (_source(db, c, decided_at) for c in dict.fromkeys(claim_ids)) if s is not None]
    facts = {"decided_at": decided_at, "sources": sources, "plan_lacked_step": None, "step_failed": None,
             "readback": _readback(verification)}
    return {"cause": attribute(facts), "facts": facts,
            "records": {"prediction_id": pred["id"], "claims": [s["claim_id"] for s in sources],
                        "sources": sorted({s["source_id"] for s in sources if s["source_id"] is not None})}}


def knowledge_attribution(db, pred, item, task_id=None) -> dict:
    """A failed 'still holds' prediction about a knowledge item: the decisive claims are the successor version's
    supporting claims when the item was superseded, else the claims contradicting it (those the settling task read,
    when it read any)."""
    from . import knowledge
    claim_ids = []
    if item is not None and item.get("superseded_by"):
        try:
            claim_ids = [str(c) for c in knowledge.row(db, item["superseded_by"])["supporting"]]
        except NotFound:            # a successor no longer held: no decisive claim is established
            claim_ids = []
    elif item is not None:
        claim_ids = [str(a["claim"]) for a in item.get("contradicting") or [] if isinstance(a, dict) and a.get("claim")]
    if task_id is not None and claim_ids:
        mine = [c for c in claim_ids if db.execute("SELECT 1 FROM web_claims WHERE id=? AND task_id=? LIMIT 1",
                                                   (c, task_id)).fetchone()]
        claim_ids = mine or claim_ids
    return _result(db, pred, claim_ids, (item or {}).get("verification"))


def hypothesis_attribution(db, pred, claim_ids, verification) -> dict:
    """A failed prediction about a hypothesis: the decisive claims are those of the observation that settled it."""
    return _result(db, pred, [str(c) for c in claim_ids], verification)


def sentence(attribution) -> str:
    """The owner's line, composed from the stored attribution."""
    words = {"retrieval": "a source that already existed was not found in time",
             "interpretation": "a source that was already held was read wrongly",
             "planning": "the plan lacked the step", "execution": "a step failed",
             "verification": "it was not checked independently",
             "change_in_world": "the world changed after the decision (the source is dated after it)",
             "undetermined": "the records do not establish a cause"}
    return f"Cause: {attribution['cause'].replace('_', ' ')}: {words[attribution['cause']]}."
