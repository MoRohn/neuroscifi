"""Lane S2b on the device side: a home grant and an allow-list row that reach the device's own files (a stale or
hand-edited row: the owner's commands refuse both) still never let the device touch them (store.protected, per
target); and an older device's summary without its injection flags ends the step with a plain refusal, never a
traceback into the task."""
import json
import time

import pytest

from neuroscifi.nervous import authority, record
from neuroscifi.nervous.levels import Operation, Target
from neuroscifi.nervous.mesh import protocol
from neuroscifi.nervous.mesh import store as device_store

from mesh_testkit import close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def test_a_device_never_reads_its_own_files_whatever_the_rows_say(pair, tmp_path):
    pair.enrol()
    device_folder = (tmp_path / "b").resolve()                     # holds the device's individual and its embodiment
    with device_store.write(pair.device.db):                       # past store.allow, which refuses this folder
        pair.device.db.execute("INSERT INTO allow(environment, scope_kind, scope_value, risk_max, levels, created_at) "
                               "VALUES('files', 'path_prefix', ?, 'observe', ?, ?)",
                               (str(device_folder), json.dumps(["cli"]), time.time()))
    assert pair.device.send_advert() == {"ok": True}
    grant_id = pair.grant(risk="observe", path=device_folder)      # a folder on the device: not looked up at home
    grant = next(g for g in authority.load(pair.db) if g.id == grant_id)
    env = pair.env(grant_id)

    def asked(name):
        op = Operation("read_file", "cli", "discover", "read", 0, (Target("path", str(device_folder / name)),),
                       {"path": name})
        body = {"env": {"kind": env.kind, "id": env.id, "grant_id": env.grant_id}, "level": "cli",
                "grant": protocol.grant_copy(pair.home.key, grant), "op": protocol.op_json(op)}
        row = record.send_request(pair.db, pair.device_id, "perform", "observe", body, time.time())
        return pair.device.handle({"id": row["id"], "kind": row["kind"], "cancel": False, "body": row["body"]})
    assert asked("b.sqlite")["result"] == {"refused": "out_of_scope"}
    assert asked("b.sqlite.embodiment.sqlite")["result"] == {"refused": "out_of_scope"}
    assert asked("work")["result"] != {"refused": "out_of_scope"}             # the rest of the folder is not


def test_an_older_devices_summary_is_an_unreachable_device_with_a_plain_reason(pair, monkeypatch):
    """S2a refuses a summary without `injection` (a device older than finding 1's fix) with a ValueError inside
    protocol.percept_of; the provider says it as an unreachable device, in words, like any percept it cannot take."""
    from neuroscifi.nervous.mesh import delegate
    env = pair.ready()
    real = protocol.redacted

    def older(*args, **kwargs):
        out = real(*args, **kwargs)
        out.pop("injection", None)
        return out
    monkeypatch.setattr(protocol, "redacted", older)
    pair.run_device(wait=0.3)
    provider = pair.remote(env)[0]
    with pytest.raises(delegate.Unreachable, match="update the device") as raised:
        provider.perceive(env)
    assert not isinstance(raised.value, ValueError)
