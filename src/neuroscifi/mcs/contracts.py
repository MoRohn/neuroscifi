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

# ---- the mechanism and its owner settings (sections 12.1, 12.4, 15) ----------------------------------------------

PLASTICITY_CAPABILITY = "mcs.plasticity.reading_error"   # its improvement-ledger capability, level 2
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
