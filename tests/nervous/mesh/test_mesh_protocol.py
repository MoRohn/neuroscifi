"""The mesh's transport and records (NERVOUS SPEC 15.2-15.4, 4.8; lane N13): the listener binds loopback and refuses
any other address without the owner's explicit setting, the client reaches loopback only, an advert names no path,
an invite line is exact, a restored copy holds no delegated request and no nonce (the devices are carried), and the
owner's sentences speak plainly."""
import json
import os
import time

import pytest

from neuroscifi import cli
from neuroscifi.instance import checkpoints, store
from neuroscifi.nervous import environments, record
from neuroscifi.nervous.mesh import home, protocol

from mesh_testkit import close_pair, make_pair


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def test_advert_contains_no_paths(pair):
    pair.enrol()
    pair.allow()
    advert = pair.device.advert()
    text = json.dumps(advert)
    assert "/" not in text and str(pair.workspace.name) not in text
    assert set(advert) == {"capabilities", "levels", "providers", "os", "arch", "at"}
    status, answer = pair.device.call("/mesh/advert", {"advert": {**advert, "providers": {"files": ["/etc/x"]}}})
    assert (status, answer) == (422, {"refused": "crossing"})
    status, answer = pair.device.call("/mesh/advert", {"advert": {**advert, "levels": {"files": ["telepathy"]}}})
    assert (status, answer) == (400, {"refused": "malformed"})
    assert record.device(pair.db, pair.device_id)["advert"] is None


def test_the_listener_binds_loopback_and_refuses_another_address(pair):
    assert pair.server.server_address[0] == "127.0.0.1" and pair.url.startswith("http://127.0.0.1:")
    for host in ("0.0.0.0", "192.168.1.20", "::"):
        with pytest.raises(ValueError, match="this machine only"):
            home.server(pair.home, host, 0)
    home.check_bind("127.0.0.1", pair.home_path)
    home.check_bind("::1", pair.home_path)
    # only the owner's exact setting, in a file of the owner's, lets one other address through
    folder = environments.nervous_dir(pair.home_path)
    folder.mkdir(exist_ok=True)
    (folder / home.ADDRESS_FILE).write_text("192.168.1.20\n")
    os.chmod(folder / home.ADDRESS_FILE, 0o600)
    home.check_bind("192.168.1.20", pair.home_path)
    with pytest.raises(ValueError):
        home.check_bind("0.0.0.0", pair.home_path)
    os.chmod(folder / home.ADDRESS_FILE, 0o666)
    with pytest.raises(ValueError):
        home.check_bind("192.168.1.20", pair.home_path)               # a file others may write is no setting


def test_the_client_reaches_loopback_only():
    for url in ("http://192.168.1.20:80", "https://127.0.0.1:1", "http://example.org:80", "http://127.0.0.2:1"):
        with pytest.raises(ValueError):
            protocol.post(url, "/mesh/next", b"{}", {})


def test_an_invite_line_is_exact():
    line = protocol.invite_line("http://127.0.0.1:4242", "ABCD-" * 7 + "ABCD", "c" * 24, 1800000600)
    assert protocol.parse_invite(line) == {"url": "http://127.0.0.1:4242", "challenge": "c" * 24,
                                           "home_fingerprint": "ABCD-" * 7 + "ABCD", "expires": 1800000600}
    for bad in (line.replace("127.0.0.1", "10.0.0.1"), line + "/x", line.replace("ABCD", "abcd"), "", None,
                line.replace("4242", "99999")):
        assert protocol.parse_invite(bad) is None
    with pytest.raises(ValueError):
        protocol.invite_line("http://10.0.0.1:1", "ABCD-" * 7 + "ABCD", "c" * 24, 1)


def test_restore_empties_requests(pair):
    pair.ready()
    record.send_request(pair.db, pair.device_id, "perceive", "observe", {"env": {}}, time.time())
    row = checkpoints.create(pair.db, pair.home_path, checkpoints.default_dir(pair.home_path), time.time())
    record.revoke_device(pair.db, pair.device_id, time.time())             # after the archive: must stay revoked
    copy_path = pair.root / "copy.sqlite"
    out = checkpoints.restore(pair.db, row["id"], copy_path, time.time())
    copy = store.connect(copy_path)
    try:
        assert copy.execute("SELECT count(*) FROM nervous_requests").fetchone() == (0,)
        assert copy.execute("SELECT count(*) FROM nervous_nonces").fetchone() == (0,)
        assert [r["state"] for r in record.devices(copy)] == ["revoked"]
    finally:
        copy.close()
    assert out


def test_the_owner_sentences_are_plain(pair, capsys):
    assert cli.main(["nervous", "devices", "--db", str(pair.home_path)]) == 0
    said = capsys.readouterr().out
    assert said.strip() == ("No device embodies your Neuro agent: your machine is the only place where your Neuro "
                            "agent acts.")
    asked = pair.enrol(approve=False)
    assert cli.main(["nervous", "approve", "ABCD", "--db", str(pair.home_path)]) == 2
    assert cli.main(["nervous", "approve", asked["fingerprint"].lower(), "--db", str(pair.home_path)]) == 0
    said = capsys.readouterr().out
    assert "laptop: enrolled" in said and "Approved. Your Neuro agent may now act on that device" in said
    assert cli.main(["nervous", "mesh", "status", "--db", str(pair.home_path)]) == 0
    assert "Devices: 1 enrolled, 0 waiting for your approval, 0 revoked." in capsys.readouterr().out
    assert cli.main(["nervous", "revoke-device", "laptop", "--db", str(pair.home_path)]) == 0
    assert "every message signed by that device's key is refused" in capsys.readouterr().out
    assert cli.main(["nervous", "mesh", "invite", "--url", pair.url, "--db", str(pair.home_path)]) == 0
    line = capsys.readouterr().out.splitlines()[0]
    assert protocol.parse_invite(line)["home_fingerprint"] == pair.home.key.fingerprint
    assert cli.main(["nervous", "mesh", "invite", "--url", "http://10.0.0.1:80", "--db",
                     str(pair.home_path)]) == 2
