"""v1 fix lane F1, security review HIGH-1: only the owner's decision continues an action cut off midway.

"Continue" said to voice resolves to the newest owner task; when that is an action cut off midway (started on the
console), queueing it again would make its continuation with no question asked: voice (and Pocket) would start an
action, and the interrupt question would no longer be the owner's decision. orchestrator.requeue refuses an action
task unless its caller is the console or the CLI (decides_action=True), and the refusal says where the owner decides.
The worlds are the K10 worlds (test_v1_n2_reconcile): a real folder, the real command level, a scripted model."""
import time

import pytest
import test_v1_n2_reconcile as k10

from neuroscifi.instance.errors import Conflict
from neuroscifi.voice.bridge import Bridge, Principal
from neuroscifi.webcortex import orchestrator, state

world = k10.world
VOICE_OWNER = Principal(name="owner", owner=True, research=True, origin="voice", label="Owner console",
                        device_prefix="console:")


def test_f1_voice_continue_never_continues_an_action_cut_off_midway(world):
    db, path, ws, _ = world
    task_id, qid, _ = k10.cut_off_task(db, path, lands=False)
    for ctx in ({}, {"last_task_id": task_id}):          # the newest owner task, and the conversation's own
        said = Bridge(time.time).handle(db, VOICE_OWNER, ctx, "continue the previous investigation", None)
        assert said.intent == "refused" and said.follow is None
        assert "console" in said.text and "decide" in said.text
    assert k10.child_of(db, task_id) == []                                 # no continuation queued
    assert db.execute("SELECT resolved_at FROM pending WHERE id=?", (qid,)).fetchone()[0] is None   # still asked


@pytest.mark.parametrize("origin,family", [("voice", None), ("pocket", None), ("pocket-voice", "fam-A")])
def test_f1_requeue_of_an_action_without_the_owners_decision_is_refused(world, origin, family):
    db, path, ws, _ = world
    task_id, qid, _ = k10.cut_off_task(db, path, lands=False)
    for status in ("failed", "cancelled", "partial"):
        db.execute("UPDATE web_tasks SET status=?, family=? WHERE id=?", (status, family, task_id))
        db.commit()
        with pytest.raises(Conflict, match="console"):
            orchestrator.requeue(db, task_id, k10.LATER + 1, origin=origin, family=family)
    assert k10.child_of(db, task_id) == []


def test_f1_control_the_console_and_the_cli_still_decide_and_voice_still_continues_research(world):
    db, path, ws, _ = world
    task_id, qid, _ = k10.cut_off_task(db, path, lands=False)
    first = orchestrator.requeue(db, task_id, k10.LATER + 1, origin="console", decides_action=True)
    assert first["requeued"] == "child" and k10.child_of(db, task_id) == [first["id"]]
    assert orchestrator.requeue(db, task_id, k10.LATER + 2, origin="cli", decides_action=True)["id"] == first["id"]
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, time.time())
    research = orchestrator.submit(db, "Zephyr compiler release notes", time.time(), origin="voice", mode="quick_lookup")
    orchestrator.cancel(db, research["id"], time.time())
    said = Bridge(time.time).handle(db, VOICE_OWNER, {"last_task_id": research["id"]},
                                    "continue the previous investigation", None)
    assert said.intent == "continue_research" and orchestrator.get(db, said.task_id)["parent_id"] == research["id"]
