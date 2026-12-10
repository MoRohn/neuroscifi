"""Appium as the `mobile` environment's element-action organ (NERVOUS SPEC section 9.8; the phone tooling report's
owner table: element-level actions are Appium with the UiAutomator2 driver, whose further value is the same W3C
interface for iOS on a Mac).

- A local Appium server on loopback only (`appium_url`, default DEFAULT_URL; any other host is refused), reached
  through the Appium Python client (the `nervous-mobile` extra). The import is guarded: without the extra this module
  still imports and `available()` says NO_CLIENT. The organ never starts the server: NO_SERVER when nothing answers
  `GET /status`.
- One session per organ (that is, per task and environment), created on first use and reused (a session costs about
  3.4 s), ended by `close`. Capabilities: `android_capabilities(serial)`. The phone's serial passes the mobile level's
  rule (loopback, or the enrolled-device marker).
- iOS: `IOS_CAPABILITIES` (XCUITest) is declared for a Mac. An environment whose `detail["platform"]` is `ios` gets
  IOS_REASON: declared, not verified on this machine.
- `perceive`: the session's page source through the mobile level's parser and builder (the same roles, names, states,
  boxes and handles as a uiautomator dump); `package` and `activity` from the session.
- `ground` (activate, toggle, choose -> `click`; enter_text -> `set_text`; read -> `read`) picks one entity as the
  mobile level does (refuse, don't guess) and gives it a locator read from the page it was perceived on: its
  content-desc (`accessibility id`) when no other element has it, else its resource-id when unique, else class and
  text by XPath when unique, else its box centre (`bounds`: a tap at those coordinates).
- `perform` checks first that the session's current package is the operation's package target (else
  `not_performed`, `refused = out_of_scope`), finds the element with an implicit wait of WAIT seconds, and clicks,
  or clears and types. Errors map to EFFECT_ERRORS: no such element -> not_found, a timeout -> timeout, any other
  WebDriver error -> refused_by_server, a lost session -> detached.
- Tests inject the session through the context key `appium_driver` (a fake with page_source, current_package,
  current_activity, find_element, implicitly_wait, tap, quit) and the server check through `appium_status`.
"""

from __future__ import annotations

import http.client
import time
from urllib.parse import urlsplit

from .. import percept, predicates
from ..levels import Effect, Operation, Target
from ..levels import mobile

DEFAULT_URL = "http://127.0.0.1:4723"
WAIT = 5.0
STATUS_TIMEOUT = 3.0
NO_CLIENT = "the Appium Python client is not installed (the nervous-mobile extra: Appium-Python-Client)"
NO_SERVER = "no Appium server answers on {url}"
NOT_LOOPBACK = "the Appium server must be on this machine's loopback (127.0.0.1 or localhost)"
IOS_REASON = ("iOS through Appium's XCUITest driver is declared, not verified on this machine: it needs a Mac with "
              "Xcode, Appium and its XCUITest driver")
IOS_CAPABILITIES = {"platformName": "iOS", "appium:automationName": "XCUITest", "appium:udid": "<the device's udid>",
                    "appium:bundleId": "<the granted app's bundle id>", "appium:noReset": True,
                    "appium:newCommandTimeout": 300, "appium:wdaLaunchTimeout": 120000}
KINDS = {"activate": "click", "toggle": "click", "choose": "click", "enter_text": "set_text", "read": "read"}


def android_capabilities(serial: str) -> dict:
    """The session's capabilities on Android (UiAutomator2), as the phone tooling probes ran them."""
    return {"platformName": "Android", "appium:automationName": "UiAutomator2", "appium:udid": serial,
            "appium:noReset": True, "appium:newCommandTimeout": 300, "appium:skipLogcatCapture": True,
            "appium:disableWindowAnimation": True, "appium:uiautomator2ServerLaunchTimeout": 120000,
            "appium:adbExecTimeout": 60000}


def _client():
    """(webdriver, UiAutomator2Options, AppiumBy, selenium exceptions) or None when the extra is absent."""
    try:
        from appium import webdriver
        from appium.options.android import UiAutomator2Options
        from appium.webdriver.common.appiumby import AppiumBy
        from selenium.common import exceptions
    except ImportError:
        return None
    return webdriver, UiAutomator2Options, AppiumBy, exceptions


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def loopback_url(url) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost") and parts.port is not None \
            and not parts.username and not parts.password
    except (TypeError, ValueError):
        return False


def server_answers(url: str) -> bool:
    """Whether `GET <url>/status` answers 200 (loopback only)."""
    if not loopback_url(url):
        return False
    parts = urlsplit(url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=STATUS_TIMEOUT)
    try:
        conn.request("GET", parts.path.rstrip("/") + "/status")
        return conn.getresponse().status == 200
    except OSError:
        return False
    finally:
        conn.close()


def xpath_literal(text: str) -> str | None:
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    return None


class AppiumStructure:
    """The `structure` level in a `mobile` environment: element actions through a local Appium session."""
    level = "structure"
    environments = ("mobile",)

    def __init__(self, context=None):
        self._context = context
        self._driver = None
        self._nodes: dict = {}
        self._digest = None

    def _url(self) -> str:
        return _opt(self._context, "appium_url", DEFAULT_URL)

    def _serial(self, env):
        return (env.detail or {}).get("serial") or _opt(self._context, "mobile_serial")

    def available(self, env) -> str | None:
        try:
            if env.kind != "mobile":
                return "Appium acts in mobile environments only"
            if (env.detail or {}).get("platform") == "ios":
                return IOS_REASON
            if not loopback_url(self._url()):
                return NOT_LOOPBACK
            if _opt(self._context, "appium_driver") is None:
                reason = mobile.serial_reason(self._serial(env), env.detail)
                if reason is not None:
                    return reason
                if _client() is None:
                    return NO_CLIENT
            status = _opt(self._context, "appium_status", server_answers)
            if not status(self._url()):
                return NO_SERVER.format(url=self._url())
            return None
        except Exception as error:                 # available never raises
            return f"Appium cannot be checked here ({type(error).__name__})"

    def _session(self, env):
        if self._driver is not None:
            return self._driver
        injected = _opt(self._context, "appium_driver")
        if injected is not None:
            self._driver = injected
            return injected
        serial = self._serial(env)
        reason = mobile.serial_reason(serial, env.detail)
        if reason is not None:
            raise LookupError(reason)
        if not loopback_url(self._url()):
            raise LookupError(NOT_LOOPBACK)
        client = _client()
        if client is None:
            raise LookupError(NO_CLIENT)
        webdriver, options, _by, _exc = client
        self._driver = webdriver.Remote(self._url(), options=options().load_capabilities(android_capabilities(serial)))
        return self._driver

    def perceive(self, env) -> percept.Percept:
        started = time.monotonic()
        driver = self._session(env)
        root, screen = mobile.nodes_from_xml(driver.page_source)
        items, cut = mobile.describe(root) if root is not None else ([], False)
        facts = {"package": driver.current_package or None, "activity": driver.current_activity or None,
                 "screen": screen}
        clock = _opt(self._context, "clock")
        at = float(clock()) if callable(clock) else time.time()
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        p = mobile.build(env, items, facts, at=at, ms=int((time.monotonic() - started) * 1000),
                         secrets=tuple(values or ()), cut=cut)
        self._nodes = {percept.handle("mobile", it["path"]): it["node"] for it in items}
        self._digest = p.digest
        return p

    def _locator(self, h, entity) -> dict:
        node = self._nodes.get(h) if self._digest is not None else None
        x, y = entity.box[0] + entity.box[2] // 2, entity.box[1] + entity.box[3] // 2
        if node is not None:
            nodes = list(self._nodes.values())
            if node["desc"] and sum(n["desc"] == node["desc"] for n in nodes) == 1:
                return {"by": "accessibility id", "locator": node["desc"], "x": x, "y": y}
            if node["rid"] and sum(n["rid"] == node["rid"] for n in nodes) == 1:
                return {"by": "id", "locator": node["rid"], "x": x, "y": y}
            literal = xpath_literal(node["text"]) if node["text"] and not node["password"] else None
            if literal and node["cls"] and sum(n["text"] == node["text"] and n["cls"] == node["cls"]
                                               for n in nodes) == 1:
                return {"by": "xpath", "locator": f"//{node['cls']}[@text={literal}]", "x": x, "y": y}
        return {"by": "bounds", "locator": None, "x": x, "y": y}

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "mobile" or how not in KINDS:
            return None
        package = p.facts.get("package")
        if not isinstance(package, str) or not mobile.PACKAGE.fullmatch(package) or p.digest != self._digest:
            return None
        affordances = {a.h: a for a in p.affordances}
        able = {e.h for e in p.entities
                if how in mobile.hows_of(e, affordances.get(e.h))
                and "structure" in affordances[e.h].levels}
        entity = mobile.pick(p, intention, how, target, able)
        if entity is None:
            return None
        args = {"package": package, "handle": entity.h, "role": entity.role, "name": (entity.name or "")[:200],
                **self._locator(entity.h, entity)}
        source, ref, literal, preds = "none", None, None, []
        try:
            if how == "enter_text":
                got = mobile.value_source(value, intention, p)
                if got is None or got[0] not in ("param", "secret", "entity", "text"):
                    return None
                source, ref, literal = got
                if args["by"] == "bounds":
                    return None                       # typing needs the element itself
                if source in ("param", "entity"):
                    args["value"] = literal
                if source != "secret":
                    preds.append({"p": "value_equals", "target": {"h": entity.h}, "value": literal})
            elif value is not None:
                return None
            if how == "toggle" and "checked" not in entity.states:
                preds.append({"p": "state_has", "target": {"h": entity.h}, "state": "checked"})
            return Operation(KINDS[how], self.level, intention.verb, how, intention.i, (Target("package", package),),
                             args, source, ref, target=entity.h,
                             predicates=tuple(predicates.parse(x, literal=True) for x in preds),
                             idempotent=KINDS[how] in ("read", "set_text"))
        except (ValueError, predicates.PredicateError):
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop() or op.level != self.level or op.kind not in ("click", "set_text", "read"):
            return Effect("not_performed", None, 0)
        package = next((t.value for t in op.targets if t.kind == "package"), None)
        value = None
        if op.kind == "set_text":
            if op.value_source == "secret":
                resolve = _opt(self._context, "secret")
                value = resolve(op.value_ref) if callable(resolve) else None
            elif op.value_source in ("param", "entity"):
                value = op.args.get("value")
            elif op.value_source == "text":
                value = op.value_ref
            if not isinstance(value, str):
                return Effect("error", "not_found", ms(), {"value": "unavailable"})
        client = _client()
        exceptions = client[3] if client is not None else None
        try:
            driver = self._session(env)
            current = driver.current_package
            if package is None or current != package:
                return Effect("not_performed", None, ms(), {"refused": "out_of_scope", "package": current})
            if op.kind == "read":
                return Effect("performed", None, ms(), {"package": package})
            a = op.args
            if a.get("by") == "bounds":
                if op.kind != "click":
                    return Effect("error", "not_found", ms(), {"package": package})
                driver.tap([(int(a["x"]), int(a["y"]))])
                return Effect("performed", None, ms(), {"package": package, "by": "bounds"})
            driver.implicitly_wait(WAIT)
            element = driver.find_element(a["by"], a["locator"])
            if op.kind == "click":
                element.click()
            else:
                element.clear()
                element.send_keys(value)
            return Effect("performed", None, ms(), {"package": package, "by": a["by"]})
        except LookupError as error:
            return Effect("error", "detached", ms(), {"reason": str(error)})
        except Exception as error:
            return Effect("error", _word(error, exceptions), ms(), {"package": package})

    def close(self) -> None:
        driver, self._driver = self._driver, None
        self._nodes, self._digest = {}, None
        if driver is not None and _opt(self._context, "appium_driver") is None:
            try:
                driver.quit()
            except Exception:                      # the session may be gone already
                pass


def _word(error, exceptions) -> str:
    """The EFFECT_ERRORS word of an exception from the client (by class name when the client is a fake)."""
    name = type(error).__name__
    if exceptions is not None:
        if isinstance(error, exceptions.NoSuchElementException):
            return "not_found"
        if isinstance(error, exceptions.TimeoutException):
            return "timeout"
        if isinstance(error, (exceptions.InvalidSessionIdException, exceptions.NoSuchWindowException)):
            return "detached"
        if isinstance(error, exceptions.WebDriverException):
            return "refused_by_server"
    return {"NoSuchElementException": "not_found", "TimeoutException": "timeout",
            "InvalidSessionIdException": "detached"}.get(name, "crashed")


PROVIDERS = [AppiumStructure]

__all__ = ["AppiumStructure", "DEFAULT_URL", "IOS_CAPABILITIES", "IOS_REASON", "NO_CLIENT", "NO_SERVER",
           "NOT_LOOPBACK", "PROVIDERS", "android_capabilities", "loopback_url", "server_answers", "xpath_literal"]
