#!/usr/bin/env python3
"""ACCEPTANCE_MAC AM-6.11 (package MS-19): the search engine's container must not reach this Mac's own loopback
services, and must still reach the internet, on the Mac under test.

It runs the same control as setup, `nsf services probe search` and the virtual machine's launcher
(deploy/macos/search/loopback.py, the control M7), against the search engine as `nsf setup --with search` left it, and
writes one JSON evidence file: the Mac's facts (macOS version, chip, kern.hv_support), the runtime (NeuroSciFi's own
virtual machine, or Docker Desktop), the firewall's rules read inside NeuroSciFi's own machine (guard.sh show), and the
control's report (every connection tried, its result, the public hosts, the machine's boot id).

  python3 -I scripts/acceptance_mac/search_loopback.py --out FILE [--docker-desktop]

Pass: verdict "pass" (every connection to this Mac failed, the internet answered). On "fail", ACCEPTANCE_MAC says: the
runtime setting is applied and the control repeated; here that setting is the firewall guard.sh provisions at every
start of the machine, so `nsf services restart search` and this script again; if it still fails, search stays blocked
on this Mac (decision D1) and the evidence names the gap. The standard library only. Exit status: 0 pass, 1 fail,
2 cannot check (or the evidence could not be written)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SEARCH = ROOT / "deploy" / "macos" / "search"
CONFIG = Path.home() / ".config" / "neuroscifi" / "search" / "vm.json"
DESKTOP = ("/Applications/Docker.app", str(Path.home() / "Applications" / "Docker.app"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _said(argv, env=None, timeout=60):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        return {"argv": argv, "exit": None, "out": "", "err": f"{type(error).__name__}: {error}"}
    return {"argv": argv, "exit": done.returncode, "out": done.stdout[-20000:], "err": done.stderr[-4000:]}


def outside(home) -> dict:
    """What lies where Lima or Colima would write outside NeuroSciFi's own folders: each folder's files and times."""
    out = {}
    for where in (home / ".lima", home / ".colima", home / "Library" / "Caches" / "lima"):
        if not where.is_dir():
            out[str(where)] = None
            continue
        out[str(where)] = sorted((str(p.relative_to(where)), int(p.stat().st_mtime)) for p in where.rglob("*")
                                 if not p.is_symlink())[:2000]
    return out


def facts() -> dict:
    return {"system": platform.system(), "machine": platform.machine(), "mac_ver": platform.mac_ver()[0],
            "hv_support": _said(["sysctl", "-n", "kern.hv_support"])["out"].strip(),
            "chip": _said(["sysctl", "-n", "machdep.cpu.brand_string"])["out"].strip(),
            "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--out", required=True, type=Path, help="the evidence file to write (must not exist)")
    ap.add_argument("--docker-desktop", action="store_true", help="check a Docker Desktop's search engine instead")
    a = ap.parse_args(argv)
    if a.out.exists() or not a.out.parent.is_dir():
        print("search_loopback.py: the evidence file exists already, or its folder does not", file=sys.stderr)
        return 2
    loopback = _load("nsf_am611_loopback", SEARCH / "loopback.py")
    evidence = {"row": "AM-6.11", "package": "MS-19", "facts": facts(), "outside_before": outside(Path.home())}
    if a.docker_desktop:
        app = next((Path(p) for p in DESKTOP if Path(p, "Contents/Resources/bin/docker").is_file()), None)
        if app is None:
            print("search_loopback.py: no Docker Desktop on this Mac", file=sys.stderr)
            return 2
        socket = Path.home() / ".docker" / "run" / "docker.sock"
        env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "DOCKER_HOST": f"unix://{socket}"}
        evidence["runtime"] = {"kind": "docker-desktop", "app": str(app)}
        report = loopback.control(str(app / "Contents/Resources/bin/docker"), env=env)
    else:
        try:
            config = json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"search_loopback.py: {CONFIG} cannot be read: run nsf setup --with search first", file=sys.stderr)
            return 2
        colima = os.path.join(config["prefix"], "bin", "colima")
        evidence["runtime"] = {"kind": "colima", "profile": config["profile"],
                               "versions": [_said([os.path.join(config["prefix"], "bin", n), "--version"],
                                                  loopback.vm_env(config)) for n in ("colima", "limactl", "docker")],
                               "rules": _said([colima, "ssh", "--profile", config["profile"], "--", "sudo",
                                               "/usr/local/sbin/neuroscifi-search-guard", "show"],
                                              loopback.vm_env(config)),
                               # only ~/.config/neuroscifi/searxng may be shared with the Mac, and read-only
                               "mounts": _said([colima, "ssh", "--profile", config["profile"], "--", "mount"],
                                               loopback.vm_env(config))}
        report = loopback.control(os.path.join(config["prefix"], "bin", "docker"), env=loopback.docker_env(config),
                                  targets=loopback.vm_gateways(config))
        report["container_boot_id"], report["boot_id"] = report["boot_id"], loopback.machine_boot_id(config)
    evidence["control"] = report
    evidence["outside_after"] = outside(Path.home())        # Lima writing outside LIMA_HOME would show here
    # TCP 53 at the gateway: what answers there (Lima's own name server, or a service on the Mac's port 53) is
    # recorded by hand in manual.json; the control only records whether it answered
    evidence["dns"] = report.get("dns")
    evidence["pass"] = report["verdict"] == "pass"
    try:
        with open(a.out, "x", encoding="utf-8") as fh:
            json.dump(evidence, fh, indent=1, sort_keys=True)
            fh.write("\n")
    except OSError as error:
        print(f"search_loopback.py: the evidence could not be written ({error})", file=sys.stderr)
        return 2
    print(f"AM-6.11 {report['verdict']}: {report['detail']} (evidence: {a.out})")
    return {"pass": 0, "fail": 1}.get(report["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
