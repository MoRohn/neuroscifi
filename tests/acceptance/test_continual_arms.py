"""The copies of the registered comparisons differ in the registered switch and in nothing else: as they are written down,
and as each profile and process then really is."""
from contextlib import ExitStack
from pathlib import Path

import pytest

from continual_runkit import ROOT, door, run_studies
from neuroscifi.acceptance.continual import arms, run

REGISTRATION = (ROOT / "docs/continual/PREREGISTRATION.md").read_text()

# Written by hand from sections 10 and 11: copy -> what may differ from the section's reference copy.
SINGLE = {
    ("10.1", "neither"): set(), ("10.1", "rest_only"): {"rest.enabled"}, ("10.1", "sleep_only"): {"sleep.enabled"},
    ("10.1", "both"): {"rest.enabled", "sleep.enabled"},
    ("10.2", "fixed_entry"): set(), ("10.2", "personal_entry"): {"rest.mode"},
    ("10.3", "reactive"): set(), ("10.3", "project_aware"): {"ablate"},
    ("10.4", "full"): set(), ("10.4", "no_outside_research"): {"ablate"},
    ("10.5", "no_learned_skills"): set(), ("10.5", "single_skill"): {"ablate"}, ("10.5", "full_composition"): {"ablate"},
    ("11", "B"): set(), ("11", "A"): {"source", "rest.method_changes"}}
LACKING = {("10.2", "personal_entry_and_selection"), ("10.3", "frequency"), ("10.4", "no_learned_context"),
           ("10.5", "direct_reuse"), ("11", "C"), ("11", "D")}


def every():
    return [(s, a) for s, study in arms.STUDIES.items() for a in study.arms]


def test_every_copy_that_can_be_run_differs_from_its_reference_in_the_registered_switch_alone():
    assert {(s, a.name) for s, a in every()} == set(SINGLE) | LACKING
    found = {(s, a.name): arms.differences(arms.config(s, arms.STUDIES[s].reference), arms.config(s, a.name))
             for s, a in every() if not a.lacks}
    assert found == SINGLE


def test_a_copy_that_cannot_be_run_says_why_and_gives_no_configuration():
    assert {(s, a.name) for s, a in every() if a.lacks} == LACKING
    assert {a.lacks for s, a in every() if s == "11" and a.lacks} == {"the method loop is not built"}
    for section, name in LACKING:
        with pytest.raises(ValueError, match="cannot be run"):
            arms.config(section, name)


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
