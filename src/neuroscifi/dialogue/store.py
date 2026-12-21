"""The rows of conversation (migration 39) and every way they leave.

A person is OWNER or a Pocket family's digest; every read takes the person, so nothing crosses from one to another.
Forgetting (forget_turns, forget_learned, forget_naming) deletes, leaves the bare id in dialogue_forgotten and retires
each habit the deletion leaves without support; held()/carry() repeat that in a restored or rewritten copy. expire()
removes old text and keeps what was learned from it."""
from __future__ import annotations

import json
import re
import secrets
import time

from ..instance import store
from ..instance.errors import NotFound, ValidationError

OWNER = "owner"
THREAD_GAP = 3 * 3600.0          # a longer silence starts a new conversation
DELETION_KIND = "conversation"


def new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(16)


def _rows(db, sql, params=()):
    cur = db.execute(sql, params)
    names = [c[0] for c in cur.description]
    out = [dict(zip(names, r)) for r in cur.fetchall()]
    for r in out:
        for k in ("detail", "basis"):
            if k in r:
                r[k] = json.loads(r[k])
    return out


def thread_for(db, person, now) -> str:
    """The person's open conversation, on whatever surface it began, or a new one's id."""
    row = db.execute("SELECT thread, at FROM dialogue_turns WHERE person=? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (person,)).fetchone()
    return row[0] if row and 0 <= now - row[1] < THREAD_GAP else new_id("dh_")


_ANSWERED = "NOT coalesce(json_extract(detail,'$.pending'),0)"     # a message kept before its reply (add_pending)


def turns(db, person, *, thread=None, limit=8, since=None) -> list:
    """The latest answered turns, oldest first."""
    where, params = f"person=? AND {_ANSWERED}", [person]
    if thread is not None:
        where, params = where + " AND thread=?", params + [thread]
    if since is not None:
        where, params = where + " AND at>=?", params + [since]
    return _rows(db, f"SELECT * FROM dialogue_turns WHERE {where} ORDER BY at DESC, rowid DESC LIMIT ?",
                 (*params, limit))[::-1]


def by_request(db, person, request):
    found = _rows(db, f"SELECT * FROM dialogue_turns WHERE person=? AND request=? AND {_ANSWERED}",
                  (person, request)) if request else []
    return found[0] if found else None


def add_turn(db, *, person, thread, surface, said, reply, situation, detail, now, look_up=None, voice_session=None,
             request=None) -> str:
    """Caller owns the transaction."""
    tid = new_id("dt_")
    db.execute("INSERT INTO dialogue_turns(id,person,thread,surface,voice_session,request,said,reply,situation,look_up,"
               "detail,at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (tid, person, thread, surface, voice_session, request, said, reply, situation, look_up,
                json.dumps(detail, sort_keys=True), now))
    return tid


def add_pending(db, *, person, surface, said, now, voice_session=None, request=None) -> str:
    """Day 1 package 7 (DAY1-R05): a message kept as soon as it is received, before its reply exists, so a stop in
    mid-reply leaves it to be named at the next start. A turn like any other (every forget reaches it), marked pending
    and with no reply; `settle` gives it its reply, `drop_pending` removes it when nothing is to be kept. Own write."""
    with store.write(db):
        return add_turn(db, person=person, thread=thread_for(db, person, now), surface=surface, said=said, reply="",
                        situation="casual", detail={"pending": 1}, now=now, voice_session=voice_session,
                        request=request)


def settle(db, turn_id, *, thread, reply, situation, detail, look_up=None) -> str:
    """The reply of a kept message (add_pending). Caller owns the transaction."""
    db.execute("UPDATE dialogue_turns SET thread=?, reply=?, situation=?, look_up=?, detail=? WHERE id=?",
               (thread, reply, situation, look_up, json.dumps(detail, sort_keys=True), turn_id))
    return turn_id


def drop_pending(db, turn_id) -> None:
    """Remove a kept message that was not answered here (it went to research, or nothing is kept). Own write."""
    if db.execute("SELECT 1 FROM dialogue_turns WHERE id=? AND json_extract(detail,'$.pending')=1",
                  (turn_id,)).fetchone() is None:
        return
    with store.write(db):
        db.execute("DELETE FROM dialogue_turns WHERE id=? AND json_extract(detail,'$.pending')=1", (turn_id,))


def add_evidence(db, *, person, dimension, direction, scope, situation, source, weight, now, turn_id=None, thread=None,
                 said=None) -> str:
    """Caller owns the transaction."""
    if scope in ("always", "situation") and source in ("said", "set"):
        # Keep the old provenance for restore, but removing the replacement must not revive it.
        if dimension == "note":
            from . import cues, delivery
            if channel := delivery.choice(said):
                for old in evidence(db, person):
                    if old["dimension"] == "note" and old["scope"] == scope:
                        prior = delivery.choice(old["said"])
                        if prior and prior[0] == channel[0]:
                            db.execute("UPDATE dialogue_evidence SET state='withdrawn' WHERE id=?", (old["id"],))
            rule = cues.boundary(said or "")
            if rule:
                for old in evidence(db, person):
                    if old["dimension"] == "note" and old["scope"] == scope:
                        prior = cues.boundary(old["said"])
                        if prior and prior[0] == rule[0] and (prior[1] in ("stop", "resume")) == (rule[1] in ("stop", "resume")):
                            db.execute("UPDATE dialogue_evidence SET state='withdrawn' WHERE id=?", (old["id"],))
        else:
            db.execute("UPDATE dialogue_evidence SET state='withdrawn' WHERE person=? AND dimension=? AND scope=? "
                       "AND situation=? AND direction<>? AND source IN ('said','set') AND state='active'",
                       (person, dimension, scope, situation, direction))
    eid = new_id("de_")
    db.execute("INSERT INTO dialogue_evidence(id,person,turn_id,thread,dimension,direction,scope,situation,source,weight,"
               "said,at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (eid, person, turn_id, thread, dimension, direction, scope,
                                                            situation, source, float(weight), said, now))
    return eid


def evidence(db, person, *, active=True) -> list:
    return _rows(db, "SELECT * FROM dialogue_evidence WHERE person=?" + (" AND state='active'" if active else "")
                 + " ORDER BY at, rowid", (person,))


def habits(db, person, *, states=("adopted",)) -> list:
    return _rows(db, f"SELECT * FROM dialogue_habits WHERE person=? AND state IN ({','.join('?' * len(states))}) "
                 "ORDER BY created_at, rowid", (person, *states))


def persons(db) -> list:
    return [r[0] for r in db.execute("SELECT DISTINCT person FROM dialogue_evidence UNION SELECT DISTINCT person FROM "
                                     "dialogue_turns ORDER BY 1")]


# ---- leaving -----------------------------------------------------------------------------------------------------

def expire(db, now, keep_days) -> int:
    """Remove turns past their time; what was learned keeps its numbers (turn_id becomes NULL), so a habit's support
    falls only by a forget or a withdrawal (learn.recheck). Own transaction."""
    old = now - keep_days * 86400.0
    if db.execute("SELECT 1 FROM dialogue_turns WHERE at<? LIMIT 1", (old,)).fetchone() is None:
        return 0
    with store.write(db):
        n = db.execute("DELETE FROM dialogue_turns WHERE at<?", (old,)).rowcount
        store.bump_state_version(db)
    return n


def _exclude_sources(db, ids):
    """Pre-upgrade exchanges lack the marker that prevents raw style instructions entering recall."""
    db.executemany("UPDATE dialogue_turns SET detail=json_set(detail, '$.preference', json('true')) "
                   "WHERE id=(SELECT turn_id FROM dialogue_evidence WHERE id=? AND source IN ('said','feedback')) "
                   "AND json_extract(detail, '$.preference') IS NULL", [(i,) for i in ids])


def _drop(db, turn_ids, evidence_ids, now) -> dict:
    """Delete turns with their evidence and their voice transcript lines, and `evidence_ids`. Caller owns the write."""
    turn_ids, evidence_ids = list(turn_ids), set(evidence_ids)
    for tid in turn_ids:
        evidence_ids |= {r[0] for r in db.execute("SELECT id FROM dialogue_evidence WHERE turn_id=?", (tid,))}
        for seg, session, asked in db.execute(
                "SELECT id, session_id, json_extract(detail,'$.responding_to') FROM voice_segments WHERE "
                "speaker='neuroscifi' AND json_valid(detail) AND json_extract(detail,'$.turn')=?", (tid,)).fetchall():
            db.execute("DELETE FROM voice_segments WHERE id=? OR (session_id=? AND speaker='user' AND utterance=?)",
                       (seg, session, asked))
    _exclude_sources(db, evidence_ids)
    n = sum(db.execute("DELETE FROM dialogue_turns WHERE id=?", (t,)).rowcount for t in turn_ids)
    e = sum(db.execute("DELETE FROM dialogue_evidence WHERE id=?", (i,)).rowcount for i in evidence_ids)
    db.executemany("INSERT OR IGNORE INTO dialogue_forgotten(id,at) VALUES(?,?)",
                   [(i, now) for i in (*turn_ids, *evidence_ids)])
    from . import learn
    return {"turns": n, "evidence": e, "habits": learn.recheck(db, now)}


def logged(db, target, effects, now):
    """One deletion_log row naming the archives it made stale (checkpoints._causes reads them, so a rewrite can take
    the exchange out of each) and the state version it committed at. Nothing was there to forget: nothing is written, so
    a repeated press cannot make every archive stale again. `effects["held"]`: rows other stores removed with it
    (instance/forgetting.py holders). Caller owns the transaction."""
    if not effects["turns"] and not effects["evidence"] and not effects.get("held"):
        return effects | {"checkpoints_stale": []}
    stale = [i for (i,) in db.execute("SELECT id FROM checkpoints WHERE status='valid' ORDER BY id")]
    db.executemany("UPDATE checkpoints SET status='stale' WHERE id=?", [(i,) for i in stale])
    effects = effects | {"checkpoints_stale": stale, "state_version": store.bump_state_version(db)}
    db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
               (DELETION_KIND, target, now, json.dumps(effects, sort_keys=True)))
    return effects


def forget_turns(db, person, now, *, turn_id=None, since=None, thread=None) -> dict:
    """Forget one exchange, one conversation, everything since a time, or (none given) everything this person said,
    with what was learned from it. `learned without a turn` (expired text, settings) goes only with everything."""
    with store.write(db):
        target, effects = drop_turns(db, person, now, turn_id=turn_id, since=since, thread=thread)
        return logged(db, target, effects, now)


def drop_turns(db, person, now, *, turn_id=None, since=None, thread=None) -> tuple:
    """forget_turns inside the caller's transaction, without its deletion_log row: (the target logged() names, the
    effects). instance/forgetting.py adds what other stores held of it and logs once."""
    where, params = "person=?", [person]
    for column, op, value in (("id", "=", turn_id), ("at", ">=", since), ("thread", "=", thread)):
        if value is not None:
            where, params = f"{where} AND {column}{op}?", params + [value]
    ids = [r[0] for r in db.execute(f"SELECT id FROM dialogue_turns WHERE {where}", params)]
    if turn_id is not None and not ids:
        raise NotFound("no such exchange")
    extra = [] if len(params) > 1 else [r[0] for r in db.execute(
        "SELECT id FROM dialogue_evidence WHERE person=?", (person,))]
    return turn_id or thread or "conversation", _drop(db, ids, extra, now)


def forget_learned(db, person, now, *, dimension=None) -> dict:
    """Reset what was learned about talking with this person (all of it, or one dimension); what was said stays."""
    with store.write(db):
        ids = [r[0] for r in db.execute("SELECT id FROM dialogue_evidence WHERE person=?" + (
            " AND dimension=?" if dimension else ""), (person, dimension) if dimension else (person,))]
        return logged(db, f"learned:{dimension or 'all'}", _drop(db, (), ids, now), now)


def withdraw(db, person, evidence_id, now) -> None:
    """Switch one learned item off (it stays listed)."""
    with store.write(db):
        _exclude_sources(db, [evidence_id])
        if not db.execute("UPDATE dialogue_evidence SET state='withdrawn' WHERE id=? AND person=?",
                          (evidence_id, person)).rowcount:
            raise NotFound("no such learned item")
        from . import learn
        learn.recheck(db, now)
        store.bump_state_version(db)


def retire_habit(db, person, habit_id, now) -> None:
    """The person says a learned habit is not right: it stops now and consolidation never proposes it again."""
    with store.write(db):
        if not db.execute("UPDATE dialogue_habits SET state='retired', reason='withdrawn', changed_at=max(?,changed_at) "
                          "WHERE id=? AND person=? AND state IN ('adopted','trial')", (now, habit_id, person)).rowcount:
            raise NotFound("no such learned habit")
        store.bump_state_version(db)


def set_preference(db, person, dimension, direction, now, *, situation="any", said=None) -> str:
    """The person sets a preference themselves: the strongest standing evidence. direction 0 clears the dimension."""
    from . import delivery, style
    if isinstance(dimension, str) and dimension in delivery.CONTROLS and direction in (-1, 0, 1):
        with store.write(db):
            if not direction:
                ids = [r["id"] for r in evidence(db, person, active=False) if r["dimension"] == "note"
                       and (pair := delivery.choice(r["said"])) and pair[0] == dimension]
                logged(db, f"learned:{dimension}", _drop(db, (), ids, now), now)
                return ""
            eid = add_evidence(db, person=person, dimension="note", direction=0, source="set", weight=4,
                               scope="always", situation="any", now=now, said=delivery.CONTROLS[dimension][1 if direction < 0 else 2])
            store.bump_state_version(db)
            return eid
    if not isinstance(dimension, str) or dimension not in style.DIMENSIONS or direction not in (-1, 0, 1):
        raise ValidationError("choose one of: " + ", ".join(style.DIMENSIONS) + "; and less, more or natural")
    if direction == 0:
        forget_learned(db, person, now, dimension=dimension)
        return ""
    with store.write(db):
        eid = add_evidence(db, person=person, dimension=dimension, direction=direction, source="set", weight=4, now=now,
                           scope="always" if situation == "any" else "situation", situation=situation, said=said)
        store.bump_state_version(db)
    return eid


def forget_naming(db, names, now) -> int:
    """A partner was forgotten (governance.scrub_roots): every exchange that names them goes whole, live and in a
    replayed copy. Caller owns the transaction. Returns the rows removed."""
    rx = [re.compile(rf"(?<!\w){re.escape(n)}(?!\w)", re.IGNORECASE) for n in names if n and n.strip()]
    if not rx:
        return 0
    ids = [i for i, *texts in db.execute("SELECT id, said, reply, coalesce(look_up,'') FROM dialogue_turns")
           if any(r.search(t) for r in rx for t in texts)]
    learned = [i for i, t in db.execute("SELECT id, said FROM dialogue_evidence WHERE said IS NOT NULL")
               if any(r.search(t) for r in rx)]
    out = _drop(db, ids, learned, now) if ids or learned else {"turns": 0, "evidence": 0}
    return out["turns"] + out["evidence"]


def held(db) -> dict:
    """What a restored or rewritten copy must not bring back."""
    return {"forgotten": db.execute("SELECT id, at FROM dialogue_forgotten").fetchall(),
            "withdrawn": [r[0] for r in db.execute("SELECT id FROM dialogue_evidence WHERE state='withdrawn'")],
            "retired": db.execute("SELECT id, reason, changed_at FROM dialogue_habits WHERE state='retired'").fetchall()}


def carry(live: dict | None, copy, now=None) -> dict:
    """Repeat the live file's forgets, withdrawals and retirements in `copy`, and the expiry by the settings it was given:
    an exchange that had left the live file by its age does not come back with an older archive. Caller owns the
    transaction."""
    from . import config
    now = time.time() if now is None else now
    late = copy.execute("DELETE FROM dialogue_turns WHERE at<?", (now - config.get(copy)["keep_days"] * 86400.0,)).rowcount
    if not live:
        return {"expired": late} if late else {}
    copy.executemany("INSERT OR IGNORE INTO dialogue_forgotten(id,at) VALUES(?,?)", live["forgotten"])
    gone = {i for i, _ in live["forgotten"]}
    ids = [i for (i,) in copy.execute("SELECT id FROM dialogue_turns") if i in gone]
    learned = [i for (i,) in copy.execute("SELECT id FROM dialogue_evidence") if i in gone]
    _exclude_sources(copy, live["withdrawn"])
    copy.executemany("UPDATE dialogue_evidence SET state='withdrawn' WHERE id=?", [(i,) for i in live["withdrawn"]])
    copy.executemany("UPDATE dialogue_habits SET state='retired', reason=?, changed_at=? WHERE id=?",
                     [(reason, at, i) for i, reason, at in live["retired"]])
    out = _drop(copy, ids, learned, now) | {"expired": late}
    from ..instance import forgetting      # what another store removed with a forget leaves the copy too
    for holder in forgetting.holders():
        if holder.replay is not None:
            out[holder.name] = holder.replay(copy, gone)
    return {k: v for k, v in out.items() if v}


__all__ = ["DELETION_KIND", "OWNER", "THREAD_GAP", "add_evidence", "add_turn", "by_request", "carry", "evidence", "expire",
           "forget_learned", "forget_naming", "forget_turns", "habits", "held", "new_id", "persons", "retire_habit", "set_preference",
           "thread_for", "turns", "withdraw"]
