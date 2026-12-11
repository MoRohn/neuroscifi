"""Who may act under whose authority across devices (NERVOUS SPEC 6.7, 15.3; lane N13): a device never acts under
another device's grant, the home never decides an operation for a device from another device's grant, a result is
taken only from the device the request was addressed to, a device's own owner's allow-list bounds what any home grant
allows, and every malformed, oversized, wrongly signed, stale, replayed or unknown message is refused before any
work and counted."""
import time

import pytest

from neuroscifi.nervous import authority, intent, record
from neuroscifi.nervous.mesh import protocol
from neuroscifi.nervous.mesh import store as device_store
from neuroscifi.webcortex import signing

from mesh_testkit import another_device, close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def _envelope(pair, request_row):
    return {"id": request_row["id"], "kind": request_row["kind"], "cancel": False, "body": request_row["body"]}


def _write_body(pair, env, grant_for_device, name="x.txt"):
    """A perform body carrying the home-signed copy of `grant_for_device` (a grant naming some device)."""
    from neuroscifi.nervous.levels import Operation, Target
    op = Operation("write_file", "cli", "create", "write", 0, (Target("path", str(env.root) + "/" + name),),
                   {"path": name, "bytes": 2}, "text", "hi",
                   predicates=({"p": "file_exists", "path": name},))
    return {"env": {"kind": env.kind, "id": env.id, "grant_id": env.grant_id}, "level": "cli",
            "grant": protocol.grant_copy(pair.home.key, grant_for_device), "op": protocol.op_json(op)}


def test_device_cannot_act_under_another_devices_grant(pair):
    env_b = pair.ready()
    c, c_work = another_device(pair)
    device_store.allow(c.db, "files", "path_prefix", str(c_work), "persistent", ("cli",), time.time())
    c_grant_id = pair.grant(path=c_work, device=device_store.home(c.db)["device"])
    c_grant = [g for g in authority.load(pair.db) if g.id == c_grant_id][0]
    # the home asks B to act under C's grant: B refuses, and performs nothing
    asked = record.send_request(pair.db, pair.device_id, "perform", "persistent", _write_body(pair, env_b, c_grant),
                                time.time())
    message = pair.device.handle(_envelope(pair, asked))
    assert message["result"] == {"refused": "not_this_device"} and pair.device.refused["not_this_device"] == 1
    assert not (c_work / "x.txt").exists() and not (pair.workspace / "x.txt").exists()
    # a grant copy the home did not sign (a device can never sign a grant) is refused the same way
    forged = _write_body(pair, env_b, [g for g in authority.load(pair.db) if g.id == env_b.grant_id][0])
    forged["grant"]["signature"] = signing.b64(pair.device.key.sign(b"NSF-GRANT-1\nforged"))
    asked = record.send_request(pair.db, pair.device_id, "perform", "persistent", forged, time.time())
    assert pair.device.handle(_envelope(pair, asked))["result"] == {"refused": "grant_copy"}
    # the home never decides for B from C's grant
    from neuroscifi.nervous.levels import Operation, Target
    op = Operation("write_file", "cli", "create", "write", 0, (Target("path", str(c_work / "y.txt")),),
                   {"path": "y.txt", "bytes": 2}, "text", "hi")
    env_into_c = type(env_b)(env_b.kind, env_b.id, pair.device_id, c_grant_id, str(c_work), {})
    task = authority.TaskContext("11111111-2222-3333-4444-555555555555", "cli", None, "0" * 64, "persistent",
                                 {0: "create"})
    decision = authority.decide(pair.db, task, op, env_into_c, time.time(), level_reason=lambda o, e: None,
                                sandbox_reason=lambda: None, secret_names=())
    assert not decision.allowed and decision.reason == "out_of_scope"         # B's own grant covers B's folder
    # a result for C's request, signed by B, is refused not_addressed
    c_request = record.send_request(pair.db, device_store.home(c.db)["device"], "perceive", "observe",
                                    {"env": {}}, time.time())
    status, answer = pair.device.call("/mesh/result", {"id": c_request["id"], "state": "done", "result": {}})
    assert (status, answer) == (403, {"refused": "not_addressed"})
    assert record.request(pair.db, c_request["id"])["state"] == "sent"


def test_the_devices_own_allow_list_bounds_every_home_grant(pair):
    env = pair.ready(risk="persistent")
    device_store.disallow(pair.device.db, "files", "path_prefix", str(pair.workspace.resolve()))
    pair.allow(risk="observe")                                  # its owner lets the home look only
    grant = [g for g in authority.load(pair.db) if g.id == env.grant_id][0]
    asked = record.send_request(pair.db, pair.device_id, "perform", "persistent", _write_body(pair, env, grant),
                                time.time())
    assert pair.device.handle(_envelope(pair, asked))["result"] == {"refused": "not_allowed_here"}
    assert not (pair.workspace / "x.txt").exists()
    # a perceive is within the place, so it is performed
    perceive = record.send_request(pair.db, pair.device_id, "perceive", "observe",
                                   {**_write_body(pair, env, grant), "op": None}, time.time())
    assert pair.device.handle(_envelope(pair, perceive))["state"] == "done"


def test_a_secret_never_leaves_home(pair):
    env = pair.ready()
    provider = pair.remote(env)[0]
    from neuroscifi.nervous.levels import Operation, Target
    op = Operation("write_file", "cli", "create", "write", 0, (Target("path", str(pair.workspace / "k")),),
                   {"path": "k"}, "secret", "token")
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "not_performed" and "never leaves" in effect.facts["refused"]
    assert pair.db.execute("SELECT count(*) FROM nervous_requests").fetchone() == (0,)
    provider.close()


def _signed(pair, path, payload, *, now=None, counter=None, key=None, device=None, used_nonce=None):
    home = device_store.home(pair.device.db)
    n = counter if counter is not None else device_store.next_counter(pair.device.db)
    body = protocol.dumps({**payload, "n": n})
    headers = protocol.sign_request(key or pair.device.key, device or home["device"], path, body,
                                    time.time() if now is None else now, used_nonce)
    return body, headers


@pytest.mark.parametrize("case, reason, status", [
    ("not_json", "malformed", 400), ("not_canonical", "malformed", 400), ("no_headers", "malformed", 400),
    ("oversized", "oversized", 413), ("unknown_path", "unknown_path", 404), ("unknown_device", "unknown_device", 401),
    ("wrong_key", "bad_signature", 401), ("tampered", "bad_signature", 401), ("stale", "stale", 401),
    ("future", "stale", 401), ("no_counter", "counter_reused", 401), ("forbidden_key", "crossing", 422),
])
def test_every_bad_message_is_refused_before_any_work_and_counted(pair, case, reason, status):
    pair.ready()
    payload, path = {"wait": 0}, "/mesh/next"
    body, headers = _signed(pair, path, payload)
    if case == "not_json":
        body = b"{nope"
        headers = protocol.sign_request(pair.device.key, pair.device_id, path, body, time.time())
    elif case == "not_canonical":
        body = b'{"n": 99, "wait": 0}'
        headers = protocol.sign_request(pair.device.key, pair.device_id, path, body, time.time())
    elif case == "no_headers":
        headers = {}
    elif case == "oversized":
        body, headers = _signed(pair, path, {"wait": 0, "pad": "x" * protocol.MAX_REQUEST_BYTES})
    elif case == "unknown_path":
        path = "/mesh/discover"
    elif case == "unknown_device":
        body, headers = _signed(pair, path, payload, device="f" * 16)
    elif case == "wrong_key":
        body, headers = _signed(pair, path, payload, key=signing.SparkKey.load_or_create(pair.root / "other-key"))
    elif case == "tampered":
        body = body.replace(b'"wait":0', b'"wait":1')
    elif case == "stale":
        body, headers = _signed(pair, path, payload, now=time.time() - protocol.SKEW - 5)
    elif case == "future":
        body, headers = _signed(pair, path, payload, now=time.time() + protocol.SKEW + 5)
    elif case == "no_counter":
        body = protocol.dumps(payload)
        headers = protocol.sign_request(pair.device.key, pair.device_id, path, body, time.time())
    elif case == "forbidden_key":
        body, headers = _signed(pair, "/mesh/advert", {"advert": {"os": "linux"}, "text": "a screen's words"})
        path = "/mesh/advert"
    before = pair.db.execute("SELECT counter, last_seen FROM nervous_devices").fetchone()
    got = protocol.post(pair.url, path, body, headers)
    assert got[0] == status and protocol.loads(got[2]) == {"refused": reason}
    assert dict(pair.home.refused) == {reason: 1}
    if reason not in ("crossing",):
        assert pair.db.execute("SELECT counter, last_seen FROM nervous_devices").fetchone() == before
    assert pair.db.execute("SELECT count(*) FROM nervous_requests").fetchone() == (0,)
    # every refusal is signed by the home and bound to the message it answers
    assert protocol.response_verified(pair.home.key.public, got[0], path, headers.get("X-NSF-Nonce") or "", got[2],
                                      got[1].get(protocol.HOME_HEADER)) or case in ("no_headers", "unknown_path")


def test_an_answer_not_signed_by_the_pinned_home_is_refused(pair):
    pair.ready()
    real = pair.device.transport

    def forged(url, path, body, headers, **kw):
        status, answer_headers, data = real(url, path, body, headers, **kw)
        return status, {**answer_headers, protocol.HOME_HEADER: signing.b64(bytes(64))}, data
    pair.device.transport = forged
    assert pair.device.once() == "refused" and pair.device.refused["bad_home_signature"] == 1


def test_an_invite_is_spent_once_and_expires(pair):
    line = pair.invite()
    pair.device.enrol(line, "laptop")
    other = pair.root / "d"
    other.mkdir()
    from neuroscifi.instance import store
    from neuroscifi.nervous.mesh.embody import Embodiment
    store.create(other / "d.sqlite", time.time()).close()
    d = Embodiment(other / "d.sqlite", transport=pair.wire)
    pair.extra.append(d)
    with pytest.raises(ValueError, match="invite_unknown"):
        d.enrol(line, "tablet")             # S2 (R-14): a label that passes the rules, so the invite is what fails
    assert pair.home.refused["invite_unknown"] == 1
    assert record.take_invite(pair.db, "x" * 22, time.time()) is None
    challenge = "y" * 22
    record.add_invite(pair.db, challenge, time.time() - record.INVITE_SECONDS - 1)
    assert record.take_invite(pair.db, challenge, time.time()) is None


def test_only_the_owners_commands_approve_or_revoke_a_device():
    """Nothing but the owner's commands (nervous/mesh/cli.py, typed at home) names the writers that enrol or revoke
    a device: no handler of a device's message, no runtime module, no model tool; and the home's handler serves no
    path that approves, widens or re-enrols."""
    import ast
    from pathlib import Path
    src = Path(record.__file__).resolve().parents[1]
    found = set()
    for path in sorted(src.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
            {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
        if names & {"approve_device", "revoke_device"}:
            found.add(path.relative_to(src).as_posix())
    assert found == {"nervous/mesh/cli.py"}
    assert protocol.PATHS == ("/mesh/enrol", "/mesh/advert", "/mesh/next", "/mesh/result", "/mesh/sync")


def test_a_perform_needs_an_intention_from_the_plan(pair):
    """The home decides every delegated operation as any other (authority.decide): an intention the plan does not
    hold is refused before anything is sent."""
    env = pair.ready()
    provider = pair.remote(env)[0]
    provider._env = env
    from neuroscifi.nervous import percept as pc
    blank = pc.Builder("files", env.id, env.device).build(env_class="0" * 16, at=time.time())
    op = provider.ground(intent.Intention(0, "create", "z", {"path": "z"}), "write", None, "z", blank)
    task = authority.TaskContext("11111111-2222-3333-4444-555555555555", "cli", None, "0" * 64, "persistent",
                                 {0: "discover"})
    decision = authority.decide(pair.db, task, op, env, time.time(), level_reason=lambda o, e: None,
                                sandbox_reason=lambda: None, secret_names=())
    assert decision.reason == "verb_not_in_plan"
    provider.close()
