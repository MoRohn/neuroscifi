"""The feature vector of a decision about a suspected or possible change (spec RECURSIVE section 4), pure arithmetic.

A decision that `learned-v1` may take (learning/rule.py) is described by FEATURES, a fixed list of fourteen numbers in
a fixed order, each bounded to a documented range, built only from what the executive's assessment already holds
(beliefs._assess, information.assessed_gains) and from counts its caller hands in. No name, no text and no id enters
the vector: a camera, a partner or an epoch is never one of its values. The scope's kind takes three entries (one of
them 1, the others 0), so the list has 14 entries and the policy over the four actions 4 x 14 + 4 = 60 numbers (the
specification's "12" and "52" counted the kind as one entry; the list is what binds).

FEATURES is pinned by its digest (DIGEST, checked by tests/learning): a policy's numbers mean something only against
this list, so a candidate records the digest it was trained for, and adding, removing, reordering or rescaling a
feature is a new rule version, never an edit of this one.

The scales are beliefs' own thresholds, copied here as numbers so that this module imports nothing that reaches a
database, a clock, randomness or the file system (a test holds each equal to beliefs' value): GAIN_SCALE is the
change test's threshold ln 19, MARGIN_SCALE its ambiguity margin of one nat, IDENTIFIABLE beliefs' identifiable margin
of 0.37 around one half. Logarithmic counts are scaled by the logarithm of their cap and cut at 1.

The entries, in order (name: what it measures; range):
  gain_share          the best change hypothesis's penalised gain divided by ln 19 (1 is the threshold); -1 when
                      the change test tried no hypothesis; [-1, 3]
  margin              its lead over the runner-up hypothesis, in ambiguity margins; 4 when it has no runner-up, 0
                      when there is no hypothesis; [0, 4]
  mechanism_distance  how far the mechanism is from identifiable: (0.37 - |p - 0.5|) / 0.37, 0 once it is; [0, 1]
  reference_bits      the bits one more reference root's next readings would bring (information.py); [0, 1]
  question_bits       the score of the most informative question to a partner (information.py); [0, 1]
  budget_left         the share of the ask budget left in its window; [0, 1]
  reference_root      1 when the epoch holds a reference root; {0, 1}
  kind_camera, kind_word, kind_mechanism
                      the kind of the scope the decision is about, one-hot; {0, 1}
  readings_since      readings of that scope since its last settled outcome, log(1 + n) / log(1 + 4096); [0, 1]
  change_rate         changes of that kind of scope the owner confirmed, per 100 learning readings of this
                      individual, log(1 + r) / log(1 + 100); [0, 1]
  confident_errors    the share of confident wrong outcomes (probability held at least 0.8) among the stratum's
                      recent settled outcomes; 0 with none; [0, 1]
  continues_setup     1 when the epoch continues an earlier setup (an epoch link); {0, 1}
"""

from __future__ import annotations

import hashlib
import json
import math

GAIN_SCALE = math.log(19)           # beliefs.CHANGE_THRESHOLD
MARGIN_SCALE = 1.0                  # beliefs.AMBIGUITY_MARGIN
IDENTIFIABLE = 0.37                 # beliefs.IDENTIFIABLE_MARGIN
CONFIDENT = 0.8                     # the probability from which a wrong outcome is a confident one (spec 16.1)
READINGS_CAP = 4096
RATE_CAP = 100.0
KINDS = ("camera", "word", "mechanism")

# (name, plain words, lowest, highest), in the vector's order
FEATURES = (
    ("gain_share", "the change test's best gain against its threshold", -1.0, 3.0),
    ("margin", "the lead of the best change over the next one", 0.0, 4.0),
    ("mechanism_distance", "how far the mechanism is from identifiable", 0.0, 1.0),
    ("reference_bits", "what a reference reading would tell", 0.0, 1.0),
    ("question_bits", "what the best question to a partner would tell", 0.0, 1.0),
    ("budget_left", "the share of the ask budget left", 0.0, 1.0),
    ("reference_root", "a reference root in this epoch", 0.0, 1.0),
    ("kind_camera", "the scope is a camera", 0.0, 1.0),
    ("kind_word", "the scope is a partner's words", 0.0, 1.0),
    ("kind_mechanism", "the scope is the mechanism", 0.0, 1.0),
    ("readings_since", "readings of the scope since its last settled outcome", 0.0, 1.0),
    ("change_rate", "how often you confirmed a change of this kind of scope", 0.0, 1.0),
    ("confident_errors", "the recent share of confident wrong outcomes here", 0.0, 1.0),
    ("continues_setup", "this epoch continues an earlier setup", 0.0, 1.0),
)
NAMES = tuple(f[0] for f in FEATURES)
WORDS = {f[0]: f[1] for f in FEATURES}
SIZE = len(FEATURES)
DIGEST = hashlib.sha256(json.dumps(FEATURES, separators=(",", ":")).encode("ascii")).hexdigest()


def _bounded(value: float, low: float, high: float) -> float:
    return float(min(high, max(low, value)))


def _log_share(count: float, cap: float) -> float:
    return _bounded(math.log1p(max(0.0, count)) / math.log1p(cap), 0.0, 1.0)


def vector(*, change: dict, mechanism_p: float, gains: list | None, asks_used: int, ask_budget: int,
           reference_root: bool, scope_kind: str, readings_since: int, confirmed_changes: int, learning_readings: int,
           confident_errors: int, settled: int, continues_setup: bool) -> tuple:
    """The 14 numbers of FEATURES for one decision. `change` is beliefs' change test result (its llr, alternatives and
    the number of hypotheses tried); `mechanism_p` the mechanism's P(inverted); `gains` information.assessed_gains's
    rows (None when the epoch has no learning reading); the rest are counts the caller read. Raises ValueError for a
    kind that is not one of KINDS."""
    if scope_kind not in KINDS:
        raise ValueError(f"a scope's kind is one of {', '.join(KINDS)}")
    if change.get("tried"):
        llr = float(change["llr"])
        gain_share = _bounded(llr / GAIN_SCALE, -1.0, 3.0)
        rest = change.get("alternatives") or ()
        margin = _bounded((llr - float(rest[0]["llr"])) / MARGIN_SCALE, 0.0, 4.0) if rest else 4.0
    else:
        gain_share, margin = -1.0, 0.0
    distance = _bounded((IDENTIFIABLE - abs(float(mechanism_p) - 0.5)) / IDENTIFIABLE, 0.0, 1.0)
    rows = gains or ()
    reference = max((float(r["eig_bits"]) for r in rows if r["decision"] == "test_reference"), default=0.0)
    question = max((float(r["score"]) for r in rows if r["decision"] == "ask"), default=0.0)
    left = _bounded((ask_budget - asks_used) / ask_budget, 0.0, 1.0) if ask_budget > 0 else 0.0
    rate = 100.0 * confirmed_changes / learning_readings if learning_readings > 0 else 0.0
    out = (gain_share, margin, distance, _bounded(reference, 0.0, 1.0), _bounded(question, 0.0, 1.0), left,
           1.0 if reference_root else 0.0, *(1.0 if scope_kind == k else 0.0 for k in KINDS),
           _log_share(readings_since, READINGS_CAP), _log_share(rate, RATE_CAP),
           _bounded(confident_errors / settled, 0.0, 1.0) if settled > 0 else 0.0, 1.0 if continues_setup else 0.0)
    return tuple(float(v) for v in out)


__all__ = ["CONFIDENT", "DIGEST", "FEATURES", "KINDS", "NAMES", "SIZE", "WORDS", "vector"]
