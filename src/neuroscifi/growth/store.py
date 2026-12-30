"""The single writer of `growth_opportunities` and `growth_refs` (schema 42), and what the other growth stores share.

- `note(db, ...)`: a new opportunity with the references its evidence rests on, or the id of the one that already
  stands for the same thing: an open one of the same digest, which gains the evidence it lacks; the newest closed one
  when the closed ones rested on all of this evidence (held `suppressed`: what was turned down does not come back until
  the evidence changes); or another open `method` one (one at a time; it gains nothing). Returns Noted(id, new). What
  rests on a project's evidence is that project's: its digest is part of the key (`project_of`).
- `advance(db, id, old, new, now, **fields)`: a compare-and-set along vocab.TRANSITIONS, with the columns that step
  writes; `update` changes columns without a move; `decide` writes the decision once and `retain` the retention answer
  once. A decided opportunity is never planned again (the schema refuses all of this too).
- `add_ref` / `refs`: typed references. A row goes by trigger with what it names, so nothing that must not go down is
  ever counted here (growth/budgets.py counts research).
- `purge(db, now)`: after a forget, an opportunity whose evidence is gone, or whose skill (a parent of its plan too) is
  gone or lost its body, is withdrawn (`lapsed` when it was retained), its unfinished steps go and its open forecasts
  are resolved `unknown` (governance.purge_growth).
- `forget_project(db, project)`: a removed project's opportunities go, with their steps, references and forecasts, and
  its open forecasts; its digest is cleared from the forecasts that were answered.
- `held(live)` / `carry(held, copy, now)`: what a restore takes from the live file for every growth table, each
  module's own part, in the order the references need (checkpoints._replay, after the nervous skills).

Functions that write join the caller's transaction or open one of their own. Times are the caller's.
"""
from __future__ import annotations

from collections import namedtuple
from contextlib import contextmanager
import hashlib
import json
import re
import secrets

from ..instance import schema, store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import vocab

Noted = namedtuple("Noted", "id new")
COLUMNS = ("id", "digest", "kind", "source", "state", "hold", "environment", "env_class", "effect_class",
           "project_digest", "shape", "parent", "depth", "alternatives", "chosen", "methods", "parents", "predicted",
           "contract", "expires_at", "next_step", "next_at", "cost", "evidence_digest", "decision", "decision_reason",
           "decided_at", "decided_by", "first_use_at", "retention", "retention_at", "created_at", "updated_at")
JSON_COLUMNS = ("shape", "alternatives", "methods", "parents", "predicted", "contract", "cost")
CHANGING = ("hold", "alternatives", "chosen", "methods", "parents", "predicted", "contract", "expires_at", "next_step",
            "next_at", "cost", "first_use_at")
REF_COLUMNS = ("owner_kind", "owner_id", "role", "kind", "ref")
# The table a reference of each kind names, and its id column as text.
_NAMED = {"episode": "nervous_episodes", "skill": "nervous_skills", "trial": "nervous_trials", "task": "web_tasks",
          "knowledge": "web_knowledge", "claim": "web_claims", "review": "nervous_reviews",
          "opportunity": "growth_opportunities", "method": "growth_methods", "source": "growth_sources"}
_BROUGHT = ("rejected", "withdrawn", "lapsed")       # closed rows a restore brings from the live file
_KEY = re.compile(r"[a-z0-9_]{1,32}")


@contextmanager
def transaction(db):
    """The caller's transaction when one is open, else a write transaction of its own."""
    if db.in_transaction:
        yield db
    else:
        with store.write(db):
            yield db


def present(db, table: str = "growth_opportunities") -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def new_id(kind: str) -> str:
    return vocab.ID_PREFIXES[kind] + secrets.token_hex(16)


def check_id(value, kind: str) -> str:
    if not (isinstance(value, str) and re.fullmatch(vocab.ID_PREFIXES[kind] + "[0-9a-f]{32}", value)):
        raise ValidationError(f"not a growth {kind} id")
    return value


def word(value, words, what: str, *, empty: bool = False) -> str:
    if value not in words and not (empty and value == ""):
        raise ValidationError(f"{what} is one of the fixed words")
    return value


def dumps(value) -> str:
    """Canonical JSON. The schema refuses any text in it that is not a fixed word or a typed reference."""
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise ValidationError("a growth value is JSON of figures, fixed words and references") from None


def row_of(columns, row, json_columns=()) -> dict:
    out = dict(zip(columns, row))
    for name in json_columns:
        out[name] = None if out[name] is None else json.loads(out[name])
    return out


def _sha(*parts) -> str:
    return hashlib.sha256("\n".join(str(p) for p in parts).encode()).hexdigest()


def digest_of(db, kind: str, environment: str, env_class: str, effect_class: str, lineages=(),
              project: str | None = None) -> str:
    """What makes two opportunities the same one (32 hex, salted with the individual's id): never the same for two
    projects, nor for a project and none."""
    held_by = () if project is None else ("project:" + project_digest(db, project),)
    return _sha(store.birth(db)["instance_id"], kind, environment, env_class, effect_class, *held_by,
                *sorted(lineages))[:32]


def evidence_digest(evidence, counts=None) -> str:
    """The evidence as 32 hex: its sorted (kind, id) references, and how often each kind of sign was seen."""
    return _sha(*(f"{k}:{r}" for k, r in sorted(set(evidence))), *(f"{k}={n}" for k, n in sorted((counts or {}).items()))
                )[:32]


def project_digest(db, project: str) -> str:
    """The salted 16-hex digest a project's name is held as (its stored form, webcortex.projects.name)."""
    from ..webcortex import projects

    named = projects.name(project)
    if named is None:
        raise ValidationError("a project has a name")
    return _sha(store.birth(db)["instance_id"], "growth-project", named)[:16]


def project_of(db, evidence, project: str | None = None) -> str | None:
    """The project that holds `evidence`, None for none: a task and a knowledge item by the owner's tag, an episode and a
    claim by their task's. `project` is the caller's word for it, needed for the kinds that have no tag (a skill, a
    review). ValidationError when these are not one: evidence of two projects, or of one and of none, is never joined."""
    from ..webcortex import projects

    held_by = set()
    if project is not None:
        project_digest(db, project)                       # (a blank name is refused)
        held_by.add(projects.name(project))
    for kind, ref in evidence:
        if kind in ("task", "knowledge"):
            held_by.add(projects.of(db, kind, ref))
        elif kind in ("episode", "claim"):
            table = _NAMED[kind]
            held_by |= {projects.of(db, "task", t) for (t,) in db.execute(
                f"SELECT DISTINCT task_id FROM {table} WHERE id=?", (ref,))}
    if len(held_by) > 1:
        raise ValidationError("an opportunity rests on the evidence of one project, or on evidence of none")
    return held_by.pop() if held_by else None


# ---- references ------------------------------------------------------------------------------------------------------

def add_ref(db, owner_kind: str, owner_id: str, role: str, kind: str, ref) -> None:
    """One reference, once (a repeated one changes nothing)."""
    check_id(owner_id, word(owner_kind, vocab.REF_OWNERS, "an owner"))
    values = (owner_kind, owner_id, word(role, vocab.REF_ROLES, "a role"), word(kind, vocab.REF_KINDS, "a kind"),
              str(ref))
    with transaction(db):
        if db.execute("SELECT 1 FROM growth_refs WHERE owner_kind=? AND owner_id=? AND role=? AND kind=? AND ref=?",
                      values).fetchone() is None:
            db.execute("INSERT INTO growth_refs(owner_kind, owner_id, role, kind, ref) VALUES(?,?,?,?,?)", values)


def refs(db, owner_kind: str, owner_id: str, role: str | None = None) -> list[tuple]:
    """(role, kind, ref) of an owner, in the order written."""
    return db.execute("SELECT role, kind, ref FROM growth_refs WHERE owner_kind=? AND owner_id=? "
                      "AND (? IS NULL OR role=?) ORDER BY rowid", (owner_kind, owner_id, role, role)).fetchall()


def _evidence(db, opportunity_id: str) -> set[tuple]:
    return {(kind, ref) for _role, kind, ref in refs(db, "opportunity", opportunity_id, "evidence")}


def _merge(db, opportunity_id: str, evidence: list, counts: dict | None) -> None:
    """Give an open opportunity the evidence it lacks; its digest is then of all it rests on."""
    if counts is None and _evidence(db, opportunity_id).issuperset(evidence):
        return
    for kind, ref in evidence:
        add_ref(db, "opportunity", opportunity_id, "evidence", kind, ref)
    db.execute("UPDATE growth_opportunities SET evidence_digest=? WHERE id=?",
               (evidence_digest(_evidence(db, opportunity_id), counts), opportunity_id))


# ---- opportunities ---------------------------------------------------------------------------------------------------

def note(db, *, kind: str, source: str, environment: str, env_class: str, effect_class: str, shape: dict, evidence,
         now: float, lineages=(), counts: dict | None = None, project: str | None = None, parent: str | None = None,
         depth: int = 0, next_step: str | None = None, again: bool = False) -> Noted:
    """Write an opportunity as `noted`, resting on `evidence` ((kind, id) pairs, at least one, all of one project or of
    none: `project_of`). See the module's docstring for when the id of one already held is returned instead. `again`: what
    was closed on the same evidence holds nothing back (a review that is still due, growth/lifecycle.py)."""
    word(kind, vocab.KINDS, "an opportunity's kind")
    word(source, vocab.NEEDS, "what shows an opportunity")
    evidence = list(dict.fromkeys((k, str(r)) for k, r in evidence))
    if not evidence:
        raise ValidationError("an opportunity rests on at least one reference")
    if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= vocab.MAX_DEPTH:
        raise ValidationError(f"an opportunity is derived at most {vocab.MAX_DEPTH} times")
    with transaction(db):
        project = project_of(db, evidence, project)
        digest = digest_of(db, kind, environment, env_class, effect_class, lineages, project)
        rests_on = evidence_digest(evidence, counts)
        closed = f"({', '.join('?' * len(vocab.CLOSED_STATES))})"
        held = db.execute(f"SELECT id, digest FROM growth_opportunities WHERE (digest=? OR (?='method' AND "
                          f"kind='method')) AND state NOT IN {closed}", (digest, kind, *vocab.CLOSED_STATES)).fetchone()
        if held is not None:
            if held[1] == digest:
                _merge(db, held[0], evidence, counts)
            return Noted(held[0], False)
        turned_down = db.execute(f"SELECT id, evidence_digest FROM growth_opportunities WHERE digest=? AND state IN "
                                 f"{closed} ORDER BY updated_at DESC, rowid DESC", (digest, *vocab.CLOSED_STATES)).fetchall()
        if turned_down and not again and (turned_down[0][1] == rests_on or counts is None and set().union(
                *(_evidence(db, i) for i, _ in turned_down)).issuperset(evidence)):
            db.execute("UPDATE growth_opportunities SET hold='suppressed' WHERE id=?", (turned_down[0][0],))
            return Noted(turned_down[0][0], False)
        opportunity_id = new_id("opportunity")
        db.execute("INSERT INTO growth_opportunities(id, digest, kind, source, state, environment, env_class, "
                   "effect_class, project_digest, shape, parent, depth, evidence_digest, next_step, created_at, "
                   "updated_at) VALUES(?,?,?,?,'noted',?,?,?,?,?,?,?,?,?,?,?)",
                   (opportunity_id, digest, kind, source, environment, env_class, effect_class,
                    None if project is None else project_digest(db, project), dumps(shape), parent, depth, rests_on,
                    next_step, now, now))
        for ref_kind, ref in evidence:
            add_ref(db, "opportunity", opportunity_id, "evidence", ref_kind, ref)
    return Noted(opportunity_id, True)


def get(db, opportunity_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM growth_opportunities WHERE id=?", (opportunity_id,)).fetchone()
    return row_of(COLUMNS, row, JSON_COLUMNS) if row else None


def opportunities(db, *, states=None, kind: str | None = None, limit: int | None = 200) -> list[dict]:
    """Opportunities, newest first; `states`, `kind`: only those; `limit` None: all of them, for whoever works on them."""
    where, params = "(? IS NULL OR kind=?)", (kind, kind)
    if states is not None:
        where, params = f"{where} AND state IN ({', '.join('?' * len(states))})", (*params, *states)
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_opportunities WHERE {where} ORDER BY created_at DESC, rowid DESC "
        "LIMIT ?", (*params, -1 if limit is None else int(limit)))]


def _sets(fields: dict) -> tuple[str, tuple]:
    if set(fields) - set(CHANGING):
        raise ValidationError(f"an opportunity's changing columns are {', '.join(CHANGING)}")
    return ("".join(f", {name}=?" for name in fields),
            tuple(dumps(v) if name in JSON_COLUMNS else v for name, v in fields.items()))


def advance(db, opportunity_id: str, old: str, new: str, now: float, **fields) -> None:
    """Move an opportunity from `old` to `new`, with the columns that step writes. ValidationError for a move outside
    the table, NotFound, or Conflict when it is not in `old` (or is decided and would be planned again)."""
    if (old, new) not in vocab.TRANSITIONS:
        raise ValidationError(f"an opportunity does not move from {old} to {new}")
    sql, params = _sets(fields)
    with transaction(db):
        row = db.execute("SELECT state, decision FROM growth_opportunities WHERE id=?", (opportunity_id,)).fetchone()
        if row is None:
            raise NotFound("no such opportunity")
        if row[0] != old or (new == "planned" and row[1]):
            raise Conflict(f"the opportunity is {row[0]}{', decided' if row[1] else ''}")
        db.execute(f"UPDATE growth_opportunities SET state=?, updated_at=max(updated_at, ?){sql} WHERE id=?",
                   (new, now, *params, opportunity_id))


def update(db, opportunity_id: str, now: float, **fields) -> None:
    """Change columns without a move (vocab words are the schema's to check)."""
    sql, params = _sets(fields)
    with transaction(db):
        if db.execute(f"UPDATE growth_opportunities SET updated_at=max(updated_at, ?){sql} WHERE id=?",
                      (now, *params, opportunity_id)).rowcount != 1:
            raise NotFound("no such opportunity")


def decide(db, opportunity_id: str, decision: str, reason: str, now: float, *, by: str = "") -> None:
    """Write the decision, once: a fixed word, the gate's reason word and the version that decided ("skill:nk_..." or
    "method:gm_..."). Conflict when it was decided already."""
    with transaction(db):
        if db.execute("UPDATE growth_opportunities SET decision=?, decision_reason=?, decided_at=?, decided_by=?, "
                      "updated_at=max(updated_at, ?) WHERE id=? AND decision=''",
                      (decision, reason, now, by, now, opportunity_id)).rowcount != 1:
            raise Conflict("no such undecided opportunity")
        store.bump_state_version(db)


def retain(db, opportunity_id: str, answer: str, now: float) -> None:
    """Write what the delayed retention check found, once."""
    word(answer, vocab.RETENTION, "a retention answer")
    with transaction(db):
        if db.execute("UPDATE growth_opportunities SET retention=?, retention_at=?, updated_at=max(updated_at, ?) "
                      "WHERE id=? AND retention=''", (answer, now, now, opportunity_id)).rowcount != 1:
            raise Conflict("no such opportunity without a retention answer")


def on_clock_break(db, now: float) -> int:
    """After the clock went back: a row written later than `now` waits for nothing beyond `now`."""
    with transaction(db):
        return db.execute("UPDATE growth_opportunities SET next_at=min(next_at, ?), expires_at=min(expires_at, ?), "
                          "updated_at=? WHERE updated_at>?", (now, now, now, now)).rowcount


# ---- forgetting ------------------------------------------------------------------------------------------------------

def purge(db, now: float) -> dict:
    """What a forget of tasks, episodes or skills does to growth, inside the forget's transaction or one of its own
    (the references themselves went by trigger). Returns the counts that are not zero."""
    from . import forecasts, queue

    if not present(db):
        return {}
    live = (*vocab.UNDECIDED_STATES, "active", "retained")
    out = {"growth_withdrawn": 0, "growth_steps": 0, "growth_forecasts": 0}
    with transaction(db):
        rows = db.execute(
            f"""SELECT id, state FROM growth_opportunities o WHERE state IN ({', '.join('?' * len(live))}) AND (
              NOT EXISTS (SELECT 1 FROM growth_refs WHERE owner_kind='opportunity' AND owner_id=o.id AND role='evidence')
              OR EXISTS (SELECT 1 FROM growth_refs r JOIN nervous_skills s ON s.id=r.ref WHERE
                r.owner_kind='opportunity' AND r.owner_id=o.id AND r.role='subject' AND r.kind='skill' AND s.body IS NULL)
              OR EXISTS (SELECT 1 FROM json_each(o.parents) p WHERE p.value LIKE 'skill:%' AND NOT EXISTS (SELECT 1
                FROM nervous_skills s WHERE s.id=substr(p.value, 7) AND s.body IS NOT NULL))
              OR (o.decided_by LIKE 'skill:%' AND NOT EXISTS (SELECT 1 FROM nervous_skills s
                WHERE s.id=substr(o.decided_by, 7) AND s.body IS NOT NULL)))""", live).fetchall()
        for opportunity_id, state in rows:
            advance(db, opportunity_id, state, "lapsed" if state == "retained" else "withdrawn", now)
            out["growth_withdrawn"] += 1
            out["growth_steps"] += queue.drop_unfinished(db, opportunity_id)
            out["growth_forecasts"] += forecasts.close_unknown(db, opportunity_id, now)
    return {k: n for k, n in out.items() if n}


def forget_project(db, project: str) -> int:
    """A removed project takes its opportunities and what was derived from them, with their steps, references and
    forecasts, and its open forecasts, and leaves no digest behind; returns the rows changed (references not counted)."""
    from . import forecasts, queue

    if not present(db):
        return 0
    with transaction(db):
        digest = project_digest(db, project)
        gone = [i for (i,) in db.execute(
            "WITH RECURSIVE gone(id) AS (SELECT id FROM growth_opportunities WHERE project_digest=? UNION SELECT o.id "
            "FROM growth_opportunities o JOIN gone ON o.parent=gone.id) SELECT id FROM gone", (digest,))]
        changed = forecasts.forget_project(db, digest, gone)
        for opportunity_id in gone:                       # (its own references go by trigger)
            changed += queue.drop(db, opportunity_id)
            changed += db.execute("DELETE FROM growth_opportunities WHERE id=?", (opportunity_id,)).rowcount
            db.execute("DELETE FROM growth_refs WHERE kind='opportunity' AND ref=?", (opportunity_id,))
        return changed


# ---- a restore -------------------------------------------------------------------------------------------------------

def rows_of(db, table: str) -> list[dict]:
    """Every row of a growth or rest table as {column: value}, in the order written."""
    cursor = db.execute(f"SELECT * FROM {table} ORDER BY rowid")
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, r)) for r in cursor]


def put(copy, table: str, rows: list[dict]) -> int:
    """Insert rows as rows_of read them into a restored copy; ValidationError when the copy lacks a column."""
    if rows:
        if not set(rows[0]) <= {r[1] for r in copy.execute(f"PRAGMA table_info({table})")}:
            raise ValidationError(f"the live file's {table} has columns this copy lacks")
        copy.executemany(f"INSERT INTO {table}({', '.join(rows[0])}) VALUES({', '.join('?' * len(rows[0]))})",
                         [tuple(r.values()) for r in rows])
    return len(rows)


def held(db) -> dict | None:
    """What the live file holds of every growth table (checkpoints._read_forgets); None before schema 42."""
    if not present(db):
        return None
    return {table: rows_of(db, table) for table in schema.GROWTH_TABLES}


def carry(live: dict | None, copy, now: float, ledger: dict | None = None) -> dict:
    """Give a restored or rewritten copy, inside its transaction, the live file's growth: the opportunities, steps and
    forecasts both hold as the live file has them; the live file's closed ones (`_BROUGHT`), stripped to their digests
    and the evidence the copy holds, so that what was turned down stays down; its method versions (`ledger`: as
    methods.carry reads it); its sources whose task the copy holds; the higher of the two counts of a day. No step stays
    leased. `live` None (no live file was read): the copy's rows stand, with no lease."""
    from . import budgets, discovery, forecasts, methods, queue

    if not present(copy):
        return {}
    with transaction(copy):
        if live is None:
            queue.carry(None, copy, ())
            return {}
        mine = {i for (i,) in copy.execute("SELECT id FROM growth_opportunities")}
        kept = [r for r in live["growth_opportunities"] if r["id"] in mine]
        keep = {r["id"] for r in kept}
        brought = [r | {"shape": "{}", "alternatives": "[]", "methods": "{}", "parents": "[]", "predicted": "{}",
                        "contract": "{}", "cost": "{}", "parent": None, "decided_by": ""}
                   for r in live["growth_opportunities"] if r["id"] not in mine and r["state"] in _BROUGHT]
        copy.execute("DELETE FROM growth_opportunities")
        copy.execute("DELETE FROM growth_refs")
        put(copy, "growth_opportunities", kept + brought)
        owners = {"opportunity": keep, "step": queue.carry(live["growth_steps"], copy, keep),
                  "forecast": forecasts.carry(live["growth_forecasts"], copy, keep, now),
                  "method": methods.carry(live["growth_methods"], live["growth_method_links"], copy, ledger),
                  "source": discovery.carry(live["growth_sources"], live["growth_refs"], copy)}
        budgets.carry(live["growth_days"], copy)
        closed = {r["id"] for r in brought}
        put(copy, "growth_refs", [r for r in live["growth_refs"] if _names(copy, r["kind"], r["ref"]) and (
            r["owner_id"] in owners[r["owner_kind"]] or r["owner_id"] in closed and r["role"] == "evidence")])
        out = {"growth_opportunities_carried": len(keep), "growth_opportunities_closed": len(brought),
               "growth_opportunities_dropped": len(mine - keep)} | purge(copy, now)
    return {k: n for k, n in out.items() if n}


def _names(db, kind: str, ref: str) -> bool:
    """Whether the individual holds what a reference names."""
    table = _NAMED[kind]
    return present(db, table) and db.execute(f"SELECT 1 FROM {table} WHERE id=?", (ref,)).fetchone() is not None
