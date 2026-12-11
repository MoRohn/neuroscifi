"""Lane S2b on the device side: a home grant and an allow-list row that reach the device's own files (a stale or
hand-edited row: the owner's commands refuse both) still never let the device touch them (store.protected, per
target); and an older device's summary without its injection flags ends the step with a plain refusal, never a
traceback into the task."""
import argparse
import json
import time

import pytest

from neuroscifi.nervous import authority, record
from neuroscifi.nervous import cli as nervous_cli
from neuroscifi.nervous.levels import Operation, Target
from neuroscifi.nervous.mesh import cli as mesh_cli
from neuroscifi.nervous.mesh import labels, protocol
from neuroscifi.nervous.mesh import store as device_store
from neuroscifi.webcortex import nodes, signing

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


# ---- schema 33: the owner names the device at approval ---------------------------------------------------------------

def _approve(pair, fingerprint, label=None):
    return mesh_cli._cmd_approve(pair.db, argparse.Namespace(fingerprint=fingerprint, label=label), time.time())


def _second(pair, label):
    key = signing.SparkKey.load_or_create(pair.root / f"key-{label}")
    device_id = nodes.device_digest(pair.db, key.fingerprint)
    record.add_device(pair.db, device_id, label, signing.ED25519, key.public, key.fingerprint, time.time())
    return key.fingerprint, device_id


def test_the_owner_approves_a_device_under_another_name_and_only_that_name_routes(pair):
    asked = pair.enrol(label="laptop", approve=False)
    _, lines = mesh_cli._cmd_devices(pair.db, argparse.Namespace(), time.time())
    assert len(lines) == 1 and "laptop (the label it suggested)" in lines[0]
    for refused, why in (("report", "common word"), ("ab", "3 to 40"), ("laptop-", "3 to 40")):
        with pytest.raises(Exception, match=why):
            _approve(pair, asked["fingerprint"], refused)
    out, lines = _approve(pair, asked["fingerprint"], "study-laptop")
    assert out["device"]["owner_label"] == "study-laptop" and out["device"]["label"] == "laptop"
    assert labels.enrolled_labels(pair.db) == {"study-laptop": asked["device"]}        # never the suggestion
    assert lines[0].startswith("study-laptop (it asked as laptop): enrolled")
    assert nervous_cli.enrolled_device(pair.db, "study-laptop")["id"] == asked["device"]
    with pytest.raises(Exception, match="no device called laptop"):
        nervous_cli.enrolled_device(pair.db, "laptop")
    assert [d["label"] for d in nervous_cli.devices_in_touch(pair.db, time.time())] == ["study-laptop"]
    # the name is taken (case-folded) for another device; the first one's suggestion names nothing now
    fingerprint, second = _second(pair, "tablet")
    with pytest.raises(Exception, match="called Study-Laptop already"):
        _approve(pair, fingerprint, "Study-Laptop")
    _approve(pair, fingerprint, "laptop")
    assert labels.enrolled_labels(pair.db) == {"study-laptop": asked["device"], "laptop": second}
    _, lines = mesh_cli._cmd_devices(pair.db, argparse.Namespace(), time.time())
    assert lines[1].startswith("laptop (it asked as tablet): enrolled")
    mesh_cli._cmd_revoke_device(pair.db, argparse.Namespace(label="study-laptop"), time.time())
    assert labels.enrolled_labels(pair.db) == {"laptop": second}


def test_an_enrolled_device_without_a_name_of_the_rules_routes_nothing(pair):
    """A device whose name is a common word (the database checks the form only; record.approve_device past the owner's
    command), or one enrolled before schema 33 under a label without the form (the migration names it not): neither
    routes a task."""
    fingerprint, _ = _second(pair, "report")
    record.approve_device(pair.db, fingerprint, time.time())
    _, legacy = _second(pair, "my")
    with record.transaction(pair.db):
        pair.db.execute("UPDATE nervous_devices SET state='revoked', revoked_at=? WHERE id=?", (time.time(), legacy))
        pair.db.execute("INSERT INTO nervous_devices(id, label, role, state, alg, public_key, key_fingerprint, "
                        "created_at, enrolled_at) SELECT ?, 'my', role, 'enrolled', alg, public_key, "
                        "'0000-' || substr(key_fingerprint, 6), created_at, created_at FROM nervous_devices "
                        "WHERE id=?", ("f" * 16, legacy))
    assert {r["owner_label"] for r in record.devices(pair.db)} == {"report", None}
    assert labels.enrolled_labels(pair.db) == {}
