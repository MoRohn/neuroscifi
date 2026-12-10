"""The Mobilerun Portal as the `mobile` environment's structure organ (NERVOUS SPEC section 9.8; the phone tooling
report's owner table: perception of structure is the Portal, through `mobilerun-core-local` only).

- Only `mobilerun_core_local`'s device layer (`AndroidDriver`) is used, never the `mobilerun` package with its agent
  and its PostHog telemetry. The telemetry switches are set off anyway (TELEMETRY_ENV) before the import, and adb is
  pinned for the library (`pin_environment`, before the import): ADBUTILS_ADB_PATH is the configured adb
  (async_adbutils otherwise looks adb up on PATH), the server is 127.0.0.1 on the configured port, and ADB_ENV (mDNS
  and USB off) is set for a server it would start. These are set in this process's environment. The import is guarded: without the
  `nervous-mobile` extra this module still imports and `available()` says NO_EXTRA.
- `available(env)` names the first missing piece: the extra (NO_EXTRA), the phone (the mobile level's reasons:
  serial, adb, connection), the Portal app on the phone (NO_PORTAL), its accessibility service (NO_SERVICE). The
  checks of the phone go through the mobile level's adb runner, not through the Portal.
- `perceive`: the Portal's unfiltered tree (`get_ui_tree(filter=False)`, the content provider `state_full`) turned
  into a percept by the mobile level's builder (`nodes_from_portal`, `describe`, `build`; a password field's text is
  never copied); `package` and `activity` from `dumpsys window` over adb (the Portal's own phone_state when no adb
  runner is there), `screen` from the Portal's device context.
- It perceives only: `ground` gives a `read` operation and nothing else, since element actions belong to the Appium
  organ and raw input to the mobile level (one owner per responsibility).
- The keyboard: `AndroidDriver.connect()` switches the phone's input method to the Portal keyboard. The organ reads
  the input method before connecting and sets it back right after (and again at `close`), so the phone keeps the
  keyboard it had.
- Tests inject the Portal through the context key `portal` (an object with `async get_ui_tree(filter)`), and the
  phone through `adb_runner` (the mobile level's FixtureAdb).
"""

from __future__ import annotations

import asyncio
import os
import time

from .. import percept
from ..levels import Effect, Operation, Target
from ..levels import mobile

TIMEOUT = 30.0
PORTAL_PACKAGE = "com.mobilerun.portal"
PORTAL_SERVICE = "com.mobilerun.portal/com.mobilerun.portal.service.MobilerunAccessibilityService"
TELEMETRY_ENV = (("MOBILERUN_TELEMETRY_ENABLED", "false"), ("DROIDRUN_TELEMETRY_ENABLED", "false"),
                 ("DO_NOT_TRACK", "1"))
NO_EXTRA = ("Mobilerun's device layer is not installed (the nervous-mobile extra: mobilerun-core-local); the phone "
            "level reads the screen through uiautomator instead")
NO_PORTAL = "the Mobilerun Portal app is not on the phone"
NO_SERVICE = "the Mobilerun Portal's accessibility service is not on"


def pin_environment(context=None) -> dict:
    """The process environment the library reads, set before it is imported (async_adbutils reads the server's host
    and port once, at import): telemetry off, and, when the context configures adb, its path, 127.0.0.1 and the
    port, with mDNS and USB off for a server it would start. Returns what it set."""
    values = dict(TELEMETRY_ENV)
    adb = _opt(context, "adb")
    if isinstance(adb, str) and mobile.SAFE_PATH.fullmatch(adb):
        values.update({"ADBUTILS_ADB_PATH": adb, "ANDROID_ADB_SERVER_HOST": "127.0.0.1",
                       "ANDROID_ADB_SERVER_PORT": str(_opt(context, "adb_port", mobile.DEFAULT_PORT)),
                       **dict(mobile.ADB_ENV)})
    os.environ.update(values)
    return values


def _core(context=None):
    """`mobilerun_core_local`, or None when the extra is absent; `pin_environment` runs first."""
    pin_environment(context)
    try:
        import mobilerun_core_local
    except ImportError:
        return None
    return mobilerun_core_local


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


class MobilerunStructure:
    """The `structure` level in a `mobile` environment, perceiving through the Mobilerun Portal."""
    level = "structure"
    environments = ("mobile",)

    def __init__(self, context=None):
        self._context = context
        self._loop = None
        self._portal = None
        self._device = None
        self._ime = None

    def _secrets(self):
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        return tuple(values or ())

    def available(self, env) -> str | None:
        try:
            if env.kind != "mobile":
                return "the Mobilerun Portal reads mobile environments only"
            if _opt(self._context, "portal") is None and _core(self._context) is None:
                return NO_EXTRA
            device, reason = mobile.device_for(self._context, env)
            if device is None:
                return reason
            reason = mobile.connected_reason(device)
            if reason is not None:
                return reason
            if PORTAL_PACKAGE not in device.packages(PORTAL_PACKAGE):
                return NO_PORTAL
            services = device.settings_get("secure", "enabled_accessibility_services") or ""
            if PORTAL_SERVICE not in services.split(":"):
                return NO_SERVICE
            return None
        except Exception as error:               # available never raises
            return f"the Mobilerun Portal cannot be checked here ({type(error).__name__})"

    def _run(self, coro):
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
        return self._loop.run_until_complete(asyncio.wait_for(coro, TIMEOUT))

    def _connect(self, env):
        """(portal, device or None): the injected Portal, or AndroidDriver connected with the keyboard put back."""
        device, reason = mobile.device_for(self._context, env)
        injected = _opt(self._context, "portal")
        if injected is not None:
            return injected, device
        if self._portal is not None:
            return self._portal, self._device
        if device is None:
            raise LookupError(reason)
        core = _core(self._context)
        if core is None:
            raise LookupError(NO_EXTRA)
        runner = device.runner
        self._ime = device.keyboard()
        driver = core.AndroidDriver(serial=runner.serial, portal_mode="required")
        try:
            self._run(driver.connect())
        finally:
            self._restore(device)
        self._portal, self._device = driver, device
        return driver, device

    def _restore(self, device) -> None:
        """Put the phone's input method back when connecting changed it."""
        if device is None or not self._ime:
            return
        if device.keyboard() != self._ime:
            device.set_keyboard(self._ime)

    def perceive(self, env) -> percept.Percept:
        started = time.monotonic()
        portal, device = self._connect(env)
        state = self._run(portal.get_ui_tree(filter=False))
        if not isinstance(state, dict) or not isinstance(state.get("a11y_tree"), dict):
            raise LookupError("the Portal gave no accessibility tree")
        root = mobile.nodes_from_portal(state["a11y_tree"])
        items, cut = mobile.describe(root)
        bounds = (state.get("device_context") or {}).get("screen_bounds") or {}
        screen = (bounds["width"], bounds["height"]) if all(isinstance(bounds.get(k), int)
                                                             for k in ("width", "height")) else None
        if device is not None:
            facts = mobile.read_facts(device, screen)
        else:
            phone = state.get("phone_state") or {}
            facts = {"package": phone.get("packageName") or None, "activity": phone.get("activityName") or None,
                     "screen": screen}
        clock = _opt(self._context, "clock")
        at = float(clock()) if callable(clock) else time.time()
        return mobile.build(env, items, facts, at=at, ms=int((time.monotonic() - started) * 1000),
                            secrets=self._secrets(), cut=cut)

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "mobile" or how != "read" or value is not None:
            return None
        package = p.facts.get("package")
        if not isinstance(package, str) or not mobile.PACKAGE.fullmatch(package):
            return None
        if target is not None and p.entity(target) is None:
            return None
        try:
            return Operation("read", self.level, intention.verb, how, intention.i, (Target("package", package),),
                             {"package": package}, target=target, idempotent=True)
        except ValueError:
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop() or op.level != self.level or op.kind != "read":
            return Effect("not_performed", None, 0)
        try:
            p = self.perceive(env)
        except (LookupError, mobile.AdbError):
            return Effect("error", "detached", int((time.monotonic() - started) * 1000))
        except (TimeoutError, asyncio.TimeoutError):
            return Effect("error", "timeout", int((time.monotonic() - started) * 1000))
        return Effect("performed", None, int((time.monotonic() - started) * 1000),
                      {"package": p.facts.get("package"), "digest": p.digest})

    def close(self) -> None:
        try:
            self._restore(self._device)
        except Exception:                      # closing never raises; the phone may be gone
            pass
        if self._loop is not None:
            self._loop.close()
        self._loop = self._portal = self._device = None


PROVIDERS = [MobilerunStructure]

__all__ = ["MobilerunStructure", "NO_EXTRA", "NO_PORTAL", "NO_SERVICE", "PORTAL_PACKAGE", "PORTAL_SERVICE",
           "PROVIDERS", "TELEMETRY_ENV", "pin_environment"]
