"""The phone level and its organs, live, on the practice phone (NERVOUS SPEC sections 9.7 and 9.8; lane N4m).

HOST ONLY: skipped unless NSF_NERVOUS_HOST=1, and on a machine without the phone tooling's install root
(NSF_MOBILE_ROOT, default ~/.cache/neuroscifi/nervous/mobile: start_target.sh, stop_target.sh, the adb wrapper, the
Appium server script and a venv holding mobilerun-core-local and the Appium client, whose site-packages this file
appends to sys.path, after the product's own packages).

Order: the memory check (`free -g`: NSF_MOBILE_LIVE_MIN_GB available, default 25, and no vision model container),
start the virtual phone (`start_target.sh --provision`), confirm there is no route out (the egress table in place
before anything else), perceive Settings home by all three structure sources (uiautomator, the Portal, Appium), then
one task three ways, each verified by an independent adb read of the Contacts provider: by the content provider
(the cli level), by raw taps at the Portal's bounds (the input level), by Appium element actions. The phone is
stopped (`stop_target.sh`) even when a test fails, and `docker ps` and `ss -ltnp` must show nothing left.

Only the virtual phone on 127.0.0.1:6520 is ever contacted; nothing scans the network.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import mobile

ROOT = Path(os.environ.get("NSF_MOBILE_ROOT", Path.home() / ".cache" / "neuroscifi" / "nervous" / "mobile"))
SERIAL = "127.0.0.1:6520"
CONTAINER = "nsf-mobile-probe-cf"
PORTS = (6520, 5037, 4723)
MIN_GB = int(os.environ.get("NSF_MOBILE_LIVE_MIN_GB", "25"))
CONTACTS = "com.android.contacts"
DATA = "content://com.android.contacts/data"
ROWS = ("raw_contact_id", "display_name", "mimetype", "data1")
PHONE_MIME = "vnd.android.cursor.item/phone_v2"
RESULTS: dict = {}
SITE = ROOT / "venv" / "lib" / f"python{sys.version_info[0]}.{sys.version_info[1]}" / "site-packages"
if os.environ.get("NSF_NERVOUS_HOST") == "1" and SITE.is_dir() and str(SITE) not in sys.path:
    sys.path.append(str(SITE))                   # after the product's packages: the organs' extra only

pytestmark = [
    pytest.mark.skipif(os.environ.get("NSF_NERVOUS_HOST") != "1",
                       reason="host-only: starts the virtual phone (set NSF_NERVOUS_HOST=1 on the machine with the "
                              "phone tooling)"),
    pytest.mark.skipif(not (ROOT / "start_target.sh").is_file(),
                       reason=f"no phone tooling install root at {ROOT}"),
]


def _sh(argv, timeout=120):
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def _available_gb() -> int:
    line = next(x for x in _sh(["free", "-g"]).stdout.splitlines() if x.startswith("Mem:"))
    return int(line.split()[6])


def _leftovers() -> list[str]:
    left = [n for n in _sh(["docker", "ps", "--format", "{{.Names}}"]).stdout.split() if n.startswith(CONTAINER)]
    listening = _sh(["ss", "-ltnp"]).stdout
    left += [f"port {p}" for p in PORTS if re.search(rf"[:\]]{p}\s", listening)]
    return left


def until(fn, timeout=15.0, every=0.5):
    end = time.monotonic() + timeout
    while True:
        value = fn()
        if value or time.monotonic() > end:
            return value
        time.sleep(every)


@pytest.fixture(scope="module")
def phone():
    containers = _sh(["docker", "ps", "--format", "{{.Names}}"]).stdout.split()
    if any(n == "neuroscifi-vision" or n.startswith("nsf-vision-") for n in containers):
        pytest.skip("a vision model container is running: the phone waits (memory rule)")
    gb = _available_gb()
    if gb < MIN_GB:
        pytest.skip(f"only {gb} GB of memory available (the live phone run needs {MIN_GB})")
    assert not _leftovers(), _leftovers()
    started = time.monotonic()
    try:
        done = _sh(["bash", str(ROOT / "start_target.sh"), "--provision"], timeout=900)
        assert "TARGET_READY" in done.stdout, done.stderr[-2000:]
        RESULTS["start"] = {"s": round(time.monotonic() - started, 1), "line": done.stdout.strip().splitlines()[-1]}
        env = Environment("mobile", "mobile:live", "home", "ng_live", None, {"serial": SERIAL})
        context = {"adb": str(ROOT / "sdk" / "platform-tools" / "adb"), "adb_home": str(ROOT / "android-user-home"),
                   "adb_port": 5037}
        yield env, context
    finally:
        _sh(["bash", str(ROOT / "probes" / "appium_server.sh"), "stop"], timeout=60)
        stopped = _sh(["bash", str(ROOT / "stop_target.sh")], timeout=300)
        RESULTS["stop"] = {"line": stopped.stdout.strip(), "up_s": round(time.monotonic() - started, 1)}
        until(lambda: not _leftovers(), 30)
        RESULTS["left"] = _leftovers()
        out = os.environ.get("NSF_MOBILE_LIVE_OUT")
        if out:
            Path(out).write_text(json.dumps(RESULTS, indent=1))
        print("\nLIVE", json.dumps(RESULTS))
        assert "TARGET_STOPPED" in stopped.stdout and RESULTS["left"] == [], RESULTS


def _device(context, env):
    device, reason = mobile.device_for(context, env)
    assert device is not None, reason
    return device


def _seen(p):
    return [(e.role, e.name) for e in p.entities if e.name][:40]


def _named(p, name):
    return [e for e in p.entities if e.name == name]


def test_no_route_out_before_anything_else(phone):
    env, context = phone
    table = _sh(["docker", "exec", CONTAINER, "nft", "list", "table", "inet", "nsf_egress"]).stdout
    assert re.search(r'hook forward .*\n\s*oifname "eth0" counter packets \d+ bytes \d+ drop', table), table
    assert re.search(r'oifname "eth0" ct state new counter packets \d+ bytes \d+ drop', table), table
    device = _device(context, env)
    connectivity = device.shell(["dumpsys", "connectivity"], 30)
    RESULTS["egress"] = {"drops": re.findall(r'oifname "eth0" (?:ct state new )?counter packets (\d+)', table),
                         "ever_validated": bool(re.search(r"everValidated[=:]\s*true", connectivity))}
    assert not RESULTS["egress"]["ever_validated"], "the phone reached the internet"
    runner = device.runner
    assert isinstance(runner, mobile.AdbRunner)
    RESULTS["adb"] = {"argv": runner.argv("shell", "dumpsys window displays"), "env": runner.environ()}
    assert runner.devices() == [SERIAL]


def test_settings_home_by_three_sources(phone):
    from neuroscifi.nervous.organs import appium, mobilerun
    env, context = phone
    device = _device(context, env)
    cli = mobile.MobileCli(context)
    op = cli.ground(Intention(0, "navigate", "Settings"), "run", None, "start com.android.settings",
                    _empty_percept(env))
    assert cli.perform(op, env, stop=lambda: False).result == "performed"
    assert until(lambda: device.focus()[0] == "com.android.settings")
    names, times = {}, {}
    for source, provider in (("uiautomator", mobile.MobileInput(context)),
                             ("portal", mobilerun.MobilerunStructure(context)),
                             ("appium", appium.AppiumStructure(context))):
        if source == "appium":
            assert _sh(["bash", str(ROOT / "probes" / "appium_server.sh"), "start"], 120).returncode == 0
        try:
            assert provider.available(env) is None, (source, provider.available(env))
            started = time.monotonic()
            p = provider.perceive(env)
            times[source] = round((time.monotonic() - started) * 1000)
            names[source] = {e.name for e in p.entities if e.name}
            assert p.facts["package"] == "com.android.settings", (source, p.facts)
            assert p.facts["screen"] == [720, 1348], (source, p.facts)
            assert {"Network & internet", "Apps"} <= names[source], (source, sorted(names[source])[:40])
            times[f"{source}_entities"] = len(p.entities)
        finally:
            provider.close()
    RESULTS["settings_home"] = times
    assert device.keyboard() != "com.mobilerun.portal/.input.MobilerunKeyboardIME"


def _empty_percept(env):
    from neuroscifi.nervous import environments, percept
    builder = percept.Builder("mobile", env.id, env.device)
    return builder.build(env_class=environments.class_of(builder), at=time.time(), cost={"ms": 0, "bytes": 0,
                                                                                          "tokens": 0})


def _contact_rows(device, name):
    return device.content_rows(DATA, ROWS, f"display_name='{name}'")


def _stored(device, name, number):
    rows = _contact_rows(device, name)
    phones = [re.sub(r"[^0-9+]", "", r.get("data1") or "") for r in rows if r.get("mimetype") == PHONE_MIME]
    return bool(rows) and any(p.endswith(number[-7:]) for p in phones)


def _tap_named(device, prefix):
    root, _ = mobile.nodes_from_xml(device.dump())
    items, _ = mobile.describe(root)
    item = next(i for i in items if i["name"] and i["name"].startswith(prefix) and i["hows"] and i["box"])
    x, y, w, h = item["box"]
    device.tap(x + w // 2, y + h // 2)


def _deny_asked(device):
    """None after answering "Don't allow" to a permission question (Android asks again after a first refusal)."""
    if device.focus()[0] == "com.android.permissioncontroller":
        _tap_named(device, "DON")
        RESULTS.setdefault("_denied", 0)
        RESULTS["_denied"] += 1
        time.sleep(1.0)
    return None


def _answer_first_run_questions(device):
    """A fresh image asks twice on first use of Contacts: where to keep contacts (Settings > Contacts storage:
    "Device only") and whether Contacts may send notifications (answered "Don't allow"). Neither is the Contacts
    package, so the input level would refuse to act there; the test answers them through adb before the task."""
    if "_first_run" in RESULTS:
        return
    answered = []
    for start in (["-a", "android.intent.action.INSERT", "-t", "vnd.android.cursor.dir/raw_contact"],
                  ["-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"]):
        device.shell(["am", "start", "-W", *start, CONTACTS])
        time.sleep(1.5)
        for _ in range(4):
            package, activity = device.focus()
            if activity and "ContactsStorageSettings" in activity:
                _tap_named(device, "Device only")
                time.sleep(0.8)
                device.keyevent(4)
                answered.append("storage")
            elif package == "com.android.permissioncontroller":
                _tap_named(device, "DON")
                answered.append("notifications")
            else:
                break
            time.sleep(1.0)
        device.shell(["am", "force-stop", CONTACTS])
    RESULTS["_first_run"] = answered


def _name(way):
    return f"Nsf {way.capitalize()} {time.strftime('%H%M%S')}"


def test_add_a_contact_by_the_content_provider(phone):
    env, context = phone
    device = _device(context, env)
    cli = mobile.MobileCli(context)
    p = _empty_percept(env)
    name, number = _name("cli"), "+15550100" + time.strftime("%S")
    assert not _contact_rows(device, name)
    started = time.monotonic()

    def run(text):
        op = cli.ground(Intention(0, "create", "a contact", {"c": text}), "run", None, {"param": "c"}, p)
        assert op is not None, text
        effect = cli.perform(op, env, stop=lambda: False)
        assert effect.result == "performed", (text, effect)
        return effect.facts["output"]
    run("content insert content://com.android.contacts/raw_contacts account_name:n: account_type:n:")
    ids = mobile.parse_rows(run("content query content://com.android.contacts/raw_contacts _id"), ("_id",))
    raw = max(int(r["_id"]) for r in ids)
    first, last = name.split(" ", 1)
    run(f"content insert {DATA} raw_contact_id:i:{raw} mimetype:s:vnd.android.cursor.item/name "
        f"'data1:s:{name}' data2:s:{first} 'data3:s:{last}'")
    run(f"content insert {DATA} raw_contact_id:i:{raw} mimetype:s:{PHONE_MIME} data1:s:{number} data2:i:2")
    ms = round((time.monotonic() - started) * 1000)
    assert until(lambda: _stored(device, name, number), 10)
    RESULTS["task_cli"] = {"ms": ms, "verified_by": "adb content query of the Contacts provider"}


def _pick_and_do(provider, env, p, intention, how, value=None):
    op = provider.ground(intention, how, None, value, p)
    assert op is not None, (intention, how, sorted({(e.role, e.name) for e in p.entities if e.name})[:60])
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "performed", (intention, effect)
    return op


def test_add_a_contact_by_raw_taps_at_portal_bounds(phone):
    from neuroscifi.nervous.organs import mobilerun
    env, context = phone
    device = _device(context, env)
    _answer_first_run_questions(device)
    portal, touch = mobilerun.MobilerunStructure(context), mobile.MobileInput(context)
    name, number = _name("taps"), "+15550101" + time.strftime("%S")
    first, last = name.split(" ", 1)
    try:
        assert portal.available(env) is None, portal.available(env)
        started = time.monotonic()
        device.shell(["am", "start", "-W", "-a", "android.intent.action.MAIN", "-c",
                      "android.intent.category.LAUNCHER", CONTACTS])
        p = until(lambda: _deny_asked(device) or (lambda q: q if _named(q, "Create new contact") else None)(
            portal.perceive(env)), 20)
        assert p, ("the Contacts list did not show its Create button", device.focus(), _seen(portal.perceive(env)))
        _pick_and_do(touch, env, p, Intention(0, "create", "Create new contact"), "activate")
        for i, (field, value) in enumerate((("First name", first), ("Last name", last), ("Phone", number))):
            p = until(lambda f=field: (lambda q: q if any(e.role == "textbox" for e in _named(q, f)) else None)(
                portal.perceive(env)), 15)
            assert p, f"no {field} field"
            box = next(e for e in _named(p, field) if e.role == "textbox")
            op = touch.ground(Intention(i + 1, "create", field, {"v": value}), "enter_text", box.h, {"param": "v"}, p)
            assert touch.perform(op, env, stop=lambda: False).result == "performed"
        p = portal.perceive(env)
        save = next(e for e in p.entities if e.name and e.name.casefold() == "save" and e.box)
        op = touch.ground(Intention(4, "create", "save"), "activate", save.h, None, p)
        assert touch.perform(op, env, stop=lambda: False).result == "performed"
        assert until(lambda: "ContactEditorActivity" not in (device.focus()[1] or ""), 10)
        ms = round((time.monotonic() - started) * 1000)
    finally:
        portal.close()
    assert until(lambda: _stored(device, name, number), 10)
    RESULTS["task_taps"] = {"ms": ms, "perceived_by": "Mobilerun Portal", "acted_by": "adb input at Portal bounds",
                            "verified_by": "adb content query of the Contacts provider"}
    device.shell(["am", "force-stop", CONTACTS])


def test_add_a_contact_by_appium_element_actions(phone):
    from neuroscifi.nervous.organs import appium
    env, context = phone
    device = _device(context, env)
    assert _sh(["bash", str(ROOT / "probes" / "appium_server.sh"), "start"], 120).returncode == 0
    _answer_first_run_questions(device)
    organ = appium.AppiumStructure(context)
    name, number = _name("appium"), "+15550102" + time.strftime("%S")
    first, last = name.split(" ", 1)
    try:
        assert organ.available(env) is None, organ.available(env)
        session_started = time.monotonic()
        organ.perceive(env)                                        # the session (reused below)
        session_ms = round((time.monotonic() - session_started) * 1000)
        started = time.monotonic()
        device.shell(["am", "start", "-W", "-a", "android.intent.action.MAIN", "-c",
                      "android.intent.category.LAUNCHER", CONTACTS])
        p = until(lambda: _deny_asked(device) or (lambda q: q if _named(q, "Create new contact") else None)(
            organ.perceive(env)), 20)
        assert p, ("the Contacts list did not show its Create button", device.focus(), _seen(organ.perceive(env)))
        op = _pick_and_do(organ, env, p, Intention(0, "create", "Create new contact"), "activate")
        locators = [op.args["by"]]
        for i, (field, value) in enumerate((("First name", first), ("Last name", last), ("Phone", number))):
            p = until(lambda f=field: (lambda q: q if any(e.role == "textbox" for e in _named(q, f)) else None)(
                organ.perceive(env)), 15)
            assert p, f"no {field} field"
            box = next(e for e in _named(p, field) if e.role == "textbox")
            op = organ.ground(Intention(i + 1, "create", field, {"v": value}), "enter_text", box.h, {"param": "v"}, p)
            assert op is not None and organ.perform(op, env, stop=lambda: False).result == "performed"
            locators.append(op.args["by"])
        p = organ.perceive(env)
        save = next(e for e in p.entities if e.name and e.name.casefold() == "save" and e.box)
        op = organ.ground(Intention(4, "create", "save"), "activate", save.h, None, p)
        assert organ.perform(op, env, stop=lambda: False).result == "performed"
        locators.append(op.args["by"])
        assert until(lambda: "ContactEditorActivity" not in (device.focus()[1] or ""), 10)
        ms = round((time.monotonic() - started) * 1000)
    finally:
        organ.close()
    assert until(lambda: _stored(device, name, number), 10)
    RESULTS["task_appium"] = {"ms": ms, "session_ms": session_ms, "locators": locators,
                              "verified_by": "adb content query of the Contacts provider"}
    device.shell(["am", "force-stop", CONTACTS])
