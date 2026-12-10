"""The Mobilerun Portal organ (NERVOUS SPEC section 9.8): availability says what is missing, the Portal's tree becomes
the same percept as a dump, the keyboard is put back, telemetry is off and adb is pinned.

No test here imports `mobilerun_core_local` or starts adb: the Portal is a fake serving
`tests/nervous/fixtures/android/*.portal.json`, the phone is the mobile level's FixtureAdb, and the library is a fake
module put in place of the guarded import."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import levels
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import mobile
from neuroscifi.nervous.organs import mobilerun

FIX = Path(__file__).parent / "fixtures" / "android"
SETTINGS = "com.android.settings"
GBOARD = "com.android.inputmethod.latin/.LatinIME"
PORTAL_IME = "com.mobilerun.portal/.input.MobilerunKeyboardIME"
PINNED = ("MOBILERUN_TELEMETRY_ENABLED", "DROIDRUN_TELEMETRY_ENABLED", "DO_NOT_TRACK", "ADBUTILS_ADB_PATH",
          "ANDROID_ADB_SERVER_HOST", "ANDROID_ADB_SERVER_PORT", "ADB_MDNS", "ADB_USB", "ADB_MDNS_AUTO_CONNECT")


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    """The organ writes these into os.environ; monkeypatch puts the originals back after each test."""
    for key in PINNED:
        monkeypatch.delenv(key, raising=False)


class FakePortal:
    def __init__(self, screen="settings_home"):
        self.state = json.loads((FIX / f"{screen}.portal.json").read_text())
        self.calls = []

    async def get_ui_tree(self, filter=True):
        self.calls.append(filter)
        return self.state


def _adb(*, packages=("com.mobilerun.portal", SETTINGS), services=mobilerun.PORTAL_SERVICE):
    xml = (FIX / "settings_home.uiautomator.xml").read_text()
    return mobile.FixtureAdb({"s": {"xml": xml, "package": SETTINGS, "activity": "com.android.settings.Settings"}},
                             {}, start="s", serial="127.0.0.1:6520", packages=packages,
                             settings={"secure": {"enabled_accessibility_services": services,
                                                  "default_input_method": GBOARD}})


def _env():
    return Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {"serial": "127.0.0.1:6520"})


def test_perceives_the_portal_tree_like_a_dump():
    adb = _adb()
    portal = FakePortal()
    organ = mobilerun.MobilerunStructure({"portal": portal, "adb_runner": adb, "clock": lambda: 5.0})
    p = organ.perceive(_env())
    assert portal.calls == [False]                                         # the unfiltered tree
    assert p.facts == {"package": SETTINGS, "activity": "com.android.settings.Settings", "screen": [720, 1348]}
    names = {e.name for e in p.entities}
    assert {"Network & internet", "Apps", "Search Settings"} <= names
    row = next(e for e in p.entities if e.name and e.name.startswith("Apps, "))
    assert row.role == "listitem" and next(a for a in p.affordances if a.h == row.h).levels == ("input", "structure")


def test_without_adb_the_facts_come_from_the_portal():
    organ = mobilerun.MobilerunStructure({"portal": FakePortal(), "mobile_serial": None})
    env = Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {})
    p = organ.perceive(env)
    assert p.facts == {"package": SETTINGS, "screen": [720, 1348]}         # the Portal's activity name is empty


def test_a_password_field_from_the_portal_is_not_read():
    portal = FakePortal()
    portal.state = {"a11y_tree": {"className": "android.widget.FrameLayout", "boundsInScreen": {
        "left": 0, "top": 0, "right": 720, "bottom": 1348}, "children": [
        {"className": "android.widget.EditText", "text": "hunter2-secret", "hint": "Password", "isPassword": True,
         "isEditable": True, "isClickable": True, "isEnabled": True,
         "boundsInScreen": {"left": 10, "top": 10, "right": 300, "bottom": 80}}]},
        "phone_state": {"packageName": "org.example.login"}, "device_context": {}}
    p = mobilerun.MobilerunStructure({"portal": portal, "adb_runner": _adb()}).perceive(_env())
    field = next(e for e in p.entities if e.name == "Password")
    assert "secret" in field.states and field.value is None and "hunter2" not in json.dumps(p.to_json())


def test_available_names_what_is_missing(monkeypatch):
    monkeypatch.setattr(mobilerun, "_core", lambda context=None: None)
    assert mobilerun.MobilerunStructure({"adb_runner": _adb()}).available(_env()) == mobilerun.NO_EXTRA
    monkeypatch.setattr(mobilerun, "_core", lambda context=None: object())
    assert mobilerun.MobilerunStructure({"adb_runner": _adb(packages=(SETTINGS,))}).available(_env()) == \
        mobilerun.NO_PORTAL
    assert mobilerun.MobilerunStructure({"adb_runner": _adb(services="null")}).available(_env()) == \
        mobilerun.NO_SERVICE
    other = "com.example.reader/com.example.reader.Service"
    assert mobilerun.MobilerunStructure({"adb_runner": _adb(services=other)}).available(_env()) == \
        mobilerun.NO_SERVICE
    both = f"{other}:{mobilerun.PORTAL_SERVICE}"
    assert mobilerun.MobilerunStructure({"adb_runner": _adb(services=both)}).available(_env()) is None
    assert mobilerun.MobilerunStructure({}).available(_env()) == mobile.NO_ADB
    far = Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {"serial": "192.168.4.4:5555"})
    assert "not on this machine's loopback" in mobilerun.MobilerunStructure({}).available(far)

    class Gone(mobile.FixtureAdb):
        def devices(self, timeout=None):
            return []
    gone = Gone({"s": {"xml": "<hierarchy/>", "package": SETTINGS, "activity": "A"}}, {}, start="s",
                serial="127.0.0.1:6520")
    assert mobilerun.MobilerunStructure({"adb_runner": gone}).available(_env()) == \
        mobile.NOT_CONNECTED.format(serial="127.0.0.1:6520")


def test_available_without_the_extra_on_this_interpreter():
    """The product's interpreter has no `mobilerun_core_local` (the extra is optional), and the guarded import says
    so instead of failing."""
    try:
        import mobilerun_core_local  # noqa: F401
    except ImportError:
        assert mobilerun._core() is None
        assert mobilerun.MobilerunStructure({"adb_runner": _adb()}).available(_env()) == mobilerun.NO_EXTRA
    else:
        assert mobilerun._core() is not None


def test_connect_puts_the_keyboard_back_and_pins_adb(monkeypatch, tmp_path):
    adb = _adb()
    made = []

    class Driver:
        def __init__(self, serial, portal_mode):
            made.append((serial, portal_mode, {k: os.environ.get(k) for k in PINNED}))

        async def connect(self):
            adb.shell(["ime", "set", PORTAL_IME])                        # what AndroidDriver.connect does

        async def get_ui_tree(self, filter=True):
            return FakePortal().state

    class Core:
        AndroidDriver = Driver
    adb_path = tmp_path / "adb"
    monkeypatch.setattr(mobilerun, "_core", lambda context=None: (mobilerun.pin_environment(context), Core)[1])
    organ = mobilerun.MobilerunStructure({"adb_runner": adb, "adb": str(adb_path), "adb_port": 5039})
    organ.perceive(_env())
    organ.perceive(_env())
    assert len(made) == 1                                                 # one connection, reused
    serial, mode, environ = made[0]
    assert serial == "127.0.0.1:6520" and mode == "required"
    assert environ == {"MOBILERUN_TELEMETRY_ENABLED": "false", "DROIDRUN_TELEMETRY_ENABLED": "false",
                       "DO_NOT_TRACK": "1", "ADBUTILS_ADB_PATH": str(adb_path),
                       "ANDROID_ADB_SERVER_HOST": "127.0.0.1", "ANDROID_ADB_SERVER_PORT": "5039", "ADB_MDNS": "0",
                       "ADB_USB": "0", "ADB_MDNS_AUTO_CONNECT": "0"}
    assert mobile.MobileDevice(adb).keyboard() == GBOARD
    assert ["ime", "set", PORTAL_IME] in adb.log and adb.log[-1] != ["ime", "set", PORTAL_IME]
    adb.shell(["ime", "set", PORTAL_IME])                                 # changed again while in use
    organ.close()
    assert mobile.MobileDevice(adb).keyboard() == GBOARD
    organ.close()                                                         # closing twice is harmless


def test_telemetry_is_off_without_adb_configured():
    assert mobilerun.pin_environment({}) == {"MOBILERUN_TELEMETRY_ENABLED": "false",
                                             "DROIDRUN_TELEMETRY_ENABLED": "false", "DO_NOT_TRACK": "1"}
    assert os.environ["MOBILERUN_TELEMETRY_ENABLED"] == "false" and "ADBUTILS_ADB_PATH" not in os.environ
    assert "ADBUTILS_ADB_PATH" not in mobilerun.pin_environment({"adb": "adb"})   # a bare name is never pinned


def test_ground_reads_only():
    organ = mobilerun.MobilerunStructure({"portal": FakePortal(), "adb_runner": _adb()})
    p = organ.perceive(_env())
    op = organ.ground(Intention(0, "discover", "the screen"), "read", None, None, p)
    assert op.kind == "read" and op.targets == (levels.Target("package", SETTINGS),)
    for how in ("activate", "enter_text", "toggle", "run"):
        assert organ.ground(Intention(0, "navigate", "Apps"), how, None, None, p) is None
    assert organ.ground(Intention(0, "discover", "x"), "read", "0123456789ab", None, p) is None


def test_portal_timeouts_and_missing_trees_are_effect_words():
    class Slow:
        async def get_ui_tree(self, filter=True):
            raise asyncio.TimeoutError()

    class Broken:
        async def get_ui_tree(self, filter=True):
            return {"error": "Parse Error"}
    good = mobilerun.MobilerunStructure({"portal": FakePortal(), "adb_runner": _adb()})
    op = good.ground(Intention(0, "discover", "the screen"), "read", None, None, good.perceive(_env()))
    slow = mobilerun.MobilerunStructure({"portal": Slow(), "adb_runner": _adb()})
    assert slow.perform(op, _env(), stop=lambda: False).error == "timeout"
    broken = mobilerun.MobilerunStructure({"portal": Broken(), "adb_runner": _adb()})
    assert broken.perform(op, _env(), stop=lambda: False).error == "detached"
    for organ in (good, slow, broken):
        organ.close()


def test_mobilerun_meets_the_contract():
    check_factory(mobilerun.MobilerunStructure)
    organ = mobilerun.MobilerunStructure({"portal": FakePortal(), "adb_runner": _adb()})
    seen = check_provider(organ, _env(), ground_cases=[
        (Intention(0, "discover", "the screen"), "read", None, None),
        (Intention(1, "navigate", "Apps"), "activate", None, None)])
    assert seen["available"] is None and [o.kind for o in seen["operations"]] == ["read"]
    assert seen["effects"][0].result == "performed"
    assert seen["effects"][0].facts["digest"] == seen["percept"].digest


def test_mobilerun_is_registered():
    assert "organs.mobilerun" in levels.PROVIDER_MODULES
    assert mobilerun.MobilerunStructure in levels.providers()
