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

# ---- proposals (section 3.1 `mcs_proposals`, 3.2, 7.6, 12.2) -------------------------------------------------------

PROPOSAL_ID_PREFIX = "mp_"           # then 32 random hex characters (secrets.token_hex(16)); the id carries nothing
PROPOSAL_ID_HEX = 32
PROPOSAL_STATES = ("drafted", "experimenting", "supported", "unsupported", "inconclusive", "approved", "rejected",
                   "expired", "applied", "retained", "rolled_back", "withdrawn")
# What the forward test of a proposal can end in (7.6). `harmful` is not produced for a scope.
SUPPORTED, UNSUPPORTED, INCONCLUSIVE = "supported", "unsupported", "inconclusive"
PROPOSAL_OUTCOMES = (SUPPORTED, UNSUPPORTED, INCONCLUSIVE)

# ---- profiles (section 3.1 `mcs_profiles`, 7.11) -------------------------------------------------------------------

PROFILE_STATES = ("applied", "rolled_back", "reset")
REVISION_CAUSE_PREFIX = "mcs:profile:r"   # a `belief_revisions` cause is this plus the revision number

# ---- holds (section 3.1 `mcs_holds`) -------------------------------------------------------------------------------

HOLD_TARGETS = ("all", "capability", "scope")
HOLD_BY = ("sentinel", "owner")
HOLD_CLEARED_BY = ("owner",)

# ---- reason codes (7.5, 7.10, 7.12) --------------------------------------------------------------------------------

REASON_NO_LONGER_HOLDS = "no_longer_holds"   # a deficiency closes: the odds fell below 1 (7.5)
REASON_REGRET = "regret"                     # the sentinel rolled a profile back (7.10)
REASON_OPEN_QUESTION = "open_question"       # an apply refused while the epoch has an open question (7.12)
REASONS = (REASON_NO_LONGER_HOLDS, REASON_REGRET, REASON_OPEN_QUESTION)

# ---- counts per fixed word (section 3.1 `mcs_counts`) --------------------------------------------------------------

COUNT_EVENTS = ("drafted", "supported", "unsupported", "approved", "rejected", "applied", "rolled_back", "retained",
                "withdrawn", "removed_by_forget")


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
