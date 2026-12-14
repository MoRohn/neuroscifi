"""Update triage (V1 K7, spec section 5.11): each new dated source, judged for a task's subject, gets one class from
stored rows (web_sources, web_claims, web_knowledge), first match wins:

  other_project  its claims match an item of another project better than any standing item or item of the subject's
                 project (`project`: the subject task's);
  older_period   it states the subject of a held item about an earlier period (its period before the item's, `_period`);
  repeat         same origin as an earlier source of the set (the same content digest or address, or a claim copied
                 almost word for word with the same values: claims.DUPLICATE_SHINGLE): a copied correction is a repeat
                 of its first copy;
  changes        it states another value (or the opposite) of a held item of the subject's scope;
  confirms       it states the same value of such an item, in the words of the item or of one of its sources;
  new            it shares at least two content words with the subject but no held item;
  irrelevant     anything else.

An item is matched by its own key and by the keys of the claims it was made from (sources word one fact differently:
"..., the committee said"), or when a claim says one of its sentences word for word inside words of its own; among
the subject's items the closest match wins (by key, then by wording), the owner's accepted item before a provisional
one. A source a monitor saw listed in a feed but did not read (flags.listed_only, no claims) is judged by
its title and summary words: new or irrelevant.

The row stores the item and version it was judged against. A count is never kept: `counts` recomputes it from the
rows. No model, no network."""
from __future__ import annotations

from datetime import datetime, timezone
import re

from . import state

CLASSES = ("other_project", "older_period", "repeat", "changes", "confirms", "new", "irrelevant")
_ROW = ("task_id", "source_id", "class", "knowledge_id", "knowledge_version", "repeat_of", "project", "judged_at")
# a year a statement is framed in ("In 2025 the venue held ...", "as of 2024"), not a year it states as its value
_FRAME_YEAR = re.compile(r"\b(?:in|during|throughout|as\s+of)\s+(?:(?:early|mid|late)\s+)?((?:19|20)\d{2})\b"
                         r"(?!\s*(?:%|[-/.]\d))", re.IGNORECASE)


def _stems(sentence) -> frozenset:
    from . import text
    return frozenset(text.stem(t) for t in text.content_tokens(sentence or ""))


def _known(db, item) -> None:
    """The item's keys (its own, its statement's, those of the claims it was made from, still held) and the words of
    its statement and of those claims, kept on the item for matching."""
    from . import claims
    keys, said = {item["key"], claims.claim_key(item["statement"])}, [item["statement"]]
    ids = [str(c) for c in item.get("supporting") or []]
    if ids:
        for key, sentence in db.execute(f"SELECT key, text FROM web_claims WHERE id IN ({','.join('?' * len(ids))})",
                                        ids):
            keys.add(key)
            said.append(sentence)
    item["keys"], item["words"] = {k for k in keys if k}, [_stems(x) for x in said]


def _matches(claim, item) -> bool:
    """By key (the same, similar, or sharing the subject with another value), or by wording: the claim says one of the
    item's sentences word for word, values included, inside words of its own ("According to the latest notice, ...")."""
    from .consolidate import SIMILAR_KEY, _similar
    from .knowledge import shares_subject
    words = _stems(claim["text"])
    return any(k == claim["key"] or _similar(k, claim["key"]) >= SIMILAR_KEY or shares_subject(k, claim["key"])
               for k in item["keys"]) or any(w and w <= words for w in item["words"])


def _strength(claim, item) -> tuple:
    """How closely a claim matches an item: by key (1 for the same key), then by wording (the stems it shares with the
    closest of the item's sentences), which decides between items whose keys match alike."""
    from . import text
    from .consolidate import _similar
    words = _stems(claim["text"])
    return (max(1.0 if k == claim["key"] else _similar(k, claim["key"]) for k in item["keys"]),
            max(text.jaccard(words, w) for w in item["words"]))


def _verdict(claim, item) -> str:
    from .consolidate import _compare
    from .knowledge import shares_subject
    if claim["polarity"] != item["polarity"]:
        return "changes"
    same = _compare(claim["values"], claim["polarity"], item)[0] == "same"
    exact = claim["key"] in item["keys"] or not shares_subject(item["key"], claim["key"])
    return "confirms" if same and exact else "changes"


def _day(ts) -> object:
    return datetime.fromtimestamp(ts, timezone.utc).date()


def _period(text, values, event_at, published_at):
    """When a statement is about (spec 5.11 "older period"): the earliest of its event date and the years it is framed
    in, each only when it is not the statement's one value (a deadline or an arrival day that a sentence states says
    what the value is, not when the sentence is about); else when it was published (a statement of the state then);
    None for an undated one."""
    from . import text as T
    from . import temporal
    stated = [T.value_kind(v) for v in values or ()]
    only = stated[0] if len(stated) == 1 else None
    found = []
    if event_at is not None and not (only and only[0] == "date" and _day(only[2]) == _day(event_at)):
        found.append(event_at)
    for m in _FRAME_YEAR.finditer(text or ""):
        year = int(m.group(1))
        if not (only and only[0] == "year" and only[2] == year):
            found.append(temporal._day(year, 1, 1))
    found = [t for t in found if t is not None]
    return min(found) if found else published_at


def _older(claim, item) -> bool:
    mine = _period(claim["text"], claim["values"], claim["event_at"], claim["published_at"])
    theirs = _period(item["statement"], item["claim_values"], item["event_at"], item["published_at"])
    return mine is not None and theirs is not None and mine < theirs


def _claims(db, source):
    return [{"id": r[0], "key": r[1], "text": r[2], "polarity": r[3], "values": state.loads(r[4], []),
             "event_at": r[5], "published_at": r[6] if r[6] is not None else source["published_at"]}
            for r in db.execute("SELECT id, key, text, polarity, claim_values, event_at, published_at FROM web_claims "
                                "WHERE task_id=? AND source_id=? ORDER BY sentence_index, id",
                                (source["task_id"], source["id"]))]


def _copies(a_claims, b_claims) -> bool:
    from . import text
    from .claims import DUPLICATE_SHINGLE, _shingles_cached
    return any(sorted(x["values"]) == sorted(y["values"]) and
               text.jaccard(_shingles_cached(x["text"]), _shingles_cached(y["text"])) >= DUPLICATE_SHINGLE
               for x in a_claims for y in b_claims)


def _listed_words(source) -> set:
    """The content words of a feed entry a monitor saw listed but did not read: its title and summary."""
    from . import text
    if not source["flags"].get("listed_only"):
        return set()
    return set(text.content_tokens(f"{source['title'] or ''} {source['metadata'].get('summary') or ''}"))


def record_listed(db, task, now) -> int:
    """Keep each feed item a finished monitor run listed and did not read (its checkpoint's `listed`, every item its
    feeds offered, relevant or not) as a source of the task: kind and retrieval mode `feed`, flags.listed_only, its
    title and summary, no claims (nothing was read). So every update the run saw is counted and classed, irrelevant
    ones as such (spec 5.11, brief 7 A). An item already a source of the task is not added again. Caller owns the txn.
    Returns the number added."""
    from urllib.parse import urlsplit
    from .extract import canonical_url, registrable_domain
    have = {r[0] for r in db.execute("SELECT canonical_url FROM web_sources WHERE task_id=?", (task["id"],))}
    added = 0
    for item in (task.get("checkpoint") or {}).get("listed") or []:
        url = str(item.get("url") or "") if isinstance(item, dict) else ""
        canonical = canonical_url(url)
        if not url.startswith(("http://", "https://")) or canonical in have:
            continue
        state.save_source(db, task["id"], {
            "url": url, "canonical_url": canonical, "domain": registrable_domain(urlsplit(url).hostname or ""),
            "title": str(item.get("title") or "")[:500], "kind": "feed",
            "published_at": state.finite(item.get("published_at")), "retrieved_at": task.get("finished_at") or now,
            "retrieval_mode": "feed", "flags": {"listed_only": True},
            "metadata": {"summary": str(item.get("summary") or "")[:400], "feed": str(item.get("feed") or "")[:500]}},
            now)
        have.add(canonical)
        added += 1
    return added


def classify(db, task_id, source_ids, *, project, topic, now) -> list[dict]:
    """Judge `source_ids` (web_sources ids, in that order: earliest first) for the subject of task `task_id` whose
    project is `project` and whose words are `topic`; store one row per source (replacing an earlier judgement of the
    same pair) and return the rows. Caller owns the transaction."""
    from . import knowledge, text
    held = knowledge.rows(db, f"status IN ({','.join('?' * len(state.LIVE_KNOWLEDGE))})", state.LIVE_KNOWLEDGE)
    for item in held:
        _known(db, item)
    words = set(text.content_tokens(topic or ""))
    seen, out = [], []
    for sid in source_ids:
        row = db.execute("SELECT id, task_id, canonical_url, content_sha256, published_at, title, flags, metadata "
                         "FROM web_sources WHERE id=?", (sid,)).fetchone()
        if row is None:
            continue
        source = dict(zip(("id", "task_id", "url", "digest", "published_at", "title", "flags", "metadata"), row))
        source["flags"], source["metadata"] = state.loads(source["flags"], {}), state.loads(source["metadata"], {})
        found = _claims(db, source)
        hits = [(c, i) for c in found for i in held if _matches(c, i)]
        inside = [(c, i) for c, i in hits if i["project"] is None or i["project"] == project]
        best_in = max((_strength(c, i) for c, i in inside), default=(0.0, 0.0))
        best_out = max((_strength(c, i) for c, i in hits if (c, i) not in inside), default=(0.0, 0.0))
        cls, against, repeat_of = None, None, None
        if hits and best_out > best_in:
            cls = "other_project"
            against = max(((c, i) for c, i in hits if (c, i) not in inside), key=lambda p: _strength(*p))[1]
        if cls is None and inside:
            c, against = max(inside, key=lambda p: (_strength(*p), p[1]["status"] == "accepted", p[1]["version"]))
            if _older(c, against):
                cls = "older_period"
        if cls is None:
            first = next((s for s, cl in seen if (source["digest"] and s["digest"] == source["digest"])
                          or s["url"] == source["url"] or _copies(found, cl)), None)
            if first is not None:
                cls, repeat_of = "repeat", first["id"]
        if cls is None and inside:
            cls = _verdict(c, against)
        if cls is None:
            said = [set(text.content_tokens(c["text"])) for c in found] or [_listed_words(source)]
            cls = "new" if any(len(words & w) >= 2 for w in said) else "irrelevant"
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
