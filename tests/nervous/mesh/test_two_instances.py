"""The two-instance loopback test (NERVOUS SPEC 15.9, lane N13): A, a scratch individual, is the home with its
listener on 127.0.0.1:0; B, another scratch individual, embodies A's agent through its own embodiment file and key.
Enrolment needs the owner's approval; a delegated files operation is performed on B and verified on B and on A; a
skill reaches B and is dropped when A rolls it back; the stop switch halts B; a revoked B is refused at its next
call and forgets its copies; a replayed message is refused; a cancel reaches B before it performs; and an operation
whose answer was lost on a killed connection is performed once, never sent again, and ends `detached`."""
import time

import pytest

from neuroscifi.instance.errors import Conflict, NotFound, ValidationError
from neuroscifi.nervous import authority, config, intent, record, verify
from neuroscifi.nervous import cli as nervous_cli
from neuroscifi.nervous.mesh import delegate, protocol, sync
from neuroscifi.nervous.mesh import store as device_store

from mesh_testkit import TASK, action_task, active_skill, close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def _write_op(pair, env, provider, before, name="out.txt", text="hello from home"):
    return provider.ground(intent.Intention(0, "create", name, {"path": name}), "write", None, text, before)


def _task(**kw):
    return authority.TaskContext(TASK, "cli", None, "0" * 64, "persistent", {0: "create"}, **kw)


def test_enrol_requires_owner_approval(pair):
    asked = pair.enrol(approve=False)
    row = record.device(pair.db, asked["device"])
    assert row["state"] == "pending" and row["key_fingerprint"] == asked["fingerprint"] == pair.device.key.fingerprint
    # pending: every message is refused before any work, and nothing can be granted to it
    assert pair.device.once() == "pending"
    assert pair.device.send_advert() == {"refused": "pending"}
    with pytest.raises(ValidationError):
        pair.grant()
    assert record.device(pair.db, asked["device"])["advert"] is None
    # only the owner's approval with the exact fingerprint moves it
    with pytest.raises(NotFound):
        record.approve_device(pair.db, "0000-" + asked["fingerprint"][5:], time.time())
    record.approve_device(pair.db, asked["fingerprint"], time.time())
    with pytest.raises(Conflict):
        record.approve_device(pair.db, asked["fingerprint"], time.time())
    assert pair.device.once() == "idle" and device_store.home(pair.device.db)["state"] == "enrolled"
    # the same key cannot ask again, and an invite is spent once
    line = pair.invite()
    with pytest.raises(ValueError):
        pair.device.enrol(line, "again")                  # this device has a home
    assert pair.home.refused["pending"] == 2


def test_an_advert_is_recorded_and_widens_nothing(pair):
    pair.enrol()
    pair.allow()
    assert pair.device.send_advert() == {"ok": True}
    advert = record.device(pair.db, pair.device_id)["advert"]
    assert advert["levels"] == {"files": ["cli"]} and advert["providers"] == {"files": ["CliProvider"]}
    assert not authority.load(pair.db, device=pair.device_id)            # an advert grants nothing


def test_delegated_step_executes_on_b_and_verifies_on_a(pair):
    env = pair.ready()
    pair.run_device(wait=0.5)
    providers = pair.remote(env)
    assert [p.level for p in providers] == ["cli"]
    provider = providers[0]
    before = provider.perceive(env)
    assert before.device == pair.device_id and before.facts == {"files": {}} and before.text == ()
    op = _write_op(pair, env, provider, before)
    decision = authority.decide(pair.db, _task(), op, env, time.time(), level_reason=lambda o, e: provider.available(e),
                                sandbox_reason=lambda: None, secret_names=())
    assert decision.allowed and decision.grant_id == env.grant_id
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "performed" and effect.facts["device_verdict"] == "pass"
    assert (pair.workspace / "out.txt").read_text() == "hello from home"
    after = provider.perceive(env)
    assert verify.verify(op.predicates, (), before, after, channel="independent").verdict == "pass"     # on A
    kinds = [r[0] for r in pair.db.execute("SELECT kind FROM nervous_requests ORDER BY created_at")]
    assert kinds == ["perceive", "perform", "perceive"]
    assert {s for (s,) in pair.db.execute("SELECT state FROM nervous_requests")} == {"done"}
    assert not pair.home.refused and not pair.device.refused
    provider.close()


def test_a_skill_reaches_b_and_a_rollback_at_home_drops_it(pair):
    pair.ready()
    skill = active_skill(pair.db, 1, "1" * 16)
    assert pair.device.sync() == {"stored": 1, "dropped": 0, "refused": 0}
    copies = sync.held_copies(pair.device.db)
    assert [c["lineage"] for c in copies] == ["1" * 16] and "sources" not in copies[0]["body"]
    assert pair.device.sync() == {"stored": 0, "dropped": 0, "refused": 0}          # nothing new
    assert record.device(pair.db, pair.device_id)["skill_vector"] == {"1" * 16: 1}
    pair.db.execute("UPDATE nervous_skills SET state='rolled_back', reason='owner', state_at=?, updated_at=? "
                    "WHERE id=?", (time.time(), time.time(), skill))
    assert pair.device.sync() == {"stored": 0, "dropped": 1, "refused": 0}
    assert sync.vector(pair.device.db) == {}


def test_kill_switch_halts_b(pair):
    pair.ready()
    nervous_cli.stop(pair.db, time.time())
    assert pair.device.once() == "halted" and pair.device.halted
    nervous_cli._cmd_resume(pair.db, None, time.time())
    assert not config.load(pair.db).config.halted
    assert pair.device.once() == "idle" and not pair.device.halted


def test_revoked_b_refused(pair):
    env = pair.ready()
    active_skill(pair.db, 1, "1" * 16)
    pair.device.sync()
    pair.device.once()                                      # a request makes the device store its grant copy
    record.revoke_device(pair.db, pair.device_id, time.time())
    assert not authority.load(pair.db, device=pair.device_id)                    # its grants went with it
    assert authority.load(pair.db, device=pair.device_id, revoked=True)[0].revoked_by == "owner_cli"
    assert pair.device.once() == "revoked"
    assert pair.home.refused["revoked"] == 1
    assert device_store.home(pair.device.db)["state"] == "revoked"
    assert sync.vector(pair.device.db) == {} and not pair.device.db.execute("SELECT 1 FROM grants").fetchone()
    assert pair.device.once() == "revoked" and pair.home.refused["revoked"] == 1     # it calls no more
    with pytest.raises(ValidationError):
        pair.grant()
    assert delegate.RemoteProvider("cli", {"db_path": str(pair.home_path)}).available(env).endswith("is revoked")


def test_a_replayed_message_is_refused(pair):
    pair.ready()
    home = device_store.home(pair.device.db)
    body = protocol.dumps({"n": device_store.next_counter(pair.device.db), "wait": 0})
    headers = protocol.sign_request(pair.device.key, home["device"], "/mesh/next", body, time.time())
    first = protocol.post(pair.url, "/mesh/next", body, headers)
    again = protocol.post(pair.url, "/mesh/next", body, headers)
    assert first[0] == 200 and again[0] == 401 and protocol.loads(again[2]) == {"refused": "replayed"}
    fresh = protocol.sign_request(pair.device.key, home["device"], "/mesh/next", body, time.time())
    assert protocol.loads(protocol.post(pair.url, "/mesh/next", body, fresh)[2]) == {"refused": "counter_reused"}
    assert pair.home.refused == {"replayed": 1, "counter_reused": 1}


def test_a_cancel_reaches_b_before_it_performs(pair):
    env = pair.ready()
    action_task(pair.db)
    pair.run_device(wait=0.5)
    provider = pair.remote(env, task_id=TASK)[0]
    before = provider.perceive(env)
    op = _write_op(pair, env, provider, before)
    pair.db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE id=?", (TASK,))
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "not_performed" and "cancelled" in effect.facts["refused"]
    assert not (pair.workspace / "out.txt").exists()
    assert pair.device.refused["cancelled"] == 1
    provider.close()


def test_at_most_once_across_a_killed_connection(pair, monkeypatch):
    env = pair.ready()
    monkeypatch.setattr(protocol, "LEASE_SECONDS", 1)
    pair.run_device(wait=0.3)
    provider = pair.remote(env)[0]
    before = provider.perceive(env)
    pair.wire.drop.add("/mesh/result")
    op = _write_op(pair, env, provider, before)
    effect = provider.perform(op, env, stop=lambda: False)
    assert (effect.result, effect.error) == ("error", "detached")              # the step ends interrupted_action
    assert (pair.workspace / "out.txt").read_text() == "hello from home"         # performed once
    performs = pair.db.execute("SELECT id, state FROM nervous_requests WHERE kind='perform'").fetchall()
    assert len(performs) == 1 and performs[0][1] == "expired"                     # never sent again
    pair.stop.set()
    pair.threads[-1].join(10)
    pair.wire.drop.clear()
    assert len(device_store.queued(pair.device.db)) == 1
    assert pair.device.flush() == 1                                               # the home refuses it: lease_lost
    assert pair.home.refused["lease_lost"] == 1 and device_store.queued(pair.device.db) == []
    # the same request delivered again is never performed again
    envelope = {"id": performs[0][0], "kind": "perform", "cancel": False,
                "body": record.request(pair.db, performs[0][0])["body"]}
    (pair.workspace / "out.txt").unlink()
    assert pair.device.handle(envelope)["result"] == {"refused": "redelivered"}
    assert not (pair.workspace / "out.txt").exists()
    provider.close()


# ---- lane N17: the mesh wired into the commands and the runner --------------------------------------------------------
WRITE = {"intentions": [{"verb": "create", "object": "out.txt", "expect": [],
                         "parameters": {"path": "out.txt", "text": "hello from home"}}],
         "goal": [{"p": "file_exists", "path": "out.txt"}]}


def _queued(db, objective):
    import json
    import uuid
    from neuroscifi.instance import store
    task_id, now = str(uuid.uuid4()), time.time()
    budget = {"max_steps": 30, "max_seconds": 300, "max_tokens": 24000, "max_rounds": 8, "max_replans": 1}
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, budget, usage, checkpoint, created_at, "
                   "updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (task_id, objective, "act", "queued", "cli", json.dumps(budget), "{}",
                    json.dumps({"ceiling": "persistent", "ceiling_reason": "cue"}), now, now))
    return task_id


def _cli(pair, *argv):
    import argparse
    parser = argparse.ArgumentParser()
    nervous_cli.register(parser.add_subparsers(dest="command"))
    return parser.parse_args(["nervous", *argv, "--db", str(pair.home_path)])


def test_a_grant_names_a_device_by_its_label(pair):
    asked = pair.enrol(approve=False)
    args = _cli(pair, "grant", "files", str(pair.workspace), "--up-to", "persistent", "--device", "laptop")
    with pytest.raises(nervous_cli.Refused, match="waits for your approval"):
        nervous_cli._cmd_grant(pair.db, args, time.time())
    record.approve_device(pair.db, asked["fingerprint"], time.time())
    out, _lines = nervous_cli._cmd_grant(pair.db, args, time.time())
    assert [g.device for g in authority.load(pair.db) if g.id == out["id"]] == [pair.device_id]
    with pytest.raises(nervous_cli.Refused, match="no device called desk"):
        nervous_cli._cmd_grant(pair.db, _cli(pair, "grant", "files", str(pair.workspace), "--up-to", "persistent",
                                             "--device", "desk"), time.time())
    # a folder on the device is not looked up here: it need not exist on this machine, but it is written in full
    elsewhere = _cli(pair, "grant", "files", "/srv/nsf-n17-absent/notes", "--up-to", "observe", "--device", "laptop")
    assert nervous_cli._cmd_grant(pair.db, elsewhere, time.time())[0]["id"].startswith("ng_")
    for bad in ("/srv/../etc", "relative/notes", "/etc/notes", "/"):
        with pytest.raises(ValidationError):
            nervous_cli._cmd_grant(pair.db, _cli(pair, "grant", "files", bad, "--up-to", "observe", "--device",
                                                 "laptop"), time.time())
    with pytest.raises(ValidationError, match="not an existing folder"):        # at home the folder must exist
        nervous_cli._cmd_grant(pair.db, _cli(pair, "grant", "files", "/srv/nsf-n17-absent/notes", "--up-to",
                                             "observe"), time.time())
    record.revoke_device(pair.db, pair.device_id, time.time())
    with pytest.raises(nervous_cli.Refused, match="was revoked"):
        nervous_cli._cmd_grant(pair.db, args, time.time())


def test_a_task_at_home_naming_the_laptop_runs_there_through_the_runner_and_is_verified(pair):
    from nervous_loopkit import Scripted, act, call, run        # tests/nervous is on the path (mesh_testkit)
    pair.ready()
    pair.run_device(wait=0.5)
    task_id = _queued(pair.db, "Write hello from home into out.txt in the work folder on the laptop")
    gateway = Scripted(WRITE, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="written")]])
    out = run(pair.db, pair.home_path, task_id, gateway, clock=time.time)
    action = out["result"]["action"]
    # Day 1 (UAT-06): "exists" is all the laptop's check reads, so the text asked for is named as not checked
    assert (out["status"], action["outcome"]) == ("partial", "unverified"), out
    assert out["result"]["answer"][0]["text"].startswith("Done, not fully checked: ")
    assert [c["p"] for c in action["not_checked"]] == ["request"]
    assert action["checked"] == [{"p": "file_exists", "subject": "out.txt", "value": None, "evidence": "read_back"}]
    assert (pair.workspace / "out.txt").read_text() == "hello from home"
    steps = record.steps(pair.db, action["episode"])
    assert [(s["op"], s["device"], s["verdict"]) for s in steps] == [("write_file", pair.device_id, "pass")]
    kinds = [k for (k,) in pair.db.execute("SELECT kind FROM nervous_requests ORDER BY created_at, id")]
    assert "perform" in kinds and kinds.count("perform") == 1
    # home stays the default: the same words without the device's label have no home grant to act under
    plain = _queued(pair.db, "Write hello from home into out.txt in the work folder")
    at_home = run(pair.db, pair.home_path, plain, Scripted(WRITE), clock=time.time)["result"]["action"]
    assert (at_home["outcome"], at_home["reason"]) == ("refused", "no_grant")
    # the device named, but no grant of it left: device_not_granted
    from neuroscifi.nervous import grants
    (live,) = [g for g in authority.load(pair.db) if g.live(time.time())]
    grants.revoke(pair.db, live.id, time.time(), by="owner_cli")
    other = _queued(pair.db, "Write hello from home into out.txt in the work folder on the laptop")
    refused = run(pair.db, pair.home_path, other, Scripted(WRITE), clock=time.time)["result"]["action"]
    assert (refused["outcome"], refused["reason"]) == ("refused", "device_not_granted")
    assert (pair.workspace / "out.txt").read_text() == "hello from home"            # nothing more was done


def test_stop_reaches_a_device_waiting_on_its_home_and_resume_clears_it(pair):
    pair.ready()
    pair.run_device(wait=0.5)
    deadline = time.monotonic() + 5
    while record.device(pair.db, pair.device_id)["last_seen"] is None and time.monotonic() < deadline:
        time.sleep(0.05)
    out, lines = nervous_cli._cmd_stop(pair.db, _cli(pair, "stop"), time.time())
    assert out["devices"] == [{"device": pair.device_id, "label": "laptop", "reachable": True}]
    assert lines[-1].startswith("laptop: in touch; every answer it gets from your machine now is the signed halt")
    deadline = time.monotonic() + 5
    while not pair.device.halted and time.monotonic() < deadline:
        time.sleep(0.05)
    assert pair.device.halted and not pair.device.refused                # the halt's signature checked on B
    out, lines = nervous_cli._cmd_resume(pair.db, None, time.time())
    assert out["devices"][0]["reachable"] and lines[-1] == "laptop: takes work again at its next call."
    deadline = time.monotonic() + 5
    while pair.device.halted and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not pair.device.halted


def test_a_device_that_is_not_enrolled_is_refused_by_authority(pair):
    env = pair.ready()
    allowed = authority.decide(pair.db, _looking(), _list_op(env), env, time.time(), level_reason=lambda o, e: None,
                               sandbox_reason=lambda: None, secret_names=())
    assert allowed.allowed
    # the schema never moves an enrolled device back to pending, so authority's reading of the row is replaced
    with pytest.MonkeyPatch.context() as m:
        m.setattr(record, "device", lambda db, device_id: {"state": "pending"})
        decision = authority.decide(pair.db, _looking(), _list_op(env), env, time.time(),
                                    level_reason=lambda o, e: None, sandbox_reason=lambda: None, secret_names=())
    assert (decision.allowed, decision.reason) == (False, "device_not_granted")


def _looking():
    return authority.TaskContext(TASK, "cli", None, "0" * 64, "persistent", {0: "discover"})


def _list_op(env):
    from neuroscifi.nervous.levels import Operation, Target
    return Operation("list_dir", "cli", "discover", "read", 0, (Target("path", env.root),), {"path": "."},
                     idempotent=True)


def test_the_prune_path_prunes_the_mesh(pair):
    from neuroscifi.instance import store
    pair.ready()
    old = time.time() - (record.REQUEST_DAYS + 1) * record.DAY
    request = record.send_request(pair.db, pair.device_id, "perceive", "observe", {"x": 1}, old)
    with store.write(pair.db):
        pair.db.execute("UPDATE nervous_requests SET state='revoked', updated_at=? WHERE id=?", (old, request["id"]))
    assert record.prune(pair.db, time.time())["requests"] == 1
    assert record.request(pair.db, request["id"]) is None
