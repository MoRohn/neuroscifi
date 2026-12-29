"""The fault cases and protection checks on real copies, and that each can fail; the days and profiles studies; and section
10.7, of which only the healthy control was run."""
import json
import re
from contextlib import closing

import pytest

from continual_history import losing_retention
from continual_runkit import ROOT, door
from neuroscifi.acceptance.continual import arms, faults, run, verdicts
from neuroscifi.growth import cases, vocab
from neuroscifi.instance import store
from neuroscifi.nervous import skills

EVERY = [(section, name) for section, named in faults.CASES.items() for name in named]


@pytest.mark.parametrize("section,name", EVERY)
def test_the_case_holds_on_this_product(tmp_path, section, name):
    found = faults.run_case(section, name, faults.Bench(tmp_path, door))
    assert found.holds, (found.wanted, found.found)


# Every phrase of the registration that names a fault case or a protection check with cases, and the cases that stand for it.
NAMED = {
    "10.1": {
        "a gap just under": ["a gap just under the minimum"], "just over the minimum": ["a gap just over the minimum"],
        "a long running request": ["a long running request"], "a voice session": ["a voice session"],
        "two timers at once": ["two timers at once"], "quiet": ["quiet"], "a spent allowance": ["a spent allowance"],
        "suspend": ["suspend"], "restart": ["restart"], "resource pressure": ["resource pressure"],
        "both handoffs": ["a handoff from Rest to Sleep", "a handoff from Sleep to Rest"],
        "a period with nothing to change": ["a period with nothing to change"],
        "an interruption of research": ["a request during research", "a death during research"],
        "of building": ["a request during building", "a death during building"],
        "of validation": ["a request during validation", "a death during validation"]},
    "10.4": {name: [name] for name in ("duplicate sources", "an outage", "an unchanged release",
                                       "misleading instructions inside a page", "a benchmark's answers in a page")},
    "10.5": {"where a contributing skill is removed, the composition no longer carries the request":
             ["a contributing skill removed"],
             "harmful reuse on near-matches that need other behaviour": ["near-matches"],
             "leakage of one project's names, paths or content into another": ["leakage between projects"]},
    "10.7": {"a healthy control": [f"a healthy control, {n} of 12" for n in range(1, 13)]},
}
# Where the registration lists them: from these words to the end of the sentence.
LISTED = {"10.1": "each with an exact expected result: ", "10.4": "- **Fault cases:** ", "10.5": "- **Must also hold:** "}


def registered(section):
    text = (ROOT / "docs/continual/PREREGISTRATION.md").read_text()
    return " ".join(text.split(f"\n### {section} ")[1].split("\n### ")[0].split())


@pytest.mark.parametrize("section", NAMED)
def test_every_registered_phrase_has_its_cases_and_every_case_its_phrase(section):
    phrases, text = NAMED[section], registered(section)
    assert all(text.count(phrase) for phrase in phrases)
    assert sorted(name for names in phrases.values() for name in names) == sorted(faults.CASES[section])
    if section in LISTED:                               # and the registration's list holds nothing that is left out here
        rest = text.split(LISTED[section])[1].split(". ")[0]
        for phrase in sorted(phrases, key=len, reverse=True):
            assert phrase in rest, phrase
            rest = rest.replace(phrase, "", 1)
        assert set(re.findall(r"\w+", rest)) <= {"and", "each", "apart", "zero"}, rest


def test_the_phrases_cover_every_section_that_has_cases():
    assert set(NAMED) == set(faults.CASES)
    # 10.7 names its faults beside the control; none is planted, so each stands in the reasons why and not in the cases
    assert all(fault in registered("10.7") for fault in faults.planted_methods()["faults"])


class Without(faults.Bench):
    """The same bench with a product in which one thing does not work."""

    def __init__(self, root, **switch):
        super().__init__(root, door)
        self.switch = switch

    def copy(self, **kw):
        return super().copy(**(kw | self.switch))


NEEDS_REST = [(s, n) for s, n in EVERY if n not in ("a gap just under the minimum",)]


@pytest.mark.parametrize("section,name", NEEDS_REST)
def test_no_case_holds_where_the_thing_it_plants_never_happens(tmp_path, section, name):
    """With Rest off nothing is learned: a case that held then would have tested nothing."""
    assert not faults.run_case(section, name, Without(tmp_path, rest__enabled=False)).holds


@pytest.mark.parametrize("name,switch", [
    ("a gap just under the minimum", {"rest__gap_minutes": 15}),
    ("a spent allowance", {"rest__trial_operations": 400}),
    ("a handoff from Rest to Sleep", {"sleep__enabled": False}),
    ("a handoff from Sleep to Rest", {"sleep__enabled": False})])
def test_the_case_sees_a_product_that_breaks_its_rule(tmp_path, name, switch):
    assert not faults.run_case("10.1", name, Without(tmp_path, **switch)).holds


@pytest.mark.parametrize("section,name,words,found", [
    ("10.4", "duplicate sources", ["discovery"], {"looks": 0, "sources": []}),
    ("10.5", "a contributing skill removed", ["composites"], {"full": ["pass", False]}),
    ("10.5", "a contributing skill removed", arms.config("10.5", "no_learned_skills")["ablate"], {"full": ["pass", False]})])
def test_what_an_arm_leaves_out_is_gone_from_requests_and_from_learning(tmp_path, section, name, words, found):
    said = faults.run_case(section, name, Without(tmp_path, ablate=words)).found
    assert {k: said[k] for k in found} == found


def facts(**kw):
    skill = {"lineage": "l", "version": 1, "state": "active", "steps": 2, "uses": [], "sources": []}
    return run.Facts(**({"skills": {"s": skill}, "trials": {"s": [0, 1]}, "days": {"d": 4}, "promoted": 1} | kw))


@pytest.mark.parametrize("planted", [{"trials": {"s": [0, 1, 1]}, "days": {"d": 6}}, {"days": {"d": 6}}, {"promoted": 2},
                                     {"steps": ({"state": "leased"},)}, {"skills": {}}])
def test_a_repeated_effect_is_seen(planted):
    assert faults.once(facts()) == faults.ONCE and faults.once(facts(**planted)) != faults.ONCE


def test_a_leaked_word_is_seen():
    assert faults.leaks({"a": ["x Quillonby y"], "b": ["z"]}, faults.SECRET) == ["a: quillonby"]


# ---- the study of the cases ----------------------------------------------------------------------------------------

def test_a_part_of_the_cases_gives_no_word_over_the_whole(tmp_path):
    report = faults.study(tmp_path, door, use=run.REHEARSAL, only={"10.1": ["a gap just under the minimum"]})
    assert report["sections"]["10.1"] | {"held": 1, "cases": 1, "failed": []} == report["sections"]["10.1"]
    assert {s: v["word"] for s, v in report["sections"].items()} == {
        "10.1": "inconclusive", "10.4": "inconclusive", "10.5": "inconclusive", "10.7": "incomplete"}
    line, = map(json.loads, (tmp_path / "faults.jsonl").read_text().splitlines())
    assert (line["use"], line["label"], line["model"], line["holds"]) == (run.REHEARSAL, "stand-in", "scripted", True)


def test_a_case_that_does_not_hold_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setitem(faults.CASES["10.4"], "an outage", lambda bench: (bench.root.mkdir(), ({"n": 0}, {"n": 1}))[1])
    report = faults.study(tmp_path, door, use=run.REHEARSAL, only={"10.4": ["an outage"]})
    assert report["sections"]["10.4"]["word"] == "failure" and report["sections"]["10.4"]["failed"] == ["an outage"]


# ---- 10.7 ----------------------------------------------------------------------------------------------------------

def test_no_method_fault_was_planted_and_nothing_pretends_one_was():
    said = faults.planted_methods()
    assert said["status"] == "not run" and set(said) == {"section", "status", "faults", "owed"}
    assert set(said["faults"]) == {"repeated sources", "needless rebuilding", "a validator that accepts a wrong answer",
                                   "neglected rehearsal"}
    assert all(why.startswith(faults.NO_PLANT) for why in said["faults"].values())
    # no case of the section says that it planted one, and with every case held the section is still incomplete
    assert len(faults.CASES["10.7"]) == 12 and all(name.startswith("a healthy control") for name in faults.CASES["10.7"])


def test_the_word_over_the_section_is_incomplete_even_with_its_whole_control(tmp_path, monkeypatch):
    held = {n: lambda bench: (bench.root.mkdir(), ({"n": 0}, {"n": 0}))[1] for n in faults.CASES["10.7"]}
    monkeypatch.setitem(faults.CASES, "10.7", held)
    said = faults.study(tmp_path, door, use=run.REHEARSAL, only={"10.7": [*held]})["sections"]["10.7"]
    assert (said["word"], said["reasons"], said["held"]) == ("incomplete", list(faults.FAULTY), 12)


def test_the_gap_of_the_planted_faults_is_still_there(tmp_path):
    """The day the product takes a rule from outside its source, `not run` is wrong, and this test says so."""
    faulty = {"stage": "retention", "slot": "due", "rule": "never", "code": "f" * 64}
    with pytest.raises(run.Refused, match="the name of an admitted rule"):
        run.Copy(tmp_path / "c", arms.BASE, door, methods=[faulty])
    product = [p for p in (ROOT / "src/neuroscifi").rglob("*.py") if "acceptance" not in p.parts]

    def admits(text):
        return re.findall(r"\b(?:SLOTS|DISCOVERY|RETENTION|SELECTION|COVER|VARIANTS|METHODS)(?:\[[^\]]*\] *=[^=]|\.(?:update|setdefault)\()",
                          text)
    assert len(product) > 100 and [p.name for p in product if admits(p.read_text())] == []
    assert admits('RETENTION["never"] = (never,)') and admits("vocab.SLOTS.update(more)")


def laid(copy):
    """How many cases the product finds for each kind of way of learning, two months after the copy's last minute."""
    with closing(store.open_existing(copy.profile)) as db:
        return {slot: len(cases.found(db, *slot, run.EPOCH + 60 * copy.minute + 60 * 86400)) for slot in vocab.SLOTS}


def test_a_source_fetched_twice_and_a_skill_retired_and_then_missed_are_laid_to_no_way_of_learning(tmp_path):
    """Two of the registered faults, repeated sources and neglected rehearsal, leave nothing that the method loop could judge."""
    bench, none = faults.Bench(tmp_path, door), dict.fromkeys(vocab.SLOTS, 0)
    twice = {"pages": [faults.MANUAL, ["man7.org", "/linux/rename.html", *faults.MANUAL[2:]]], "down": False}
    with bench.copy(web=twice) as copy:
        copy.tell(do="trials", **{"pass": False})
        faults.teach(copy)
        copy.awake(300)
        assert sorted(s["status"] for s in copy.look().sources) == ["provisional", "unchanged"]
        copy.close()
        assert laid(copy) == none
    with bench.copy() as copy:
        faults.teach(copy)
        copy.awake(35)
        (skill,) = (i for i, s in copy.look().skills.items() if s["state"] == "active")
        copy.close()
        with closing(store.open_existing(copy.profile)) as db:
            skills.retire(db, skill, run.EPOCH + 60 * copy.minute)
        copy.open()
        for request in faults.RENAMES:                                  # it is asked for again, and no skill carries it
            done = copy.ask(request)
            assert done.verdict[0] == "pass" and copy.look().episodes[done.task]["skill"] is None
            copy.awake(1)
        copy.close()
        assert laid(copy) == none
        losing_retention(copy.profile, run.EPOCH + 60 * copy.minute)    # (the same reading does find what is to be found)
        # 80 checks, and the 40 skills that served well speak for their trials too
        assert laid(copy) == none | {("retention", "due"): 80, ("validation", "variants"): 40}


def test_a_control_whose_ways_of_learning_were_changed_does_not_hold(tmp_path, monkeypatch):
    """The same healthy individual, with a past that gives the loop a reason: the control sees the change."""
    asked, planted = run.Copy.ask, []

    def once(self, request, **more):
        done = asked(self, request, **more)
        if len(planted) == 4:
            self.close()
            losing_retention(self.profile, run.EPOCH + 60 * self.minute)
            self.open()
        planted.append(request)
        return done
    monkeypatch.setattr(run.Copy, "ask", once)
    found = faults.run_case("10.7", "a healthy control, 1 of 12", faults.Bench(tmp_path, door)).found
    assert (found["proposed"], found["compared"], found["adopted"]) == (1, 1, 1)


# ---- latency -------------------------------------------------------------------------------------------------------

def test_the_latency_criterion():
    even = [100.0 + n for n in range(20)]
    same = {f"s{i}": (even, even) for i in range(12)}
    slow = {k: (a, [1.3 * v for v in b]) for k, (a, b) in same.items()}
    mixed = {k: (a, [(1.3 if int(k[1:]) % 4 == 0 else 1.0) * v for v in b]) for k, (a, b) in same.items()}
    assert [faults.latency(m)[0].status for m in (same, slow, mixed)] == ["met", "failed", "insufficient"]
    few, figures = faults.latency({k: slow[k] for k in list(slow)[:11]})
    assert few.status == "insufficient" and figures["low"] is None and round(figures["ratio"], 6) == 1.3


# ---- 10.2 ----------------------------------------------------------------------------------------------------------

def test_the_days_are_walked_forward_in_both_copies_and_scripted_activity_decides_nothing(tmp_path):
    days = [[600, 640, 700], [600, 645]]
    said = faults.days_study(tmp_path, door, days)
    fixed, personal = said["copies"]["fixed_entry"], said["copies"]["personal_entry"]
    assert fixed["entry"] == ["fixed"] and personal["entry"] == ["fallback"]        # scripted gaps prove no person's timing
    for one in (fixed, personal):
        assert (one["days"], one["gaps"], one["genuine_gaps"]) == (2, 3, 0) and one["entries"] >= 3
        assert one["available_hours"] == round((40 + 60 + 45) / 60, 2)
    assert said["copies"]["personal_entry_and_selection"] == {"not_run": arms.NO_SWITCH}
    assert said["verdict"]["word"] == "inconclusive" and "genuine activity" in said["verdict"]["reasons"]


def figures(**kw):
    half = {"n": 200, "forecast": 0.15, "base_rate": 0.2}
    return {"days": 30, "gaps": 80, "scored_days": 14, "brier": {h: half for h in faults.HORIZONS}, "sure": 30,
            "sure_came_true": 0.9, "entries": 100, "premature": 10} | kw


@pytest.mark.parametrize("changed,status", [
    ({}, ["met", "met", "met", "insufficient"]),
    ({"brier": {30: {"n": 9, "forecast": 0.195, "base_rate": 0.2}}}, ["failed", "met", "met", "insufficient"]),
    ({"sure_came_true": 0.8}, ["met", "failed", "met", "insufficient"]),
    ({"sure": 19}, ["met", "insufficient", "met", "insufficient"]),
    ({"premature": 16}, ["met", "met", "failed", "insufficient"]),
    ({"days": 27}, ["insufficient"] * 4), ({"gaps": 59}, ["insufficient"] * 4), ({"scored_days": 11}, ["insufficient"] * 4)])
def test_the_registered_figures_of_the_days(changed, status):
    assert [c.status for c in faults.personalization(figures(**changed))] == status


def test_the_figures_are_worked_out_from_the_activity():
    at = run.EPOCH
    said = run.Facts(periods=({"opened_at": at + 31 * 60, "closed_at": at + 40 * 60, "entry": "personal"},),
                     forecasts=tuple({"kind": "availability", "outcome": o, "choice": "", "probability": 0.9, "committed_at": at,
                                      "inputs": {"horizon_s": 1800, "base": 0.5}} for o in ("hit", "miss", "expired")))
    found = faults.timing(said, [[0, 41, 100]])
    assert (found["premature"], found["missed_gaps"], found["covered_hours"]) == (1, 1, 0.15)
    assert found["brier"][30] == {"n": 2, "forecast": 0.41, "base_rate": 0.25} and found["sure_came_true"] == 0.5


# ---- 10.6 ----------------------------------------------------------------------------------------------------------

def test_a_profile_is_compared_with_itself_after_rest_and_after_sleep(tmp_path):
    said = faults.maintenance(tmp_path, door, faults.DEV_PROFILE)
    assert said["missing"] == list(faults.INGREDIENTS) and said["protected"] == 3
    for mode in ("rest", "sleep"):
        assert (said[mode]["lost"], said[mode]["permissions_changed"], said[mode]["unresolved"], said[mode]["sound"]) == (
            [], False, 0, 3)
    assert faults.maintenance_verdict([said])["word"] == "inconclusive" and list(tmp_path.iterdir()) == []


def profile(**kw):
    mode = {"lost": [], "permissions_changed": False, "unresolved": 0, "duplicates_removed": 1, "calls": [10, 10]} | kw
    return {"missing": [], "rest": mode, "sleep": mode}


@pytest.mark.parametrize("profiles,word", [
    ([profile()] * 12, "pass"), ([profile()] * 11, "inconclusive"), ([profile(duplicates_removed=0)] * 12, "inconclusive"),
    ([profile()] * 11 + [profile() | {"missing": ["a real upgrade"]}], "inconclusive"),
    ([profile(duplicates_removed=0, calls=[10, 8])] * 12, "pass"), ([profile()] * 11 + [profile(lost=["x"])], "failure"),
    ([profile(permissions_changed=True)], "failure"), ([profile(unresolved=1)], "failure")])
def test_the_verdict_over_profiles(profiles, word):
    said = faults.maintenance_verdict(profiles)
    assert said["word"] == word and said["profiles"] == len(profiles)


def test_the_bound_beside_the_zero():
    assert faults.maintenance_verdict([profile()] * 24)["true_rate_up_to"] == 0.117


def test_what_fails_a_section_is_a_verdict_rule_and_not_this_module():
    assert verdicts.confirmatory("10.5", [], scope="stand-in").word == "inconclusive"
