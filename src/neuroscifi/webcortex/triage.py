"""Update triage (V1 K7, spec section 5.11): each new dated source, judged for a task's subject, gets one class from
stored rows (web_sources, web_claims, web_knowledge), first match wins:

  other_project  its claims match an item of another project better than any standing item or item of the subject's
                 project (`project`: the subject task's);
  older_period   it states the subject of a held item about an earlier period (its period before the item's, `_period`);
  repeat         same origin as an earlier source of the set (the same content digest or address, or a claim copied
                 almost word for word with the same values: claims.DUPLICATE_SHINGLE): a copied correction is a repeat
                 of its first copy;
  changes        it states another value (or the opposite) of a held item of the subject's scope;
  confirms       it states the same value of such an item, whatever its words: values compared by normalised amount
                 and currency or unit ("EUR 40,000" is 40000 euros);
  new            it shares at least two content words with the subject but no held item;
  irrelevant     anything else.

What an item is about (`_known`): the content words its sentences (its statement and the claims it was made from)
share, without values, their units and currencies, time and reporting words (claims' key exclusions). A claim is about
the item (`_matches`) when it says those words (all of them, or all but one that is not a name when there are three
or more: the verb a sentence puts them with, "holds" or "held"), whatever it wraps them in ("Revised in 2026, ...",
"..., the office said"), its values can be compared with the item's, and no word of its own sits inside them or a name
next to the item's name ("Atlas North", "the Varga Kids clinic" are other subjects than "Atlas", "the Varga clinic").
Without values on either side, the same key, or a key sharing the subject with another value (knowledge.
shares_subject: "metric" against "imperial"), matches too. Among the subject's items the closest match wins (by the
share of its words said, by key, then by wording), the owner's accepted item before a provisional one. A source a
monitor saw listed in a feed but did not read (flags.listed_only, no claims) is judged by its title and summary words:
new or irrelevant.

When a statement is about (`_period`): a year or date it states that is not the fact's value counts only when the
clause carrying the value is about that past (past tense, no present-state word such as "is", "now", "still"), or
when it says "as of" it; else its event date from elsewhere, else when it was published (an item the owner stated:
when it was stated). "Revised in 2026, the budget is now 45000 euros" is about now; "was 30000 euros at the 2025
edition" about 2025.

The row stores the item and version it was judged against. A count is never kept: `counts` recomputes it from the
rows. No model, no network."""
from __future__ import annotations

from datetime import datetime, timezone
import re

from . import state, temporal, text as T

CLASSES = ("other_project", "older_period", "repeat", "changes", "confirms", "new", "irrelevant")
_ROW = ("task_id", "source_id", "class", "knowledge_id", "knowledge_version", "repeat_of", "project", "judged_at")
_TEMPORAL = ("date", "year")
# the clauses of a sentence: at a comma before a word (never inside "40,000" or "May 3, 2027"), a semicolon, a colon
# or a dash between words
_CLAUSE = re.compile(r",\s+(?=\D)|;\s*|:\s+|\s[–—-]\s")
# a word saying the clause states the present state, whatever year frames it
_NOW = re.compile(r"\b(?:is|are|am|has|have|now|currently|still|remains?|stands?|today|nowadays|at\s+present)\b",
                  re.IGNORECASE)
# past forms temporal._PAST_WORD does not hold (not those that are also present forms: cost, set, put, cut)
_PAST_IRREGULAR = re.compile(r"^(?:paid|said|rose|fell|grew|stood|kept|gave|got|spent|bought|brought|met|sent|told|"
                             r"led|saw|chose|drew|flew|knew|rang|sank|stole|swam|threw|wore)$")
_AS_OF = re.compile(r"\bas\s+of\b", re.IGNORECASE)
# an amount after its currency code ("EUR 40,000"), which text.values reads as a plain number
_CODE_AMOUNT = re.compile(rf"\b(usd|eur|gbp|jpy|chf)\s?({T._NUM})(?!\d|[.,]\d)", re.IGNORECASE)
# the words of a value: units, currencies and the counted nouns text.values knows
_VALUE_WORDS = frozenset(T._CURRENCY_WORD) | frozenset(T._UNIT_CANONICAL) | frozenset(T._UNITS)


def _stems(sentence) -> frozenset:
    return frozenset(T.stem(t) for t in T.content_tokens(sentence or ""))


def _amounts(sentence, values) -> list:
    """The sentence's values with an amount after a currency code read as money ("EUR 40,000" -> "EUR 40000")."""
    codes = {T._num(m.group(2)): T._CURRENCY_WORD[m.group(1).lower()] for m in _CODE_AMOUNT.finditer(sentence or "")}
    out = []
    for v in values or ():
        kind, _, x = T.value_kind(v)
        out.append(f"{codes[x]} {T._fmt(x)}" if kind == "number" and x in codes else v)
    return out


def _kept(sentence) -> list:
    """[(stem, is a name)] of the words that can say what a sentence is about, in order: no stopword, number, value
    word (unit, currency, the noun a number counts), time or reporting word (claims' key exclusions). A name as
    claims.claim_key tells one: letters with digits, a capital past the first word, or an acronym."""
    from . import claims
    counted = set(T.value_nouns(sentence or "").values())
    out = []
    for i, tok in enumerate(T.tokens(sentence or "", keep_case=True)):
        low = tok.lower()
        if low in T.STOPWORDS or T.is_version(low) or T.is_number(low) or len(low) < 2 or low in _VALUE_WORDS:
            continue
        st = T.stem(low)
        if low in claims._KEY_EXCLUDE or st in claims._KEY_EXCLUDE_STEMS or st in counted:
            continue
        name = (any(c.isdigit() for c in tok) and any(c.isalpha() for c in tok)) or (tok[:1].isupper() and i > 0) \
            or (len(tok) > 1 and tok.isupper())
        out.append((st, name))
    return out


def _known(db, item) -> None:
    """The item's keys (its own, its statement's, those of the claims it was made from, still held), the words of its
    statement and of those claims, what it is about (the words all of them share, `_kept`) and which of those are
    names, kept on the item for matching."""
    from . import claims
    from .consolidate import _read_values
    keys, said = {item["key"], claims.claim_key(item["statement"])}, [item["statement"]]
    ids = [str(c) for c in item.get("supporting") or []]
    if ids:
        for key, sentence in db.execute(f"SELECT key, text FROM web_claims WHERE id IN ({','.join('?' * len(ids))})",
                                        ids):
            keys.add(key)
            said.append(sentence)
    kept = [_kept(x) for x in said]
    subject = frozenset.intersection(*(frozenset(s for s, _ in k) for k in kept))
    item["keys"], item["words"] = {k for k in keys if k}, [_stems(x) for x in said]
    item["subject"], item["names"] = subject, subject & {s for k in kept for s, name in k if name}
    item["values"] = _read_values(item)


def _another_subject(seq, subject, names) -> bool:
    """Whether the claim's words name another subject around the item's: a word of its own inside the item's words
    ("the Atlas North review budget", "the Atlas travel budget") or a name next to the item's name ("North Atlas")."""
    first = {}
    for j, (st, _) in enumerate(seq):
        first.setdefault(st, j)
    at = sorted(first[s] for s in subject if s in first)
    if len(at) >= 2 and any(seq[j][0] not in subject for j in range(at[0] + 1, at[-1])):
        return True
    return any(seq[j][1] and seq[j][0] not in subject
               for s in names if s in first for j in (first[s] - 1, first[s] + 1) if 0 <= j < len(seq))


def _matches(claim, item) -> bool:
    """Whether the claim states the item's fact (module docstring)."""
    from .consolidate import _comparable
    from .knowledge import shares_subject
    if claim["values"] and item["values"] and not _comparable(claim["values"], item["values"]):
        return False                    # "700 W" against "3 kg": whatever words they share, not one fact
    subject, seq = item["subject"], claim["kept"]
    missing = subject - {s for s, _ in seq}
    said = len(subject) >= 2 and (not missing or (len(missing) == 1 and len(subject) >= 3
                                                  and not missing & item["names"]))
    if not said and not (claim["key"] in item["keys"] or (not claim["values"] and not item["values"] and any(
            shares_subject(k, claim["key"]) for k in item["keys"]))):
        return False
    return not _another_subject(seq, subject, item["names"])


def _strength(claim, item) -> tuple:
    """How closely a claim matches an item: by the share of the item's words it says, by key (1 for the same key),
    then by wording (the stems it shares with the closest of the item's sentences), which decides between items whose
    keys match alike."""
    from .consolidate import _similar
    words = _stems(claim["text"])
    have = {s for s, _ in claim["kept"]}
    return (len(item["subject"] & have) / len(item["subject"]) if item["subject"] else 0.0,
            max(1.0 if k == claim["key"] else _similar(k, claim["key"]) for k in item["keys"]),
            max(T.jaccard(words, w) for w in item["words"]))


def _verdict(claim, item) -> str:
    """changes or confirms: the opposite, or another value, changes it; the same value confirms it. Without a value on
    either side, the same key or one of the item's sentences said word for word confirms; another key sharing the
    subject states another value."""
    from .consolidate import _compare
    if claim["polarity"] != item["polarity"]:
        return "changes"
    if claim["values"] or item["values"]:
        return "confirms" if _compare(claim["values"], claim["polarity"], item)[0] == "same" else "changes"
    words = _stems(claim["text"])
    return "confirms" if claim["key"] in item["keys"] or any(w and w <= words for w in item["words"]) else "changes"


def _day(ts) -> object:
    return datetime.fromtimestamp(ts, timezone.utc).date()


def _slot(values) -> set:
    """The comparison groups of a fact's value (text.value_kind): its values other than dates and years, else its
    dates' and years' (a deadline, an arrival day)."""
    kinds = [T.value_kind(v) for v in values or ()]
    return {g for k, g, _ in kinds if k not in _TEMPORAL} or {g for _, g, _ in kinds}


def _past(clause) -> bool:
    """Past tense (temporal._PAST_WORD or another past form) and no word of the present state (_NOW)."""
    if _NOW.search(clause or ""):
        return False
    return any(w.islower() and (temporal._PAST_WORD.match(w) or _PAST_IRREGULAR.match(w))
               for w in temporal._WORD.findall(clause or ""))


def _period(sentence, values, event_at, stated_at, slot):
    """When a statement is about (module docstring): the earliest of the dates and years it states that are not its
    value (`slot`: the value's comparison groups), each when the clause carrying the value is past or the date's own
    clause says "as of", and of an event date that is not one it states; else when it was stated (`stated_at`);
    None for an undated one."""
    clauses = [c for c in _CLAUSE.split(sentence or "") if c.strip()] or [sentence or ""]
    said = [(i, T.value_kind(v)) for i, c in enumerate(clauses) for v in _amounts(c, T.values(c))]
    carrying = {i for i, (_, g, _) in said if g in slot}
    past = all(_past(clauses[i]) for i in carrying) if carrying else _past(sentence)
    found, days = [], set()
    for i, (kind, group, at) in said:
        if kind not in _TEMPORAL:
            continue
        if kind == "date":
            days.add(_day(at))
        if group not in slot and (past or _AS_OF.search(clauses[i])):
            found.append(at if kind == "date" else temporal._day(at, 1, 1))
    if event_at is not None and _day(event_at) not in days:
        found.append(event_at)          # an event date from outside the sentence (extraction, the page's dating)
    found = [t for t in found if t is not None]
    return min(found) if found else stated_at


def _older(claim, item) -> bool:
    """An item published by a source is about the state when published, as a claim is; one you stated (no publication)
    is about when you stated it, and only a claim that says its own period can be before it: a source that merely
    appeared before your statement (the one you accepted it from, a copy) is not about an earlier period."""
    slot = _slot(item["values"])
    if item.get("published_at") is not None:
        mine = _period(claim["text"], claim["values"], claim["event_at"], claim["published_at"], slot)
        theirs = _period(item["statement"], item["values"], item["event_at"], item["published_at"], slot)
    else:
        mine = _period(claim["text"], claim["values"], claim["event_at"], None, slot)
        stated = next((item[k] for k in ("valid_from", "created_at") if item.get(k) is not None), None)
        theirs = _period(item["statement"], item["values"], item["event_at"], stated, slot)
    return mine is not None and theirs is not None and mine < theirs


def _claims(db, source):
    return [{"id": r[0], "key": r[1], "text": r[2], "polarity": r[3], "values": _amounts(r[2], state.loads(r[4], [])),
             "event_at": r[5], "published_at": r[6] if r[6] is not None else source["published_at"],
             "kept": _kept(r[2])}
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
        best_in = max((_strength(c, i) for c, i in inside), default=(0.0, 0.0, 0.0))
        best_out = max((_strength(c, i) for c, i in hits if (c, i) not in inside), default=(0.0, 0.0, 0.0))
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


_OF_FAMILY = " AND source_id IN (SELECT s.id FROM web_sources s JOIN web_tasks t ON t.id = s.task_id WHERE t.family=?)"


def counts(db, task_id, family=None) -> dict:
    """Recomputed from the stored rows now: {"sources", "distinct" (not a repeat), "by_class"}. `family`: only the
    sources a task of that Pocket family read (what a phone not marked as the owner's may count, whatchanged)."""
    by = dict(db.execute("SELECT class, count(*) FROM web_update_classes WHERE task_id=?"
                         f"{'' if family is None else _OF_FAMILY} GROUP BY class",
                         (task_id,) if family is None else (task_id, family)).fetchall())
    total = sum(by.values())
    return {"sources": total, "distinct": total - by.get("repeat", 0), "by_class": {c: by.get(c, 0) for c in CLASSES}}


def not_counted(db, task_id, family=None) -> int:
    """Updates a monitor's feeds listed that were not kept (checkpoint `listed_cut`: past orchestrator.MAX_LISTED), so
    are neither classed nor in `counts`, summed over the runs whose sources were judged for task `task_id` (`family`:
    only that Pocket family's runs, as counts)."""
    return int(db.execute("SELECT coalesce(sum(json_extract(t.checkpoint, '$.listed_cut')), 0) FROM web_tasks t WHERE "
                          "json_valid(t.checkpoint) AND t.id IN (SELECT s.task_id FROM web_update_classes u JOIN "
                          "web_sources s ON s.id = u.source_id WHERE u.task_id=?)"
                          f"{'' if family is None else ' AND t.family=?'}",
                          (task_id,) if family is None else (task_id, family)).fetchone()[0] or 0)


def rows(db, task_id) -> list[dict]:
    return [dict(zip(_ROW, r)) for r in db.execute(f"SELECT {','.join(_ROW)} FROM web_update_classes WHERE task_id=? "
                                                   "ORDER BY source_id", (task_id,))]
