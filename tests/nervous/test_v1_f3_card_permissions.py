"""v1 fix lane F3, architecture review item 3 (brief's opening paragraph: on return Neuro knows "what it has permission to
do next"; spec 5.1, a core promise): the state card's `permissions`.

The card had the goal, constraints, questions, evidence, decisions, approvals, effects and next step, but nothing of
the permissions. It now carries the live grants that cover the places the task acted in (the grants its allowed steps
were decided under, and any grant in force on the same place or a folder holding it), each with its highest risk and
its expiry, and whether the asking surface may ask for an action now; research acts in no place; an action whose
places are not in the records is named in `uncertain`. A phone not marked as the owner's gets only "this phone cannot
act", no grant detail. Said by voice in the same words. The worlds are the K10 worlds (test_v1_n2_reconcile)."""
import json
import time

import test_v1_n2_reconcile as k10
from nervous_loopkit import act_task, grant

from neuroscifi.instance import store
from neuroscifi.nervous import grants
from neuroscifi.voice import bridge as vbridge
from neuroscifi.webcortex import orchestrator, resume, state

world = k10.world
FAMILY = "f" * 64


def card(db, task_id, **kw):
    return resume.answer(db, "resume", k10.LATER + 10, task_id=task_id, **kw)["card"]


def test_f3_the_card_names_the_grants_that_cover_the_tasks_places(world, tmp_path):
    db, path, ws, gid = world
    task_id, _qid, _ = k10.cut_off_task(db, path, lands=False)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    grant(db, environment="files", scope_value=str(elsewhere), risk_max="reversible")     # irrelevant: another place
    held = card(db, task_id, surface="console")
    perm = held["permissions"]
    assert [(g["grant_id"], g["risk_max"], g["expires_at"]) for g in perm["grants"]] == [(gid, "persistent", None)]
    assert perm["may_act"] is True and "permissions" not in held["uncertain"]
    assert f"Allowed in {ws.name} up to lasting changes, with no end date." in perm["said"]
    grants.revoke(db, gid, k10.LATER + 1, by="owner_cli")
    again = grant(db, k10.LATER + 2, environment="files", scope_value=str(ws), risk_max="reversible",
                  expires_at=k10.LATER + 86400 * 3, origins=["console", "cli"])        # the same place, granted again
    perm = card(db, task_id, surface="console")["permissions"]
    assert [(g["grant_id"], g["risk_max"], g["expires_at"]) for g in perm["grants"]] == \
        [(again, "reversible", k10.LATER + 86400 * 3)]
    assert card(db, task_id, surface="console")["permissions"]["may_act"] is True
    grants.revoke(db, again, k10.LATER + 3, by="owner_cli")
    perm = card(db, task_id, surface="console")["permissions"]
    assert perm["grants"] == [] and "No permission is in force" in perm["said"]


def test_f3_a_phone_not_marked_as_the_owners_reads_only_that_it_cannot_act(world):
    db, path, ws, gid = world
    task_id, _qid, _ = k10.cut_off_task(db, path, lands=False)
    with store.write(db):
        db.execute("UPDATE web_tasks SET family=? WHERE id=?", (FAMILY, task_id))
    perm = card(db, task_id, family=FAMILY)["permissions"]
    assert perm == {"may_act": False, "grants": None, "withheld": True, "said": "This phone cannot act."}
    marked = card(db, task_id, own_family=FAMILY)["permissions"]           # control: the owner's own phone
    assert [g["grant_id"] for g in marked["grants"]] == [gid] and marked["may_act"] is False
    assert "This phone cannot act." in marked["said"] and ws.name in marked["said"]


def test_f3_research_acts_nowhere_and_an_action_without_steps_is_not_established(world):
    db, path, ws, gid = world
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, time.time())
    research = orchestrator.submit(db, "Zephyr compiler release notes", time.time(), origin="console",
                                   mode="quick_lookup")["id"]
    held = card(db, research, surface="console")
    assert held["permissions"]["grants"] == [] and "permissions" not in held["uncertain"]
    assert "acts in no place" in held["permissions"]["said"]
    queued = act_task(db, "Rename notes.txt to ideas.txt")                  # never ran: no place in its records
    held = card(db, queued, surface="console")
    assert held["permissions"]["grants"] is None and "permissions" in held["uncertain"]


def test_f3_voice_says_the_permissions_in_the_same_words(world):
    db, path, ws, gid = world
    task_id, _qid, _ = k10.cut_off_task(db, path, lands=False)
    answer = resume.answer(db, "resume", k10.LATER + 10, task_id=task_id, surface="console", asker="voice")
    reply = vbridge._resumed(answer)
    assert answer["card"]["permissions"]["said"] in " ".join(reply.speech)
    assert json.dumps(answer["card"]["permissions"]["grants"])                # the same JSON the pages draw
