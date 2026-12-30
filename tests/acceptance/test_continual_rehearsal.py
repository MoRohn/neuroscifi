"""The whole rehearsal: two small development streams for each diagnostic design, in every copy that can be run."""
import json

from continual_runkit import run_studies
from neuroscifi.acceptance.continual import arms, run

RUN = {f"{s} {a.name}" for s in ("10.1", "10.3", "10.4", "10.5", "11") for a in arms.STUDIES[s].arms if not a.lacks}


def test_the_rehearsal_runs_through_is_labelled_and_is_not_evidence(tmp_path):
    out = tmp_path / "rehearsal"
    said = run_studies.rehearse(out)
    # the time only shows that the rehearsal is still a small one: a slow CI machine took 11.68 minutes (2026-12-30)
    assert said["minutes"] < 30 and said["control"]["deferral"] == "failed"
    copies = [name for found in said["diagnostics"].values() for d in found for name in d["copies"]]
    assert len(copies) == len(set(copies)) and set(copies) == RUN
    assert {n["not_run"] for n in said["not_run"]} == {arms.NO_SWITCH}
    for design, found in said["diagnostics"].items():
        for d in found:
            assert (d["use"], d["registered"], d["offered"]["streams"]) == ("rehearsal, not evidence", False, 2)
            assert d["offered"]["counts"]["assigned"] == 4 and d["requests"]["by_status"].get("unreported") is None
            assert d["requests"]["eligible"] == 28 and d["offered"]["evidence"] == [["stand-in", "scripted"]]
            assert len(d["methods"]) == 2 and all(set(w) == {"proposed", "compared", "adopted", "reverted"} for w in d["methods"].values())
            assert set(d["snapshots"]) == ({"original", "late"} if design == "recursive" else set())
    assert json.loads((out / "report.json").read_text()) == said
    rows = [json.loads(line) for f in out.glob("*.jsonl") if f.name != "control.jsonl" for line in f.read_text().splitlines()]
    assert len(rows) > 500
    for row in rows:
        assert row.get("use", row.get("arm", "")).startswith(run.REHEARSAL)
        assert row.get("label", "stand-in") == "stand-in"
        assert "label" in row or row["event"] in ("assign", "observe", "charge")
    assert not (out / "scratch").exists() and str(out) not in run_studies._git("worktree", "list")
