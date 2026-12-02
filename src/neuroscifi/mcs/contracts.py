"""The fixed words of MCS (ARCHITECTURE 2, 3; 7.5, 7.6, 12, 15 where a word is first named there).

Every value a table column, a count or a record may hold as text is one of these words; no other module spells one
out. Only what the architecture fixes is here. Words it leaves open (the status a deficiency takes when it closes,
the deficiency's criterion word, the prefixes of ids other than a proposal's, the owner's reject codes) are not
invented: the lane that adds the column fixes them, here, in the same commit.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---- prediction families and where their outcomes come from (section 4, section 3.1 `mcs_predictions`) ----------

FAMILIES = ("reading.next", "change.alarm", "epoch.match", "knowledge.review", "graph.heldout", "resource.breach",
            "retest.still_holds", "hypothesis")
OUTCOME_SOURCES = ("owner", "later_reading", "heldout_data", "host_measurement", "own_pipeline")
PREDICTION_STATUSES = ("open", "settled", "void", "expired")
# The families with no durable home, the only ones that write `mcs_predictions` (section 4: every other family is
# read through an adapter and never copied; `reading.next` is recomputed on read).
STORED_FAMILIES = ("change.alarm", "epoch.match")
# A prediction's id (migration 22, fixed by the lane that added the column): this prefix and 32 random hex characters
# (secrets.token_hex(16)), random for the reason of section 3.2: an id computed from a scope would prove, after a
# forget, that the scope existed.
PREDICTION_ID_PREFIX = "mpr_"
PREDICTION_ID_HEX = 32
# What a stored prediction is about (`target_kind`; `target_ref` holds its id): both stored families are settled by
# the owner's answer to one question (`pending.id`, executive.resolve).
TARGET_KINDS = ("question",)
# The only words the text and JSON columns of a stored prediction may hold (migration 22 holds the database to them, a
# test keeps the two equal; a writer that needs another word adds it here and to the migration's triggers together):
# the predictor that made it (`mechanism`: beliefs.detect_change for change.alarm, beliefs.match_epochs for
# epoch.match, ARCHITECTURE 4), its version (`mechanism_version`), how it is settled (`settlement_rule`: the owner's
# answer to its question; a question that expires or is withdrawn makes it `void`), the keys of its distribution and
# outcome (the probability, the log-likelihood ratio it came from, the settled value), and the words those may hold
# besides numbers and booleans (none).
PREDICTORS = ("beliefs.detect_change", "beliefs.match_epochs")
PREDICTOR_VERSIONS = ("v1",)
SETTLEMENT_RULES = ("owner_answer",)
JSON_KEYS = ("p", "llr", "value")
JSON_WORDS = ()
# Retention of `mcs_predictions` (section 3.3): settled rows 400 days; open rows until due plus 30 days, then
# `expired`; at most 100,000 rows.
PREDICTION_SETTLED_DAYS = 400
PREDICTION_OPEN_GRACE_DAYS = 30
PREDICTION_MAX_ROWS = 100_000

# ---- the families the ledger reads but never stores (section 4; mcs/ledger.py) --------------------------------------

# The families of Wave 1 (section 4, the table's last column): the two stored ones, `reading.next` recomputed on read,
# and the display-only adapters over `web_predictions`. The others (knowledge.review, graph.heldout, resource.breach)
# are Wave 2's.
WAVE1_FAMILIES = ("reading.next", "change.alarm", "epoch.match", "retest.still_holds", "hypothesis")
# Settled by the system's own verification: shown apart, never counted toward competence, a deficiency or a verdict.
OWN_PIPELINE_FAMILIES = ("retest.still_holds", "hypothesis")
# The predictor, its version and its settlement rule of each family read on demand (a record the ledger returns, never
# a column: the database holds only the stored families' words above). `reading.next` is the belief model's reading
# error in force; the adapters name the Web Cortex records they read.
READ_PREDICTORS = (("reading.next", "beliefs.reading_error"), ("retest.still_holds", "webcortex.knowledge"),
                   ("hypothesis", "webcortex.evolution"))
READ_SETTLEMENT_RULES = (("reading.next", "next_reading"), ("retest.still_holds", "own_verification"),
                         ("hypothesis", "own_verification"))
# The strata of a settled record (section 5: kinds, never one scope): `kind` is the scope kind of a reading or an
# alarm (`mechanism` for an alarm on the mechanism), `epoch` for an epoch match, and for the adapters who made the
# forecast (evolution._KIND_SQL: an item's confidence, a derived hypothesis, the owner's own estimate).
STRATUM_KINDS = ("mechanism", "camera", "word", "epoch", "knowledge", "hypothesis", "owner")
# A `reading.next` record whose time (settled_at, or the issued_at it took from the reading before) is a consolidated
# reading's consolidation time, not the reading's own (which consolidation does not keep), says so: strata "time".
CONSOLIDATION_TIME = "consolidation"
# Scoring (section 4, last paragraph): the log score is capped at ln(1/LOG_SCORE_FLOOR); a figure on fewer than
# MIN_OUTCOMES outcomes is "not enough outcomes"; every interval is a 90 % interval.
LOG_SCORE_FLOOR = 0.001
MIN_OUTCOMES = 20
NOT_ENOUGH = "not enough outcomes"
INTERVAL_LEVEL = 0.90

# ---- references: how a forget finds MCS rows (section 3.1 `mcs_refs`, 3.3; mcs/lineage.py) -----------------------

# The MCS records that hold references, and what a reference may name: an epoch by its digest, an owner's question
# by `pending.id`, a reading by its journal position (`seq`, the same for an event and its consolidated reading; an
# event's own id is caller-chosen and may carry a name, so it is never stored). A scope is held by the record's own
# `scope_digest` column, never as a reference.
REF_OWNER_KINDS = ("prediction",)
REF_KINDS = ("epoch", "question", "reading")
DIGEST_HEX = 16                       # lineage.digest: sha256 of (instance id, epoch, channel, root), 16 hex

# ---- the owner's settings, by wave (section 15) ------------------------------------------------------------------

OBSERVE_SETTING = "mcs_observe"        # Wave 1: False (default) or True; emission of change.alarm and epoch.match
PLASTICITY_SETTING = "mcs_plasticity"  # Wave 4: PLASTICITY_MODES; "apply" is refused by the settings until Wave 5
SETTABLE_PLASTICITY_MODES = ("off", "shadow", "propose")   # what `store.set_config` accepts for it now

# ---- the mechanism and its owner settings (sections 12.1, 12.4, 15) ----------------------------------------------

PLASTICITY_CAPABILITY = "mcs.plasticity.reading_error"   # its improvement-ledger capability, level 2
# The mechanism's name in every look file and ledger line (preregistration Correction 40 item 11); the product maps it
# to PLASTICITY_CAPABILITY when it promotes the mechanism. Never stored in an MCS table (`mcs_predictions.mechanism`
# names a predictor: PREDICTORS below).
PLASTICITY_MECHANISM = "M1"
PLASTICITY_MODES = ("off", "shadow", "propose", "apply")  # `mcs_plasticity`, default first
ACTIVE_MODES = ("propose", "apply")                        # with a `retain` row, plasticity.active is true

# ---- scopes ----------------------------------------------------------------------------------------------------------

# A scope (one camera root or one word partner of one epoch) has the kind of its beliefs channel (beliefs._CHANNEL):
# `camera` for a camera root, `word` for a word partner.
SCOPE_KINDS = ("camera", "word")

# ---- deficiencies (section 3.1 `mcs_deficiencies`, 7.5) ------------------------------------------------------------

DEFICIENCY_OPEN = "open"
# Fixed by the lane that added the table (migration 23): a deficiency is open or closed; its criterion is the score
# gap (7.5, the only stored deficiency); it closes because its odds fell (no_longer_holds), its segment ended (a
# confirmed change), the mechanism was reverted, or the owner's mcs_plasticity was set off (12.2's causes of a
# proposal's withdrawal, which rests on it).
DEFICIENCY_STATUSES = (DEFICIENCY_OPEN, "closed")
DEFICIENCY_CRITERIA = ("score_gap",)
DEFICIENCY_ID_PREFIX = "md_"         # then 32 random hex characters, for the reason of 3.2 (an id carries nothing)
DEFICIENCY_ID_HEX = 32

# ---- proposals (section 3.1 `mcs_proposals`, 3.2, 7.6, 12.2) -------------------------------------------------------

PROPOSAL_ID_PREFIX = "mp_"           # then 32 random hex characters (secrets.token_hex(16)); the id carries nothing
PROPOSAL_ID_HEX = 32
PROPOSAL_STATES = ("drafted", "experimenting", "supported", "unsupported", "inconclusive", "approved", "rejected",
                   "expired", "applied", "retained", "rolled_back", "withdrawn",
                   "ended")     # Correction 46: a reading left the epoch before the proposal reached a terminal state
# What the forward test of a proposal can end in (7.6). `harmful` is not produced for a scope.
SUPPORTED, UNSUPPORTED, INCONCLUSIVE = "supported", "unsupported", "inconclusive"
PROPOSAL_OUTCOMES = (SUPPORTED, UNSUPPORTED, INCONCLUSIVE)
# 12.2: a proposal starts `drafted`; these are its non-terminal states (at most one per scope and parameter), the
# others are terminal; and the transitions 12.2 allows (from, to), besides staying where it is.
PROPOSAL_FIRST_STATE = "drafted"
PROPOSAL_OPEN_STATES = ("drafted", "experimenting", "supported", "approved", "applied")
PROPOSAL_TRANSITIONS = (("drafted", "experimenting"), ("experimenting", SUPPORTED), ("experimenting", UNSUPPORTED),
                        ("experimenting", INCONCLUSIVE), ("supported", "approved"), ("supported", "rejected"),
                        ("supported", "expired"), ("approved", "applied"), ("approved", "experimenting"),
                        ("applied", "retained"), ("applied", "rolled_back")) + tuple(
    (state, "withdrawn") for state in PROPOSAL_OPEN_STATES) + tuple(
    (state, "ended") for state in PROPOSAL_OPEN_STATES) + (   # only by lineage, when a reading leaves the epoch
    ("approved", "expired"),)   # migration 25 (Correction 48): approved and not applied within 30 days of its approval
# The states in which a proposal has reached `supported`: one that is ended from one of them keeps outcome
# 'supported', and its to_index is not excluded for the segment (Correction 46, B2 and B4).
PROPOSAL_REACHED_SUPPORTED = (SUPPORTED, "approved", "applied")
# A proposal's `rule_version` is the registered variant of M1 it was named under (Delta.variant; registry.VARIANTS,
# which imports this module, so the names are written out and a test keeps them equal).
PROPOSAL_RULE_VERSIONS = ("V1", "V2", "V3", "V4", "V5", "V6")
# The content_key of 3.2: the digest of (instance, kind, scope digest, parameter, from, to, deficiency), this kind,
# 32 hex (lineage.content_key); deleted with its row.
CONTENT_KEY_KIND = "proposal"
CONTENT_KEY_HEX = 32

# ---- profiles (section 3.1 `mcs_profiles`, 7.11) -------------------------------------------------------------------

PROFILE_STATES = ("applied", "rolled_back", "reset")
# Who wrote a profile revision (migration 24, `mcs_profiles.by`; Correction 48): the owner's command, the sentinel's
# rollback, or the lifecycle (an apply, a reset when the setting is turned off or the mechanism reverted). Revisions
# written before migration 24 read as 'owner', which errs against M1.
PROFILE_BY = ("owner", "sentinel", "lifecycle",
              "integrity")   # migration 25 (Correction 48): a registry-integrity rollback (no cooldown, not a regret)
REVISION_CAUSE_PREFIX = "mcs:profile:r"   # a `belief_revisions` cause is this plus the revision number

# ---- holds (section 3.1 `mcs_holds`) -------------------------------------------------------------------------------

HOLD_TARGETS = ("all", "capability", "scope")
HOLD_BY = ("sentinel", "owner")
HOLD_CLEARED_BY = ("owner",)
HOLD_ID_PREFIX = "mh_"               # then 32 random hex characters
HOLD_ID_HEX = 32
# Why a hold was set (section 11, the Wave 4 checks that hold, and the owner's `nsf mcs pause`).
HOLD_REASONS = ("reversals", "change_rate", "registry_integrity", "owner_pause")

# ---- what the Wave 4 tables are about (sections 6, 12) -------------------------------------------------------------

# The capabilities a Wave 4 row may name (the improvement-ledger capabilities of the registered experiment
# parameters), and each adapted parameter with its capability and the size of its grid (registry.PARAMETERS, which
# imports this module, so they are written out and a test keeps them equal): `value_index`, `from_index` and
# `to_index` lie in [0, grid size).
CAPABILITIES = (PLASTICITY_CAPABILITY,)
ADAPTED_PARAMETERS = (("beliefs.reading_error", PLASTICITY_CAPABILITY, 5, 1),)     # name, capability, grid, default
# Who moved a proposal (12.2), in its history.
ACTORS = ("system", "owner", "sentinel")
# The only keys the JSON columns of the Wave 4 tables may hold, per column, each as JSON_KINDS allows (migration 23
# holds the database to them; a test keeps the two equal). The rule (the main session's ruling R1, Correction 46): no
# stored real number may outlive a reading it was computed from, so these columns hold only what comes from the
# scope's OWN readings, indexes and fixed words. No odds, pooled prior, posterior, leader or preview (each depends on
# other scopes' readings, 7.3 and 7.11): they are computed on read. What stays pool- or epoch-derived is the stated
# residue of ARCHITECTURE 3.3 (the grid index `to_index`, the fact that a deficiency is open, a terminal state word,
# the write counters): the lifecycle closes an open deficiency with no_longer_holds when the current pool no longer
# names it.
DEFICIENCY_MEASURE_KEYS = ("a", "b", "segment_start", "to_index", "variant")       # own counts at naming, candidate
PROPOSAL_BASIS_KEYS = ("a", "b", "segment_start", "forward_score", "last_a", "last_b")    # naming; the forward test
# Keys a non-ended proposal's basis may hold besides those (migration 25). `paused`: 1 when the last pass was not clear
# (7.6: the next stretch is not counted), 0 when it was, a bit as JSON_KINDS says; a basis written without it (before
# migration 25) reads as 0. An `ended` basis holds ENDED_BASIS_KEYS only.
# `due` and `due_f` (migration 26; Correction 48, the critic's ruling Q1): the outcome a forward test reached at the
# pass where F first crossed a bound, one of DUE_OUTCOMES, and F at that pass, while it waits to be written (a hold, or
# the owner's attention full); both or neither, only while `experimenting`, never changed once set, and removed by the
# move that leaves `experimenting` (the written outcome is never the other word: a decided test is never re-decided).
PROPOSAL_BASIS_OPTIONAL_KEYS = ("paused", "due", "due_f")
DUE_OUTCOMES = (SUPPORTED, UNSUPPORTED)
ENDED_BASIS_KEYS = ("segment_start", "readings")   # an `ended` proposal: segment start, a + b at naming (Corr. 46)
PROPOSAL_HISTORY_KEYS = ("state", "at", "by", "reason", "state_version", "outcome")       # one per transition
PROPOSAL_HISTORY_REQUIRED = ("state", "at", "by", "state_version")    # reason and outcome only when there is one
PROFILE_BASIS_KEYS = ("a", "b", "segment_start")                                    # own counts at apply
# What a key's number may be in every MCS JSON column (the Wave 1 keys p, llr, value too), by kind: JSON_KINDS, after
# Delta, gives each key its kind or the fixed words it may hold. No empty object, and no run of more than
# JSON_DIGITS_MAX digits anywhere in a JSON text, so that a number's digits cannot carry text.
JSON_BOUNDS = {"count": (0, 2 ** 53 - 1), "index": (0, 4), "score": (-1e9, 1e9), "time": (0.0, 1e10),
               "probability": (0.0, 1.0), "bit": (0, 1)}
JSON_DIGITS_MAX = 20

# ---- reason codes (7.5, 7.10, 7.12) --------------------------------------------------------------------------------

REASON_NO_LONGER_HOLDS = "no_longer_holds"   # a deficiency closes: the odds fell below 1 (7.5)
REASON_REGRET = "regret"                     # the sentinel rolled a profile back (7.10)
REASON_OPEN_QUESTION = "open_question"       # an apply refused while the epoch has an open question (7.12)
REASONS = (REASON_NO_LONGER_HOLDS, REASON_REGRET, REASON_OPEN_QUESTION)
DEFICIENCY_CLOSE_REASONS = (REASON_NO_LONGER_HOLDS, "segment_ended", "mechanism_reverted", "setting_off",
                            "no_candidate",   # migration 24: no grid value remains whose projection is not excluded
                            "rolled_back",    # migration 25 (Correction 48): the sentinel's regret rollback closed it
                            "applied")        # migration 26 (Q10): its proposal's apply closed it, in that transaction
# The owner's reasons for `nsf mcs reject ID --reason CODE` (migration 24; the documents name none: a minimal list in
# plain words, for their author to confirm): not now; the value proposed is wrong; never change this scope; another.
REJECT_REASONS = ("not_now", "wrong_value", "do_not_change_this", "other")

# ---- counts per fixed word (section 3.1 `mcs_counts`) --------------------------------------------------------------

# The writers' contract (the database refuses anything else, an UPSERT and a REPLACE included): a row missing for a
# (capability, event) is inserted at 0, then raised with UPDATE ... SET n = n + 1. removed_by_forget and
# removed_by_expiry (lineage) rise by one per event, a forget or an expiry, for each capability whose rows it removed or
# ended, whatever the number of scopes or rows (Correction 46); a catch-up of several missed removals counts once.
COUNT_EVENTS = ("drafted", "supported", "unsupported", "approved", "rejected", "applied", "rolled_back", "retained",
                "withdrawn", "removed_by_forget", "removed_by_expiry")


@dataclass(frozen=True)
class Delta:
    """A named candidate (7.5): when a scope's odds against the value in force reach the open odds, the grid index
    `to_index` is the first projection, in the order of 7.5, that is not excluded; `leader` is the grid index whose
    projection it is. `a`, `b` are the scope's counts at naming (ones and zeros of its segment), from which the
    forward test (7.6) counts. `log_odds` is ln of the odds at naming. Indices are grid indices of `parameter`.
    `variant` is the registered variant of M1 (registry.VARIANTS) the candidate was named under."""
    parameter: str
    from_index: int
    to_index: int
    leader: int
    log_odds: float
    a: int
    b: int
    variant: str


JSON_KINDS = {"a": "count", "b": "count", "segment_start": "count", "readings": "count", "last_a": "count",
              "last_b": "count", "state_version": "count", "to_index": "index", "forward_score": "score", "at": "time",
              "variant": PROPOSAL_RULE_VERSIONS, "state": PROPOSAL_STATES, "by": ACTORS,
              "reason": REASONS + DEFICIENCY_CLOSE_REASONS[1:4] + REJECT_REASONS, "outcome": PROPOSAL_OUTCOMES,
              "p": "probability", "llr": "score", "value": "bit", "paused": "bit", "due": DUE_OUTCOMES,
              "due_f": "score"}
W4_JSON_KEYS = tuple(dict.fromkeys(DEFICIENCY_MEASURE_KEYS + PROPOSAL_BASIS_KEYS + PROPOSAL_BASIS_OPTIONAL_KEYS
                                   + ENDED_BASIS_KEYS + PROPOSAL_HISTORY_KEYS + PROFILE_BASIS_KEYS))
