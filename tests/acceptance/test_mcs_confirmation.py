"""acceptance/mcs/confirmation.py: the confirmation file of EVALUATION_PLAN 10.2 (PREREGISTRATION 8, Corrections 30
and 32). Its shape; the set drawn again; the pins; the decision computed again at every step, with P1 counted only
when it is projected admissible at the look's sizes (n_M = n_S = 110 here, B-correct 120, B-homogeneous 20, the
small families 10 each: the table of PREREGISTRATION 8); the evidence; "go"; and the first look's file, byte for
byte, for a later look. The confirmation split is drawn once and kept (a pure function of the generator)."""
import copy
import hashlib
import json

import pytest
import test_mcs_thresholds
from test_mcs_thresholds import counted, document

from neuroscifi.acceptance.mcs import confirmation, seal, thresholds
from neuroscifi.acceptance.mcs.worlds import draws

PINS = {"product_sha256": {"neuroscifi/mcs/registry.py": "1" * 64}, "rule_sha256": "2" * 64}
MARGINS = thresholds.FIXED["margins"]
PASS = {"kind": "control", "estimate": 0.0, "lower": 0.0, "upper": 0.0, "margin": 0.0, "direction": "lower"}
_SPLIT: dict = {}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    return test_mcs_thresholds.repo.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture(autouse=True)
def kept_split(monkeypatch):
    real = draws.public_set

    def public_set(split, *, horizon=draws.MAX_HORIZON):
        if (split, horizon) not in _SPLIT:
            _SPLIT[(split, horizon)] = real(split, horizon=horizon)
        return _SPLIT[(split, horizon)]
    monkeypatch.setattr(draws, "public_set", public_set)


# The instances each P1 condition has in a look at n_M = n_S = 110 (PREREGISTRATION 8's table; B-correct 120,
# B-homogeneous 20, the nine small families 10 each).
INSTANCES = {"FA": 220, "Q": 220, "CW": 220, "R1": 220, "DD": 110, "REC": 110, "T": 110, "SP": 110, "MC": 120,
             "HOM": 20, "MIS": 90}


def figures(**change):
    """P1's confirmation entries written by hand, not through stats.projected_admissibility (the review's LOW: the
    tests' expected values are independent). Every sd is 0, so each projected bound is its estimate exactly; an
    entry is met when its bound is at least minus its margin, or when it has no estimate (Correction 39); FAMH's
    families are losses, met when no bound is above 0.01."""
    p1 = {c: {"estimate": 0.0, "sd": 0.0} for c in INSTANCES}
    p1.update(change)
    out = {}
    for c, f in p1.items():
        bound = f["estimate"]
        out[c] = {**f, "instances": INSTANCES[c], "bound": bound, "margin": MARGINS[c],
                  "met": bound is None or bound >= -MARGINS[c]}
    out["FAMH"] = {"families": {f: {"estimate": 0.0, "sd": 0.0, "bound": 0.0} for f in draws.SMALL_FAMILIES},
                   "margin": 0.01, "met": True}
    return out


def record(thresholds_sha, p1_figures=None, **change):
    p1 = p1_figures or figures()
    data = {"schema": confirmation.SCHEMA, "mechanism": "M1", "look": "M1-L1",
            "set_digest": draws.set_digest(draws.public_set("confirmation")), "sizes": confirmation.sizes(),
            "pins": {**copy.deepcopy(PINS), "thresholds_sha256": thresholds_sha},
            "controls": {"V1": PASS}, "headroom": {"estimate": 0.02, "lower": 0.012},
            "gains": {c: 0.01 for c in confirmation.GAINS},
            "p1": p1, "p1_counts": all(e["met"] for e in p1.values()), "decision": "go", "evidence": {}}
    data.update(change)
    return data


def check(repo, change=None, look="M1-L1", rows=(), p1_figures=None, extra=None, raw=None):
    doc = document()
    t_text = json.dumps(doc)
    t_sha = hashlib.sha256(t_text.encode()).hexdigest()
    data = record(t_sha, p1_figures)
    if change:
        change(data)
    commit = repo.commit({**counted(doc), thresholds.NAME: t_text.encode(),
                          confirmation.NAME: raw if raw is not None else json.dumps(data).encode(), **(extra or {})})
    checked = thresholds.check(repo.path, commit, "M1-L1", "M1", [])
    return confirmation.check(repo.path, commit, look, "M1", list(rows), checked, PINS)


def test_a_go_passes_and_its_hash_is_returned(repo):
    out = check(repo)
    assert out["data"]["decision"] == "go" and out["sha256"] == hashlib.sha256(
        (repo.path / confirmation.NAME).read_bytes()).hexdigest()
    # the instances of each P1 condition in the look: the table of PREREGISTRATION 8 at n_M = n_S = 110
    assert {c: out["data"]["p1"][c]["instances"] for c in confirmation.P1_CONDITIONS[:-1]} == {
        "FA": 220, "Q": 220, "CW": 220, "R1": 220, "DD": 110, "REC": 110, "T": 110, "SP": 110, "MC": 120, "HOM": 20,
        "MIS": 90}
    assert confirmation.sizes() == {"B-mixed": 20, "B-sparse": 20, "B-correct": 10, "B-homogeneous": 10, "small": 10}


def bend(path, value):
    def change(data):
        where = data
        for key in path[:-1]:
            where = where[key]
        where[path[-1]] = value
    return change


@pytest.mark.parametrize("change, words", [
    (lambda d: d.pop("evidence"), "lacks evidence"),
    (lambda d: d.update(extra=1), "has unknown extra"),
    (lambda d: d["p1"]["SP"].pop("bound"), "p1.SP lacks bound"),
    (lambda d: d["p1"]["FAMH"]["families"]["B-burst"].update(n=10), "has unknown n"),
    (bend(("schema",), "neuroscifi/mcs/confirmation/v0"), "the schema or the mechanism"),
    (bend(("mechanism",), "M2"), "the schema or the mechanism"),
    (bend(("look",), "M1-L2"), "not the first look"),
    (bend(("sizes", "small"), 5), "not the confirmation split's"),
    (bend(("set_digest",), "0" * 64), "not the confirmation split drawn again"),
    (bend(("pins", "rule_sha256"), "3" * 64), "pinned product files or rule"),
    (bend(("pins", "product_sha256"), {}), "pinned product files or rule"),
    (bend(("pins", "thresholds_sha256"), "4" * 64), "pinned thresholds file"),
    (bend(("controls",), {"V1": {**PASS, "upper": 0.5}}), "does not follow from the figures \\('no look'\\)"),
    # Correction 40 (the review's MEDIUM): each control at its registered margin, never a margin of its own
    (bend(("controls",), {"V1": {**PASS, "estimate": 3.0, "lower": 3.0, "upper": 3.0, "margin": 5.0}}),
     "the control V1 has margin 5.0, the thresholds file's is 0.0"),
    (bend(("controls",), {"V4-headroom": {**PASS, "estimate": 0.02, "lower": 0.012, "upper": 0.03, "margin": 0.0,
                                          "direction": "higher"}}),
     "the control V4-headroom has margin 0.0, the thresholds file's is 0.01"),
    (bend(("controls",), {"V1": {**PASS, "margin": True}}), "the control V1 has margin True"),
    # FAMH is over the nine small families (the review's MEDIUM)
    (bend(("p1", "FAMH", "families"), {}), "is not one entry for each of the nine small families"),
    (lambda d: d["p1"]["FAMH"]["families"].update(
        {"B-other": d["p1"]["FAMH"]["families"].pop("B-burst")}), "is not one entry for each of the nine"),
    (lambda d: [d["p1"]["FAMH"]["families"].pop(f) for f in draws.SMALL_FAMILIES[3:]],
     "is not one entry for each of the nine"),
    (bend(("controls",), {}), "does not follow from the figures \\('no look'\\)"),     # no control: none passes
    (bend(("headroom", "lower"), 0.0099), "does not follow from the figures \\('no look'\\)"),
    (bend(("gains", "W"), 0.0024), "does not follow from the figures \\('no look'\\)"),   # below delta / 2 = 0.0025
    (bend(("p1", "MC", "instances"), 40), "p1.MC is not what its figures give \\(instances 120"),
    (bend(("p1", "SP", "margin"), 0.003), "p1.SP is not what its figures give"),
    (bend(("p1", "DD", "bound"), -0.5), "p1.DD is not what its figures give"),
    (bend(("p1", "Q", "met"), False), "p1.Q is not what its figures give"),
    (bend(("p1", "FAMH", "met"), False), "p1.FAMH is not what its figures give"),
    (bend(("p1_counts",), False), "p1_counts is False"),
    (bend(("evidence",), {"docs/quality/evidence/x.json": "0" * 64}), "not in the freeze"),
])
def test_a_file_that_is_not_as_10_2_requires_is_refused(repo, change, words):
    with pytest.raises(seal.Refused, match=words):
        check(repo, change)


def test_a_no_look_that_follows_from_the_figures_is_refused_as_no_look(repo):
    def low(d):
        d["gains"]["C3"], d["decision"] = 0.002, "no look"
    with pytest.raises(seal.Refused, match="reads 'no look': no look"):
        check(repo, low)


def test_p1s_gain_counts_only_when_p1_is_projected_admissible(repo):
    # SP: an estimate of -0.003 (sd 0, so the bound is -0.003) is beyond the margin 0.002: P1 does not count, so its
    # small gain does not stop the look
    weak = figures(SP={"estimate": -0.003, "sd": 0.0})
    out = check(repo, bend(("gains", "P1"), -0.01), p1_figures=weak)
    assert out["data"]["p1_counts"] is False and out["data"]["p1"]["SP"]["met"] is False
    # when P1 counts, the same gain makes the decision "no look"
    with pytest.raises(seal.Refused, match="does not follow from the figures \\('no look'\\)"):
        check(repo, bend(("gains", "P1"), -0.01))
    # a condition with no estimate on the confirmation split counts as met
    out = check(repo, p1_figures=figures(MIS={"estimate": None, "sd": None}))
    assert out["data"]["p1"]["MIS"]["met"] is True and out["data"]["p1_counts"] is True


def test_an_evidence_file_is_checked_by_its_hash(repo):
    named = bend(("evidence",), {"docs/quality/evidence/conf.json": hashlib.sha256(b"{}").hexdigest()})
    assert check(repo, named, extra={"docs/quality/evidence/conf.json": b"{}"})["data"]["decision"] == "go"
    with pytest.raises(seal.Refused, match="not the one hashed"):
        check(repo, named, extra={"docs/quality/evidence/conf.json": b"{ }"})


def test_a_file_that_begins_with_a_byte_order_mark_is_refused(repo):
    """PREREGISTRATION, Correction 42."""
    doc = document()
    t_sha = hashlib.sha256(json.dumps(doc).encode()).hexdigest()
    with pytest.raises(seal.Refused, match="byte-order mark"):
        check(repo, raw=seal.BOM + json.dumps(record(t_sha)).encode())


def test_the_headroom_control_passes_at_its_own_margin(repo):
    """V4-headroom carries fixed.headroom (Correction 40) and passes when its lower bound is above it."""
    headroom = {"kind": "control", "estimate": 0.02, "lower": 0.012, "upper": 0.03, "margin": 0.010,
                "direction": "higher"}
    assert check(repo, bend(("controls",), {"V1": PASS, "V4-headroom": headroom}))["data"]["decision"] == "go"


def test_the_file_is_read_from_the_freeze(repo):
    doc = document()
    commit = repo.commit({**counted(doc), thresholds.NAME: json.dumps(doc).encode()})
    checked = thresholds.check(repo.path, commit, "M1-L1", "M1", [])
    with pytest.raises(seal.Refused, match="mcs_confirmation.json is not in the freeze commit"):
        confirmation.check(repo.path, commit, "M1-L1", "M1", [], checked, PINS)
    for raw, words in ((b"{x", "is not JSON"), (b"[]", "not one JSON object")):
        with pytest.raises(seal.Refused, match=words):
            check(repo, raw=raw)


def test_a_later_look_needs_the_first_looks_file_and_is_checked_against_the_first_looks_freeze(repo, monkeypatch):
    """EVALUATION_PLAN 10.2 step 8, Correction 39: byte for byte the first look's file; steps 3 to 6 against the
    first look's freeze and its thresholds entries (so a second look with another n is not blocked), and the
    decision not taken again. The freeze's pins are final.pins_at's (tested with the look tool); here they are the
    first look's recorded ones."""
    from neuroscifi.acceptance.mcs import final
    monkeypatch.setattr(final, "pins_at", lambda repo_, commit, sha, running=True: {**PINS, "thresholds_sha256": sha})
    first = check(repo)
    freeze = subprocess_rev(repo)
    opened = {"event": "open", "look": "M1-L1", "mechanism": "M1", "freeze_commit": freeze,
              "confirmation_sha256": first["sha256"]}
    raw = (repo.path / confirmation.NAME).read_bytes()
    later = document()
    later["n"]["M1-L2"] = {"B-mixed": 140, "B-sparse": 110}       # another n than the first look's 110
    later["derivation"]["M1-L2"] = later["derivation"]["M1-L1"]
    later["leak_audit"]["M1-L2"] = later["leak_audit"]["M1-L1"]
    commit = repo.commit({**counted(later), thresholds.NAME: json.dumps(later).encode(), confirmation.NAME: raw})
    # the second look's own thresholds result is not read: the file is judged at the first look's freeze
    out = confirmation.check(repo.path, commit, "M1-L2", "M1", [opened], None, PINS)
    assert out["sha256"] == first["sha256"]
    commit = repo.commit({confirmation.NAME: raw + b" "})
    with pytest.raises(seal.Refused, match="not the file M1-L1's open line pinned"):
        confirmation.check(repo.path, commit, "M1-L2", "M1", [opened], None, PINS)


def subprocess_rev(repo):
    import subprocess
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo.path, check=True, capture_output=True,
                          text=True).stdout.strip()


def test_a_later_look_is_not_decided_again_even_when_the_judging_code_changed(repo, monkeypatch):
    """The reviewer's kill-mutant test (rv_look/test_kill_mutant.py): after a void, a harness repair may change the
    code that judges the controls (ARCHITECTURE 16.6); the second look still opens, because the first look's
    decision is not taken again (Correction 39)."""
    from neuroscifi.acceptance.mcs import final
    monkeypatch.setattr(final, "pins_at", lambda repo_, commit, sha, running=True: {**PINS, "thresholds_sha256": sha})
    first = check(repo)
    opened = {"event": "open", "look": "M1-L1", "mechanism": "M1", "freeze_commit": subprocess_rev(repo),
              "confirmation_sha256": first["sha256"]}
    raw = (repo.path / confirmation.NAME).read_bytes()
    later = document()
    later["n"]["M1-L2"] = {"B-mixed": 140, "B-sparse": 110}
    later["derivation"]["M1-L2"] = later["derivation"]["M1-L1"]
    later["leak_audit"]["M1-L2"] = later["leak_audit"]["M1-L1"]
    commit = repo.commit({**counted(later), thresholds.NAME: json.dumps(later).encode(), confirmation.NAME: raw})
    monkeypatch.setattr(confirmation, "_passes", lambda name, cond: False)     # the repaired code judges stricter
    assert confirmation.check(repo.path, commit, "M1-L2", "M1", [opened], None, PINS)["sha256"] == first["sha256"]
