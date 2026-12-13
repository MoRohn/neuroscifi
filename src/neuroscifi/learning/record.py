"""The learning record: the one module that writes the nine tables of schema version 28.

Every write of the learning cycle goes through here, so that the rules the schema states are also stated once in
Python, before SQLite is asked: an id is a prefix and 32 random hex characters (new_id); a reference names one of
the fixed kinds of record (REF_KINDS); a gap, a candidate, a hypothesis, an experiment and a learning policy move
only along their transition tables (schema.LEARNING_*_TRANSITIONS), each move a compare-and-set that names the state
it expects, so two writers can never both move the same row; an illegal move raises before anything is written, and
the schema's triggers refuse it again if a caller goes around this module.

Adopting a candidate (activate) and rolling one back (rollback) are atomic: the candidate's state and one
improvement_ledger row (capability LEDGER_CAPABILITY, decided_by `owner`) are written in one transaction. At most
one candidate per capability is active; adopting another supersedes it. A harness world's simulated owner adopts by
the registered rule: its rows say `harness_owner`, and only a caller that passes HARNESS_OWNER may write that word.

An adapter candidate (a local change of weights) is exercised by the harness only: only a caller that passes
HARNESS_OWNER may make one active; the owner's adoption refuses it.

Every word these tables hold comes from a closed list (STRATA, HYPOTHESIS_LABELS, VERIFIERS, NEXT_WORDS, EXECUTIONS,
and JSON_WORDS for every key and string of a JSON value, besides a digest; GAP_FIGURES for the keys of a gap's figures,
stored as its next values in that order): the same lists the schema declares
(schema.LEARNING_*), written again here so that a change of either is a change a test sees.

Forgetting reaches these tables through the schema's triggers (a deleted decision, owner's question or confirmed
change; a forgotten camera or partner), the same in a live forget and in a restore's replay of it. A gap is opened on
at least one trace, decision, question or change point, so that a forget always reaches it.
invalidate_for_forget is the Python entry for a caller that forgets something the triggers do not see: it marks the
gaps invalidated and clears their scope, and the trigger takes every candidate of their lineage, the active one
included (no candidate is then active until the owner adopts another; the ledger then says `revert`, decided by
`forget`). held() and replay() carry the live file's learning rows into a restored copy: the copy keeps only what
the live file still holds, and what the live file invalidated, rolled back or forgot stays so.

prune() enforces the storage caps of spec 15.12 (learning/config.py's `caps`). It is exported for the night step,
which calls it; nothing here schedules it.

Functions that write open their own write transaction, or join the caller's when one is open (the caller then
commits). Times are the caller's (`now`, seconds since the epoch); nothing here reads a clock.
"""

from __future__ import annotations

import json
import math
import secrets
from contextlib import contextmanager

from ..instance import schema, store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import config

PREFIXES = schema.LEARNING_ID_PREFIXES
REF_KINDS = schema.LEARNING_REF_KINDS
CAPABILITY = "change_response"
LEDGER_CAPABILITY = f"learning.{CAPABILITY}"
# The ledger level of a candidate by its destination (webcortex.strategies.LEVELS): a metacognitive change adapts
# context, a semantic one memory, a procedural one the procedure, an adapter weights (level 4: adopted by a harness
# world's simulated owner only). An episodic or empty destination changes no response.
LEVELS = {"metacognitive": 1, "semantic": 2, "procedural": 3, "adapter": 4}
# The closed word lists (schema.LEARNING_STRATA, _HYPOTHESIS_LABELS, _VERIFIERS, _NEXT_WORDS, _EXECUTIONS,
# _JSON_WORDS), written again: tests/learning checks that both say the same.
REGIONS = ("a", "b", "c", "d", "d_prime")
STRATA = ("a.camera", "a.word", "a.mechanism", "b.mechanism", "c.word", "d.camera", "d.word", "d.mechanism",
          "d_prime.camera", "d_prime.word", "d_prime.mechanism")
HYPOTHESIS_LABELS = ("reference_late", "threshold_too_strict", "mapping_carried_too_long", "readings_too_noisy",
                     "reference_unreliable", "outcome_source_unreliable", "earlier_setup_missed", "world_changed",
                     "acted_during_change", "acted_on_few_readings")
VERIFIERS = ("verify-v1",)
JUDGEMENTS = ("held_new_relation", "too_few_readings", "relation_undecided", "evidence_expired", "not_corroborated",
              "awaiting_references")
LABELS = ("suspect", "unsuspected")
EXECUTIONS = ("search", "memory_update", "supervised", "test_time_rl", "self_distillation")
NEXT_WORDS = ("replay", "environment", "search", "local_rl", "teach", "test", "wait_for_outcomes")
GAP_FIGURES = ("failing", "tool_failure", "unreliable_evaluation", "environment_change", "retrieval_failure",
               "mistaken_belief", "missing_information", "poor_decision", "linked_unrefuted_share", "reopen",
               "cell_labelled", "cell_suspect", "rest_labelled", "rest_suspect", "difference_low",
               "readings_too_noisy", "world_changed", "earlier_setup_missed")
_JSON_KEYS = ("decisions", "updates", "cpu_seconds", "wall_seconds", "bytes", "seed", "variants", "control", "arm",
              "prediction", "horizon", "worlds", "noise", "change_rate", "reference", "reference_reliability",
              "factor", "onset", "cost_vector", "gain", "gain_low", "gain_high", "utility", "settled", "wrong",
              "unrefuted", "confident_errors", "brier", "n", "share", "rate", "odds", "posterior", "verdict",
              "threshold", "weights", "parameters", "region", "stratum", "action", "scope_kind", "loss", "steps",
              "divergence", "sha256", "base_sha256",
              # learning/candidate.py (RECURSIVE R3-A2)
              "generic", "retention", "interruptions", "observation", "defer_everything", "more_variants",
              "larger_gain", "new_outcomes", "earlier_sets_kept", "fewer_interruptions", "test_completes", "seeded",
              "states",
              # the night step's sub-step rows and the search cursor they carry (learning/cycle.py, RECURSIVE R3-A3)
              "budget", "reserve", "most", "evaluations", "cursor", "sign", "size", "gained", "baseline", "train",
              "training", "ran", "stage", "detect", "sets", "slice", "done",
              # why a sub-step stopped its stage (learning/cycle.py, RECURSIVE R3-A3 review fixes)
              "stopped", "gap_moved", "parent_changed", "search_limit", "test_lost", "interrupted",
              # practice matched to the individual's own decisions (spec 20, RECURSIVE R4-B)
              "noises", "rates", "warmup_days", "reference_rate", "reference_flip",
              "change_share", "missing", "frames", "fidelity", "practice_unmatched", "local", "not_local",
              # a gap's explanations (learning/hypotheses.py, RECURSIVE R4-A)
              *HYPOTHESIS_LABELS)
JSON_WORDS = frozenset((*_JSON_KEYS, *STRATA, *REGIONS, "camera", "word", "mechanism", "act", "observe", "ask",
                        "test_reference", "defer", "rules-v1", "information-v1", "learned-v1", *NEXT_WORDS[:6],
                        *EXECUTIONS, "as_predicted", "not_as_predicted", "no_difference", "not_run", "v1", "v2", "v3",
                        "abrupt", "paired", "gradual", "available", "unavailable", "unreliable", "partner", "none"))
_PRIMARY_REFS = ("trace", "decision", "pending", "changepoint")
HARNESS_OWNER = object()        # the marker a harness passes to activate/rollback: its rows say `harness_owner`
DAY = 86400.0
_GAP_MOVES = frozenset(schema.LEARNING_GAP_TRANSITIONS)
_CANDIDATE_MOVES = frozenset(schema.LEARNING_CANDIDATE_TRANSITIONS)
_POLICY_MOVES = frozenset(schema.LEARNING_POLICY_TRANSITIONS)
_HYPOTHESIS_MOVES = frozenset((("open", "held"), ("open", "refuted"), ("open", "dropped"), ("held", "refuted"),
                               ("held", "dropped")))
_EXPERIMENT_MOVES = frozenset((("planned", "running"), ("planned", "stopped"), ("running", "done"),
                               ("running", "stopped")))
_JSON_MAX = 16384


@contextmanager
def _tx(db):
    """The caller's transaction when one is open, else a write transaction of its own."""
    if db.in_transaction:
        yield db
    else:
        with store.write(db):
            yield db


def new_id(kind: str) -> str:
    """A fresh id of `kind` (PREFIXES): its prefix and 32 random hex characters."""
    if kind not in PREFIXES:
        raise ValidationError(f"no learning id of kind {kind!r}")
    return PREFIXES[kind] + secrets.token_hex(16)


def _id(value, kind, what):
    prefix = PREFIXES[kind]
    if not (isinstance(value, str) and len(value) == len(prefix) + 32 and value.startswith(prefix)
            and all(c in "0123456789abcdef" for c in value[len(prefix):])):
        raise ValidationError(f"{what} is not a {kind} id")
    return value


def _word(value, words, what):
    if not isinstance(value, str) or value not in words:
        raise ValidationError(f"{what} must be one of {', '.join(words)}")
    return value


def _number(value, what, low=-schema._LEARNING_NUMBER_MAX, high=schema._LEARNING_NUMBER_MAX):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ValidationError(f"{what} must be a number from {low:g} to {high:g}")
    return value


def _time(value, what):
    return float(_number(value, what, 0, 2.0**40))


def _count(value, what):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{what} must be a whole number of at least 0")
    return value


def _digest_text(value):
    return len(value) in (16, 64) and all(c in "0123456789abcdef" for c in value)


def _closed(value, what, depth=0):
    """Refuse a key or a string of a JSON value that is not a word of JSON_WORDS (or a digest), and nesting deeper
    than four levels."""
    if depth > 4:
        raise ValidationError(f"{what} nests deeper than four levels")
    if isinstance(value, str):
        if value not in JSON_WORDS and not _digest_text(value):
            raise ValidationError(f"{what} holds {value!r}, which is not one of the learning record's fixed words")
    elif isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str) or k not in JSON_WORDS:
                raise ValidationError(f"{what} holds the key {k!r}, which is not one of the learning record's fixed "
                                      "words")
            _closed(v, what, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _closed(v, what, depth + 1)
    elif value is None:
        raise ValidationError(f"{what} must hold numbers and fixed words only")


def _json(value, what, kind=dict):
    """`value` (a dict or a list, of numbers and fixed words) as the canonical text the schema stores, or None."""
    if value is None:
        return None
    if not isinstance(value, kind):
        raise ValidationError(f"{what} must be a JSON {'object' if kind is dict else 'list'}")
    if kind is dict:
        _closed(value, what)
    try:
        text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise ValidationError(f"{what} must hold numbers and fixed words only") from None
    if len(text.encode()) > _JSON_MAX:
        raise ValidationError(f"{what} is longer than {_JSON_MAX} bytes")
    return text


def _numbers(values, what, most):
    if not isinstance(values, (list, tuple)) or len(values) > most:
        raise ValidationError(f"{what} must be a list of at most {most} numbers")
    return _json([_number(v, what) for v in values], what, list)


def _moved(db, table, key, column, old, new, moves, what, extra=""):
    """Compare-and-set `table`.`column` of row `key` from `old` to `new`; NotFound when there is no such row,
    Conflict when it is not in `old` (someone moved it first). `extra`: more `col=?` assignments, as (sql, params)."""
    if (old, new) not in moves:
        raise ValidationError(f"{what} does not move from {old} to {new}")
    sql, params = extra if extra else ("", ())
    done = db.execute(f"UPDATE {table} SET {column}=?{sql} WHERE id=? AND {column}=?",
                      (new, *params, key, old)).rowcount
    if done != 1:
        row = db.execute(f"SELECT {column} FROM {table} WHERE id=?", (key,)).fetchone()
        if row is None:
            raise NotFound(f"no {what} {key}")
        raise Conflict(f"{what} {key} is {row[0]}, not {old}")


# ---- traces -----------------------------------------------------------------------------------------------------------

def write_trace(db, *, epoch_digest, decision_id, state_version, horizon, stratum, rule, features, allowed, action,
                confidence, issued_at, scopes=(), candidate_id=None) -> str:
    """Record one decision; returns the trace id. `allowed`: {action: score} of the allowed actions. `scopes`: the
    scored scopes, each {"scope_digest": lineage.digest, "scope_kind": camera | word | mechanism, "root_digest":
    governance.root_digest of its root (None for the mechanism), "stratum", "probability": the probability held for
    the mapping acted on, "held": the relation the act held, 0 or 1 (its MAP, learning/trace.py; required)}: a forget
    of the root by name finds the scope by that digest. Only an act has scored scopes."""
    scopes = list(scopes)
    if scopes and action != "act":
        raise ValidationError("only an act has scored scopes")
    for scope in scopes:
        held = scope.get("held")
        if isinstance(held, bool) or held not in (0, 1):
            raise ValidationError("an act's scope holds the relation the act held, 0 or 1")
    tid = new_id("trace")
    with _tx(db):
        db.execute("INSERT INTO learning_traces(id,epoch_digest,decision_id,state_version,horizon,stratum,rule,"
                   "candidate_id,features,allowed,action,confidence,issued_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (tid, epoch_digest, _count(decision_id, "decision id"), _count(state_version, "state version"),
                    _count(horizon, "horizon"), _word(stratum, STRATA, "stratum"),
                    _word(rule, schema.LEARNING_RULES, "rule"),
                    None if candidate_id is None else _id(candidate_id, "candidate", "candidate"),
                    _numbers(features, "features", 256),
                    _json({_word(k, schema.LEARNING_ACTIONS, "an allowed action"): _number(v, "a score")
                           for k, v in dict(allowed).items()}, "allowed"),
                    _word(action, schema.LEARNING_ACTIONS, "action"),
                    None if confidence is None else _number(confidence, "confidence", 0, 1),
                    _time(issued_at, "issued_at")))
        for scope in scopes:
            db.execute("INSERT INTO learning_trace_scopes(trace_id,scope_digest,scope_kind,root_digest,stratum,"
                       "probability,held) VALUES(?,?,?,?,?,?,?)",
                       (tid, scope["scope_digest"], _word(scope["scope_kind"], schema.LEARNING_SCOPE_KINDS, "scope"),
                        scope.get("root_digest"), _word(scope["stratum"], STRATA, "stratum"),
                        _number(scope["probability"], "probability", 0, 1), int(scope["held"])))
    return tid


def settle_trace(db, trace_id, *, outcome, source, settled_at, elapsed, references_requested, questions_asked):
    """Settle a question's or a reference request's outcome, once (schema: confirmed, rejected or void by the owner,
    void also by the window; informative or uninformative by the reference, unanswered by the window). An act is
    settled per scope (settle_scope); a defer has no outcome and is only closed (close_trace)."""
    _word(source, schema.LEARNING_SOURCES.get(outcome, ()), f"the source of {outcome!r}")
    with _tx(db):
        _settle(db, trace_id, outcome, source, settled_at, elapsed, references_requested, questions_asked)


def close_trace(db, trace_id, *, settled_at, elapsed, references_requested, questions_asked):
    """Close an act's or a defer's trace with its cost counters (its outcome, if any, is per scope)."""
    with _tx(db):
        _settle(db, trace_id, None, None, settled_at, elapsed, references_requested, questions_asked)


def _settle(db, trace_id, outcome, source, settled_at, elapsed, references, questions):
    done = db.execute("UPDATE learning_traces SET outcome=?, outcome_source=?, settled_at=?, elapsed=?, "
                      "references_requested=?, questions_asked=? WHERE id=? AND settled_at IS NULL",
                      (outcome, source, _time(settled_at, "settled_at"), _number(elapsed, "elapsed", 0),
                       _count(references, "references requested"), _count(questions, "questions asked"),
                       trace_id)).rowcount
    if done != 1:
        if db.execute("SELECT 1 FROM learning_traces WHERE id=?", (trace_id,)).fetchone() is None:
            raise NotFound(f"no trace {trace_id}")
        raise Conflict(f"trace {trace_id} is settled already")


def settle_scope(db, trace_id, scope_digest, *, outcome, at, final_at=None, source=None):
    """Settle an act's outcome on one scope: `wrong` (the owner said so) or `unrefuted` (the window closed with no
    word against it; provisional until `final_at`). An `unrefuted` outcome may later become `wrong` once, while it
    is not final (spec 16.2; the schema refuses any other change). `source`: by default `owner` for wrong and `window`
    for unrefuted; `reference` for either when reference readings alone settled it (learning settle_sources
    `owner+reference`, learning/trace.py; RECURSIVE R2-B)."""
    if outcome not in schema.LEARNING_SCOPE_OUTCOMES:
        raise ValidationError("an act's outcome on a scope is wrong or unrefuted")
    source = {"wrong": "owner", "unrefuted": "window"}[outcome] if source is None else \
        _word(source, schema.LEARNING_SOURCES[outcome], f"the source of {outcome!r}")
    with _tx(db):
        row = db.execute("SELECT outcome, final_at FROM learning_trace_scopes WHERE trace_id=? AND scope_digest=?",
                         (trace_id, scope_digest)).fetchone()
        if row is None:
            raise NotFound(f"no scope {scope_digest} of trace {trace_id}")
        if row[0] is not None and not (row[0] == "unrefuted" and outcome == "wrong"
                                       and (row[1] is None or at <= row[1])):
            raise Conflict(f"the outcome of scope {scope_digest} of trace {trace_id} is {row[0]}")
        db.execute("UPDATE learning_trace_scopes SET outcome=?, outcome_source=?, settled_at=?"
                   + (", final_at=?" if final_at is not None and row[1] is None else "")
                   + " WHERE trace_id=? AND scope_digest=?",
                   (outcome, source, _time(at, "at"),
                    *((_time(final_at, "final_at"),) if final_at is not None and row[1] is None else ()),
                    trace_id, scope_digest))


def judge_scope(db, trace_id, scope_digest, change_id, judgement):
    """Record that an act's scope was judged, finally, against the owner's confirmed change `change_id` (spec 18,
    learning/trace.py): `judgement` None when the change made the scope `wrong`, else the word of JUDGEMENTS that says
    why it did not. Every change of the scope up to that id is then judged; a later one can still be. The change must
    be one this individual holds (the schema refuses others; its forget clears the judgement)."""
    if judgement is not None:
        _word(judgement, JUDGEMENTS, "a judgement")
    if isinstance(change_id, bool) or not isinstance(change_id, int) or change_id < 1:
        raise ValidationError("a judged change is a change point's id")
    with _tx(db):
        if db.execute("UPDATE learning_trace_scopes SET judged_change=?, judgement=? WHERE trace_id=? AND "
                      "scope_digest=?", (change_id, judgement, trace_id, scope_digest)).rowcount != 1:
            raise NotFound(f"no scope {scope_digest} of trace {trace_id}")


def label_scope(db, trace_id, scope_digest, label, at):
    """Label a camera's or a partner's act scope from its own later readings (spec 19.2, learning/trace.py): `label`
    a word of LABELS, `at` when. Written once, never on the mechanism (Conflict otherwise; the schema refuses it too);
    it never reads or writes the scope's outcome, judgement or finality."""
    _word(label, LABELS, "a label")
    with _tx(db):
        row = db.execute("SELECT scope_kind, label FROM learning_trace_scopes WHERE trace_id=? AND scope_digest=?",
                         (trace_id, scope_digest)).fetchone()
        if row is None:
            raise NotFound(f"no scope {scope_digest} of trace {trace_id}")
        if row[0] == "mechanism" or row[1] is not None:
            raise Conflict(f"scope {scope_digest} of trace {trace_id} takes no label now")
        db.execute("UPDATE learning_trace_scopes SET label=?, labelled_at=? WHERE trace_id=? AND scope_digest=?",
                   (label, _time(at, "at"), trace_id, scope_digest))


# ---- gaps and their references ----------------------------------------------------------------------------------------

def _figures(figures, what="figures"):
    """A gap's figures ({key: number}, the keys exactly GAP_FIGURES) as its next values: the numbers in GAP_FIGURES'
    order, canonical JSON."""
    if not isinstance(figures, dict) or set(figures) != set(GAP_FIGURES):
        raise ValidationError(f"a gap's {what} hold exactly the keys {', '.join(GAP_FIGURES)}")
    return _numbers([figures[k] for k in GAP_FIGURES], what, 256)


def gap_figures(text) -> dict | None:
    """The figures a gap's next values hold ({key: number}), or None when they hold none of that shape."""
    values = json.loads(text) if text else None
    return dict(zip(GAP_FIGURES, values)) if isinstance(values, list) and len(values) == len(GAP_FIGURES) else None


def open_gap(db, *, stratum, cause, boundary, now, origin="observed", scope=None, refs=(), capability=CAPABILITY,
             next_word=None, figures=None):
    """Open a gap; returns its id. `boundary`: the information boundary at opening, {"state_version", "horizon",
    "settled", "wrong"}. `scope`: None, or {"scope_digest", "scope_kind", "root_digest"} as a trace's scope.
    `refs`: (kind, ref) pairs, added as add_ref does, at least one of them a trace, a decision, a question
    (`pending`) or a change point: a forget of that record invalidates the gap, so no gap rests on nothing a forget
    can reach. `figures`: what decided its cause ({key: number}, the keys GAP_FIGURES), stored as its next values with
    its next question `next_word` (both or neither)."""
    if not any(isinstance(r, (list, tuple)) and len(r) == 2 and r[0] in _PRIMARY_REFS for r in refs):
        raise ValidationError("a gap rests on at least one trace, decision, question or change point")
    if (next_word is None) != (figures is None):
        raise ValidationError("a gap's figures are stored with its next question")
    gid = new_id("gap")
    scope = scope or {}
    with _tx(db):
        db.execute("INSERT INTO learning_gaps(id,capability,stratum,scope_digest,scope_kind,root_digest,cause,"
                   "boundary_state_version,boundary_horizon,boundary_settled,boundary_wrong,status,origin,next_word,"
                   "next_values,opened_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,'open',?,?,?,?,?)",
                   (gid, _word(capability, schema.LEARNING_CAPABILITIES, "capability"),
                    _word(stratum, STRATA, "stratum"),
                    scope.get("scope_digest"), scope.get("scope_kind"), scope.get("root_digest"),
                    _word(cause, schema.LEARNING_CAUSES, "cause"),
                    *(_count(boundary[k], f"boundary {k}") for k in ("state_version", "horizon", "settled", "wrong")),
                    _word(origin, schema.LEARNING_ORIGINS, "origin"),
                    None if next_word is None else _word(next_word, NEXT_WORDS, "the next question"),
                    None if figures is None else _figures(figures), _time(now, "now"), now))
        for kind, ref in refs:
            add_ref(db, gid, kind, ref)
    return gid


def add_ref(db, gap_id, kind, ref):
    """A typed reference from a gap to one record it rests on: `kind` one of REF_KINDS; `ref` the record's id (an
    integer id as its decimal text; a sleep step as "<cycle id>:<phase>:<step>"). The record must be held."""
    _word(kind, REF_KINDS, "a reference kind")
    ref = str(ref) if isinstance(ref, int) and not isinstance(ref, bool) else ref
    if not isinstance(ref, str):
        raise ValidationError("a reference is an id")
    with _tx(db):
        db.execute("INSERT INTO learning_refs(gap_id,kind,ref) VALUES(?,?,?)", (gap_id, kind, ref))


def move_gap(db, gap_id, old, new, now, *, next_word=None, next_values=None, figures=None):
    """Move a gap from `old` to `new` (schema.LEARNING_GAP_TRANSITIONS), with its next question when given, and its
    next values: `next_values` (numbers) or the gap's `figures` (GAP_FIGURES)."""
    if new == "invalidated":
        raise ValidationError("a gap is invalidated by a forget only (invalidate_for_forget)")
    if next_values is not None and figures is not None:
        raise ValidationError("a gap's next values are its figures or other numbers, not both")
    extra = ", updated_at=max(updated_at, ?)", (_time(now, "now"),)
    if next_word is not None:
        values = _figures(figures) if figures is not None else \
            None if next_values is None else _numbers(next_values, "next values", 256)
        extra = (extra[0] + ", next_word=?, next_values=?",
                 extra[1] + (_word(next_word, NEXT_WORDS, "the next question"), values))
    with _tx(db):
        _moved(db, "learning_gaps", gap_id, "status", old, new, _GAP_MOVES, "gap", extra)


def refresh_gap(db, gap_id, status, now, *, figures):
    """Write a gap's fresh figures (GAP_FIGURES) while it stays in `status`, a compare-and-set on that status (Conflict
    when someone moved it first); its next question stays as it is and must be set."""
    values = _figures(figures)
    with _tx(db):
        done = db.execute("UPDATE learning_gaps SET next_values=?, updated_at=max(updated_at, ?) WHERE id=? AND "
                          "status=? AND next_word IS NOT NULL", (values, _time(now, "now"), gap_id, status)).rowcount
        if done != 1:
            row = db.execute("SELECT status FROM learning_gaps WHERE id=?", (gap_id,)).fetchone()
            if row is None:
                raise NotFound(f"no gap {gap_id}")
            raise Conflict(f"gap {gap_id} is {row[0]}, not {status} with a next question")


def invalidate_for_forget(db, gap_ids, now) -> int:
    """Mark these gaps invalidated because what they rested on was forgotten, clearing their scope; the schema's
    trigger then invalidates every candidate whose lineage holds one of them, the active one included. Returns how
    many gaps moved."""
    ids = [_id(g, "gap", "gap") for g in gap_ids]
    moved = 0
    with _tx(db):
        for gid in ids:
            moved += db.execute("UPDATE learning_gaps SET status='invalidated', invalidated_at=max(updated_at, ?), "
                                "updated_at=max(updated_at, ?), scope_digest=NULL, scope_kind=NULL, "
                                "root_digest=NULL WHERE id=? AND status!='invalidated'",
                                (_time(now, "now"), now, gid)).rowcount
    return moved


# ---- hypotheses and experiments ---------------------------------------------------------------------------------------

def add_hypothesis(db, gap_id, *, label, prior, predictions, refutation, now) -> str:
    """A hypothesis for a gap: `predictions` and `refutation` map experiment kinds to the number each would show."""
    hid = new_id("hypothesis")
    with _tx(db):
        db.execute("INSERT INTO learning_hypotheses(id,gap_id,label,prior,predictions,refutation,status,created_at,"
                   "updated_at) VALUES(?,?,?,?,?,?,'open',?,?)",
                   (hid, gap_id, _word(label, HYPOTHESIS_LABELS, "label"), _number(prior, "prior", 0, 1), _json(predictions, "predictions"),
                    _json(refutation, "refutation"), _time(now, "now"), now))
    return hid


def move_hypothesis(db, hypothesis_id, old, new, now, *, posterior=None):
    extra = ", updated_at=max(updated_at, ?)", (_time(now, "now"),)
    if posterior is not None:
        extra = extra[0] + ", posterior=?", extra[1] + (_number(posterior, "posterior", 0, 1),)
    with _tx(db):
        _moved(db, "learning_hypotheses", hypothesis_id, "status", old, new, _HYPOTHESIS_MOVES, "hypothesis", extra)


def add_experiment(db, gap_id, *, kind, execution, design, verifier, budget, now, cycle_id=None, substep=None) -> str:
    """Plan an experiment for a gap: `design` (seed, variant digests, control, the prediction made before it runs)
    and `budget` hold numbers and fixed words. `cycle_id` and `substep` name the sleep step that runs it."""
    eid = new_id("experiment")
    with _tx(db):
        db.execute("INSERT INTO learning_experiments(id,gap_id,kind,execution,design,verifier,budget,state,cycle_id,"
                   "substep,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'planned',?,?,?,?)",
                   (eid, gap_id, _word(kind, schema.LEARNING_EXPERIMENT_KINDS, "kind"),
                    _word(execution, EXECUTIONS, "execution"), _json(design, "design"),
                    _word(verifier, VERIFIERS, "verifier"),
                    _json(budget, "budget"), cycle_id, substep, _time(now, "now"), now))
    return eid


def start_experiment(db, experiment_id, now):
    with _tx(db):
        _moved(db, "learning_experiments", experiment_id, "state", "planned", "running", _EXPERIMENT_MOVES,
               "experiment", (", updated_at=max(updated_at, ?)", (_time(now, "now"),)))


def set_cursor(db, experiment_id, evaluations):
    """Write how many evaluations a search has done (the experiment's `cursor`) while it is planned or running."""
    with _tx(db):
        done = db.execute("UPDATE learning_experiments SET cursor=? WHERE id=? AND state IN ('planned','running')",
                          (_count(evaluations, "the cursor"), experiment_id)).rowcount
        if done != 1:
            row = db.execute("SELECT state FROM learning_experiments WHERE id=?", (experiment_id,)).fetchone()
            if row is None:
                raise NotFound(f"no experiment {experiment_id}")
            raise Conflict(f"experiment {experiment_id} is {row[0]}: its cursor is written while it runs")


def finish_experiment(db, experiment_id, *, cost, result, result_word, now, stopped=False):
    """Write an experiment's cost and result, once, and end it (`done`, or `stopped` when cut short)."""
    word = _word(result_word, schema.LEARNING_RESULT_WORDS, "result word")
    with _tx(db):
        state = db.execute("SELECT state FROM learning_experiments WHERE id=?", (experiment_id,)).fetchone()
        if state is None:
            raise NotFound(f"no experiment {experiment_id}")
        _moved(db, "learning_experiments", experiment_id, "state", state[0], "stopped" if stopped else "done",
               _EXPERIMENT_MOVES, "experiment",
               (", cost=?, result=?, result_word=?, finished_at=?, updated_at=max(updated_at, ?)",
                (_json(cost, "cost"), _json(result, "result"), word, _time(now, "now"), now)))


# ---- candidates -------------------------------------------------------------------------------------------------------

def propose(db, gap_id, *, destination, payload, now, parent_id=None, capability=CAPABILITY) -> str:
    """A candidate change for a gap; returns its id. Its lineage is its parent's gaps and its own gap: a forget that
    invalidates any of them invalidates it."""
    cid = new_id("candidate")
    with _tx(db):
        if parent_id is None:
            generation, lineage = 0, [gap_id]
        else:
            parent = db.execute("SELECT generation, lineage FROM learning_candidates WHERE id=?",
                                (parent_id,)).fetchone()
            if parent is None:
                raise NotFound(f"no candidate {parent_id}")
            generation, lineage = parent[0] + 1, json.loads(parent[1])
            lineage += [] if gap_id in lineage else [gap_id]
        db.execute("INSERT INTO learning_candidates(id,capability,gap_id,parent_id,generation,lineage,destination,"
                   "payload,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,'proposed',?,?)",
                   (cid, _word(capability, schema.LEARNING_CAPABILITIES, "capability"), gap_id, parent_id, generation,
                    _json(sorted(lineage), "lineage", list),
                    _word(destination, schema.LEARNING_DESTINATIONS, "destination"), _json(payload, "payload"),
                    _time(now, "now"), now))
    return cid


def judge(db, candidate_id, *, training, divergence, test, rule_word, now, reconsider=None):
    """Write a candidate's training record, divergence from its parent and test, once, with the rule's word: an
    `eligible` candidate waits for the owner; a `rejected` or `abstained` one is rejected, with what later
    observation would justify reconsidering it."""
    word = _word(rule_word, schema.LEARNING_RULE_WORDS, "the rule's word")
    with _tx(db):
        _moved(db, "learning_candidates", candidate_id, "state", "proposed",
               "eligible" if word == "eligible" else "rejected", _CANDIDATE_MOVES, "candidate",
               (", training=?, divergence=?, test=?, rule_word=?, reconsider=?, updated_at=max(updated_at, ?)",
                (_json(training, "training"), _number(divergence, "divergence", 0), _json(test, "test"), word,
                 _json(reconsider, "reconsider"), _time(now, "now"))))


def active(db, capability=CAPABILITY):
    """The id of the active candidate for `capability`, or None."""
    row = db.execute("SELECT id FROM learning_candidates WHERE capability=? AND state='active'",
                     (capability,)).fetchone()
    return row[0] if row else None


def _decided_by(harness):
    if harness is None:
        return "owner"
    if harness is HARNESS_OWNER:
        return "harness_owner"
    raise ValidationError("only a harness passes its marker; the owner's decision passes none")


def _ledger(db, candidate, decision, decided_by, now, restored_from=None):
    """One improvement_ledger row for an adoption (`retain`) or a rollback (`revert`) of `candidate`; a parent made
    active again by the rollback of `restored_from` says so, not "adopted by you"."""
    cid, gap_id, destination, lineage, test = candidate
    words = {"retain": "adopted by you", "revert": "rolled back"}[decision]
    if restored_from is not None:
        words = f"active again after you rolled back candidate {restored_from}"
    if decided_by == "harness_owner":
        words += " (a harness world's simulated owner)"
    db.execute("INSERT INTO improvement_ledger(capability,level,change,evidence,generalisation,regressions,cost,"
               "reproducibility,decision,decided_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (LEDGER_CAPABILITY, LEVELS[destination], f"candidate {cid} ({destination}): {words}",
                json.dumps({"candidate": cid, "gap": gap_id, "test": json.loads(test) if test else None},
                           sort_keys=True),
                "{}", "{}", "{}", json.dumps({"lineage": json.loads(lineage)}, sort_keys=True), decision, decided_by,
                now))


def activate(db, candidate_id, now, *, harness=None, restored_from=None) -> dict:
    """Adopt a candidate: it becomes the active one for its capability (the one active before is superseded), and one
    improvement_ledger row says so, in one transaction. The candidate must be eligible, rolled back or superseded
    (tested and found eligible), with a destination that changes a response; an adapter is adopted by a harness
    world's simulated owner only (HARNESS_OWNER). `restored_from`: the child whose rollback makes this parent active
    again; the ledger row says that, not "adopted by you". Returns {"active", "superseded"}."""
    by = _decided_by(harness)
    now = _time(now, "now")
    with _tx(db):
        row = db.execute("SELECT id, gap_id, destination, lineage, test, state, capability FROM learning_candidates "
                         "WHERE id=?", (candidate_id,)).fetchone()
        if row is None:
            raise NotFound(f"no candidate {candidate_id}")
        if row[5] == "active":
            raise Conflict(f"candidate {candidate_id} is active already")
        if row[5] not in ("eligible", "rolled_back", "superseded"):
            raise Conflict(f"candidate {candidate_id} is {row[5]}: only a candidate its test found eligible is adopted")
        if row[2] not in LEVELS:
            raise Conflict(f"a candidate for the {row[2]} destination is not adopted by this version")
        if row[2] == "adapter" and by != "harness_owner":
            raise Conflict("an adapter candidate is tried in the practice harness only; you cannot adopt it here")
        before = active(db, row[6])
        if before is not None:
            _moved(db, "learning_candidates", before, "state", "active", "superseded", _CANDIDATE_MOVES, "candidate",
                   (", updated_at=max(updated_at, ?)", (now,)))
        _moved(db, "learning_candidates", candidate_id, "state", row[5], "active", _CANDIDATE_MOVES, "candidate",
               (", decided_by=?, decided_at=?, updated_at=max(updated_at, ?)", (by, now, now)))
        db.execute("UPDATE learning_gaps SET status='adopted', updated_at=max(updated_at, ?) "
                   "WHERE id=? AND status='eligible'", (now, row[1]))
        _ledger(db, row[:5], "retain", by, now, restored_from)
        store.bump_state_version(db)
    return {"active": candidate_id, "superseded": before}


def rollback(db, candidate_id, now, *, harness=None) -> dict:
    """Roll back the active candidate: it is rolled back, none is active (the rules in force decide again), the
    reference requests it made that are still open are closed as a model change naming it (spec v1 L1: no request of
    a candidate that is gone stays open or counts), and one improvement_ledger row says so, in one transaction.
    Returns {"rolled_back", "closed"}: the ids of the requests closed."""
    from ..instance import executive

    by = _decided_by(harness)
    now = _time(now, "now")
    with _tx(db):
        row = db.execute("SELECT id, gap_id, destination, lineage, test FROM learning_candidates WHERE id=?",
                         (candidate_id,)).fetchone()
        if row is None:
            raise NotFound(f"no candidate {candidate_id}")
        _moved(db, "learning_candidates", candidate_id, "state", "active", "rolled_back", _CANDIDATE_MOVES,
               "candidate", (", decided_by=?, decided_at=?, updated_at=max(updated_at, ?)", (by, now, now)))
        opened = db.execute("SELECT p.id, p.epoch FROM pending p JOIN learning_uses u ON u.pending_id = p.id "
                            "WHERE u.candidate_id=? AND u.taken_action='test_reference' AND p.kind='test_reference' "
                            "AND p.resolved_at IS NULL ORDER BY p.id", (candidate_id,)).fetchall()
        text = f"{executive.MODEL_CHANGE} learned-v1 candidate {candidate_id}, which made this reference request, " \
               "was rolled back"
        for pid, _ in opened:
            db.execute("UPDATE pending SET resolved_at=?, resolution=? WHERE id=?", (now, text, pid))
        if opened and store.config(db).mcs_observe:     # their predictions end as executive.close_superseded's do
            for epoch in sorted({e for _, e in opened}):
                ended = [pid for pid, e in opened if e == epoch]
                executive._observe(db, lambda ledger, epoch=epoch, ended=ended: ledger.emit(db, now, epoch=epoch,
                                                                                            ended=ended))
        _ledger(db, row, "revert", by, now)
        store.bump_state_version(db)
    return {"rolled_back": candidate_id, "closed": [pid for pid, _ in opened]}


def finalise_scope(db, trace_id, scope_digest, at):
    """Make an `unrefuted` outcome final at `at` (no owner's confirmation may turn it into `wrong` after that); once,
    and never before it was settled. Returns whether it was made final now."""
    with _tx(db):
        return db.execute("UPDATE learning_trace_scopes SET final_at=? WHERE trace_id=? AND scope_digest=? AND "
                          "outcome='unrefuted' AND final_at IS NULL AND settled_at<=?",
                          (_time(at, "at"), trace_id, scope_digest, at)).rowcount == 1


def record_use(db, *, decision_id, candidate_id, trace_id, rules_action, taken_action, at, pending_id=None):
    """A decision the active candidate changed: what rules-v1 would have done, what was done, and the question the
    decision opened (`pending_id`; a reference request learned-v1 made is known by it, learning/rule.py)."""
    with _tx(db):
        db.execute("INSERT INTO learning_uses(decision_id,candidate_id,trace_id,rules_action,taken_action,at,"
                   "pending_id) VALUES(?,?,?,?,?,?,?)",
                   (_count(decision_id, "decision id"), candidate_id, trace_id,
                    _word(rules_action, schema.LEARNING_ACTIONS, "rules action"),
                    _word(taken_action, schema.LEARNING_ACTIONS, "taken action"), _time(at, "at"),
                    None if pending_id is None else _count(pending_id, "question id")))


# ---- learning policies ------------------------------------------------------------------------------------------------

def add_policy(db, *, parameters, origin, now, parent_id=None, prediction=None, rejection=None) -> str:
    """A version of the learning policy: its numbers, where they came from, and (before any trial) its prediction
    and the condition that would reject it."""
    pid = new_id("policy")
    with _tx(db):
        if parent_id is None:
            generation = 0
        else:
            parent = db.execute("SELECT generation FROM learning_policies WHERE id=?", (parent_id,)).fetchone()
            if parent is None:
                raise NotFound(f"no learning policy {parent_id}")
            generation = parent[0] + 1
        db.execute("INSERT INTO learning_policies(id,parent_id,generation,parameters,origin,prediction,rejection,"
                   "state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'proposed',?,?)",
                   (pid, parent_id, generation, _numbers(parameters, "parameters", 32),
                    _word(origin, schema.LEARNING_POLICY_ORIGINS, "origin"), _json(prediction, "prediction"),
                    _json(rejection, "rejection"), _time(now, "now"), now))
    return pid


def try_policy(db, policy_id, *, trial, passed, now):
    """Write a learning policy's trial, once: it passed (eligible) or failed."""
    with _tx(db):
        _moved(db, "learning_policies", policy_id, "state", "proposed", "eligible" if passed else "failed",
               _POLICY_MOVES, "learning policy",
               (", trial=?, updated_at=max(updated_at, ?)", (_json(trial, "trial"), _time(now, "now"))))


def move_policy(db, policy_id, old, new, now, *, decided_by=None):
    """Move a learning policy (schema.LEARNING_POLICY_TRANSITIONS). Putting one in force (`active`) names who did:
    the owner, a harness world's simulated owner, or its trial; the one in force before is retired."""
    now = _time(now, "now")
    with _tx(db):
        extra = (", updated_at=max(updated_at, ?)", (now,))
        if new == "active":
            by = _word(decided_by, schema.LEARNING_POLICY_DECIDED_BY, "who put the policy in force")
            extra = (extra[0] + ", decided_by=?, decided_at=?", extra[1] + (by, now))
            current = db.execute("SELECT id FROM learning_policies WHERE state='active'").fetchone()
            if current is not None and current[0] != policy_id:
                _moved(db, "learning_policies", current[0], "state", "active", "retired", _POLICY_MOVES,
                       "learning policy", (", updated_at=max(updated_at, ?)", (now,)))
        _moved(db, "learning_policies", policy_id, "state", old, new, _POLICY_MOVES, "learning policy", extra)


# ---- storage caps (spec 15.12) ----------------------------------------------------------------------------------------

_SETTLED = schema.LEARNING_GAP_SETTLED
_OPEN_GAP_TRACES = ("SELECT r.ref FROM learning_refs r JOIN learning_gaps g ON g.id = r.gap_id "
                    f"WHERE r.kind = 'trace' AND g.status NOT IN ({','.join('?' * len(_SETTLED))})")


def prune(db, now, caps=None) -> dict:
    """Enforce every storage cap (learning/config.py CAPS; the saved settings' when `caps` is None); returns what was
    removed or reduced, by table. Traces older than `trace_days`, and the oldest beyond `traces`, go unless a gap not
    yet settled refers to them (their scopes and uses go with them). Settled gaps beyond `gaps` are reduced to their
    summary row (their references, hypotheses and experiments go). An experiment drops its design once its gap is
    settled; the oldest finished experiments of settled gaps beyond `experiments` go. A rejected candidate drops its
    payload after `rejected_payload_days`; the oldest rejected or invalidated candidates beyond `candidates` go when
    nothing refers to them. The oldest uses beyond `uses` go. A failed learning policy keeps its parameters and its
    result only; the oldest failed or retired ones beyond `policies` go when nothing refers to them. (A reference
    goes with the record it names, by the schema's triggers.) It writes the learning tables only: not even the state
    version moves, so a prune at `observe` leaves every other table as it was (RECURSIVE R3-A3 review)."""
    caps = dict(config.load(db).config.caps if caps is None else caps)
    now = _time(now, "now")
    out = {}
    with _tx(db):
        protect = f"id NOT IN ({_OPEN_GAP_TRACES})"
        out["traces"] = db.execute(f"DELETE FROM learning_traces WHERE issued_at < ? AND {protect}",
                                   (now - caps["trace_days"] * DAY, *_SETTLED)).rowcount
        out["traces"] += db.execute(
            f"DELETE FROM learning_traces WHERE id IN (SELECT id FROM learning_traces WHERE {protect} "
            "ORDER BY issued_at, id LIMIT max(0, (SELECT count(*) FROM learning_traces) - ?))",
            (*_SETTLED, caps["traces"])).rowcount
        settled = f"status IN ({','.join('?' * len(_SETTLED))})"
        reduce = [r[0] for r in db.execute(
            f"SELECT id FROM learning_gaps WHERE {settled} AND reduced = 0 ORDER BY updated_at, id "
            "LIMIT max(0, (SELECT count(*) FROM learning_gaps WHERE reduced = 0) - ?)",
            (*_SETTLED, caps["gaps"]))]
        for gid in reduce:
            db.execute("DELETE FROM learning_refs WHERE gap_id=?", (gid,))
            db.execute("DELETE FROM learning_hypotheses WHERE gap_id=?", (gid,))
            db.execute("DELETE FROM learning_experiments WHERE gap_id=?", (gid,))
            db.execute("UPDATE learning_gaps SET reduced=1, updated_at=max(updated_at, ?) WHERE id=?", (now, gid))
        out["gaps_reduced"] = len(reduce)
        out["designs_dropped"] = db.execute(
            "UPDATE learning_experiments SET design=NULL WHERE design IS NOT NULL AND gap_id IN "
            f"(SELECT id FROM learning_gaps WHERE {settled})", _SETTLED).rowcount
        out["experiments"] = db.execute(
            "DELETE FROM learning_experiments WHERE id IN (SELECT id FROM learning_experiments WHERE state IN "
            f"('done','stopped') AND gap_id IN (SELECT id FROM learning_gaps WHERE {settled}) ORDER BY updated_at, id "
            "LIMIT max(0, (SELECT count(*) FROM learning_experiments) - ?))", (*_SETTLED, caps["experiments"])).rowcount
        out["payloads_dropped"] = db.execute(
            "UPDATE learning_candidates SET payload=NULL WHERE state='rejected' AND payload IS NOT NULL "
            "AND updated_at < ?", (now - caps["rejected_payload_days"] * DAY,)).rowcount
        unreferenced = ("id NOT IN (SELECT parent_id FROM learning_candidates WHERE parent_id IS NOT NULL) "
                        "AND id NOT IN (SELECT candidate_id FROM learning_uses) "
                        "AND id NOT IN (SELECT candidate_id FROM learning_traces WHERE candidate_id IS NOT NULL)")
        out["candidates"] = db.execute(
            "DELETE FROM learning_candidates WHERE id IN (SELECT id FROM learning_candidates WHERE state IN "
            f"('rejected','invalidated') AND {unreferenced} ORDER BY updated_at, id "
            "LIMIT max(0, (SELECT count(*) FROM learning_candidates) - ?))", (caps["candidates"],)).rowcount
        out["uses"] = db.execute(
            "DELETE FROM learning_uses WHERE decision_id IN (SELECT decision_id FROM learning_uses ORDER BY at, "
            "decision_id LIMIT max(0, (SELECT count(*) FROM learning_uses) - ?))", (caps["uses"],)).rowcount
        out["policy_predictions_dropped"] = db.execute(
            "UPDATE learning_policies SET prediction=NULL, rejection=NULL WHERE state='failed' "
            "AND (prediction IS NOT NULL OR rejection IS NOT NULL)").rowcount
        out["policies"] = db.execute(
            "DELETE FROM learning_policies WHERE id IN (SELECT id FROM learning_policies WHERE state IN "
            "('failed','retired') AND id NOT IN (SELECT parent_id FROM learning_policies WHERE parent_id IS NOT NULL) "
            "ORDER BY updated_at, id LIMIT max(0, (SELECT count(*) FROM learning_policies) - ?))",
            (caps["policies"],)).rowcount
    return out


# ---- restore ----------------------------------------------------------------------------------------------------------

def _present(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_traces'").fetchone() \
        is not None


def held(db):
    """What the live file holds of the learning record, for a restore's replay (checkpoints._read_forgets): the keys
    of every row, with the state of each gap and candidate. None when the file has no learning tables."""
    if not _present(db):
        return None
    return {
        "traces": {r[0] for r in db.execute("SELECT id FROM learning_traces")},
        "scopes": {tuple(r) for r in db.execute("SELECT trace_id, scope_digest FROM learning_trace_scopes")},
        "gaps": dict(db.execute("SELECT id, status FROM learning_gaps")),
        "refs": {tuple(r) for r in db.execute("SELECT gap_id, kind, ref FROM learning_refs")},
        "hypotheses": {r[0] for r in db.execute("SELECT id FROM learning_hypotheses")},
        "experiments": {r[0] for r in db.execute("SELECT id FROM learning_experiments")},
        "candidates": dict(db.execute("SELECT id, state FROM learning_candidates")),
        "uses": {r[0] for r in db.execute("SELECT decision_id FROM learning_uses")},
        "policies": {r[0] for r in db.execute("SELECT id FROM learning_policies")},
    }


def replay(copy, live, now) -> dict:
    """Inside a restore's transaction on `copy` (after the forgets are replayed into it, whose triggers already took
    what they reach): keep only the learning rows the live file holds (`live`, from held(); None: nothing to compare
    with, the copy stands as it is), so nothing forgotten or pruned since the copy was written comes back; a gap or a
    candidate the live file has invalidated is invalidated in the copy (and with the gap, its lineage); a candidate
    active in the copy that the live file rolled back or invalidated is so in the copy, as is one the owner's carried
    revert (checkpoints._live_reverts) ended. Returns the counts, by what was done."""
    if live is None or not _present(copy):
        return {}
    out = {}

    def gone(table, key, keys, kept):
        rows = [r for r in copy.execute(f"SELECT {key} FROM {table}") if (r[0] if len(r) == 1 else tuple(r))
                not in kept]
        for r in rows:
            where = " AND ".join(f"{k}=?" for k in keys)
            copy.execute(f"DELETE FROM {table} WHERE {where}", tuple(r))
        if rows:
            out[table] = len(rows)

    # what the live file invalidated or ended, first: the triggers carry it down the lineage
    for gid, status in live["gaps"].items():
        if status == "invalidated":
            copy.execute("UPDATE learning_gaps SET status='invalidated', invalidated_at=max(updated_at, ?), "
                         "updated_at=max(updated_at, ?), scope_digest=NULL, scope_kind=NULL, root_digest=NULL "
                         "WHERE id=? AND status!='invalidated'", (now, now, gid))
    ended = [(cid, state) for cid, state in live["candidates"].items() if state in ("invalidated", "rolled_back")]
    for cid, state in ended:
        row = copy.execute("SELECT state FROM learning_candidates WHERE id=?", (cid,)).fetchone()
        if row is not None and row[0] != state and (row[0], state) in _CANDIDATE_MOVES:
            copy.execute("UPDATE learning_candidates SET state=?, updated_at=max(updated_at, ?) WHERE id=?",
                         (state, now, cid))
            out["candidates_ended"] = out.get("candidates_ended", 0) + 1
    latest = copy.execute("SELECT decision, decided_by FROM improvement_ledger WHERE capability=? ORDER BY id DESC "
                          "LIMIT 1", (LEDGER_CAPABILITY,)).fetchone()
    if latest == ("revert", "owner"):
        out["candidates_ended"] = out.get("candidates_ended", 0) + copy.execute(
            "UPDATE learning_candidates SET state='rolled_back', updated_at=max(updated_at, ?) WHERE state='active'",
            (now,)).rowcount
    # then every row the live file no longer holds (the delete triggers take the rows resting on it)
    gone("learning_uses", "decision_id", ("decision_id",), live["uses"])
    gone("learning_traces", "id", ("id",), live["traces"])
    gone("learning_trace_scopes", "trace_id, scope_digest", ("trace_id", "scope_digest"), live["scopes"])
    gone("learning_refs", "gap_id, kind, ref", ("gap_id", "kind", "ref"), live["refs"])
    gone("learning_hypotheses", "id", ("id",), live["hypotheses"])
    gone("learning_experiments", "id", ("id",), live["experiments"])
    gone("learning_policies", "id", ("id",), live["policies"])
    missing = [r[0] for r in copy.execute("SELECT id FROM learning_candidates") if r[0] not in live["candidates"]]
    for cid in missing:
        copy.execute("UPDATE learning_candidates SET state='invalidated', updated_at=max(updated_at, ?) "
                     "WHERE id=? AND state='active'", (now, cid))
        copy.execute("DELETE FROM learning_candidates WHERE id=?", (cid,))
    if missing:
        out["learning_candidates"] = len(missing)
    missing = [r[0] for r in copy.execute("SELECT id FROM learning_gaps") if r[0] not in live["gaps"]]
    for gid in missing:         # its candidates are invalidated first: none rests on a gap the copy does not hold
        copy.execute("UPDATE learning_gaps SET status='invalidated', invalidated_at=max(updated_at, ?), "
                     "updated_at=max(updated_at, ?), scope_digest=NULL, scope_kind=NULL, root_digest=NULL "
                     "WHERE id=? AND status!='invalidated'", (now, now, gid))
        copy.execute("DELETE FROM learning_candidates WHERE gap_id=?", (gid,))
        copy.execute("DELETE FROM learning_gaps WHERE id=?", (gid,))
    if missing:
        out["learning_gaps"] = len(missing)
    return out
