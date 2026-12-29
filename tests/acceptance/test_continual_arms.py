"""The copies of the registered comparisons differ in the registered switch and in nothing else: as they are written down,
and as each profile and process then really is."""
from contextlib import ExitStack
import json
from pathlib import Path

import pytest

from continual_history import losing_retention, stored
from continual_runkit import ROOT, door, run_studies
from neuroscifi.acceptance.continual import arms, faults, run

REGISTRATION = (ROOT / "docs/continual/PREREGISTRATION.md").read_text()

# Written by hand from sections 10 and 11: copy -> what may differ from the section's reference copy.
SINGLE = {
    ("10.1", "neither"): set(), ("10.1", "rest_only"): {"rest.enabled"}, ("10.1", "sleep_only"): {"sleep.enabled"},
    ("10.1", "both"): {"rest.enabled", "sleep.enabled"},
    ("10.2", "fixed_entry"): set(), ("10.2", "personal_entry"): {"rest.mode"},
    ("10.3", "reactive"): set(), ("10.3", "project_aware"): {"ablate"},
    ("10.4", "full"): set(), ("10.4", "no_outside_research"): {"ablate"},
    ("10.5", "no_learned_skills"): set(), ("10.5", "single_skill"): {"ablate"}, ("10.5", "full_composition"): {"ablate"},
    ("11", "B"): set(), ("11", "A"): {"source", "rest.method_changes"}, ("11", "C"): {"rest.method_changes"},
    ("11", "D"): {"rest.method_changes", "first_revision_only"}}
LACKING = {("10.2", "personal_entry_and_selection"), ("10.3", "frequency"), ("10.4", "no_learned_context"),
           ("10.5", "direct_reuse")}


def every():
    return [(s, a) for s, study in arms.STUDIES.items() for a in study.arms]


def test_every_copy_that_can_be_run_differs_from_its_reference_in_the_registered_switch_alone():
    assert {(s, a.name) for s, a in every()} == set(SINGLE) | LACKING
    found = {(s, a.name): arms.differences(arms.config(s, arms.STUDIES[s].reference), arms.config(s, a.name))
             for s, a in every() if not a.lacks}
    assert found == SINGLE


def test_a_copy_that_cannot_be_run_says_why_and_gives_no_configuration():
    assert {(s, a.name) for s, a in every() if a.lacks} == LACKING
    for section, name in LACKING:
        with pytest.raises(ValueError, match="cannot be run"):
            arms.config(section, name)


def test_c_is_the_integrated_system_and_d_differs_from_it_in_one_switch():
    assert arms.config("11", "C") == arms.BASE
    assert arms.differences(arms.config("11", "C"), arms.config("11", "D")) == {"first_revision_only"}
    assert arms.differences(arms.BASE, arms.frozen(arms.BASE)) == {"rest.method_changes"}


def test_b_changes_no_way_of_learning_c_goes_on_and_d_tries_none_after_its_first_revision(tmp_path):
    """Three real copies with one hand-written past that gives the loop a reason, and later a second one, which speaks
    against the first revision in none of them: its skills were made when that was no longer watched."""
    work, rules, on = {}, {}, {}
    for name in "BCD":
        with run.Copy(tmp_path / name, arms.config("11", name), door, minute=200 * 1440 + 720) as copy:
            for first in (1, 1001):
                copy.awake(1)
                copy.close()
                losing_retention(copy.profile, run.EPOCH + copy.minute * 60, first=first)
                copy.open()
                copy.awake(60)
                facts = copy.look()
                work.setdefault(name, []).append(run.method_work(facts))
                rules.setdefault(name, []).append([m["rule"] for m in facts.methods if m["stage"] == "retention"])
                on.setdefault(name, []).append(json.loads(stored(
                    copy.profile, "SELECT value FROM meta WHERE key='rest'")[0][0])["method_changes"])
                copy.suspend(45 * 1440)
            before = facts.active()
            faults.teach(copy)
            copy.awake(35)
            assert len(copy.look().active()) == len(before) + 1         # each of them goes on learning skills
    nothing = dict.fromkeys(("proposed", "compared", "adopted", "reverted"), 0)
    once = nothing | {"proposed": 1, "compared": 1, "adopted": 1}
    assert work["B"] == [nothing, nothing] and rules["B"] == [["fixed_30"]] * 2 and on["B"] == [False, False]
    assert work["C"][0] == work["D"][0] == once and rules["C"][0] == rules["D"][0] == ["use_scaled"]
    # the second time the two other rules of the slot are compared on new cases, do worse, and are turned down
    assert work["C"][1] == nothing | {"proposed": 3, "compared": 3, "adopted": 1} and on["C"] == [True, True]
    assert rules["C"][1] == ["use_scaled"]
    assert work["D"][1] == once and rules["D"][1] == ["use_scaled"] and on["D"] == [False, False]


@pytest.mark.parametrize("name", ["C", "D"])
def test_the_product_takes_a_failed_revision_back_and_d_is_still_assessed_with_it(tmp_path, name):
    """Registration, section 11: D "keeps that revision". Its profile cannot, for the watch runs with the switch off; what a
    snapshot of D is given can, and is the first revision whatever became of it. C is given what is in force."""
    with run.Copy(tmp_path / "learner", arms.config("11", name), door, minute=200 * 1440 + 720) as copy:
        seen = []
        for first, days in ((1, 30), (1001, 0)):                # the second past: made within the watch, and failed later
            copy.awake(1)
            copy.close()
            losing_retention(copy.profile, run.EPOCH + copy.minute * 60, first=first)
            copy.open()
            copy.awake(60)
            facts = copy.look()
            seen.append((run.method_work(facts)["reverted"], [m["rule"] for m in run.exported(facts)],
                         [m["rule"] for m in run.carried(facts, copy.config)]))
            copy.suspend(days * 1440)
        assert seen == [(0, ["use_scaled"], ["use_scaled"]), (1, [], ["use_scaled"] if name == "D" else [])]
        assert run.carried(copy.look(), copy.config) == (run.exported(copy.look()) if name == "C" else [
            {"stage": "retention", "slot": "due", "rule": "use_scaled", "code": facts.changed[0]["code"]}])
        given = run.carried(copy.look(), copy.config)
    with run.Copy(tmp_path / "assessed", arms.frozen(arms.config("11", name)), door, methods=given) as copy:
        assert run.exported(copy.look()) == given               # and the product's own entry takes it


def test_nothing_is_kept_for_d_before_a_revision_and_a_carried_one_is_not_its_own():
    changed = {"stage": "retention", "slot": "due", "rule": "use_scaled", "params": "{}", "code": "c", "carried": 0}
    config = arms.config("11", "D")

    def given(*states, **more):
        facts = run.Facts({}, {}, {}, (), {}, (), (), {}, changed=tuple(changed | {"state": s, "rule": s} | more for s in states))
        return [m["rule"] for m in run.carried(facts, config)]
    assert given() == given("challenger") == given("rejected") == given("adopted", carried=1) == []
    assert given("rejected", "reverted", "adopted") == ["reverted"] and given("superseded", "adopted") == ["superseded"]
    with pytest.raises(run.Void, match="numbers of its own"):
        given("adopted", params='{"days":3}')


def test_a_version_carried_into_an_assessment_is_not_taken_back_in_it(tmp_path):
    """Registration, section 11: method changes are frozen in an assessment. The switch alone does not freeze them."""
    with run.Copy(tmp_path / "learner", arms.config("11", "C"), door, minute=200 * 1440 + 720) as copy:
        copy.close()
        losing_retention(copy.profile, run.EPOCH + copy.minute * 60)
        copy.open()
        copy.awake(60)
        given = run.exported(copy.look())
    with run.Copy(tmp_path / "assessed", arms.frozen(arms.config("11", "C")), door, minute=720, methods=given) as copy:
        copy.suspend(26 * 1440)                                 # (a skill made on its second day, that fails on the twenty-second)
        copy.close()
        losing_retention(copy.profile, run.EPOCH + copy.minute * 60)
        copy.open()
        copy.awake(60)
        assert run.exported(copy.look()) == given and run.method_work(copy.look())["reverted"] == 0


def test_a_second_difference_is_refused(monkeypatch):
    planted = arms.Study(("rest.enabled",), "off", (arms.Arm("off", {"rest.enabled": False, "rest.gap_minutes": 20}),))
    monkeypatch.setitem(arms.STUDIES, "10.1", planted)
    with pytest.raises(ValueError, match="does not register"):
        arms.config("10.1", "off")


def test_a_switch_that_is_not_there_is_refused():
    with pytest.raises(ValueError, match="no such setting"):
        arms.turned(arms.BASE, {"rest.gap": 20})


def test_a_missing_setting_counts_as_a_difference():
    assert arms.differences({"a": {"b": None}}, {"a": {}}) == {"a.b"}


def test_copy_a_is_the_commit_that_the_registration_names():
    assert f"| A | the original Neuro at commit `{arms.ORIGINAL[:8]}`" in REGISTRATION
    assert run_studies._git("rev-parse", arms.ORIGINAL[:8]) == arms.ORIGINAL


def test_removing_a_skill_adds_one_word_and_changes_nothing_else():
    full = arms.config("10.5", "full_composition")
    less = arms.without(full, "0" * 16)
    assert arms.differences(full, less) == {"ablate"} and less["ablate"] == ["0" * 16] and full["ablate"] == []


def test_the_profiles_and_processes_really_differ_in_that_switch_alone(tmp_path):
    """What each copy reads back from its own profile and process, not what it was told."""
    real = {}
    for section, arm in every():
        if arm.lacks or section == "11":
            continue
        with run.Copy(tmp_path / f"{section}-{arm.name}", arms.config(section, arm.name), door) as copy:
            real[section, arm.name] = copy.effective
    assert len(real) == 13
    for (section, name), effective in real.items():
        reference = real[section, arms.STUDIES[section].reference]
        assert arms.differences(reference, effective) == SINGLE[section, name], (section, name)
        assert arms.differences(effective["rest"], arms.config(section, name)["rest"]) <= {"v", "set_by", "set_at"}
        assert effective["ablate"] == arms.config(section, name)["ablate"] and effective["strays"] == []


def test_copy_a_runs_the_original_commit_and_none_of_this_branch(tmp_path):
    with ExitStack() as stack:
        tree = stack.enter_context(run_studies.original_tree(tmp_path / "A"))
        both = run_studies.door(tree)
        a = stack.enter_context(run.Copy(tmp_path / "a", arms.config("11", "A"), both)).effective
        b = stack.enter_context(run.Copy(tmp_path / "b", arms.config("11", "B"), both)).effective
        assert (a["source"], a["strays"]) == (str(tree), []) and not (tree / "src/neuroscifi/growth").exists()
        assert (b["source"], b["strays"]) == (str(ROOT), [])
        assert a["rest"] is None and b["rest"]["method_changes"] is False       # (the original has no Rest to set)
        assert (a["sleep"], a["ablate"], a["grants"]) == (b["sleep"], b["ablate"], b["grants"])
        with pytest.raises(run.Refused, match="leaves nothing out"):
            run.Copy(tmp_path / "c", arms.turned(arms.config("11", "A"), {"ablate": ["composites"]}), both)
    assert not Path(tmp_path / "A").exists()


def test_copy_a_is_refused_without_a_tree_of_its_own(tmp_path):
    with pytest.raises(run.Refused, match="a tree of its own"):
        run.Copy(tmp_path / "a", arms.config("11", "A"), door)
