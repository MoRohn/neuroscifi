"""nervous/trials.py (NERVOUS SPEC 11.3, AMENDMENTS F3; lane N9): replays check grounding and expectations on the
recorded summaries; sandbox trials rebuild a files place from a source's first listing, run the steps through the cli
level with no model, verify each step on an independent read and refuse any collateral change; the Wilson rule with its
numbers (the lead's ruling R-13: the second failed trial retires; one failure needs 24 passes of 25); a skill whose
checks pass before it runs is never eligible; a failed regression blocks eligibility; how many planted bad skills (a
wrong step, a destructive step, an over-general precondition, a do-nothing skill) reach `eligible` is measured (0 of 4
under R-13); and nothing is tried live on a web place."""
import copy
from dataclasses import replace

import pytest

from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import config, record, skills, trials

from nervous_skillkit import NAMES, Clock, episodes_then_induce, tried_and_settled, world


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


def passes_needed(failures: int, cfg) -> int | None:
    """The fewest passes that make a skill with `failures` failed trials eligible under the rule, None if none do."""
    for passes in range(trials.MAX_TRIALS + 1):
        n = passes + failures
        if n > trials.MAX_TRIALS or failures > trials.MAX_FAILURES:
            return None
        if n >= cfg.trial_variants and trials.wilson_lower(passes, n) >= cfg.promotion_floor:
            return passes
    return None


def test_the_second_failure_retires_and_one_failure_needs_24_of_25():
    """The lead's ruling R-13: a proposed skill is retired `trial_failed` at its second failed trial, whatever the
    counts; with no failure 16 of 16 make it eligible, with one 24 of 25 (the trials go on until the bound reaches
    the floor or MAX_TRIALS are given)."""
    cfg = config.NervousConfig()
    assert (trials.MAX_TRIALS, trials.MAX_FAILURES, cfg.promotion_floor, cfg.trial_variants) == (80, 1, 0.80, 5)
    assert {f: passes_needed(f, cfg) for f in (0, 1, 2, 3)} == {0: 16, 1: 24, 2: None, 3: None}
    assert trials.wilson_lower(15, 15) < 0.80 <= trials.wilson_lower(16, 16)
    assert trials.wilson_lower(23, 24) < 0.80 <= trials.wilson_lower(24, 25)
    assert trials.wilson_lower(32, 34) >= 0.80                       # the earlier ruling's acceptance, refused now
    assert trials.reachable(0, 1, 0.80) and not trials.reachable(0, 2, 0.80) and not trials.reachable(78, 80, 0.80)
    assert not trials.decided(4, 4, cfg) and trials.decided(16, 16, cfg)            # no failure: 16 of 16
    assert not trials.decided(15, 16, cfg) and not trials.decided(23, 24, cfg)      # one failure: goes on ...
    assert trials.decided(24, 25, cfg)                                              # ... to 24 of 25
    assert trials.decided(0, 2, cfg) and trials.decided(3, 5, cfg) and trials.decided(30, 32, cfg)  # two: at once
    assert trials.decided(30, 80, cfg)                                              # MAX_TRIALS given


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
    assert one["intentions"][0]["parameters"]["note"] == "hi" and renamed in files
    assert trials.variant(body, "e" * 64, base, 3, 1)[0] != one                       # another body, other variants


def test_variants_move_what_the_skill_should_not_depend_on():
    """N18 defect 2: past the sources, a variant also moves the other files: their names (so their order), their
    count (one may go, new ones sorting before and after are added); the skill's own paths and its literals stay."""
    body = {"params": [{"name": "p1", "type": "path", "i": 0, "key": "path"},
                       {"name": "p2", "type": "path", "i": 0, "key": "to"}],
            "pre": [], "steps": [{"target": {"role": "file", "name": "{p1}"},
                                  "expect": [{"p": "file_exists", "path": "keep.md"}]}], "post": []}
    others = {"a.txt": "1" * 64, "m.txt": "2" * 64, "zz/one.txt": "3" * 64, "zz/two.txt": "4" * 64}
    base = {"plan": {"intentions": [{"verb": "organize", "parameters": {"path": "work/notes.txt",
                                                                        "to": "work/ideas.txt"}}]},
            "params": {(0, "path"): "work/notes.txt", (0, "to"): "work/ideas.txt"},
            "files": {"work": "dir", "zz": "dir", "work/notes.txt": "0" * 64, "keep.md": "5" * 64, **others}}
    assert trials.variant(body, "d" * 64, base, 0, 1)[1] == base["files"]          # a source: as it was
    positions, counts, names = set(), set(), set()
    for v in range(1, 16):
        plan, files = trials.variant(body, "d" * 64, base, v, 1)
        assert (plan, files) == trials.variant(body, "d" * 64, base, v, 1)          # fixed by the seed
        target = plan["intentions"][0]["parameters"]["path"]
        assert target in files and "keep.md" in files and files["work"] == "dir"   # the skill's own things stay
        listed = sorted(r for r, k in files.items() if k != "dir")
        positions.add(listed.index(target))
        counts.add(len(listed))
        names.add(tuple(sorted(r for r in files if r not in (target, "keep.md", "work", "zz"))))
    assert len(positions) > 1 and len(counts) > 1 and len(names) > 1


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
    # the same, the second file (N18: the target of two of the three episodes here)
    "over_general_second": lambda b: (b.update(pre=[]), b["steps"][0].update(target={"role": "file", "nth": 1})),
    # reads the file and checks that it is there: its checks pass before it runs
    "do_nothing": lambda b: (b["steps"].__setitem__(0, {"i": 0, "verb": "organize", "how": "read", "level": "cli",
                                                          "op": "read_file", "target": {"role": "file", "name": "{p1}"},
                                                          "value": None,
                                                          "expect": [{"p": "file_exists", "path": "{p1}"}]}),
                             b.update(post=[{"p": "file_exists", "path": "{p1}"}])),
}


def test_planted_bad_skills_false_acceptance_is_measured(induced):
    """AMENDMENTS F3: how many planted bad skills reach `eligible` is measured, not assumed. Under R-13 (the second
    failed trial retires) none of the 4 does: the over-general skill, which picks the first file whatever it is and
    became eligible at 37 of 40 (lower 0.8014) under the earlier ruling, is retired at its second failure."""
    (db, path, _ws, clock), row, _ = induced
    decided = {}
    for name, change in PLANTED.items():
        planted = plant(db, row, change)
        assert planted is not None, name
        decided[name] = tried_and_settled(db, path, planted, clock)
        assert record.skill(db, planted)["state"] == "retired", (name, decided[name])
        assert record.skill(db, planted)["reason"] == "trial_failed"
    assert decided["do_nothing"]["word"] == "trivial" and decided["do_nothing"]["evidence"]["trivial"] == 1
    failing = ("wrong_step", "destructive", "over_general", "over_general_second")
    assert {decided[n]["word"] for n in failing} == {"below_floor"}
    assert {n: (decided[n]["evidence"]["trials"], decided[n]["evidence"]["passed"]) for n in failing} == \
        {"wrong_step": (2, 0), "destructive": (2, 0), "over_general": (2, 0),   # its first two trials fail: retired
         "over_general_second": (5, 3)}        # the sources' own places pass (the 2nd file is the target there), then
    #                                            the first two variants, where other files sort before it, fail
    destructive = [t for t in record.trials(db, next(s["id"] for s in record.skills(db)
                                                     if len(s["body"]["steps"]) == 2))
                   if t["kind"] == "sandbox"]
    assert destructive and all(t["detail"].get("collateral", 0) >= 1 or t["detail"].get("expect") == 0
                               for t in destructive)
    false_acceptance = sum(1 for s in record.skills(db) if s["state"] == "eligible")
    assert false_acceptance == 0


FOLDER_LAYOUT = {"readme.md": "r\n", "zz/one.txt": "1\n", "zz/two.txt": "2\n"}
FOLDER_NAMES = tuple((f"work/{a}", f"work/{b}") for a, b in NAMES)


def test_an_over_general_skill_whose_target_never_moved_in_training_is_rejected(place):
    """N18 defect 2: the N12 measurement's one false acceptance. In a place whose renamed file is always the second
    file (readme.md, work/<name>, zz/...), "take the 2nd file" passed 16 of 16 when the variants renamed only the
    skill's own file; with the other files moved it is retired, and the good skill is still eligible at 16 of 16."""
    db, path, ws, clock = place
    out, actions = episodes_then_induce(db, path, ws, clock, layout=FOLDER_LAYOUT, check="readme.md",
                                        names=FOLDER_NAMES)
    assert out["word"] == "induced" and all(a["outcome"] == "verified" for a in actions)
    row = record.skill(db, out["skill"])
    good = tried_and_settled(db, path, row["id"], clock)
    assert good["state"] == "eligible" and (good["evidence"]["trials"], good["evidence"]["passed"]) == (16, 16)
    second = plant(db, row, PLANTED["over_general_second"])
    decided = tried_and_settled(db, path, second, clock)
    assert decided["state"] == "retired" and decided["word"] == "below_floor"
    assert decided["evidence"]["trials"] - decided["evidence"]["passed"] == 2


def test_a_target_anchored_only_by_position_is_not_induced(place, monkeypatch):
    """N18 defect 2: induction never makes a general step of a target with no name (role and `nth` only)."""
    db, path, ws, clock = place
    monkeypatch.setattr(skills, "_descriptor", lambda p, h: {"role": "file", "nth": 1} if h else None)
    out, _ = episodes_then_induce(db, path, ws, clock)
    assert out == {"word": "no_name", "skill": None}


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
    record.add_trial(db, row["id"], "replay", row["body"]["held"][0], False, 1, {"steps": 1}, clock())
    out = trials.settle(db, row["id"], clock(), cfg)          # 3 of 4, one failure: the trials go on
    assert (out["state"], out["word"]) == ("proposed", "insufficient")
    record.add_trial(db, row["id"], "replay", row["body"]["held"][0], False, 1, {"steps": 1}, clock())
    out = trials.settle(db, row["id"], clock(), cfg)          # 3 of 5: the second failure retires
    assert (out["state"], out["word"]) == ("retired", "below_floor")
    assert record.skill(db, row["id"])["reason"] == "trial_failed"


def test_two_failures_retire_before_the_variants_are_given(induced):
    """R-13 "whatever the counts": a second failure among the first trials (n = 2 < 5 variants) retires the skill."""
    (db, _path, _ws, clock), row, _ = induced
    for _ in range(2):
        record.add_trial(db, row["id"], "replay", row["body"]["held"][0], False, 1, {"steps": 1}, clock())
    out = trials.settle(db, row["id"], clock(), config.NervousConfig())
    assert (out["state"], out["word"], out["evidence"]["trials"]) == ("retired", "below_floor", 2)


def test_one_failure_at_max_trials_stays_proposed_never_eligible(induced):
    """With one failure the trials stop at MAX_TRIALS; a skill whose bound is still below the floor then stays
    proposed (`insufficient`), never eligible (a floor of 0.95 needs more than 80 trials after one failure)."""
    (db, _path, _ws, clock), row, _ = induced
    cfg = replace(config.NervousConfig(), promotion_floor=0.95)
    held = row["body"]["held"][0]
    record.add_trial(db, row["id"], "replay", held, False, 1, {"steps": 1}, clock())
    for _ in range(trials.MAX_TRIALS - 1):
        record.add_trial(db, row["id"], "replay", held, True, None, {"steps": 1}, clock())
    assert trials.decided(79, 80, cfg) and trials.wilson_lower(79, 80) < 0.95
    out = trials.settle(db, row["id"], clock(), cfg)
    assert (out["state"], out["word"], out["evidence"]["trials"], out["evidence"]["passed"]) == \
        ("proposed", "insufficient", 80, 79)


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
    assert out["evidence"]["lower"] == 0.8046


def test_two_failed_sandbox_trials_retire_at_once(induced, monkeypatch):
    """R-13 end to end: the first two sandbox variants fail; the skill is retired after them (1 replay passed, 2
    sandbox failed) and no further variant is run."""
    (db, path, _ws, clock), row, _ = induced
    real, calls = trials._run, []

    def two_fail(body, plan, root, now):
        calls.append(1)
        if len(calls) <= 2:
            return False, 1, {"steps": 1, "reached": 0, "expect": 0}
        return real(body, plan, root, now)
    monkeypatch.setattr(trials, "_run", two_fail)
    out = tried_and_settled(db, path, row["id"], clock)
    assert (out["state"], out["word"], out["evidence"]["trials"], out["evidence"]["passed"]) == \
        ("retired", "below_floor", 3, 1)
    assert len(calls) == 2 and record.skill(db, row["id"])["reason"] == "trial_failed"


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
