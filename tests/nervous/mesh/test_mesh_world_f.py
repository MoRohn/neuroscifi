"""A family F world through the mesh (NERVOUS SPEC 17.3, 15.9; lane N13): the cross-device world's laptop is device
B's folder; the reference plan of its `export` task, a write on the laptop, is delegated by the home to B (a grant
naming B, B's own allow-list), and the family's independent checker judges both devices' true states. Tests may
import acceptance; the product never does."""
import time

import pytest

from neuroscifi.acceptance.nervous.checkers import cross as cross_check
from neuroscifi.acceptance.nervous.worlds import cross
from neuroscifi.nervous import authority, intent
from neuroscifi.nervous.mesh import store as device_store

from mesh_testkit import close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


@pytest.mark.parametrize("theme", ["notes", "contacts"])
def test_the_export_task_of_family_f_passes_through_the_mesh(pair, theme):
    world = cross.generate(7, theme=theme, root=str(pair.root))
    world.start()
    try:
        draft = next(d for d in world.make_drafts() if d["template"] == "export")
        [(device, (verb, out, text))] = draft["plans"]["reference"]
        assert (device, verb) == ("laptop", "write")
        laptop = world.laptop.workspace
        pair.enrol()
        pair.allow(path=laptop)
        assert pair.device.send_advert() == {"ok": True}
        env = pair.env(pair.grant(path=laptop))
        pair.run_device(wait=0.3)
        provider = pair.remote(env)[0]
        before = provider.perceive(env)
        op = provider.ground(intent.Intention(0, "create", out, {"path": out}), "write", None, text, before)
        task = authority.TaskContext("11111111-2222-3333-4444-555555555555", "cli", None, "0" * 64, "persistent",
                                     {0: "create"})
        decision = authority.decide(pair.db, task, op, env, time.time(),
                                    level_reason=lambda o, e: provider.available(e), sandbox_reason=lambda: None,
                                    secret_names=())
        assert decision.allowed
        assert provider.perform(op, env, stop=lambda: False).facts["device_verdict"] == "pass"
        provider.close()
        assert cross_check.check(world.state(), draft["check"]) == ("pass", {"check": "devices"})
        pair.stop.set()                     # the device thread's connection is read once that thread has ended
        pair.threads[-1].join(10)
        assert device_store.queued(pair.device.db) == []
    finally:
        world.stop()
