"""A candidate by plain search, its fresh-process test and the one keep rule (RECURSIVE R3-A2, spec 7 items 5 and 6,
15.2, 15.4, 16.1). The constructed signature where rules-v1 is plainly poor is NOISY: a camera stratum of region d
whose readings are wrong a third of the time (beliefs assume a tenth, so rules-v1 acts confidently and wrongly), whose
world changes often, and whose references rarely arrive; under V1 rules-v1 scores about -0.7 per decision there and
"defer everything" about 0."""
import json
import os
import subprocess
import time

import numpy as np
import pytest

from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import candidate, policy, practice, record

NOISY = {"stratum": "d.camera", "noise": 0.32, "change_rate": 10.0, "reference_reliability": 0.1,
         "cost_vector": "V1"}
T0 = 1_800_000_000.0


def _owner(path=":memory:"):
    """An individual with a decision and a gap resting on it."""
    db = store.create(path, T0)
    evidence.start_epoch(db, "desk", T0)
    for i in range(6):
        evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": "camera", "action": i % 2, "bit": 1,
                              "root": "cam"}, T0 + 1 + i)
    executive.decide(db, "desk", T0 + 100, record=True)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", now=T0 + 200, refs=[("decision", did)],
                          boundary={"state_version": 3, "horizon": 8, "settled": 5, "wrong": 3})
    return db, gap


def _tables(db):
    names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                      "ORDER BY name")]
    return {n: db.execute(f"SELECT * FROM {n} ORDER BY rowid").fetchall() for n in names}


def _in_process(params, parent, spec):
    """The fresh process's own work, run here (the same function the child runs) for the keep rule's error tests."""
    return candidate._child(json.dumps(candidate.payload(params, parent, spec))) | {"failed": None}


def _spec(seeds, signature, costs="V1", horizon=10, generic=False):
    return {"seeds": list(seeds), "digests": [], "signature": signature, "generic": generic, "horizon": horizon,
            "costs": costs, "train": [], "kept": []}


# ---- the starting points ----------------------------------------------------------------------------------------------

def test_learning_candidate_rules_like_reproduces_rules_v1():
    """RULES_LIKE chooses as rules-v1 in every region; the first difference, where there is one, is region a after an
    answered question (rules-v1 defers, RULES_LIKE requests a reference)."""
    compared = 0
    for seed in range(10):
        env = practice.environment(None, seed, generic=True, horizon=12)
        if practice.unsound(env):
            continue
        rules = [r["decision"] for r in practice.run(env, None)["records"]]
        like = [r["decision"] for r in practice.run(env, candidate.RULES_LIKE)["records"]]
        first = next((i for i, (a, b) in enumerate(zip(rules, like)) if a != b), None)
        assert first is None or (rules[first], like[first]) == ("defer", "test_reference")
        compared += 1
    assert compared >= 8


def test_learning_candidate_defer_everything_defers_where_it_decides():
    for seed in range(5):
        env = practice.environment(NOISY, seed, horizon=10)
        records = practice.run(env, candidate.DEFER_EVERYTHING)["records"]
        assert all(r["decision"] == "defer" for r in records if r["scored"])


# ---- the keep rule ----------------------------------------------------------------------------------------------------

def _result(diffs, parent=0.0, kept=(), interruptions=(0, 0), decisions=100):
    first = {"candidate": [parent + d for d in diffs], "parent": [parent] * len(diffs),
             "candidate_interruptions": interruptions[0], "parent_interruptions": interruptions[1],
             "decisions": decisions}
    rest = [{"candidate": [k] * 4, "parent": [0.0] * 4, "candidate_interruptions": 0, "parent_interruptions": 0,
             "decisions": 40} for k in kept]
    return {"sets": [first] + rest, "failed": None}


def test_learning_candidate_t_quantile():
    assert candidate.t_quantile(0.95, 10) == pytest.approx(1.8125, abs=2e-3)
    assert candidate.t_quantile(0.95, 5) == pytest.approx(2.015, abs=5e-3)
    assert candidate.t_quantile(0.95, 1000) == pytest.approx(1.6464, abs=1e-3)


def test_learning_candidate_keep_rule():
    good = candidate.keep(_result([0.3, 0.25, 0.35, 0.3, 0.28, 0.32]))
    assert good["word"] == "eligible" and good["observation"] is None and good["gain_low"] > 0
    assert good["words"] == "passed its own practice test"
    noisy = candidate.keep(_result([1.0, -0.9, 0.8, -0.7, 0.6, -0.5]))
    assert (noisy["word"], noisy["observation"]) == ("rejected", "more_variants")
    small = candidate.keep(_result([0.02, 0.03, 0.02, 0.03, 0.02, 0.03]))
    assert (small["word"], small["observation"]) == ("rejected", "larger_gain")
    worse = candidate.keep(_result([-0.2, -0.1, -0.3, -0.2]))
    assert (worse["word"], worse["observation"]) == ("rejected", "new_outcomes")
    assert worse["words"] == "did not pass its own practice test"
    forgets = candidate.keep(_result([0.3, 0.25, 0.35, 0.3], kept=(0.0, -0.2)))
    assert (forgets["word"], forgets["observation"]) == ("rejected", "earlier_sets_kept")
    loud = candidate.keep(_result([0.3, 0.25, 0.35, 0.3], interruptions=(60, 10), decisions=100))
    assert (loud["word"], loud["observation"]) == ("rejected", "fewer_interruptions")
    allowed = candidate.keep(_result([0.3, 0.25, 0.35, 0.3], interruptions=(40, 10), decisions=100))
    assert allowed["word"] == "eligible"            # under KEEP_INTERRUPTION_RATE
    failed = candidate.keep({"sets": [], "failed": "timeout"})
    assert (failed["word"], failed["observation"]) == ("abstained", "test_completes")
    assert set(candidate.REJECTION_OBSERVATIONS) >= {"more_variants", "larger_gain", "new_outcomes",
                                                     "earlier_sets_kept", "fewer_interruptions", "test_completes"}
    for word in candidate.REJECTION_OBSERVATIONS:
        assert word in record.JSON_WORDS


MID = {"stratum": "d.camera", "noise": 0.12, "change_rate": 3.0, "reference_reliability": 0.6, "cost_vector": "V1"}
QUIET = {"stratum": "d.camera", "noise": 0.05, "change_rate": 0.5, "reference_reliability": 0.9, "cost_vector": "V1"}


def test_learning_candidate_null_is_not_kept():
    """Real nulls against the search's best, over 20 seeds: on even seeds the best with every searched number moved
    (sd 1, doubled until it changes a decision on one of four variants), on odd seeds one of the search's own
    non-best outputs. At most 2 of 20 are kept (measured when written: 0 of 20)."""
    db, gap = _owner()
    proposals, real = [], candidate._episodes

    def spy(envs, params, costs, weights=None, frames=None):
        if params is not None:
            proposals.append(tuple(params))
        return real(envs, params, costs, weights, frames)

    candidate._episodes = spy
    try:
        found = candidate.search(db, gap, 1500, 11, signature=MID, now=T0, n_train=6, n_test=4, horizon=10)
    finally:
        candidate._episodes = real
        db.close()
    best = tuple(found["parameters"])
    others = list(dict.fromkeys(p for p in proposals if p != best))
    assert len(others) >= 10
    part = practice.generator_part(practice.signature(MID))
    kept = []
    for k in range(20):
        envs, seeds = practice.variants(MID, range(50_000 + 1000 * k, 50_000 + 1000 * k + 300), 12, horizon=10)
        if k % 2 == 0:
            rng, scale = np.random.default_rng(900 + k), 1.0
            while True:
                null = list(best)
                for i in candidate.SEARCH_ORDER:
                    null[i] += float(rng.normal(0.0, scale))
                null = policy.check(null)
                if any([r["decision"] for r in practice.run(e, null)["records"]]
                       != [r["decision"] for r in practice.run(e, best)["records"]] for e in envs[:4]):
                    break
                scale *= 2
        else:
            null = others[(k // 2) % len(others)]
        kept.append(candidate.keep(_in_process(null, best, _spec(seeds, part)))["word"] == "eligible")
    assert sum(kept) <= 2, kept


def test_learning_candidate_harmful_is_rejected():
    """Acting wherever it may, against a parent that defers, on NOISY: rejected."""
    act = list(candidate.DEFER_EVERYTHING)
    act[candidate._BIAS] = 5.0
    envs, seeds = practice.variants(NOISY, range(2000, 2200), 12, horizon=10)
    result = _in_process(policy.check(act), candidate.DEFER_EVERYTHING, _spec(seeds, practice.generator_part(
        practice.signature(NOISY))))
    kept = candidate.keep(result)
    assert kept["word"] == "rejected" and kept["gain"] < 0


# ---- the search, the fresh process and the record -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def planted():
    """One search from rules-v1 on NOISY and its trial: the planted better policy (defer everything, about 0.7 per
    decision above rules-v1 there) is found and kept."""
    db, gap = _owner()
    before = _tables(db)
    found = candidate.search(db, gap, 900, 3, signature=NOISY, now=T0 + 300, n_train=6, n_test=12, horizon=10)
    kept = candidate.trial(db, found, now=T0 + 400)
    yield db, gap, before, found, kept
    db.close()


def test_learning_candidate_planted_better_is_found_and_kept(planted):
    db, gap, _, found, kept = planted
    assert found["done"] and found["candidate"] is not None
    assert found["parent_utility"] < -0.3 and found["gain"] > 0.3
    assert found["label"] == "defer_everything"             # it merely defers everything: labelled so
    assert kept["word"] == "eligible", kept
    row = db.execute("SELECT state, rule_word, parent_id, gap_id, destination, payload, training, test FROM "
                     "learning_candidates WHERE id=?", (found["candidate"],)).fetchone()
    assert row[:5] == ("eligible", "eligible", None, gap, "procedural")
    assert json.loads(row[5])["parameters"] == found["parameters"]
    assert json.loads(row[6])["arm"] == "defer_everything"
    assert json.loads(row[7])["gain_low"] > 0
    # nothing was applied: no candidate is active and the rule in force is unchanged
    assert record.active(db) is None and store.config(db).executive_rule == "rules-v1"


def test_learning_candidate_finds_and_keeps_what_only_a_step_reaches():
    """On QUIET, "act where it may, defer elsewhere" beats rules-v1 and every start: DEFER_EVERYTHING with the act bias
    one coordinate step up (ties go to act). The search finds it by that step, and its test keeps it. (Seed 21 and
    36 test variants since practice-v2, RECURSIVE R4-B: the generator's version enters every draw; re-probed, the
    step is found on seeds 1, 3, 6, 14, 15, 19 and 21, and kept on 1, 14 and 21 at 36 variants.)"""
    db, gap = _owner()
    found = candidate.search(db, gap, 1500, 21, signature=QUIET, now=T0, n_train=6, n_test=36, horizon=10)
    params = tuple(found["parameters"])
    assert params not in (candidate.DEFER_EVERYTHING, candidate.RULES_LIKE) and found["start"] == "defer_everything"
    assert [i for i in range(policy.SIZE) if params[i] != candidate.DEFER_EVERYTHING[i]] == [candidate._BIAS]
    assert params[candidate._BIAS] == candidate.DEFER_EVERYTHING[candidate._BIAS] + candidate.SEARCH_STEP
    kept = candidate.trial(db, found, now=T0 + 1)
    assert kept["word"] == "eligible" and kept["gain_low"] > 0 and kept["spent"] <= 1500
    db.close()


def test_learning_candidate_writes_its_experiments(planted):
    db, gap, before, found, kept = planted
    rows = db.execute("SELECT kind, execution, design, budget, cost, result, result_word, state FROM "
                      "learning_experiments WHERE gap_id=? ORDER BY created_at, kind", (gap,)).fetchall()
    assert [r[0] for r in rows] == ["search", "test"]
    search, test = ({"design": json.loads(r[2]), "budget": json.loads(r[3]), "cost": json.loads(r[4]),
                     "result": json.loads(r[5]), "word": r[6], "state": r[7]} for r in rows)
    assert search["design"]["prediction"] == {"gain": candidate.KEEP_MIN_GAIN}
    assert search["budget"] == {"decisions": 900}
    assert search["design"]["seeded"] is False and search["design"]["states"] == 0     # the gap holds no trace
    assert search["design"]["variants"] == found["state"]["train"]["digests"]        # whole digests
    # the test's decisions are the search's reserve, charged to the same night's budget
    assert test["budget"]["decisions"] == found["reserve"]
    assert 0 < search["cost"]["decisions"] <= 900 - found["reserve"]
    assert search["cost"]["decisions"] + test["cost"]["decisions"] == kept["spent"] <= 900
    assert search["result"]["arm"] == "defer_everything" and search["word"] == "as_predicted"
    assert test["design"]["prediction"]["gain"] == pytest.approx(found["gain"], abs=1e-6)
    assert test["word"] == "as_predicted" and test["state"] == "done"
    assert test["cost"]["decisions"] == test["budget"]["decisions"]
    # only the learning record changed in the owner's file
    after = _tables(db)
    assert {n for n in after if after[n] != before[n]} <= {"learning_experiments", "learning_candidates", "meta"}


def test_learning_candidate_retention_tests_earlier_kept_sets(planted):
    """A later gap's test runs the earlier gap's kept test set again, paired, and keep() reads its loss."""
    db, gap, _, found, _ = planted
    executive.decide(db, "desk", T0 + 500, record=True)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    later = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=T0 + 600, refs=[("decision", did)],
                            boundary={"state_version": 4, "horizon": 9, "settled": 6, "wrong": 3})
    kept = candidate.kept_sets(db, later, "V1")
    assert [k["seeds"] for k in kept] == [found["state"]["test"]["seeds"][:candidate.RETENTION_VARIANTS]]
    assert candidate.kept_sets(db, gap, "V1") == []                 # a gap's own set is not an earlier one
    spec = _spec(found["state"]["test"]["seeds"][:4], found["state"]["signature"]) | {"kept": kept}
    body = candidate.payload(candidate.DEFER_EVERYTHING, None, spec)
    assert len(body["sets"]) == 2
    result = _in_process(candidate.DEFER_EVERYTHING, None, spec)
    assert len(candidate.keep(result)["retention"]) == 1
    design = json.loads(db.execute("SELECT design FROM learning_experiments WHERE kind='test'").fetchone()[0])
    assert design["variants"] == found["state"]["test"]["digests"]  # recorded whole


def test_learning_candidate_train_and_test_are_disjoint(planted):
    _, _, _, found, _ = planted
    state = found["state"]
    assert all(s % 2 == 0 for s in state["train"]["seeds"]) and all(s % 2 == 1 for s in state["test"]["seeds"])
    assert not set(state["train"]["digests"]) & set(state["test"]["digests"])
    spec = candidate.test_set(state)
    assert candidate.test(found["parameters"], None, spec | {"train": spec["digests"][:1]}) == \
        {"sets": [], "failed": "overlap"}


def test_learning_candidate_budget_is_respected_to_the_decision():
    db, gap = _owner()
    whole = candidate.search(db, gap, 400, 5, signature=NOISY, now=T0, n_train=4, n_test=4, horizon=10)
    train = [practice.environment(whole["state"]["signature"], s, horizon=10) for s in whole["state"]["train"]["seeds"]]
    test = [practice.environment(whole["state"]["signature"], s, horizon=10) for s in whole["state"]["test"]["seeds"]]
    one = sum(e["design"]["horizon"] for e in train)
    assert whole["reserve"] == 2 * sum(e["design"]["horizon"] for e in test)   # candidate and parent, each variant
    assert whole["state"]["evaluations"] < candidate.SEARCH_EVALUATIONS
    assert whole["done"] and 400 - whole["reserve"] - one < whole["spent"] <= 400 - whole["reserve"]
    db4, gap4 = _owner()
    capped = candidate.search(db4, gap4, 400, 5, signature=NOISY, now=T0, n_train=4, n_test=4, horizon=10,
                              evaluations=4)
    assert capped["done"] and capped["state"]["evaluations"] == 4 and capped["spent"] == 4 * one
    db4.close()
    # in slices: the same search, the same spend, the same numbers
    db2, gap2 = _owner()
    part = candidate.search(db2, gap2, 400, 5, signature=NOISY, now=T0, n_train=4, n_test=4, horizon=10,
                            slice_budget=one + 1)
    assert not part["done"] and part["spent_here"] <= one + 1
    running = db2.execute("SELECT state, design, result FROM learning_experiments").fetchone()
    assert running[0] == "running" and json.loads(running[1])["prediction"] and running[2] is None
    while not part["done"]:
        part = candidate.search(db2, gap2, 400, 5, now=T0, slice_budget=one + 1, resume=part["state"])
        assert part["spent_here"] <= one + 1
    assert (part["spent"], part["parameters"], part["utility"]) == (whole["spent"], whole["parameters"],
                                                                     whole["utility"])
    # determinism by seed, and another seed draws other variants
    db3, gap3 = _owner()
    other = candidate.search(db3, gap3, 200, 6, signature=NOISY, now=T0, n_train=4, n_test=4, horizon=10)
    assert not set(other["state"]["train"]["digests"]) & set(whole["state"]["train"]["digests"])
    for conn in (db, db2, db3):
        conn.close()


def test_learning_candidate_parent_is_the_active_candidate():
    db, gap = _owner()
    parent = record.propose(db, gap, destination="procedural", payload={"parameters": list(candidate.RULES_LIKE),
                                                                        "sha256": candidate.features.DIGEST}, now=T0)
    record.judge(db, parent, training={"n": 1}, divergence=0.0, test={"n": 1}, rule_word="eligible", now=T0)
    record.activate(db, parent, T0)
    found = candidate.search(db, gap, 500, 2, signature=NOISY, now=T0 + 1, n_train=4, n_test=4, horizon=10)
    assert found["state"]["parent"] == list(candidate.RULES_LIKE) and found["parent_utility"] is not None
    if found["candidate"] is not None:
        row = db.execute("SELECT parent_id, generation FROM learning_candidates WHERE id=?",
                         (found["candidate"],)).fetchone()
        assert row == (parent, 1)
    db.close()


def test_learning_candidate_fresh_process_gets_numbers_and_seeds_only(tmp_path, monkeypatch):
    owner = tmp_path / "owner.sqlite"
    db, gap = _owner(owner)
    found = candidate.search(db, gap, 200, 4, signature=NOISY, now=T0, n_train=3, n_test=3, horizon=8)
    db.close()
    spec = candidate.test_set(found["state"])
    params = found["parameters"]
    seen = {}

    class Spy(subprocess.Popen):        # the child is started in its own process group and polled (RECURSIVE R3-A3)
        def __init__(self, args, **kw):
            seen.update(args=args, **kw)
            seen["listing"] = os.listdir(kw["cwd"])
            super().__init__(args, **kw)

        def communicate(self, input=None, timeout=None):
            if input is not None:
                seen["input"] = input
            return super().communicate(input, timeout)

    monkeypatch.setattr(candidate.subprocess, "Popen", Spy)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    out = candidate.test(params, None, spec)
    assert out["failed"] is None and len(out["sets"][0]["candidate"]) == 3
    body = json.loads(seen["input"])
    assert set(body) == {"candidate", "parent", "costs", "sets"}
    assert all(set(s) == {"seeds", "signature", "generic", "horizon"} for s in body["sets"])
    assert len(body["candidate"]) == policy.SIZE and body["parent"] is None
    assert all(isinstance(v, (int, float)) for s in body["sets"] for v in [*s["seeds"], *s["signature"].values()]
               if not isinstance(v, str))
    assert seen["args"][1] == "-I" and seen["args"][-1] == "--test"
    text = json.dumps([seen["args"], seen["env"], seen["input"]])
    assert str(owner) not in text and "owner.sqlite" not in text and "training" not in seen["input"]
    assert seen["listing"] == [] and os.path.basename(seen["cwd"]).startswith("learning-scratch-")
    assert seen["env"]["HOME"] == seen["cwd"]
    assert os.listdir(scratch) == []                # the scratch directory is gone


def test_learning_candidate_killed_test_leaves_no_scratch(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    envs, seeds = practice.variants(NOISY, range(300, 400), 6, horizon=10)
    spec = _spec(seeds, practice.generator_part(practice.signature(NOISY))) | {"digests": [e["digest"] for e in envs]}
    out = candidate.test(candidate.DEFER_EVERYTHING, None, spec, timeout=0.5)
    assert out == {"sets": [], "failed": "timeout"}
    assert not [p for p in os.listdir(scratch) if p.startswith("learning-scratch-")]
    assert candidate.keep(out)["word"] == "abstained"


def test_learning_candidate_test_sweeps_stale_scratch(tmp_path, monkeypatch):
    """A test starts by removing this user's scratch directories older than TEST_TIMEOUT; a fresh one stays."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    old, fresh, other = (scratch / name for name in ("learning-scratch-old", "learning-scratch-fresh", "unrelated"))
    for path in (old, fresh, other):
        path.mkdir()
        (path / "left").write_text("x")
    stale = os.stat(old).st_mtime - candidate.TEST_TIMEOUT - 60
    os.utime(old, (stale, stale))
    os.utime(other, (stale, stale))
    spec = _spec([1], {}) | {"digests": ["a" * 64], "train": ["a" * 64]}
    assert candidate.test(candidate.RULES_LIKE, None, spec) == {"sets": [], "failed": "overlap"}
    assert sorted(os.listdir(scratch)) == ["learning-scratch-fresh", "unrelated"]


# ---- the launch seam (RECURSIVE R3-A4): candidate.LAUNCHER ---------------------------------------------------------------

class _Delegate:
    """A launcher's handle that runs the process here (a stand-in for one started elsewhere): no pid, ended by end()."""

    def __init__(self, argv, env, cwd, stdin):
        self._p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=env, cwd=cwd, text=True, start_new_session=True)
        self._stdin = stdin

    @property
    def returncode(self):
        return self._p.returncode

    def communicate(self, input=None, timeout=None):
        given, self._stdin = self._stdin, None
        return self._p.communicate(given, timeout)

    def end(self):
        self._p.kill()
        self._p.communicate()


class _Never:
    """A launcher's handle with no pid whose process never ends by itself; end() ends it."""

    returncode = None

    def __init__(self, ended):
        self.ended = ended

    def communicate(self, input=None, timeout=None):
        time.sleep(timeout or 0)
        raise subprocess.TimeoutExpired("elsewhere", timeout)

    def end(self):
        self.ended.append(1)
        self.returncode = -9


def _scratch(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    return scratch


def test_learning_candidate_launcher_is_handed_what_the_product_launches(tmp_path, monkeypatch):
    """The launcher gets the product's own argv, environment, stdin and timeout (the working directory and HOME and
    TMPDIR are each test's own fresh folder), and the test reads its handle's output as the product's own."""
    scratch = _scratch(tmp_path, monkeypatch)
    db, gap = _owner()
    spec = candidate.test_set(candidate.search(db, gap, 200, 4, signature=NOISY, now=T0, n_train=3, n_test=3,
                                               horizon=8)["state"])
    db.close()
    own = {}

    class Spy(subprocess.Popen):
        def __init__(self, args, **kw):
            own.update(argv=args, **kw)
            super().__init__(args, **kw)

        def communicate(self, input=None, timeout=None):
            if input is not None:
                own["stdin"] = input
            return super().communicate(input, timeout)

    monkeypatch.setattr(candidate.subprocess, "Popen", Spy)
    product = candidate.test(candidate.RULES_LIKE, None, spec, timeout=120)
    monkeypatch.undo()
    assert os.listdir(scratch) == []
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(scratch))
    handed = {}

    def launcher(argv, *, env, cwd, stdin, timeout):
        handed.update(argv=argv, env=env, cwd=cwd, stdin=stdin, timeout=timeout)
        return _Delegate(argv, env, cwd, stdin)
    monkeypatch.setattr(candidate, "LAUNCHER", launcher)
    killed = []
    monkeypatch.setattr(os, "killpg", lambda *a: killed.append(a))
    theirs = candidate.test(candidate.RULES_LIKE, None, spec, timeout=120)
    assert product["failed"] is None and theirs == product
    assert handed["argv"] == own["argv"] and handed["stdin"] == own["stdin"] and handed["timeout"] == 120
    assert sorted(handed["env"]) == sorted(own["env"]) and handed["env"]["HOME"] == handed["cwd"]
    assert {k: v for k, v in handed["env"].items() if k not in ("HOME", "TMPDIR")} == \
        {k: v for k, v in own["env"].items() if k not in ("HOME", "TMPDIR")}
    assert os.path.basename(handed["cwd"]).startswith("learning-scratch-") and not os.path.exists(handed["cwd"])
    assert killed == [] and os.listdir(scratch) == []


def test_learning_candidate_a_launcher_without_a_pid_is_ended_by_its_own_end(tmp_path, monkeypatch):
    """At the timeout and at stop() the product ends a launcher's process by end(), never os.killpg (a handle has no
    pid), reads `timeout` or `stopped` as for its own child, and removes the folder."""
    scratch = _scratch(tmp_path, monkeypatch)
    ended, killed = [], []
    monkeypatch.setattr(candidate, "LAUNCHER", lambda argv, **kw: _Never(ended))
    monkeypatch.setattr(os, "killpg", lambda *a: killed.append(a))
    spec = _spec([1], {}) | {"digests": ["a" * 64]}
    began = time.monotonic()
    assert candidate.test(candidate.RULES_LIKE, None, spec, timeout=0.6) == {"sets": [], "failed": "timeout"}
    assert time.monotonic() - began < 5
    assert candidate.test(candidate.RULES_LIKE, None, spec, stop=lambda: True) == {"sets": [], "failed": "stopped"}
    assert ended == [1, 1] and killed == [] and os.listdir(scratch) == []

    def refused(argv, **kw):
        raise OSError("no process can be started here")
    monkeypatch.setattr(candidate, "LAUNCHER", refused)
    assert candidate.test(candidate.RULES_LIKE, None, spec) == {"sets": [], "failed": "start"}
    assert os.listdir(scratch) == []


@pytest.mark.parametrize("how", ["stop", "timeout"])
def test_learning_candidate_a_launchers_interrupted_test_is_the_products(tmp_path, monkeypatch, how):
    """A test interrupted through a launcher (stop(), or a timeout the caller set below TEST_TIMEOUT) is treated as the
    product's own interrupted child: the candidate left `proposed`, the experiment `stopped` with the word
    `interrupted`, charged the elapsed share of the reserve at `rate`."""
    _scratch(tmp_path, monkeypatch)
    rate = 0.01
    ways = {"stop": {"stop": lambda: True}, "timeout": {"timeout": 0.6}}

    def interrupted(launcher):
        db, gap = _owner()
        found = candidate.search(db, gap, 900, 3, signature=NOISY, now=T0 + 300, n_train=6, n_test=12, horizon=10)
        monkeypatch.setattr(candidate, "LAUNCHER", launcher)
        out = candidate.trial(db, found, now=T0 + 400, rate=rate, **ways[how])
        monkeypatch.setattr(candidate, "LAUNCHER", None)
        cand = db.execute("SELECT state, rule_word FROM learning_candidates").fetchall()
        test = db.execute("SELECT state, result, result_word, cost FROM learning_experiments WHERE kind='test'"
                          ).fetchone()
        db.close()
        cost = json.loads(test[3])
        assert abs(out["decisions"] - min(found["reserve"], int(cost["wall_seconds"] / rate))) <= 1
        return (out["interrupted"], out["word"], out["observation"], cand, test[:3],
                out["decisions"] == cost["decisions"])

    ended = []
    theirs = interrupted(lambda argv, **kw: _Never(ended))
    assert ended == [1]
    if how == "stop":           # the product's own child stopped the same way
        assert interrupted(None) == theirs
    assert theirs == (True, None, None, [("proposed", None)], ("stopped", '{"stopped":"interrupted"}', "not_run"),
                      True)


def test_learning_candidate_child_runs_only_this_copy(tmp_path):
    """The child's path holds this copy's directory just before the first site-packages entry, never first; a
    directory without this copy is refused (whatever copy of neuroscifi the interpreter would otherwise import)."""
    probe = candidate._PLACE + ("i = sys.path.index(root); "
                                "print(i, next(j for j, p in enumerate(sys.path) if 'site-packages' in p "
                                "or 'dist-packages' in p))")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    run = subprocess.run([candidate.sys.executable, "-I", "-c", probe, str(candidate.PACKAGE_PARENT)], env=env,
                         cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    at, site = (int(v) for v in run.stdout.split())
    assert at >= 1 and at == site - 1
    empty = tmp_path / "empty"
    empty.mkdir()
    refused = subprocess.run([candidate.sys.executable, "-I", "-c", candidate._BOOT, str(empty), "--test"],
                             env=env, cwd=tmp_path, capture_output=True, text=True, timeout=60, input="{}")
    assert refused.returncode != 0 and refused.stdout == ""
    assert "only this copy" in refused.stderr or "No module named 'neuroscifi'" in refused.stderr


def test_learning_candidate_design_records_nearest_state_seeding():
    db, gap = _owner()
    states = [practice.early_state(e) for e in practice.variants(NOISY, range(40), 6, horizon=8)[0]]
    states = [x for x in states if x is not None][:3]
    found = candidate.search(db, gap, 400, 7, signature=NOISY | {"states": states}, now=T0, n_train=3, n_test=3,
                             horizon=8)
    design = json.loads(db.execute("SELECT design FROM learning_experiments WHERE id=?",
                                   (found["experiment"],)).fetchone()[0])
    assert found["state"]["seeded"] and (design["seeded"], design["states"]) == (True, len(states))
    db.close()


def test_learning_candidate_child_refuses_anything_but_numbers_and_seeds():
    good = candidate.payload(candidate.RULES_LIKE, None, _spec([1], {}))
    with pytest.raises(ValueError):
        candidate._child(json.dumps(good | {"database": "/home/x/individual.sqlite"}))
    with pytest.raises(ValueError):
        candidate._child(json.dumps(good | {"sets": [good["sets"][0] | {"training": [1.0]}]}))
