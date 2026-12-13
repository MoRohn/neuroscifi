"""Update triage (V1 K7, spec section 5.11): each new dated source, judged for a task's subject, gets one class from
stored rows (web_sources, web_claims, web_knowledge), first match wins:

  other_project  its claims match an item of another project better than any standing item or item of the subject's
                 project (`project`: the subject task's);
  older_period   it states the subject of a held item about an earlier period (its event date before the item's);
  repeat         same origin as an earlier source of the set (the same content digest or address, or a claim copied
                 almost word for word: claims.DUPLICATE_SHINGLE): a copied correction is a repeat of its first copy;
  changes        it states another value (or the opposite) of a held item of the subject's scope;
  confirms       it states the same value of such an item;
  new            it shares at least two content words with the subject but no held item;
  irrelevant     anything else.

The row stores the item and version it was judged against. A count is never kept: `counts` recomputes it from the
rows. No model, no network."""
from __future__ import annotations

from . import state

CLASSES = ("other_project", "older_period", "repeat", "changes", "confirms", "new", "irrelevant")
_ROW = ("task_id", "source_id", "class", "knowledge_id", "knowledge_version", "repeat_of", "project", "judged_at")


def _matches(claim, item) -> bool:
    from . import claims
    from .consolidate import SIMILAR_KEY, _similar
    from .knowledge import shares_subject
    keys = {item["key"], claims.claim_key(item["statement"])}
    return any(k and (k == claim["key"] or _similar(k, claim["key"]) >= SIMILAR_KEY or shares_subject(k, claim["key"]))
               for k in keys)


def _strength(claim, item) -> float:
    from .consolidate import _similar
    return max(1.0 if item["key"] == claim["key"] else 0.0, _similar(item["key"], claim["key"]))


def _verdict(claim, item) -> str:
    from .consolidate import _compare
    from .knowledge import shares_subject
    if claim["polarity"] != item["polarity"]:
        return "changes"
    same = _compare(claim["values"], claim["polarity"], item)[0] == "same"
    exact = item["key"] == claim["key"] or not shares_subject(item["key"], claim["key"])
    return "confirms" if same and exact else "changes"


def _claims(db, source):
    return [{"id": r[0], "key": r[1], "text": r[2], "polarity": r[3], "values": state.loads(r[4], []),
             "event_at": r[5]}
            for r in db.execute("SELECT id, key, text, polarity, claim_values, event_at FROM web_claims WHERE task_id=? "
                                "AND source_id=? ORDER BY sentence_index, id", (source["task_id"], source["id"]))]


def _copies(a_claims, b_claims) -> bool:
    from . import text
    from .claims import DUPLICATE_SHINGLE, _shingles_cached
    return any(text.jaccard(_shingles_cached(x["text"]), _shingles_cached(y["text"])) >= DUPLICATE_SHINGLE
               for x in a_claims for y in b_claims)


def classify(db, task_id, source_ids, *, project, topic, now) -> list[dict]:
    """Judge `source_ids` (web_sources ids, in that order: earliest first) for the subject of task `task_id` whose
    project is `project` and whose words are `topic`; store one row per source (replacing an earlier judgement of the
    same pair) and return the rows. Caller owns the transaction."""
    from . import knowledge, text
    held = knowledge.rows(db, f"status IN ({','.join('?' * len(state.LIVE_KNOWLEDGE))})", state.LIVE_KNOWLEDGE)
    words = set(text.content_tokens(topic or ""))
    seen, out = [], []
    for sid in source_ids:
        row = db.execute("SELECT id, task_id, canonical_url, content_sha256 FROM web_sources WHERE id=?",
                         (sid,)).fetchone()
        if row is None:
            continue
        source = dict(zip(("id", "task_id", "url", "digest"), row))
        found = _claims(db, source)
        hits = [(c, i) for c in found for i in held if _matches(c, i)]
        inside = [(c, i) for c, i in hits if i["project"] is None or i["project"] == project]
        best_in = max((_strength(c, i) for c, i in inside), default=0.0)
        best_out = max((_strength(c, i) for c, i in hits if (c, i) not in inside), default=0.0)
        cls, against, repeat_of = None, None, None
        if hits and best_out > best_in:
            cls = "other_project"
            against = max(((c, i) for c, i in hits if (c, i) not in inside), key=lambda p: _strength(*p))[1]
        if cls is None and inside:
            c, against = max(inside, key=lambda p: (_strength(*p), p[1]["version"]))
            if c["event_at"] is not None and against["event_at"] is not None and c["event_at"] < against["event_at"]:
                cls = "older_period"
        if cls is None:
            first = next((s for s, cl in seen if (source["digest"] and s["digest"] == source["digest"])
                          or s["url"] == source["url"] or _copies(found, cl)), None)
            if first is not None:
                cls, repeat_of = "repeat", first["id"]
        if cls is None and inside:
            cls = _verdict(c, against)
        if cls is None:
            cls = "new" if any(len(words & set(text.content_tokens(c["text"]))) >= 2 for c in found) else "irrelevant"
        seen.append((source, found))
        rec = (task_id, source["id"], cls, against["id"] if against else None,
               against["version"] if against else None, repeat_of, project, now)
        db.execute(f"INSERT OR REPLACE INTO web_update_classes({','.join(_ROW)}) VALUES({','.join('?' * len(_ROW))})",
                   rec)
        out.append(dict(zip(_ROW, rec)))
    return out


def counts(db, task_id) -> dict:
    """Recomputed from the stored rows now: {"sources", "distinct" (not a repeat), "by_class"}."""
    by = dict(db.execute("SELECT class, count(*) FROM web_update_classes WHERE task_id=? GROUP BY class",
                         (task_id,)).fetchall())
    total = sum(by.values())
    return {"sources": total, "distinct": total - by.get("repeat", 0), "by_class": {c: by.get(c, 0) for c in CLASSES}}


def rows(db, task_id) -> list[dict]:
    return [dict(zip(_ROW, r)) for r in db.execute(f"SELECT {','.join(_ROW)} FROM web_update_classes WHERE task_id=? "
                                                   "ORDER BY source_id", (task_id,))]
