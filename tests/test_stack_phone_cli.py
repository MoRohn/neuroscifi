"""`nsf services status|start|stop phone` (NERVOUS N5b, B7): the practice phone beside the on-demand vision model,
named only; never in the default list, `nsf start` or setup; start says whether your machine can host it and
downloads nothing without a yes. Every command goes to the recording fake of tests/test_stack_phone.py: no docker,
no phone."""
from __future__ import annotations

import json

import pytest

from neuroscifi import cli, setup_cli
from neuroscifi.stack import services
from test_stack_phone import ARM, DEVICE_IMAGE, ORGANS_IMAGE, RUN, Fake, _host, _installed

PHONE_BOXES = ("neuroscifi-mobile-device", "neuroscifi-mobile-organs")


@pytest.fixture
def phone(tmp_path, monkeypatch):
    """(fake, set the machine): the Host is the recording fake; preflight reads the machine the test sets."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("NSF_DB", raising=False)
    monkeypatch.delenv("NSF_MOBILE_DATA", raising=False)
    fake = Fake()
    machine = dict(ARM)
    host = _host(tmp_path, fake)                 # built with the real Host before it is replaced
    monkeypatch.setattr(services, "Host", lambda: host)
    real = services.phone_preflight
    monkeypatch.setattr(services, "phone_preflight", lambda host=None, **_: real(host, **machine))
    monkeypatch.setattr(setup_cli, "_tty", lambda: False)
    return fake, machine


def run(capsys, *argv):
    code = cli.main(["services", *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_phone_is_not_in_the_default_status_and_is_shown_when_named(phone, capsys, tmp_path, monkeypatch):
    fake, _ = phone
    code, out, _ = run(capsys, "status", "--json")
    assert "phone" not in [item["service"] for item in json.loads(out)["services"]]
    _installed(tmp_path, monkeypatch)
    fake.images |= {DEVICE_IMAGE, ORGANS_IMAGE}
    code, out, _ = run(capsys, "status", "phone")
    assert code == 0 and out.startswith("  phone   stopped. The practice phone: ")
    assert "your machine" in out and out.rstrip().endswith("Run: nsf services start phone")
    assert fake.steps() == []                                       # status starts nothing


def test_status_says_plainly_when_your_machine_cannot_host_it(phone, capsys):
    fake, machine = phone
    machine["machine"] = "x86_64"
    code, out, _ = run(capsys, "status", "phone", "--json")
    (item,) = json.loads(out)["services"]
    assert item["state"] == "cannot_run" and item["detail"].startswith("your machine cannot host a practice phone")
    assert fake.steps() == []


def test_start_downloads_nothing_without_a_yes(phone, capsys):
    fake, _ = phone
    code, out, _ = run(capsys, "start", "phone")
    assert code == 3 and "which needs your yes" in out and "Run: nsf services start phone --yes" in out
    assert fake.steps() == []


def test_start_asks_at_a_terminal_and_a_no_downloads_nothing(phone, capsys, monkeypatch):
    fake, _ = phone
    asked = []
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: asked.append(prompt) or "n")
    code, _, _ = run(capsys, "start", "phone")
    assert code == 3 and len(asked) == 1 and "Download them from the internet now?" in asked[0]
    assert fake.steps() == []


def test_start_with_yes_fetches_builds_and_starts_in_order_then_stop(phone, capsys):
    fake, _ = phone
    code, out, err = run(capsys, "start", "phone", "--yes")
    assert code == 0 and "the practice phone is running" in out
    assert fake.steps() == [("fetch",), ("build",), ("device-start",), ("organs-start",),
                            ("connect", services.PHONE_SERIAL), ("portal", services.PHONE_SERIAL)]
    code, out, _ = run(capsys, "stop", "phone")
    assert code == 0 and "the practice phone is stopped" in out
    assert fake.steps()[-2:] == [("organs-stop",), ("device-stop",)]
    assert all(call[:2] == ["bash", str(RUN)] or call[0] == "docker" for call in fake.calls)


@pytest.mark.parametrize("action", ["restart", "wait", "fetch", "verify", "probe"])
def test_the_phone_takes_status_start_and_stop_only(phone, capsys, action):
    fake, _ = phone
    code, _, err = run(capsys, action, "phone")
    assert code == 2 and "unknown service phone" in err
    assert fake.steps() == []


def test_nsf_start_and_setup_never_name_the_phone():
    from neuroscifi import start_cli
    assert "phone" not in services.NAMES
    for module in (start_cli, setup_cli):
        source = open(module.__file__, encoding="utf-8").read()
        assert "phone_ensure" not in source and "ON_DEMAND_DEVICES" not in source
