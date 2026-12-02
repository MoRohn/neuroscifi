"""The confirmation file, `docs/quality/evidence/mcs_confirmation.json` (EVALUATION_PLAN 10 step 8 and 10.2;
PREREGISTRATION 8, Corrections 30 and 32): the go or no-go's figures and decision, written by the confirmation run
and committed in the freeze. `seal open` runs check() before it writes an open line and pins the file's hash in the
line (`confirmation_sha256`); `seal verify` compares that hash again.

check(repo, commit, look, mechanism, rows, checked, pins) refuses (seal.Refused, with a sentence saying what is
wrong):
  1. a file that is not in the freeze commit (read through git);
  2. a file that begins with a UTF-8 byte-order mark (Correction 42), that is not one JSON object, that has a key
     missing or a key not listed in 10.2 (control names, family names and evidence paths excepted), or whose schema
     or mechanism is not SCHEMA / thresholds.MECHANISM and the look's, or whose look is not the first look's name;
  3. a set digest or sizes that are not those of the confirmation split drawn again (draws.public_set);
  4. pins that are not the freeze's product and rule hashes, or a thresholds hash that is not the file the first
     look is opened under;
  5. a control whose margin is not the thresholds file's (thresholds.margin_for: fixed.headroom for V4-headroom, 0
     for every other; Correction 40), FAMH's families not exactly the nine small families, and a decision that does
     not follow from the figures at every step: every control passes, judged as rule.py judges a control (no
     control: none passes); headroom.lower at least the thresholds file's headroom; for each of P1's
     conditions the look's instance count, the projected bound, the file's margin and whether it is met
     (stats.projected_admissibility; a bound agrees within REL / ABS); p1_counts; the smallest gain over C1, C3, P2
     and W, and P1 when it counts, at least delta / 2; decision GO when all hold and NO_LOOK otherwise;
  6. an evidence file that is not in the freeze with its recorded hash;
  7. a decision that is not GO.
  8. For a second look and for a replication: a file that is not, byte for byte, the one the first look's open line
     pinned (the confirmation is run once); and steps 3 to 6 are checked against the FIRST look's freeze and its
     entries of the thresholds file, and the decision is not taken again (Correction 39).
It returns {"sha256", "data"}.

The figures are taken as recorded: the tool cannot check that they were measured honestly, only that the decision
follows from them and that the files they came from are the hashed ones. P1's estimates are oriented so that a larger
value is better for P1 (rule.py's direction "higher"), FAMH's are losses (stats.projected_admissibility).
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import math

from . import final, rule, seal, stats, thresholds
from .worlds import draws

NAME = "docs/quality/evidence/mcs_confirmation.json"
SCHEMA = "neuroscifi/mcs/confirmation/v1"
KEYS = ("schema", "mechanism", "look", "set_digest", "sizes", "pins", "controls", "headroom", "gains", "p1",
        "p1_counts", "decision", "evidence")
PINS = ("product_sha256", "rule_sha256", "thresholds_sha256")
P1_ENTRY = ("estimate", "sd", "instances", "bound", "margin", "met")
FAMILY_ENTRY = ("estimate", "sd", "bound")
P1_CONDITIONS = ("FA", "DD", "REC", "Q", "CW", "R1", "SP", "MC", "HOM", "T", "MIS", "FAMH")   # PREREGISTRATION 4
GAINS = ("C1", "C3", "P2", "W", "P1")
GO, NO_LOOK = "go", "no look"
REL, ABS = 1e-9, 1e-12           # a recorded bound agrees with the one computed again within these

Refused = seal.Refused


def sizes() -> dict:
    """The confirmation split's sizes in the file's form (draws.PUBLIC_SIZES; the small families at one size)."""
    split = draws.PUBLIC_SIZES["confirmation"]
    small = {split.get(f, 0) for f in draws.SMALL_FAMILIES}
    return {"B-mixed": split["B-mixed"], "B-sparse": split["B-sparse"], "B-correct": split["B-correct"],
            "B-homogeneous": split["B-homogeneous"], "small": small.pop() if len(small) == 1 else sorted(small)}


def _keys(value, keys, where: str) -> None:
    if not isinstance(value, dict) or set(value) != set(keys):
        have = set(value) if isinstance(value, dict) else set()
        missing, extra = sorted(set(keys) - have), sorted(have - set(keys))
        raise Refused(f"{NAME}: {where} " + "; ".join(
            ([f"lacks {', '.join(missing)}"] if missing else []) + ([f"has unknown {', '.join(extra)}"] if extra else [])
            or ["is not an object"]))


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return (isinstance(a, (int, float)) and not isinstance(a, bool)
            and math.isclose(float(a), float(b), rel_tol=REL, abs_tol=ABS))


def _passes(name: str, cond) -> bool:
    try:
        c = rule._check(name, cond)
    except rule.Malformed:
        return False
    return c["kind"] == "control" and rule._within(c)


def check(repo, commit: str, look: str, mechanism: str, rows: list, checked: Mapping, pins: Mapping) -> dict:
    """Every check of the module docstring. `checked`: thresholds.check's result for this look; `pins`: the
    freeze's pins (final.pins_at); `rows`: the ledger's lines so far."""
    raw = seal._frozen(repo, commit, NAME)
    if raw is None:
        raise Refused(f"{NAME} is not in the freeze commit {commit[:12]}: the go or no-go is recorded before a look "
                      "(Correction 32)")
    sha = hashlib.sha256(raw).hexdigest()
    earlier = [r for r in rows if r.get("event") == "open" and r.get("mechanism") == mechanism]
    if earlier:                               # 8. a second look or a replication: the first look's file
        first = earlier[0]
        if sha != first.get("confirmation_sha256"):
            raise Refused(f"{NAME} is not the file {first.get('look')}'s open line pinned: the confirmation is run "
                          "once")
        before = rows[:next(i for i, r in enumerate(rows) if r is first)]
        first_checked = thresholds.check(repo, first["freeze_commit"], first["look"], mechanism, before)
        first_pins = final.pins_at(repo, first["freeze_commit"], first_checked["sha256"], running=False)
        return _judge(repo, first["freeze_commit"], first["look"], mechanism, raw, sha, first_checked, first_pins,
                      decide=False)
    return _judge(repo, commit, look, mechanism, raw, sha, checked, pins, decide=True)


def _judge(repo, commit: str, look: str, mechanism: str, raw: bytes, sha: str, checked: Mapping, pins: Mapping, *,
           decide: bool) -> dict:
    """Steps 2 to 7 against this freeze and these thresholds entries; without `decide`, steps 5 (the go or no-go
    itself) and 7 are not taken again."""
    try:
        data = seal.strict_json(raw)
    except ValueError as exc:
        raise Refused(f"{NAME} is not JSON: {exc}") from None
    if not isinstance(data, dict):
        raise Refused(f"{NAME} is not one JSON object")
    # 2. the shape
    _keys(data, KEYS, "the file")
    if data["schema"] != SCHEMA or data["mechanism"] != thresholds.MECHANISM or mechanism != thresholds.MECHANISM:
        raise Refused(f"{NAME}: the schema or the mechanism is not {SCHEMA!r} / {thresholds.MECHANISM!r}")
    if data["look"] != look:
        raise Refused(f"{NAME} is for {data['look']!r}, not the first look {look!r}")
    _keys(data["sizes"], ("B-mixed", "B-sparse", "B-correct", "B-homogeneous", "small"), "sizes")
    _keys(data["pins"], PINS, "pins")
    _keys(data["headroom"], ("estimate", "lower"), "headroom")
    _keys(data["gains"], GAINS, "gains")
    _keys(data["p1"], P1_CONDITIONS, "p1")
    for name in P1_CONDITIONS[:-1]:
        _keys(data["p1"][name], P1_ENTRY, f"p1.{name}")
    _keys(data["p1"]["FAMH"], ("families", "margin", "met"), "p1.FAMH")
    if not isinstance(data["p1"]["FAMH"]["families"], dict) or set(data["p1"]["FAMH"]["families"]) != set(
            draws.SMALL_FAMILIES):
        raise Refused(f"{NAME}: p1.FAMH.families is not one entry for each of the nine small families "
                      f"({', '.join(draws.SMALL_FAMILIES)}): FAMH is over the nine (PREREGISTRATION 4, Correction 40)")
    for family, entry in data["p1"]["FAMH"]["families"].items():
        _keys(entry, FAMILY_ENTRY, f"p1.FAMH.families.{family}")
    if not isinstance(data["controls"], dict) or not isinstance(data["evidence"], dict):
        raise Refused(f"{NAME}: controls and evidence are objects")
    # 3. the set, drawn again
    if data["sizes"] != sizes():
        raise Refused(f"{NAME}: sizes {data['sizes']} are not the confirmation split's {sizes()}")
    if data["set_digest"] != draws.set_digest(draws.public_set("confirmation")):
        raise Refused(f"{NAME}: set_digest is not the confirmation split drawn again")
    # 4. the pins
    if (data["pins"]["product_sha256"], data["pins"]["rule_sha256"]) != (pins["product_sha256"], pins["rule_sha256"]):
        raise Refused(f"{NAME}: the pinned product files or rule are not the freeze's")
    if data["pins"]["thresholds_sha256"] != checked["sha256"]:
        raise Refused(f"{NAME}: the pinned thresholds file is not the one the look is opened under")
    # 5. the decision, computed again; each control at its registered margin first (Correction 40: fixed.headroom
    # for V4-headroom, 0 for every other), as the look tool holds the harness's controls
    fixed = checked["data"]["fixed"]
    for name, cond in data["controls"].items():
        want = thresholds.margin_for(checked["data"], name, "control")
        margin = cond.get("margin") if isinstance(cond, Mapping) else None
        if isinstance(margin, bool) or not isinstance(margin, (int, float)) or margin != want:
            raise Refused(f"{NAME}: the control {name} has margin {margin!r}, the thresholds file's is {want!r}")
    controls = bool(data["controls"]) and all(_passes(n, c) for n, c in data["controls"].items())
    headroom = data["headroom"]["lower"]
    if isinstance(headroom, bool) or not isinstance(headroom, (int, float)):
        raise Refused(f"{NAME}: headroom.lower is not a number")
    margins = {c: fixed["margins"][c] for c in P1_CONDITIONS[:-1]}
    n = checked["n"]
    look_sizes = checked["sizes"]
    small = {look_sizes[f] for f in draws.SMALL_FAMILIES}
    counts = stats.p1_instances(n["B-mixed"], n["B-sparse"], b_correct=look_sizes["B-correct"],
                                b_homogeneous=look_sizes["B-homogeneous"], small=small.pop(),
                                small_families=len(draws.SMALL_FAMILIES))
    try:
        again = stats.projected_admissibility(
            {**{c: {"estimate": data["p1"][c]["estimate"], "sd": data["p1"][c]["sd"]} for c in P1_CONDITIONS[:-1]},
             "FAMH": {"families": {f: {"estimate": e["estimate"], "sd": e["sd"]}
                                   for f, e in data["p1"]["FAMH"]["families"].items()}}},
            margins, counts, fixed["famh"])
    except (ValueError, TypeError) as exc:
        raise Refused(f"{NAME}: P1's figures cannot be projected ({exc})") from None
    for name in P1_CONDITIONS[:-1]:
        got, want = data["p1"][name], again[name]
        if (got["instances"] != want["instances"] or got["margin"] != want["margin"] or got["met"] is not want["met"]
                or not _close(got["bound"], want["bound"])):
            raise Refused(f"{NAME}: p1.{name} is not what its figures give (instances {want['instances']}, margin "
                          f"{want['margin']}, bound {want['bound']}, met {want['met']})")
    famh = data["p1"]["FAMH"]
    if famh["margin"] != fixed["famh"] or famh["met"] is not again["FAMH"]["met"] or not all(
            _close(e["bound"], again["FAMH"]["families"][f]["bound"]) for f, e in famh["families"].items()):
        raise Refused(f"{NAME}: p1.FAMH is not what its figures give (met {again['FAMH']['met']})")
    if data["p1_counts"] is not again["counts"]:
        raise Refused(f"{NAME}: p1_counts is {data['p1_counts']!r}, the figures give {again['counts']}")
    gains = [data["gains"][c] for c in GAINS[:-1]] + ([data["gains"]["P1"]] if again["counts"] else [])
    if not all(isinstance(g, (int, float)) and not isinstance(g, bool) for g in gains):
        raise Refused(f"{NAME}: a gain is not a number")
    go = controls and headroom >= fixed["headroom"] and min(gains) >= fixed["delta"] / 2
    if decide and data["decision"] != (GO if go else NO_LOOK):
        raise Refused(f"{NAME}: the decision {data['decision']!r} does not follow from the figures "
                      f"({GO if go else NO_LOOK!r})")
    # 6. evidence
    for path, want in data["evidence"].items():
        got = seal._frozen(repo, commit, path)
        if got is None or hashlib.sha256(got).hexdigest() != want:
            raise Refused(f"the evidence file {path} is {'not in the freeze' if got is None else 'not the one hashed'}")
    # 7. go
    if decide and data["decision"] != GO:
        raise Refused(f"{NAME} reads {data['decision']!r}: no look (Correction 32)")
    return {"sha256": sha, "data": data}


__all__ = ["GO", "KEYS", "NAME", "NO_LOOK", "Refused", "SCHEMA", "check", "sizes"]
