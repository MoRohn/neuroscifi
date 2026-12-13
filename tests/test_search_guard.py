"""The firewall of the search engine's virtual machine (deploy/macos/search/guard.sh, package MS-19) and the control M7
(deploy/macos/search/loopback.py), on real Linux networking: tests/data/macos_search/topology.sh builds, in a user
namespace, the shape of Colima's machine (its uplink to Lima's gateway 192.168.5.2, which translates every connection
to the Mac's own 127.0.0.1; Docker's bridge and a container behind it; the gateway's names) and runs the control
before and after the guard. The guard runs in the Linux machine on a Mac, so this is where it can be tested; what this
cannot show is Lima's own gateway (gvisor, not the kernel's NAT here) and Colima's own DNS: those are AM-6.11 on the
Mac (scripts/acceptance_mac/search_loopback.py).

Linux only (network namespaces), with unprivileged user namespaces allowed (the CI's ubuntu jobs allow them)."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SEARCH = ROOT / "deploy" / "macos" / "search"

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="network namespaces are Linux's")


@pytest.fixture(scope="module")
def run():
    out = Path(tempfile.mkdtemp(prefix="g", dir="/tmp"))
    try:
        done = subprocess.run(["unshare", "-Urnm", "sh", str(ROOT / "tests" / "data" / "macos_search" / "topology.sh"),
                               str(SEARCH / "guard.sh"), str(SEARCH / "loopback.py"), sys.executable, str(out)],
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, f"the stand-in did not run: {done.stderr[-2000:]}"
        found = {"codes": dict(line.rsplit(" ", 1) for line in (out / "codes").read_text().splitlines()),
                 "before": json.loads((out / "before.json").read_text()),
                 "after": json.loads((out / "after.json").read_text()),
                 "rules": (out / "rules.txt").read_text(), "rules6": (out / "rules6.txt").read_text(),
                 "guard": (out / "guard.txt").read_text()}
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return found


def test_without_the_guard_the_container_reaches_the_macs_own_services_and_the_control_fails(run):
    before = run["before"]
    assert run["codes"]["before"] == "1" and before["verdict"] == "fail"
    reached = {(t["address"], t["port"]) for t in before["reached"]}
    assert {("192.168.5.2", port) for port in (8811, 18431, 18432, 18441, 18442)} <= reached
    vias = {t["via"] for t in before["reached"]}
    assert {"gateway", "host.lima.internal", "host.docker.internal"} <= vias


def test_with_the_guard_every_path_is_closed_and_the_internet_still_answers(run):
    after = run["after"]
    assert run["codes"]["after"] == "0" and after["verdict"] == "pass", after["detail"]
    assert after["reached"] == [] and len(after["tries"]) >= 5 * 4
    assert all(t["result"] != "connected" for t in after["tries"])
    assert any(p["result"] == "connected" for p in after["public"])
    assert len(after["listening"]) == 6                     # the five ports and one the system picked: all listened
    assert "guard failed" not in run["codes"]
    assert "containers cannot reach 192.168.5.15/24 or 192.168.5.2" in run["guard"]


def test_the_machines_own_traffic_and_name_lookups_are_untouched(run):
    assert run["codes"]["vm-own"] == "0"                     # the machine still reaches its gateway itself
    rules = run["rules"].splitlines()
    assert rules.count("-A PREROUTING -j NSF-SEARCH") == 1   # applied twice: one jump, the chain made again
    assert "-A NSF-SEARCH -i eth0 -j RETURN" in rules and "-A NSF-SEARCH -i lo -j RETURN" in rules
    for proto in ("udp", "tcp"):
        assert f"-A NSF-SEARCH -d 192.168.5.2/32 -p {proto} -m {proto} --dport 53 -j RETURN" in rules
    drops = [r for r in rules if r.endswith("-j DROP")]
    assert drops == ["-A NSF-SEARCH -d 192.168.5.0/24 -j DROP", "-A NSF-SEARCH -d 192.168.5.2/32 -j DROP"]
    assert rules.index(drops[0]) > max(i for i, r in enumerate(rules) if "--dport 53" in r)


def test_ipv6_from_a_container_is_dropped_whole(run):
    rules6 = run["rules6"].splitlines()
    assert "-A NSF-SEARCH -j DROP" in rules6 and "-A PREROUTING -j NSF-SEARCH" in rules6


def test_the_guard_is_plain_sh_and_fails_closed():
    assert subprocess.run(["sh", "-n", str(SEARCH / "guard.sh")]).returncode == 0
    text = (SEARCH / "guard.sh").read_text()
    assert "RequiredBy=docker.service" in text and "Before=docker.service containerd.service" in text
    assert "set -eu" in text
