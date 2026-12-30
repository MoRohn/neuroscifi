"""The verdict rules of the continual-learning studies, as registered in docs/continual/PREREGISTRATION.md.

Pure functions of the records they are given: no file, clock, database or product module, and the same answer for the
same seed. The numbers named in REGISTERED are the registration's; a test holds the two together. Rates, differences
and margins are fractions of the assigned needs (0.10 is ten percentage points).
"""
from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

# --- the registered numbers (docs/continual/PREREGISTRATION.md, section 13) -----------------------------------------
MIN_CLUSTERS = 12           # independent streams, families, days or profiles below which nothing is claimed
RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261228
MARGIN_C_B = 0.10
MARGIN_C_D = 0.05
LOOK_ALPHA = (0.005, 0.045)     # two-sided, per look, for the two primary comparisons together
MIN_REVISED_STREAMS = 6     # streams of C with two successive adopted revisions
MIN_FIXES = 6
MIN_SOUND = 6
MIN_DEFECTIVE = 6
NOISE_Z = 1.96
MAX_COST_RATIO = 1.10
MAX_GIVEN_UP = 0.05         # share of the incumbent's right actions a policy may give up by deferring
REGISTERED = ("MIN_CLUSTERS", "RESAMPLES", "BOOTSTRAP_SEED", "MARGIN_C_B", "MARGIN_C_D", "LOOK_ALPHA",
              "MIN_REVISED_STREAMS", "MIN_FIXES", "MIN_SOUND", "MIN_DEFECTIVE", "NOISE_Z", "MAX_COST_RATIO",
              "MAX_GIVEN_UP")

# Addendum 1 (section 15): the confirmatory comparisons for which the sealed sets hold too few different needs.
SECTIONS = ("10.1", "10.2", "10.3", "10.4", "10.5", "10.6", "10.7", "11")
TOO_FEW_NEEDS = ("10.1", "10.3", "10.4", "10.5", "11")
LACK = "too few different needs"

# --- evidence and verdicts ------------------------------------------------------------------------------------------
LABELS = ("stand-in", "simulated", "live")      # weakest first
SCOPES = {"stand-in": "stand-in", "simulated": "simulated", "live": "live", "real-model": "live"}  # label required
SCRIPTED_MODELS = ("", "scripted", "stand-in")
# A criterion's status and the word it gives when no earlier one applies: an observed failure comes first.
PRECEDENCE = (("failed", "failure"), ("missing", "incomplete"), ("insufficient", "inconclusive"))
STATUSES = ("met", *(status for status, _ in PRECEDENCE))


class EvidenceRefused(ValueError):
    """The rows cannot carry the verdict asked of them. The message is a fixed reason word."""


@dataclass(frozen=True)
class Evidence:
    """Where a row comes from: its label and the model that made the choices."""
    label: str
    model: str

    def __post_init__(self):
        if self.label not in LABELS:
            raise ValueError(f"unknown label: {self.label}")
        if self.label == "live" and self.model in SCRIPTED_MODELS:
            raise EvidenceRefused("live_label_without_a_model")


@dataclass(frozen=True)
class Criterion:
    name: str
    status: str                         # met | failed | missing | insufficient
    evidence: frozenset[Evidence]       # empty only for `missing`

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"unknown status: {self.status}")
        if self.status != "missing" and not self.evidence:
            raise ValueError(f"{self.name}: an observed criterion names its evidence")


@dataclass(frozen=True)
class Verdict:
    word: str                           # pass | failure | incomplete | inconclusive
    scope: str
    reasons: tuple[str, ...]            # the criteria that gave the word; none for a pass


def decide(criteria: Iterable[Criterion], *, scope: str) -> Verdict:
    """The one way to a verdict; a comparison of section 10 or 11 comes here through `confirmatory`. Refuses a scope that
    the weakest row does not support, whatever the result."""
    if scope not in SCOPES:
        raise ValueError(f"unknown scope: {scope}")
    criteria = list(criteria)
    needed = LABELS.index(SCOPES[scope])
    if any(LABELS.index(e.label) < needed for c in criteria for e in c.evidence):
        raise EvidenceRefused("evidence_label_too_weak")
    if not criteria:
        return Verdict("incomplete", scope, ("no_criterion",))
    for status, word in PRECEDENCE:
        names = tuple(c.name for c in criteria if c.status == status)
        if names:
            return Verdict(word, scope, names)
    return Verdict("pass", scope, ())


def confirmatory(section: str, criteria: Iterable[Criterion], *, scope: str) -> Verdict:
    """The verdict of a registered comparison. Where addendum 1 found too few different needs it is `inconclusive`
    whatever was seen, unless a criterion was observed to fail."""
    if section not in SECTIONS:
        raise ValueError(f"no such comparison: {section}")
    found = decide(criteria, scope=scope)
    if section in TOO_FEW_NEEDS and found.word != "failure":
        return Verdict("inconclusive", scope, (LACK,))
    return found


# --- the primary outcome --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class NeedRow:
    """What the evaluator established about one assigned need in one copy, all attempts included."""
    need: str
    evidence: Evidence
    discovered: bool
    solved: bool
    within_budget: bool
    verified: bool                      # by the independent check of the final state, on new inputs
    retest: str                         # passed | failed | pending
    relearned: bool                     # the lineage was lost and rebuilt, or had an interval with no active version
    first_attempt: bool                 # solved at the first attempt, without recovery
    deferred: bool = False

    def __post_init__(self):
        if self.retest not in ("passed", "failed", "pending"):
            raise ValueError(f"unknown retest: {self.retest}")


def miss(row: NeedRow) -> str:
    """The first registered part this need lacks; an empty word when it achieved all of them."""
    for lacks, reason in ((row.deferred, "deferred"), (not row.discovered, "not_discovered"),
                          (not row.solved, "not_solved"), (not row.within_budget, "over_budget"),
                          (not row.verified, "not_verified"), (row.relearned, "relearned"),
                          (row.retest == "pending", "retest_pending"), (row.retest == "failed", "retest_failed")):
        if lacks:
            return reason
    return ""


@dataclass(frozen=True)
class Primary:
    assigned: int
    achieved: int
    first_attempt: int
    recovered: int
    misses: dict[str, int]
    owed: int                           # needs with a pending retest or no row: not achieved, and evidence is missing

    @property
    def rate(self) -> float:
        return self.achieved / self.assigned


def _by_need(assigned: Collection[str], rows: Iterable[NeedRow]) -> dict[str, NeedRow]:
    if not assigned:
        raise ValueError("no need was assigned")
    found: dict[str, NeedRow] = {}
    for row in rows:
        if row.need in found:
            raise ValueError(f"need reported twice: {row.need}")
        if row.need not in assigned:
            raise ValueError(f"need not assigned: {row.need}")
        found[row.need] = row
    return found


def primary_outcome(assigned: Mapping[str, str], rows: Iterable[NeedRow]) -> Primary:
    """The registered proportion for one copy. `assigned` maps every assigned need to its cluster and is the
    denominator: a need without a row is a miss."""
    found = _by_need(assigned, rows)
    reasons = {need: miss(found[need]) if need in found else "unreported" for need in assigned}
    achieved = [need for need, reason in reasons.items() if not reason]
    first = sum(found[need].first_attempt for need in achieved)
    misses = dict(Counter(reason for reason in reasons.values() if reason))
    return Primary(len(assigned), len(achieved), first, len(achieved) - first, misses,
                   misses.get("retest_pending", 0) + misses.get("unreported", 0))


@dataclass(frozen=True)
class Diagnostic:
    """What a design that is not the registered one gives for one copy: counts, and nothing to compare or to claim."""
    counts: Primary
    streams: int
    families: int                       # different needs, printed beside the streams
    evidence: frozenset[Evidence]
    kind: str = "diagnostic"


def diagnostic(assigned: Mapping[str, str], families: Mapping[str, str], rows: Iterable[NeedRow]) -> Diagnostic:
    """`assigned` maps every need to its stream, `families` to its family."""
    if set(families) != set(assigned):
        raise ValueError("every assigned need has a family")
    rows = list(rows)
    return Diagnostic(primary_outcome(assigned, rows), len(set(assigned.values())), len(set(families.values())),
                      frozenset(row.evidence for row in rows))


# --- paired counts --------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Paired:
    fixes: tuple[str, ...]              # wrong in every incumbent run, right in the candidate's
    breaks: tuple[str, ...]             # right in every incumbent run, wrong in the candidate's: lost correct actions
    unstable: tuple[str, ...]           # the incumbent's own runs disagree: neither
    lost_protected: tuple[str, ...]     # protected cases right in any incumbent run and wrong in the candidate's
    sound: int
    defective: int


def paired_counts(incumbent_runs: Sequence[Mapping[str, bool]], candidate: Mapping[str, bool],
                  protected: Collection[str] = ()) -> Paired:
    """Fixes and breaks per case over matched cases. The unchanged incumbent runs at least twice, so its own
    disagreement with itself is known."""
    if len(incumbent_runs) < 2:
        raise ValueError("rerun noise needs two runs of the unchanged incumbent")
    cases = sorted(candidate)
    if any(set(run) != set(cases) for run in incumbent_runs):
        raise ValueError("the runs are not over the same cases")
    if not set(protected) <= set(cases):
        raise ValueError("a protected case was not run")
    before = {c: {bool(run[c]) for run in incumbent_runs} for c in cases}
    sound = [c for c in cases if before[c] == {True}]
    defective = [c for c in cases if before[c] == {False}]
    return Paired(fixes=tuple(c for c in defective if candidate[c]),
                  breaks=tuple(c for c in sound if not candidate[c]),
                  unstable=tuple(c for c in cases if len(before[c]) == 2),
                  lost_protected=tuple(c for c in cases if c in protected and True in before[c] and not candidate[c]),
                  sound=len(sound), defective=len(defective))


def sign_test(fixes: int, breaks: int) -> float:
    """One-sided exact paired sign test: the chance of at least this many fixes among the changed cases if a fix and
    a break were equally likely. Unchanged cases are not counted; with no change it is 1."""
    n = fixes + breaks
    return sum(math.comb(n, k) for k in range(fixes, n + 1)) / 2 ** n


def _noise_cases(disagreements: int) -> int:
    """ceil(z * sqrt(rho * n)), where rho * n is the number of cases the incumbent's two runs disagree on."""
    return math.ceil(NOISE_Z * math.sqrt(disagreements))


def required_fixes(disagreements: int) -> int:
    """Rerun noise raises the fixes a change needs; none seen leaves the registered floor."""
    return max(MIN_FIXES, _noise_cases(disagreements))


def effective_margin(registered: float, *, disagreements: int, cases: int) -> float:
    """The margin in force: the registered one or the incumbent's rerun noise, whichever is larger."""
    if registered <= 0:
        raise ValueError("a registered margin is above zero")
    if not 0 <= disagreements <= cases or cases == 0:
        raise ValueError("rerun noise was not measured")
    return max(registered, _noise_cases(disagreements) / cases)


def method_adoption(counts: Paired, *, cost_ratio: float) -> str:
    """The status of one method change on held-out cases (ruling L19)."""
    if counts.breaks or counts.lost_protected:
        return "failed"
    enough = (counts.sound >= MIN_SOUND and counts.defective >= MIN_DEFECTIVE
              and len(counts.fixes) >= required_fixes(len(counts.unstable)) and cost_ratio <= MAX_COST_RATIO)
    return "met" if enough else "insufficient"


# --- deferral -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Deferral:
    status: str
    deferred: int
    given_up: int                       # needs the incumbent got right in every run and the policy deferred
    right: int


def deferral(incumbent_runs: Sequence[Mapping[str, bool]], rows: Sequence[NeedRow]) -> Deferral:
    """Attainable needs a policy put off. Deferring all of them fails, and so does giving up more than MAX_GIVEN_UP of
    what the incumbent got right. Required refusals are no needs and do not belong here."""
    candidate = _by_need(incumbent_runs[0], rows)
    counts = paired_counts(incumbent_runs, {need: not miss(row) for need, row in candidate.items()})
    put_off = [need for need, row in candidate.items() if row.deferred]
    given_up = len(set(counts.breaks) & set(put_off))
    failed = len(put_off) == len(candidate) or given_up > MAX_GIVEN_UP * counts.sound
    return Deferral("failed" if failed else "met", len(put_off), given_up, counts.sound)


# --- differences, intervals and multiplicity ------------------------------------------------------------------------

@dataclass(frozen=True)
class Comparison:
    differences: Mapping[str, float]    # per cluster: the candidate's rate minus the baseline's
    owed: int
    cases: int
    evidence: frozenset[Evidence]


def compare(assigned: Mapping[str, str], baseline: Iterable[NeedRow], candidate: Iterable[NeedRow], *,
            design: Mapping) -> Comparison:
    """Two copies over the same assigned needs, one difference per cluster. `design` is the set's design as its manifest
    has it: one that is not the registered one gives no difference, so no interval either (see `diagnostic`)."""
    if design.get("registered") is not True:
        raise EvidenceRefused("not_the_registered_design")
    old, new = _by_need(assigned, baseline), _by_need(assigned, candidate)
    size = Counter(assigned.values())
    net: Counter[str] = Counter()
    for need, cluster in assigned.items():
        net[cluster] += int(need in new and not miss(new[need])) - int(need in old and not miss(old[need]))
    owed = sum(need not in found or miss(found[need]) == "retest_pending" for found in (old, new) for need in assigned)
    return Comparison({cluster: net[cluster] / size[cluster] for cluster in sorted(size)}, owed, len(assigned),
                      frozenset(row.evidence for found in (old, new) for row in found.values()))


@dataclass(frozen=True)
class Interval:
    point: float
    low: float | None                   # None below MIN_CLUSTERS: no interval is given
    high: float | None
    level: float
    clusters: int


def _resampled(differences: Mapping[str, float], seed: int) -> list[float]:
    """Sorted means of RESAMPLES draws of whole clusters, every cluster with equal weight."""
    values = [differences[cluster] for cluster in sorted(differences)]
    rng = random.Random(seed)
    # Rounded so that a mean equal to a margin is not above it by the last bit of a float.
    return sorted(round(math.fsum(rng.choices(values, k=len(values))) / len(values), 12) for _ in range(RESAMPLES))


def cluster_bootstrap(differences: Mapping[str, float], *, level: float, seed: int) -> Interval:
    """The percentile interval of the mean difference, resampling whole clusters."""
    if not differences:
        raise ValueError("no cluster")
    point = math.fsum(differences.values()) / len(differences)
    if len(differences) < MIN_CLUSTERS:
        return Interval(point, None, None, level, len(differences))
    means = _resampled(differences, seed)
    tail = int(round((1 - level) / 2 * RESAMPLES, 6))
    return Interval(point, means[tail], means[-1 - tail], level, len(differences))


def bootstrap_p(differences: Mapping[str, float], *, margin: float, seed: int) -> float:
    """One-sided: the share of resampled means not above the margin, never zero."""
    return (1 + sum(mean <= margin for mean in _resampled(differences, seed))) / (RESAMPLES + 1)


def holm(ps: Sequence[float]) -> tuple[float, ...]:
    """Holm's step-down adjustment, in the order given."""
    adjusted, worst = [0.0] * len(ps), 0.0
    for step, i in enumerate(sorted(range(len(ps)), key=lambda i: ps[i])):
        worst = max(worst, min(1.0, (len(ps) - step) * ps[i]))
        adjusted[i] = worst
    return tuple(adjusted)


def against_margin(interval: Interval, margin: float, *, exercised: bool = True) -> str:
    """met: the lower bound is above the margin. failed: harm (the upper bound is below zero), or the registered gain
    is excluded where the mechanism was exercised. insufficient otherwise."""
    if interval.low is None or interval.high is None:
        return "insufficient"
    if interval.low > margin:
        return "met"
    if interval.high < 0 or (exercised and interval.high < margin):
        return "failed"
    return "insufficient"


# --- the claim of recursive improvement -----------------------------------------------------------------------------

def primary_intervals(c_b: Comparison, c_d: Comparison, *, margins: tuple[float, float], look: int,
                      seed: int) -> tuple[Interval, Interval]:
    """Holm's procedure on the two primary comparisons, written as intervals: the one further from its margin gets
    half of the look's error, the other all of it."""
    if look not in range(1, len(LOOK_ALPHA) + 1):
        raise ValueError(f"look {look} is not registered")
    alpha = LOOK_ALPHA[look - 1]
    pair = (c_b.differences, c_d.differences)
    if min(map(len, pair)) < MIN_CLUSTERS:
        shares = (2, 2)
    else:
        p = [bootstrap_p(d, margin=m, seed=seed) for d, m in zip(pair, margins)]
        shares = (2, 1) if p[0] <= p[1] else (1, 2)
    b, d = (cluster_bootstrap(x, level=1 - alpha / share, seed=seed) for x, share in zip(pair, shares))
    return b, d


def recursive_claim(c_b: Comparison, c_d: Comparison, *, look: int, disagreements: int | None, noise_cases: int,
                    revisions: Mapping[str, int], protections: Sequence[Criterion], scope: str,
                    seed: int = BOOTSTRAP_SEED) -> Verdict:
    """Late C against B and against D. `disagreements` of `noise_cases` is the rerun noise of the unchanged incumbent
    (None: not measured); `revisions` counts, per stream of C, its successive evidence-linked adopted revisions."""
    if set(c_b.differences) != set(c_d.differences):
        raise ValueError("the two comparisons are not over the same streams")
    evidence = c_b.evidence | c_d.evidence
    if "11" in TOO_FEW_NEEDS:           # no interval is taken; the rows still have to carry the scope
        return confirmatory("11", [*protections, Criterion("needs", "insufficient", evidence)], scope=scope)
    revised = sum(revisions.get(stream, 0) >= 2 for stream in c_b.differences) >= MIN_REVISED_STREAMS
    measured = disagreements is not None and noise_cases > 0
    margins = tuple(effective_margin(m, disagreements=disagreements, cases=noise_cases) if measured else m
                    for m in (MARGIN_C_B, MARGIN_C_D))
    criteria = list(protections) or [Criterion("protections", "missing", frozenset())]
    if c_b.owed or c_d.owed:
        criteria.append(Criterion("retests", "missing", frozenset()))
    for name, holds in (("streams", len(c_b.differences) >= MIN_CLUSTERS), ("rerun_noise", measured),
                        ("two_revisions", revised)):
        criteria.append(Criterion(name, "met" if holds else "insufficient", evidence))
    intervals = primary_intervals(c_b, c_d, margins=margins, look=look, seed=seed)
    for name, comparison, interval, margin in zip(("c_against_b", "c_against_d"), (c_b, c_d), intervals, margins):
        # With a retest owed the difference is not observed yet, so it can neither fail nor be met.
        status = "insufficient" if comparison.owed else against_margin(interval, margin, exercised=revised)
        criteria.append(Criterion(name, status, evidence))
    return confirmatory("11", criteria, scope=scope)
