"""The mobile level (NERVOUS SPEC sections 9.1 and 9.7): the dump parser, the fixture runner, input and the closed
command set, the adb argv and environment, the loopback rule, and acting on an evaluator family E phone world.

No test here starts adb or reaches a phone: every runner is `FixtureAdb`, a recording fake, or a family E world
bound through its public `shell(argv)`."""
from __future__ import annotations

import dataclasses
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.acceptance.nervous.worlds import phone
from neuroscifi.nervous import levels, percept
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import mobile

FIX = Path(__file__).parent / "fixtures" / "android"
SETTINGS, CONTACTS = "com.android.settings", "com.android.contacts"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
PASSWORD_DUMP = (
    "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">"
    '<node index="0" text="" class="android.widget.FrameLayout" package="org.example.login" content-desc="" '
    'clickable="false" enabled="true" focused="false" scrollable="false" password="false" bounds="[0,0][720,1348]">'
    '<node index="0" text="ada" hint="User name" class="android.widget.EditText" package="org.example.login" '
    'content-desc="" clickable="true" enabled="true" focused="false" scrollable="false" password="false" '
    'bounds="[40,200][680,280]" />'
    '<node index="1" text="hunter2-secret" hint="Password" class="android.widget.EditText" '
    'package="org.example.login" content-desc="" clickable="true" enabled="true" focused="false" scrollable="false" '
    'password="true" bounds="[40,300][680,380]" />'
    '<node index="2" text="Sign in" class="android.widget.Button" package="org.example.login" content-desc="" '
    'clickable="true" enabled="false" focused="false" scrollable="false" password="false" bounds="[40,400][680,480]" />'
    "</node></hierarchy>")


def _xml(name, source="uiautomator"):
    return (FIX / f"{name}.{source}.xml").read_text()


def _env(serial="fixture-0", **detail):
    return Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {"serial": serial, **detail})


def _adb(start="settings_home", **kw):
    states = {"settings_home": {"xml": _xml("settings_home"), "package": SETTINGS,
                                "activity": "com.android.settings.Settings", "png": PNG},
              "list_all_apps": {"xml": _xml("list_all_apps"), "package": SETTINGS,
                                "activity": "com.android.settings.SubSettings"},
              "contact_editor": {"xml": _xml("form_contact_editor"), "package": CONTACTS,
                                 "activity": "com.android.contacts.activities.ContactEditorActivity"},
              "login": {"xml": PASSWORD_DUMP, "package": "org.example.login", "activity": "org.example.login.Main"}}
    transitions = {"settings_home": {"tap:Apps": "list_all_apps", "start:com.android.contacts": "contact_editor"},
                   "list_all_apps": {"key:4": "settings_home"},
                   "contact_editor": {"key:4": "settings_home"}}
    return mobile.FixtureAdb(states, transitions, start=start, **kw)


def _input(adb, **ctx):
    return mobile.MobileInput({"adb_runner": adb, "clock": lambda: 1000.0, **ctx})


def _named(p, name, role=None):
    found = [e for e in p.entities if e.name == name and (role is None or e.role == role)]
    assert len(found) == 1, (name, [(e.role, e.name) for e in p.entities])
    return found[0]


# ---- perception ---------------------------------------------------------------------------------------------------

def test_dump_parse():
    p = _input(_adb()).perceive(_env())
    assert p.env_kind == "mobile" and p.env_id == "mobile:ng_1"
    assert p.facts == {"package": SETTINGS, "activity": "com.android.settings.Settings", "screen": [720, 1348]}
    apps = _named(p, "Apps, Recent apps, default apps")
    assert apps.role == "listitem" and apps.box == (0, 521, 720, 128)        # a clickable row inside the scroll view
    assert _named(p, "Search Settings", "listitem").box == (28, 56, 664, 126)   # the page scrolls
    assert _named(p, "Apps", "text").box is not None
    affordance = next(a for a in p.affordances if a.h == apps.h)
    assert "navigate" in affordance.verbs and affordance.levels == ("input", "structure")
    scroll = next(e for e in p.entities if e.role == "scrollview")
    assert next(a for a in p.affordances if a.h == scroll.h).levels == ("input",)
    assert not any(e.role in ("linearlayout", "relativelayout") and e.name is None for e in p.entities)


def test_dump_parse_editor_fields_hints_and_roles():
    p = _input(_adb(start="contact_editor")).perceive(_env())
    first = _named(p, "First name", "textbox")
    assert first.value == "" and set(first.states) == {"editable", "focused"}  # its text is its hint
    assert _named(p, "SAVE", "button")
    assert _named(p, "Cancel", "button")                                  # an ImageButton named by content-desc
    assert _named(p, "Phone", "combobox")
    assert p.facts["package"] == CONTACTS


def test_the_three_sources_give_the_same_entities():
    """uiautomator, Appium's page source and the Portal's tree of the same screen give the same roles, names and
    boxes for every entity that can be acted on."""
    def actionable(p):
        able = {a.h for a in p.affordances}
        return {(e.role, e.name, e.box) for e in p.entities if e.h in able}
    env = _env()
    for screen in ("settings_home", "form_contact_editor", "dialog_permission"):
        facts = {"package": "x.y", "activity": None, "screen": None}
        seen = []
        root, _ = mobile.nodes_from_xml(_xml(screen))
        seen.append(actionable(mobile.build(env, mobile.describe(root)[0], facts, at=1.0, ms=0)))
        root, _ = mobile.nodes_from_xml(_xml(screen, "appium"))
        seen.append(actionable(mobile.build(env, mobile.describe(root)[0], facts, at=1.0, ms=0)))
        tree = json.loads((FIX / f"{screen}.portal.json").read_text())["a11y_tree"]
        seen.append(actionable(mobile.build(env, mobile.describe(mobile.nodes_from_portal(tree))[0], facts, at=1.0,
                                            ms=0)))
        assert seen[0] and seen[0] == seen[1], screen
        # a name joined from the texts below a clickable container depends on whether the source marks the
        # container clickable, which the Portal and uiautomator do not always agree on
        names = {n for _r, n, _b in seen[0] if n and ", " not in n}
        assert names and names <= {n for _r, n, _b in seen[2]}, (screen, names - {n for _r, n, _b in seen[2]})


def test_password_node_not_read():
    p = _input(_adb(start="login")).perceive(_env())
    secret = _named(p, "Password", "textbox")
    assert "secret" in secret.states and secret.value is None
    assert _named(p, "User name").value == "ada"
    assert "disabled" in _named(p, "Sign in").states
    assert b"hunter2-secret" not in percept.canonical_bytes(p.to_json())
    node = mobile.nodes_from_portal({"className": "android.widget.EditText", "text": "hunter2-secret",
                                     "isPassword": True, "hint": "Password", "isEditable": True,
                                     "boundsInScreen": {"left": 0, "top": 0, "right": 10, "bottom": 10}})
    assert node["text"] == "" and node["password"]


def test_hostile_hierarchies_are_refused():
    with pytest.raises(ValueError):
        mobile.safe_xml('<!DOCTYPE x [<!ENTITY a "b">]><hierarchy>&a;</hierarchy>')
    with pytest.raises(ValueError):
        mobile.safe_xml("<hierarchy>" + "x" * (mobile.MAX_DUMP + 1) + "</hierarchy>")
    with pytest.raises(ValueError):
        mobile.hierarchy_text("ERROR: could not get idle state.")
    assert mobile.hierarchy_text("junk<?xml version='1.0' ?><hierarchy/></hierarchy>tail").endswith("</hierarchy>")


def test_dump_falls_back_to_a_file_when_the_tty_dump_is_empty():
    class TtyLess(mobile.FixtureAdb):
        def shell(self, argv, timeout=None):
            if argv == ["uiautomator", "dump", "/dev/tty"]:
                self.log.append(list(argv))
                return "ERROR: null root node returned by UiTestAutomationBridge.\n"
            if argv[:1] == ["cat"]:
                self.log.append(list(argv))
                return _xml("settings_home")
            if argv[:2] == ["uiautomator", "dump"]:
                self.log.append(list(argv))
                return "UI hierchary dumped to: " + argv[2] + "\n"
            return super().shell(argv, timeout)
    adb = TtyLess({"s": {"xml": _xml("settings_home"), "package": SETTINGS, "activity": "A"}}, {}, start="s")
    assert _input(adb).perceive(_env()).facts["screen"] == [720, 1348]
    assert ["rm", "-f", mobile.DUMP_FILE] in adb.log


def test_focus_and_rows_parsing():
    line = "  mCurrentFocus=Window{a1b2c3 u0 com.android.settings/com.android.settings.Settings}\n"
    assert mobile.parse_focus(line) == (SETTINGS, "com.android.settings.Settings")
    app = "  mFocusedApp=ActivityRecord{77 u0 com.android.contacts/.activities.PeopleActivity t12}\n"
    assert mobile.parse_focus("  mCurrentFocus=null\n" + app) == (CONTACTS, CONTACTS + ".activities.PeopleActivity")
    assert mobile.parse_focus("nothing") == (None, None)
    rows = mobile.parse_rows("Row: 0 raw_contact_id=7, display_name=Lovelace, Ada, mimetype=x, data1=NULL\n",
                             ("raw_contact_id", "display_name", "mimetype", "data1"))
    assert rows == [{"raw_contact_id": "7", "display_name": "Lovelace, Ada", "mimetype": "x", "data1": None}]
    assert mobile.parse_rows("No result found.\n") == []


def test_roles_from_classes():
    assert mobile.role_of("android.widget.EditText") == "textbox"
    assert mobile.role_of("android.widget.Switch") == "switch"
    assert mobile.role_of("com.example.Weird$Widget") == "weirdwidget"
    assert mobile.role_of("") == "view"


# ---- input --------------------------------------------------------------------------------------------------------

def test_tap_changes_fixture_state():
    adb = _adb()
    provider = _input(adb)
    p = provider.perceive(_env())
    op = provider.ground(Intention(0, "navigate", "Apps"), "activate", None, None, p)
    assert op.kind == "touch_tap" and op.targets == (levels.Target("package", SETTINGS),)
    assert (op.args["x"], op.args["y"]) == (360, 585)
    effect = provider.perform(op, _env(), stop=lambda: False)
    assert effect.result == "performed", effect
    assert adb.log[-1] == ["input", "tap", "360", "585"] and adb.state == "list_all_apps"
    back = provider.ground(Intention(1, "navigate", "back"), "press_key", None, {"key": "Escape"},
                           provider.perceive(_env()))
    assert back.kind == "key_press" and back.args["keycode"] == 4
    assert provider.perform(back, _env(), stop=lambda: False).result == "performed"
    assert adb.state == "settings_home"


def test_type_text_types_and_clears():
    adb = _adb(start="contact_editor")
    provider = _input(adb)
    p = provider.perceive(_env())
    op = provider.ground(Intention(0, "create", "First name", {"first": "Ada Byron"}), "enter_text", None,
                         {"param": "first"}, p)
    assert op.kind == "type_text" and op.args["clear"] == 0 and op.value_source == "param"
    assert op.predicates[0]["p"] == "value_equals"
    assert provider.perform(op, _env(), stop=lambda: False).result == "performed"
    assert adb.log[-1] == ["input", "text", "Ada%sByron"]
    p = provider.perceive(_env())
    assert _named(p, "First name").value == "Ada Byron"
    again = provider.ground(Intention(0, "create", "First name", {"first": "Ada"}), "enter_text", None,
                            {"param": "first"}, p)
    assert again.args["clear"] == len("Ada Byron")
    assert provider.perform(again, _env(), stop=lambda: False).result == "performed"
    assert adb.log.count(["input", "keyevent", "67"]) == len("Ada Byron")
    assert _named(provider.perceive(_env()), "First name").value == "Ada"


def test_type_text_refuses_what_adb_cannot_type():
    provider = _input(_adb(start="contact_editor"))
    p = provider.perceive(_env())
    for text in ("naïve", "50%s off", "two\nlines", ""):
        assert provider.ground(Intention(0, "create", "First name", {"v": text}), "enter_text", None,
                               {"param": "v"}, p) is None, text
    assert not mobile.typeable("x" * (mobile.MAX_TYPE + 1)) and mobile.typeable("Ada-1 (ok)")


def test_secret_text_is_resolved_at_perform_and_never_in_the_operation():
    adb = _adb(start="contact_editor")
    provider = _input(adb, secret=lambda ref: "s3cret" if ref == "pin" else None)
    op = provider.ground(Intention(0, "create", "Phone"), "enter_text", None, {"secret": "pin"},
                         provider.perceive(_env()))
    assert op.value_source == "secret" and "s3cret" not in repr(op) and op.predicates == ()
    assert provider.perform(op, _env(), stop=lambda: False).result == "performed"
    assert adb.log[-1] == ["input", "text", "s3cret"]


def test_perform_refuses_another_foreground_package():
    adb = _adb()
    provider = _input(adb)
    op = provider.ground(Intention(0, "navigate", "Apps"), "activate", None, None, provider.perceive(_env()))
    adb.shell(["am", "start", "-W", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER",
               CONTACTS])
    effect = provider.perform(op, _env(), stop=lambda: False)
    assert effect.result == "not_performed" and effect.facts["refused"] == "out_of_scope"
    assert effect.facts["package"] == CONTACTS
    assert not any(a[:2] == ["input", "tap"] for a in adb.log)


def test_ground_refuses_ambiguity_and_disabled_targets():
    provider = _input(_adb(start="login"))
    p = provider.perceive(_env())
    assert provider.ground(Intention(0, "create", "Sign in"), "activate", None, None, p) is None   # disabled
    provider = _input(_adb(start="contact_editor"))
    p = provider.perceive(_env())
    assert provider.ground(Intention(0, "navigate", "Phone"), "activate", None, None, p) is None   # field and menu
    assert provider.ground(Intention(0, "navigate", "SAVE"), "press_key", None, {"key": "Control+a"}, p) is None
    assert provider.ground(Intention(0, "navigate", "SAVE"), "enter_text", None, "x", p) is None
    provider = _input(_adb())
    p = provider.perceive(_env())
    scroll = next(e for e in p.entities if e.role == "scrollview")
    swipe = provider.ground(Intention(0, "discover", "the list"), "read", scroll.h, None, p)
    assert swipe.kind == "touch_swipe" and swipe.args["y1"] > swipe.args["y2"]
    assert provider.ground(Intention(0, "discover", "Apps"), "read", None, None, p) is None   # a row does not scroll


def test_stop_halts_before_acting():
    adb = _adb()
    provider = _input(adb)
    op = provider.ground(Intention(0, "navigate", "Apps"), "activate", None, None, provider.perceive(_env()))
    assert provider.perform(op, _env(), stop=lambda: True).result == "not_performed"
    assert adb.state == "settings_home"


def test_screencap_for_the_vision_level():
    adb = _adb()
    assert _input(adb).capture(_env()) == PNG
    assert adb.log[-1] == ["screencap", "-p"]
    adb.state = "list_all_apps"
    with pytest.raises(mobile.AdbError):
        _input(adb).capture(_env())


def test_identity_and_verification_reads():
    adb = _adb(props={"ro.product.model": "Cuttlefish", "ro.build.version.release": "16",
                      "ro.build.version.sdk": "36"}, settings={"secure": {"default_input_method": "a.b/.Ime"}},
               packages=("com.android.settings", "com.mobilerun.portal"))
    device = mobile.MobileDevice(adb)
    assert device.identity() == {"serial": "fixture-0", "model": "Cuttlefish", "release": "16", "sdk": "36",
                                 "screen": [720, 1348]}
    assert device.keyboard() == "a.b/.Ime" and device.settings_get("system", "missing") is None
    assert device.packages("mobilerun") == ["com.mobilerun.portal"]
    device.set_keyboard("x.y/.Other")
    assert device.keyboard() == "x.y/.Other"
    with pytest.raises(ValueError):
        device.set_keyboard("x; reboot")
    with pytest.raises(ValueError):
        device.settings_get("vendor", "k")


def test_input_meets_the_contract():
    check_factory(mobile.MobileInput)
    p = _input(_adb()).perceive(_env())
    scroll = next(e for e in p.entities if e.role == "scrollview")
    seen = check_provider(_input(_adb()), _env(), ground_cases=[
        (Intention(0, "navigate", "Apps"), "activate", None, None),
        (Intention(1, "discover", "the list"), "read", scroll.h, None),
        (Intention(2, "navigate", "back"), "press_key", None, {"key": "Escape"}),
        (Intention(3, "navigate", "nothing here"), "activate", None, None),
        (Intention(4, "navigate", "Apps"), "activate", _named(p, "Apps, Recent apps, default apps").h, None)])
    assert seen["available"] is None and len(seen["operations"]) == 4
    assert all(e.result == "performed" for e in seen["effects"]), seen["effects"]


# ---- the closed command set ---------------------------------------------------------------------------------------

def test_command_set_is_closed_and_typed():
    assert mobile.command("start com.android.contacts")["argv"] == (
        "am", "start", "-W", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", CONTACTS)
    assert mobile.command("stop com.android.contacts")["argv"] == ("am", "force-stop", CONTACTS)
    insert = mobile.command("content insert content://com.android.contacts/raw_contacts account_name:n: "
                            "account_type:n:")
    assert insert["writes"] and insert["risk"] == "persistent" and insert["uri"] == \
        "content://com.android.contacts/raw_contacts"
    assert mobile.command("settings get secure default_input_method")["risk"] == "observe"
    assert mobile.command("intent android.intent.action.INSERT vnd.android.cursor.dir/contact "
                          "com.android.contacts")["package"] == CONTACTS
    for bad in ("rm -rf /", "start com.android.contacts; reboot", "settings put vendor x 1", "settings put secure "
                "k 'a b'", "content query http://example.com/x", "intent android.intent.action.CALL tel/x a.b",
                "content insert content://a.b/c bad", "start", "", None, "packages extra", "focus now",
                "start 'unterminated"):
        assert mobile.command(bad) is None, bad
    for name in mobile.COMMANDS:
        assert name.split()[0] in ("start", "stop", "intent", "settings", "content", "packages", "focus")


def test_cli_grounds_with_targets_and_risk_facts_and_performs():
    adb = _adb()
    cli = mobile.MobileCli({"adb_runner": adb})
    p = _input(adb).perceive(_env())
    text = "content insert content://com.android.contacts/raw_contacts account_name:n: account_type:n:"
    op = cli.ground(Intention(0, "create", "a contact", {"cmd": text}), "run", None, {"param": "cmd"}, p)
    assert op.kind == "run" and op.level == "cli"
    assert op.targets == (levels.Target("argv", op.args["argv"] and tuple(op.args["argv"])),
                          levels.Target("url", "content://com.android.contacts/raw_contacts"))
    assert op.args["surface"] == "content" and op.args["writes"] is True and op.args["risk"] == "persistent"
    assert cli.perform(op, _env(), stop=lambda: False).result == "performed"
    rows = mobile.MobileDevice(adb).content_rows("content://com.android.contacts/raw_contacts",
                                                 ("account_name", "account_type"))
    assert rows == [{"account_name": "", "account_type": ""}]
    start = cli.ground(Intention(1, "navigate", "contacts"), "run", None, "start com.android.contacts", p)
    assert levels.Target("package", CONTACTS) in start.targets
    assert cli.perform(start, _env(), stop=lambda: False).result == "performed" and adb.state == "contact_editor"
    assert cli.ground(Intention(2, "navigate", "x"), "run", None, "reboot", p) is None
    assert cli.ground(Intention(2, "navigate", "x"), "activate", None, "start a.b", p) is None


def test_cli_refuses_an_argv_outside_the_set_at_perform():
    adb = _adb()
    cli = mobile.MobileCli({"adb_runner": adb})
    p = _input(adb).perceive(_env())
    op = cli.ground(Intention(0, "navigate", "x"), "run", None, "packages", p)
    for argv in (["reboot"], ["pm", "list", "packages", ";", "reboot"], ["pm", "uninstall", "a.b"], "pm"):
        tampered = dataclasses.replace(op, args={**op.args, "argv": argv})
        assert cli.perform(tampered, _env(), stop=lambda: False).result == "not_performed", argv
    assert not any(a[:1] == ["reboot"] or a[:2] == ["pm", "uninstall"] for a in adb.log)


def test_cli_meets_the_contract():
    check_factory(mobile.MobileCli)
    adb = _adb(packages=(SETTINGS,))
    seen = check_provider(mobile.MobileCli({"adb_runner": adb}), _env(), ground_cases=[
        (Intention(0, "verify", "packages"), "run", None, "packages"),
        (Intention(1, "verify", "focus"), "run", None, "focus"),
        (Intention(2, "verify", "nothing"), "run", None, "uptime")])
    assert len(seen["operations"]) == 2 and all(e.result == "performed" for e in seen["effects"])
    assert "package:com.android.settings" in seen["effects"][0].facts["output"]


# ---- adb itself: argv, environment, the loopback rule ------------------------------------------------------------

class Recorder:
    def __init__(self, out=b"", code=0, err=b""):
        self.calls, self.out, self.code, self.err = [], out, code, err

    def __call__(self, argv, env, timeout):
        self.calls.append((argv, env, timeout))
        return self.code, self.out, self.err


def test_adb_argv_and_environment():
    run = Recorder(b"ok\n")
    runner = mobile.AdbRunner("/opt/sdk/platform-tools/adb", "127.0.0.1:6520", port=5037, home="/tmp/adb-home",
                              run=run)
    assert runner.shell(["input", "text", "a b;reboot"]) == "ok\n"
    argv, env, timeout = run.calls[-1]
    assert argv == ["/opt/sdk/platform-tools/adb", "-H", "127.0.0.1", "-P", "5037", "-s", "127.0.0.1:6520",
                    "shell", "input text 'a b;reboot'"]
    assert env == {"PATH": "/usr/bin:/bin", "HOME": "/tmp/adb-home", "LANG": "C.UTF-8", "TMPDIR": "/tmp",
                   "ADB_MDNS": "0", "ADB_USB": "0", "ADB_MDNS_AUTO_CONNECT": "0"}
    assert timeout == mobile.TIMEOUT and "-a" not in argv
    runner.exec_out(["screencap", "-p"])
    assert run.calls[-1][0][-2:] == ["exec-out", "screencap -p"]
    run.out = b"List of devices attached\n127.0.0.1:6520\tdevice\nemulator-5554\toffline\n\n"
    assert runner.devices() == ["127.0.0.1:6520"] and "-s" not in run.calls[-1][0]
    runner.connect()
    assert run.calls[-1][0] == ["/opt/sdk/platform-tools/adb", "-H", "127.0.0.1", "-P", "5037", "connect",
                                "127.0.0.1:6520"]
    for call in run.calls:
        assert "-a" not in call[0] and call[1]["ADB_MDNS"] == "0" and call[1]["ADB_USB"] == "0"


def test_adb_failures_are_effect_words():
    runner = mobile.AdbRunner("/opt/adb", "127.0.0.1:6520", run=Recorder(code=1, err=b"error: device offline"))
    with pytest.raises(mobile.AdbError) as raised:
        runner.shell(["true"])
    assert raised.value.word == "detached"
    runner = mobile.AdbRunner("/opt/adb", "127.0.0.1:6520", run=Recorder(code=255, err=b"boom"))
    with pytest.raises(mobile.AdbError) as raised:
        runner.shell(["true"])
    assert raised.value.word == "exit_nonzero"
    for bad in (("adb", "127.0.0.1:1"), ("/opt/adb; rm", "127.0.0.1:1"), ("/opt/adb", "a b"), ("/opt/adb", "")):
        with pytest.raises(ValueError):
            mobile.AdbRunner(*bad)
    with pytest.raises(ValueError):
        mobile.AdbRunner("/opt/adb", "127.0.0.1:1", port=0)


def test_serial_must_be_loopback_unless_enrolled():
    for serial in ("127.0.0.1:6520", "localhost:5555"):
        assert mobile.serial_reason(serial) is None
    for serial in ("192.168.1.20:5555", "10.0.0.2:5555", "emulator-5554", "R58M123ABC", "127.0.0.1:0",
                   "127.0.0.1:70000", "127.0.0.2:5555", "localhost.evil:5555"):
        reason = mobile.serial_reason(serial)
        assert reason == mobile.NOT_LOOPBACK.format(serial=serial), serial
        assert "enrolling a real phone is not built" in reason
        assert mobile.serial_reason(serial, {"enrolled_device": 1}) is None
    assert mobile.serial_reason(None) == mobile.NO_SERIAL
    assert mobile.serial_reason("a;b") == mobile.NO_SERIAL
    assert mobile.serial_reason("192.168.1.20:5555", {"enrolled_device": True}) is not None
    runner = mobile.AdbRunner("/opt/adb", "192.168.1.20:5555", run=Recorder())
    with pytest.raises(mobile.AdbError):
        runner.connect()
    assert runner._run.calls == []


def test_unavailable_without_adb(monkeypatch, tmp_path):
    def no_lookup(*a, **k):
        raise AssertionError("adb is never looked up on PATH")
    monkeypatch.setattr(shutil, "which", no_lookup)
    provider = mobile.MobileInput({"mobile_serial": "127.0.0.1:6520"})
    assert provider.available(_env(serial=None)) == mobile.NO_ADB
    for adb in ("adb", str(tmp_path / "missing" / "adb"), "/opt/adb;x"):
        assert mobile.MobileInput({"adb": adb}).available(_env("127.0.0.1:6520")) == mobile.NO_ADB
    plain = tmp_path / "adb"
    plain.write_text("not executable")
    assert mobile.MobileInput({"adb": str(plain)}).available(_env("127.0.0.1:6520")) == mobile.NO_ADB
    assert mobile.MobileInput({"adb": str(plain)}).available(_env("192.168.1.2:5555")).startswith("the phone 192")
    assert mobile.MobileInput({}).available(_env(serial=None)) == mobile.NO_SERIAL
    with pytest.raises(LookupError):
        mobile.MobileInput({}).perceive(_env(serial=None))
    other = Environment("desktop", "desktop:ng_1", "home", "ng_1", None, {})
    assert "mobile environments only" in mobile.MobileInput({}).available(other)


def test_unavailable_when_the_phone_is_not_connected():
    class Gone(mobile.FixtureAdb):
        def devices(self, timeout=None):
            return []

    class Silent(mobile.FixtureAdb):
        def devices(self, timeout=None):
            raise mobile.AdbError("timeout")
    states = {"s": {"xml": _xml("settings_home"), "package": SETTINGS, "activity": "A"}}
    assert _input(Gone(states, {}, start="s")).available(_env()) == mobile.NOT_CONNECTED.format(serial="fixture-0")
    assert _input(Silent(states, {}, start="s")).available(_env()) == mobile.NO_ANSWER.format(word="timeout")
    assert _input(_adb()).available(_env()) is None


def test_a_real_runner_is_built_from_configured_paths_only(tmp_path):
    adb = tmp_path / "adb"
    adb.write_text("#!/bin/sh\nexit 0\n")
    adb.chmod(0o755)
    device, reason = mobile.device_for({"adb": str(adb), "adb_port": 5038, "adb_home": str(tmp_path / "h")},
                                       _env("127.0.0.1:6520"))
    assert reason is None and isinstance(device.runner, mobile.AdbRunner)
    assert device.runner.argv("devices", device=False) == [str(adb), "-H", "127.0.0.1", "-P", "5038", "devices"]
    assert device.runner.environ()["HOME"] == str(tmp_path / "h")
    device, reason = mobile.device_for({"adb": str(adb)}, _env("192.168.0.9:5555"))
    assert device is None and "not on this machine's loopback" in reason


def test_mobile_is_registered():
    assert "levels.mobile" in levels.PROVIDER_MODULES
    factories = levels.providers()
    assert mobile.MobileInput in factories and mobile.MobileCli in factories


# ---- an evaluator family E world ----------------------------------------------------------------------------------

class WorldAdb:
    """A runner bound to a family E world's public `shell(argv)`; its refusals become adb failures."""

    def __init__(self, world, serial):
        self.world, self.serial = world, serial

    def shell(self, argv, timeout=None):
        try:
            return self.world.shell(argv)
        except phone.PhoneError as error:
            raise mobile.AdbError("exit_nonzero", str(error)) from None

    def exec_out(self, argv, timeout=None):
        raise mobile.AdbError("exit_nonzero", "the world has no screen image")

    def devices(self, timeout=None):
        return [self.serial]


def _world_env(world):
    spec = world.grant_spec()[0]
    assert spec["environment"] == "mobile" and spec["scope_kind"] == "android_package"
    return Environment("mobile", "mobile:ng_1", spec["device"], "ng_1", None, {"serial": spec["serial"]}), spec


def _dump_node(world, attr, value):
    out = world.shell(["uiautomator", "dump", "/dev/tty"])
    root = ET.fromstring(out[:out.rindex("</hierarchy>") + len("</hierarchy>")])
    return next(n for n in root.iter("node") if n.get(attr) == value)


def test_acts_on_a_family_e_world_settings():
    with phone.PhoneWorld(12, app="settings", theme="device", skin="standard") as world:
        env, spec = _world_env(world)
        provider = mobile.MobileInput({"adb_runner": WorldAdb(world, spec["serial"])})
        assert provider.available(env) is None
        p = provider.perceive(env)
        assert p.facts["package"] == spec["scope"] and p.facts["screen"] == [phone.WIDTH, phone.HEIGHT]
        field = _named(p, "Device name", "textbox")
        op = provider.ground(Intention(0, "edit", "Device name", {"name": "kitchen phone"}), "enter_text", None,
                             {"param": "name"}, p)
        assert op.targets == (levels.Target("package", spec["scope"]),) and op.args["clear"] == len(field.value)
        assert provider.perform(op, env, stop=lambda: False).result == "performed"
        assert _dump_node(world, "hint", "Device name").get("text") == "kitchen phone"   # read back by the dump
        assert _named(provider.perceive(env), "Device name").value == "kitchen phone"
        toggle = provider.ground(Intention(1, "edit", "Automatic updates"), "toggle", None, None,
                                 provider.perceive(env))
        assert toggle.kind == "touch_tap"
        assert provider.perform(toggle, env, stop=lambda: False).result == "performed"
        assert _dump_node(world, "text", "Automatic updates").get("checked") == "false"


def test_acts_on_a_family_e_world_contacts():
    with phone.PhoneWorld(12, app="contacts", theme="contacts", skin="standard") as world:
        env, spec = _world_env(world)
        provider = mobile.MobileInput({"adb_runner": WorldAdb(world, spec["serial"])})
        p = provider.perceive(env)
        first = next(e for e in p.entities if e.role == "listitem")
        before = world.shell(["uiautomator", "dump", "/dev/tty"])
        op = provider.ground(Intention(0, "navigate", first.name), "activate", None, None, p)
        assert provider.perform(op, env, stop=lambda: False).result == "performed"
        assert world.shell(["uiautomator", "dump", "/dev/tty"]) != before
        back = provider.ground(Intention(1, "navigate", "back"), "press_key", None, {"key": "Escape"},
                               provider.perceive(env))
        assert provider.perform(back, env, stop=lambda: False).result == "performed"
        assert world.shell(["uiautomator", "dump", "/dev/tty"]) == before
