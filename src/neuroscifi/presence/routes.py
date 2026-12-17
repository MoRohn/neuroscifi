"""Presence endpoints: one efficient channel per app (docs/presence/PRESENCE_CORTEX_ARCHITECTURE.md §Channel).

Console (loopback, per-start token): GET /api/presence?since=<version>&wait=<s> is a long-poll. The handler
re-derives every POLL_STEP seconds on the server and answers as soon as the version differs from `since`, or with
{"unchanged": true} after `wait` seconds; the page keeps exactly one such request open while it is visible.

Pocket (paired devices, 512-byte bodies, 10 s request deadline): POST /api/presence {"since": <version>} is a
conditional poll answered at once; the page asks every 2 s while something runs and every 10 s when idle (every 2 s
for 30 s after it sends a question), and not at all while hidden. Family scope: only the family's own tasks.
POST /api/presence/expression (both apps): how the entity may express one task (expression.py). Pocket may ask only
about its family's own tasks; any other task gets the reply of a task that does not exist.
POST /api/presence/meaning (both apps): what clauses on the screen are about, and how their ideas stand to each other
(meaning.py, expression.relate), for the entity's shape, and one of them as a thing it can make (drawing.py). Pocket's body may take 1 KiB, as a question's.
Each state carries `seq` (aggregator._seq): the clients drop a reading numbered at or below the last one applied.
"""
from __future__ import annotations

import re
import time

from . import aggregator

MAX_WAIT = 20.0
POLL_STEP = 0.35
VERSION = re.compile(r"^[0-9a-f]{1,64}$")


def _since(value):
    from ..instance.errors import ValidationError
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not VERSION.match(value):
        raise ValidationError("since must be a version string returned by this endpoint")
    return value


def console_state(c, q):
    """Long-poll handler body for the console route (c: console _Context, q: parsed query)."""
    from ..instance.errors import ValidationError
    unknown = sorted(set(q) - {"since", "wait"})
    if unknown:
        raise ValidationError("unknown query parameter(s): " + ", ".join(unknown))
    since = _since((q.get("since") or [None])[-1])
    try:
        wait = float((q.get("wait") or ["0"])[-1])
    except ValueError:
        raise ValidationError("wait must be a number of seconds") from None
    if not 0 <= wait <= MAX_WAIT:
        raise ValidationError(f"wait must be between 0 and {MAX_WAIT:g} seconds")
    server = c.server
    clock = server.clock if server is not None else time.time
    stop = getattr(server, "worker_stop", None)
    worker = getattr(server, "worker", None)
    deadline = time.monotonic() + wait
    now = c.now
    while True:
        state = aggregator.derive(c.db, c.path, now, worker_alive=(worker.is_alive() if worker is not None else None))
        if since is None or state["version"] != since:
            return state
        if time.monotonic() >= deadline:
            return {"unchanged": True, "version": since, "ts": now}
        if stop is not None:
            if stop.wait(POLL_STEP):
                return {"unchanged": True, "version": since, "ts": now}
        else:
            time.sleep(POLL_STEP)
        now = clock()


def console_scene(c, b):
    """POST /api/presence/scene {"concept": "..."}: a Tier C proposal from the local model (or a fallback)."""
    from ..instance.errors import ValidationError
    from . import scene_spec
    if set(b) != {"concept"}:
        raise ValidationError("body must be {\"concept\": \"...\"}")
    concept = b["concept"]
    if not isinstance(concept, str) or not re.match(scene_spec.CONCEPT, concept):
        raise ValidationError("concept must be 1-48 lowercase letters and spaces")
    return scene_spec.propose(c.db, c.path, concept)


TASK_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,200}$")


def _expression_request(b) -> str | None:
    """What is wrong with an expression request's body, or None (the same check for both apps)."""
    from . import expression
    if set(b) != {"task_id", "moment", "deliberate"} or not isinstance(b["deliberate"], bool):
        return 'body must be {"task_id": "...", "moment": "asked"|"found", "deliberate": true|false}'
    if not isinstance(b["task_id"], str) or not TASK_ID.match(b["task_id"]) or b["moment"] not in expression.MOMENTS:
        return "task_id or moment is not valid"
    return None


def console_expression(c, b):
    """POST /api/presence/expression {"task_id", "moment", "deliberate"}: what the question is about, measured here
    (deliberate false), or a composition by the local model (true); or a status that says why there is none."""
    from ..instance.errors import ValidationError
    from . import expression
    if wrong := _expression_request(b):
        raise ValidationError(wrong)
    if b["deliberate"]:
        return expression.propose(c.db, c.path, b["task_id"], b["moment"])
    return expression.reading(c.db, c.path, b["task_id"])


def heavy(text) -> bool:
    """Words about danger or grief, or the fixed words said to someone in danger (dialogue/danger_help.py): the entity
    stays a calm presence about them. It makes no thing of them, takes no figure from them, lights nothing, and no model
    is asked to read, relate or draw them (Day 1, Reduce Motion package)."""
    from ..dialogue import cues, danger_help
    words = " ".join(str(text or "").split())
    if not words:
        return False
    fixed = (*danger_help.TEXT.values(), *danger_help.AGAIN.values(), *danger_help.OTHER.values(), *danger_help.URGENT.values(), *danger_help.AMOUNT.values())
    for t in fixed:      # the whole help text, or one of its clauses as the page measures it
        t = " ".join(t.split())
        if t[:80] in words or (len(words) >= 12 and words in t):
            return True
    return cues.danger(words) is not None or cues.read(words).situation == "heavy"


CALM = {"status": "calm"}    # the answer about heavy words: nothing to read, relate or draw


def _meaning_request(b, model=lambda db: True):
    """(what is wrong, the call to make) for a request about the words on the screen: {"texts": [...]}, what each clause is
    about (`model(db)` False: by words only, no model call), {"text": "...", "ideas": [...]}, how the ideas of one
    exchange stand to each other, or {"text": "...", "idea": "..."}, one of them as a thing the entity can make."""
    wrong, call = _meaning_call(b, model)
    texts = b.get("texts") if set(b) == {"texts"} else [b.get("text")]
    if not wrong and call and any(isinstance(t, str) and heavy(t) for t in texts):
        return None, lambda db, path, who: dict(CALM)
    return wrong, call


def _meaning_call(b, model):
    from . import drawing, expression, meaning
    if set(b) == {"texts"}:
        return meaning.wrong(b["texts"]), lambda db, path, who: meaning.readings(db, path, b["texts"], model=model(db))
    if set(b) == {"text", "ideas"}:
        return expression.wrong_exchange(b["text"], b["ideas"]), lambda db, path, who: expression.relate(db, path, b["text"], b["ideas"], who=who)
    if set(b) == {"text", "idea"}:
        return drawing.wrong(b["text"], b["idea"]), lambda db, path, who: drawing.draw(db, path, b["text"], b["idea"], who=who)
    return 'body must be {"texts": [...]}, {"text": "...", "ideas": [...]} or {"text": "...", "idea": "..."}', None


def console_meaning(c, b):
    """POST /api/presence/meaning: the meaning of clauses already on the owner's screen (meaning.py, expression.relate, drawing.draw),
    for the entity's shape. Nothing of them is kept."""
    from ..instance.errors import ValidationError
    wrong, call = _meaning_request(b)
    if wrong:
        raise ValidationError(wrong)
    return call(c.db, c.path, "console")


EXCHANGED_TURNS = 8     # the family's latest conversation turns and research tasks the words may come from
EXCHANGED_SHARE = 0.8   # how many of the words must be words of them (the page adds a state word or an ellipsis)
_WORD = re.compile(r"[^\W_]+")


def exchanged(db, text, family, own) -> bool:
    """Day 1 (SEC-05): whether the words a paired device asks to relate are words the bridge itself sent or received
    for that family: its latest conversation turns (dialogue/store.py, as pocket/server.py talk_person names its
    person) and its latest research tasks, question and result. Every idea is checked by the route's own rule (a word
    of the text); here at least EXCHANGED_SHARE of the text's words, so a phone cannot have the owner's model read free
    text of its own."""
    import json

    from ..dialogue import store as dstore
    from ..pocket.server import talk_person
    from ..webcortex import state as wstate
    digest = wstate.family_digest(db, family)
    seen = []
    for t in dstore.turns(db, talk_person(digest, own), limit=EXCHANGED_TURNS):
        seen += [t.get("said") or "", t.get("reply") or ""]
    for (tid,) in db.execute("SELECT id FROM web_tasks WHERE family=? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                             (digest, EXCHANGED_TURNS)).fetchall():
        task = wstate.task(db, tid)
        seen += [task.get("objective") or "", json.dumps(task.get("result"), ensure_ascii=False)]
    known = {w.casefold() for line in seen for w in _WORD.findall(line)}
    words = [w.casefold() for w in _WORD.findall(text)]
    return bool(words) and sum(w in known for w in words) >= EXCHANGED_SHARE * len(words)


def pocket_meaning(server, token, data):
    """(status, body) for Pocket's POST /api/presence/meaning: console_meaning's answers for a paired device, about words
    it has already sent or been sent. It reads no record of anyone. PermissionError (unknown credential) -> 403."""
    family = server.store.family(token)
    # Day 1 package 4 (review item 6): the clauses of the `texts` form reach the model only when each is words exchanged
    own = server.store.is_own(family)
    wrong, call = _meaning_request(data, lambda db: all(exchanged(db, t, family, own) for t in data["texts"]))
    if wrong:
        raise ValueError(wrong)
    from ..pocket.server import research_db
    db = research_db(server)
    if db is None:
        return 200, {"status": "unavailable", "reason": "not_shared"}
    try:
        if set(data) == {"text", "ideas"} and not exchanged(db, data["text"], family, own):
            return 200, {"status": "unavailable"}           # Day 1 (SEC-05): no model call for words not exchanged
        reply = call(db, server.instance_db, str(family))
        # why there is none (busy, asleep, not on this machine) would tell a phone what the owner's machine is doing
        return 200, reply if reply["status"] == "ok" else {"status": "unavailable"}
    finally:
        db.close()


def pocket_state(server, token, data):
    """(status, body) for Pocket's POST /api/presence. PermissionError (unknown credential) propagates -> 403."""
    family = server.store.family(token)
    if not set(data) <= {"since"}:
        raise ValueError()
    since = data.get("since")
    if since is not None and (not isinstance(since, str) or not VERSION.match(since)):
        raise ValueError()
    from ..pocket.server import research_db
    db = research_db(server)
    if db is None:
        state = aggregator.unavailable("family", "Research is not shared with linked devices; nothing to show")
    else:
        from ..webcortex import state as wstate
        try:
            digest = wstate.family_digest(db, family)
            state = aggregator.derive(db, server.instance_db, time.time(), family=digest, voice=False)
        finally:
            db.close()
    if since is not None and state["version"] == since:
        return 200, {"unchanged": True, "version": since}
    return 200, state


def pocket_expression(server, token, data):
    """(status, body) for Pocket's POST /api/presence/expression: console_expression's answers, about the family's own
    tasks only (as pocket_state shows them). One lookup by id and family decides, so a task of another scope and a task
    that does not exist take the same path to the same reply. PermissionError (unknown credential) propagates -> 403."""
    family = server.store.family(token)
    if wrong := _expression_request(data):
        raise ValueError(wrong)
    from ..pocket.server import research_db
    from ..webcortex import state as wstate
    from . import expression
    db = research_db(server)
    if db is None:
        return 200, {"status": "unavailable", "reason": "not_shared"}
    try:
        task_id = data["task_id"]
        if db.execute("SELECT 1 FROM web_tasks WHERE id=? AND family=?",
                      (task_id, wstate.family_digest(db, family))).fetchone() is None:
            return 200, {"status": "unknown_task"}
        if data["deliberate"]:
            out = expression.propose(db, server.instance_db, task_id, data["moment"])
            return 200, {k: v for k, v in out.items() if k not in ("code", "model")}      # the page uses neither
        return 200, expression.reading(db, server.instance_db, task_id)
    finally:
        db.close()


__all__ = ["console_expression", "console_meaning", "console_scene", "console_state", "pocket_expression", "pocket_meaning",
           "pocket_state"]
