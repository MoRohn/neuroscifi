"""The Appium organ (NERVOUS SPEC section 9.8): loopback only, one reused session, locators from the page it perceived
(accessibility id, resource-id, class and text, bounds), the package check before acting, honest availability, and
the declared but unverified iOS capability set.

No test here reaches an Appium server: the session is a fake serving `tests/nervous/fixtures/android/*.appium.xml`."""
from __future__ import annotations

from pathlib import Path

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import levels
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.organs import appium

FIX = Path(__file__).parent / "fixtures" / "android"
SETTINGS, CONTACTS = "com.android.settings", "com.android.contacts"


class NoSuchElementException(Exception):
    pass


class TimeoutException(Exception):
    pass


class Element:
    def __init__(self, driver, by, locator):
        self.driver, self.by, self.locator = driver, by, locator

    def click(self):
        self.driver.log.append(("click", self.by, self.locator))

    def clear(self):
        self.driver.log.append(("clear", self.by, self.locator))

    def send_keys(self, text):
        self.driver.log.append(("send_keys", self.by, self.locator, text))


class Session:
    """A fake Appium session on one recorded screen."""

    def __init__(self, screen="settings_home", package=SETTINGS, missing=(), slow=()):
        self.page_source = (FIX / f"{screen}.appium.xml").read_text()
        self.current_package, self.current_activity = package, ".Main"
        self.missing, self.slow, self.log, self.quits = set(missing), set(slow), [], 0

    def implicitly_wait(self, seconds):
        self.log.append(("wait", seconds))

    def find_element(self, by, locator):
        if locator in self.missing:
            raise NoSuchElementException(locator)
        if locator in self.slow:
            raise TimeoutException(locator)
        self.log.append(("find", by, locator))
        return Element(self, by, locator)

    def tap(self, positions, duration=None):
        self.log.append(("tap", tuple(positions)))

    def quit(self):
        self.quits += 1


def _env(**detail):
    return Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {"serial": "127.0.0.1:6520", **detail})


def _organ(session, **ctx):
    return appium.AppiumStructure({"appium_driver": session, "appium_status": lambda url: True,
                                   "clock": lambda: 7.0, **ctx})


def _perceived(screen="settings_home", package=SETTINGS, **kw):
    session = Session(screen, package, **kw)
    organ = _organ(session)
    return session, organ, organ.perceive(_env())


def test_perceives_the_page_source_like_a_dump():
    _session, _organ_, p = _perceived()
    assert p.facts == {"package": SETTINGS, "activity": ".Main", "screen": [720, 1348]}
    assert {"Network & internet", "Apps", "Search Settings"} <= {e.name for e in p.entities}


def test_locator_order_accessibility_id_then_id_then_text_then_bounds():
    session, organ, p = _perceived("form_contact_editor", CONTACTS)
    cancel = organ.ground(Intention(0, "navigate", "Cancel"), "activate", None, None, p)
    assert (cancel.kind, cancel.args["by"], cancel.args["locator"]) == ("click", "accessibility id", "Cancel")
    save = organ.ground(Intention(1, "create", "SAVE"), "activate", None, None, p)
    assert (save.args["by"], save.args["locator"]) == ("id", "com.android.contacts:id/editor_menu_save_button")
    last = organ.ground(Intention(2, "create", "Last name", {"v": "Lovelace"}), "enter_text", None,
                        {"param": "v"}, p)
    assert (last.kind, last.args["by"], last.args["locator"]) == ("set_text", "xpath",
                                                                  '//android.widget.EditText[@text="Last name"]')
    assert last.predicates[0]["p"] == "value_equals" and last.args["value"] == "Lovelace"
    _s, organ, p = _perceived()
    row = organ.ground(Intention(0, "navigate", "Apps"), "activate", None, None, p)
    assert row.args["by"] == "bounds" and (row.args["x"], row.args["y"]) == (360, 585)


def test_click_type_and_bounds_tap():
    session, organ, p = _perceived("form_contact_editor", CONTACTS)
    for op in (organ.ground(Intention(0, "navigate", "Cancel"), "activate", None, None, p),
               organ.ground(Intention(1, "create", "Last name", {"v": "Lovelace"}), "enter_text", None,
                            {"param": "v"}, p)):
        assert organ.perform(op, _env(), stop=lambda: False).result == "performed"
    assert ("click", "accessibility id", "Cancel") in session.log
    xpath = '//android.widget.EditText[@text="Last name"]'
    assert session.log[-2:] == [("clear", "xpath", xpath), ("send_keys", "xpath", xpath, "Lovelace")]
    assert ("wait", appium.WAIT) in session.log
    session, organ, p = _perceived()
    op = organ.ground(Intention(0, "navigate", "Apps"), "activate", None, None, p)
    effect = organ.perform(op, _env(), stop=lambda: False)
    assert effect.result == "performed" and effect.facts["by"] == "bounds"
    assert session.log[-1] == ("tap", ((360, 585),))


def test_typing_needs_the_element_and_a_value():
    _s, organ, p = _perceived("form_contact_editor", CONTACTS)
    assert organ.ground(Intention(0, "create", "Cancel", {"v": "x"}), "enter_text", None, {"param": "v"}, p) is None
    assert organ.ground(Intention(0, "create", "Last name"), "enter_text", None, {"param": "absent"}, p) is None
    assert organ.ground(Intention(0, "create", "Cancel"), "activate", None, "x", p) is None


def test_secret_text_is_resolved_at_perform():
    session = Session("form_contact_editor", CONTACTS)
    organ = _organ(session, secret=lambda ref: "s3cret" if ref == "pin" else None)
    op = organ.ground(Intention(0, "create", "Phone"), "enter_text", None, {"secret": "pin"},
                      organ.perceive(_env()))
    assert op is not None and "s3cret" not in repr(op) and op.predicates == ()
    assert organ.perform(op, _env(), stop=lambda: False).result == "performed"
    assert session.log[-1][-1] == "s3cret"


def test_another_foreground_package_is_refused():
    session, organ, p = _perceived("form_contact_editor", CONTACTS)
    op = organ.ground(Intention(0, "navigate", "Cancel"), "activate", None, None, p)
    session.current_package = SETTINGS
    effect = organ.perform(op, _env(), stop=lambda: False)
    assert effect.result == "not_performed" and effect.facts == {"refused": "out_of_scope", "package": SETTINGS}
    assert not any(entry[0] == "click" for entry in session.log)


def test_errors_are_effect_words():
    session, organ, p = _perceived("form_contact_editor", CONTACTS, missing={"Cancel"},
                                   slow={"com.android.contacts:id/editor_menu_save_button"})
    cancel = organ.ground(Intention(0, "navigate", "Cancel"), "activate", None, None, p)
    save = organ.ground(Intention(1, "create", "SAVE"), "activate", None, None, p)
    assert organ.perform(cancel, _env(), stop=lambda: False).error == "not_found"
    assert organ.perform(save, _env(), stop=lambda: False).error == "timeout"
    assert organ.perform(save, _env(), stop=lambda: True).result == "not_performed"


def test_a_stale_percept_is_not_grounded():
    session, organ, p = _perceived("form_contact_editor", CONTACTS)
    session.page_source = (FIX / "dialog_permission.appium.xml").read_text()
    organ.perceive(_env())
    assert organ.ground(Intention(0, "navigate", "Cancel"), "activate", None, None, p) is None


def test_available_is_honest():
    env = _env()
    assert _organ(Session(), appium_url="http://192.168.1.9:4723").available(env) == appium.NOT_LOOPBACK
    assert _organ(Session(), appium_url="https://127.0.0.1:4723").available(env) == appium.NOT_LOOPBACK
    assert _organ(Session(), appium_status=lambda url: False).available(env) == \
        appium.NO_SERVER.format(url=appium.DEFAULT_URL)
    assert _organ(Session()).available(env) is None
    assert _organ(Session()).available(_env(platform="ios")) == appium.IOS_REASON
    assert "declared, not verified on this machine" in appium.IOS_REASON


def test_available_without_the_client_on_this_interpreter(monkeypatch):
    monkeypatch.setattr(appium, "_client", lambda: None)
    organ = appium.AppiumStructure({"appium_status": lambda url: True})
    assert organ.available(_env()) == appium.NO_CLIENT
    with pytest.raises(LookupError):
        organ.perceive(_env())


def test_a_far_phone_is_refused_before_a_session(monkeypatch):
    made = []
    monkeypatch.setattr(appium, "_client", lambda: (made.append(1), None)[1])
    organ = appium.AppiumStructure({"appium_status": lambda url: True})
    far = Environment("mobile", "mobile:ng_1", "home", "ng_1", None, {"serial": "10.1.1.1:5555"})
    assert "not on this machine's loopback" in organ.available(far)
    with pytest.raises(LookupError, match="loopback"):
        organ.perceive(far)


def test_the_session_is_created_once_with_android_capabilities(monkeypatch):
    created = []

    class Options:
        def load_capabilities(self, caps):
            self.caps = caps
            return self

    class WebDriver:
        @staticmethod
        def Remote(url, options):
            created.append((url, options.caps))
            return Session()
    monkeypatch.setattr(appium, "_client", lambda: (WebDriver, Options, None, None))
    organ = appium.AppiumStructure({"appium_status": lambda url: True})
    organ.perceive(_env())
    organ.perceive(_env())
    assert created == [("http://127.0.0.1:4723", appium.android_capabilities("127.0.0.1:6520"))]
    caps = created[0][1]
    assert caps["platformName"] == "Android" and caps["appium:automationName"] == "UiAutomator2"
    assert caps["appium:udid"] == "127.0.0.1:6520" and caps["appium:noReset"] is True
    session = organ._driver
    organ.close()
    assert session.quits == 1
    organ.close()


def test_an_injected_session_is_not_ended_by_close():
    session = Session()
    organ = _organ(session)
    organ.perceive(_env())
    organ.close()
    assert session.quits == 0


def test_ios_capabilities_are_declared():
    assert appium.IOS_CAPABILITIES["platformName"] == "iOS"
    assert appium.IOS_CAPABILITIES["appium:automationName"] == "XCUITest"


def test_loopback_urls_and_xpath_literals():
    assert appium.loopback_url("http://127.0.0.1:4723") and appium.loopback_url("http://localhost:4723/wd/hub")
    for url in ("http://0.0.0.0:4723", "http://127.0.0.1", "http://user:pw@127.0.0.1:4723", "ftp://127.0.0.1:1",
                "http://appium.local:4723", None):
        assert not appium.loopback_url(url), url
    assert not appium.server_answers("http://10.0.0.1:4723")
    assert appium.xpath_literal('say "hi"') == "'say \"hi\"'" and appium.xpath_literal("it's") == '"it\'s"'
    assert appium.xpath_literal("it's \"x\"") is None


def test_appium_meets_the_contract():
    check_factory(appium.AppiumStructure)
    session = Session("form_contact_editor", CONTACTS)
    organ = _organ(session)
    seen = check_provider(organ, _env(), ground_cases=[
        (Intention(0, "navigate", "Cancel"), "activate", None, None),
        (Intention(1, "create", "First name", {"v": "Ada"}), "enter_text", None, {"param": "v"}),
        (Intention(2, "discover", "the page"), "read", None, None),
        (Intention(3, "navigate", "nothing"), "activate", None, None)])
    assert seen["available"] is None and [o.kind for o in seen["operations"]] == ["click", "set_text"]
    assert all(e.result == "performed" for e in seen["effects"])


def test_appium_is_registered():
    assert "organs.appium" in levels.PROVIDER_MODULES
    assert appium.AppiumStructure in levels.providers()
