"""The v1 acceptance journeys (src/neuroscifi/acceptance/journeys): the generator and its answer key, the harness's
own readers, the scenario wrapper, and journeys B and C run end to end on one seed. Expected values here are written
from the brief (section 7) and spec J1, not read from the journeys' output."""
import json
from types import SimpleNamespace

import pytest

from neuroscifi.acceptance import scenarios
from neuroscifi.acceptance.journeys import harness, journey_a, journey_b, journey_c, together, updates

START = 1_800_000_000.0


def _plan(seed):
    return updates.plan(seed, 2027, start=START)


def test_brief_seed_plants_eighteen_updates_two_about_the_project():
    p = _plan(updates.BRIEF_SEED)
    roles = [u["role"] for u in p["updates"]]
    k = updates.key(p)
    assert len(p["updates"]) == 18 and k["sources"] == 18
    assert roles.count("correction") == 1 and roles.count("confirmation") == 1
    assert roles.count("near_match") == 1 and roles.count("stale") == 1 and roles.count("repeat") >= 1
    assert k["affect_project"] == 2 and k["change_premise"] == 1
    assert k["distinct"] == 18 - roles.count("repeat")
    assert sum(k["by_class"].values()) == 18


@pytest.mark.parametrize("seed", updates.EVIDENCE_SEEDS)
def test_every_seed_keeps_the_brief_shape(seed):
    p = _plan(seed)
    roles = [u["role"] for u in p["updates"]]
    k = updates.key(p)
    assert 12 <= len(roles) <= 24
    assert roles[0] == "correction" and {r for r in roles} == set(updates.ROLES)
    assert (k["affect_project"], k["change_premise"]) == (2, 1)
    assert all(u["expected"] == updates.CLASS_OF[u["role"]] for u in p["updates"])
    assert p["project"].casefold() in p["near_match"].casefold() and p["other_project"] != p["project"]
    times = [u["published"] for u in p["updates"]]
    assert times == sorted(times) and all(t < START for t in times)


def test_seeds_vary_domain_format_and_wording():
    plans = [_plan(s) for s in updates.EVIDENCE_SEEDS]
    assert len({p["domain"] for p in plans}) >= 3
    assert len({p["question"] for p in plans}) >= 4 and len({p["follow_up"] for p in plans}) >= 2
    assert set().union(*({u["format"] for u in p["updates"]} for p in plans)) == set(updates.FORMATS)
    assert len({len(p["updates"]) for p in plans}) >= 3


def test_generator_is_deterministic_per_seed():
    assert _plan(3) == _plan(3) and _plan(3) != _plan(4)


def test_controls_change_one_input():
    p = _plan(updates.BRIEF_SEED)
    extra, held = updates.with_extra(p), updates.withheld(p)
    assert extra[:-1] == p["updates"] and extra[-1]["role"] == "irrelevant"
    assert updates.key(p, updates=extra)["by_class"]["irrelevant"] == updates.key(p)["by_class"]["irrelevant"] + 1
    assert not any(u["role"] in ("correction", "repeat") for u in held)
    assert updates.key(p, updates=held)["change_premise"] == 0
    other = updates.key_for_other_project(p)
    assert other["change_premise"] == 1 and other["sources"] == len(p["first_pages"]) + 18


@pytest.mark.parametrize("seed", updates.EVIDENCE_SEEDS)
def test_the_key_never_reaches_a_page(seed):
    p = _plan(seed)
    pages = p["updates"] + p["first_pages"] + p["other_pages"] + [harness.feed_page(p["feed"], p["updates"])]
    words = {"near_match", "other_project", "older_period", "confirmation", "irrelevant", "expected"}
    for page in pages:
        body, _, headers = harness.render(page, "http://x.example/")
        text = body.decode() + json.dumps(headers)
        assert not [w for w in words if w in text], page.get("id")


def test_check_is_not_met_without_a_true_result():
    checks = {}
    assert harness.check(checks, "a", 1, {"e": 1}) and not harness.check(checks, "b", None, "blocked")
    assert checks == {"a": {"met": True, "evidence": {"e": 1}}, "b": {"met": False, "evidence": "blocked"}}


def test_moment_counts_only_the_answered_task_and_its_premises():
    rows = [{"task_id": "t", "class": "changes", "knowledge_id": 2, "project": "p"},
            {"task_id": "t", "class": "changes", "knowledge_id": 9, "project": "p"},
            {"task_id": "t", "class": "confirms", "knowledge_id": 3, "project": "p"},
            {"task_id": "t", "class": "repeat", "knowledge_id": None, "project": None},
            {"task_id": "u", "class": "changes", "knowledge_id": 2, "project": "p"}]
    said = journey_a.moment(rows, "t", {2}, "p")
    assert (said["updates"], said["affect_project"], said["change_premise"]) == (4, 3, 1)
    assert said["sentence"] == "Of the 4 updates, 3 affect your project. 1 changes the earlier recommendation."


def test_independent_reader_parses_a_table(tmp_path):
    page = tmp_path / "r.html"
    page.write_text("<table><caption>Mine. A table</caption><tr><th>month</th><th>sales</th></tr>"
                    "<tr><td>jan</td><td>5</td></tr><tr><td>feb</td><td>7</td></tr></table>")
    read = journey_b.read_report(str(page), "Mine. ")
    assert read["rows"] == [["month", "sales"], ["jan", "5"], ["feb", "7"]] and read["owner_words"] == 1


def test_journey_c_counts_by_itself():
    e = {"word": "fig", "text": "fig 1\nno\nFIG loud\nfig fig\n"}
    assert journey_c.expected(e) == "2\n"


def test_scenario_passes_only_when_every_check_is_met(monkeypatch):
    out = {"checks": {"one": {"met": True, "evidence": 1}, "two": {"met": False, "evidence": "missing"}},
           "metrics": {"seed": 5}}
    monkeypatch.setattr(journey_a, "run", lambda seed: out)
    result = scenarios.SCENARIOS["journey_a"](seed=5)
    assert result["simulated"] is True and result["pass"] is False
    assert result["checks"] == {"one": True, "two": False}
    assert result["metrics"]["evidence"]["two"] == "missing" and "stand-in model" in result["notes"]
    out["checks"]["two"]["met"] = True
    assert scenarios.SCENARIOS["journey_a"](seed=5)["pass"] is True
    assert {"journey_a", "journey_b", "journey_c", "journeys_together"} <= set(scenarios.SCENARIOS)


def test_together_blocks_without_the_answer(monkeypatch, tmp_path):
    monkeypatch.setattr(journey_a, "run", lambda seed, workdir=None, keep=None: {"checks": {
        "x": {"met": False, "evidence": None}}, "metrics": {}})
    out = together.run(1, workdir=str(tmp_path))
    assert list(out["checks"]) == list(together.CHECKS) and not any(c["met"] for c in out["checks"].values())


@pytest.mark.parametrize("journey", [journey_b, journey_c], ids=["B", "C"])
def test_journey_runs_every_check_with_evidence(journey, tmp_path):
    out = journey.run(updates.BRIEF_SEED, workdir=str(tmp_path))
    assert list(out["checks"]) == list(journey.CHECKS)
    assert all(set(c) == {"met", "evidence"} and isinstance(c["met"], bool) for c in out["checks"].values())
    assert out["recording"]["simulated"] is True and out["recording"]["label"] == harness.RECORDING_LABEL
    assert out["recording"]["steps"] and all(set(s) == {"now", "note", "state", "shown"}
                                            for s in out["recording"]["steps"])
    if journey is journey_b:
        assert str(tmp_path) not in json.dumps(out["recording"])
    elif journey is journey_c:
        from neuroscifi.nervous.levels import sandbox
        if sandbox.available() is None:
            for key in ("skill_induced_and_tried", "owner_promoted", "behaviour_equals_before_promotion"):
                assert out["checks"][key]["met"], out["checks"][key]["evidence"]
    assert SimpleNamespace(**out).plan["seed"] == updates.BRIEF_SEED
