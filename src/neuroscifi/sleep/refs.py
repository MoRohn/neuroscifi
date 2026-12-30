"""References to other records inside sleep's JSON (sleep_cycles.spent and .report, sleep_steps.result, and the
agenda and snapshot records of the next package).

A forget reaches these columns only through governance.purge_sleep, which finds a reference by its shape: "<kind>:"
with a kind of schema.SLEEP_REF_TABLES and an id of the shape schema.SLEEP_REF_ID gives for it, or an agenda id
("sla_" and 32 hex). A bare id has no shape a scrub can recognise and would outlive a forget; a reference inside a
longer string or used as a key would take the string or the member with it. So the writers keep to one form: a
reference is a WHOLE string, keys are fixed words, and no id stands bare. Every writer of those columns passes its
value through checked(value, strict=True) first (cycle._dumps): in the strict mode every key is a registered key word
(KEYS) and every string value a registered value word (VALUES), a whole reference, or one of the registered SHAPES
(an allowlist, S1-R security review M2: a slug of the owner's words is free text however it is shaped), so no free
text (a subject, the owner's words) ever reaches those columns (16.15); a number under an id-like key is a bare id. In
every mode a string holding a task's or a claim's id anywhere, other than as one whole reference, is refused.

  ref(kind, id) -> str    the reference "<kind>:<id>"; ValueError("ref_bad_kind" | "ref_bad_id")
  is_ref(text) -> bool    whether `text` is one whole valid reference, or an agenda id
  checked(value, *, strict=False) -> value
                          the value itself when it is safe to store; ValueError with one of WORDS otherwise
  allowed(text, *, key=False) -> bool, word(text, default="other") -> str
                          the strict allowlist, and a word of another module's vocabulary mapped onto it
  held(db, value) -> value, is_held(db, text) -> bool
                          `value` without the references to records no longer held (inside the storing transaction)

The id shapes of the seven kinds are the schema's (schema.SLEEP_REF_ID, no second copy here): knowledge, hypothesis,
prediction, feedback (schema.SLEEP_INTEGER_KINDS): a positive integer in decimal with no leading zero, at most 19
digits; claim: 24 lowercase hex (claims._claim_id); task: a uuid4 in lowercase (orchestrator.submit); opportunity:
"go_" and 32 hex (growth.store.new_id).
"""

from __future__ import annotations

import math
import re

from ..instance.schema import (
    GROWTH_STATES,
    GROWTH_STEP_KINDS,
    SLEEP_INTEGER_KINDS,
    SLEEP_REF_ID,
    SLEEP_REF_TABLES,
)

KINDS = tuple(SLEEP_REF_TABLES)
AGENDA_ID = re.compile(r"sla_[0-9a-f]{32}")
MAX_DEPTH = 16
WORDS = (
    "ref_bad_kind",  # ref(): a kind that is not one of KINDS
    "ref_bad_id",  # ref(): an id that does not have its kind's shape
    "embedded_ref",  # a string holds "<kind>:" but is not one whole valid reference
    "ref_key",  # an object key holds "<kind>:" or is a reference or an agenda id: keys are fixed words
    "bad_key",  # an object key that is not a string
    "bare_id",  # a string that is the bare id of a task or a claim (their shapes): write it as a reference
    "foreign_ref",  # a string naming an imagined record ("imagined:") or an artifact ("artifact-")
    "too_deep",  # nesting deeper than MAX_DEPTH
    "bad_number",  # a float that is not finite
    "bad_type",  # not a dict, list, str, int, float, bool or None
    "free_text",  # strict: a string (key or value) that is neither a fixed word (WORD) nor a whole reference
)
WORD = re.compile(r"[a-z0-9_.:-]{1,64}")

# ---- the strict allowlist (S1-R security review M2) -------------------------------------------------------------------
# In the strict mode a string is accepted only when it is one of these registered words, a whole reference (is_ref),
# or one of the registered value SHAPES; a shape alone ("my-subject-words") is free text. A record id is never a bare
# number: ids are whole references, and numbers stand only under registered count keys (BARE_ID_KEYS refuse one).
# The words other modules own (task states, research modes, source kinds, reflection lines, MCS families and checks,
# proposal states) are listed here by hand; tests/sleep/test_sleep_refs.py checks each list against its owner.
TASK_STATES = (
    "queued",
    "discovering",
    "reading",
    "evaluating",
    "synthesizing",
    "acting",
    "completed",
    "partial",
    "failed",
    "cancelled",
)
MODES = (
    "quick_lookup",
    "deep_research",
    "continuous",
    "comparative",
    "scientific",
    "technical",
    "change_detection",
    "fact_verification",
    "gap_resolution",
)
SOURCE_KINDS = ("page", "pdf", "api", "feed", "text", "json")
HYPOTHESIS_STATES = ("open", "supported", "refuted", "revised", "abandoned")
REFLECTION_SECTIONS = ("learned", "failed", "assumptions", "missing", "strategies")
REFLECTION_LINES = (
    "verified",
    "superseded",
    "prediction_failed",
    "sentences_refused",
    "changed_nothing",
    "recheck_marked",
    "open_questions",
    "unsettled_past_due",
    "mode",
    "mode_underperformed",
) + tuple(f"hypothesis_{s}" for s in HYPOTHESIS_STATES)
MCS_FAMILIES = (
    "reading.next",
    "change.alarm",
    "epoch.match",
    "retest.still_holds",
    "hypothesis",
)
MCS_EXTERNAL = MCS_FAMILIES[:3]  # the families with a calibration (competence.EXTERNAL_FAMILIES, copied)
SENTINEL_CHECKS = ("regret", "reversals", "change_rate", "registry_integrity")
PLASTICITY_MODES = ("off", "shadow", "propose")
PROPOSAL_STATES = (
    "drafted",
    "experimenting",
    "supported",
    "unsupported",
    "inconclusive",
    "approved",
    "rejected",
    "expired",
    "applied",
    "retained",
    "rolled_back",
    "withdrawn",
    "ended",
)
NOT_KEPT = ("consolidation_off", "limit_reached")
VERDICTS = ("supported", "unsupported", "harmful", "inconclusive", "void", "not_run")
POLICY_WORDS = (
    "recheck_order",
    "breadth_floor",
    "stop_rule",
    "agenda_continuity",
    "strategy",
    "parameter",
    "procedure",
    "workflow",
    "model_weights",
    "prompt_configuration",
    "retrieval_policy",
)
ORIGIN_CLASSES = ("curiosity", "refresh", "monitor", "asked")
AGENDA_KINDS = ("question", "recheck", "hypothesis")
AGENDA_STATES = (
    "intent",
    "submitted",
    "kept_provisional",
    "disputed",
    "unresolved",
    "deferred",
    "dropped",
)
CYCLE_STATES = (
    "running",
    "paused",
    "yielding",
    "closing",
    "completed",
    "cancelled",
    "missed",
)
CLOSE_REASONS = (
    "work_done",
    "window_end",
    "duration_cap",
    "budget_spent",
    "wake",
    "step_failed",
    "pause_ended",
    "interrupted",
    "cancelled",
    "missed",
    "clock_moved",
)
REFUSALS = (
    "sleep_off",
    "no_window",
    "window_over",
    "quiet",
    "owner_task",
    "owner_task_recent",
    "voice_session",
    "model_call",
    "audio",
    "pressure",
    "writes_paused",
    "budget_spent",
    "admit_error",
)
PHASE_WORDS = (
    "reflect",
    "consolidate",
    "discover",
    "synthesise",
    "improve",
    "validate",
    "close",
)
# sleep's own words: why a step was skipped, and the lines of its report
SKIPS = (
    "no_worker",
    "unavailable",
    "web_off",
    "growth_bound",
    "autonomy_off",
    "allowance_spent",
    "nothing_admitted",
    "cycle_budget_spent",
    "cap_reached",
    "recheck_off",
    "recheck_share",
    "forgotten",
    "already_queued",
    "refused_at_submit",
    "held_for_reaching",
    "gate_closed",
    "not_observed",
    "not_recorded",
    "not_measured",
)
LINES = (
    "gate",
    "submitted",
    "rechecked",
    "harvested",
    "swept",
    "duplicates",
    "contradictions",
    "growth",
    "competence",
    "calibration",
    "system_settled",
    "tasks",
    "failures",
    "refusals",
    "verified_items",
    "model_calls",
    "deficiency",
    "follow_ups",
    "guarded",
    "known",
    "not_run",
    "predictions",
    "sentinel",
    "m1",
    "policies",
    "no_candidate_supported",
    "candidate_supported",
    "own_output",
    "retention",
    "knowledge_stale",
    "knowledge_disputed",
    "sources",
    "snapshot",
    "outcome",
)
# other value words of the lines and results: the gate's, the growth's, the snapshot write's, the marks' family
LINE_VALUES = (
    "open",
    "within_bound",
    "over_bound",
    "written",
    "refreshed",
    "unreadable",
    "submit",
)
KNOWLEDGE_STATES = (
    "provisional",
    "accepted",
    "stale",
    "archived",
    "rejected",
    "superseded",
)
# keys of step results, spent, budget, the report and the snapshot record (the lifecycle's included)
KEYS_OWN = (
    # the lifecycle (cycle.py): budget, spent, the report's own keys, the built-in closing steps
    "minutes",
    "tasks",
    "requests",
    "bytes",
    "model_calls",
    "money",
    "duration_minutes",
    "seconds",
    "seen",
    "taken_over_at",
    "cancelled_by",
    "closing",
    "usage_unreadable",
    "tasks_cancelled",
    "yielding",
    "waiting",
    "opened_by",
    "deferred",
    "spent",
    # generic keys of a step's result and of a report line
    "n",
    "made",
    "marked",
    "lines",
    "phase",
    "line",
    "refs",
    "word",
    "counts",
    "skipped",
    "stop",
    "period",
    "from",
    "to",
    "since",
    "until",
    "other",  # a count key for a word another module owns that this version does not know (refs.word)
    # phases
    "records",
    "kind",
    "ref",
    "digest",
    "parent",
    "item",
    "task",
    "items",
    "outcome",
    "classes",
    "harvested",
    "outcomes",
    "unfinished",
    "admitted",
    "refused",
    "adopted",  # dialogue.consolidate: habits adopted and retired (dialogue/learn.py)
    "waited",  # dialogue.consolidate: habits left waiting for support or room (Day 1 package 8, instance/learning_gate.py)
    "retired",
    "mode",
    "file_bytes",
    "rows",
    "growth",
    "bound",
    "exceeded",
    "previous",
    "expired",
    "epochs",
    "streams_expired",
    "consolidated",
    "not_consolidated",
    "imagined_expired",
    "checkpoints_stale",
    "warnings",
    "transcript_lines_repaired",
    "mcs_removed",
    "mcs_retained",
    "claim_links",
    "claims",
    "open_hypotheses",
    "contested_knowledge",
    "hypotheses",
    "families",
    "strata",
    "measured",
    "not_enough",
    "settled_by_the_system_itself",
    "observing",
    "calls",
    "avg_latency_ms",
    "failed",
    "items_per_task",
    "max_per_task",
    "findings",
    "promoted",
    "reverted",
    "active",
    "adapts",
    "why_key",
    "holds",
    "deficiencies",
    "proposals",
    "waiting_for_you",
    "in_force",
    "policies",
    "policy",
    "category",
    "verdict",
    "supported",
    "model_weights",
    "fingerprints",
    "compared",
    "stale",
    "disputed",
    "state",
    "close_reason",
    "cycle",
    "wake",
    "version",
    "steps",
    "phases",
    "day",
    "record",
    "self_description",
    "competence",
    "agenda",
    "mcs_observe",
    "linked",
    "evidence",
    "done",
    "knows.knowledge",
    "knows.memory",
    "provenance.counts",
    "doing.tasks",
    "trigger",
    "opened_at",
    "closed_at",
    "window_start",
    "window_end",
    # the numbers self_description.build returns that a snapshot copies (webcortex.state.counts, store.inventory's
    # memory, the provenance counts, the running and queued tasks)
    "open_tasks",
    "sources",
    "knowledge",
    "accepted_knowledge",
    "provisional_knowledge",
    "entities",
    "monitors",
    "predictions_open",
    "feedback",
    "promoted_evidence",
    "consolidated_readings",
    "tombstones",
    "belief_revisions",
    "open_questions",
    "datasets",
    "graph_revisions",
    "active_graphs",
    "checkpoints",
    "observed_readings",
    "simulated_environment_readings",
    "web_sources",
    "web_claims",
    "web_knowledge",
    "prediction",
    "predictions",
    "imagined",
    "simulation",
    "speculation",
    "inference",
    "running",
    "queued",
    "proposals_waiting",
    "web_tasks",
    "web_events",
    "sleep_agenda",
    "size",
    "submissions",
    "observing",
    "settled",
    "family",
    # growth's steps in Sleep (schema 42)
    "opportunities",
    "handoffs",
    "rest_periods",
    "acquired",
    "reviewed",
    "quarantined",
    "methods",
)
KEYS = frozenset(
    KEYS_OWN
    + TASK_STATES
    + MODES
    + SOURCE_KINDS
    + HYPOTHESIS_STATES
    + REFLECTION_SECTIONS
    + REFLECTION_LINES
    + MCS_FAMILIES
    + SENTINEL_CHECKS
    + PROPOSAL_STATES
    + ORIGIN_CLASSES
    + AGENDA_STATES
    + PHASE_WORDS
    + SKIPS
    + LINES
    + VERDICTS
    + KNOWLEDGE_STATES
)
VALUES = frozenset(
    TASK_STATES
    + MODES
    + SOURCE_KINDS
    + HYPOTHESIS_STATES
    + REFLECTION_SECTIONS
    + REFLECTION_LINES
    + MCS_FAMILIES
    + SENTINEL_CHECKS
    + PLASTICITY_MODES
    + PROPOSAL_STATES
    + NOT_KEPT
    + VERDICTS
    + POLICY_WORDS
    + ORIGIN_CLASSES
    + AGENDA_KINDS
    + AGENDA_STATES
    + CYCLE_STATES
    + CLOSE_REASONS
    + REFUSALS
    + PHASE_WORDS
    + SKIPS
    + LINES
    + LINE_VALUES
    + KNOWLEDGE_STATES
    + GROWTH_STEP_KINDS
    + GROWTH_STATES
    + ("schedule", "manual", "light", "standard", "deep", "none", "other")
)
# The keys a report line's `counts` may hold (report.line folds any other into `other`), each with plain words in
# cli.COUNT_WORDS: governance.sweep's counts, the measurement core's families and checks, task and agenda states, the
# source classes, proposal states and verdicts, and phases' own numbers
SWEEP_KEYS = (
    "expired",
    "epochs",
    "checkpoints_stale",
    "streams_expired",
    "consolidated",
    "not_consolidated",
    "imagined_expired",
    "transcript_lines_repaired",
)
COUNT_KEYS = tuple(
    dict.fromkeys(
        MCS_FAMILIES
        + ("measured", "not_enough", "compared")
        + TASK_STATES
        + ("tasks", "items_per_task", "calls", "avg_latency_ms")
        + SWEEP_KEYS
        + ("claim_links", "open_hypotheses", "contested_knowledge", "file_bytes", "rows", "growth")
        + AGENDA_STATES
        + SOURCE_KINDS
        + SENTINEL_CHECKS
        + ("promoted", "reverted", "active", "deficiencies")
        + PROPOSAL_STATES
        + VERDICTS
        + ("other",)
    )
)
# The words a report line's `word` may hold, each with plain words in one of cli's tables
LINE_WORD_VALUES = tuple(
    dict.fromkeys(
        SKIPS
        + LINE_VALUES
        + AGENDA_STATES
        + TASK_STATES
        + MODES
        + REFLECTION_LINES
        + MCS_FAMILIES
        + PLASTICITY_MODES
        + CLOSE_REASONS
        + ("none", "other")
    )
)
# value shapes accepted besides the words: a cycle id, a 16-hex subject digest, a local date (a snapshot's day), and
# who asked (request_by: "owner:<one lowercase word>", or the setting read off)
SHAPES = (
    re.compile(r"slc_[0-9a-f]{32}"),
    re.compile(r"[0-9a-f]{16}"),
    re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"),
    re.compile(r"owner:[a-z]{1,16}"),
    re.compile(r"sleep:setting_off"),
)
BARE_ID_KEYS = re.compile(
    r"(?:.*_)?ids?"
)  # a number under such a key would be a bare record id
_SHAPES = {kind: re.compile(SLEEP_REF_ID[kind]) for kind in KINDS}
_UUID, _CLAIM = _SHAPES["task"], _SHAPES["claim"]
_MARKS = tuple(f"{kind}:" for kind in KINDS)


def ref(kind, id) -> str:
    """The reference to record `id` of `kind` (an int id is written in digits)."""
    if kind not in _SHAPES:
        raise ValueError("ref_bad_kind")
    text = str(id) if isinstance(id, int) and not isinstance(id, bool) else id
    if not isinstance(text, str) or not _SHAPES[kind].fullmatch(text):
        raise ValueError("ref_bad_id")
    if kind in SLEEP_INTEGER_KINDS and int(text) > 2**63 - 1:
        raise ValueError("ref_bad_id")
    return f"{kind}:{text}"


def is_ref(text) -> bool:
    """Whether `text` is one whole valid reference (ref's form) or an agenda id."""
    if not isinstance(text, str):
        return False
    if AGENDA_ID.fullmatch(text):
        return True
    kind, sep, rid = text.partition(":")
    if not sep or kind not in _SHAPES:
        return False
    try:
        return ref(kind, rid) == text
    except ValueError:
        return False


_UUID_ANY = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I
)
_HEX24_ANY = re.compile(r"[0-9a-f]{24}", re.I)
_CYCLE_ID = re.compile(r"slc_[0-9a-f]{32}")


def _string(text: str) -> None:
    if "imagined:" in text or "artifact-" in text:
        raise ValueError("foreign_ref")
    whole = is_ref(text)
    if any(mark in text for mark in _MARKS) and not whole:
        raise ValueError("embedded_ref")
    # a task's or a claim's id anywhere in a string that is not one whole reference (S1-R code review N3): the
    # scrub could not find it ("tasks:<uuid>", "x-<uuid>", "claims:<24 hex>"); a cycle id is no record's id
    if (
        not whole
        and not _CYCLE_ID.fullmatch(text)
        and (_UUID_ANY.search(text) or _HEX24_ANY.search(text))
    ):
        raise ValueError("bare_id")


def held(db, value):
    """`value` with every reference to a record no longer held left out (a list loses the element, an object the
    member), so what a forget removed between a read and the write that stores it is not stored (S1-R code review
    N4). Call it INSIDE the write transaction that stores the value. Agenda ids are looked up in sleep_agenda."""
    if isinstance(value, list):
        return [
            held(db, v)
            for v in value
            if not (isinstance(v, str) and is_ref(v) and not is_held(db, v))
        ]
    if isinstance(value, dict):
        return {
            k: held(db, v)
            for k, v in value.items()
            if not (isinstance(v, str) and is_ref(v) and not is_held(db, v))
        }
    return value


def is_held(db, text) -> bool:
    """Whether the record a whole reference (or an agenda id) names is held now."""
    if AGENDA_ID.fullmatch(text):
        return (
            db.execute("SELECT 1 FROM sleep_agenda WHERE id=?", (text,)).fetchone()
            is not None
        )
    kind, _, rid = text.partition(":")
    # the table comes from the schema's fixed map of reference kinds, never from the value
    key = int(rid) if kind in SLEEP_INTEGER_KINDS else rid
    return db.execute(f"SELECT 1 FROM {SLEEP_REF_TABLES[kind]} WHERE id=?", (key,)).fetchone() is not None


def checked(value, *, strict: bool = False):
    """`value` unchanged when every part of it is safe to store in a sleep JSON column, else ValueError (WORDS).
    `strict`: every string is also a fixed word (WORD) or a whole reference (free_text otherwise); numbers, booleans
    and null as without it."""
    _walk(value, 0, strict)
    return value


def allowed(text, *, key=False) -> bool:
    """Whether the strict mode accepts `text` as a key (a registered key word) or as a value (a registered value word,
    a whole reference or an agenda id, or one of SHAPES)."""
    if not isinstance(text, str):
        return False
    if key:
        return text in KEYS
    return (
        text in VALUES or is_ref(text) or any(shape.fullmatch(text) for shape in SHAPES)
    )


def word(text, default="other") -> str:
    """`text` when the strict mode accepts it as a value word, else `default` (for words another module owns)."""
    return text if isinstance(text, str) and text in VALUES else default


def _word(text: str, strict: bool, key: bool = False) -> None:
    if strict and not allowed(text, key=key):
        raise ValueError("free_text")


def _numbers(value) -> bool:
    if isinstance(value, list):
        return any(_numbers(v) for v in value)
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _walk(value, depth: int, strict: bool) -> None:
    if depth > MAX_DEPTH:
        raise ValueError("too_deep")
    if value is None or isinstance(value, (bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("bad_number")
        return
    if isinstance(value, str):
        _string(value)
        _word(value, strict)
        return
    if isinstance(value, list):
        if (
            strict
            and value
            and all(_numbers(item) and not isinstance(item, list) for item in value)
        ):
            raise ValueError(
                "bare_id"
            )  # a list of numbers is a list of record ids: a count is one number
        for item in value:
            _walk(item, depth + 1, strict)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("bad_key")
            if is_ref(key) or any(mark in key for mark in _MARKS):
                raise ValueError("ref_key")
            if "imagined:" in key or "artifact-" in key:
                raise ValueError("foreign_ref")
            if strict and BARE_ID_KEYS.fullmatch(key) and _numbers(item):
                raise ValueError("bare_id")
            _walk(
                item, depth + 1, strict
            )  # the value first: a reference inside it is named as such
            _word(key, strict, key=True)
        return
    raise ValueError("bad_type")
