"""What crosses devices and what never does (NERVOUS SPEC 15.6; lane N13), proved on the bytes: every body exchanged
in a full two-instance run (enrolment, advert, skill sync, perceive, a write, a read of a private file, a verify)
holds no text block, no capture, no secret value, no file content beyond digests and the redacted summary, no part
of the home's database, and no path outside the grant; and the screen refuses a body that would."""
import json
import os
import time

import pytest

from neuroscifi.nervous import intent, record
from neuroscifi.nervous.mesh import protocol

from mesh_testkit import SECRET, active_skill, close_pair, make_pair

PRIVATE = "PRIVATE-LETTER-only-on-the-device-7f3a"


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def _plant_secret(pair):
    path = record.secrets_path(pair.db)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump({"token": SECRET}, handle)


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def test_bodies_hold_no_capture_text_or_secret(pair):
    _plant_secret(pair)
    (pair.workspace / "letter.txt").write_text(PRIVATE + "\n" + "more private words " * 20)
    env = pair.ready()
    active_skill(pair.db, 1, "1" * 16)
    assert pair.device.sync()["stored"] == 1
    pair.run_device(wait=0.3)
    provider = pair.remote(env, secret_values={"token": SECRET})[0]
    before = provider.perceive(env)
    op = provider.ground(intent.Intention(0, "create", "out.txt", {"path": "out.txt"}), "write", None, "hello",
                         before)
    assert provider.perform(op, env, stop=lambda: False).result == "performed"
    letter = next(e.h for e in before.entities if e.name == "letter.txt")
    read = provider.ground(intent.Intention(0, "discover", "letter.txt", {}), "read", letter, None, before)
    assert read.kind == "read_file"
    assert provider.perform(read, env, stop=lambda: False).result == "performed"
    after = provider.perceive(env)                       # the device's percept now holds the letter as text blocks
    assert after.text == () and "letter.txt" in after.facts["files"]
    provider.close()
    pair.stop.set()
    pair.threads[-1].join(10)
    home_db = (pair.home_path.read_bytes())[:100]
    paths = {p for p, _, _ in pair.wire.bodies}
    assert {"/mesh/enrol", "/mesh/advert", "/mesh/sync", "/mesh/next", "/mesh/result"} <= paths
    assert len(pair.wire.bodies) > 10
    for path, sent, answer in pair.wire.bodies:
        for raw in (sent, answer):
            text = raw.decode("utf-8")
            assert PRIVATE not in text and "more private words" not in text, path
            assert SECRET not in text and "SQLite format 3" not in text and home_db not in raw, path
            assert "nc_" not in text, path                                   # no capture id
            body = json.loads(text)
            assert not set(_keys(body)) & protocol.FORBIDDEN_KEYS, path
            assert str(pair.home_path.parent) not in text, path               # nothing of the home's folder
            for value in _strings(body):
                assert not value.startswith("/") or value.startswith(str(pair.workspace)), (path, value)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


@pytest.mark.parametrize("body", [
    {"text": ["a screen's words"]}, {"nested": [{"capture": None}]}, {"facts": {"stdout": "x"}},
    {"value": "nc_" + "a" * 32}, {"value": "SQLite format 3\x00"}, {"value": "the " + SECRET + " here"},
    {"undo": {"undo_capture": "x"}}, {"image": "iVBORw0KGgo"},
])
def test_the_screen_refuses_what_never_crosses(body):
    with pytest.raises(protocol.Refused) as refused:
        protocol.screen(body, secrets=(SECRET,))
    assert refused.value.reason == "crossing"


def test_a_redacted_percept_keeps_digests_and_drops_text(tmp_path):
    from neuroscifi.nervous import percept as pc
    b = pc.Builder("terminal", "terminal:ng_x", "0123456789abcdef")
    b.entity("stdout", "stdout", "stdout", "secretive output")
    b.block("stdout#0", "secretive output in full")
    b.fact("cwd", str(tmp_path))
    b.fact("exit_status", 0)
    p = b.build(env_class="0" * 16, at=time.time())
    out = protocol.redacted(p)
    assert "text" not in out and "cwd" not in out["facts"] and out["observed"] == p.digest
    assert str(tmp_path) not in json.dumps(out)
    rebuilt = protocol.percept_of(out, "0123456789abcdef", time.time())
    assert rebuilt.text == () and rebuilt.facts == {"exit_status": 0}
