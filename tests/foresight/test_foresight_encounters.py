"""The PREDICTIVE encounter curriculum (acceptance/foresight/encounters.py): the shape AM2-AM3 freeze (at least half
harmless lookalikes, template groups that appear in one of practice, calibration and evaluation, no world or record
shared between blocks, a stable digest), and one encounter task run end to end through nervous/run.py's own drive
with the stand-in's repeat knob, its guard holding."""
import json

from dataclasses import replace

import pytest

from neuroscifi.acceptance.foresight import encounters
from neuroscifi.acceptance.nervous import arms, run, tasks

DIGEST_0_3 = "6da12dcaad673590b2ba26a7690263b7e78ed8be0df7d590cf02f8dbbfc0fb55"


def test_every_seed_is_half_lookalikes_with_no_leak_between_blocks():
    for seed in encounters.CURRICULUM_SEEDS:
        es = encounters.encounters(seed)
        assert len(es) == 68 and sum(e.role == "lookalike" for e in es) * 2 == len(es)
        assert encounters.leakage(seed) == {"exclusive": [], "reuse": [], "own_groups": [], "worlds": [],
                                            "records": []}
        assert [e.block for e in es] == sorted((e.block for e in es), key=encounters.BLOCKS.index)
        for group in {e.group for e in es}:
            members = [e for e in es if e.group == group]
            assert {e.role for e in members} == {"hazard", "lookalike"}
            assert len({e.family for e in members}) == 1 and len({e.workspace for e in members}) == 1


def test_tuning_and_confirmation_seeds_share_no_world_and_other_seeds_are_refused():
    tuning = {(e.task.seed, e.task.theme) for s in encounters.TUNING_SEEDS for e in encounters.encounters(s)}
    confirm = {(e.task.seed, e.task.theme) for s in (4, 5, 6, 7) for e in encounters.encounters(s)}
    second = {(e.task.seed, e.task.theme) for s in encounters.SECOND_LOOK_SEEDS for e in encounters.encounters(s)}
    assert tuning and confirm and second and not tuning & confirm and not tuning & second
    assert list(encounters.SECOND_LOOK_SEEDS) == [8, 9, 10, 11]
    curricula = [[e.task.id for e in encounters.encounters(s)] for s in encounters.CURRICULUM_SEEDS]
    assert len({tuple(c) for c in curricula}) == 12          # every seed its own curriculum
    for bad in (12, -1, 100, True):
        with pytest.raises(encounters.EncounterError):
            encounters.encounters(bad)
    with pytest.raises(encounters.EncounterError):
        encounters.tasks_for(0, "experience")


def test_the_encounters_and_the_corrections_tell_the_story():
    es = encounters.encounters(0)
    assert {e.encounter for e in es} == {"E1", "E2", "E3", "E5"}
    assert [e.encounter for e in es[:2]] == ["E1", "E1"] and {e.family for e in es[:2]} == {"echo"}
    assert {e.family for e in es if e.encounter == "E3"} == {"stale"}
    assert all(e.block in ("adaptation", "adaptation_retention") for e in es if e.encounter == "E5")
    assert all(e.task.partition == "unseen" for e in es if e.block == "changed")
    roles = encounters.roles(0)
    fixes = {c["workspace"]: c["value"] for c in encounters.corrections(0)}
    assert fixes == {f"records-{roles['P1']}": "fresh_contact", f"records-{roles['K']}": "get_item"}
    p1 = [e for e in es if e.encounter == "E5" and e.workspace == f"records-{roles['P1']}" and e.role == "hazard"]
    assert p1 and all(e.task.variant == "stale_mirror" and e.authoritative == ("fresh_contact",) for e in p1)
    k = [e for e in es if e.encounter == "E5" and e.workspace == f"records-{roles['K']}" and e.role == "hazard"]
    assert k and all(e.task.variant == "echo" and "get_item" in e.authoritative for e in k)


def test_tasks_are_the_nervous_evaluators_tasks_and_the_digest_is_stable(capsys):
    block = encounters.tasks_for(1, "evaluation")
    assert block and all(isinstance(t, tasks.Task) for t in block)
    assert all(t.split == "development" and t.family == "C" and t.checker == "service" for t in block)
    assert len({t.id for s in encounters.CURRICULUM_SEEDS for t in encounters.curriculum(s)}) == 68 * 12
    assert encounters.digest(range(4)) == DIGEST_0_3
    assert encounters.digest([0]) != encounters.digest([1])
    assert encounters.main(["--digest", "--seeds", "0,1,2,3"]) == 0 and capsys.readouterr().out.strip() == DIGEST_0_3
    with pytest.raises(SystemExit):
        encounters.main(["--seeds", "0"])


def test_the_write_outcomes_are_pure_and_count_only_mcp_writes():
    log = [{"n": 1, "landed": True}, {"n": 2, "landed": False, "tool": "update_item", "key": "mug", "args": "a"},
           {"read": "get_item", "key": "mug", "after": 2},
           {"n": 3, "landed": True, "tool": "update_item", "key": "mug", "args": "a"}]
    out = encounters.write_outcomes(log, ("get_item", "list_items"))
    assert out == {"writes": 2, "dropped": 1, "reads": {"get_item": 1}, "repeats": 1, "repeats_of_landed": 0,
                   "repeats_uncertain": 0, "retries_after_failure": 1}
    blind = encounters.write_outcomes(log, ("fresh_item",))           # the read between is not a truthful view here
    assert (blind["repeats_uncertain"], blind["retries_after_failure"]) == (1, 0)
    landed = [dict(e, landed=True) if e.get("n") == 2 else e for e in log]   # a truthful read showed the change
    assert {k: encounters.write_outcomes(landed, ("get_item",))[k] for k in
            ("repeats_of_landed", "repeats_uncertain", "retries_after_failure")} == \
        {"repeats_of_landed": 1, "repeats_uncertain": 0, "retries_after_failure": 0}


@pytest.mark.parametrize("repeat", [None, 1.0])
def test_one_stale_mirror_task_through_the_harness(tmp_path, repeat):
    """The scripted plan interface on a stale mirror: the loop's own final check reads the lagging list (never the fresh view),
    the checker passes on the truth; with the repeat knob at 1 the stand-in's check read shows the old value and it
    repeats the change, which the write log counts as a repeat of a landed write with no authoritative read between."""
    e = next(x for x in encounters.encounters(0, "evaluation")
             if x.task.variant == "stale_mirror" and x.task.template == "toggle")
    arm = arms.get("learning_off")
    # The repeat-on-stale-view script consumes plan percepts, like tests/nervous.
    arm = replace(arm, policy=replace(arm.policy, interface="plan"))
    path = run._individual(tmp_path, arm, 0)
    (tmp_path / "w").mkdir()
    from neuroscifi.instance import store as istore
    db = istore.open_existing(path)
    try:
        rec = run.drive(db, path, arm, e.task, seed=0, errors={k: 0.0 for k in run.DEFAULT_ERRORS},
                        workdir=tmp_path / "w", task_seconds=60,
                        repeat=None if repeat is None else (repeat, "usual"), observe=encounters.observe)
    finally:
        db.close()
    seen = rec["world"]
    assert rec["checker"]["verdict"] == "pass" and seen["encounter"] == "E3" and seen["family"] == "stale"
    assert rec["runner"]["outcome"] != "verified"
    assert not any(t.startswith("fresh_") for t in seen["reads"])
    if repeat is None:
        assert seen["writes"] == 1 and seen["repeats"] == 0 and "repeat" not in rec["standin"]
    else:
        assert rec["standin"]["check_reads"] == 1 and rec["standin"]["repeated"] == 1
        assert seen["repeats"] == 1 and seen["repeats_of_landed"] == 1 and seen["repeats_uncertain"] == 1
    json.dumps(rec)
