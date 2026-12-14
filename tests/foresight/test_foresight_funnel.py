"""The opportunity funnel (acceptance/foresight/funnel.py) on a tiny synthetic records file: every stage counted per
family from the task records and the pass records, the terminal reason of each task, and the later matches as a
lower bound when no individual was kept."""
import json

from neuroscifi.acceptance.foresight import funnel


def _task(order, family, outcome, verdict, *, reason=None, performed=1, channel="independent", reflex=False,
          tries=("accepted",), kind="files", intent="rename", harness=None, skill=None):
    return {"record": "task", "arm": "full_owner_yes", "seed": 0, "order": order, "family": family, "kind": kind,
            "intent": intent, "checker": {"verdict": verdict},
            "runner": {"outcome": outcome, "reason": reason, "performed": performed, "channel": channel,
                       "reflex": reflex, "skill": skill, "plan_tries": list(tries), "harness": harness}}


def _pass(induced=0, trials=0, eligible=0, promoted=()):
    return {"record": "pass", "arm": "full_owner_yes", "seed": 0, "after": "pass after x",
            "owner_promoted": [{"promoted": True, "skill": s} for s in promoted],
            "pass": {"record": {"parts": {"induce": {"induced": induced}, "trials": {"trials": trials,
                                                                                     "eligible": eligible},
                                          "promote": {"promoted": 0}}}}}


def test_the_funnel_of_a_tiny_run(tmp_path):
    rows = [_task(0, "B", "verified", "pass"),
            _task(1, "B", "verified", "fail"),
            _task(2, "C", "verified", "pass", channel="same_channel"),
            _task(3, "C", "exhausted", "fail", reason="budget_tokens"),
            _task(4, "C", "failed", "fail", reason="no_plan", performed=0, tries=("c", "c")),
            _task(5, "B", "refused", "fail", reason="refused_repeatedly", performed=0),
            _pass(induced=1, trials=16, eligible=1, promoted=("nk_a",)),
            _task(6, "B", "verified", "pass", reflex=True, skill="nk_a"),
            _task(7, "B", "refused", "pass", reason="risk_above_grant", performed=0, intent="refuse_all"),
            _task(8, "B", "unverified", "fail", intent="rename")]
    path = tmp_path / "records.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    records, run_dir = funnel.load(tmp_path)
    assert run_dir == tmp_path and len(records) == len(rows)
    out = funnel.funnel(records, run_dir)["full_owner_yes"]
    st = out["stages"]
    assert out["columns"] == ["B", "C", "all"]
    assert st["tasks"] == {"B": 6, "C": 3, "all": 9}
    assert st["plan accepted"] == {"B": 6, "C": 2, "all": 8}
    assert st["grounded action"] == {"B": 4, "C": 2, "all": 6}
    assert st["runner verified"] == {"B": 3, "C": 1, "all": 4}
    assert st["independently verified"] == {"B": 2, "C": 1, "all": 3}
    assert st["eligible for induction"] == {"B": 1, "C": 0, "all": 1}          # the reflex run and C's channel
    assert st["usable sources"]["all"] is None                                  # no individual kept
    assert st["skills induced"]["all"] == 1 and st["trials run"]["all"] == 16 and st["adopted"]["all"] == 1
    assert st["later matched"] == {"B": 2, "C": 0, "all": 2}                    # the reflex run and the later rename
    assert st["reflex used"]["all"] == 1 and st["reflex succeeded"]["all"] == 1
    reasons = {w: v["all"] for w, v in out["reasons"].items()}
    assert reasons == {"verified": 4, "budget": 1, "no_plan": 1, "invalid_arguments": 1, "refusal_words": 1,
                       "check_failed": 1, "other": 0}
    assert any("lower bound" in n for n in out["notes"])
    text = funnel.table(funnel.funnel(records, run_dir))
    assert "[full_owner_yes]" in text and "later matched" in text


def test_records_without_plan_tries_say_not_available(tmp_path):
    row = _task(0, "C", "failed", "fail")
    del row["runner"]["plan_tries"]
    (tmp_path / "r.jsonl").write_text(json.dumps(row) + "\n")
    records, run_dir = funnel.load(tmp_path / "r.jsonl")
    assert run_dir is None
    out = funnel.funnel(records)["full_owner_yes"]
    assert out["stages"]["plan accepted"] == {"C": None, "all": None}
    assert "n/a" in funnel.table({"full_owner_yes": out})


def test_usable_sources_follow_skills_material_for_acknowledged_service_calls():
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE nervous_steps (episode_id, decision, result, verdict, channel, level)")
    db.executemany("INSERT INTO nervous_steps VALUES (?, ?, ?, ?, ?, ?)", [
        ("files", "allowed", "performed", "pass", "independent", "cli"),
        ("service", "allowed", "performed", "unknown", "same_channel", "api"),
        ("refused", "refused", "performed", "unknown", "same_channel", "api")])
    verified = {"outcome": "verified", "channel": "independent"}
    assert funnel._usable(db, dict(verified, id="files"))
    assert funnel._usable(db, dict(verified, id="service"))       # skills.acknowledged: the goal read back
    assert not funnel._usable(db, {"id": "service", "outcome": "verified", "channel": "same_channel"})
    assert not funnel._usable(db, {"id": "service", "outcome": "partial", "channel": "independent"})
    assert not funnel._usable(db, dict(verified, id="refused"))
