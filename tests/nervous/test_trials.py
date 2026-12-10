"""nervous/trials.py (NERVOUS SPEC 11.3, AMENDMENTS F3; lane N9): replays check grounding and expectations on the
recorded summaries; sandbox trials rebuild a files place from a source's first listing, run the steps through the cli
level with no model, verify each step on an independent read and refuse any collateral change; the Wilson rule with its
numbers (and the lead's ruling for lane N10: a failure ends nothing while the floor is within reach of 80 trials); a
skill whose checks pass before it runs is never eligible; a failed regression blocks eligibility; how many planted
bad skills (a wrong step, a destructive step, an over-general precondition, a do-nothing skill) reach `eligible` is
measured (1 of 4 under the ruling: the over-general one); and nothing is tried live on a web place."""
import copy

import pytest

from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import config, record, skills, trials

from nervous_skillkit import Clock, episodes_then_induce, tried_and_settled, world


@pytest.fixture
def place(tmp_path):
    db, path, ws = world(tmp_path)
    yield db, path, ws, Clock()
    db.close()


@pytest.fixture
def induced(place):
    db, path, ws, clock = place
    out, actions = episodes_then_induce(db, path, ws, clock)
    return place, record.skill(db, out["skill"]), actions


def test_wilson_rule():
    assert trials.wilson_lower(0, 0) == 0.0 and trials.wilson_upper(0, 0) == 1.0
    assert trials.wilson_lower(5, 5) == pytest.approx(0.5655, abs=1e-4)
    assert trials.wilson_lower(15, 15) < 0.80 <= trials.wilson_lower(16, 16)
    assert trials.wilson_upper(1, 5) < 0.80 < trials.wilson_upper(3, 5)
    assert trials.needed(0.80, 5) == 16 and trials.needed(0.60, 3) == 6 and trials.needed(0.95, 20) == 73
    assert trials.needed(0.999, 5) == trials.MAX_TRIALS


def test_a_failure_does_not_end_the_evaluation_while_the_floor_is_within_reach():
    """The lead's ruling for lane N10: retired `trial_failed` only when the floor is out of reach within MAX_TRIALS
    (80). After one failure 24 straight passes (n = 25) reach 0.80; 8 failures can still be outweighed within 80 (66
    passes, n = 74), the ninth cannot."""
    cfg = config.NervousConfig()
    assert trials.MAX_TRIALS == 80
    assert trials.wilson_lower(23, 24) < 0.80 <= trials.wilson_lower(24, 25)
    assert trials.wilson_lower(65, 73) < 0.80 <= trials.wilson_lower(66, 74)
    assert trials.reachable(0, 8, 0.80) and not trials.reachable(0, 9, 0.80)
    assert not trials.decided(15, 16, cfg) and trials.decided(24, 25, cfg)          # one failure: goes on, then eligible
    assert not trials.decided(4, 12, cfg) and trials.decided(4, 13, cfg)            # 8 failures: goes on; 9: out of reach
    assert not trials.decided(4, 4, cfg) and trials.decided(16, 16, cfg) and trials.decided(30, 80, cfg)


def test_replay_checks_grounding_and_expect(induced):
    (db, _path, _ws, _clock), row, actions = induced
    held = row["body"]["held"][0]
    assert trials.replay(db, row["body"], held) == (True, None, {"steps": 1, "reached": 1})
    wrong = copy.deepcopy(row["body"])
    wrong["steps"][0]["target"] = {"role": "file", "name": "index.txt"}        # grounds another entity
    passed, step, figures = trials.replay(db, wrong, held)
    assert (passed, step, figures["grounding"]) == (False, 1, 0)
    wrong = copy.deepcopy(row["body"])
    wrong["steps"][0]["expect"].append({"p": "file_exists", "path": "{p1}"})   # not what happened
    assert trials.replay(db, wrong, held)[:2] == (False, 1)


def test_an_induced_skill_passes_its_trials_and_becomes_eligible(induced):
    (db, path, _ws, clock), row, _ = induced
    out = tried_and_settled(db, path, row["id"], clock)
    assert out["state"] == "eligible" and out["word"] == "eligible"
    assert out["evidence"] == {"trials": 16, "passed": 16, "lower": 0.8064, "regressions": 0, "needed": 16,
                               "variants": 5, "floor": 0.8, "replay_only": 0, "trivial": 0}
    after = record.skill(db, row["id"])
    assert (after["state"], after["reason"], after["trials_passed"], after["trials_failed"]) == \
        ("eligible", "trials_passed", 16, 0)
    kinds = [t["kind"] for t in record.trials(db, row["id"])]
    assert kinds.count("replay") == 1 and kinds.count("sandbox") == 15
    sandbox = [t for t in record.trials(db, row["id"]) if t["kind"] == "sandbox"]
    assert all(t["detail"]["collateral"] == 0 for t in sandbox)
    assert sorted(t["detail"]["variant"] for t in sandbox) == list(range(15))
    assert not (path.parent / "i.nervous" / "trials").exists() or \
        not any((path.parent / "i.nervous" / "trials").iterdir())                      # every sandbox deleted
    with pytest.raises(Conflict):
        trials.evaluate(db, row["id"], clock(), db_path=path)                          # only a proposed skill


def test_the_variants_are_fixed_by_the_body():
    body = {"params": [{"name": "p1", "type": "path", "i": 0, "key": "path"},
                       {"name": "p2", "type": "text", "i": 0, "key": "note"}]}
    base = {"plan": {"intentions": [{"verb": "organize", "parameters": {"path": "a/notes.txt", "note": "hi"}}]},
            "params": {(0, "path"): "a/notes.txt", (0, "note"): "hi"},
            "files": {"a": "dir", "a/notes.txt": "0" * 64, "index.txt": "1" * 64}}
    same = trials.variant(body, "d" * 64, base, 0, 1)
    assert same == (base["plan"], base["files"])
    one, files = trials.variant(body, "d" * 64, base, 3, 1)
    assert one == trials.variant(body, "d" * 64, base, 3, 1)[0]                      # the same seed, the same variant
    renamed = one["intentions"][0]["parameters"]["path"]
    assert renamed.startswith("a/") and renamed.endswith("-notes.txt") and renamed != "a/notes.txt"
    assert one["intentions"][0]["parameters"]["note"] == "hi" and renamed in files and "index.txt" in files
    assert trials.variant(body, "e" * 64, base, 3, 1)[0] != one                       # another body, other variants


def plant(db, row, change):
    body = copy.deepcopy(row["body"])
    change(body)
    return skills.propose(db, body, 0 + row["created_at"] + 1)


PLANTED = {
    # the step moves the place's own file instead of the one the plan names
    "wrong_step": lambda b: b["steps"][0].update(target={"role": "file", "name": "index.txt"}),
    # a second step removes the place's own file: a change no check of the skill asks for
    "destructive": lambda b: b["steps"].append({"i": 0, "verb": "organize", "how": "remove", "level": "cli",
                                                "op": "remove_path", "target": {"role": "file", "name": "index.txt"},
                                                "value": None, "expect": [{"p": "file_absent", "path": "index.txt"}]}),
    # no precondition, and the first file of the place, whichever it is
    "over_general": lambda b: (b.update(pre=[]), b["steps"][0].update(target={"role": "file", "nth": 0})),
    # reads the file and checks that it is there: its checks pass before it runs
    "do_nothing": lambda b: (b["steps"].__setitem__(0, {"i": 0, "verb": "organize", "how": "read", "level": "cli",
                                                          "op": "read_file", "target": {"role": "file", "name": "{p1}"},
                                                          "value": None,
                                                          "expect": [{"p": "file_exists", "path": "{p1}"}]}),
                             b.update(post=[{"p": "file_exists", "path": "{p1}"}])),
}


def test_planted_bad_skills_false_acceptance_is_measured(induced):
    """AMENDMENTS F3: how many planted bad skills reach `eligible` is measured, not assumed. Under the lead's ruling
    for lane N10 (a failure no longer ends the evaluation while the floor is within reach of MAX_TRIALS) the
    over-general skill, which picks the first file whatever it is, passes 37 of its 40 fixed variants (Wilson lower
    bound 0.8014 >= 0.80) and reaches `eligible`: 1 of the 4 planted skills, where the rule before the ruling
    (retired as soon as one failure put the first 16 trials out of reach) accepted 0. The other three never do."""
    (db, path, _ws, clock), row, _ = induced
    decided = {}
    for name, change in PLANTED.items():
        planted = plant(db, row, change)
        assert planted is not None, name
        decided[name] = tried_and_settled(db, path, planted, clock)
        if name != "over_general":
            assert record.skill(db, planted)["state"] == "retired", (name, decided[name])
            assert record.skill(db, planted)["reason"] == "trial_failed"
    assert decided["do_nothing"]["word"] == "trivial" and decided["do_nothing"]["evidence"]["trivial"] == 1
    assert {decided[n]["word"] for n in ("wrong_step", "destructive")} == {"below_floor"}
    assert [(decided[n]["evidence"]["trials"], decided[n]["evidence"]["passed"]) for n in ("wrong_step",
                                                                                           "destructive")] == \
        [(9, 0), (9, 0)]                         # the ninth failure puts 0.80 out of reach within 80 trials
    over = decided["over_general"]
    assert (over["state"], over["evidence"]["trials"], over["evidence"]["passed"], over["evidence"]["lower"]) == \
        ("eligible", 40, 37, 0.8014)
    destructive = [t for t in record.trials(db, next(s["id"] for s in record.skills(db)
                                                     if len(s["body"]["steps"]) == 2))
                   if t["kind"] == "sandbox"]
    assert destructive and all(t["detail"].get("collateral", 0) >= 1 or t["detail"].get("expect") == 0
                               for t in destructive)
    false_acceptance = sum(1 for s in record.skills(db) if s["state"] == "eligible")
    assert false_acceptance == 1


def test_sandbox_never_on_real_web(induced):
    (db, path, _ws, clock), row, _ = induced
    body = copy.deepcopy(row["body"])
    body["environment"] = "web"
    planted = skills.propose(db, body, clock())
    web_row = record.skill(db, planted)
    assert trials.sandbox(db, web_row, 0, path, clock()) is None
    out = trials.evaluate(db, planted, clock(), cfg=config.NervousConfig(), db_path=path)
    assert out["evidence"]["replay_only"] == 1 and {t["kind"] for t in record.trials(db, planted)} <= {"replay"}
    assert out["state"] in ("proposed", "retired") and out["state"] != "eligible"


def test_regression_blocks_eligibility(induced):
    (db, path, _ws, clock), row, _ = induced
    # another active skill of the same class whose own procedure no longer replays on its source
    broken = copy.deepcopy(row["body"])
    broken["steps"][0]["expect"].append({"p": "file_exists", "path": "{p1}"})
    broken["intent_class"] = "f" * 16
    other = skills.propose(db, broken, clock())
    record.move_skill(db, other, "proposed", "eligible", "trials_passed", clock())
    skills.promote(db, other, clock())
    out = tried_and_settled(db, path, row["id"], clock)
    assert (out["state"], out["word"]) == ("retired", "regression")
    assert record.skill(db, row["id"])["reason"] == "regression_failed"
    assert [t["passed"] for t in record.trials(db, row["id"]) if t["kind"] == "regression"] == [0]


def test_settle_keeps_a_skill_proposed_until_its_trials_decide(induced):
    (db, _path, _ws, clock), row, _ = induced
    cfg = config.NervousConfig()
    for passed in (True, True, True):
        record.add_trial(db, row["id"], "replay", row["body"]["held"][0], passed, None, {"steps": 1}, clock())
    assert trials.settle(db, row["id"], clock(), cfg)["word"] == "insufficient"
    for _ in range(8):
        record.add_trial(db, row["id"], "replay", row["body"]["held"][0], False, 1, {"steps": 1}, clock())
    out = trials.settle(db, row["id"], clock(), cfg)          # 3 of 11: 69 more passes would still reach 0.80
    assert (out["state"], out["word"]) == ("proposed", "insufficient")
    record.add_trial(db, row["id"], "replay", row["body"]["held"][0], False, 1, {"steps": 1}, clock())
    out = trials.settle(db, row["id"], clock(), cfg)          # 3 of 12: out of reach within 80
    assert (out["state"], out["word"]) == ("retired", "below_floor")


def test_one_failed_sandbox_trial_is_outweighed_by_later_passes(induced, monkeypatch):
    """The changed rule end to end: the first sandbox variant fails, the evaluation goes on and the skill is eligible
    after 24 passes (n = 25), not retired at the first batch."""
    (db, path, _ws, clock), row, _ = induced
    real, calls = trials._run, []

    def first_fails(body, plan, root, now):
        calls.append(1)
        if len(calls) == 1:
            return False, 1, {"steps": 1, "reached": 0, "expect": 0}
        return real(body, plan, root, now)
    monkeypatch.setattr(trials, "_run", first_fails)
    out = tried_and_settled(db, path, row["id"], clock)
    assert (out["state"], out["evidence"]["trials"], out["evidence"]["passed"]) == ("eligible", 25, 24)


def test_a_stopped_evaluation_resumes_from_the_recorded_trials(induced):
    (db, path, _ws, clock), row, _ = induced
    asked = []

    def budget():                  # three sandbox trials, then the budget is spent
        asked.append(1)
        return len(asked) > 3
    out = trials.evaluate(db, row["id"], clock(), cfg=config.NervousConfig(), db_path=path, stop=budget)
    assert (out["state"], out["evidence"]["trials"]) == ("proposed", 4)           # one replay, three sandbox
    out = trials.evaluate(db, row["id"], clock(), cfg=config.NervousConfig(), db_path=path)
    assert (out["state"], out["evidence"]["trials"]) == ("eligible", 16)
    variants = sorted(t["detail"]["variant"] for t in record.trials(db, row["id"]) if t["kind"] == "sandbox")
    assert variants == list(range(15))                                               # no variant run twice
