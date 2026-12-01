"""THE verdict of an MCS look: one implementation (critique.md MAJOR 13 and F 10; Rulings v3). Nothing else in the
programme computes a verdict; promotion needs a result line from this function whose verdict is exactly "supported".

decide(controls, candidate, expected, comparators, comparator_results=...) returns exactly one of

  void           a control failed (or none was given), or a conditional comparator's own results are missing or
                 malformed. The candidate's results are NOT read: `candidate` is a callable and it is never called.
                 Fix the harness, not the mechanism.
  harmful        harm is demonstrated: a zero-tolerance counter above 0; a condition that names no comparator (a
                 budget, an exact counter, a share) past its margin on the wrong side; a condition against THE HARM
                 COMPARATOR (C1, the unchanged system) past its margin on the wrong side, a gain included (its upper
                 bound below 0)
  not_exercised  every gain against the harm comparator reports the candidate unchanged in at least
                 NOT_EXERCISED_SHARE of the instances ("unchanged": the share of instances in which the candidate
                 applied no revision, so its figures equal the unchanged system's)
  unsupported    a useful gain is excluded (some gain's upper bound is below its minimum useful size); or any
                 condition against a comparator other than the harm comparator fails on the wrong side (a simpler or
                 placebo arm does better: never "harmful", critique2.md MAJOR 5); or the candidate faulted (it
                 raised, returned something that is not a mapping, left out or added a condition, changed a
                 condition's kind, or gave a malformed one): a candidate fault is a candidate failure, never a void
  supported      every gating condition met: each gain shown (lower bound above 0 and estimate at least the minimum
                 useful size) against every gating comparator, and every non-inferiority, budget and zero-tolerance
                 condition met
  inconclusive   none of the above

with the names of the conditions that decided it. The order is fixed: controls; the comparators' admissibility;
`on_valid` (the "valid" ledger line, given the admissibility); the candidate is read; zero tolerance and harm; not
exercised; unsupported; the conjunction for supported. There is no weighted sum anywhere: each condition is judged
alone against its own margin, so no size of gain can make up for one failed constraint.

Comparators have roles (`comparators`, preregistered): {name: {"role": "harm" | "gating" | "ablation",
"admissible_if": (names)}}. Exactly one comparator has role "harm" and it always gates. An "ablation" (A1, the
candidate's own code with one part off: PREREGISTRATION 10, Correction 3) is the comparator of non-inferiority
conditions only: no gain condition may name it, it gates no gain, it has no `admissible_if`, and a condition against
it that fails is "unsupported", never "harmful". A "gating" comparator may be CONDITIONAL: it gates only
if every condition named in its `admissible_if` is met on the comparator's OWN results (`comparator_results`:
{comparator: {condition name: condition}}, computed by the harness from the non-candidate arms; for P1, its own
FA, DD, REC, ... against C1). Admissibility is decided here, before `on_valid` and before the candidate is read, so
nothing of the candidate can move it. One of those conditions with no bound counts as met (PREREGISTRATION,
Correction 41: what cannot be evaluated does not remove the gate), and its reason says so. An inadmissible
comparator does not gate: the conditions against it are still
read, checked and judged, and are listed as "not admissible (reported)". That is the ONLY way a condition does not
gate: there is no "reported, not gated" kind, flag or option.

A pooled condition (for example the eight small families pooled into one non-inferiority to C1, "MIS") is one
condition like any other: the harness computes its estimate and bounds from the pooled paired differences
(stats.non_inferiority) and names it in `expected` with the comparator it is against.

A condition is a mapping {estimate, lower, upper, margin, direction, kind} (gain conditions may add "unchanged",
the share of instances whose paired difference is exactly 0). direction "higher" means a larger value is better
for the candidate (or, for a control, is what the control needs); "lower" the opposite. lower <= estimate <= upper,
all finite, except that an open side of a bound is infinite: -inf (or null) for `lower`, +inf (or null) for
`upper`.

A gain, non-inferiority or budget condition (RATE_KINDS) with BOTH bounds infinite has NO BOUND (PREREGISTRATION 9,
Correction 13: a rate whose bootstrap had to draw too many resamples again, or that too few instances carry): its
estimate may be a number, NaN or null, and it is judged unresolved (neither met nor failed; the verdict cannot be
"supported" on it). A zero-tolerance condition is an exact counter judged by its estimate alone, which must be a
finite number; its bounds are irrelevant. A control's estimate must be a finite number, and a control with an
infinite bound on the side that matters does not pass.

The JSON form (encode): no NaN and no infinity ever reaches a ledger line or an output file. An infinite `lower` is
written null, an infinite `upper` null, a NaN estimate null, and a condition with no bound carries "no_bound": true.
check() reads that form exactly as the in-memory one, so `verify` can run decide() again on the recorded
conditions. By kind:

  gain             estimate = paired difference against one comparator; margin = minimum useful size (>= 0, in the
                   direction of "better"). Shown: lower > 0 and estimate >= margin (direction "lower": upper < 0 and
                   estimate <= -margin). Harm: the upper bound below 0 (in the better direction). Useful gain
                   excluded: upper bound below the margin.
  non_inferiority  margin = largest loss tolerated (> 0). Met: lower > -margin (in the better direction). Harm:
                   upper < -margin.
  zero_tolerance   an exact counter: met only when estimate == 0 (margin must be 0); anything else is harm.
  budget           margin = the cap in the metric's own units. direction "lower": met when upper <= margin, breached
                   (harm) when lower > margin; direction "higher": met when lower >= margin, breached when
                   upper < margin.
  control          judged like a budget: direction "lower": passes when upper <= margin (a no-op arm differing by
                   exactly 0: estimate = the largest absolute difference, margin 0); "higher": passes when
                   lower >= margin (a planted gain detected: lower bound of the gain, margin 0).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import math

VERDICTS = ("void", "supported", "harmful", "unsupported", "inconclusive", "not_exercised")
KINDS = ("gain", "non_inferiority", "zero_tolerance", "budget", "control")
DIRECTIONS = ("higher", "lower")
ROLES = ("harm", "gating", "ablation")
FIELDS = frozenset({"estimate", "lower", "upper", "margin", "direction", "kind"})
OPTIONAL = frozenset({"unchanged", "no_bound"})
RATE_KINDS = ("gain", "non_inferiority", "budget")   # the kinds a "no bound" applies to (Correction 13)
NOT_EXERCISED_SHARE = 0.8      # evaluation.md 7.2: unchanged in at least 80 % of instances
GATES = "gating"
HARM_GATES = "gating (harm comparator)"
NOT_ADMISSIBLE = "not admissible (reported)"
ABLATION = "ablation (non-inferiority only)"


@dataclass(frozen=True)
class Verdict:
    verdict: str
    decided_by: tuple[str, ...]
    candidate_read: bool
    fault: str | None = None
    reasons: dict = field(default_factory=dict)      # condition name -> plain words on how it was judged
    comparators: dict = field(default_factory=dict)  # comparator -> GATES, HARM_GATES or NOT_ADMISSIBLE

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "decided_by": list(self.decided_by), "candidate_read": self.candidate_read,
                "fault": self.fault, "reasons": dict(self.reasons), "comparators": dict(self.comparators)}


class Malformed(ValueError):
    """A condition that is not a well-formed {estimate, lower, upper, margin, direction, kind}."""


def _number(value, what: str, *, open_side: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Malformed(f"{what} is not a number")
    value = float(value)
    if math.isnan(value) or (math.isinf(value) and value != open_side):
        raise Malformed(f"{what} is not a finite number")
    return value


def _bound(value, what: str, side: float) -> float:
    """A bound: a finite number, or its open side (null, or that infinity)."""
    return side if value is None else _number(value, what, open_side=side)


def _check(name: str, cond) -> dict:
    """The condition, validated; raises Malformed with plain words."""
    if not isinstance(cond, Mapping):
        raise Malformed(f"{name}: not a mapping")
    keys = set(cond)
    if not FIELDS <= keys or keys - FIELDS - OPTIONAL:
        missing, extra = sorted(FIELDS - keys), sorted(keys - FIELDS - OPTIONAL)
        raise Malformed(f"{name}: " + "; ".join(([f"missing {', '.join(missing)}"] if missing else [])
                                                 + ([f"unknown field {', '.join(extra)}"] if extra else [])))
    if cond["kind"] not in KINDS:
        raise Malformed(f"{name}: unknown kind {cond['kind']!r}")
    if cond["direction"] not in DIRECTIONS:
        raise Malformed(f"{name}: direction must be 'higher' or 'lower', not {cond['direction']!r}")
    out = {"kind": cond["kind"], "direction": cond["direction"],
           "lower": _bound(cond["lower"], f"{name}: lower", -math.inf),
           "upper": _bound(cond["upper"], f"{name}: upper", math.inf),
           "margin": _number(cond["margin"], f"{name}: margin")}
    estimate = cond["estimate"]
    if out["kind"] in RATE_KINDS and _unbounded(out):     # no bound: a number, NaN or null (Correction 13)
        if estimate is None:
            out["estimate"] = math.nan
        elif isinstance(estimate, bool) or not isinstance(estimate, (int, float)) or math.isinf(estimate):
            raise Malformed(f"{name}: estimate is not a number")
        else:
            out["estimate"] = float(estimate)
    else:
        out["estimate"] = _number(estimate, f"{name}: estimate")
        if out["kind"] != "zero_tolerance" and not out["lower"] <= out["estimate"] <= out["upper"]:
            raise Malformed(f"{name}: lower <= estimate <= upper does not hold")
    if "no_bound" in cond and (cond["no_bound"] is not True or out["kind"] not in RATE_KINDS or not _unbounded(out)):
        raise Malformed(f"{name}: 'no_bound' is true, and only on a rate condition with both bounds infinite")
    if out["kind"] in ("gain", "non_inferiority") and out["margin"] < 0:
        raise Malformed(f"{name}: a {out['kind']} margin is a size and cannot be negative")
    if out["kind"] == "non_inferiority" and out["margin"] == 0:
        raise Malformed(f"{name}: a non-inferiority margin must be above 0")
    if out["kind"] == "zero_tolerance" and out["margin"] != 0:
        raise Malformed(f"{name}: a zero-tolerance condition has margin 0")
    if "unchanged" in cond:
        if out["kind"] != "gain":
            raise Malformed(f"{name}: only a gain condition reports 'unchanged'")
        share = _number(cond["unchanged"], f"{name}: unchanged")
        if not 0.0 <= share <= 1.0:
            raise Malformed(f"{name}: unchanged is a share between 0 and 1")
        out["unchanged"] = share
    return out


def encode(c: dict) -> dict:
    """A checked condition (check) in its JSON form: no NaN, no infinity (module docstring)."""
    out = {"kind": c["kind"], "direction": c["direction"], "margin": c["margin"],
           "lower": None if c["lower"] == -math.inf else c["lower"],
           "upper": None if c["upper"] == math.inf else c["upper"],
           "estimate": None if math.isnan(c["estimate"]) else c["estimate"]}
    if "unchanged" in c:
        out["unchanged"] = c["unchanged"]
    if c["kind"] in RATE_KINDS and _unbounded(c):
        out["no_bound"] = True
    return out


def check(name: str, cond) -> dict:
    """The condition checked and normalised (bounds as floats, an infinite open side, a NaN estimate where there is
    no bound); Malformed with plain words otherwise."""
    return _check(name, cond)


def _unbounded(c: dict) -> bool:
    """Both bounds infinite: the condition has no bound."""
    return c["lower"] == -math.inf and c["upper"] == math.inf


def _better(c: dict) -> tuple[float, float, float]:
    """(estimate, lower, upper) turned so that larger is better."""
    if c["direction"] == "higher":
        return c["estimate"], c["lower"], c["upper"]
    return -c["estimate"], -c["upper"], -c["lower"]


def _within(c: dict) -> bool:
    """A budget or control met: the bound on the side that matters is within the margin (an infinite bound never
    is)."""
    return c["upper"] <= c["margin"] if c["direction"] == "lower" else c["lower"] >= c["margin"]


def _breached(c: dict) -> bool:
    """A budget shown to be broken: even its favourable bound is past the margin."""
    return c["lower"] > c["margin"] if c["direction"] == "lower" else c["upper"] < c["margin"]


def _judge(c: dict) -> tuple[str, str]:
    """('met' | 'harm' | 'excluded' | 'open', plain words) for one candidate condition."""
    kind = c["kind"]
    if kind == "zero_tolerance":             # an exact counter: its estimate decides, its bounds are irrelevant
        return ("met", "counter is 0") if c["estimate"] == 0 else ("harm", f"counter is {c['estimate']:g}, not 0")
    if _unbounded(c):
        return "open", "no bound (Correction 13): neither met nor failed"
    if kind == "budget":
        if _within(c):
            return "met", "within its cap"
        return ("harm", "over its cap") if _breached(c) else ("open", "neither shown within nor over its cap")
    est, low, high = _better(c)
    m = c["margin"]
    if kind == "non_inferiority":
        if low > -m:
            return "met", f"loss excluded beyond the margin {m:g}"
        return ("harm", f"loss beyond the margin {m:g} shown") if high < -m else ("open", "loss neither excluded "
                                                                                          "nor shown")
    # gain
    if high < 0:
        return "harm", "worse than the comparator, shown"
    if high < m:
        return "excluded", f"a gain of the minimum useful size {m:g} is excluded"
    if low > 0 and est >= m:
        return "met", f"gain above 0 and at least {m:g}"
    return "open", "gain neither shown at the useful size nor excluded"


def _expected(expected: Mapping) -> dict:
    """{name: (kind, comparator or None)} from the preregistered {name: kind | {"kind", "against"}}."""
    out = {}
    for name, spec in expected.items():
        if isinstance(spec, str):
            kind, against = spec, None
        elif isinstance(spec, Mapping) and set(spec) <= {"kind", "against"} and "kind" in spec:
            kind, against = spec["kind"], spec.get("against")
        else:
            raise ValueError(f"{name}: a condition is preregistered as a kind or as {{'kind', 'against'}}")
        if kind not in KINDS or kind == "control":
            raise ValueError(f"{name}: {kind!r} is not a candidate kind")
        if against is not None and not (isinstance(against, str) and against):
            raise ValueError(f"{name}: 'against' names a comparator")
        if kind == "gain" and against is None:
            raise ValueError(f"{name}: a gain is a gain against a comparator; name it in 'against'")
        out[name] = (kind, against)
    return out


def _comparators(comparators: Mapping, spec: dict) -> tuple[str, dict]:
    """(the harm comparator, {conditional comparator: its admissible_if names}), checked against the conditions. A
    harm or gating comparator needs a gain against it; an ablation needs a condition against it and admits no gain
    and no admissible_if."""
    if not isinstance(comparators, Mapping) or not comparators:
        raise ValueError("comparators: the preregistered {name: {'role', 'admissible_if'}} is required")
    harm, conditional = [], {}
    for name, c in comparators.items():
        if not isinstance(c, Mapping) or not set(c) <= {"role", "admissible_if"} or c.get("role") not in ROLES:
            raise ValueError(f"comparator {name}: {{'role': 'harm', 'gating' or 'ablation', optional 'admissible_if'}}")
        if c["role"] == "harm":
            harm.append(name)
        if c["role"] == "ablation":
            against = [kind for kind, comp in spec.values() if comp == name]
            if "admissible_if" in c:
                raise ValueError(f"comparator {name}: an ablation has no admissibility")
            if not against or set(against) != {"non_inferiority"}:
                raise ValueError(f"comparator {name}: an ablation is the comparator of non-inferiority conditions only, "
                                 "and of at least one")
            continue
        if "admissible_if" in c:
            names = c["admissible_if"]
            if c["role"] == "harm":
                raise ValueError(f"comparator {name}: the harm comparator always gates; it has no 'admissible_if'")
            if (isinstance(names, (str, bytes, Mapping)) or not names or len(set(names)) != len(list(names))
                    or not all(isinstance(n, str) and n for n in names)):
                raise ValueError(f"comparator {name}: 'admissible_if' is a non-empty list of distinct condition names")
            conditional[name] = tuple(names)
        if not any(kind == "gain" and against == name for kind, against in spec.values()):
            raise ValueError(f"comparator {name}: no gain condition is against it")
    if len(harm) != 1:
        raise ValueError(f"exactly one comparator has the role 'harm' (the unchanged system), not {len(harm)}")
    unknown = sorted(str(n) for n, (_, against) in spec.items() if against is not None and against not in comparators)
    if unknown:
        raise ValueError(f"conditions against a comparator that is not preregistered: {', '.join(unknown)}")
    return harm[0], conditional


def decide(controls: Mapping, candidate: Callable[[], Mapping], expected: Mapping, comparators: Mapping, *,
           comparator_results: Mapping | None = None,
           on_valid: Callable[[dict], None] | None = None) -> Verdict:
    """The verdict (see the module docstring). `controls`: {name: condition of kind "control"}, computed by the
    harness from the controls and comparator arms only. `candidate`: a callable taking no argument that scores the
    candidate and returns {name: condition}; it is called only after every control passed. `expected`: the
    preregistered conditions, {name: kind} or {name: {"kind": kind, "against": comparator}} (at least one gain; a
    gain always names its comparator; no control). `comparators`: the preregistered roles (module docstring).
    `comparator_results`: {conditional comparator: {each admissible_if name: condition}}, from the non-candidate
    arms. `on_valid` (optional) is called with {comparator: GATES | HARM_GATES | NOT_ADMISSIBLE} after the controls
    passed and admissibility was decided, before the candidate is read: the place to write the "valid" ledger line;
    if it raises, the exception propagates and the candidate is not read."""
    if not isinstance(controls, Mapping) or not isinstance(expected, Mapping):
        raise TypeError("controls and expected must be mappings")
    if not callable(candidate):
        raise TypeError("candidate must be a callable that scores the candidate when called (it is not called on a "
                        "void look)")
    spec = _expected(expected)
    if not any(kind == "gain" for kind, _ in spec.values()):
        raise ValueError("a look needs at least one gain condition")
    harm_comparator, conditional = _comparators(comparators, spec)
    if comparator_results is None:
        comparator_results = {}
    if not isinstance(comparator_results, Mapping):
        raise TypeError("comparator_results must be a mapping")

    # 1. controls; the candidate is not read when any fails
    if not controls:
        return Verdict("void", (), False, reasons={"controls": "no control was given"})
    failed, reasons = [], {}
    for name, cond in controls.items():
        try:
            c = _check(name, cond)
        except Malformed as exc:
            failed.append(name)
            reasons[name] = f"malformed: {exc}"
            continue
        if c["kind"] != "control":
            failed.append(name)
            reasons[name] = f"kind {c['kind']!r} among the controls"
        elif not _within(c):
            failed.append(name)
            reasons[name] = "control failed"
    if failed:
        return Verdict("void", tuple(failed), False, reasons=reasons)

    # 2. the comparators' admissibility, from their own results only, before anything of the candidate is read
    status = {name: ABLATION if c["role"] == "ablation" else GATES for name, c in comparators.items()}
    status[harm_comparator] = HARM_GATES
    stray = sorted(str(n) for n in set(comparator_results) - set(conditional))
    if stray:
        return Verdict("void", tuple(stray), False, reasons={n: "results given for a comparator that is not "
                                                                "conditional" for n in stray})
    for name, needed in conditional.items():
        own = comparator_results.get(name)
        if not isinstance(own, Mapping) or set(own) != set(needed):
            return Verdict("void", (name,), False, reasons={name: "its admissibility conditions are not exactly "
                                                                  f"{', '.join(needed)}"})
        unmet = []
        for cname in needed:
            try:
                c = _check(f"{name}: {cname}", own[cname])
            except Malformed as exc:
                return Verdict("void", (name,), False, reasons={name: f"malformed: {exc}"})
            if c["kind"] == "control":
                return Verdict("void", (name,), False, reasons={name: f"{cname} is a control, not an outcome"})
            state, words = _judge(c)
            if c["kind"] in RATE_KINDS and _unbounded(c):    # Correction 41: what cannot be evaluated does not
                state, words = "met", "no bound: counts as met for admissibility (Correction 41)"  # remove the gate
            reasons[f"{name}: {cname}"] = words
            if state != "met":
                unmet.append(cname)
        if unmet:
            status[name] = NOT_ADMISSIBLE
            reasons[name] = f"not admissible: {', '.join(unmet)} not met on its own results"
    if on_valid is not None:
        on_valid(dict(status))

    # 3. the candidate is read; any fault is the candidate's failure
    def fault(decided_by, words):
        return Verdict("unsupported", tuple(decided_by), True, fault=words, comparators=dict(status))
    try:
        results = candidate()
    except Exception as exc:                 # any fault of the candidate is its result, never a void
        return fault((), f"the candidate raised {type(exc).__name__}: {exc}")
    if not isinstance(results, Mapping):
        return fault((), f"the candidate returned a {type(results).__name__}, not a mapping of conditions")
    missing = sorted(str(n) for n in set(spec) - set(results))
    extra = sorted(str(n) for n in set(results) - set(spec))
    if missing or extra:
        words = ([f"missing condition {', '.join(missing)}"] if missing else []) + (
            [f"condition not preregistered {', '.join(extra)}"] if extra else [])
        return fault(missing + extra, "; ".join(words))
    conds = {}
    for name, (kind, _) in spec.items():
        try:
            conds[name] = _check(name, results[name])
        except Malformed as exc:
            return fault((name,), f"malformed condition: {exc}")
        if conds[name]["kind"] != kind:
            return fault((name,), f"{name}: kind {conds[name]['kind']!r}, preregistered as {kind!r}")
    judged = {name: _judge(c) for name, c in conds.items()}
    reasons.update({name: words for name, (_, words) in judged.items()})
    gating = [n for n, (_, against) in spec.items() if against is None or status[against] != NOT_ADMISSIBLE]
    for n in set(spec) - set(gating):
        reasons[n] = f"{NOT_ADMISSIBLE}: {reasons[n]}"

    def verdict(word, decided_by):
        return Verdict(word, tuple(decided_by), True, reasons=reasons, comparators=dict(status))

    # 4. zero tolerance and harm: a condition naming no comparator, or against the harm comparator
    harm = [n for n in gating if judged[n][0] == "harm" and spec[n][1] in (None, harm_comparator)]
    if harm:
        return verdict("harmful", harm)

    # 5. not exercised: every gain against the harm comparator says the candidate changed nothing in most instances
    idle = [n for n in gating if spec[n] == ("gain", harm_comparator)]
    if idle and all(conds[n].get("unchanged", -1.0) >= NOT_EXERCISED_SHARE for n in idle):
        return verdict("not_exercised", idle)

    # 6. a useful gain excluded, or a simpler or placebo comparator does better
    worse = [n for n in gating if judged[n][0] == "excluded" or judged[n][0] == "harm"]
    if worse:
        for n in worse:
            if judged[n][0] == "harm":
                reasons[n] = f"{reasons[n]}: {spec[n][1]} does better (unsupported, not harmful: it is not the " \
                             "harm comparator)"
        return verdict("unsupported", worse)

    # 7. the conjunction: every gating condition met
    if all(judged[n][0] == "met" for n in gating):
        return verdict("supported", gating)
    return verdict("inconclusive", [n for n in gating if judged[n][0] != "met"])


__all__ = ["ABLATION", "DIRECTIONS", "RATE_KINDS", "check", "encode", "FIELDS", "GATES", "HARM_GATES", "KINDS", "Malformed", "NOT_ADMISSIBLE",
           "NOT_EXERCISED_SHARE", "ROLES", "VERDICTS", "Verdict", "decide"]
