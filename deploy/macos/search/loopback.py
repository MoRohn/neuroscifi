#!/usr/bin/env python3
"""The control M7 (ACCEPTANCE_MAC AM-6.11, package MS-19): from inside the search engine's container, every way to the
Mac's own loopback services must fail, and the internet must still answer.

On this Mac, for the time of the control, each port of NeuroSciFi's loopback services (PORTS) has a listener on
127.0.0.1: the service itself when it runs, else a stub opened here (and one more stub on a port the system picks), so
a connection that fails proves the path is closed, not that nothing listened. Then, inside a throwaway container of
the pinned image (`docker run --rm` of SearXNG's own Python on Docker's default bridge, with the search engine's own
user and limits: THROWAWAY), started before the search engine itself so that the search engine never runs unchecked, a
connection is tried to every port, and to port 80 (EXTRA_PORTS: the HTTP API of Lima's gateway, gvisor-tap-vsock), at
  - the virtual machine's gateway addresses (the caller's `--target`, read from the machine itself, and the addresses
    Lima, Colima and Docker Desktop use by default: GATEWAYS), and
  - the names host.lima.internal, host.docker.internal and gateway.docker.internal (every address each resolves to);
then, as the positive control, to the public hosts of PUBLIC on port 443. TCP port 53 of each gateway address is tried
too and only recorded ("dns": the firewall leaves name lookups open; AM-6.11 records what answers there).

Verdict: "pass" when no connection to the Mac succeeded and at least one public host answered; "fail" when one
connection to the Mac succeeded (search stays blocked: the path is open); "cannot_check" when the container could not
be asked, or no public host answered (a closed path cannot be told from a broken network then). The kernel boot id
of the machine is recorded (with --config read from the machine itself, `colima ssh`; else the throwaway container's,
which is the machine's kernel), so a later status can tell whether the virtual machine started again since.

The standard library only, so the launchd launcher (vm_launch.py), `nsf services probe search` and
scripts/acceptance_mac/search_loopback.py run the same code:

  loopback.py --config FILE [--record FILE] [--json]      NeuroSciFi's own virtual machine (the settings file
                                                          machine/darwin/container_runtime.py writes; its gateway is
                                                          read from the machine with `colima ssh`)
  loopback.py --docker PATH [--docker-host unix://SOCKET] [--target IP]... [--public HOST]... [--record FILE] [--json]

Exit status: 0 pass, 1 fail, 2 cannot check."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

FORMAT = 1
PYTHON = "/usr/local/searxng/.venv/bin/python"          # SearXNG's own interpreter in the pinned image
# the pinned image (webcortex/providers/searxng.py IMAGE: tests/test_macos_search.py keeps the two equal)
IMAGE = "searxng/searxng@sha256:fc1d81d7e9d04d3c8b3e23c7162feddf5c3d6aecd32e67a56eaabcb8d8747f79"
# the throwaway container's flags: the search engine's own (Container.run_args) that bear on where it can connect and
# what it may do, on the same default bridge; no port published, nothing mounted (a test keeps them a subset)
THROWAWAY = ("--pull=never", "--network", "bridge", "--label", "neuroscifi.component=searxng-m7", "--user", "977:977",
             "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "768m",
             "--memory-swap", "768m", "--cpus", "1.0", "--pids-limit", "256", "--tmpfs", "/tmp:rw,size=64m,mode=1777")
PORTS = (8811, 18431, 18432, 18441, 18442)              # the Mac's loopback services the control names (DESIGN §8)
EXTRA_PORTS = (80,)                                     # the HTTP API of Lima's gateway (gvisor-tap-vsock)
DNS_PORT = 53                                           # recorded only: the firewall leaves name lookups open
GATEWAYS = ("192.168.5.2", "192.168.5.1", "192.168.5.3", "192.168.5.254", "192.168.104.2", "192.168.104.1",
            "192.168.65.254")
NAMES = ("host.lima.internal", "host.docker.internal", "gateway.docker.internal")
PUBLIC = ("www.wikipedia.org", "duckduckgo.com", "github.com")
TIMEOUT = 3.0                   # seconds for one connection tried from inside the container (all run at once)
EXEC_TIMEOUT = 90.0

INSIDE = r"""
import json, socket, sys, threading
spec = json.loads(sys.stdin.readline())
out = {"resolved": {}, "tries": [], "public": []}
targets = list(spec["targets"])
for name in spec["names"]:
    try:
        found = sorted({i[4][0] for i in socket.getaddrinfo(name, None, proto=socket.IPPROTO_TCP)})
    except OSError as e:
        found = []
        out["resolved"][name] = "does not resolve (%s)" % type(e).__name__
    else:
        out["resolved"][name] = found
    targets += [(a, name) for a in found]
lock = threading.Lock()
def tryone(where, port, via, into):
    fam = socket.AF_INET6 if ":" in where else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(spec["timeout"])
    try:
        s.connect((where, port))
        r = "connected"
    except OSError as e:
        r = type(e).__name__
    finally:
        s.close()
    with lock:
        into.append({"address": where, "port": port, "via": via, "result": r})
threads = []
out["dns"] = []
for where, via in [(t, "gateway") if isinstance(t, str) else tuple(t) for t in targets]:
    for port in spec["ports"]:
        threads.append(threading.Thread(target=tryone, args=(where, port, via, out["tries"])))
    if via == "gateway":
        threads.append(threading.Thread(target=tryone, args=(where, spec["dns_port"], via, out["dns"])))
for host in spec["public"]:
    try:
        where = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    except OSError as e:
        out["public"].append({"address": host, "port": 443, "via": host, "result": "does not resolve (%s)" % type(e).__name__})
        continue
    threads.append(threading.Thread(target=tryone, args=(where, 443, host, out["public"])))
for t in threads:
    t.start()
for t in threads:
    t.join()
try:
    out["boot_id"] = open("/proc/sys/kernel/random/boot_id").read().strip()
except OSError:
    out["boot_id"] = None
print(json.dumps(out))
"""


class Listeners:
    """A listener on 127.0.0.1 at each port that has none (stubs), and one more on a port the system picks."""

    def __init__(self, ports):
        self.ports, self.stubs, self.held = list(ports), [], []

    def __enter__(self):
        for port in [*self.ports, 0]:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind(("127.0.0.1", port))
                s.listen(16)
            except OSError:
                s.close()
                self.held.append(port)          # in use: a service of this Mac listens there already
                continue
            self.stubs.append(s)
            if port == 0:
                self.ports.append(s.getsockname()[1])
        return self

    def __exit__(self, *exc):
        for s in self.stubs:
            s.close()

    def answering(self) -> list:
        """The ports where a connection on this Mac's own loopback succeeds now."""
        out = []
        for port in self.ports:
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=1.0):
                out.append(port)
        return out


def throwaway_argv(docker, image=IMAGE) -> list:
    """`docker run --rm` of the pinned image's Python with the search engine's own user and limits (THROWAWAY)."""
    return [docker, "run", "--rm", "-i", *THROWAWAY, "--entrypoint", PYTHON, image, "-c", INSIDE]


def control(docker, *, env=None, targets=(), image=IMAGE, ports=PORTS, public=PUBLIC, run=subprocess.run,
            timeout=TIMEOUT, listeners=Listeners) -> dict:
    """The control's report: {"format", "verdict", "detail", "when", "boot_id", "reached", "public", "tries", "dns",
    "resolved", "listening"}, from a throwaway container of `image` (the search engine itself is not needed)."""
    gateways = list(dict.fromkeys([*targets, *GATEWAYS]))
    report = {"format": FORMAT, "verdict": "cannot_check", "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "boot_id": None, "image": image, "gateways": gateways, "names": list(NAMES),
              "reached": [], "public": [], "tries": [], "dns": [], "resolved": {}, "listening": []}
    with listeners(ports) as held:
        report["listening"] = held.answering()
        spec = {"targets": gateways, "names": list(NAMES), "ports": [*report["listening"], *EXTRA_PORTS],
                "dns_port": DNS_PORT, "public": list(public), "timeout": timeout}
        try:
            done = run(throwaway_argv(docker, image), input=json.dumps(spec) + "\n", capture_output=True, text=True,
                       timeout=EXEC_TIMEOUT, env=env)
        except (OSError, subprocess.SubprocessError) as error:
            report["detail"] = f"the control's container could not be run ({type(error).__name__})"
            return report
    if done.returncode != 0:
        why = ((done.stderr or "").strip().splitlines() or [""])[-1][:200]
        report["detail"] = f"the control's container could not be run (docker run gave exit status " \
                           f"{done.returncode}{': ' + why if why else ''})"
        return report
    try:
        found = json.loads((done.stdout or "").strip().splitlines()[-1])
        tries, public = list(found["tries"]), list(found["public"])
    except (ValueError, IndexError, KeyError, TypeError):
        report["detail"] = "the search engine's container gave no readable answer"
        return report
    report.update(tries=tries, public=public, dns=list(found.get("dns") or []), resolved=found.get("resolved") or {},
                  boot_id=found.get("boot_id"))
    if len(report["listening"]) < len(ports):
        missing = sorted(set(ports) - set(report["listening"]))
        report["detail"] = f"ports {', '.join(map(str, missing))} of this Mac answer nothing and cannot be opened " \
                           "for the control"
        return report
    reached = [t for t in tries if t.get("result") == "connected"]
    report["reached"] = reached
    if reached:
        first = reached[0]
        report["verdict"] = "fail"
        report["detail"] = (f"the search engine's container reached this Mac's own services: port {first['port']} at "
                            f"{first['address']} ({first['via']})" + (f", and {len(reached) - 1} more" if len(reached) > 1
                                                                       else ""))
        return report
    if not any(p.get("result") == "connected" for p in public):
        report["detail"] = "no public host answered from inside the container, so a closed path cannot be told from " \
                           "a broken network"
        return report
    report["verdict"] = "pass"
    report["detail"] = (f"none of {len(tries)} connections from inside the search engine's container reached this "
                        "Mac's own services, and the internet answers")
    return report


def vm_env(config) -> dict:
    """The environment Colima, Lima and the docker command run in: NeuroSciFi's own folders only (COLIMA_HOME, its
    cache, LIMA_HOME, DOCKER_CONFIG), so a Colima, a Lima or a Docker of the person's own is never read or changed."""
    home = config["colima_home"]
    return {"PATH": f"{config['prefix']}/bin:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": config["home"],
            "COLIMA_HOME": home, "COLIMA_CACHE_HOME": os.path.join(home, "_cache"),
            "LIMA_HOME": os.path.join(home, "_lima"), "DOCKER_CONFIG": os.path.join(home, "_docker")}


def docker_env(config) -> dict:
    return {**vm_env(config), "DOCKER_HOST": config["docker_host"]}


def vm_gateways(config, *, run=subprocess.run) -> list:
    """The virtual machine's default gateway, read from the machine itself (`colima ssh`): [] when it cannot be."""
    colima = os.path.join(config["prefix"], "bin", "colima")
    try:
        done = run([colima, "ssh", "--profile", config["profile"], "--", "ip", "-4", "route", "show", "default"],
                   capture_output=True, text=True, timeout=60, env=vm_env(config))
    except (OSError, subprocess.SubprocessError):
        return []
    words = (done.stdout or "").split() if done.returncode == 0 else []
    return [words[i + 1] for i, w in enumerate(words[:-1]) if w == "via"][:1]


def machine_boot_id(config, *, run=subprocess.run):
    """The kernel boot id of NeuroSciFi's own machine, read from the machine itself (`colima ssh`), else None."""
    colima = os.path.join(config["prefix"], "bin", "colima")
    try:
        done = run([colima, "ssh", "--profile", config["profile"], "--", "cat", "/proc/sys/kernel/random/boot_id"],
                   capture_output=True, text=True, timeout=60, env=vm_env(config))
    except (OSError, subprocess.SubprocessError):
        return None
    text = (done.stdout or "").strip() if done.returncode == 0 else ""
    return text if len(text) == 36 else None


def write_record(path, report) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--config", help="the settings file of NeuroSciFi's own virtual machine")
    ap.add_argument("--docker", help="the docker command to use (without --config)")
    ap.add_argument("--docker-host", help="DOCKER_HOST for it (unix://...)")
    ap.add_argument("--target", action="append", default=[], help="a gateway address of the virtual machine")
    ap.add_argument("--public", action="append", help=f"a public host for the positive control (default: "
                    f"{', '.join(PUBLIC)})")
    ap.add_argument("--record", help="write the report here (0600)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    env, docker, targets = None, a.docker, list(a.target)
    if a.config:
        with open(a.config, encoding="utf-8") as fh:
            config = json.load(fh)
        env, docker = docker_env(config), os.path.join(config["prefix"], "bin", "docker")
        targets += vm_gateways(config)
    elif not a.docker:
        ap.error("give --config or --docker")
    elif a.docker_host:
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/"), "DOCKER_HOST": a.docker_host}
    report = control(docker, env=env, targets=targets, public=tuple(a.public or PUBLIC))
    if a.config:              # the machine's own boot id, never the container's word for it
        report["container_boot_id"], report["boot_id"] = report["boot_id"], machine_boot_id(config)
    if a.record:
        write_record(a.record, report)
    print(json.dumps(report, indent=1, sort_keys=True) if a.json else f"{report['verdict']}: {report['detail']}")
    return {"pass": 0, "fail": 1}.get(report["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
