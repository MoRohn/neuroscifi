"""scripts/learning_demo.py on a reduced budget (RECURSIVE R3-B): a scratch individual through the real modules and
the CLI, the planted history named as planted, the product's own gap, a restarted process with learning off and no
practice generator, each link printed pass or fail, link 4 `not built yet`, and the exit code nonzero while it is."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "learning_demo.py"
SRC = Path(__file__).resolve().parents[2] / "src"


def test_learning_demo_runs_the_cycle_and_reports_each_link(tmp_path):
    out, scratch = tmp_path / "out", tmp_path / "scratch"
    scratch.mkdir()
    ran = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out), "--scratch", str(scratch), "--nights", "2",
                          "--night-decisions", "2500", "--variants", "3"],
                         capture_output=True, text=True, env=os.environ | {"PYTHONPATH": str(SRC)}, timeout=900)
    assert ran.returncode == 1, ran.stderr[-2000:]               # link 4 is not built yet: never all four
    text = (out / "transcript.txt").read_text()
    assert text == ran.stdout
    rec = json.loads((out / "record.json").read_text())
    assert "PLANTED" in text and len(rec["planted"]["errors"]) == 3
    assert all(e["planted"] and e["probability"] == 0.9 for e in rec["planted"]["errors"])
    observed = [g for g in rec["record_after_nights"]["gaps"] if g["origin"] == "observed"]
    assert observed and observed[0]["cause"] == "poor_decision"   # the product's gap rule, not the demo, opened it
    assert "A gap opened without being told: lg_" in text
    assert "Link 4 not built yet" in text and rec["links"]["4"] == "not built yet"
    eligible = [c for c in rec["record_after_nights"]["candidates"] if c["state"] == "eligible"]
    assert rec["source"]["head"] and set(rec["source"]) == {"head", "dirty", "src_sha256"}
    if eligible:
        for k in ("1", "2", "3"):
            line = next(x for x in text.splitlines() if x.startswith(f"Link {k} "))
            assert line.split()[2] in ("pass:", "fail:") and (line.split()[2] == "pass:") == rec["links"][k]
        u = rec["utility"]
        for part in ("new_problem", "earlier"):         # every figure beside rules-v1 AND always-defer
            assert set(u[part]) >= {"candidate", "rules_v1", "always_defer"}
            assert 0.0 <= u[part]["candidate"]["deferred"] <= 1.0
        mine, defer = u["new_problem"]["candidate"]["utility"], u["new_problem"]["always_defer"]["utility"]
        if mine < defer + u["beat"]:
            assert rec["links"]["2"] is False                 # never a pass below always-defer
        link2 = next(x for x in text.splitlines() if x.startswith("Link 2 "))   # which always-defer it is, named
        assert "learned-v1 holding candidate.DEFER_EVERYTHING" in link2 and "not the evaluator's always_defer" in link2
        if u["label"] == "defer_everything" or u["restart_deferred"] == 1.0:
            assert "label defer_everything" in text or "deferred 100%" in text
        link1 = next(x for x in text.splitlines() if x.startswith("Link 1 "))
        assert "read back from the file in process" in link1 and rec["restart"]["input_keys"] == \
            ["action", "bit", "channel", "root"]
        assert [d for _, d in rec["ledger"]] == ["owner"] * 3 and [d for d, _ in rec["ledger"]] == \
            ["retain", "revert", "retain"]
        later = rec["restart"]
        assert later["pid"] != later["parent_pid"]                 # a new process
        assert later["wrote"] == {"learning_gaps": 0, "learning_experiments": 0, "learning_candidates": 0}
        assert later["practice_imported"] is False
        words = ("None", "One", "Two", "Three")
        assert f"{words[sum(rec['links'][k] for k in ('1', '2', '3'))]} of four links pass" in text
    else:
        assert "Kept overnight: nothing eligible; the record where it broke:" in text
        assert rec["links"] == {"1": False, "2": False, "3": False, "4": "not built yet"}
    assert list(scratch.iterdir()) == []                           # the scratch individual is gone
