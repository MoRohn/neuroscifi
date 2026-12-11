"""Host-only AT-SPI probe and recorder (NERVOUS SPEC sections 9.4, 18.4). Never imported by the product.

Run it only through `test_atspi_live.py`, which starts it as
`dbus-run-session --config-file=<private config> -- /usr/bin/python3 -s atspi_probe.py probe --out RESULT [--record
FIXTURE]` with a scrubbed environment (a scratch HOME and XDG_RUNTIME_DIR, no display, no bus address of your
session). Inside that private session bus it:
1. starts the accessibility bus launcher explicitly (`--launch-immediately`), so nothing is activated through your
   session's systemd;
2. starts a GTK 3 broadway display server bound to 127.0.0.1 on a free port, its display socket under the scratch
   XDG_RUNTIME_DIR (no window appears anywhere);
3. starts a throwaway GTK 3 application of its own (`app` mode below: a title entry, a password entry, a check box,
   a Save button and a status label; no personal data);
4. reads that application with `structure_atspi.AtspiStructure` (no fake), acts on it through the tree, and writes
   what happened to RESULT as JSON; with --record, writes `structure_atspi.record` of the throwaway application.
Every process it started is ended before it exits. It reads no application but its own.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import socket
import subprocess
import sys
import time

APP_NAME = "nsf-atspi-probe"
LAUNCHERS = ("/usr/lib*/at-spi2-core/at-spi-bus-launcher", "/usr/libexec/at-spi-bus-launcher",
             "/usr/lib*/at-spi-bus-launcher")
REGISTRIES = ("/usr/lib*/at-spi2-core/at-spi2-registryd", "/usr/libexec/at-spi2-registryd", "/usr/lib*/at-spi2-registryd")
DISPLAY_NUMBER = 37


def launcher_path(patterns=LAUNCHERS) -> str | None:
    for pattern in patterns:
        found = sorted(glob.glob(pattern))
        if found:
            return found[0]
    return None


def app() -> None:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    GLib.set_prgname(APP_NAME)
    GLib.set_application_name(APP_NAME)
    Gtk.init(None)
    window = Gtk.Window(title="NSF probe window")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    title = Gtk.Entry()
    title.set_text("Groceries")
    title.get_accessible().set_name("Title")
    secret = Gtk.Entry()
    secret.set_visibility(False)
    secret.set_text("probe-passphrase-5521")
    secret.get_accessible().set_name("Passphrase")
    wrap = Gtk.CheckButton(label="Wrap lines")
    status = Gtk.Label(label="Not saved")
    save = Gtk.Button(label="Save")
    save.connect("clicked", lambda _button: status.set_text("Saved"))
    for widget in (title, secret, wrap, save, status):
        box.pack_start(widget, False, False, 0)
    window.add(box)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    GLib.timeout_add_seconds(120, Gtk.main_quit)          # never outlives the probe
    Gtk.main()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stop(processes) -> None:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
    for process in reversed(processes):
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def probe(out: str, record_to: str | None) -> int:
    result: dict = {"steps": [], "ok": False}

    def step(name, **facts):
        result["steps"].append({"step": name, **facts})

    processes: list = []
    app_process = None
    try:
        launcher = launcher_path()
        if launcher is None:
            result["skip"] = "the accessibility bus launcher (at-spi-bus-launcher) is not installed"
            return 0
        processes.append(subprocess.Popen([launcher, "--launch-immediately"], stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        step("launcher", path=launcher)
        # the registry daemon is started here too: the launcher's bus would activate it through systemd, which the
        # private session bus does not have (and must not reach)
        registry = launcher_path(REGISTRIES)
        if registry is None:
            result["skip"] = "the accessibility registry daemon (at-spi2-registryd) is not installed"
            return 0
        time.sleep(1.0)
        processes.append(subprocess.Popen([registry], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL))
        step("registry", path=registry)
        port = _free_port()
        processes.append(subprocess.Popen(["broadwayd", "-a", "127.0.0.1", "-p", str(port), f":{DISPLAY_NUMBER}"],
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL))
        step("broadway", address=f"127.0.0.1:{port}")
        time.sleep(1.0)
        env = dict(os.environ, GDK_BACKEND="broadway", BROADWAY_DISPLAY=f":{DISPLAY_NUMBER}")
        processes.append(subprocess.Popen([sys.executable, "-s", __file__, "app"], env=env, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE))
        app_process = processes[-1]
        step("app started")

        from neuroscifi.nervous.environments import Environment
        from neuroscifi.nervous.intent import Intention
        from neuroscifi.nervous.levels import structure_atspi
        source = structure_atspi._atspi()
        if source is None:
            result["skip"] = "gi with Atspi 2.0 is not importable in this Python"
            return 0
        provider = structure_atspi.AtspiStructure(None)
        grant = "ng_" + "e" * 32
        target = Environment("desktop", f"desktop:{grant}", "home", grant, detail={"application": APP_NAME})
        reason = provider.available(target)
        deadline = time.monotonic() + 20
        while reason is not None and time.monotonic() < deadline:
            if processes[-1].poll() is not None:
                break
            time.sleep(0.5)
            reason = provider.available(target)
        desktop = source.get_desktop(0)
        names = [structure_atspi._name(c) for c in structure_atspi._children(desktop)] if desktop else None
        step("available", reason=reason, applications=names)
        if reason is not None:
            step("app state", running=app_process.poll() is None, status=app_process.returncode)
            return 0
        p = provider.perceive(target)
        entities = [{"role": e.role, "name": e.name, "value": e.value, "states": list(e.states)} for e in p.entities]
        step("perceive", entities=entities, facts=p.facts, affordances=len(p.affordances))
        secret = [e for e in p.entities if e.role == "password_text"]
        step("secret", found=len(secret), value=[e.value for e in secret],
             leaked="probe-passphrase-5521" in json.dumps(p.to_json()))

        def act(obj, how, value=None, verb="edit"):
            p_now = provider.perceive(target)
            op = provider.ground(Intention(0, verb, obj, {}), how, None, value, p_now)
            if op is None:
                step(f"ground {how} {obj}", op=None)
                return None
            effect = provider.perform(op, target, stop=lambda: False)
            step(f"{how} {obj}", kind=op.kind, result=effect.result, error=effect.error, facts=effect.facts)
            time.sleep(0.5)
            return effect

        act("Save", "activate")
        act("Wrap lines", "toggle", verb="select")
        act("Title", "enter_text", {"text": "Shopping"})
        after = provider.perceive(target)
        step("after", entities=[{"role": e.role, "name": e.name, "value": e.value, "states": list(e.states)}
                                for e in after.entities if e.role in ("label", "text", "check_box")])
        if record_to:
            node = structure_atspi.find_application(source.get_desktop(0), APP_NAME)
            data = {"schema": structure_atspi.SCHEMA,
                    "origin": "recorded by tests/nervous/host/atspi_probe.py from its own throwaway GTK 3 application "
                              "on a private accessibility bus",
                    "desktop": [structure_atspi.record(node)]}
            with open(record_to, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, sort_keys=True)
                f.write("\n")
            step("recorded", path=record_to)
        result["ok"] = True
        return 0
    except Exception as error:                   # the probe reports, the test decides
        result["error"] = f"{type(error).__name__}: {error}"
        return 0
    finally:
        _stop(processes)
        if app_process is not None and app_process.stderr is not None:
            result["app_stderr"] = app_process.stderr.read().decode(errors="replace")[-2000:]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, sort_keys=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("probe", "app"))
    parser.add_argument("--out")
    parser.add_argument("--record")
    args = parser.parse_args()
    if args.mode == "app":
        app()
        return 0
    return probe(args.out, args.record)


if __name__ == "__main__":
    sys.exit(main())
