"""The thresholds file of part 2, `docs/quality/evidence/mcs_thresholds.json` (EVALUATION_PLAN 10.1; PREREGISTRATION
8, Corrections 9, 20 and 24 to 27): its format and its checks, in one implementation. `seal open` runs it before the
open line is written (so a file that fails spends nothing); the look tool runs it again before anything is drawn and
adds check 8 (`margin_for`: a condition whose margin is not the file's is a fault).

check(repo, commit, look, mechanism, rows) refuses (seal.Refused, with a sentence saying what is wrong):
  1. a file that is not in the freeze commit (it is read through git, never from a path given to the tool);
  2. a file that begins with a UTF-8 byte-order mark (Correction 42), that is not one JSON object, that has a key
     missing or a key not listed in 10.1 at any level (look names under n, derivation and leak_audit, and paths
     under evidence, excepted), whose schema is not SCHEMA, or whose mechanism is not MECHANISM and the look's;
  3. `fixed` that is not FIXED (PREREGISTRATION 7, written once here) key for key and value for value, or `sizes`
     that are not the generator's (draws.look_sizes);
  4. a cap that is not a multiple of 10 from 40 to the ceiling, or an n that is not a multiple of 10 from 40 to the
     cap;
  5. a look's n that is not the formula's from its recorded spreads (n_needed): a first look's n_M at the first
     look's level, refused above the cap, and n_S cut at the cap; a second look's n_M at the second look's level
     and at least the first look's, refused above the cap, with the spreads of the first look's output file after an
     inconclusive first look and the part-2 spreads after a void one, and n_S and its spread the first look's; a
     second look after a first look that was neither inconclusive nor void (abandoned included), and a third look;
  6. (the look's n is the entry named by the look; a replication reads the entry of the look it repeats);
  7. an evidence file that is not in the freeze with its recorded hash; a leak audit's evidence file of the look
     that is not named in evidence or fails a check of EVALUATION_PLAN 10.3 (_leak_file, Correction 42), of which
     the last is that the entry equals its totals; or a leak-audit entry that does not allow a look by the rule of
     EVALUATION_PLAN 10 step 7 (audit_allows: three shapes do; the corrected generator's only for a first look,
     Correction 39);
  9. for a second look, a file that differs from the first look's file (at the first look's freeze) outside the
     second look's added entries; for a replication, a file whose hash is not the one pinned in the result line of
     the look it repeats, or a repeated look whose result is not "supported".
It returns {"data", "sha256", "key" (the look whose entries apply), "role" ("first", "second", "replication"),
"alpha" (the gains' level, two-sided), "n" ({"B-mixed", "B-sparse"}), "sizes" (every family's), "audit_z" (the Z
the look's leak audit runs with), "earlier" (the result line of the first look, for a second look, or of the
repeated look, for a replication; else None)}.

`rows` are the look ledger's lines before this look's open line (for `seal open`: every line so far).
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import math

from . import seal, stats
from ...mcs import registry                       # the mechanism's grid and variants, pinned with the product files
from .worlds import draws
from .worlds.streams import AUDIT_LABEL, AUDIT_RECOUNT, AUDIT_SETS

NAME = "docs/quality/evidence/mcs_thresholds.json"
SCHEMA = "neuroscifi/mcs/thresholds/v1"
MECHANISM = "M1"
FIXED = {                                        # EVALUATION_PLAN 10.1, which is PREREGISTRATION 7 and Correction 26
    "delta": 0.005,
    "delta_sparse": 0.002,
    "margins": {"SP": 0.002, "SW": 0.002, "MC": 0.002, "HOM": 0.002, "T": 0.002, "P": 0.002, "I1": 0.005,
                "MIS": 0.005, "FA": 1.0, "DD": 6, "REC": 8, "Q": 1.0, "CW": 2.0, "R1": 0.01, "CAL": 0.002,
                "FM": 0.05, "K1": 1.05},
    "famh": 0.01,
    "restricted_mean_cap": {"DD": 64, "REC": 128},
    "s1": {"proposed": 3, "in_readings": 64, "reversals": 1, "reversal_in_readings": 128},
    "prop": {"per_30_cycles": 6, "at_once": 2},
    "outlier_factor": 2,
    "headroom": 0.010,
    "power": 0.8,
    "spread_factor": 1.2,
    "powered_effect": {"C1": 0.015, "C3": 0.010, "P2": 0.010, "W": 0.010, "P1": 0.010},
    "budget_cpu_hours": 40,
    "ceiling": 400,
    "not_exercised": 0.8,
    "alpha": {"first": 0.01, "second": 0.0025, "replication": 0.05, "one_sided": 0.05},
    "horizon": 100,
    "reported_horizons": [14, 30],
    "resamples": 10000,
    "redraw_limit": 0.05,
    "min_positive_instances": 2,
    "replacements_allowed": 0,
    "audit_sets": 100,
    "audit_alarms_allowed": 1,
    "audit_z": 4,                                 # Correction 31: the audit's Z, and Z after the rule's raise
    "audit_z_raised": 5,
}
KEYS = ("schema", "mechanism", "fixed", "sizes", "cap", "cost", "chosen", "caps", "n", "derivation", "leak_audit",
        "evidence")
NESTED = {"cost": {"cpu_seconds_per_instance": {"B-mixed": None, "B-sparse": None}},
          "chosen": {"variant": None, "pseudo_count": None, "c3": None, "blend": None},
          "caps": {"peak_memory_bytes": None, "storage_bytes_per_cycle": None, "cpu_seconds": None}}
PER_LOOK = {"n": {"B-mixed": None, "B-sparse": None},
            "derivation": {"sigma": {c: None for c in FIXED["powered_effect"]}, "sigma_sparse": None},
            "leak_audit": {"alarms": None, "untestable": None, "repeated": None, "z": None, "recount_alarms": None,
                           "recount_untestable": None}}
COMPARATORS = tuple(FIXED["powered_effect"])     # C1, C3, P2, W, P1: P1 always enters n (Correction 24)
MIN_N = 40                                       # PREREGISTRATION 8: at least 40
STEP = 10                                        # PREREGISTRATION 8: rounded up to a multiple of 10
SECOND_AFTER = ("inconclusive", "void")          # PREREGISTRATION 9 and Correction 15
EVIDENCE_ROOT = "docs/quality/evidence/"         # EVALUATION_PLAN 10.1: evidence paths are under it
LEAK_AUDIT_FILE = "docs/quality/evidence/mcs_leak_audit_{}.json"   # PREREGISTRATION 8, Correction 40
PSEUDO_COUNTS = (0, 1, 2, 4, 8, 16)              # PREREGISTRATION 6: the plug-in's pseudo-counts
HEADROOM_CONTROL = "V4-headroom"                 # PREREGISTRATION 8, Correction 40: the one control with a margin
LEAK_SCHEMA = "neuroscifi/mcs/leak-audit/v1"     # EVALUATION_PLAN 10.3, PREREGISTRATION Correction 42: its keys
LEAK_KEYS = ("schema", "look", "sizes", "numpy", "counts", "totals")
COUNT_KEYS = ("z", "first", "generator", "sets", "alarms", "untestable", "repeated")
SET_KEYS = ("name", "set_digest", "scope_tested", "alarms")
ALARM_KEYS = ("level", "label", "predictor", "skill", "tolerance")

Refused = seal.Refused


def generator_sizes() -> dict:
    """The sizes the generator gives B-correct, B-homogeneous and each small family (draws.look_sizes; they do not
    depend on n_M and n_S)."""
    sizes = draws.look_sizes(draws.LOOK_CEILING, draws.LOOK_CEILING)
    small = {sizes[f] for f in draws.SMALL_FAMILIES}
    return {"B-correct": sizes["B-correct"], "B-homogeneous": sizes["B-homogeneous"],
            "small": small.pop() if len(small) == 1 else sorted(small)}


def read(repo, commit: str) -> tuple[dict, bytes]:
    """The file as committed in `commit` (check 1), parsed (check 2's first part)."""
    raw = seal._frozen(repo, commit, NAME)
    if raw is None:
        raise Refused(f"{NAME} is not in the freeze commit {commit[:12]}: part 2 is committed before any look")
    try:
        data = seal.strict_json(raw)
    except ValueError as exc:
        raise Refused(f"{NAME} at {commit[:12]} is not JSON: {exc}") from None
    if not isinstance(data, dict):
        raise Refused(f"{NAME} is not one JSON object")
    return data, raw


def _shape(value, form, where: str) -> None:
    """Refused when `value` does not have exactly the keys of `form` (None: any value; a dict: that shape)."""
    if form is None:
        return
    if not isinstance(value, dict) or set(value) != set(form):
        have = set(value) if isinstance(value, dict) else set()
        missing, extra = sorted(set(form) - have), sorted(have - set(form))
        raise Refused(f"{NAME}: {where} " + "; ".join(
            ([f"lacks {', '.join(missing)}"] if missing else []) + ([f"has unknown {', '.join(extra)}"] if extra else [])
            or ["is not an object"]))
    for key, sub in form.items():
        _shape(value[key], sub, f"{where}.{key}")


def _number(value, where: str, *, positive: bool = False) -> float:
    try:
        good = not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and (
            not positive or value > 0)
    except OverflowError:                 # an integer too large for a float
        good = False
    if not good:
        raise Refused(f"{NAME}: {where} is not a {'positive ' if positive else ''}number")
    return float(value)


def _n(value, where: str, cap: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value % STEP or not MIN_N <= value <= cap:
        raise Refused(f"{NAME}: {where} is {value!r}, not a multiple of {STEP} from {MIN_N} to the cap {cap}")
    return value


def same(a, b) -> bool:
    """Equal as JSON values with the types kept apart: a bool is not a number, so true is not 1 (the review's LOW)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def _rounded(n: int) -> int:
    return max(MIN_N, STEP * math.ceil(n / STEP))


def n_needed(sigma: Mapping, alpha: float) -> int:
    """n_M by the formula of PREREGISTRATION 8: the largest over C1, C3, P2, W and P1 of the instances needed for
    (powered effect) / (spread factor x sigma) at two-sided alpha with the registered power, rounded up to a multiple
    of 10, at least 40 (no cap applied here)."""
    try:
        return max(_rounded(stats.instances_needed(FIXED["powered_effect"][c] / (FIXED["spread_factor"] * sigma[c]),
                                                   alpha, FIXED["power"])) for c in COMPARATORS)
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise Refused(f"n cannot be computed from the spreads {dict(sigma)}: {exc}") from None


def n_sparse_needed(sigma_sparse: float, alpha: float) -> int:
    """n_S by the formula of PREREGISTRATION 8: 2 delta_sparse / (spread factor x sigma) at two-sided alpha."""
    try:
        return _rounded(stats.instances_needed(2 * FIXED["delta_sparse"] / (FIXED["spread_factor"] * sigma_sparse),
                                               alpha, FIXED["power"]))
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise Refused(f"n_S cannot be computed from the spread {sigma_sparse!r}: {exc}") from None


def margin_for(data: Mapping, name: str, kind: str) -> float | None:
    """Check 8 (PREREGISTRATION 8, Correction 40): the margin a condition named `name` of `kind` must carry. A gain's is
    delta; a zero-tolerance condition's is 0; a control's is 0, except HEADROOM_CONTROL's, which is fixed.headroom;
    any other's is fixed.margins of its code, the part of the name before the first "-" (so "HOM-C3" is HOM's).
    Refused for a code the file has no margin for."""
    if kind == "control":
        return data["fixed"]["headroom"] if name == HEADROOM_CONTROL else 0.0
    if kind == "gain":
        return data["fixed"]["delta"]
    if kind == "zero_tolerance":
        return 0.0
    code = str(name).split("-", 1)[0]
    if code not in data["fixed"]["margins"]:
        raise Refused(f"condition {name!r} ({kind}) has no margin in the thresholds file (fixed.margins has none for "
                      f"{code!r})")
    return data["fixed"]["margins"][code]


def _typed(data: Mapping) -> None:
    """The values of `chosen`, `cost` and `caps` (EVALUATION_PLAN 10.1; PREREGISTRATION 6): a registered variant
    (registry.VARIANTS), a registered pseudo-count, a value of M1's grid for C3, a blend in (0, 1), and positive
    numbers for the costs and caps."""
    chosen = data["chosen"]
    grid = registry.PARAMETERS[registry.READING_ERROR].grid
    if not isinstance(chosen["variant"], str) or chosen["variant"] not in registry.VARIANTS:   # type first: a
        # value of another type is refused, never a crash (the probe's "chosen.variant an object")
        raise Refused(f"{NAME}: chosen.variant {chosen['variant']!r} is not one of {', '.join(registry.VARIANTS)}")
    if isinstance(chosen["pseudo_count"], bool) or not isinstance(chosen["pseudo_count"], int) or \
            chosen["pseudo_count"] not in PSEUDO_COUNTS:
        raise Refused(f"{NAME}: chosen.pseudo_count {chosen['pseudo_count']!r} is not one of {PSEUDO_COUNTS}")
    if isinstance(chosen["c3"], bool) or not isinstance(chosen["c3"], (int, float)) or chosen["c3"] not in grid:
        raise Refused(f"{NAME}: chosen.c3 {chosen['c3']!r} is not a grid value {grid}")
    blend = _number(chosen["blend"], "chosen.blend", positive=True)
    if not blend < 1:
        raise Refused(f"{NAME}: chosen.blend {blend} is not in (0, 1)")
    for family, seconds in data["cost"]["cpu_seconds_per_instance"].items():
        _number(seconds, f"cost.cpu_seconds_per_instance.{family}", positive=True)
    for key, value in data["caps"].items():
        _number(value, f"caps.{key}", positive=True)


def _result(rows: list, digest: str):
    found = [r for r in rows if r.get("event") == "result" and r.get("opens") == digest]
    if len(found) > 1:
        raise Refused(f"the look {str(digest)[:12]}... has more than one result line")
    if found and seal.line_digest(found[0]) != found[0].get("digest"):
        raise Refused(f"the result line of the look {str(digest)[:12]}... was altered after it was written")
    return found[0] if found else None


def _opens(rows: list, mechanism: str) -> list:
    return [r for r in rows if r.get("event") == "open" and r.get("mechanism") == mechanism
            and not stats.REPLICATION.search(str(r.get("look")))]


def check(repo, commit: str, look: str, mechanism: str, rows: list) -> dict:
    """Every check of the module docstring; returns what the look reads from the file."""
    data, raw = read(repo, commit)
    sha = hashlib.sha256(raw).hexdigest()
    # 2. the shape
    if set(data) != set(KEYS):
        missing, extra = sorted(set(KEYS) - set(data)), sorted(set(data) - set(KEYS))
        raise Refused(f"{NAME}: " + "; ".join(([f"lacks {', '.join(missing)}"] if missing else [])
                                              + ([f"has unknown {', '.join(extra)}"] if extra else [])))
    if data["schema"] != SCHEMA:
        raise Refused(f"{NAME}: the schema is {data['schema']!r}, not {SCHEMA!r}")
    if data["mechanism"] != MECHANISM or mechanism != MECHANISM:
        raise Refused(f"{NAME}: the mechanism is {data['mechanism']!r} and the look's {mechanism!r}; both must be "
                      f"{MECHANISM!r}")
    for key, form in NESTED.items():
        _shape(data[key], form, key)
    looks = None
    for key, form in PER_LOOK.items():
        if not isinstance(data[key], dict) or not data[key]:
            raise Refused(f"{NAME}: {key} holds no look")
        if looks is not None and set(data[key]) != looks:
            raise Refused(f"{NAME}: n, derivation and leak_audit do not name the same looks")
        looks = set(data[key])
        for name, entry in data[key].items():
            _shape(entry, form, f"{key}.{name}")
    if not isinstance(data["evidence"], dict) or not all(
            isinstance(p, str) and p.startswith(EVIDENCE_ROOT) and ".." not in p.split("/") and isinstance(v, str)
            and len(v) == 64 and all(ch in "0123456789abcdef" for ch in v) for p, v in data["evidence"].items()):
        raise Refused(f"{NAME}: evidence maps paths under {EVIDENCE_ROOT} to SHA-256 hex digests")
    _typed(data)
    # 3. fixed and sizes
    if not same(data["fixed"], FIXED):
        differ = sorted(k for k in set(FIXED) | set(data["fixed"]) if not same(data["fixed"].get(k), FIXED.get(k)))
        raise Refused(f"{NAME}: fixed is not PREREGISTRATION 7 ({', '.join(differ)})")
    if not same(data["sizes"], generator_sizes()):
        raise Refused(f"{NAME}: sizes {data['sizes']} are not the generator's {generator_sizes()}")
    # 4. the cap and every n
    cap = data["cap"]
    if isinstance(cap, bool) or not isinstance(cap, int) or cap % STEP or not MIN_N <= cap <= FIXED["ceiling"]:
        raise Refused(f"{NAME}: the cap {cap!r} is not a multiple of {STEP} from {MIN_N} to {FIXED['ceiling']}")
    for name, entry in data["n"].items():
        for family in ("B-mixed", "B-sparse"):
            _n(entry[family], f"n.{name}.{family}", cap)
    for name, entry in data["derivation"].items():
        for c in COMPARATORS:
            _number(entry["sigma"][c], f"derivation.{name}.sigma.{c}", positive=True)
        _number(entry["sigma_sparse"], f"derivation.{name}.sigma_sparse", positive=True)
    # 5 and 6. which look's entry, in which role, and n computed again
    earlier = None
    role, key = "first", look
    if stats.REPLICATION.search(look):
        role, key = "replication", stats.REPLICATION.sub("", look)
        base = [r for r in rows if r.get("event") == "open" and r.get("look") == key]
        earlier = _result(rows, base[-1].get("digest")) if base else None
        if earlier is None or earlier.get("verdict") != "supported":
            raise Refused(f"{look} repeats {key}, which has no result line reading \"supported\": a replication "
                          "follows a supported look only")
        if (earlier.get("pins") or {}).get("thresholds_sha256") != sha:
            raise Refused(f"{NAME} is not the file pinned by {key}'s result line: a replication keeps the thresholds "
                          "(PREREGISTRATION 9, Correction 4)")
    own = [r for r in _opens(rows, mechanism) if r.get("look") != key]
    if len(own) > 1:
        raise Refused(f"a third look at {mechanism}: {', '.join(str(r.get('look')) for r in own)} were opened before")
    if key not in data["n"]:
        raise Refused(f"{NAME} has no entry for {key}")
    entry, derivation = data["n"][key], data["derivation"][key]
    alpha = FIXED["alpha"]["replication"] if role == "replication" else None
    if not own:
        want_m = n_needed(derivation["sigma"], FIXED["alpha"]["first"])
        if want_m > cap:
            raise Refused(f"n_M by the formula is {want_m}, above the cap {cap}: no look may be opened (not testable "
                          "within this budget on this host)")
        want_s = min(cap, n_sparse_needed(derivation["sigma_sparse"], FIXED["alpha"]["first"]))
        alpha = alpha or FIXED["alpha"]["first"]
    else:
        first = own[-1]
        result = _result(rows, first.get("digest"))
        if result is None or result.get("verdict") not in SECOND_AFTER:
            raise Refused(f"a second look follows a first look that was inconclusive or void; {first.get('look')} is "
                          f"{'without a result (abandoned: unsupported)' if result is None else result.get('verdict')}")
        name = first.get("look")
        if name not in data["n"]:
            raise Refused(f"{NAME} has no entry for the first look {name}")
        if result["verdict"] == "inconclusive":            # Correction 41: no fallback to other spreads
            spreads = _first_spreads(repo, commit, data, result)
            if derivation["sigma"] != spreads:
                raise Refused(f"derivation.{key}.sigma is not the spreads recorded in {name}'s output file")
        elif derivation["sigma"] != data["derivation"][name]["sigma"]:
            raise Refused(f"after a void first look, derivation.{key}.sigma is the part-2 spreads, "
                          f"derivation.{name}.sigma")
        want_m = max(n_needed(derivation["sigma"], FIXED["alpha"]["second"]), data["n"][name]["B-mixed"])
        if want_m > cap:
            raise Refused(f"n_M of the second look by the formula is {want_m}, above the cap {cap}: no second look")
        if derivation["sigma_sparse"] != data["derivation"][name]["sigma_sparse"]:
            raise Refused(f"the second look's sigma_sparse is the first look's ({name})")
        want_s = data["n"][name]["B-sparse"]
        alpha = alpha or FIXED["alpha"]["second"]
        if role != "replication":
            role = "second"
            earlier = result
            _unchanged(repo, data, first, key)
    if entry != {"B-mixed": want_m, "B-sparse": want_s}:
        raise Refused(f"n.{key} is {entry}, not the formula's {{'B-mixed': {want_m}, 'B-sparse': {want_s}}} from "
                      "the recorded spreads")
    # 7. evidence and the leak audit's count
    for path, want in data["evidence"].items():
        got = seal._frozen(repo, commit, path)
        if got is None or hashlib.sha256(got).hexdigest() != want:
            raise Refused(f"the evidence file {path} is {'not in the freeze' if got is None else 'not the one hashed'}")
    audit = data["leak_audit"][key]
    counted = LEAK_AUDIT_FILE.format(key)
    if counted not in data["evidence"]:
        raise Refused(f"{NAME}: evidence does not name {counted}, the leak audit's count (Correction 40)")
    _leak_file(repo, commit, key, {"B-mixed": want_m, "B-sparse": want_s, **generator_sizes()}, audit)
    if role == "second" and audit["repeated"] is True:
        raise Refused(f"leak_audit.{key} says the generator leaked and was corrected: once a first look has been "
                      "opened the generator is not changed, so no further look is opened (Correction 39)")
    if not audit_allows(audit):
        raise Refused(f"leak_audit.{key} is {audit}: it does not allow a look by the rule of Correction 31 (at most "
                      f"{FIXED['audit_alarms_allowed']} false alarm in 100 clean sets at Z {FIXED['audit_z']}, or "
                      "the one recount after it)")
    return {"data": data, "sha256": sha, "key": key, "role": role, "alpha": alpha,
            "n": {"B-mixed": want_m, "B-sparse": want_s}, "sizes": draws.look_sizes(want_m, want_s),
            "audit_z": audit["z"], "earlier": earlier}


def _leak_file(repo, commit: str, key: str, sizes: Mapping, audit: Mapping) -> None:
    """EVALUATION_PLAN 10.3 (PREREGISTRATION, Corrections 40 and 42): the leak audit's evidence file of the look,
    checked: 1. read from the freeze, exactly the keys of 10.3 at every level; 2. its look and the look's sizes;
    3. one or two counts, the first at Z 4 from audit-00, a second from audit-100 at Z 5 (or 4 for a corrected
    generator), each of the 100 sets with the fixed names in order; 4. the last count's generator the freeze's (and
    the first's too unless the generator was corrected); 4b. numpy the version running here, which `seal open`
    records in the open line; 5. each count's alarms, untestable and repeated following from its sets; 6. the totals
    following from the counts; 7. the thresholds file's entry equal to the totals."""
    rel = LEAK_AUDIT_FILE.format(key)
    raw = seal._frozen(repo, commit, rel)
    try:
        data = seal.strict_json(raw if raw is not None else b"null")
    except ValueError as exc:
        raise Refused(f"{rel} is not JSON: {exc}") from None

    def keys(value, want, where):
        if not isinstance(value, dict) or set(value) != set(want):
            raise Refused(f"{rel}: {where} does not have exactly the keys {', '.join(want)} (EVALUATION_PLAN 10.3)")

    def number(value, where, whole=False):
        good = not isinstance(value, bool) and isinstance(value, int if whole else (int, float))
        if not good or (not whole and not math.isfinite(value)) or (whole and value < 0):
            raise Refused(f"{rel}: {where} is not a{' whole' if whole else ''} number")
    keys(data, LEAK_KEYS, "the file")
    if data["schema"] != LEAK_SCHEMA:
        raise Refused(f"{rel}: the schema is {data['schema']!r}, not {LEAK_SCHEMA!r}")
    if data["look"] != key or not same(data["sizes"], dict(sizes)):                                  # 2
        raise Refused(f"{rel}: its look and sizes are not {key}'s {dict(sizes)}")
    if data["numpy"] != seal.np.__version__:                                                        # 4b
        raise Refused(f"{rel}: the sets were drawn with numpy {data['numpy']!r}, not {seal.np.__version__}, the "
                      "version the open line records")
    counts = data["counts"]
    if not isinstance(counts, list) or len(counts) not in (1, 2):                                   # 3
        raise Refused(f"{rel}: counts holds the count and at most one recount")
    for i, count in enumerate(counts):
        where = ("the count", "the recount")[i]
        keys(count, COUNT_KEYS, where)
        start = (AUDIT_SETS, AUDIT_RECOUNT)[i][0]
        zs = (FIXED["audit_z"],) if i == 0 else (FIXED["audit_z_raised"], FIXED["audit_z"])
        if isinstance(count["z"], bool) or count["z"] not in zs or not same(count["first"], start):
            raise Refused(f"{rel}: {where} is at Z {count['z']!r} from {count['first']!r}, not at Z "
                          f"{' or '.join(map(str, zs))} from {start}")
        names = [AUDIT_LABEL.format(k) for k in range(start, start + FIXED["audit_sets"])]
        if not isinstance(count["sets"], list) or [s.get("name") if isinstance(s, dict) else None
                                                    for s in count["sets"]] != names:
            raise Refused(f"{rel}: {where} does not hold the {FIXED['audit_sets']} sets {names[0]} to {names[-1]} in "
                          "order")
        if not isinstance(count["generator"], dict) or not all(
                isinstance(v, str) and seal._HEX64.fullmatch(v) for v in count["generator"].values()):
            raise Refused(f"{rel}: {where}'s generator is not {{path: SHA-256}}")
        by: dict = {}
        for s in count["sets"]:
            keys(s, SET_KEYS, f"{where}'s set {s['name']}")
            if not isinstance(s["set_digest"], str) or not seal._HEX64.fullmatch(s["set_digest"]) \
                    or not isinstance(s["scope_tested"], bool) or not isinstance(s["alarms"], list):
                raise Refused(f"{rel}: {where}'s set {s['name']} is not a digest, a scope_tested and a list of alarms")
            for a in s["alarms"]:
                keys(a, ALARM_KEYS, f"an alarm of {s['name']}")
                if not all(isinstance(a[k], str) for k in ("level", "label", "predictor")):
                    raise Refused(f"{rel}: an alarm of {s['name']} does not name its level, label and predictor")
                number(a["skill"], f"an alarm's skill in {s['name']}")
                number(a["tolerance"], f"an alarm's tolerance in {s['name']}")
                by.setdefault((a["label"], a["predictor"]), set()).add(s["name"])
        want = {"alarms": sum(1 for s in count["sets"] if s["alarms"]),                                # 5
                "untestable": sum(1 for s in count["sets"] if not s["alarms"] and not s["scope_tested"]),
                "repeated": any(len(v) >= 2 for v in by.values())}
        if not all(same(count[k], v) for k, v in want.items()):
            raise Refused(f"{rel}: {where}'s alarms, untestable and repeated are not what its sets give {want}")
    generator = seal._generator_at(repo, commit)                                                    # 4
    corrected = len(counts) == 2 and counts[1]["z"] == FIXED["audit_z"]
    if counts[-1]["generator"] != generator or (not corrected and counts[0]["generator"] != generator):
        raise Refused(f"{rel}: the generator the sets were drawn with is not the freeze's")
    recount = counts[1] if len(counts) == 2 else None                                              # 6
    totals = {"alarms": counts[0]["alarms"], "untestable": counts[0]["untestable"],
              "repeated": counts[0]["repeated"], "z": counts[-1]["z"],
              "recount_alarms": recount["alarms"] if recount else None,
              "recount_untestable": recount["untestable"] if recount else None}
    if not same(data["totals"], totals):
        raise Refused(f"{rel}: its totals are not what its counts give {totals}")
    if not same(data["totals"], dict(audit)):                                                       # 7
        raise Refused(f"leak_audit.{key} is not the totals of {rel} (Correction 40)")


def _whole(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 0


def audit_allows(entry: Mapping) -> bool:
    """Check 7's leak-audit rule (EVALUATION_PLAN 10 step 7 and 10.1; PREREGISTRATION 8, Corrections 31 and 41). An
    entry with 2 or more untestable sets, counted or recounted, allows none. Of the others three allow a look: alarms
    + untestable at most 1, Z 4 and no recount; alarms + untestable 2 or more not repeating, Z 5 and recount_alarms +
    recount_untestable at most 1; alarms 2 or more repeating (a leak of the generator, corrected), Z 4 and the recount
    at most 1."""
    alarms, untestable, repeated, z = entry["alarms"], entry["untestable"], entry["repeated"], entry["z"]
    recount, recount_untestable = entry["recount_alarms"], entry["recount_untestable"]
    allowed = FIXED["audit_alarms_allowed"]
    if not _whole(alarms) or not _whole(untestable) or not isinstance(repeated, bool) or isinstance(z, bool) \
            or not isinstance(z, int):
        return False
    if untestable > allowed or (recount_untestable is not None and (not _whole(recount_untestable)
                                                                     or recount_untestable > allowed)):
        return False                     # Correction 41: 2 or more untestable sets, counted or recounted: no look
    if alarms + untestable <= allowed:
        return not repeated and z == FIXED["audit_z"] and recount is None and recount_untestable is None
    if not _whole(recount) or not _whole(recount_untestable) or recount + recount_untestable > allowed:
        return False
    if repeated:                         # a leak of the generator, corrected: its own alarms were 2 or more
        return alarms > allowed and z == FIXED["audit_z"]
    return z == FIXED["audit_z_raised"]


def _first_spreads(repo, commit: str, data: Mapping, result: Mapping) -> dict:
    """The spreads recorded in the first look's output file, which `evidence` names with the hash its result line
    gives (check 5, second look after an inconclusive first look)."""
    want = result.get("output_sha256")
    paths = [p for p, sha in data["evidence"].items() if sha == want]
    if not paths:
        raise Refused("the first look's output file is not named in evidence with its result line's output_sha256")
    raw = seal._frozen(repo, commit, paths[0])
    try:
        spreads = json.loads(raw)["spreads"] if raw is not None else None
    except (ValueError, KeyError, TypeError):
        spreads = None
    if not isinstance(spreads, dict) or set(spreads) != set(COMPARATORS) or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in spreads.values()):
        raise Refused(f"the first look's output file {paths[0]} records no spreads, and nothing replaces them "
                      "(Correction 41): no second look")
    return spreads


def _unchanged(repo, data: Mapping, first: Mapping, key: str) -> None:
    """Check 9 for a second look: the file equals the first look's except for the second look's added entries."""
    before, _ = read(repo, first["freeze_commit"])
    now = json.loads(json.dumps(data))
    for part in ("n", "derivation", "leak_audit"):
        now[part].pop(key, None)
    now["evidence"] = {p: h for p, h in now["evidence"].items() if p in before.get("evidence", {})}
    if now != before:
        differ = sorted(k for k in set(now) | set(before) if now.get(k) != before.get(k))
        raise Refused(f"the second look's {NAME} differs from the first look's outside its own entries "
                      f"({', '.join(differ)})")


__all__ = ["audit_allows", "COMPARATORS", "FIXED", "KEYS", "MECHANISM", "MIN_N", "NAME", "Refused", "SCHEMA", "STEP", "check",
           "generator_sizes", "margin_for", "n_needed", "n_sparse_needed", "read"]
