"""The single writer of the `foresight_*` tables (schema 38, PREDICTIVE spec 1.2, AM10); foresight/learn.py writes
associations and versions through it.

The decision record (foresight_decisions; producer: the nervous loop and the research adapter; readers: learn.py,
explanations, the evaluator; it goes with its task through foresight_refs):
- `commit(db, ...)` writes, timestamped and before the result is observed, what was known before choosing (domain,
  scope, decision point, step, goal digests, observation references, cues, the allowed alternatives with their scores,
  the existing policy's choice and the flags select.decide reads, the remaining budget) and the prediction (the
  chosen option, horizon, expected effects, estimated cost, policy version, evidence references). Those columns are
  never rewritten (schema trigger).
- `resolve(db, decision_id, ...)` writes the resolution once (supported / contradicted / unknown, the outcome source,
  the attribution, the observed effects, the measured consequence); a second resolve raises Conflict.
- `contribution(db, decision_id, ...)` writes, once, which version and associations changed the choice and what the
  choice would have been without them, in mode `product` or `shadow`.
- `replay(db, decision_id, learned=False)` re-runs select.decide on the stored inputs, with the associations of the
  version the decision read (`learned=True`) or with none (`learned=False`): the learned contribution disabled.

Versions (foresight_versions; audit): `create_version` makes a candidate from the newest live version (its active
associations copied); `to_shadow`, `adopt` (shadow -> adopted; the adopted one becomes superseded and is remembered as
`replaced`), `rollback` (the adopted one rolled back, the version it replaced adopted again), `retire` (its
associations deleted; a candidate or shadow retired before any child took its counts releases its records for the
next consolidation). Consumers read only the adopted version (`estimators(..., which="adopted")`), and in mode shadow
also the shadow one. Associations (foresight_assoc; numbers and fixed words) are written only into a candidate;
`drop_skill_exceptions` deletes, from every version, the skill exceptions of skills that can no longer be used (a
forget through a dependent artifact, like `forget_scope`).

Corrections (foresight_corrections; the owner's statements, scope-local): `record_correction`, `corrections(scope)`,
`count_correction` (later support and contradiction), `delete_correction` (the owner's command) and `forget_scope`
(the scope's forget: its corrections, decisions and local associations). `held` and `carry` give a restored copy the
live file's corrections and version states (checkpoints._replay), so a deleted correction or a rollback is never
undone by a restore.

Functions that write join the caller's transaction or open one of their own (the nervous record's pattern). Times
are the caller's; nothing here reads a clock.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import math
import re
import secrets

from ..instance import schema, store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import relations
from . import select as selection
from .estimate import HALF_LIFE_DAYS, Cell, Critic, CueWarning, Ego, World, merge

PREFIXES = schema.FORESIGHT_ID_PREFIXES
TABLES = schema.FORESIGHT_TABLES
VERSION_STATES = ("candidate", "shadow", "adopted", "superseded", "rolled_back", "retired")
VERSION_MOVES = (("candidate", "shadow"), ("shadow", "adopted"), ("adopted", "superseded"),
                 ("adopted", "rolled_back"), ("superseded", "adopted"), ("candidate", "retired"),
                 ("shadow", "retired"), ("superseded", "retired"), ("rolled_back", "retired"))
LIVE_STATES = ("candidate", "shadow", "adopted")
DECIDERS = ("consolidation", "owner", "harness")
REF_KINDS = ("task", "episode", "source")
RECORD_MODES = ("observe", "shadow", "active")
CORRECTION_RULES = ("authoritative_view",)
CONTEXT_KEYS = ("existing", "reflex_applies", "reflex_state", "candidates_disagree", "write_uncertain",
                "budget_remaining", "verify_reserve", "age_seconds", "uncertainty", "channel", "env_class", "skill")
CONSEQUENCE_KEYS = ("unresolved", "retries", "seconds")
CONTRIBUTION_KEYS = ("version", "assoc", "mode", "unlearned")
ASSOC_COLUMNS = ("id", "version", "scope", "kind", "key", "n", "s", "ss", "hi", "missing", "internal",
                 "contradictions", "at", "last_at", "state")
_DIGEST64 = re.compile(r"[0-9a-f]{64}")
_DIGEST16 = re.compile(r"[0-9a-f]{16}")
_VALUE = re.compile(r"[a-z0-9_.:-]{1,64}")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_OBSERVATION = re.compile(r"[0-9a-f]{64}|[0-9a-f]{16}|source:[1-9][0-9]{0,18}")


@contextmanager
def transaction(db):
    """The caller's transaction when one is open, else a write transaction of its own."""
    if db.in_transaction:
        yield db
    else:
        with store.write(db):
            yield db


def new_id(kind: str) -> str:
    """A fresh id of `kind` (decision, assoc, version, correction): its prefix and 32 random lowercase hex."""
    if kind not in PREFIXES:
        raise ValidationError(f"no foresight id of kind {kind!r}")
    return PREFIXES[kind] + secrets.token_hex(16)


def check_id(value, kind: str) -> str:
    """`value` when it is an id of `kind`, else ValidationError."""
    prefix = PREFIXES[kind]
    if not (isinstance(value, str) and len(value) == len(prefix) + 32 and value.startswith(prefix)
            and all(c in "0123456789abcdef" for c in value[len(prefix):])):
        raise ValidationError(f"not a foresight {kind} id")
    return value


def _word(value, words, what):
    try:
        return relations.check_word(value, words, what)
    except ValueError as error:
        raise ValidationError(str(error)) from None


def _scope(value, *, shared=False):
    if isinstance(value, str) and (_DIGEST64.fullmatch(value) or value == relations.NO_PROJECT
                                   or (shared and value == relations.SHARED_SCOPE)):
        return value
    raise ValidationError("a scope is a scope key (config.scope_key) or a fixed scope")


def _number(value, what, low=None, high=None, null=False):
    if value is None and null:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError(f"{what} must be a finite number")
    if (low is not None and value < low) or (high is not None and value > high):
        raise ValidationError(f"{what} must be within {low}..{high}")
    return value


def _flag(value, what):
    if not isinstance(value, bool):
        raise ValidationError(f"{what} is True or False")
    return value


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _cues(value) -> relations.Cues:
    if not isinstance(value, relations.Cues):
        raise ValidationError("cues are a relations.Cues value")
    return value


def skill_key(skill_id: str) -> str:
    """The 16-hex digest that stands for a skill in an association key (a skill id is not a fixed word)."""
    if not isinstance(skill_id, str) or not re.fullmatch(r"nk_[0-9a-f]{32}", skill_id):
        raise ValidationError("not a skill id")
    return hashlib.sha256(skill_id.encode()).hexdigest()[:16]


# ---- the decision record ----------------------------------------------------------------------------------------------

def commit(db, *, domain: str, scope: str, point: str, cues: relations.Cues, allowed, chosen: str, existing: str,
           now: float, mode: str, step: int = 0, budget_remaining: float = 0.0, verify_reserve: float = 0.0,
           reflex_applies: bool = False, reflex_state: str = "none", candidates_disagree: bool = False,
           write_uncertain: bool = False, age_seconds: float | None = None, uncertainty: float | None = None,
           channel: str | None = None, env_class: str | None = None, skill: str | None = None,
           scores: dict | None = None, route: str | None = None, why=(), horizon: int = 1, expected=(),
           estimated_cost: float | None = None, policy_version: str | None = None, evidence=(),
           goal_digest: str | None = None, subgoal_digest: str | None = None, observations=(), refs=()) -> str:
    """Write a decision record before its result is observed (module docstring); returns its id. `refs`: (kind, ref)
    pairs of REF_KINDS naming what this individual holds (a task id, an episode id, a source id)."""
    _word(domain, relations.DOMAINS, "domain")
    scope = _scope(scope)
    _word(point, relations.DECISION_POINTS, "decision point")
    cues = _cues(cues)
    allowed = tuple(allowed)
    if not allowed or len(set(allowed)) != len(allowed):
        raise ValidationError("the allowed alternatives are distinct choices, at least one")
    for c in allowed:
        _word(c, relations.CHOICES, "an allowed choice")
    _word(chosen, allowed, "the chosen option")
    _word(existing, allowed, "the existing choice")
    _word(mode, RECORD_MODES, "the record's mode")
    _word(reflex_state, selection.REFLEX_STATES, "reflex state")
    if isinstance(step, bool) or not isinstance(step, int) or step < 0:
        raise ValidationError("step is a whole number >= 0")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 1000:
        raise ValidationError("horizon is a whole number of steps from 1 to 1000")
    context = {"existing": existing, "reflex_applies": _flag(reflex_applies, "reflex_applies"),
               "reflex_state": reflex_state, "candidates_disagree": _flag(candidates_disagree, "candidates_disagree"),
               "write_uncertain": _flag(write_uncertain, "write_uncertain"),
               "budget_remaining": _number(budget_remaining, "budget_remaining", -1e9, 1e9),
               "verify_reserve": _number(verify_reserve, "verify_reserve", -1e9, 1e9)}
    if age_seconds is not None:
        context["age_seconds"] = _number(age_seconds, "age_seconds", 0, 1e9)
    if uncertainty is not None:
        context["uncertainty"] = _number(uncertainty, "uncertainty", 0, 1)
    if channel is not None:
        context["channel"] = _word(channel, relations.CHANNELS, "channel")
    if env_class is not None:
        if not (env_class == relations.ANY_CLASS or (isinstance(env_class, str) and _DIGEST16.fullmatch(env_class))):
            raise ValidationError("an environment class is a 16-hex digest or 'any'")
        context["env_class"] = env_class
    if skill is not None:
        skill_key(skill)
        context["skill"] = skill
    scores = {} if scores is None else dict(scores)
    for c, v in scores.items():
        _word(c, allowed, "a scored alternative")
        _number(v, f"the score of {c}", -1e9, 1e9)
    if route is not None:
        _word(route, relations.ROUTES, "route")
    why = [_word(w, selection.WHY, "a why word") for w in why]
    expected = [_word(e, relations.EFFECTS, "an expected effect") for e in dict.fromkeys(expected)]
    _number(estimated_cost, "estimated cost", 0, 1, null=True)
    if policy_version is not None:
        check_id(policy_version, "version")
    evidence = list(evidence)
    for e in evidence:
        if not isinstance(e, str) or not any(_matches_id(e, k) for k in PREFIXES):
            raise ValidationError("evidence names foresight ids")
    for d in (goal_digest, subgoal_digest):
        if d is not None and not (isinstance(d, str) and _DIGEST64.fullmatch(d)):
            raise ValidationError("a goal digest is 64 hex")
    observations = list(observations)
    for o in observations:
        if not isinstance(o, str) or not _OBSERVATION.fullmatch(o):
            raise ValidationError("an observation reference is a percept digest or source:<id>")
    refs = [(_word(k, REF_KINDS, "a reference kind"), str(r)) for k, r in refs]
    decision_id = new_id("decision")
    with transaction(db):
        db.execute(
            "INSERT INTO foresight_decisions(id, domain, scope, point, step, goal_digest, subgoal_digest, observations, "
            "cues, allowed, scores, context, route, why, chosen, horizon, expected, estimated_cost, policy_version, "
            "evidence, mode, committed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (decision_id, domain, scope, point, step, goal_digest, subgoal_digest, _json(observations), cues.text(),
             _json(list(allowed)), _json(scores), _json(context), route, _json(why), chosen, horizon, _json(expected),
             estimated_cost, policy_version, _json(evidence), mode, _number(now, "now", 0)))
        for kind, ref in refs:
            db.execute("INSERT INTO foresight_refs(decision_id, kind, ref) VALUES(?,?,?)", (decision_id, kind, ref))
    return decision_id


def _matches_id(value, kind):
    prefix = PREFIXES[kind]
    return len(value) == len(prefix) + 32 and value.startswith(prefix) and all(
        c in "0123456789abcdef" for c in value[len(prefix):])


def resolve(db, decision_id: str, *, resolution: str, source: str, now: float, attribution: str = "none",
            observed=None, unresolved: bool | None = None, retries: int = 0, seconds: float = 0.0) -> None:
    """Resolve a committed decision once (Conflict on a second resolve). `observed`: the effect words observed (None:
    the result was not observed); `unresolved`/`retries`/`seconds`: the later measured consequence (unresolved None:
    not observed)."""
    check_id(decision_id, "decision")
    _word(resolution, relations.RESOLUTIONS, "resolution")
    _word(source, relations.OUTCOME_SOURCES, "outcome source")
    _word(attribution, relations.ATTRIBUTIONS, "attribution")
    if source == relations.MISSING_SOURCE and (resolution != "unknown" or observed is not None):
        raise ValidationError("a missing outcome resolves unknown with nothing observed")
    observed = None if observed is None else [_word(e, relations.EFFECTS, "an observed effect")
                                              for e in dict.fromkeys(observed)]
    consequence = None
    if unresolved is not None:
        if isinstance(retries, bool) or not isinstance(retries, int) or not 0 <= retries <= 1000:
            raise ValidationError("retries is a whole number from 0 to 1000")
        consequence = {"unresolved": _flag(unresolved, "unresolved"), "retries": retries,
                       "seconds": _number(seconds, "seconds", 0, 1e9)}
    with transaction(db):
        row = db.execute("SELECT committed_at, resolved_at FROM foresight_decisions WHERE id=?",
                         (decision_id,)).fetchone()
        if row is None:
            raise NotFound(f"no decision {decision_id}")
        if row[1] is not None:
            raise Conflict(f"decision {decision_id} is resolved already")
        db.execute("UPDATE foresight_decisions SET resolution=?, outcome_source=?, attribution=?, observed=?, "
                   "consequence=?, resolved_at=? WHERE id=? AND resolved_at IS NULL",
                   (resolution, source, attribution, None if observed is None else _json(observed),
                    None if consequence is None else _json(consequence), max(_number(now, "now", 0), row[0]),
                    decision_id))


def resolve_orphans(db, now: float, older_than: float) -> int:
    """Resolve `unknown` with a missing outcome every decision still open that was committed more than `older_than`
    seconds before `now` (its task can no longer be running: the lease was lost before the task ended, or it crashed).
    Returns how many."""
    now, older_than = _number(now, "now", 0), _number(older_than, "older_than", 0)
    with transaction(db):
        return db.execute("UPDATE foresight_decisions SET resolution='unknown', outcome_source='missing', "
                          "attribution='none', observed=NULL, consequence=NULL, resolved_at=? "
                          "WHERE resolved_at IS NULL AND committed_at < ?", (now, now - older_than)).rowcount


def contribution(db, decision_id: str, *, version: str, assoc, mode: str, unlearned: str) -> None:
    """Write, once, what changed the decision's choice: the version, the association ids read, the mode (`product`
    or `shadow`) and the choice without them (`unlearned`)."""
    check_id(decision_id, "decision")
    check_id(version, "version")
    assoc = [check_id(a, "assoc") for a in assoc]
    _word(mode, ("product", "shadow"), "contribution mode")
    _word(unlearned, relations.CHOICES, "the unlearned choice")
    with transaction(db):
        row = db.execute("SELECT contribution FROM foresight_decisions WHERE id=?", (decision_id,)).fetchone()
        if row is None:
            raise NotFound(f"no decision {decision_id}")
        if row[0] is not None:
            raise Conflict(f"decision {decision_id} has its contribution already")
        db.execute("UPDATE foresight_decisions SET contribution=? WHERE id=?",
                   (_json({"version": version, "assoc": assoc, "mode": mode, "unlearned": unlearned}), decision_id))


_DECISION_COLUMNS = ("id", "domain", "scope", "point", "step", "goal_digest", "subgoal_digest", "observations", "cues",
                     "allowed", "scores", "context", "route", "why", "chosen", "horizon", "expected", "estimated_cost",
                     "policy_version", "evidence", "mode", "committed_at", "resolution", "outcome_source",
                     "attribution", "observed", "consequence", "resolved_at", "contribution", "consolidated_in")
_DECISION_JSON = ("observations", "allowed", "scores", "context", "why", "expected", "evidence", "observed",
                  "consequence", "contribution")


def _decision(row) -> dict:
    out = dict(zip(_DECISION_COLUMNS, row))
    for c in _DECISION_JSON:
        if out[c] is not None:
            out[c] = json.loads(out[c])
    out["cues"] = relations.parse_cues(out["cues"])
    return out


def decision(db, decision_id: str) -> dict | None:
    """The decision record (JSON decoded, cues as a Cues value), or None."""
    row = db.execute(f"SELECT {', '.join(_DECISION_COLUMNS)} FROM foresight_decisions WHERE id=?",
                     (decision_id,)).fetchone()
    return None if row is None else _decision(row)


def decisions(db, *, scope: str | None = None, resolved: bool | None = None, pending: bool = False) -> list:
    """Decision records in commit order: of one scope, resolved or not, or (pending) resolved and not yet
    consolidated."""
    where, params = ["1"], []
    if scope is not None:
        where.append("scope=?")
        params.append(scope)
    if resolved is not None:
        where.append("resolved_at IS NOT NULL" if resolved else "resolved_at IS NULL")
    if pending:
        where.append("resolved_at IS NOT NULL AND consolidated_in IS NULL")
    return [_decision(r) for r in db.execute(
        f"SELECT {', '.join(_DECISION_COLUMNS)} FROM foresight_decisions WHERE {' AND '.join(where)} "
        "ORDER BY committed_at, id", params)]


def refs(db, decision_id: str) -> list:
    """[(kind, ref)] of a decision."""
    return [tuple(r) for r in db.execute("SELECT kind, ref FROM foresight_refs WHERE decision_id=? ORDER BY kind, ref",
                                         (decision_id,))]


def mark_consolidated(db, decision_ids, version: str) -> int:
    """Mark resolved decisions as consumed by candidate `version` (learn.py)."""
    check_id(version, "version")
    done = 0
    with transaction(db):
        for d in decision_ids:
            done += db.execute("UPDATE foresight_decisions SET consolidated_in=? WHERE id=? AND consolidated_in IS NULL "
                               "AND resolved_at IS NOT NULL", (version, check_id(d, "decision"))).rowcount
    return done


# ---- associations and estimators --------------------------------------------------------------------------------------

def _assoc(row) -> dict:
    return dict(zip(ASSOC_COLUMNS, row))


def cell_of(row: dict) -> Cell:
    """The estimate.Cell an association row holds."""
    return Cell(row["n"], row["s"], row["ss"], row["hi"], row["missing"], row["internal"], row["at"], row["last_at"])


def assoc_rows(db, version: str, *, scope: str | None = None, kind: str | None = None, active: bool = True) -> list:
    """The association rows of a version (of one scope, one kind; active ones only unless `active` is False)."""
    where, params = ["version=?"], [version]
    if scope is not None:
        where.append("scope=?")
        params.append(scope)
    if kind is not None:
        where.append("kind=?")
        params.append(kind)
    if active:
        where.append("state='active'")
    return [_assoc(r) for r in db.execute(
        f"SELECT {', '.join(ASSOC_COLUMNS)} FROM foresight_assoc WHERE {' AND '.join(where)} "
        "ORDER BY scope, kind, key", params)]


def assoc_row(db, version: str, scope: str, kind: str, key: str) -> dict | None:
    """The association row of one key of a version, or None."""
    row = db.execute(f"SELECT {', '.join(ASSOC_COLUMNS)} FROM foresight_assoc WHERE version=? AND scope=? AND kind=? "
                     "AND key=?", (version, scope, kind, key)).fetchone()
    return None if row is None else _assoc(row)


def put_assoc(db, version: str, scope: str, kind: str, key: str, cell: Cell, *, contradictions: int = 0,
              state: str = "active") -> str:
    """Write one association of a candidate version (insert, or replace the counts of its key); returns its id."""
    _scope(scope, shared=True)
    _word(kind, relations.ASSOC_KINDS, "association kind")
    try:
        relations.parse_key(key)
    except ValueError as error:
        raise ValidationError(str(error)) from None
    if scope == relations.SHARED_SCOPE and (kind not in ("world", "critic", "cue", "order")
                                            or not relations.words_only(key)):
        raise ValidationError("the shared scope holds only fixed words of the kinds that cross domains")
    _word(state, ("active", "retired"), "association state")
    with transaction(db):
        held = db.execute("SELECT state FROM foresight_versions WHERE id=?", (check_id(version, "version"),)).fetchone()
        if held is None or held[0] != "candidate":
            raise Conflict("associations are written into a candidate version only")
        values = (cell.n, cell.s, cell.ss, cell.hi, cell.missing, cell.internal, contradictions, cell.at, cell.last_at,
                  state)
        row = db.execute("SELECT id FROM foresight_assoc WHERE version=? AND scope=? AND kind=? AND key=?",
                         (version, scope, kind, key)).fetchone()
        if row is not None:
            db.execute("UPDATE foresight_assoc SET n=?, s=?, ss=?, hi=?, missing=?, internal=?, contradictions=?, "
                       "at=?, last_at=?, state=? WHERE id=?", (*values, row[0]))
            return row[0]
        assoc_id = new_id("assoc")
        db.execute(f"INSERT INTO foresight_assoc({', '.join(ASSOC_COLUMNS)}) VALUES({', '.join('?' * 15)})",
                   (assoc_id, version, scope, kind, key, *values))
        return assoc_id


@dataclass
class Estimators:
    """The estimators of one scope (world, critic, ego and the cue warning; its local associations merged with the
    shared ones), the version they were read from (None: nothing learned) and the association ids read."""
    world: World
    critic: Critic
    ego: Ego
    version: str | None
    assoc: tuple
    cue: CueWarning = field(default_factory=CueWarning)


def empty() -> Estimators:
    """Estimators with nothing learned."""
    return Estimators(World(), Critic(), Ego(), None, ())


def estimators(db, scope: str, *, version: str | None = None, which: str = "adopted",
               half_life_days: float = HALF_LIFE_DAYS) -> Estimators:
    """The estimators of `scope` from `version`, else from the version in state `which` (adopted or shadow); empty
    when there is none. Local and shared rows of one key are merged (estimate.merge)."""
    _scope(scope)
    if version is None:
        _word(which, ("adopted", "shadow"), "which version")
        row = db.execute("SELECT id FROM foresight_versions WHERE state=?", (which,)).fetchone()
        if row is None:
            return empty()
        version = row[0]
    out = Estimators(World(half_life_days), Critic(half_life_days), Ego(half_life_days), version, (),
                     CueWarning(half_life_days))
    cells, ids = {}, []
    for row in db.execute(f"SELECT {', '.join(ASSOC_COLUMNS)} FROM foresight_assoc WHERE version=? AND state='active' "
                          "AND scope IN (?, ?) AND kind IN ('world','critic','ego','cue') ORDER BY id",
                          (version, scope, relations.SHARED_SCOPE)):
        a = _assoc(row)
        ids.append(a["id"])
        k = (a["kind"], a["key"])
        cells[k] = merge(cells[k], cell_of(a), half_life_days) if k in cells else cell_of(a)
    for (kind, key), cell in cells.items():
        getattr(out, kind).table.load(key, cell)
    out.assoc = tuple(ids)
    return out


def replay(db, decision_id: str, learned: bool = False) -> dict:
    """What the pure core chooses from a stored action decision's inputs, with the associations of the version it read
    (learned) or with none: {"choice", "route", "why", "version", "evaluations"}."""
    d = decision(db, check_id(decision_id, "decision"))
    if d is None:
        raise NotFound(f"no decision {decision_id}")
    if d["point"] not in relations.ACTION_POINTS:
        raise ValidationError("replay re-runs decisions of the four action decision points")
    found = estimators(db, d["scope"], version=d["policy_version"]) if learned and d["policy_version"] else empty()
    c = d["context"]
    made = selection.decide(d["point"], d["cues"], tuple(d["allowed"]), c["existing"], world=found.world,
                            critic=found.critic, now=d["committed_at"], budget_remaining=c["budget_remaining"],
                            verify_reserve=c["verify_reserve"], reflex_applies=c["reflex_applies"],
                            reflex_state=c["reflex_state"], candidates_disagree=c["candidates_disagree"],
                            write_uncertain=c["write_uncertain"])
    return {"choice": made.choice, "route": made.route.kind, "why": made.route.why, "version": found.version,
            "evaluations": made.evaluations}


def drop_skill_exceptions(db, keep) -> int:
    """Delete, from every version, the skill_exception associations whose skill digest (skill_key) is not in `keep`
    (learn.drop_skill_exceptions: forgetting through a dependent artifact). Returns how many went."""
    keep = set(keep)
    with transaction(db):
        gone = [i for i, key in db.execute("SELECT id, key FROM foresight_assoc WHERE kind='skill_exception'")
                if key.split("|", 1)[0] not in keep]
        for assoc_id in gone:
            db.execute("DELETE FROM foresight_assoc WHERE id=?", (assoc_id,))
    return len(gone)


# ---- versions ---------------------------------------------------------------------------------------------------------

_VERSION_COLUMNS = ("id", "parent", "replaced", "generation", "state", "decided_by", "created_at", "decided_at",
                    "summary")


def version(db, version_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(_VERSION_COLUMNS)} FROM foresight_versions WHERE id=?",
                     (version_id,)).fetchone()
    if row is None:
        return None
    out = dict(zip(_VERSION_COLUMNS, row))
    out["summary"] = json.loads(out["summary"])
    return out


def versions(db) -> list:
    return [version(db, v) for (v,) in db.execute("SELECT id FROM foresight_versions ORDER BY generation, created_at")]


def current(db, state: str = "adopted") -> str | None:
    """The id of the version in `state` (adopted or shadow), or None."""
    _word(state, ("adopted", "shadow"), "state")
    row = db.execute("SELECT id FROM foresight_versions WHERE state=?", (state,)).fetchone()
    return None if row is None else row[0]


def newest(db) -> str | None:
    """The newest live version (candidate, shadow or adopted), the parent of the next candidate, or None."""
    row = db.execute("SELECT id FROM foresight_versions WHERE state IN ('candidate','shadow','adopted') "
                     "ORDER BY generation DESC, created_at DESC, id LIMIT 1").fetchone()
    return None if row is None else row[0]


def made_since(db, since: float) -> dict | None:
    """The newest version a consolidation pass or the owner's lineage made at or after `since` (not the evaluator's
    `harness` versions), or None (learn.sleep_probe)."""
    row = db.execute("SELECT id FROM foresight_versions WHERE created_at >= ? AND decided_by != 'harness' "
                     "ORDER BY generation DESC, created_at DESC, id LIMIT 1", (_number(since, "since", 0),)).fetchone()
    return None if row is None else version(db, row[0])


def create_version(db, now: float, *, decided_by: str = "consolidation", parent: str | None = None) -> str:
    """A new candidate whose parent is `parent` (default: the newest live version), its parent's active associations
    copied; returns its id."""
    _word(decided_by, DECIDERS, "decided_by")
    now = _number(now, "now", 0)
    with transaction(db):
        parent = newest(db) if parent is None else check_id(parent, "version")
        generation = 0
        if parent is not None:
            row = db.execute("SELECT generation FROM foresight_versions WHERE id=?", (parent,)).fetchone()
            if row is None:
                raise NotFound(f"no version {parent}")
            generation = row[0] + 1
        vid = new_id("version")
        db.execute("INSERT INTO foresight_versions(id, parent, generation, state, decided_by, created_at, decided_at) "
                   "VALUES(?,?,?,'candidate',?,?,?)", (vid, parent, generation, decided_by, now, now))
        if parent is not None:
            for a in assoc_rows(db, parent):
                db.execute(f"INSERT INTO foresight_assoc({', '.join(ASSOC_COLUMNS)}) VALUES({', '.join('?' * 15)})",
                           (new_id("assoc"), vid, *(a[c] for c in ASSOC_COLUMNS[2:])))
    return vid


def set_summary(db, version_id: str, summary: dict) -> None:
    """Write a version's summary (numbers and fixed words)."""
    with transaction(db):
        db.execute("UPDATE foresight_versions SET summary=? WHERE id=?", (_json(summary), check_id(version_id,
                                                                                                    "version")))


def move(db, version_id: str, old: str, new: str, now: float, by: str, *, replaced: str | None = None) -> None:
    """Compare-and-set a version's state along VERSION_MOVES (ValidationError for an illegal move, NotFound, Conflict
    when it is not in `old`)."""
    check_id(version_id, "version")
    _word(by, DECIDERS, "decided_by")
    if (old, new) not in VERSION_MOVES:
        raise ValidationError(f"a foresight version does not move from {old} to {new}")
    with transaction(db):
        row = db.execute("SELECT state, decided_at FROM foresight_versions WHERE id=?", (version_id,)).fetchone()
        if row is None:
            raise NotFound(f"no version {version_id}")
        if row[0] != old:
            raise Conflict(f"version {version_id} is {row[0]}, not {old}")
        sql = ", replaced=?" if replaced is not None else ""
        db.execute(f"UPDATE foresight_versions SET state=?, decided_by=?, decided_at=?{sql} WHERE id=? AND state=?",
                   (new, by, max(_number(now, "now", 0), row[1]), *((replaced,) if replaced else ()), version_id,
                    old))


def _state(db, version_id):
    row = db.execute("SELECT state FROM foresight_versions WHERE id=?", (check_id(version_id, "version"),)).fetchone()
    if row is None:
        raise NotFound(f"no version {version_id}")
    return row[0]


def to_shadow(db, version_id: str, now: float, by: str = "consolidation") -> None:
    """A candidate becomes the shadow version (the shadow one before it is retired)."""
    with transaction(db):
        held = current(db, "shadow")
        if held is not None and held != version_id:
            retire(db, held, now, by)
        move(db, version_id, "candidate", "shadow", now, by)


def adopt(db, version_id: str, now: float, by: str = "owner") -> None:
    """The shadow version becomes the adopted one; the adopted one before it is superseded and remembered as
    `replaced`."""
    with transaction(db):
        held = current(db, "adopted")
        if held is not None:
            move(db, held, "adopted", "superseded", now, by)
        move(db, version_id, "shadow", "adopted", now, by, replaced=held)


def rollback(db, now: float, by: str = "owner") -> str | None:
    """The adopted version is rolled back and the version it replaced adopted again (none when it replaced none, or
    that one is retired); returns the adopted id afterwards (None: nothing learned is read). A candidate or shadow
    version built on the rolled-back one (its parent, or a descendant of it) is retired with it, children first: its
    counts include the rolled-back version's, so a later adopt would bring them back, and a new candidate must not
    take that lineage as its parent (`newest`)."""
    with transaction(db):
        held = current(db, "adopted")
        if held is None:
            raise Conflict("no adopted version to roll back")
        before = version(db, held)["replaced"]
        move(db, held, "adopted", "rolled_back", now, by)
        built, frontier = [], [held]
        while frontier:
            marks = ",".join("?" * len(frontier))
            frontier = [(r[0], r[1], r[2]) for r in db.execute(
                f"SELECT id, state, generation FROM foresight_versions WHERE parent IN ({marks})", frontier)]
            built += [r for r in frontier if r[1] in ("candidate", "shadow")]
            frontier = [r[0] for r in frontier]
        for vid, _, _ in sorted(built, key=lambda r: -r[2]):
            retire(db, vid, now, by)
        if before is not None and _state(db, before) == "superseded":
            move(db, before, "superseded", "adopted", now, by)
            return before
        return None


def retire(db, version_id: str, now: float, by: str = "owner") -> None:
    """Retire a version that is not adopted: its associations are deleted; a candidate or shadow version no live
    version descends from releases the records it consumed (they are consolidated again)."""
    with transaction(db):
        state = _state(db, version_id)
        if state == "adopted":
            raise Conflict("roll the adopted version back before retiring it")
        move(db, version_id, state, "retired", now, by)
        db.execute("DELETE FROM foresight_assoc WHERE version=?", (version_id,))
        child = db.execute("SELECT 1 FROM foresight_versions WHERE parent=? AND state != 'retired'",
                           (version_id,)).fetchone()
        if state in ("candidate", "shadow") and child is None:
            db.execute("UPDATE foresight_decisions SET consolidated_in=NULL WHERE consolidated_in=?", (version_id,))


# ---- corrections ------------------------------------------------------------------------------------------------------

_CORRECTION_COLUMNS = ("id", "scope", "rule", "value", "at", "support", "contradiction", "state", "withdrawn_at")


def record_correction(db, scope: str, rule: str, value: str, now: float) -> str:
    """Record the owner's correction in `scope` (the active one of the same rule is withdrawn); returns its id."""
    _scope(scope)
    _word(rule, CORRECTION_RULES, "correction rule")
    if not isinstance(value, str) or not _VALUE.fullmatch(value):
        raise ValidationError("a correction's value is a view's name: 1-64 of a-z 0-9 _ . : -")
    now = _number(now, "now", 0)
    cid = new_id("correction")
    with transaction(db):
        db.execute("UPDATE foresight_corrections SET state='withdrawn', withdrawn_at=? WHERE scope=? AND rule=? "
                   "AND state='active'", (now, scope, rule))
        db.execute("INSERT INTO foresight_corrections(id, scope, rule, value, at, state) VALUES(?,?,?,?,?,'active')",
                   (cid, scope, rule, value, now))
    return cid


def corrections(db, scope: str, *, active: bool = True) -> list:
    """The corrections of one scope (active ones only unless `active` is False), newest first."""
    _scope(scope)
    return [dict(zip(_CORRECTION_COLUMNS, r)) for r in db.execute(
        f"SELECT {', '.join(_CORRECTION_COLUMNS)} FROM foresight_corrections WHERE scope=?"
        + (" AND state='active'" if active else "") + " ORDER BY at DESC, id", (scope,))]


def count_correction(db, correction_id: str, *, supported: bool) -> None:
    """Count a later outcome for or against a correction."""
    column = "support" if _flag(supported, "supported") else "contradiction"
    with transaction(db):
        if db.execute(f"UPDATE foresight_corrections SET {column}={column}+1 WHERE id=?",
                      (check_id(correction_id, "correction"),)).rowcount != 1:
            raise NotFound(f"no correction {correction_id}")


def delete_correction(db, correction_id: str) -> int:
    """The owner's command: the correction is deleted."""
    with transaction(db):
        return db.execute("DELETE FROM foresight_corrections WHERE id=?",
                          (check_id(correction_id, "correction"),)).rowcount


def forget_scope(db, scope: str) -> dict:
    """The forget of a scope: its corrections, its decision records (their references with them) and its local
    associations in every version go. The `shared` scope may be forgotten too (it holds associations only: words
    and counts that crossed from every scope)."""
    _scope(scope, shared=True)
    with transaction(db):
        return {"corrections": db.execute("DELETE FROM foresight_corrections WHERE scope=?", (scope,)).rowcount,
                "decisions": db.execute("DELETE FROM foresight_decisions WHERE scope=?", (scope,)).rowcount,
                "associations": db.execute("DELETE FROM foresight_assoc WHERE scope=?", (scope,)).rowcount}


def forget_place(db, kind: str, identity: str) -> dict | None:
    """The forget of a place as its grant names it (environment kind, scope value), called by the owner's command
    `nsf nervous foresight forget-place`: `forget_scope` of its scope key.
    None when the file has no foresight tables or has never made a scope key (nothing can be held for any place),
    so that forgetting a place never creates the individual's salt."""
    from . import config
    if not present(db) or db.execute("SELECT 1 FROM meta WHERE key=?", (config.SALT_KEY,)).fetchone() is None:
        return None
    return forget_scope(db, config.scope_key(db, kind, identity))


# ---- a restore ---------------------------------------------------------------------------------------------------------

def present(db) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='foresight_corrections'"
                      ).fetchone() is not None


def held(db) -> dict | None:
    """What a restore carries from the live file: its corrections (rows) and its versions (rows), with the ids of its
    decision records and the scopes it holds anything of; None when the file has no foresight tables."""
    if not present(db):
        return None
    return {"corrections": db.execute(f"SELECT {', '.join(_CORRECTION_COLUMNS)} FROM foresight_corrections "
                                      "ORDER BY rowid").fetchall(),
            "versions": db.execute(f"SELECT {', '.join(_VERSION_COLUMNS)} FROM foresight_versions "
                                   "ORDER BY rowid").fetchall(),
            "decisions": {i for (i,) in db.execute("SELECT id FROM foresight_decisions")},
            "scopes": {s for (s,) in db.execute("SELECT scope FROM foresight_decisions UNION SELECT scope FROM "
                                                "foresight_corrections UNION SELECT scope FROM foresight_assoc")}}


def carry(live: dict | None, copy) -> dict:
    """Give a restored or rewritten copy (inside its replay transaction) the live file's corrections verbatim and the
    live state of every version both hold; a version the live file retired loses its associations in the copy too. A
    decision record the live file no longer holds goes, and the associations of a scope it holds nothing of: the owner
    forgot the place (forget_scope), which no tombstone says.
    A version only the copy holds stays as it is. Returns the counts changed."""
    if live is None or not present(copy):
        return {}
    out = {"foresight_corrections": 0, "foresight_versions": 0}
    before = copy.execute("SELECT * FROM foresight_corrections ORDER BY rowid").fetchall()
    copy.execute("DELETE FROM foresight_corrections")
    for row in live["corrections"]:
        copy.execute(f"INSERT INTO foresight_corrections({', '.join(_CORRECTION_COLUMNS)}) VALUES"
                     f"({', '.join('?' * len(_CORRECTION_COLUMNS))})", row)
    if copy.execute("SELECT * FROM foresight_corrections ORDER BY rowid").fetchall() != before:
        out["foresight_corrections"] = len(live["corrections"])
    held_ids = {r[0] for r in copy.execute("SELECT id FROM foresight_versions")}
    live_rows = [r for r in live["versions"] if r[0] in held_ids]
    for row in live_rows:
        mine = copy.execute(f"SELECT {', '.join(_VERSION_COLUMNS)} FROM foresight_versions WHERE id=?",
                            (row[0],)).fetchone()
        if tuple(mine) != tuple(row):
            out["foresight_versions"] += 1
    if out["foresight_versions"]:
        # The live rows replace the copy's (a delete and an insert, oldest first so a parent precedes its children):
        # they are the live file's states, not moves of the copy's own.
        ids = [r[0] for r in live_rows]
        marks = ",".join("?" * len(ids))
        copy.execute(f"DELETE FROM foresight_versions WHERE id IN ({marks})", ids)
        for row in live_rows:
            copy.execute(f"INSERT INTO foresight_versions({', '.join(_VERSION_COLUMNS)}) VALUES"
                         f"({', '.join('?' * len(_VERSION_COLUMNS))})", row)
        copy.execute(f"DELETE FROM foresight_assoc WHERE version IN (SELECT id FROM foresight_versions "
                     f"WHERE state='retired' AND id IN ({marks}))", ids)
    gone = [i for (i,) in copy.execute("SELECT id FROM foresight_decisions") if i not in live["decisions"]]
    copy.executemany("DELETE FROM foresight_decisions WHERE id=?", [(i,) for i in gone])
    out["foresight_decisions_dropped"] = len(gone)
    left = [s for (s,) in copy.execute("SELECT DISTINCT scope FROM foresight_assoc") if s not in live["scopes"]]
    out["foresight_scopes_dropped"] = len(left)
    copy.executemany("DELETE FROM foresight_assoc WHERE scope=?", [(s,) for s in left])
    return {k: v for k, v in out.items() if v}
