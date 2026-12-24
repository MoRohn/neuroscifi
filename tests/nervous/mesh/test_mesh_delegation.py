"""Leases, idempotency and the offline route (NERVOUS SPEC 15.5, 15.8; lane N13): one claim wins a request, a request
the device started is never performed twice, a lease that runs out is a `detached` error, only a looking operation is
sent again, and a device out of reach is an unavailable route with an honest reason (the home keeps working)."""
import threading
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import levels, record
from neuroscifi.nervous.mesh import delegate, embody, protocol
from neuroscifi.nervous.mesh import store as device_store

from mesh_testkit import close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def test_lease_single_winner(pair):
    pair.ready()
    device = pair.device_id
    asked = record.send_request(pair.db, device, "perceive", "observe", {"env": {}}, time.time())
    won, barrier = [], threading.Barrier(8)

    def claim():
        db = store.connect(pair.home_path)
        try:
            barrier.wait()
            got = record.claim_request(db, device, "w", time.time(), protocol.LEASE_SECONDS)
            if got is not None:
                won.append(got["id"])
        finally:
            db.close()
    threads = [threading.Thread(target=claim) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert won == [asked["id"]]
    assert record.request(pair.db, asked["id"])["state"] == "accepted"


def test_redelivery_does_not_perform_twice(pair):
    env = pair.ready()
    pair.run_device(wait=0.3)
    provider = pair.remote(env)[0]
    before = provider.perceive(env)
    from neuroscifi.nervous import intent
    op = provider.ground(intent.Intention(0, "create", "a.txt", {"path": "a.txt"}), "write", None, "one", before)
    assert provider.perform(op, env, stop=lambda: False).result == "performed"
    pair.stop.set()
    pair.threads[-1].join(10)
    row = pair.db.execute("SELECT id FROM nervous_requests WHERE kind='perform'").fetchone()
    (pair.workspace / "a.txt").write_text("changed by the owner")
    envelope = {"id": row[0], "kind": "perform", "cancel": False, "body": record.request(pair.db, row[0])["body"]}
    assert pair.device.handle(envelope)["result"] == {"refused": "redelivered"}
    assert (pair.workspace / "a.txt").read_text() == "changed by the owner"
    assert device_store.start(pair.device.db, row[0], time.time()) is False
    provider.close()


def test_expired_lease_is_detached_error(pair, monkeypatch):
    env = pair.ready()
    monkeypatch.setattr(protocol, "LEASE_SECONDS", 0.5)
    provider = pair.remote(env)[0]
    provider._env = env
    from neuroscifi.nervous import intent, percept as pc
    blank = pc.Builder("files", env.id, env.device).build(env_class="0" * 16, at=time.time())
    op = provider.ground(intent.Intention(0, "create", "b.txt", {"path": "b.txt"}), "write", None, "b", blank)
    claimed = []

    def claim_and_vanish():                     # a device that claims the request and is never heard from again
        db = store.connect(pair.home_path)
        try:
            for _ in range(500):
                got = record.claim_request(db, pair.device_id, "gone", time.time(), protocol.LEASE_SECONDS)
                if got:
                    claimed.append(got)
                    return
                time.sleep(0.02)
        finally:
            db.close()
    t = threading.Thread(target=claim_and_vanish, daemon=True)
    t.start()
    effect = provider.perform(op, env, stop=lambda: False)
    t.join(5)
    assert (effect.result, effect.error) == ("error", "detached")
    assert record.request(pair.db, claimed[0]["id"])["state"] == "expired"
    assert pair.db.execute("SELECT count(*) FROM nervous_requests WHERE kind='perform'").fetchone() == (1,)
    provider.close()


def test_an_unclaimed_request_is_withdrawn_and_nothing_is_performed(pair, monkeypatch):
    env = pair.ready()
    monkeypatch.setattr(delegate, "PATIENCE", 0.3)
    provider = pair.remote(env)[0]
    with pytest.raises(delegate.Unreachable):
        provider.perceive(env)                                        # nobody pulls: two attempts, both withdrawn
    states = [s for (s,) in pair.db.execute("SELECT state FROM nervous_requests ORDER BY created_at")]
    assert states == ["revoked", "revoked"]                           # an observe is retried, RETRIES in all
    provider.close()


def test_a_device_out_of_reach_is_an_unavailable_route(pair, monkeypatch):
    env = pair.ready()
    ctx = {"db_path": str(pair.home_path), "clock": lambda: time.time() + delegate.OFFLINE_SECONDS + 60}
    found = levels.availability(env, context=ctx)
    assert len(found) == 1 and "out of reach" in found[0][1]
    assert levels.available_providers(env, context=ctx) == []        # the runner falls back or tells the owner
    for provider, _ in found:
        provider.close()


def test_a_device_without_a_home_does_nothing(tmp_path):
    path = tmp_path / "lonely.sqlite"
    store.create(path, time.time()).close()
    calls = []
    device = embody.Embodiment(path, transport=lambda *a, **k: calls.append(a))
    try:
        assert device.once() == "no_home"
        device.run(lambda: False)                                     # returns at once: nothing to embody
        assert calls == [] and device_store.home(device.db) is None
    finally:
        device.close()


def test_release_observation_is_read_only_and_revocable(pair, monkeypatch):
    """Real loopback enrolment, delegation, grant and device checks. Synthetic upstream, simulated sandbox availability."""
    from neuroscifi.nervous import grants
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.webcortex import orchestrator, services, state
    from neuroscifi.webcortex.types import SearchResult

    class Upstream:
        name = "github"
        kinds = {"technical"}
        calls = []

        def search(self, query, limit, **kw):
            self.calls.append(query.text)
            return [SearchResult("https://github.com/acme/work/releases/tag/v2.3.5", "acme/work v2.3.5",
                                 "Latest stable release", "github", kind="release", published_at=time.time()-86400,
                                 metadata={"tag": "v2.3.5", "repo": "acme/work", "latest_stable": True})]

    monkeypatch.setattr(sandbox, "available", lambda: None)
    env = pair.ready(risk="observe")
    pair.run_device(wait=0.25)
    path = pair.workspace / "version"
    path.write_text("2.3.4\n")
    state.set_config(pair.db, {"enabled": True}, time.time())
    svc = services.build(pair.db, pair.home_path, providers=[Upstream()])

    def ask():
        q = "What version of github:acme/work is installed on my laptop, and is it current?"
        task = orchestrator.submit(pair.db, q, time.time(), origin="console")
        assert task["mode"] == "technical"
        done = orchestrator.run(pair.db, task["id"], svc)
        assert done["status"] == "completed", done.get("error")
        return done["result"]["answer"][0]

    try:
        answer = ask()
        assert "2.3.4" in answer["text"] and "2.3.5" in answer["text"] and "differ" in answer["text"], answer
        assert answer["citations"] == [1]
        grants.revoke(pair.db, env.grant_id, time.time(), by="owner_cli")
        refused = ask()
        assert "2.3.4" not in refused["text"] and "2.3.5" in refused["text"] and refused["status"] == "incomplete"
        assert Upstream.calls == ["github:acme/work"]*2
        assert path.read_text() == "2.3.4\n"
        assert pair.db.execute("SELECT risk FROM nervous_requests").fetchall() == [("observe",)]
    finally:
        svc.close()
