"""Request-local selection. References never outlive the reply or become evidence."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
import re
import sqlite3
import time
import unicodedata

from ..webcortex import knowledge, memory_gate
from . import route

MAX_ROWS, MAX_CHARS = 4096, 2_000_000
INDEX_SECONDS, CHECK_SECONDS = 0.20, 1.5
ANSWER_MODELS = frozenset({"qwen3-30b-a3b-instruct-2507-fp8", "qwen3-30b-a3b-instruct-2507-q8_0"})


def lexical(text, items):
    return [(k["id"], str(k["statement"])) for k in items if k.get("status") == "accepted" and not k.get("stale")
            and not k.get("contested") and len(route.tokens(text) & route.tokens(k["statement"])) >= 2][:2]


def proposal(items, retrieval):
    """Evaluation thresholds for the shipped pair only. A floor bounds unseen scores."""
    models = retrieval.get("models", {})
    if (retrieval.get("mode") != "semantic" or retrieval.get("ranked_by") != "rerank"
            or models.get("rerank") != "qwen3-reranker-0.6b" or models.get("embed") != "qwen3-embedding-0.6b"):
        return "unsupported"
    scores = [r.get("score") for r in items[:2]]
    if len(scores) == 1:
        scores.append(retrieval.get("floor"))
    if not scores or any(type(s) not in (int, float) or not 0 <= s <= 1 for s in scores):
        return "unknown"
    if scores[0] < 0.25 or scores[0] - scores[1] < 0.10:
        return "ambiguous"
    return "check"


def current(db, item, project, now):
    return any(r["version"] == item["version"] and r["statement"] == item["statement"]
               for r in knowledge.dialogue_rows(db, project, now, kid=item["id"]))


def select(db, text, now, project, gateway, result, *, spoken=False):
    """Use lexical admission first. One additional call only on a miss, never during voice."""
    items = result["items"]
    matches = dict(lexical(text, items))
    if matches:
        return [i for i in items if i["id"] in matches and len(i["statement"]) <= 300], "lexical"
    if not items:
        return [], "empty"
    reason = proposal(items, result["retrieval"])
    if reason != "check":
        return [], reason
    top = items[0]
    if spoken or len(text) > 500 or len(top["statement"]) > 300 or not gateway:
        return [], "budget"
    if gateway.cfg.model not in ANSWER_MODELS:
        return [], "unsupported_answer_model"
    if gateway.locality()[0] != "loopback" or not current(db, top, project, now):
        return [], "unavailable"
    start = time.monotonic()
    check = memory_gate.confirm(db, None, text, [top], timeout=CHECK_SECONDS, gateway=gateway)
    elapsed = time.monotonic() - start
    if elapsed > CHECK_SECONDS or check.get("status") != "checked":
        return [], "skipped"
    if check.get("confirmed") != [top["id"]] or check.get("refused"):
        return [], "refused"
    if not current(db, top, project, now + elapsed):
        return [], "changed"
    return [top], "confirmed"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def scope(project):
    return digest(project) if project is not None else None


def excluded(db, person):
    return {r[0] for r in db.execute("SELECT turn_id FROM dialogue_facts WHERE person=? AND "
                                     "(state='replaced' OR doubt=1)", (person,))}


def visible(t, tag, since, now, omit):
    return (since <= t["at"] <= now and t["id"] not in omit and not t["detail"].get("pending")
            and t["detail"].get("project_scope") == tag)


def eligible(t, tag, since, now, omit):
    return (visible(t, tag, since, now, omit) and t["situation"] != "heavy"
            and not {"question", "risk", "heavy"}.intersection(t["detail"].get("cues", ()))
            and not t["said"].rstrip().endswith(("?", "？")))


def terms(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    words = route.tokens(text)
    for token in re.findall(r"[^\W_]+", text):
        if token.isascii():
            continue
        if re.search(r"[一-鿿ぁ-ヿ]", token):
            words.update(token[i:i + 2] for i in range(len(token) - 1))
        elif len(token) >= 3:
            words.add(token)
    return words


def passage(text, query):
    """Whole sentences, expanding to adjacent context. Abstain on an oversized match."""
    if len(text) <= 300:
        return 0, len(text)
    edges = [0, *(m.end() for m in re.finditer(r"(?<=[.!?])\s+|[。！？]|\n+", text)), len(text)]
    i = max(range(len(edges) - 1), key=lambda i: len(query & terms(text[edges[i]:edges[i+1]])))
    left, right = edges[i:i+2]
    if right - left > 300 or len(query & terms(text[left:right])) < 2:
        return None
    if i and right - edges[i-1] <= 300:
        left = edges[i-1]
    if i+2 < len(edges) and edges[i+2] - left <= 300:
        right = edges[i+2]
    return left, right


def _rows(db, person, since, now, kid=None):
    where = "AND id=?" if kid else ""
    args = (person, since, now) + ((kid,) if kid else ())
    for tid, at, said, detail, situation in db.execute(
            "SELECT id,at,said,detail,situation FROM dialogue_turns WHERE person=? AND at BETWEEN ? AND ? "
            f"{where} ORDER BY at DESC,rowid DESC LIMIT ?", (*args, MAX_ROWS)):
        yield dict(id=tid, at=at, said=said, detail=json.loads(detail), situation=situation)


def history(db, person, text, tag, since, now, omit, short, least):
    """Only keep postings for query terms. Limit both work and memory on long histories."""
    query = terms(text)
    if len(query) < 2 or len(query) > 128:
        return [], "no_query"
    until = time.monotonic() + INDEX_SECONDS
    candidates, postings, size = {}, defaultdict(set), 0
    mode = "index"
    try:
        for t in _rows(db, person, since, now):
            size += len(t["said"])
            if size > MAX_CHARS or time.monotonic() > until:
                raise TimeoutError
            if not eligible(t, tag, since, now, omit):
                continue
            shared = query & terms(t["said"])
            for word in shared:
                postings[word].add(t["id"])
            if len(shared) >= 2:
                candidates[t["id"]] = t, shared
        def score(pair):
            return sum(math.log1p(MAX_ROWS / len(postings[w])) for w in sorted(pair[1]))
        ranked = [t for t, _ in sorted(candidates.values(), key=score, reverse=True)[:12]]
    except (TimeoutError, sqlite3.Error):
        mode = "short"
        pool = [dict(t, reply="") for t in short if eligible(t, tag, since, now, omit)]
        ranked = [t for _, t in route.similar(text, pool, least=least, limit=3)]
    spans, seen = [], set()
    for t in ranked:
        section = passage(t["said"], query)
        if not section:
            continue
        a, b = section
        quote = t["said"][a:b]
        if quote in seen:
            continue
        seen.add(quote)
        spans.append(dict(id=t["id"], at=t["at"], version=digest(t["said"]), start=a, end=b, said=quote))
        if len(spans) == 3:
            break
    return spans, mode


def live(db, person, tag, since, now, spans):
    omit = excluded(db, person)
    for s in spans:
        t = next(_rows(db, person, since, now, s["id"]), None)
        if not t or not eligible(t, tag, since, now, omit) or t["at"] != s["at"] or (
                digest(t["said"]) != s["version"] or t["said"][s["start"]:s["end"]] != s["said"]):
            return False
    return True
