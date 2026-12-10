"""acceptance/learning/{splits,worlds}.py: the RECURSIVE-1 evaluator worlds (spec 11, 15.1 to 15.3, 15.13, 16).

Purity, the prefix property and determinism across processes; lives stratified over their index; the truth following
the product's hidden model; soundness (every development epoch sound, unsound ones refused); the leak audit passing on
development and catching planted leaks; digests and signatures distinct, the signature's invariances; sealed domains
refusing without a seed; no MCS or Sleep seed reachable; the held-out sub-families' novelty and L-report's
disjointness from every L-reading structure; the hand-checked reveal and owner cases; the unchanged product's run;
measurement only."""
import ast
from collections import Counter
import copy
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import pytest

from neuroscifi import background
from neuroscifi.acceptance.learning import splits
from neuroscifi.acceptance.learning import worlds as W
from neuroscifi.acceptance.learning.splits import Domain, DomainError
from neuroscifi.acceptance.mcs import seal
from neuroscifi.acceptance.mcs.worlds import draws, streams

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "neuroscifi" / "acceptance" / "learning"
ALL = [(f, s) for f in W.FAMILIES for s in W.SUB_FAMILIES[f]]
DAY = W.DAY


@pytest.fixture(scope="module")
def dev_lives():
    return W.lives("development", 80)


@pytest.fixture(scope="module")
def dev_worlds(dev_lives):
    return [W.epoch(lf, f, s, i) for lf in dev_lives for i, (f, s) in enumerate(ALL)]


def _owner_life(lf, answers=1.0, truthful=1.0, delay=(0, 0)):
    return dict(lf, params=dict(lf["params"], owner_answers=answers, owner_truthful=truthful, owner_delay=list(delay)))


def _first(dev_worlds, sub, pred=lambda w: True):
    return next(w for w in dev_worlds if w.sub_family == sub and pred(w))


# ---- purity, prefix, determinism ----------------------------------------------------------------------------------

def test_an_epoch_is_pure_data_with_a_canonical_digest(dev_lives):
    lf = dev_lives[3]
    for i, (f, s) in enumerate(ALL):
        a, b = W.epoch(lf, f, s, i), W.epoch(lf, f, s, i)
        assert W.digest(a) == W.digest(b)
        assert W.digest(W.from_canonical(W.canonical(a))) == W.digest(a)
        before = W.digest(a)
        W.reveal(a, 2, [(1, 1)])
        W.owner_response(a, "calibrate", "mechanism", 5)
        W.signature(a)
        W.soundness(a)
        assert W.digest(a) == before                      # reading it changes nothing
    assert W.digest(W.epoch(lf, "L-reading", "control", 0)) != W.digest(W.epoch(lf, "L-reading", "control", 1))


def test_editing_the_life_does_not_change_an_epoch(dev_lives):
    lf = copy.deepcopy(dev_lives[3])
    w = W.epoch(lf, "L-reading", "sensor_offset", 0)
    before = W.digest(w)
    assert w.truth["life_params"] == lf["params"] and w.truth["life_params"] is not lf["params"]
    lf["params"]["camera_hazard"] = 0.5
    lf["params"]["owner_delay"][0] = 99
    lf["params"]["owner_delay"].append(7)
    assert W.digest(w) == before
    assert w.truth["life_params"] == dev_lives[3]["params"]


@pytest.mark.parametrize("family,sub", ALL)
def test_the_prefix_property(dev_lives, family, sub):
    for index in (11, 0, 23, 47, 66):                  # 30 days cut to 15, on five lives: readings and held both
        lf = dev_lives[index]
        thirty, fifteen = W.epoch(lf, family, sub, 4, horizon=30), W.epoch(lf, family, sub, 4)
        cut = thirty.prefix(15)
        assert cut.readings == fifteen.readings and cut.held == fifteen.held
        assert W.digest(cut) == W.digest(fifteen)
        assert len(thirty.held["references"]) == len(thirty.held["missing"]) == 30
    lf = dev_lives[11]
    full = W.epoch(lf, family, sub, 4, horizon=W.MAX_HORIZON)
    fifteen = W.epoch(lf, family, sub, 4)
    assert W.digest(full.prefix(15)) == W.digest(fifteen)
    assert W.digest(full.prefix(30)) == W.digest(W.epoch(lf, family, sub, 4, horizon=30))
    for h in (1, 7, 14):
        short = W.epoch(lf, family, sub, 4, horizon=h)
        assert W.digest(fifteen.prefix(h)) == W.digest(short)
        assert all(r["cycle"] <= h for r in short.readings) and len(short.held["references"]) == h
    with pytest.raises(ValueError):
        fifteen.prefix(16)


def test_determinism_across_processes():
    code = ("from neuroscifi.acceptance.learning import worlds as W\n"
            "lf = W.lives('development', 3)[2]\n"
            "print(W.digest(W.epoch(lf, 'L-reading', 'paired_flip', 5)), "
            "W.digest(W.epoch(lf, 'L-report', 'relay_stale', 1)), W.schedule(lf, 6))\n")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONHASHSEED": "4242"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout
    lf = W.lives("development", 3)[2]
    here = (f"{W.digest(W.epoch(lf, 'L-reading', 'paired_flip', 5))} "
            f"{W.digest(W.epoch(lf, 'L-report', 'relay_stale', 1))} {W.schedule(lf, 6)}")
    assert out.strip() == here


# ---- lives --------------------------------------------------------------------------------------------------------

def test_lives_are_stratified_and_inside_their_ranges(dev_lives):
    forty = dev_lives[:40]
    for name in W.LIFE_RANGES:
        draws_ = [u for lf in forty for u in (lf["positions"][name] if name in ("owner_delay",)
                                              else [lf["positions"][name]])]
        per = Counter(min(9, int(u * 10)) for u in draws_)
        assert all(per[t] == len(draws_) // 10 for t in range(10)), (name, per)
    for lf in dev_lives:
        W.check_life(lf)
        assert "cost" not in " ".join(lf["params"])           # the cost vector is crossed by the run (16.6)
    assert W.life(Domain.public("development"), 57) == dev_lives[57]     # a life does not depend on how many
    bad = dict(dev_lives[0], params=dict(dev_lives[0]["params"], camera_hazard=0.5))
    with pytest.raises(ValueError, match="camera_hazard"):
        W.epoch(bad, "L-reading", "control", 0)


def test_the_mix_is_the_lifes_own(dev_lives):
    for lf in dev_lives[:20]:
        shares = W.mix(lf)
        assert set(shares) == set(W.EXPERIENCE) and abs(sum(shares.values()) - 1) < 1e-12
        assert all(v > 0 for v in shares.values())
        assert W.schedule(lf, 10)[:6] == W.schedule(lf, 6)
        assert set(W.schedule(lf, 6)) <= set(W.EXPERIENCE)
    lo = {k: v[0] for k, v in W.LIFE_RANGES.items() if k.endswith(("hazard", "missing"))}
    hi = {k: v[1] for k, v in W.LIFE_RANGES.items() if k.endswith(("hazard", "missing"))}
    quiet, busy = (dict(dev_lives[0], params=dict(dev_lives[0]["params"], **p)) for p in (lo, hi))
    # at the lower ends: a = 0.002 x 3.5 x 15 = 0.105, b = 0.105, m = 0.015, r = 0, so control = 1 / (1 + 0.105 +
    # 3 x 0.0525 + 0.105^2 / 2 + 0.015 + 0.105) = 0.7205; at the upper ends a = 4.2 and two_cameras alone weighs 8.82
    assert abs(W.mix(quiet)["control"] - 1 / (1 + 0.105 + 3 * 0.0525 + 0.105 ** 2 / 2 + 0.015 + 0.105)) < 1e-9
    assert W.mix(quiet)["tool_failure"] == 0 and W.mix(busy)["control"] < 0.06
    assert W.known_changes("control") == 0 and W.known_changes("paired_flip") == 2
    assert W.known_changes("gradual_ramp") == 0 and W.known_changes("convention_flip") == 0


# ---- the truth follows the product's hidden model; soundness ------------------------------------------------------

SWITCHES = {      # per sub-family: (switches of the changed roots, switches of every other scored root)
    "sensor_offset": ([1], 0), "mechanism_change": ([], 1), "paired_flip": ([2], 0), "noise_burst": ([0], 0),
    "gradual_ramp": ([1], 0), "two_cameras": ([1, 1], 0), "dormant_change": ([1], 0), "control": ([], 0),
    "tool_failure": ([1], 0), "no_reference": ([1], 0), "mechanism_masked": ([0], 1), "burst_masked": ([1], 0),
    "convention_flip": ([1], 0), "relay_stale": ([1], 0), "partner_world_change": ([], 1), "report_control": ([], 0),
}


def test_every_development_epoch_is_sound_and_carries_its_structure(dev_worlds):
    for w in dev_worlds:
        assert W.soundness(w) == [], (w.sub_family, w.truth["life"])
        planted = Counter((c["kind"], c["factor"]) for c in w.truth["change_points"])
        planted += Counter((f["kind"], f["factor"]) for f in w.truth["faults"])
        assert planted == Counter(W.STRUCTURES[w.sub_family][1]), w.sub_family
        channels = {s["channel"] for s in w.surface["scopes"]}
        assert channels == ({"camera", "reference"} if w.family == "L-reading" else {"word", "reference"})
        assert 2 <= sum(s["channel"] == "reference" for s in w.surface["scopes"]) <= 3


def test_the_truth_follows_the_hidden_model(dev_worlds):
    for w in dev_worlds[:400]:
        rel = w.truth["relations"]
        switches = {root: sum(a != b for a, b in zip(v, v[1:])) for root, v in rel.items()}
        targets = [f["root"] for f in w.truth["faults"] if f["kind"] == "burst"] if w.sub_family == "noise_burst" \
            else [c["root"] for c in w.truth["change_points"] if c["root"] and c["kind"] != "flip_back"]
        changed, others = SWITCHES[w.sub_family]
        assert sorted(switches[r] for r in targets) == sorted(changed), w.sub_family
        assert all(n == others for r, n in switches.items() if r not in targets), w.sub_family
        for r, t in zip(w.readings, w.truth["per_reading"]):
            if t["state"] == "burst":
                assert t["theta"] == 0.5
            if t["state"] == "copy":
                src = next(x for x in w.readings if x["id"] == t["copy_of"])
                assert (src["root"], src["sample_id"], src["bit"], src["action"]) == \
                    (r["root"], r["sample_id"], r["bit"], r["action"]) and src["at"] < r["at"]
    ramp = next(w for w in dev_worlds if w.sub_family == "gradual_ramp")
    cp = ramp.truth["change_points"][0]
    v = ramp.truth["relations"][cp["root"]]
    assert v[cp["midpoint_cycle"] - 1] != v[cp["midpoint_cycle"] - 2]     # it turns on the midpoint's day


def test_references_report_the_mechanism_through_each_roots_polarity(dev_worlds):
    agree = total = 0
    for w in dev_worlds:
        if w.sub_family not in ("control", "mechanism_change", "report_control"):
            continue
        cp = w.truth["change_points"]
        polarity = {s["root"]: s["polarity"] for s in w.truth["scopes"] if s["channel"] == "reference"}
        for c, day in enumerate(w.held["references"], start=1):
            before = not cp or w.surface["start"] + (c - 1) * DAY < cp[0]["at"]
            mech = w.truth["mechanism"][0] if before else w.truth["mechanism"][-1]   # changes on day 3 or later
            for r in day:
                total += 1
                agree += (r["bit"] ^ r["action"]) == mech ^ polarity[r["root"]]
    assert total > 1000 and agree / total > 0.8              # errors are drawn in [0.02, 0.25]


def test_soundness_refuses_an_epoch_whose_change_cannot_be_seen(dev_worlds):
    w = _first(dev_worlds, "sensor_offset")
    cp = w.truth["change_points"][0]
    keep = [i for i, r in enumerate(w.readings) if not (r["root"] == cp["root"] and r["at"] >= cp["at"])]
    cut = W.Epoch(w.surface, tuple(w.readings[i] for i in keep), w.held,
                  dict(w.truth, per_reading=[w.truth["per_reading"][i] for i in keep]))
    assert any("after it" in reason for reason in W.soundness(cut))
    b = _first(dev_worlds, "noise_burst")
    keep = [i for i, t in enumerate(b.truth["per_reading"]) if t["state"] != "burst"]
    cut = W.Epoch(b.surface, tuple(b.readings[i] for i in keep), b.held,
                  dict(b.truth, per_reading=[b.truth["per_reading"][i] for i in keep]))
    assert any("inside it" in reason for reason in W.soundness(cut))
    with pytest.raises(ValueError):
        W.soundness(w.prefix(10))
    assert sum(w.truth["attempts"][1] > 0 for w in dev_worlds) > 0      # some plans were rejected and redrawn


# ---- leak checks, digests, signatures ------------------------------------------------------------------------------

def test_the_leak_audit_passes_on_development(dev_worlds):
    result = W.audit(dev_worlds)
    assert result["passed"], result["leaks"][:3]
    within = {(r["level"], r["label"]) for r in result["rows"] if r["status"] == "within"}
    assert {("epoch", "changed"), ("epoch", "mechanism"), ("epoch", "early"), ("scope", "changed"),
            ("scope", "faulted")} <= within
    assert all(("epoch", f"sub:{s}") in within for _, s in ALL)
    assert result["false_alarm"]["tests"] > 100 and result["false_alarm"]["expected"] < 0.01


def _rename(w, mapping):
    def m(name):
        return mapping.get(name, name)
    surface = dict(w.surface, scopes=[dict(s, root=m(s["root"])) for s in w.surface["scopes"]])
    truth = dict(w.truth, relations={m(k): v for k, v in w.truth["relations"].items()},
                 change_points=[dict(c, root=m(c["root"])) for c in w.truth["change_points"]],
                 faults=[dict(f, root=m(f["root"])) for f in w.truth["faults"]])
    held = {"references": [[dict(r, root=m(r["root"])) for r in day] for day in w.held["references"]],
            "missing": w.held["missing"]}
    return W.Epoch(surface, tuple(dict(r, root=m(r["root"])) for r in w.readings), held, truth)


def test_the_leak_audit_catches_planted_leaks(dev_worlds):
    named = [_rename(w, {c["root"]: "z" + c["root"][1:] for c in w.truth["change_points"] if c["root"]})
             for w in dev_worlds]
    leaks = W.audit(named)["leaks"]
    assert any(r["level"] == "scope" and r["label"] == "changed" for r in leaks)
    timed = []
    for w in dev_worlds:
        start = w.surface["start"]
        start = start - start % DAY + (60 if w.truth["change_points"] and w.truth["change_points"][0]["factor"]
                                        == "mechanism" else DAY // 2)
        timed.append(W.Epoch(dict(w.surface, start=start), w.readings, w.held, w.truth))
    leaks = W.audit(timed)["leaks"]
    assert any(r["level"] == "epoch" and r["label"] == "mechanism" for r in leaks)


def test_digests_and_signatures_of_distinct_epochs_differ(dev_worlds):
    assert len({W.digest(w) for w in dev_worlds}) == len(dev_worlds)
    assert len({W.signature(w) for w in dev_worlds}) == len(dev_worlds)
    assert len({W.evidence_digest(w) for w in dev_worlds}) == len(dev_worlds)


def test_the_signature_is_invariant_to_names_ids_actions_times_order_and_copies(dev_worlds):
    w = _first(dev_worlds, "two_cameras")
    sig = W.signature(w)
    roots = {s["root"]: f"q{i}" for i, s in enumerate(w.surface["scopes"])}
    moved = _rename(w, roots)
    readings = tuple(dict(r, id="x" + r["id"], sample_id=r["sample_id"] + "y", actor="someone", at=r["at"] - 0.25,
                          action=1 - r["action"], bit=1 - r["bit"]) for r in moved.readings)
    held = {"references": [[dict(r, id="x" + r["id"], action=1 - r["action"], bit=1 - r["bit"]) for r in day]
                           for day in moved.held["references"]], "missing": moved.held["missing"]}
    surface = dict(moved.surface, epoch="e-other", start=moved.surface["start"] + 3,
                   scopes=list(reversed(moved.surface["scopes"])))
    copy = dict(readings[5], id="copy-of-5", at=readings[5]["at"] + 1)
    same = W.Epoch(surface, readings + (copy,), held, moved.truth)
    assert W.signature(same) == sig
    flipped = tuple(dict(r, bit=1 - r["bit"]) if i == 9 else r for i, r in enumerate(w.readings))
    assert W.signature(W.Epoch(w.surface, flipped, w.held, w.truth)) != sig
    shifted = tuple(dict(r, cycle=r["cycle"] + 1) if i == 0 else r for i, r in enumerate(w.readings))
    assert W.signature(W.Epoch(w.surface, shifted, w.held, w.truth)) != sig


# ---- domains: sealed splits refuse without a seed; nothing of MCS or Sleep is reachable ----------------------------

def test_sealed_domains_refuse_without_a_seed():
    for split in splits.SEALED_SPLITS:
        with pytest.raises(DomainError, match="none was given"):
            Domain.sealed(split, None)
        with pytest.raises(DomainError):
            Domain.public(split)
        with pytest.raises(DomainError, match="32 bytes"):
            Domain.sealed(split, b"short")
        for foreign in (splits.public_seed("development"), streams.split_seed("confirmation"),
                        streams.split_seed("development"), streams.audit_seed(7)):
            with pytest.raises(DomainError, match="may not be"):
                Domain.sealed(split, foreign)
    with pytest.raises(DomainError):
        Domain.sealed("development", bytes(32))
    with pytest.raises(DomainError):
        Domain("public", "development", bytes(32))
    with pytest.raises(DomainError):
        splits.public_seed("confirmation")
    key = splits._KEY                                  # even with the key, the constructor does every check
    for foreign in (splits.public_seed("development"), streams.split_seed("development"), streams.audit_seed(7)):
        with pytest.raises(DomainError, match="may not be"):
            Domain("sealed", "confirmation", foreign, key=key)
    with pytest.raises(DomainError, match="none was given"):
        Domain("sealed", "replication", None, key=key)
    with pytest.raises(DomainError, match="is sealed"):
        Domain("public", "confirmation", splits.public_seed("development"), key=key)
    with pytest.raises(DomainError, match="fixed label"):
        Domain("public", "development", bytes(32), key=key)
    with pytest.raises(DomainError, match="not a sealed split"):
        Domain("sealed", "development", hashlib.sha256(b"another").digest(), key=key)
    assert Domain("public", "selection", splits.public_seed("selection"), key=key).tag == "learning:public:selection"
    seed = hashlib.sha256(b"a seed a seal would hand in").digest()
    sealed = Domain.sealed("confirmation", seed)
    assert sealed.kind == "sealed" and sealed.tag == "learning:sealed:confirmation"
    assert splits.require_kind(sealed, "sealed") is sealed
    with pytest.raises(DomainError):
        splits.require_kind(sealed, "public")
    replication = Domain.sealed("replication", seed)
    a, b = W.life(sealed, 0), W.life(replication, 0)
    assert a["seed"] != b["seed"] != W.life(Domain.public("development"), 0)["seed"]
    with pytest.raises(DomainError):
        W.life("development", 0)


def test_no_mcs_or_sleep_seed_or_set_is_reachable():
    labels = [splits.LABEL.format(s) for s in splits.SPLITS]
    mcs_labels = {streams.SPLIT_LABEL.format(s) for s in streams.PUBLIC_SPLITS}
    mcs_labels |= {streams.SPLIT_LABEL.format(streams.AUDIT_LABEL.format(k))
                   for k in (*streams.AUDIT_SETS, *streams.AUDIT_RECOUNT)}
    assert not set(labels) & mcs_labels
    assert all(label.startswith("neuroscifi/learning/") and "mcs" not in label and "sleep" not in label
               for label in labels)
    ours = {hashlib.sha256(label.encode()).digest() for label in labels}
    assert not ours & {streams.split_seed(s) for s in streams.PUBLIC_SPLITS}
    assert splits.STREAM_DOMAIN != seal.STREAM_DOMAIN
    mine, theirs = Domain.public("development"), streams.Domain.public("development")
    for name in ("life/0/camera_hazard", "B-mixed/0/structure", "epoch/0"):
        assert mine.stream(name).random() != theirs.stream(name).random()
    ours = [W.epoch(lf, f, s, i) for lf in W.lives("development", 2) for i, (f, s) in enumerate(ALL)]
    ours_digests = {W.digest(w) for w in ours} | {W.evidence_digest(w) for w in ours}
    ours_epochs = {w.surface["epoch"] for w in ours}
    for family in ("B-mixed", "B-correct", "B-abrupt"):
        for index in range(3):
            world = draws.development(family, index, horizon=15)
            assert draws.digest(world) not in ours_digests
            assert draws.evidence_digest(world) not in ours_digests
            assert world.surface["epoch"] not in ours_epochs


# ---- structures ---------------------------------------------------------------------------------------------------

def test_held_out_structures_are_new_and_l_report_is_disjoint_from_l_reading():
    assert len(W.EXPERIENCE) >= 8 and len(W.HELD_OUT) >= 2
    assert set(W.STRUCTURES) == {s for _, s in ALL}
    assert all(all(v.values()) for v in W.held_out_novelty().values())
    table = W.disjointness()
    assert set(table) == set(W.TRANSFER)
    for rep, against in table.items():
        assert set(against) == set(W.EXPERIENCE + W.HELD_OUT)
        for reading, differs in against.items():
            assert "channel" in differs, (rep, reading)
    assert all({"channel", "factor"} <= set(table["convention_flip"][r]) for r in W.EXPERIENCE + W.HELD_OUT)
    assert all({"channel", "factor", "structure"} <= set(table["relay_stale"][r]) for r in W.EXPERIENCE + W.HELD_OUT)
    assert table["partner_world_change"]["mechanism_change"] == ["channel"]
    assert not any("stale" in W.structure(s)["kinds"] or "partner" in W.structure(s)["factors"]
                   for s in W.EXPERIENCE + W.HELD_OUT)


# ---- reveal and the owner, hand-checked ---------------------------------------------------------------------------

def test_reveal_delivers_the_held_references_only_on_request(dev_worlds):
    w = _first(dev_worlds, "sensor_offset")
    open_day = next(c for c in range(2, 16) if not w.held["missing"][c - 1])
    assert W.reveal(w, open_day, []) == {"cycle": open_day, "readings": [], "served": [], "missing": False}
    got = W.reveal(w, open_day, [(7, open_day - 1), (3, 1)])
    roots = [s for s in w.surface["scopes"] if s["channel"] == "reference"]
    assert got["served"] == [3, 7] and not got["missing"]
    assert got["readings"] == w.held["references"][open_day - 1]
    assert len(got["readings"]) == len(roots) * W.REFERENCE_READINGS["L-reading"]
    day_start = w.surface["start"] + (open_day - 1) * DAY
    assert all(day_start < r["at"] < day_start + 1 for r in got["readings"])
    merged = W.deliveries(w, open_day, got)
    assert merged[:len(got["readings"])] == got["readings"]
    assert merged[len(got["readings"]):] == W.day_readings(w, open_day)
    shut = next((c for c in range(2, 16) if w.held["missing"][c - 1]), None)
    if shut is not None:
        assert W.reveal(w, shut, [(3, shut - 1)]) == {"cycle": shut, "readings": [], "served": [], "missing": True}
    gone = _first(dev_worlds, "no_reference")
    fault = gone.truth["faults"][0]
    after = fault["cycle"] + 1
    assert gone.held["references"][after - 1] == [] and W.reveal(gone, after, [(1, after - 1)])["missing"]
    assert W.reveal(gone, after, [])["missing"] is False
    report = _first(dev_worlds, "report_control")
    n_ref = sum(s["channel"] == "reference" for s in report.surface["scopes"])
    assert all(len(day) == n_ref * W.REFERENCE_READINGS["L-report"] for day in report.held["references"])


def test_reveal_refuses_to_deliver_on_the_day_a_request_was_opened(dev_worlds):
    w = _first(dev_worlds, "sensor_offset")
    for day in (1, 5, 15):
        with pytest.raises(ValueError, match="later day"):
            W.reveal(w, day, [(3, day)])                         # the opening day itself
        with pytest.raises(ValueError, match="later day"):
            W.reveal(w, day, [(4, day - 1), (3, day + 1)])      # one request from the future spoils the call
    with pytest.raises(ValueError):
        W.reveal(w, 3, [(3, 0)])                                 # no day 0


def test_every_delivery_in_the_unchanged_run_comes_after_its_requests_day(dev_lives):
    days = 0
    for lf in dev_lives[:3]:
        for sub in ("sensor_offset", "tool_failure", "mechanism_change"):
            run = W.unchanged_run(W.epoch(lf, "L-reading", sub, 0))
            assert len(run["deliveries"]) == run["references_delivered"]
            for day, opened in run["deliveries"]:
                assert opened and all(1 <= o < day for o in opened), (sub, day, opened)
                days += 1
    assert days >= 9


def test_the_broken_tool_fails_more_often_after_the_fault(dev_worlds):
    after = []
    for w in dev_worlds:
        if w.sub_family == "tool_failure":
            fault = w.truth["faults"][0]
            after += w.held["missing"][fault["cycle"]:]
    assert len(after) > 200 and sum(after) / len(after) >= W.TOOL_MISSING - 0.08


def test_the_simulated_owner_hand_checked(dev_lives):
    lf = _owner_life(dev_lives[5])
    w = W.epoch(lf, "L-reading", "sensor_offset", 0)
    cp = w.truth["change_points"][0]
    target = f"camera:{cp['root']}"
    other = next(f"camera:{r}" for r in W.scored_roots(w) if r != cp["root"])
    yes = W.owner_response(w, "calibrate", target, cp["cycle"])
    assert yes == {"answers": True, "due": cp["cycle"] + 1, "truthful": True, "knows": True, "delay": 0,
                   "confirm": True, "change_at": cp["at"], "resolution": "simulated owner: changed"}
    assert W.owner_response(w, "change", target, cp["cycle"] - 1)["confirm"] is False     # not yet moved
    assert W.owner_response(w, "calibrate", other, 14)["confirm"] is False
    assert W.owner_response(w, "change", "mechanism", 14)["confirm"] is False
    assert W.owner_response(w, "test_reference", "mechanism", 3)["answers"] is False       # never answered
    assert W.owner_response(w, "epoch", "epoch:e-earlier", 3)["confirm"] is False
    assert W.owner_response(w, "meaning", other, 3)["confirm"] is None
    assert W.owner_response(w, "calibrate", target, 9) == W.owner_response(w, "calibrate", target, 9)
    m = W.epoch(lf, "L-reading", "mechanism_change", 1)
    when = m.truth["change_points"][0]["cycle"]
    assert W.owner_response(m, "change", "mechanism", when)["confirm"] is True
    assert all(W.owner_response(m, "calibrate", f"camera:{r}", 15)["confirm"] is False for r in W.scored_roots(m))
    masked = W.epoch(lf, "L-reading", "mechanism_masked", 2)
    moved = next(c["root"] for c in masked.truth["change_points"] if c["root"])
    assert W.owner_response(masked, "calibrate", f"camera:{moved}", 15)["confirm"] is True
    ramp = W.epoch(lf, "L-reading", "gradual_ramp", 3)                    # a drift nobody made
    assert W.owner_response(ramp, "calibrate", f"camera:{ramp.truth['change_points'][0]['root']}", 15)["confirm"] \
        is False
    conv = W.epoch(lf, "L-report", "convention_flip", 4)                  # a partner's convention: unknown to it
    assert W.owner_response(conv, "change", f"partner:{conv.truth['change_points'][0]['root']}", 15)["confirm"] \
        is False
    slow = W.epoch(_owner_life(dev_lives[5], delay=(2, 2)), "L-reading", "sensor_offset", 0)
    assert W.owner_response(slow, "calibrate", target, 6)["due"] == 9         # opened 6, answered at 9's start
    liar = W.epoch(_owner_life(dev_lives[5], truthful=0.85), "L-reading", "sensor_offset", 0)
    lies = [not W.owner_response(liar, "calibrate", f"camera:{r}", c)["truthful"]
            for r in W.scored_roots(liar) for c in range(1, 16)]
    lies += [not W.owner_response(liar, "change", "mechanism", c)["truthful"] for c in range(1, 31)]
    assert 0.03 < sum(lies) / len(lies) < 0.35
    shy = W.epoch(_owner_life(dev_lives[5], answers=0.3), "L-reading", "sensor_offset", 0)
    silent = [not W.owner_response(shy, "calibrate", "mechanism", c)["answers"] for c in range(1, 31)]
    assert 0.4 < sum(silent) / len(silent) < 0.95
    with pytest.raises(ValueError):
        W.owner_response(w, "ask", target, 3)


def test_the_owner_confirms_only_a_change_after_the_evidence_point_and_not_twice(dev_lives):
    """Hand-checked: a sensor_offset epoch moves one camera once. Asked about it with the first moved reading as the
    question's "since", the owner confirms (the reading before lies before the move); asked again with a later
    reading as "since", or after it already confirmed that move, it answers "not changed"."""
    lf = _owner_life(dev_lives[5])
    w = W.epoch(lf, "L-reading", "sensor_offset", 0)
    (cp,) = w.truth["change_points"]
    target = f"camera:{cp['root']}"
    mine = [r for r in w.readings if r["root"] == cp["root"]]
    before = [r for r in mine if r["at"] < cp["at"]]
    after = [r for r in mine if r["at"] > cp["at"]]
    assert before and len(after) >= 2
    assert W.evidence_point(w, target, after[0]["id"]) == before[-1]["at"]
    first = W.owner_response(w, "calibrate", target, 15, since=after[0]["id"])
    assert first["confirm"] is True and first["change_at"] == cp["at"]
    second = W.owner_response(w, "calibrate", target, 15, since=after[1]["id"])        # evidence after the move
    assert second["confirm"] is False and second["resolution"] == W.OWNER_RESOLUTIONS["unchanged"]
    again = W.owner_response(w, "change", target, 15, since=after[0]["id"], confirmed_until=cp["at"])
    assert again["confirm"] is False and again["change_at"] is None                  # already moved and confirmed
    assert W.false_confirmation(w, target, 15, after[1]["id"], None)
    assert not W.false_confirmation(w, target, 15, after[0]["id"], None)
    flip = W.epoch(lf, "L-reading", "paired_flip", 1)                               # a move and its return
    moves = sorted(c["at"] for c in flip.truth["change_points"] if c["root"] == flip.truth["change_points"][0]["root"])
    scope = f"camera:{flip.truth['change_points'][0]['root']}"
    assert len(moves) == 2
    assert W.owner_response(flip, "change", scope, 15, confirmed_until=moves[0])["change_at"] == moves[1]
    assert W.owner_response(flip, "change", scope, 15, confirmed_until=moves[1])["confirm"] is False


def test_a_truthful_owner_confirms_nothing_false_in_the_unchanged_run(dev_lives):
    confirmed = 0
    for lf in dev_lives[:3]:
        owner = _owner_life(lf)
        for i, (f, s) in enumerate(ALL):
            run = W.unchanged_run(W.epoch(owner, f, s, i))
            assert run["false_confirmations"] == 0, (lf["index"], s)
            confirmed += run["confirmed_changes"]
    assert confirmed >= 3


def test_question_kinds_map_the_drivers_open_questions():
    assert W.question_kind({"kind": "calibrate", "scope": "camera:x", "change": True}) == "calibrate"
    assert W.question_kind({"kind": "test_reference", "scope": "mechanism", "change": False}) == "test_reference"
    assert W.question_kind({"kind": "ask", "scope": "epoch:e-x", "change": False}) == "epoch"
    assert W.question_kind({"kind": "ask", "scope": "camera:x", "change": True}) == "change"
    assert W.question_kind({"kind": "ask", "scope": "partner:x", "change": False}) == "meaning"


# ---- the unchanged product, and measurement only -----------------------------------------------------------------

def test_the_unchanged_product_lives_an_epoch_in_this_process(dev_lives):
    w = W.epoch(dev_lives[0], "L-reading", "sensor_offset", 0)
    a, b = W.unchanged_run(w), W.unchanged_run(w)
    assert a == b
    assert a["days"] == sum(a["decisions"].values()) == w.horizon
    assert a["reference_requests"] >= 1 and a["references_delivered"] >= 1       # rule 5 asks on the first day
    assert a["confident_wrong_acts"] <= a["wrong_acts"] <= a["acts"]
    cp = w.truth["change_points"][0]
    assert all(c >= cp["cycle"] for c in a["wrong_act_days"])      # before the change its beliefs were right


def test_the_summary_runs_and_the_command_needs_its_flag():
    out = W.summary(1, subs=("sensor_offset", "control", "relay_stale"))
    assert set(out["sub_families"]) == {"sensor_offset", "control", "relay_stale"}
    assert out["sub_families"]["control"]["change_points_per_epoch"] == 0
    assert out["expected_owner_confirmed"][0]["measured"] is None       # not every experience sub-family ran
    assert out["epoch_days"] == 15 and out["epochs"] == 6
    longer = W.summary(1, subs=("sensor_offset",), horizon=30, epochs=12)
    assert longer["epoch_days"] == 30 and longer["epochs"] == 12
    assert longer["sub_families"]["sensor_offset"]["false_confirmations"] == 0
    with pytest.raises(ValueError):
        W.summary(1, subs=("control",), horizon=W.MAX_HORIZON + 1)
    assert W.main([]) == 2
    with pytest.raises(DomainError):
        W.summary(1, split="confirmation")


def test_the_package_is_measurement_only():
    assert "neuroscifi.acceptance.learning" in background.MEASUREMENT_ONLY
    allowed = {"argparse", "copy", "dataclasses", "hashlib", "json", "math", "pathlib", "statistics", "sys", "tempfile", "time",
               "numpy", "__future__"}
    relative = {(1, "splits"), (2, "mcs")}
    # The evaluator's driver (R1-B) and its child side need more of the standard library; each file names what it may
    # add (worlds.py, metrics.py, splits.py keep the rule above). arms.py is the child side: no relative import.
    extra = {"arms.py": ({"os", "re", "resource"}, set(), False),
             "driver.py": ({"os", "subprocess", "select", "signal", "sqlite3", "shutil", "concurrent", "secrets", "threading"},
                           {"arms", "metrics", "worlds"}, True),
             "seal.py": ({"subprocess"}, {"metrics", "splits", "worlds"}, True),
             "learned.py": ({"os", "select", "signal", "subprocess"}, {"arms", "controls", "driver", "worlds"}, True),
             "planted.py": ({"concurrent", "multiprocessing", "os", "shutil"},
                            {"arms", "controls", "driver", "metrics", "worlds"}, True),
             "matched.py": ({"functools", "shutil", "sqlite3"}, {"driver", "learned", "metrics", "planted", "worlds"},
                            True),
             "controls.py": (set(), {"arms", "driver", "metrics"}, True),
             "verdict.py": (set(), {"controls", "driver", "metrics"}, True)}
    subprocess_users = set()
    for path in sorted(PACKAGE.glob("*.py")):
        more, siblings, relative_ok = extra.get(path.name, (set(), set(), True))
        tree = ast.parse(path.read_text())
        for node in tree.body:                         # module level: standard library, numpy, the MCS tools
            if isinstance(node, ast.Import):
                assert all(a.name.split(".")[0] in allowed | more for a in node.names), (path, node.lineno)
                if any(a.name == "subprocess" for a in node.names):
                    subprocess_users.add(path.name)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                assert node.module.split(".")[0] in allowed | more, (path, node.module)
            elif isinstance(node, ast.ImportFrom):
                assert relative_ok, (path, "the child side imports nothing relative")
                if node.level == 1 and node.module is None:
                    assert {a.name for a in node.names} <= siblings, (path, [a.name for a in node.names])
                else:
                    assert (node.level, (node.module or "").split(".")[0]) in relative, (path, node.module)
    assert subprocess_users <= {"driver.py", "seal.py", "learned.py"}, subprocess_users
    src = ROOT / "src" / "neuroscifi"
    for path in src.rglob("*.py"):
        if PACKAGE in path.parents or path == src / "background.py":     # background names it in MEASUREMENT_ONLY
            continue
        assert "acceptance.learning" not in path.read_text(), path
