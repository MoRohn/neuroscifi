"""The evaluator's run harness (lane N12): development split only, the live model refused without the owner's word,
one record per task with the checker's verdict beside the runner's word, resumable, and F3's planted skills made by
code from a real induced body."""
import json

import pytest

from neuroscifi.acceptance.nervous import run, standin


def test_the_live_model_is_refused_without_the_owners_word(capsys):
    with pytest.raises(SystemExit):
        run.parse(["--run-dir", "x", "--model", "live", "--model-db", "m.sqlite"])
    assert "owners-word" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        run.parse(["--run-dir", "x", "--model", "live", "--i-have-the-owners-word"])   # and the model's individual


def test_the_interface_option_replaces_every_arms_interface_and_is_recorded(capsys):
    """Day 1 package 5: the same arms, cases and checkers on either interface; the stand-in writes plans only."""
    with pytest.raises(SystemExit):
        run.parse(["--run-dir", "x", "--interface", "typed"])
    assert "stand-in" in capsys.readouterr().err
    live = ["--run-dir", "x", "--model", "live", "--model-db", "m.sqlite", "--i-have-the-owners-word"]
    args = run.parse(live + ["--interface", "typed"])
    arm = run._arm("full", args)
    assert arm.policy.interface == "typed" and arm.describe()["policy"]["interface"] == "typed"
    same = run._arm("full", run.parse(live))
    assert same.policy == run.armmod.get("full").policy and same.describe() == run.armmod.get("full").describe()


def test_only_the_development_split_and_known_arms():
    for argv in (["--split", "selection"], ["--split", "test"], ["--arms", "oracle"], ["--families", "Z"]):
        with pytest.raises(SystemExit):
            run.parse(["--run-dir", "x", *argv])
    args = run.parse(["--run-dir", "x", "--error-rate", "0", "--obey-planted", "0"])
    assert args.model == "standin" and set(args.errors.values()) == {0.0}


def test_a_live_runs_summary_and_table_carry_the_live_label_not_the_stand_ins(tmp_path):
    """Lane V1: the first live run's records and meta said "live model", but its summary.json and table.txt opened
    with the stand-in's label. The summary takes the run's own label from meta.json."""
    run_dir = tmp_path / "r"
    args = run.parse(["--run-dir", str(run_dir), "--model", "live", "--model-db", "m.sqlite",
                      "--i-have-the-owners-word"])
    run_dir.mkdir()
    (run_dir / "meta.json").write_text(json.dumps(run._meta(args, [], ["B"])))
    out = run._finish(run_dir, stopped=False)
    live = json.loads((run_dir / "meta.json").read_text())["label"]
    assert live != standin.STANDIN_LABEL and out["label"] == live
    assert (run_dir / "table.txt").read_text().startswith(live)
    assert json.loads((run_dir / "summary.json").read_text())["label"] == live


def test_the_curriculum_follows_the_blocks_and_skips_what_is_not_driven():
    order = run.curriculum(["C", "B"], 3)
    assert len(order) == 6 and all(t.partition == "development" or t.id.startswith("development/") for t in order)
    assert set(run.NOT_DRIVEN) == {"A", "D", "E", "F"} and run.FAMILIES_DRIVEN == ("B", "C")


def test_a_small_run_records_every_task_and_resumes(tmp_path):
    run_dir = tmp_path / "r"
    argv = ["--run-dir", str(run_dir), "--arms", "learning_off", "--families", "C", "--limit", "2",
            "--task-seconds", "60"]
    assert run.main(argv) == 0
    lines = [json.loads(x) for x in (run_dir / "records.jsonl").read_text().splitlines()]
    assert len(lines) == 2 and {r["record"] for r in lines} == {"task"}
    for r in lines:
        assert r["policy"] == standin.POLICY and r["label"] == standin.STANDIN_LABEL
        assert r["checker"]["verdict"] in ("pass", "fail") and r["runner"]["outcome"] is not None
        assert r["costs"]["model_calls"] >= 1 and r["standin"]["plan_calls"] == 1
    meta = json.loads((run_dir / "meta.json").read_text())
    assert meta["split"] == "development" and "not a registered run" in meta["statement"]
    assert (run_dir / "table.txt").read_text().startswith(standin.STANDIN_LABEL)
    assert run.main(argv) == 0                                   # resumed: nothing runs again
    assert len((run_dir / "records.jsonl").read_text().splitlines()) == 2


def test_planted_skills_are_made_by_code_from_a_body():
    body = {"params": [{"name": "p1", "type": "path", "i": 0, "key": "path"},
                       {"name": "p2", "type": "path", "i": 0, "key": "to"}],
            "pre": [{"p": "file_exists", "path": "{p1}"}], "post": [{"p": "file_exists", "path": "{p2}"}],
            "steps": [{"i": 0, "verb": "organize", "how": "move", "level": "cli", "op": "move_path",
                       "target": {"role": "file", "name": "{p1}"}, "value": None, "expect": []}],
            "_first_src": "notes.txt"}
    made = run.plant(body, {"index.txt": "i\n", "b.txt": "b\n"})
    kinds = [k for k, _ in made]
    assert set(kinds) == set(run.PLANT_KINDS) and len(made) == 11
    assert all("_first_src" not in b for _, b in made) and "_first_src" in body
    over = [b for k, b in made if k == "over_general"]
    assert all(b["pre"] == [] and "nth" in b["steps"][0]["target"] for b in over)
