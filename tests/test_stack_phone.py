"""The practice phone as an on-demand service (neuroscifi.stack.services, deploy/mobile): never started by default,
nothing downloaded without consent, plain sentences when this machine cannot host it, and the deploy script's rules
(loopback only, pinned and checked downloads, the egress block before boot, capabilities dropped).

No test here starts docker or a phone: the Host runs a recording fake, and run.sh is only run on a path that refuses
before any docker command."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from neuroscifi.stack import services

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "deploy" / "mobile" / "run.sh"
ENV = ROOT / "deploy" / "mobile" / "mobile.env"
GIB = 1024 ** 3
DEVICE_IMAGE = re.search(r"^NSF_MOBILE_DEVICE_IMAGE=(\S+)$", ENV.read_text(), re.M)[1]
ORGANS_IMAGE = "neuroscifi-mobile-organs:0.1.0"


class Fake:
    """docker info / inspect / image inspect, and `bash deploy/mobile/run.sh STEP` (failing for `fail` steps)."""

    def __init__(self, *, running=(), images=(), fail=(), docker_ok=True):
        self.running, self.images, self.fail, self.docker_ok = set(running), set(images), set(fail), docker_ok
        self.calls = []

    def __call__(self, argv, timeout):
        self.calls.append(argv)
        if argv[:2] == ["docker", "info"]:
            info = {"ServerVersion": "29.9.1"} if self.docker_ok else {"ServerErrors": ["Cannot connect"]}
            return subprocess.CompletedProcess(argv, 0 if self.docker_ok else 1, json.dumps(info), "")
        if argv[:2] == ["docker", "inspect"]:
            found = [{"Name": "/" + n, "State": {"Status": "running"}} for n in argv[4:] if n in self.running]
            return subprocess.CompletedProcess(argv, 0, json.dumps(found), "")
        if argv[:3] == ["docker", "image", "inspect"]:
            return subprocess.CompletedProcess(argv, 0 if argv[-1] in self.images else 1, "", "")
        if argv[:2] == ["bash", str(RUN)]:
            return subprocess.CompletedProcess(argv, 1 if argv[2] in self.fail else 0, "", f"{argv[2]} said no")
        raise AssertionError(f"unexpected command {argv}")

    def steps(self):
        return [tuple(a[2:]) for a in self.calls if a[:2] == ["bash", str(RUN)]]


def _host(tmp_path, fake, *, free=40 * GIB, disk=500 * GIB):
    return services.Host(runner=fake, which=lambda n: f"/usr/bin/{n}", home=tmp_path, repo=ROOT,
                         memory=lambda: {"total_bytes": 128 * GIB, "available_bytes": free},
                         disk=lambda path: disk)


def _installed(tmp_path, monkeypatch):
    monkeypatch.delenv("NSF_MOBILE_DATA", raising=False)
    data = tmp_path / ".local" / "share" / "neuroscifi" / "mobile"
    for part in ("cf/product/super.img", "cf/host/bin/launch_cvd", "apks/com.mobilerun.portal-0.8.2.apk"):
        (data / part).parent.mkdir(parents=True, exist_ok=True)
        (data / part).write_bytes(b"x")
    return data


ARM = {"machine": "aarch64", "access": lambda path: True}


def test_the_phone_is_never_one_of_the_default_services():
    assert services.NAMES == ("search", "model", "memory", "voice")
    assert "phone" not in services.STACK and set(services.ON_DEMAND_DEVICES) == {"phone"}
    assert "your machine" in services.ON_DEMAND_DEVICES["phone"].gives


def test_preflight_says_plainly_when_this_machine_cannot_host_a_phone(tmp_path, monkeypatch):
    monkeypatch.delenv("NSF_MOBILE_DATA", raising=False)
    host = _host(tmp_path, Fake())
    out = services.phone_preflight(host, machine="x86_64", access=lambda p: True)
    assert out["code"] == "wrong_machine" and out["detail"] == (
        "your machine cannot host a practice phone: its system images are made for 64-bit ARM computers, and this "
        "one is x86_64")
    out = services.phone_preflight(host, machine="aarch64", access=lambda p: p != "/dev/kvm")
    assert out["code"] == "no_kvm" and "hardware virtualisation (KVM)" in out["detail"]
    out = services.phone_preflight(host, machine="aarch64", access=lambda p: p != "/dev/vhost-vsock")
    assert out["code"] == "no_kvm" and "/dev/vhost-vsock" in out["detail"]
    out = services.phone_preflight(_host(tmp_path, Fake(), free=12 * GIB), **ARM)
    assert out["code"] == "low_memory" and out["detail"] == (
        "your machine cannot host a practice phone right now: it has 12.9 GB of memory free, and the practice phone "
        "needs 22.5 GB free to start")
    out = services.phone_preflight(_host(tmp_path, Fake(), disk=10 * GIB), **ARM)
    assert out["code"] == "low_disk" and out["detail"].startswith("your machine cannot host a practice phone right now")
    out = services.phone_preflight(_host(tmp_path, Fake(docker_ok=False)), **ARM)
    assert out["code"] == "docker_down" and out["fix"] == "sudo systemctl start docker"
    out = services.phone_preflight(_host(tmp_path, Fake()), **ARM)
    assert out["ok"] and [c["check"] for c in out["checks"]] == [
        "machine", "/dev/kvm", "/dev/vhost-vsock", "/dev/vhost-net", "/dev/net/tun", "docker", "memory", "disk"]


def test_nothing_is_downloaded_without_consent(tmp_path, monkeypatch):
    monkeypatch.delenv("NSF_MOBILE_DATA", raising=False)
    fake = Fake()
    out = services.phone_ensure(_host(tmp_path, fake), **ARM)
    assert out["status"] == "needs consent" and fake.steps() == []
    assert out["lacking"] == ["the virtual phone's system images and host tools", "the phone's container image",
                              "the organs image (adb and Appium)", "the Mobilerun Portal app"]
    assert out["detail"].startswith("the practice phone needs downloads of about 5.2 GB first")


def test_with_consent_it_fetches_builds_and_starts_in_order(tmp_path, monkeypatch):
    monkeypatch.delenv("NSF_MOBILE_DATA", raising=False)
    fake = Fake()
    said = []
    out = services.phone_ensure(_host(tmp_path, fake), consent=True, progress=said.append, **ARM)
    assert out["status"] == "done" and "127.0.0.1:6520" in out["detail"]
    assert fake.steps() == [("fetch",), ("build",), ("device-start",), ("organs-start",),
                            ("connect", "127.0.0.1:6520"), ("portal", "127.0.0.1:6520")]
    assert [s["stage"] for s in said] == ["fetch", "build", "device-start", "organs-start", "connect", "portal"]


def test_installed_it_starts_without_downloading(tmp_path, monkeypatch):
    _installed(tmp_path, monkeypatch)
    fake = Fake(images={DEVICE_IMAGE, ORGANS_IMAGE})
    assert services.phone_status(_host(tmp_path, fake))["state"] == "stopped"
    out = services.phone_ensure(_host(tmp_path, fake), **ARM)
    assert out["status"] == "done" and ("fetch",) not in fake.steps() and ("build",) not in fake.steps()


def test_a_failed_start_stops_what_started(tmp_path, monkeypatch):
    _installed(tmp_path, monkeypatch)
    fake = Fake(images={DEVICE_IMAGE, ORGANS_IMAGE}, fail={"connect"})
    out = services.phone_ensure(_host(tmp_path, fake), **ARM)
    assert out["status"] == "needs attention" and "connect said no" in out["detail"]
    assert fake.steps()[-2:] == [("organs-stop",), ("device-stop",)]


def test_status_and_stop(tmp_path, monkeypatch):
    _installed(tmp_path, monkeypatch)
    both = Fake(running=services.ON_DEMAND_DEVICES["phone"].containers, images={DEVICE_IMAGE, ORGANS_IMAGE})
    assert services.phone_status(_host(tmp_path, both))["state"] == "ready"
    assert services.phone_ensure(_host(tmp_path, both), **ARM)["status"] == "already done"
    half = Fake(running={"neuroscifi-mobile-device"}, images={DEVICE_IMAGE, ORGANS_IMAGE})
    assert services.phone_status(_host(tmp_path, half))["state"] == "starting"
    assert services.phone_stop(_host(tmp_path, half))["status"] == "done"
    assert half.steps() == [("organs-stop",), ("device-stop",)]


# ---- deploy/mobile, line by line ----------------------------------------------------------------------------------

def _code(path):
    return [line for line in path.read_text().splitlines() if not line.lstrip().startswith("#")]


def test_run_sh_binds_loopback_and_connects_loopback_serials_only():
    text = "\n".join(_code(RUN))
    assert "LOOPBACK_SERIAL='^(127\\.0\\.0\\.1|localhost):[0-9]{1,5}$'" in text
    assert text.count('[[ "$serial" =~ $LOOPBACK_SERIAL ]]') == 2                  # connect and portal
    assert '[[ "$NSF_MOBILE_BIND" == "127.0.0.1" ]]' in text
    for published in re.findall(r"\s-p \"([^\"]*:[^\"]*)\"", text):
        assert published.startswith("127.0.0.1:"), published
    assert not re.search(r"\badb\b[^\n]*\s-a\b", text)
    assert "export ADB_MDNS=0 ADB_USB=0 ADB_MDNS_AUTO_CONNECT=0" in text
    assert "-e ADB_MDNS=0 -e ADB_USB=0 -e ADB_MDNS_AUTO_CONNECT=0" in text


def test_run_sh_refuses_a_far_serial_before_any_docker_command(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text("#!/bin/sh\necho called >> \"$0.log\"\nexit 0\n")
    (bin_dir / "docker").chmod(0o755)
    env = {"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin", "NSF_MOBILE_DATA": str(tmp_path / "data")}
    for serial in ("192.168.1.20:5555", "127.0.0.1:6520;reboot", "emulator-5554"):
        done = subprocess.run(["bash", str(RUN), "connect", serial], env=env, capture_output=True, text=True,
                              timeout=30, cwd=tmp_path)
        assert done.returncode == 1 and "enrolling a real phone is not built" in done.stderr, done.stderr
    assert not (bin_dir / "docker.log").exists()
    override = tmp_path / ".config" / "neuroscifi" / "mobile"
    override.mkdir(parents=True)
    (override / "mobile.env").write_text("NSF_MOBILE_BIND=0.0.0.0\n")
    done = subprocess.run(["bash", str(RUN), "status"], env=env, capture_output=True, text=True, timeout=30,
                          cwd=tmp_path)
    assert done.returncode == 1 and "NSF_MOBILE_BIND must be 127.0.0.1" in done.stderr
    assert not (bin_dir / "docker.log").exists()


def test_run_sh_applies_the_egress_block_before_boot_and_checks_it():
    text = "\n".join(_code(RUN))
    start = text[text.index("cmd_device_start() {"):text.index("cmd_device_clean() {")]
    assert start.index("nft -f -") < start.index("nft list table inet nsf_egress") < start.index("cvd create")
    assert 'oifname "eth0" counter drop' in start and "ct state new counter drop" in start
    assert '{ cmd_device_stop; die "could not install the egress block"; }' in start
    assert "--report_anonymous_usage_stats=n" in start and "CUTTLEFISH_METRICS_TRANSMITTER_PATH=/nonexistent" in start
    assert "metadata.google.internal:127.0.0.1" in start


def test_run_sh_pins_and_checks_every_download():
    text = "\n".join(_code(RUN))
    fetch = text[text.index("fetch_one() {"):text.index("cmd_fetch() {")]
    assert fetch.index('sha256sum -c --quiet - || { rm -f "$f.part"') < fetch.index('mv "$f.part" "$f"')
    portal = text[text.index("cmd_portal() {"):text.index("cmd_status() {")]
    assert portal.index('$apk.part" | sha256sum -c') < portal.index('mv "$apk.part" "$apk"')
    assert "--proto '=https'" in fetch and "--proto '=https'" in portal
    assert "install -r /tmp/portal.apk >/dev/null" in portal
    assert not re.search(r"install\b[^\n#]*\s-g\b", portal)               # no runtime permission grants
    assert '[[ "$NSF_MOBILE_DEVICE_IMAGE" == *@sha256:* ]]' in text
    assert '[[ "$NSF_MOBILE_NODE_BASE" == *@sha256:* ]]' in text
    env = ENV.read_text()
    for name in ("NSF_MOBILE_CF_HOST_SHA256", "NSF_MOBILE_CF_IMG_SHA256", "NSF_MOBILE_PORTAL_SHA256"):
        assert re.search(rf"^{name}=[0-9a-f]{{64}}$", env, re.M), name
    for name in ("NSF_MOBILE_DEVICE_IMAGE", "NSF_MOBILE_NODE_BASE"):
        assert re.search(rf"^{name}=\S+@sha256:[0-9a-f]{{64}}$", env, re.M), name
    assert re.search(r"^NSF_MOBILE_APPIUM_VERSION=\d+\.\d+\.\d+$", env, re.M)
    assert re.search(r"^NSF_MOBILE_UIA2_VERSION=\d+\.\d+\.\d+$", env, re.M)
    assert re.search(r"^NSF_MOBILE_BIND=127\.0\.0\.1$", env, re.M)


def test_the_organs_drop_every_capability_and_keep_telemetry_off():
    text = "\n".join(_code(RUN))
    organs = text[text.index("cmd_organs_start() {"):text.index("cmd_organs_stop() {")]
    assert "--cap-drop ALL --security-opt no-new-privileges" in organs and "--cap-add" not in organs
    clean = text[text.index("cmd_device_clean() {"):text.index("cmd_device_stop() {")]
    assert "--network none" in clean and "--cap-drop ALL" in clean
    docker = (ROOT / "deploy" / "mobile" / "Dockerfile.organs").read_text()
    assert "APPIUM_SKIP_CHROMEDRIVER_INSTALL=1" in docker and "npm_config_update_notifier=false" in docker
    assert "ADB_MDNS=0 ADB_USB=0 ADB_MDNS_AUTO_CONNECT=0" in docker
    assert '--address \\"$NSF_MOBILE_BIND\\"' in docker and "adb start-server" in docker and " -a " not in docker
    assert os.access(RUN, os.X_OK)
