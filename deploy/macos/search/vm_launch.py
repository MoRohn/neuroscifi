#!/usr/bin/env python3
"""The search engine on a Mac (package MS-19): the launcher of its small Linux virtual machine, run by the launchd agent
`neuroscifi.search-vm` (src/neuroscifi/machine/darwin/container_runtime.py installs the pinned programs, writes the
profile's colima.yaml, this launcher's settings file and the agent).

  vm_launch.py vm --config FILE

It runs `colima start --foreground` for NeuroSciFi's own profile, with NeuroSciFi's own folders only (COLIMA_HOME,
LIMA_HOME, DOCKER_CONFIG under ~/.local/share/neuroscifi/vm: a Colima, Lima or Docker of the person's own is never
read or changed), under the memory watchdog of deploy/macos/contain.py through supervise() of
deploy/macos/memory/launch.py (its pid file, its signals and its exit statuses are the memory service's). A SIGTERM
(launchctl bootout) is passed on: Colima then stops the virtual machine. A machine of this profile left running
without its launcher is stopped first, because `colima start` would only say "already running" and end.

Once the machine's Docker answers, and when the search engine's container runs (Docker restarts it with the machine:
`--restart unless-stopped`, the Spark's flag), the control M7 runs again (deploy/macos/search/loopback.py) and its
report replaces the record status reads; a control that does not pass stops the container, so the search engine never
serves unchecked after the machine started again. The firewall itself is the machine's (guard.sh, before Docker).

The standard library only; run as `<python> -I -S vm_launch.py ...`."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
MACOS = HERE.parent
FORMAT = 1
READY_WINDOW = 900.0            # seconds the machine's Docker may take to answer (the first start downloads its disk)
POLL = 5.0
STOP_SECONDS = 120.0            # Colima's own stop of the machine, after the SIGTERM passed on


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("nsf_memory_launch", MACOS / "memory" / "launch.py")      # supervise, log
loopback = _load("nsf_search_loopback", HERE / "loopback.py")


def read_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    if not isinstance(config, dict) or config.get("format") != FORMAT or config.get("service") != "search":
        raise SystemExit(f"vm_launch.py: {path} is not this launcher's settings file (search, format {FORMAT})")
    for key in ("prefix", "home", "colima_home", "profile", "docker_host", "pid_file", "cap_bytes", "record",
                "container"):
        if key not in config:
            raise SystemExit(f"vm_launch.py: {path} has no {key!r}")
    return config


def program(config, name) -> str:
    return os.path.join(config["prefix"], "bin", name)


def start_argv(config) -> list:
    return [program(config, "colima"), "start", "--profile", config["profile"], "--foreground", "--activate=false",
            "--ssh-config=false", "--save-config=false"]


def _quiet(argv, env, timeout, run=subprocess.run):
    try:
        return run(argv, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        return subprocess.CompletedProcess(argv, 127, "", f"{type(error).__name__}: {error}")


def stop_left_running(config, *, run=subprocess.run) -> None:
    env = loopback.vm_env(config)
    status = _quiet([program(config, "colima"), "status", "--profile", config["profile"]], env, 60, run)
    if status.returncode == 0:
        base.log("vm: the machine runs without its launcher; stopping it first")
        _quiet([program(config, "colima"), "stop", "--profile", config["profile"]], env, 300, run)


def docker_answers(config, *, run=subprocess.run) -> bool:
    done = _quiet([program(config, "docker"), "version", "--format", "{{.Server.Version}}"],
                  loopback.docker_env(config), 30, run)
    return done.returncode == 0 and bool((done.stdout or "").strip())


def container_runs(config, *, run=subprocess.run) -> bool:
    done = _quiet([program(config, "docker"), "inspect", "--type", "container", "--format",
                   "{{.State.Running}} {{index .Config.Labels \"neuroscifi.component\"}}", config["container"]],
                  loopback.docker_env(config), 30, run)
    return done.returncode == 0 and (done.stdout or "").split() == ["true", "searxng"]


def check_again(config, *, run=subprocess.run, sleep=time.sleep, monotonic=time.monotonic, control=None) -> str:
    """After the machine started: wait for its Docker, then run the control when the container runs. The verdict,
    "not running" (nothing to check yet) or "no docker" (it never answered)."""
    began = monotonic()
    while not docker_answers(config, run=run):
        if monotonic() - began > READY_WINDOW:
            base.log("vm: the machine's Docker did not answer; the search engine is not checked")
            return "no docker"
        sleep(POLL)
    if not container_runs(config, run=run):
        return "not running"
    control = control or loopback.control
    report = control(program(config, "docker"), env=loopback.docker_env(config),
                     targets=loopback.vm_gateways(config, run=run), run=run)
    loopback.write_record(config["record"], report)
    base.log(f"vm: control M7 {report['verdict']}: {report['detail']}")
    if report["verdict"] != "pass":
        _quiet([program(config, "docker"), "stop", "--time", "15", config["container"]],
               loopback.docker_env(config), 60, run)
        base.log("vm: the search engine is stopped until the control passes (nsf services start search)")
    return report["verdict"]


def serve(config, *, watch=None) -> int:
    Path(config["colima_home"]).mkdir(parents=True, exist_ok=True, mode=0o700)     # Colima uses it only if it exists
    stop_left_running(config)
    checker = threading.Thread(target=check_again, args=(config,), daemon=True)
    checker.start()
    base.STOP_SECONDS = STOP_SECONDS
    base.log(f"vm: starting the search engine's virtual machine (profile {config['profile']})")
    return base.supervise(start_argv(config), loopback.vm_env(config), config["cap_bytes"], config["pid_file"], "vm",
                          watch=watch)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("vm",))
    ap.add_argument("--config", required=True, help="the settings file container_runtime.py writes")
    a = ap.parse_args(argv)
    return serve(read_config(a.config))


if __name__ == "__main__":
    sys.exit(main())
