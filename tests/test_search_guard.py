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
    assert {t["port"] for t in after["tries"]} >= {80, *range(18431, 18433)}        # and the gateway's HTTP API port
    assert {t["address"] for t in after["tries"]} >= {"192.168.5.1", "192.168.5.3", "192.168.5.254"}
    dns = {(d["address"], d["port"]) for d in after["dns"]}
    assert ("192.168.5.2", 53) in dns                       # recorded, never part of the verdict
    assert "guard failed" not in run["codes"]
    assert "containers cannot reach 192.168.5.15/24 or 192.168.5.2" in run["guard"]


def test_the_machines_own_traffic_and_name_lookups_are_untouched(run):
    assert run["codes"]["vm-own"] == "0"                     # the machine still reaches its gateway itself
    rules = run["rules"].splitlines()
    # applied twice: built in NSF-SEARCH-A, then in NSF-SEARCH-B, the jump moved to it and the old chain removed
    assert [r for r in rules if r.startswith("-A PREROUTING")] == ["-A PREROUTING -j NSF-SEARCH-B"]
    assert "-N NSF-SEARCH-A" not in rules and not any(r.startswith("-A NSF-SEARCH-A ") for r in rules)
    assert "-A NSF-SEARCH-B -i eth0 -j RETURN" in rules and "-A NSF-SEARCH-B -i lo -j RETURN" in rules
    for proto in ("udp", "tcp"):
        assert f"-A NSF-SEARCH-B -d 192.168.5.2/32 -p {proto} -m {proto} --dport 53 -j RETURN" in rules
    drops = [r for r in rules if r.endswith("-j DROP")]
    assert drops == ["-A NSF-SEARCH-B -d 192.168.5.0/24 -j DROP", "-A NSF-SEARCH-B -d 192.168.5.2/32 -j DROP"]
    assert rules.index(drops[0]) > max(i for i, r in enumerate(rules) if "--dport 53" in r)


def test_ipv6_from_a_container_is_dropped_whole(run):
    rules6 = run["rules6"].splitlines()
    assert "-A NSF-SEARCH-B -j DROP" in rules6 and "-A PREROUTING -j NSF-SEARCH-B" in rules6


def test_the_guard_is_plain_sh_and_fails_closed():
    assert subprocess.run(["sh", "-n", str(SEARCH / "guard.sh")]).returncode == 0
    text = (SEARCH / "guard.sh").read_text()
    assert "RequiredBy=docker.service" in text and "Before=docker.service containerd.service" in text
    assert "set -eu" in text


FAKE_IPTABLES = r'''
import json, os, sys
state_file = os.environ["FAKE_IPT_STATE"] + "." + os.path.basename(sys.argv[0])      # iptables, ip6tables apart
try:
    st = json.load(open(state_file))
except FileNotFoundError:
    st = {"chains": {"PREROUTING": []}, "violations": [], "commands": []}
args = sys.argv[1:]
assert args[:2] == ["-t", "mangle"], args
op, chain, rest = args[2], args[3] if len(args) > 3 else None, args[4:]
st["commands"].append(" ".join(args[2:]))
if op in ("-N", "-F", "-X", "-A", "-I", "-D") and not os.path.exists(os.environ["FAKE_IPT_STATE"] + ".locked"):
    st["violations"].append(f"`{' '.join(args[2:])}` without the lock")
chains, code, out = st["chains"], 0, ""
if op == "-N":
    if chain in chains:
        code = 1
    else:
        chains[chain] = []
elif op == "-F":
    chains[chain] = []
elif op == "-X":
    del chains[chain]
elif op == "-A":
    chains[chain].append(" ".join(rest))
elif op == "-I":
    chains[chain].insert(int(rest[0]) - 1, " ".join(rest[1:]))
elif op == "-D":
    rule = " ".join(rest)
    if rule in chains[chain]:
        chains[chain].remove(rule)
    else:
        code = 1
elif op == "-C":
    code = 0 if " ".join(rest) in chains[chain] else 1
elif op == "-S":
    out = "".join(f"-A {chain} {r}\n" for r in chains.get(chain, []))
# the invariant: once PREROUTING jumps anywhere, every chain it jumps to holds its DROP
jumps = [r.split()[1] for r in chains["PREROUTING"] if r.startswith("-j ")]
for target in jumps:
    if not any(r.endswith("-j DROP") for r in chains.get(target, [])):
        st["violations"].append(f"after `{' '.join(args[2:])}`: PREROUTING jumps to {target}, which drops nothing")
if st["commands"] and not jumps and any(c.startswith("-I PREROUTING") for c in st["commands"][:-1]):
    st["violations"].append(f"after `{' '.join(args[2:])}`: PREROUTING jumps nowhere")
json.dump(st, open(state_file, "w"))
sys.stdout.write(out)
sys.exit(code)
'''

FAKE_IP = '''#!/bin/sh
case "$*" in
    "-4 route show default") echo "default via 192.168.5.2 dev eth0 proto dhcp src 192.168.5.15 metric 100" ;;
    "-o link show") printf '1: lo: <LOOPBACK,UP>\n2: eth0: <BROADCAST,UP>\n3: docker0: <BROADCAST,UP>\n' ;;
    "-4 -o addr show dev eth0") echo "2: eth0    inet 192.168.5.15/24 brd 192.168.5.255 scope global eth0" ;;
    *) ;;
esac
'''


@pytest.mark.skipif(sys.platform == "win32", reason="sh")
def test_applying_again_never_leaves_a_moment_without_the_rules(tmp_path):
    """L3: the rules are built whole in the other chain and the jump moved to it before the old chain goes (a stand-in
    iptables checks, after every command, that whatever PREROUTING jumps to still drops the gateway)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("iptables", "ip6tables"):
        (bin_dir / name).write_text(f"#!{sys.executable}\n{FAKE_IPTABLES}")
        (bin_dir / name).chmod(0o755)
    (bin_dir / "ip").write_text(FAKE_IP)
    (bin_dir / "ip").chmod(0o755)
    state = tmp_path / "ipt.json"
    lock = tmp_path / "guard.lock"
    # flock stand-in (macOS has none): it must be asked to lock fd 9, open on the lock file, before any rule changes
    (bin_dir / "flock").write_text(f'#!/bin/sh\n[ "$1" = 9 ] && [ "$#" = 1 ] && [ -e "{lock}" ] || exit 64\n'
                                   f'touch "{state}.locked"\n')
    (bin_dir / "flock").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "FAKE_IPT_STATE": str(state), "NSF_GUARD_LOCK": str(lock)}
    for _ in range(3):
        done = subprocess.run(["sh", str(SEARCH / "guard.sh"), "apply"], env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        Path(f"{state}.locked").unlink()                           # released when the script exits
    for tool in ("iptables", "ip6tables"):
        st = json.loads(Path(f"{state}.{tool}").read_text())
        assert st["violations"] == [], tool
        chains = st["chains"]
        assert [c for c in chains if c != "PREROUTING"] == ["NSF-SEARCH-A"]      # A, B, A: the old one removed
        assert chains["PREROUTING"] == ["-j NSF-SEARCH-A"]
        assert any(r == "-d 192.168.5.2/32 -j DROP" for r in chains["NSF-SEARCH-A"]) or tool == "ip6tables"
