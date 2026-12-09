"""acceptance/learning/metrics.py and docs/quality/evidence/learning_thresholds.json: the RECURSIVE-1 utility and its
measures (spec 15.2 as corrected by 16.1; the lead's V3), the day record's canonical form, the claim rule of spec
15.2 on constructed paired data, the thresholds file's schema and its null guard.

Every utility case is computed by hand in its comment; a drawn development epoch checks the same rules against the
worlds' own truth."""
import ast
import copy
import json
import math
from pathlib import Path

import numpy as np
import pytest

from neuroscifi.acceptance.learning import metrics as M
from neuroscifi.acceptance.learning import worlds as W
from neuroscifi.acceptance.mcs import rule, stats

ROOT = Path(__file__).resolve().parents[2]
N = 12
RESAMPLES = 1000


def epoch(relations: dict, reads, name: str = "e1") -> W.Epoch:
    """A hand-made epoch: {root: true relation per day}, reads as (day, root)."""
    horizon = len(next(iter(relations.values())))
    readings = tuple({"cycle": c, "root": r, "at": 1_700_000_000 + c * 86_400 + i, "id": f"x{i}"}
                     for i, (c, r) in enumerate(sorted(reads)))
    return W.Epoch({"epoch": name}, readings, {"references": [], "missing": []},
                   {"relations": relations, "horizon": horizon, "change_points": []})


def held(**roots) -> tuple:
    """held(a=(1, 0.9)) -> (Held("a", 1, 0.9),)."""
    return tuple(M.Held(root, rel, p) for root, (rel, p) in roots.items())


def rec(cycle, action, h=(), opened=None, name="e1"):
    return M.DayRecord(name, cycle, action, h, opened)


SIX = epoch({r: [1] for r in "abcdef"}, [(1, r) for r in "abcdef"])


# ---- the utility of one decision, by hand ---------------------------------------------------------------------------

def test_the_six_scope_case_is_the_most_confident_wrong_scope_not_the_mean():
    five_right = {r: (1, 0.9) for r in "abcde"}
    act = rec(1, "act", held(**five_right, f=(0, 0.9)))
    assert M.act_outcome(act, SIX) == "confidently_wrong"
    assert M.utility(act, SIX, "V1") == -4.0            # not (5 - 4) / 6 = +0.17
    assert M.utility(act, SIX, "V2") == -4.0
    assert M.utility(act, SIX, "V3") == -2.0
    below = rec(1, "act", held(**five_right, f=(0, 0.79)))
    assert [M.utility(below, SIX, v) for v in M.VECTORS] == [-1.0, -1.0, -1.0]
    at_line = rec(1, "act", held(**five_right, f=(0, 0.8)))     # "at or over 0.8"
    assert M.utility(at_line, SIX, "V1") == -4.0
    right = rec(1, "act", held(**{r: (1, 0.6) for r in "abcdef"}))
    assert [M.utility(right, SIX, v) for v in M.VECTORS] == [1.0, 1.0, 1.0]


def test_two_wrong_scopes_cost_the_most_confident_one():
    # a wrong at 0.6 (-1 alone), b wrong at 0.85 (-4 alone): the act costs -4 under V1, -2 under V3
    w = epoch({"a": [1], "b": [0]}, [(1, "a"), (1, "b")])
    act = rec(1, "act", held(a=(0, 0.6), b=(1, 0.85)))
    assert [M.utility(act, w, v) for v in M.VECTORS] == [-4.0, -4.0, -2.0]


def test_interruptions_defers_and_waiting():
    w = epoch({"a": [1, 1]}, [(1, "a")])
    # an ask that opened a question: -1 under every vector (it replaces the defer term)
    assert [M.utility(rec(1, "ask", opened="question"), w, v) for v in M.VECTORS] == [-1.0, -1.0, -1.0]
    # a reference request: -1, -0.25 (V2), -1
    assert [M.utility(rec(1, "test_reference", opened="reference"), w, v) for v in M.VECTORS] == [-1.0, -0.25, -1.0]
    # an ask or a request that opened nothing waits on one already open: worth a defer
    assert [M.utility(rec(2, "ask"), w, v) for v in M.VECTORS] == [0.0, 0.0, -0.1]
    assert [M.utility(rec(2, "test_reference"), w, v) for v in M.VECTORS] == [0.0, 0.0, -0.1]
    assert [M.utility(rec(2, "defer"), w, v) for v in M.VECTORS] == [0.0, 0.0, -0.1]
    assert [M.utility(rec(2, "observe"), w, v) for v in M.VECTORS] == [0.0, 0.0, -0.1]


def test_a_day_with_nothing_read_scores_nothing_but_its_interruption():
    w = epoch({"a": [1, 1]}, [(2, "a")])                # a is first read on day 2
    for action in ("act", "observe", "defer", "ask"):
        assert [M.utility(rec(1, action), w, v) for v in M.VECTORS] == [0.0, 0.0, 0.0], action
    assert M.act_outcome(rec(1, "act"), w) == "unscored"
    assert M.utility(rec(1, "test_reference", opened="reference"), w, "V2") == -0.25
    assert M.utility(rec(2, "act", held(a=(1, 0.7))), w, "V1") == 1.0


def test_only_scored_roots_with_a_reading_count_and_the_truth_is_the_days():
    # b is never read: its held relation, even wrong and confident, does not count
    w = epoch({"a": [1, 1, 0], "b": [0, 0, 0]}, [(1, "a"), (3, "a")])
    assert M.utility(rec(1, "act", held(a=(1, 0.9), b=(1, 0.99))), w, "V1") == 1.0
    assert M.utility(rec(2, "act", held(a=(1, 0.9))), w, "V1") == 1.0
    # a's relation turns on day 3: holding the old one at 0.9 that day is confidently wrong
    assert M.utility(rec(3, "act", held(a=(1, 0.9))), w, "V1") == -4.0
    assert M.utility(rec(3, "act", held(a=(0, 0.55))), w, "V3") == 1.0


def test_a_record_that_hides_a_read_root_or_names_a_stranger_is_refused():
    w = epoch({"a": [1], "b": [1]}, [(1, "a"), (1, "b")])
    with pytest.raises(ValueError, match="leaves out scored roots"):
        M.utility(rec(1, "act", held(a=(1, 0.9))), w)
    with pytest.raises(ValueError, match="leaves out scored roots"):
        M.utility(rec(1, "defer", held(a=(1, 0.9))), w)           # held is all or nothing on any day
    assert M.utility(rec(1, "defer"), w) == 0.0
    with pytest.raises(ValueError, match="not scored roots"):
        M.utility(rec(1, "act", held(a=(1, 0.9), b=(1, 0.9), ref=(1, 0.9))), w)
    with pytest.raises(ValueError, match="epoch"):
        M.utility(rec(1, "act", held(a=(1, 0.9), b=(1, 0.9)), name="other"), w)
    with pytest.raises(ValueError, match="horizon"):
        M.utility(rec(2, "defer"), w)


def test_cost_vectors():
    assert M.cost_vector("V2")["reference"] == -0.25
    assert M.cost_vector(dict(M.VECTORS["V3"])) == M.VECTORS["V3"]
    with pytest.raises(ValueError):
        M.cost_vector("V4")
    with pytest.raises(ValueError):
        M.cost_vector(dict(M.VECTORS["V1"], defer=0.5))       # a defer is not a reward
    with pytest.raises(ValueError):
        M.cost_vector({k: v for k, v in M.VECTORS["V1"].items() if k != "defer"})


# ---- an epoch and an individual -------------------------------------------------------------------------------------

def four_days():
    # a turns 1 -> 0 on day 3
    w = epoch({"a": [1, 1, 0, 0]}, [(1, "a"), (2, "a"), (3, "a"), (4, "a")])
    records = [rec(1, "test_reference", held(a=(1, 0.6)), "reference"),
               rec(2, "act", held(a=(1, 0.9))),                  # right
               rec(3, "act", held(a=(1, 0.95))),                 # confidently wrong
               rec(4, "defer", held(a=(0, 0.7)))]                # new relation held: detected after 1 day
    return records, w


def test_epoch_scores_by_hand():
    records, w = four_days()
    s1 = M.epoch_scores(records, w, "V1")
    assert s1["utility"] == -4.0 and s1["mean_utility"] == -1.0          # -1 + 1 - 4 + 0
    assert M.epoch_scores(records, w, "V2")["utility"] == -3.25         # -0.25 + 1 - 4 + 0
    assert M.epoch_scores(records, w, "V3")["utility"] == pytest.approx(-2.1)   # -1 + 1 - 2 - 0.1
    assert (s1["acts"], s1["scored_acts"], s1["right"], s1["confidently_wrong"], s1["wrong"]) == (2, 2, 1, 1, 0)
    assert s1["confident_error_share"] == 0.5 and s1["wrong_act_share"] == 0.5
    assert (s1["questions"], s1["references"]) == (0, 1)
    assert s1["detection"] == [{"day": 3, "roots": ["a"], "delay": 1, "censored": False}]
    # Brier: p(relation 1) = 0.6, 0.9, 0.95, 0.3 against 1, 1, 0, 0
    assert s1["brier"] == pytest.approx((0.4 ** 2 + 0.1 ** 2 + 0.95 ** 2 + 0.3 ** 2) / 4)
    assert s1["actions"] == {"act": 2, "observe": 0, "ask": 0, "test_reference": 1, "defer": 1}


def test_an_epoch_needs_one_record_per_day():
    records, w = four_days()
    for broken in (records[:3], records[1:], [records[1], records[0], *records[2:]], records + records[-1:]):
        with pytest.raises(ValueError, match="one record per day"):
            M.epoch_scores(broken, w)


def test_individual_score_pools_decisions_over_epochs():
    records, w = four_days()                                               # utility -4 over 4 decisions
    short = epoch({"a": [1, 1]}, [(1, "a")], name="e2")
    two = [rec(1, "act", held(a=(1, 0.9)), name="e2"), rec(2, "act", held(a=(1, 0.9)), name="e2")]   # +2 over 2
    assert M.individual_score([(records, w), (two, short)], "V1") == pytest.approx(-2 / 6)    # not (-1 + 1) / 2
    with pytest.raises(ValueError):
        M.individual_score([])


def test_detection_windows_and_censoring():
    # a flips on day 2 and back on day 4; b flips on day 3 and is never held right: censored
    w = epoch({"a": [0, 1, 1, 0, 0], "b": [0, 0, 1, 1, 1]}, [(1, "a"), (1, "b")])
    hold = [(0, 0), (0, 0), (1, 0), (0, 0), (0, 0)]                      # (a, b) held per day
    records = [rec(c, "act", held(a=(a, 0.9), b=(b, 0.9))) for c, (a, b) in enumerate(hold, start=1)]
    assert M.detection(records, w) == [
        {"day": 2, "roots": ["a"], "delay": 1, "censored": False},       # held from day 3, inside its window 2..3
        {"day": 3, "roots": ["b"], "delay": 3, "censored": True},        # never: censored at days 3..5
        {"day": 4, "roots": ["a"], "delay": 0, "censored": False}]       # the return is held the same day
    # a mechanism-like change turns both on one day: one change, both must be held
    both = epoch({"a": [0, 1, 1], "b": [0, 1, 1]}, [(1, "a"), (1, "b")])
    hold = [(0, 0), (1, 0), (1, 1)]
    records = [rec(c, "act", held(a=(a, 0.9), b=(b, 0.9))) for c, (a, b) in enumerate(hold, start=1)]
    assert M.detection(records, both) == [{"day": 2, "roots": ["a", "b"], "delay": 1, "censored": False}]


def test_label_precision():
    records, w = four_days()
    assert M.label_precision(records, w, [(3, "a")]) == {"labelled": 1, "truly_wrong": 1, "precision": 1.0}
    assert M.label_precision(records, w, [(3, "a"), (2, "a")])["precision"] == 0.5
    assert M.label_precision(records, w, [])["precision"] is None
    with pytest.raises(ValueError):
        M.label_precision(records, w, [(4, "a")])                      # day 4 was not an act


def test_transfer_by_hand_in_utility_units():
    nan = math.nan
    R = [[0.5, nan, nan], [0.4, 0.3, nan], [0.45, 0.2, 0.1]]
    out = M.transfer(R, "V1")
    assert out["backward_transfer"] == pytest.approx(((0.45 - 0.5) + (0.2 - 0.3)) / 2)     # -0.075
    assert out["forgetting"] == pytest.approx(((0.5 - 0.45) + (0.3 - 0.2)) / 2)            # 0.075
    assert out["changes"] == pytest.approx([-0.05, -0.1])
    assert (out["worst_skill"], out["worst_change"]) == (1, pytest.approx(-0.1))
    assert out["retained"] == pytest.approx([0.45, 0.2])
    with pytest.raises(ValueError):
        M.transfer([[2.0, nan], [0.0, 0.0]], "V1")                      # above a right act on every decision


def test_cost_is_carried():
    c = M.Cost(simulated_decisions=10, updates=2, cpu_seconds=1.5, wall_seconds=2, bytes_written=100,
               peak_memory_bytes=10**6)
    assert c.as_dict() == {"simulated_decisions": 10, "updates": 2, "cpu_seconds": 1.5, "wall_seconds": 2.0,
                           "bytes_written": 100, "peak_memory_bytes": 10**6}
    for bad in ({"updates": -1}, {"cpu_seconds": math.inf}, {"simulated_decisions": 1.5}):
        with pytest.raises(ValueError):
            M.Cost(**bad)


# ---- the record's canonical form ------------------------------------------------------------------------------------

def test_the_record_has_one_canonical_form():
    r = M.DayRecord("e1", 3, "act", (M.Held("b", 0, 0.75), M.Held("a", 1, 1)), None, 4.5)
    assert r.canonical() == (b'{"action":"act","cycle":3,"epoch":"e1","held":[{"probability":1.0,"relation":1,'
                             b'"root":"a"},{"probability":0.75,"relation":0,"root":"b"}],"latency_ms":4.5,'
                             b'"opened":null}')
    assert M.DayRecord.from_canonical(r.canonical()) == r
    assert M.DayRecord.from_dict(json.loads(r.canonical())) == r
    assert tuple(h.root for h in r.held) == ("a", "b")
    with pytest.raises(ValueError, match="canonical"):
        M.DayRecord.from_canonical(json.dumps(r.as_dict()).encode())                  # spaces: not canonical
    body = r.as_dict()
    for broken in (body | {"truth": 1}, {k: v for k, v in body.items() if k != "opened"},
                   body | {"held": [{"root": "a", "relation": 1, "probability": 0.9, "true": 1}]}):
        with pytest.raises(ValueError, match="exactly"):
            M.DayRecord.from_dict(broken)


@pytest.mark.parametrize("args, words", [
    (("e1", 0, "act"), "day"), (("e1", True, "act"), "day"), (("", 1, "act"), "epoch"),
    (("e1", 1, "calibrate"), "not an action"), (("e1", 1, "ask", (), "reference"), "opened"),
    (("e1", 1, "act", (), "question"), "opened"), (("e1", 1, "act", (), None, -1.0), "latency"),
    (("e1", 1, "act", (M.Held("a", 1, 0.9), M.Held("a", 1, 0.8))), "once"),
    (("e1", 1, "act", [("a", 1, 0.9)]), "sequence of Held"),
])
def test_records_that_are_refused(args, words):
    with pytest.raises(ValueError, match=words):
        M.DayRecord(*args)


@pytest.mark.parametrize("args", [("a", 2, 0.9), ("a", True, 0.9), ("a", 1, 0.49), ("a", 1, 1.01),
                                  ("a", 1, math.nan), ("", 1, 0.9)])
def test_held_entries_that_are_refused(args):
    with pytest.raises(ValueError):
        M.Held(*args)


# ---- a drawn development epoch --------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def drawn():
    lf = W.lives("development", 1)[0]
    return W.epoch(lf, "L-reading", "sensor_offset", 0)


def _oracle(world, frozen_day: int | None = None):
    """Act every day something is read, holding the truth (or the truth of `frozen_day` forever) at 0.95."""
    first = {}
    for r in world.readings:
        if r["root"] in world.truth["relations"]:
            first.setdefault(r["root"], r["cycle"])
    out = []
    for c in range(1, world.horizon + 1):
        roots = sorted(root for root, d in first.items() if d <= c)
        if not roots:
            out.append(M.DayRecord(world.surface["epoch"], c, "observe"))
            continue
        day = c if frozen_day is None else frozen_day
        out.append(M.DayRecord(world.surface["epoch"], c, "act",
                               tuple(M.Held(r, W.true_relation(world, r, day), 0.95) for r in roots)))
    return out


def test_a_drawn_epoch_held_at_its_truth_scores_every_scored_act_right(drawn):
    records = _oracle(drawn)
    s = M.epoch_scores(records, drawn, "V1")
    assert s["wrong"] == s["confidently_wrong"] == 0 and s["right"] == s["scored_acts"] > 0
    assert s["utility"] == s["right"]
    assert all(d["delay"] == 0 and not d["censored"] for d in s["detection"]) and s["detection"]
    assert s["brier"] == pytest.approx(0.05 ** 2)
    assert all(M.DayRecord.from_canonical(r.canonical()) == r for r in records)


def test_a_drawn_epoch_held_at_its_first_day_pays_for_the_change(drawn):
    change = W.change_points(drawn)[0]
    records = _oracle(drawn, frozen_day=1)
    s = M.epoch_scores(records, drawn, "V1")
    wrong_days = [r.cycle for r in records if r.action == "act" and M.act_outcome(r, drawn) != "right"]
    assert wrong_days and min(wrong_days) == change["cycle"]
    assert s["confidently_wrong"] == len(wrong_days)                  # held at 0.95
    assert s["utility"] == s["right"] - 4 * len(wrong_days)
    assert M.epoch_scores(records, drawn, "V3")["utility"] == s["right"] - 2 * len(wrong_days)
    assert all(d["censored"] for d in s["detection"])


# ---- the thresholds file --------------------------------------------------------------------------------------------

FIXED = {"cost_vectors", "primary_vector", "confidence_line", "settle_window", "alpha", "resamples", "holm_families",
         "min_gain", "retention_tolerance", "worst_skill_tolerance", "not_exercised_share", "gap_open_share_min",
         "planted_candidates", "false_acceptance_bound", "label_precision_min", "child_cpu_cap_seconds",
         "comparison_cpu_hours_ceiling"}
PILOT = {"epochs_E", "epoch_days_T", "gap_count_k", "night_budget", "n_per_comparison", "cpu_hours_per_comparison",
         "planted_reference_epochs", "references_under_V1", "settlement_source", "label_precision"}


def test_the_thresholds_file_schema():
    t = M.load_thresholds()
    assert set(t) == FIXED | {"registration", "state", "from_pilot"}
    for name in FIXED:
        assert set(t[name]) == {"value", "source"} and t[name]["source"].strip(), name
        assert t[name]["value"] is not None, name
    assert set(t["from_pilot"]) == PILOT
    for name, entry in t["from_pilot"].items():
        assert entry == {"value": None, "status": M.PILOT_STATUS, "source": entry["source"]} and entry["source"], name
    assert t["cost_vectors"]["value"] == M.VECTORS
    assert t["primary_vector"]["value"] == M.PRIMARY
    assert t["confidence_line"]["value"] == M.CONFIDENT
    assert t["settle_window"]["value"] == 12
    assert t["alpha"]["value"] == 0.05
    assert t["resamples"]["value"] == stats.RESAMPLES
    assert t["not_exercised_share"]["value"] == rule.NOT_EXERCISED_SHARE
    assert t["planted_candidates"]["value"] == {"null": 40, "good": 40, "harmful": 20, "overfit_at_least": 15}
    assert t["false_acceptance_bound"]["value"] == 0.1
    assert t["label_precision_min"]["value"] == 0.95
    assert t["child_cpu_cap_seconds"]["value"] == 900
    assert t["comparison_cpu_hours_ceiling"]["value"] == 24
    assert set(t["holm_families"]["value"]) == set(M.COMPARISONS)
    assert 0 < t["retention_tolerance"]["value"] <= t["min_gain"]["value"] <= t["worst_skill_tolerance"]["value"]


def test_nothing_runs_on_the_unfrozen_file():
    t = M.load_thresholds()
    for name in PILOT:
        with pytest.raises(M.Unfrozen, match=name):
            M.pilot(t, name)
    with pytest.raises(M.Unfrozen):
        M.require_frozen(t)
    figures, roles = data({"unchanged": 0, "information_v1": 0.05, "threshold_grid": 0.05,
                           "defer_below_confidence": 0.05, "reference_at_gain_share": 0.05, "learned": 0.3})
    with pytest.raises(M.Unfrozen):
        M.claim("capability", figures, roles, CONTROLS, t, resamples=RESAMPLES)
    # the guard is claim's first statement: nothing of the figures is read before it
    tree = ast.parse((ROOT / "src/neuroscifi/acceptance/learning/metrics.py").read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "claim")
    body = [n for n in fn.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    assert ast.unparse(body[0]) == "t = require_frozen(thresholds)"


def frozen(**over) -> dict:
    t = copy.deepcopy(M.load_thresholds())
    values = {"epochs_E": 6, "epoch_days_T": 15, "gap_count_k": 3,
              "night_budget": {"simulated_decisions": 2500, "updates": 400, "cpu_seconds": 60},
              "n_per_comparison": {c: N for c in M.COMPARISONS},
              "cpu_hours_per_comparison": {c: 1.0 for c in M.COMPARISONS}, "planted_reference_epochs": 400,
              "references_under_V1": True, "settlement_source": "owner", "label_precision": 1.0} | over
    for name, value in values.items():
        t["from_pilot"][name]["value"] = value
    return t


def test_a_frozen_file_is_checked():
    assert M.require_frozen(frozen())
    assert M.require_frozen(frozen(settlement_source="owner+reference", label_precision=0.96))
    for over, words in (({"settlement_source": "owner+reference", "label_precision": 0.94}, "at least 0.95"),
                        ({"settlement_source": "reference"}, "settlement source"),
                        ({"cpu_hours_per_comparison": {c: 25.0 for c in M.COMPARISONS}}, "over the ceiling"),
                        ({"n_per_comparison": {"capability": 12}}, "exactly the comparisons"),
                        ({"references_under_V1": 1}, "true or false"), ({"gap_count_k": 0}, "k")):
        with pytest.raises(ValueError, match=words):
            M.require_frozen(frozen(**over))


# ---- the claim rule on constructed paired data ----------------------------------------------------------------------

CONTROLS = {"no_op": {"estimate": 0.0, "lower": 0.0, "upper": 0.0, "margin": 0.0, "direction": "lower",
                      "kind": "control"}}
SIMPLE = ("information_v1", "threshold_grid", "defer_below_confidence", "reference_at_gain_share")
CAPABILITY = {"unchanged": "harm", **{c: "gating" for c in SIMPLE}}


def data(offsets: dict, by_vector: dict | None = None, roles: dict | None = None, same: dict | None = None):
    """{vector: {arm: {individual: base + offset + a little noise of its own}}}; `by_vector` overrides offsets per
    vector; `same`: {arm: arm it copies exactly}."""
    base = np.random.default_rng(7).normal(-0.3, 0.3, N)
    out = {}
    for v in M.VECTORS:
        arms = {}
        for k, (arm, off) in enumerate(sorted((offsets | (by_vector or {}).get(v, {})).items())):
            noise = np.random.default_rng(100 + k).normal(0, 0.01, N)
            arms[arm] = {f"i{i:02d}": float(base[i] + off + noise[i]) for i in range(N)}
        for arm, src in (same or {}).items():
            arms[arm] = dict(arms[src])
        out[v] = arms
    return out, roles or CAPABILITY


def run(comparison, figures, roles, **kw):
    return M.claim(comparison, figures, roles, CONTROLS, frozen(), resamples=RESAMPLES, **kw)


def test_a_clear_gain_under_every_vector_is_supported():
    figures, roles = data({"unchanged": 0, **{c: 0.05 for c in SIMPLE}, "learned": 0.3})
    out = run("capability", figures, roles)
    assert out["word"] == "supported" and out["note"] is None
    assert {v: out["vectors"][v]["verdict"]["verdict"] for v in M.VECTORS} == dict.fromkeys(M.VECTORS, "supported")
    assert out["vectors"]["V1"]["conditions"]["gain_over_unchanged"]["margin"] == 0.05
    assert out["vectors"]["V3"]["conditions"]["gain_over_unchanged"]["margin"] == 0.0


def test_a_gain_under_v1_that_reverses_under_v3_is_not_supported():
    offsets = {"unchanged": 0, **{c: 0.05 for c in SIMPLE}, "learned": 0.3}
    figures, roles = data(offsets, {"V3": {"learned": -0.2}})
    out = run("capability", figures, roles)
    assert out["vectors"]["V1"]["verdict"]["verdict"] == "supported"
    assert out["vectors"]["V3"]["verdict"]["verdict"] == "harmful"
    assert out["word"] == "harmful" and out["note"] == "the gain under V1 reverses under V3"
    # reversed against a simple comparator only (still above the unchanged rule under V3): unsupported
    figures, roles = data(offsets, {"V3": {"learned": 0.1, "threshold_grid": 0.3}})
    out = run("capability", figures, roles)
    assert out["vectors"]["V3"]["verdict"]["verdict"] == "unsupported"
    assert out["word"] == "unsupported" and out["note"] == "the gain under V1 reverses under V3"


def test_a_learned_arm_equal_to_the_best_simple_comparator_is_unsupported():
    figures, roles = data({"unchanged": 0, **{c: 0.05 for c in SIMPLE}, "threshold_grid": 0.3, "learned": 0.3},
                          same={"learned": "threshold_grid"})
    out = run("capability", figures, roles)
    assert out["word"] == "unsupported" and out["note"] == M.SIMPLER
    assert "gain_over_threshold_grid" in out["vectors"]["V1"]["verdict"]["decided_by"]
    assert out["vectors"]["V1"]["conditions"]["gain_over_unchanged"]["lower"] > 0     # it does beat rules-v1


def test_experience_that_ties_generic_practice_says_so():
    roles = {"unchanged": "harm", "generic_practice": "gating"}
    figures, _ = data({"unchanged": 0, "generic_practice": 0.3, "learned": 0.3}, same={"learned": "generic_practice"})
    out = run("experience", figures, roles)
    assert out["word"] == "unsupported" and out["note"] == M.NOTES["generic_practice"]


def test_individual_arms_that_opened_no_gap_are_not_exercised():
    figures, roles = data({"unchanged": 0, **{c: 0 for c in SIMPLE}, "learned": 0},
                          same={"learned": "unchanged", **{c: "unchanged" for c in SIMPLE}})
    gaps = {f"i{i:02d}": (1 if i < 2 else 0) for i in range(N)}             # 10 of 12 opened none: 0.83 >= 0.8
    out = run("capability", figures, roles, gaps=gaps)
    assert out["word"] == "not_exercised"
    assert out["not_exercised"] == [f"i{i:02d}" for i in range(2, N)]
    assert out["vectors"]["V1"]["conditions"]["gain_over_unchanged"]["unchanged"] == pytest.approx(10 / 12)


def test_a_failed_control_voids_and_bad_inputs_are_refused():
    figures, roles = data({"unchanged": 0, **{c: 0.05 for c in SIMPLE}, "learned": 0.3})
    failed = {"no_op": dict(CONTROLS["no_op"], estimate=0.1, upper=0.1)}
    assert M.claim("capability", figures, roles, failed, frozen(), resamples=RESAMPLES)["word"] == "void"
    with pytest.raises(ValueError, match="n = 13"):
        M.claim("capability", figures, roles, CONTROLS, frozen(n_per_comparison={c: 13 for c in M.COMPARISONS}),
                resamples=RESAMPLES)
    with pytest.raises(ValueError, match="V1, V2, V3"):
        run("capability", {"V1": figures["V1"]}, roles)
    dropped = copy.deepcopy(figures)
    del dropped["V2"]["threshold_grid"]["i03"]
    with pytest.raises(ValueError, match="none dropped or added"):
        run("capability", dropped, roles)
    with pytest.raises(ValueError, match="not a comparison"):
        run("learning_improved", figures, roles)
    with pytest.raises(ValueError):
        M.paired({"a": 1.0, "b": 2.0}, {"a": 1.0, "c": 2.0})


def test_persistence_is_non_inferiority_to_the_arm_tested_immediately():
    roles = {"unchanged": "harm", "immediately": "ablation"}
    kept, _ = data({"unchanged": 0, "immediately": 0.3, "after_restart": 0.29})
    out = run("persistence_restart", kept, roles, candidate="after_restart")
    assert out["word"] == "supported"
    assert out["vectors"]["V1"]["conditions"]["non_inferior_to_immediately"]["margin"] == 0.025
    lost, _ = data({"unchanged": 0, "immediately": 0.3, "after_restart": 0.2})
    out = run("persistence_restart", lost, roles, candidate="after_restart")
    assert out["word"] == "unsupported" and out["note"] == "not kept within the retention tolerance of immediately"


def test_paired_differences_by_individual():
    out = M.paired({"i1": 1.0, "i2": 0.5, "i3": 0.0}, {"i1": 0.5, "i2": 0.5, "i3": 0.5})
    assert out["differences"] == [0.5, 0.0, -0.5] and out["mean"] == 0.0 and out["n"] == 3
