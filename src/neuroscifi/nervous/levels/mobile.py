"""Android through `adb` and `uiautomator dump`; the fixture runner (NERVOUS SPEC sections 9.1 and 9.7).

The `mobile` environment's native provider. One owner per responsibility (the phone tooling report): this module owns
the device facts, the fallback structure perception (`uiautomator dump`), raw input (taps, swipes, keys, text), app
lifecycle, intents and settings (`am`, `pm`, `settings`, `content`), the screencap the vision level reads, and the
verification reads, which always go through the adb command line, a different channel from the action they check.
Structure from the Mobilerun Portal is `organs/mobilerun.py`; element-level actions are `organs/appium.py`.

- Runner. Everything goes through a runner with `serial`, `shell(argv, timeout) -> str` (`adb -s S shell`),
  `exec_out(argv, timeout) -> bytes` and `devices(timeout) -> [serial in state "device"]`; a failure raises
  `AdbError` whose `word` is an EFFECT_ERRORS word. `AdbRunner` is the real one; `FixtureAdb` replays recorded dumps
  for tests; the evaluator binds any object with these methods. A runner is taken from the context key `adb_runner`;
  otherwise an `AdbRunner` is built from the context keys `adb` (the adb executable: an absolute path, configured,
  never looked up on PATH), `adb_home` (adb's HOME, where its key lives; default DEFAULT_ADB_HOME, the deploy's
  NSF_MOBILE_DATA/adb-home) and `adb_port` (the adb server's port on 127.0.0.1, default 5037).
- The phone is `env.detail["serial"]` (copied from the grant by whoever builds the Environment, as `live_session` is
  for the desktop), else the context key `mobile_serial` (the runner sets it, with `adb`, `adb_home` and `adb_port`,
  from `practice_phone()` while the practice phone runs: N17 D2). `available` asks whether an adb server listens
  with a plain connection first (`AdbRunner.server_reason`), so a check never starts one (N17 D3). A real runner refuses a serial that is not loopback
  (`127.0.0.1:<port>` or `localhost:<port>`) unless the environment carries the enrolled-device marker
  (`detail["enrolled_device"] == 1`); nothing writes that marker yet, because enrolling a real phone is not built,
  and the refusal (NOT_LOOPBACK) says so.
- adb runs as an argv list, never through a host shell: `[adb, "-H", "127.0.0.1", "-P", port, "-s", serial, ...]`
  with the environment exactly `AdbRunner.environ()`: PATH=/usr/bin:/bin, HOME, LANG, TMPDIR and ADB_ENV (mDNS
  discovery, USB scanning and mDNS auto-connect off). The option `-a` (a server listening on every interface) is never
  passed, so a server this starts listens on loopback only. A shell command's arguments are each quoted with
  `shlex.quote` for the phone's shell, so text never becomes a command there.
- Perceive: `uiautomator dump /dev/tty` (falling back to a file under /data/local/tmp when the output carries no
  hierarchy), parsed with ElementTree after refusing any DOCTYPE or ENTITY (no entity expansion). Roles come from the
  Android class (ROLE_OF, else the class's last part lowercased; a clickable layout is a `listitem` inside a list or
  scrolled page, else a `button`); name = content-desc, else text (an editable field:
  content-desc, else its hint; a clickable or checkable node with neither: the texts below it, joined); value = an
  editable field's text (empty while it shows its hint); states from checked, enabled (`disabled`), focused,
  selected, password (`secret`: a password field's text is never read) and editable; boxes from bounds; affordances
  from clickable (activate), checkable (toggle), editable (enter_text), scrollable (read, by a swipe). Unnamed,
  inactive layout nodes are left out (an entity's parent is its nearest kept ancestor). Facts: `package` and
  `activity` from `dumpsys window displays` (mCurrentFocus, else mFocusedApp), `screen` [w, h] from the hierarchy's
  root bounds. The same builder serves the Portal's and Appium's trees (`nodes_from_portal`, `nodes_from_xml`).
- `MobileInput` (level `input`): `touch_tap` (activate, toggle, choose) at an entity's box centre, `touch_swipe`
  (read on a scrollable entity), `key_press` (KEYCODES: one key, no modifier chord; Escape is Android's Back) and
  `type_text` (tap the field, clear what it holds, `input text` with spaces as %s; printable ASCII only, never the
  sequence %s, as `input text` types nothing else faithfully). Before acting it re-reads the foreground package and
  does nothing (`not_performed`, `facts["refused"] = "out_of_scope"`) when it is not the operation's package target.
- `MobileCli` (level `cli`): kind `run` over the closed command set COMMANDS (`command(text)`): start or stop an app,
  start an intent of INTENT_ACTIONS at one package, `settings get|put`, `content query|insert` on a content URI,
  `pm list packages`, `dumpsys window displays`. Each has typed targets (argv, plus the package or the content URI)
  and its risk-relevant facts in args (`surface`, `writes`, `risk`). The commands, their words and risks are one
  table with authority (vocab.PHONE_COMMANDS, ruling X3): under an `android_package` grant a `run` is in scope only
  when its argv has one of the table's shapes and its package, or its content URI's authority, is the grant's
  package (so `settings`, `packages` and `focus`, which name neither, stay out of scope).
- `MobileDevice` holds the verification reads (`focus`, `settings_get`, `content_rows`, `packages`, `keyboard`) and
  `screencap()` (PNG bytes) for the vision level, `identity()` for the device facts, and `connect()` (loopback only).
"""

from __future__ import annotations

import os
import re
import shlex
import socket
import stat
import subprocess
import time
import xml.etree.ElementTree as ET

from .. import environments, percept, predicates
from ..vocab import (PHONE_COMMANDS, PHONE_INTENT_ACTIONS, PHONE_MAX_BINDINGS, PHONE_SETTINGS_NAMESPACES,
                     PHONE_SLOTS, VERB_HOWS)
from . import Effect, Operation, Target, valid_key

LEVELS_OF = ("input", "cli")
TIMEOUT = 30.0
DEFAULT_PORT = 5037
DEFAULT_ADB_HOME = "~/.local/share/neuroscifi/mobile/adb-home"
# The practice phone (deploy/mobile): its adb port and the device serial it publishes on loopback, as
# stack/services.py PHONE_SERIAL names it (pinned equal by a test; nervous does not import stack).
PRACTICE_SERIAL = "127.0.0.1:6520"
PRACTICE_DATA = "~/.local/share/neuroscifi/mobile"        # NSF_MOBILE_DATA's default (deploy/mobile/mobile.env)
PRACTICE_NOT_RUNNING = "the practice phone is not running on your machine"
ADB_UNSAFE = "the practice phone's adb {adb} is not run: {why}"
ADB_ENV = (("ADB_MDNS", "0"), ("ADB_USB", "0"), ("ADB_MDNS_AUTO_CONNECT", "0"))
LOOPBACK_SERIAL = re.compile(r"(?:127\.0\.0\.1|localhost):([0-9]{1,5})")
SAFE_PATH = re.compile(r"/[A-Za-z0-9/._+-]{1,4095}")
SERIAL = re.compile(r"[A-Za-z0-9._:@-]{1,64}")
MAX_DUMP = 8 * 2 ** 20
MAX_NODES = 2000
MAX_TYPE = 2000
DUMP_FILE = "/data/local/tmp/nsf_window_dump.xml"
FIXTURE_DUMPED = "UI hierchary dumped to: /dev/tty\n"          # Android's own spelling

NO_ADB = "adb is not configured: the phone level runs adb only from the path set for it, never from PATH"
NO_SERIAL = "the mobile environment names no phone (its serial)"
NOT_LOOPBACK = ("the phone {serial} is not on this machine's loopback; only a practice phone on loopback is used, "
                "because enrolling a real phone is not built yet")
NOT_CONNECTED = "the phone {serial} is not connected to adb"
NO_ANSWER = "adb did not answer ({word})"
NO_SERVER = ("no adb server listens on 127.0.0.1:{port} (the practice phone's runs while the phone service does); "
             "nothing was started to check")
UNTYPEABLE = "adb types printable ASCII only, and never the sequence %s"

ROLE_OF = {
    "android.widget.Button": "button", "android.widget.ImageButton": "button",
    "com.google.android.material.button.MaterialButton": "button",
    "com.google.android.material.floatingactionbutton.FloatingActionButton": "button",
    "android.widget.EditText": "textbox", "android.widget.AutoCompleteTextView": "textbox",
    "android.widget.MultiAutoCompleteTextView": "textbox", "android.widget.SearchView": "searchbox",
    "android.widget.CheckBox": "checkbox", "android.widget.Switch": "switch", "android.widget.ToggleButton": "switch",
    "androidx.appcompat.widget.SwitchCompat": "switch",
    "com.google.android.material.switchmaterial.SwitchMaterial": "switch",
    "com.google.android.material.materialswitch.MaterialSwitch": "switch",
    "android.widget.RadioButton": "radio", "android.widget.Spinner": "combobox",
    "android.widget.CheckedTextView": "option", "android.widget.SeekBar": "slider",
    "android.widget.ProgressBar": "progressbar", "android.widget.ImageView": "image",
    "android.widget.TextView": "text", "android.widget.ListView": "list", "android.widget.GridView": "grid",
    "androidx.recyclerview.widget.RecyclerView": "list", "android.widget.ScrollView": "scrollview",
    "android.widget.HorizontalScrollView": "scrollview", "android.webkit.WebView": "webview",
    "android.widget.TabWidget": "tablist",
}
EDITABLE_CLASSES = ("android.widget.EditText", "android.widget.AutoCompleteTextView",
                    "android.widget.MultiAutoCompleteTextView")
LAYOUT_ROLES = ("linearlayout", "relativelayout", "framelayout", "viewgroup", "constraintlayout", "view", "cardview",
                "materialcardview")
SCROLL_ROLES = ("list", "grid", "scrollview")
TOGGLE_ROLES = ("checkbox", "switch", "radio", "option")
CHOICE_ROLES = ("option", "radio", "combobox")
# KEYS -> Android key codes (one key; chords with modifiers are not sent). Escape is KEYCODE_BACK, Android's "leave or
# dismiss"; Home and End move the cursor (MOVE_HOME, MOVE_END), never the launcher's Home.
KEYCODES = {"Enter": 66, "Tab": 61, "Escape": 4, "Backspace": 67, "Delete": 112, "Space": 62, "ArrowUp": 19,
            "ArrowDown": 20, "ArrowLeft": 21, "ArrowRight": 22, "Home": 122, "End": 123, "PageUp": 92,
            "PageDown": 93, **{f"F{i}": 130 + i for i in range(1, 13)}}
KEY_DEL, KEY_MOVE_END = 67, 123
INPUT_KINDS = ("touch_tap", "touch_swipe", "key_press", "type_text")
_ROLE_CHARS = re.compile(r"[^a-z0-9_.\-]")
_BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
_FOCUS = re.compile(r"m(?:CurrentFocus|FocusedApp)=\S*\{[^}]*?\s(?:u\d+\s)?"
                    r"([A-Za-z0-9_.]+)(?:/([A-Za-z0-9_.$]+))?[\s}]")

# ---- the closed command set of the `cli` level --------------------------------------------------------------------
# One table with authority (ruling X3): the commands, their closed words and their slots' patterns come from
# vocab.PHONE_COMMANDS and PHONE_SLOTS, so what this level builds is what authority recognises under a package grant.
INTENT_ACTIONS = PHONE_INTENT_ACTIONS
SETTINGS_NAMESPACES = PHONE_SETTINGS_NAMESPACES
PACKAGE = re.compile(PHONE_SLOTS["<package>"])
SETTING_KEY = re.compile(PHONE_SLOTS["<key>"])
SETTING_VALUE = re.compile(PHONE_SLOTS["<value>"])
MIME = re.compile(PHONE_SLOTS["<mime>"])
CONTENT_URI = re.compile(PHONE_SLOTS["<uri>"])
PROJECTION = re.compile(PHONE_SLOTS["<projection>"])
BINDING = re.compile(PHONE_SLOTS["<binding>"], re.S)
COMMANDS = tuple(PHONE_COMMANDS)


class AdbError(Exception):
    """A runner failure; `word` is an EFFECT_ERRORS word (timeout, exit_nonzero, detached, crashed)."""

    def __init__(self, word: str, detail: str = ""):
        super().__init__(f"{word}: {detail}" if detail else word)
        self.word, self.detail = word, detail


def loopback_serial(serial) -> bool:
    match = LOOPBACK_SERIAL.fullmatch(serial) if isinstance(serial, str) else None
    return match is not None and 1 <= int(match.group(1)) <= 65535


def serial_reason(serial, detail=None) -> str | None:
    """None when adb may be pointed at `serial`: a loopback serial, or any serial with the enrolled-device marker."""
    if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
        return NO_SERIAL
    marker = (detail or {}).get("enrolled_device")
    if loopback_serial(serial) or (type(marker) is int and marker == 1):
        return None
    return NOT_LOOPBACK.format(serial=serial)


def _run(argv, env, timeout):
    """The real process launch: argv list, no shell, nothing on stdin, from "/", bounded."""
    try:
        done = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                              check=False, cwd="/")
    except subprocess.TimeoutExpired as error:
        raise AdbError("timeout", str(error)) from None
    except OSError as error:
        raise AdbError("crashed", f"{type(error).__name__}: {error}") from None
    return done.returncode, done.stdout, done.stderr


class AdbRunner:
    """The real runner: the configured adb against one serial through the adb server on 127.0.0.1:`port`."""

    def __init__(self, adb: str, serial: str, *, port: int = DEFAULT_PORT, home: str | None = None, run=None):
        if not isinstance(adb, str) or not SAFE_PATH.fullmatch(adb):
            raise ValueError("adb is an absolute path of letters, digits and / . _ + -")
        if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
            raise ValueError("a serial is 1 to 64 letters, digits and . _ : @ -")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("the adb server port is 1 to 65535")
        self.adb, self.serial, self.port = adb, serial, port
        self.home = os.path.expanduser(home or DEFAULT_ADB_HOME)
        self._run = run or _run

    def server_reason(self, timeout: float = 0.5) -> str | None:
        """Whether an adb server listens on 127.0.0.1:`port`, asked with a plain connection and nothing else: any adb
        command would start a server when none runs, and an availability check starts nothing. None for a runner
        whose `run` was given (it answers for itself)."""
        if self._run is not _run or listening(self.port, timeout):
            return None
        return NO_SERVER.format(port=self.port)

    def argv(self, *args: str, device: bool = True) -> list[str]:
        """The exact argv: never `-a`; the server named by loopback address and port."""
        return [self.adb, "-H", "127.0.0.1", "-P", str(self.port), *(("-s", self.serial) if device else ()), *args]

    def environ(self) -> dict:
        return {"PATH": "/usr/bin:/bin", "HOME": self.home, "LANG": "C.UTF-8", "TMPDIR": "/tmp", **dict(ADB_ENV)}

    def call(self, *args: str, device: bool = True, timeout: float = TIMEOUT) -> bytes:
        code, out, err = self._run(self.argv(*args, device=device), self.environ(), timeout)
        if code != 0:
            text = (err or b"").decode("utf-8", "replace") + (out or b"").decode("utf-8", "replace")
            word = "detached" if re.search(r"device .*not found|offline|no devices", text) else "exit_nonzero"
            raise AdbError(word, text.strip()[:300])
        return out or b""

    def shell(self, argv, timeout: float = TIMEOUT) -> str:
        return self.call("shell", " ".join(shlex.quote(str(a)) for a in argv), timeout=timeout).decode(
            "utf-8", "replace")

    def exec_out(self, argv, timeout: float = TIMEOUT) -> bytes:
        return self.call("exec-out", " ".join(shlex.quote(str(a)) for a in argv), timeout=timeout)

    def devices(self, timeout: float = 15.0) -> list[str]:
        text = self.call("devices", device=False, timeout=timeout).decode("utf-8", "replace")
        out = []
        for line in text.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                out.append(parts[0])
        return out

    def connect(self, timeout: float = 15.0) -> str:
        """`adb connect` to this runner's serial, only when it is a loopback serial."""
        if not loopback_serial(self.serial):
            raise AdbError("exit_nonzero", NOT_LOOPBACK.format(serial=self.serial))
        return self.call("connect", self.serial, device=False, timeout=timeout).decode("utf-8", "replace").strip()


# ---- reading a hierarchy ------------------------------------------------------------------------------------------

def safe_xml(text: str) -> ET.Element:
    """The parsed hierarchy; ValueError for a DOCTYPE or ENTITY declaration (no entity is ever expanded) or a dump
    above MAX_DUMP."""
    if not isinstance(text, str) or len(text) > MAX_DUMP:
        raise ValueError("a hierarchy is text of at most 8 MiB")
    if re.search(r"<!(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("a hierarchy with a DOCTYPE or ENTITY declaration is refused")
    return ET.fromstring(text)


def hierarchy_text(raw: str) -> str:
    """The XML of a `uiautomator dump /dev/tty` output: from `<?xml` or `<hierarchy` to `</hierarchy>`."""
    end = raw.rfind("</hierarchy>")
    if end < 0:
        raise ValueError("no hierarchy in the dump")
    start = raw.find("<?xml")
    start = raw.find("<hierarchy") if start < 0 or start > end else start
    return raw[start:end + len("</hierarchy>")]


def _bounds(value):
    match = _BOUNDS.fullmatch(value or "")
    if not match:
        return None
    left, top, right, bottom = (int(v) for v in match.groups())
    return (left, top, max(0, right - left), max(0, bottom - top))


def _true(value) -> bool:
    return value is True or value == "true"


def nodes_from_xml(text: str) -> tuple[dict | None, tuple | None]:
    """(root node, screen [w, h]) of a uiautomator dump or an Appium page source (elements named by their class).
    A node is {"cls", "text", "desc", "rid", "hint", "box", "clickable", "checkable", "checked", "enabled",
    "focused", "scrollable", "selected", "password", "editable", "visible", "children"}."""
    root = safe_xml(text)

    def convert(el):
        a = el.attrib
        cls = a.get("class") or ""
        node = {"cls": cls, "text": a.get("text") or "", "desc": a.get("content-desc") or "",
                "rid": a.get("resource-id") or "", "hint": a.get("hint") or "", "box": _bounds(a.get("bounds")),
                "clickable": _true(a.get("clickable")), "checkable": _true(a.get("checkable")),
                "checked": _true(a.get("checked")), "enabled": a.get("enabled", "true") == "true",
                "focused": _true(a.get("focused")), "scrollable": _true(a.get("scrollable")),
                "selected": _true(a.get("selected")), "password": _true(a.get("password")),
                "editable": cls in EDITABLE_CLASSES, "visible": a.get("displayed", "true") == "true",
                "showing_hint": _true(a.get("showing-hint")), "children": []}
        node["children"] = [convert(c) for c in el if c.tag == "node" or "class" in c.attrib]
        return node
    tops = [convert(c) for c in root if c.tag == "node" or "class" in c.attrib]
    if not tops:
        return None, None
    top = tops[0] if len(tops) == 1 else {**_container(), "children": tops}
    screen = None
    width, height = root.attrib.get("width"), root.attrib.get("height")
    if width and height and width.isdigit() and height.isdigit():
        screen = (int(width), int(height))
    elif tops[0]["box"] is not None:
        screen = (tops[0]["box"][2], tops[0]["box"][3])
    return top, screen


def _container() -> dict:
    return {"cls": "", "text": "", "desc": "", "rid": "", "hint": "", "box": None, "clickable": False,
            "checkable": False, "checked": False, "enabled": True, "focused": False, "scrollable": False,
            "selected": False, "password": False, "editable": False, "visible": True, "showing_hint": False,
            "children": []}


def nodes_from_portal(tree: dict) -> dict | None:
    """The Mobilerun Portal's `a11y_tree` (state_full) in the node form of `nodes_from_xml`. A password field's text
    is not copied."""
    if not isinstance(tree, dict):
        return None

    def convert(n):
        b = n.get("boundsInScreen") or {}
        box = None
        if all(isinstance(b.get(k), int) for k in ("left", "top", "right", "bottom")):
            box = (b["left"], b["top"], max(0, b["right"] - b["left"]), max(0, b["bottom"] - b["top"]))
        password = bool(n.get("isPassword"))
        node = {"cls": str(n.get("className") or ""), "text": "" if password else str(n.get("text") or ""),
                "desc": str(n.get("contentDescription") or ""), "rid": str(n.get("resourceId") or ""),
                "hint": str(n.get("hint") or ""), "box": box, "clickable": bool(n.get("isClickable")),
                "checkable": bool(n.get("isCheckable")), "checked": bool(n.get("isChecked")),
                "enabled": n.get("isEnabled", True) is not False, "focused": bool(n.get("isFocused")),
                "scrollable": bool(n.get("isScrollable")), "selected": bool(n.get("isSelected")),
                "password": password, "editable": bool(n.get("isEditable")),
                "visible": n.get("isVisibleToUser", True) is not False,
                "showing_hint": bool(n.get("isShowingHintText")), "children": []}
        node["children"] = [convert(c) for c in n.get("children") or () if isinstance(c, dict)]
        return node
    return convert(tree)


def role_of(cls: str) -> str:
    if cls in ROLE_OF:
        return ROLE_OF[cls]
    tail = cls.rsplit(".", 1)[-1].lower() if cls else "view"
    word = _ROLE_CHARS.sub("", tail).lstrip("_.-")
    return (word or "view")[:64]


def _texts(node, limit=3) -> list[str]:
    out, stack = [], list(reversed(node["children"]))
    while stack and len(out) < limit:
        n = stack.pop()
        word = (n["desc"] or ("" if n["editable"] or n["password"] else n["text"])).strip()
        if word:
            out.append(word)
        stack.extend(reversed(n["children"]))
    return out


def describe(root: dict) -> tuple[list[dict], bool]:
    """The walked items in tree order (at most MAX_NODES), each {"path", "parent" (index), "role", "name", "value",
    "states", "hows", "box", "secret", "node" (the node read), "keep"}, and whether the cap cut the walk."""
    items: list[dict] = []
    counts: dict = {}
    stack = [(root, None)]
    cut = False
    while stack:
        if len(items) >= MAX_NODES:
            cut = True
            break
        node, parent = stack.pop()
        role = role_of(node["cls"])
        if role in LAYOUT_ROLES and (node["clickable"] or node["checkable"]):
            # a clickable layout is a row of a list (or a scrolled page), else a button made of its children
            up, inside = parent, False
            while up is not None and not inside:
                inside, up = items[up]["role"] in SCROLL_ROLES, items[up]["parent"]
            role = "listitem" if inside else "button"
        editable = node["editable"]
        if editable or node["password"]:
            name = (node["desc"] or node["hint"]).strip() or None
            showing = node["showing_hint"] or (node["hint"] and node["text"] == node["hint"])
            value = None if node["password"] else ("" if showing else node["text"])
        else:
            name = (node["desc"] or node["text"]).strip() or None
            value = None
        if name is None and (node["clickable"] or node["checkable"]):
            name = ", ".join(_texts(node))[:200] or None
        name = name[:200] if name else None
        states = set()
        if node["checked"]:
            states.add("checked")
        if not node["enabled"]:
            states.add("disabled")
        if node["focused"]:
            states.add("focused")
        if node["selected"]:
            states.add("selected")
        if not node["visible"]:
            states.add("hidden")
        if editable:
            states.add("editable")
        if node["password"]:
            states.add("secret")
        hows = set()
        if node["enabled"] and node["box"] is not None and node["box"][2] > 0 and node["box"][3] > 0:
            if node["clickable"] or node["checkable"]:
                hows.add("activate")
            if node["checkable"] or role in TOGGLE_ROLES:
                hows.add("toggle")
            if role in CHOICE_ROLES and (node["clickable"] or node["checkable"]):
                hows.add("choose")
            if editable:
                hows.add("enter_text")
            if node["scrollable"]:
                hows.add("read")
        k = counts.get((parent, role, name), 0)
        counts[(parent, role, name)] = k + 1
        base = items[parent]["path"] if parent is not None else ()
        items.append({"path": base + ((role, name, k),), "parent": parent, "role": role, "name": name,
                      "value": value, "states": tuple(sorted(states)), "hows": tuple(sorted(hows)),
                      "box": node["box"], "secret": node["password"], "node": node,
                      "keep": bool(name or hows or editable or node["password"] or parent is None)})
        index = len(items) - 1
        for child in reversed(node["children"]):
            stack.append((child, index))
    return items, cut


def _choose(items: list[dict], limit: int) -> set[int]:
    kept = [i for i, it in enumerate(items) if it["keep"]]
    if len(kept) <= limit:
        return set(kept)
    rank = sorted(kept, key=lambda i: (0 if items[i]["hows"] and items[i]["name"] else 1 if items[i]["name"] else 2, i))
    return set(rank[:limit])


def build(env, items: list[dict], facts: dict, *, at: float, ms: int, secrets=(), cut: bool = False):
    """The percept of walked items (`describe`) and the facts (package, activity, screen)."""
    builder = percept.Builder("mobile", env.id, env.device, secrets=secrets)
    kept = _choose(items, percept.MAX_ENTITIES)
    handles: dict = {}
    for i, item in enumerate(items):
        if i not in kept:
            continue
        parent = item["parent"]
        while parent is not None and parent not in handles:
            parent = items[parent]["parent"]
        h = builder.entity(item["path"], item["role"], item["name"], item["value"], states=item["states"],
                           parent=handles.get(parent) if parent is not None else None, box=item["box"],
                           secret=item["secret"])
        if h is None:
            continue
        handles[i] = h
        if item["hows"]:
            levels = ("input",) if item["hows"] == ("read",) else ("input", "structure")
            builder.affordance(h, tuple(v for v, allowed in VERB_HOWS.items() if set(allowed) & set(item["hows"])),
                               levels)
    for key in ("package", "activity", "screen"):
        if facts.get(key) is not None:
            builder.fact(key, list(facts[key]) if key == "screen" else facts[key])
    return builder.build(env_class=environments.class_of(builder), at=at,
                         cost={"ms": int(ms), "bytes": 0, "tokens": 0},
                         truncated=cut or len(kept) < sum(1 for it in items if it["keep"]))


def parse_focus(text: str) -> tuple[str | None, str | None]:
    """(package, activity) of `dumpsys window` output: mCurrentFocus first, else mFocusedApp."""
    for key in ("mCurrentFocus", "mFocusedApp"):
        for line in (text or "").splitlines():
            if key + "=" in line:
                match = _FOCUS.search(line.strip() + " ")
                if match:
                    package, activity = match.group(1), match.group(2)
                    if activity and activity.startswith("."):
                        activity = package + activity
                    return package, activity
    return None, None


def parse_rows(text: str, projection=()) -> list[dict]:
    """The rows of `content query` output ("Row: 0 k=v, k=v"); with a projection, a value may hold ", "."""
    keys = [k for k in projection if k]
    split = re.compile(r", (?=(?:" + "|".join(re.escape(k) for k in keys) + r")=)") if keys else re.compile(r", ")
    rows = []
    for line in (text or "").splitlines():
        match = re.match(r"Row: \d+ (.*)$", line)
        if not match:
            continue
        row = {}
        for part in split.split(match.group(1)):
            if "=" in part:
                key, value = part.split("=", 1)
                row[key.strip()] = None if value == "NULL" else value
        rows.append(row)
    return rows


# ---- the device ----------------------------------------------------------------------------------------------------

class MobileDevice:
    """What this module reads from and does to one phone, through one runner."""

    def __init__(self, runner):
        self.runner = runner

    def shell(self, argv, timeout: float = TIMEOUT) -> str:
        return self.runner.shell([str(a) for a in argv], timeout)

    def dump(self) -> str:
        out = self.shell(["uiautomator", "dump", "/dev/tty"])
        try:
            return hierarchy_text(out)
        except ValueError:
            pass
        self.shell(["uiautomator", "dump", DUMP_FILE])
        try:
            return hierarchy_text(self.shell(["cat", DUMP_FILE]))
        finally:
            self.shell(["rm", "-f", DUMP_FILE])

    def focus(self) -> tuple[str | None, str | None]:
        return parse_focus(self.shell(["dumpsys", "window", "displays"]))

    def tap(self, x: int, y: int) -> None:
        self.shell(["input", "tap", str(int(x)), str(int(y))])

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        self.shell(["input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(ms))])

    def keyevent(self, code: int) -> None:
        self.shell(["input", "keyevent", str(int(code))])

    def text(self, value: str) -> None:
        if not typeable(value):
            raise ValueError(UNTYPEABLE)
        self.shell(["input", "text", value.replace(" ", "%s")])

    def settings_get(self, namespace: str, key: str) -> str | None:
        if namespace not in SETTINGS_NAMESPACES or not SETTING_KEY.fullmatch(key):
            raise ValueError("a setting is one of system, secure, global and a key")
        value = self.shell(["settings", "get", namespace, key]).strip()
        return None if value == "null" else value

    def keyboard(self) -> str | None:
        return self.settings_get("secure", "default_input_method")

    def set_keyboard(self, ime: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+", ime or ""):
            raise ValueError("an input method id is package/class")
        self.shell(["ime", "set", ime])

    def packages(self, name: str | None = None) -> list[str]:
        argv = ["pm", "list", "packages"] + ([name] if name else [])
        return [line.split(":", 1)[1].strip() for line in self.shell(argv).splitlines()
                if line.startswith("package:")]

    def content_rows(self, uri: str, projection=(), where: str | None = None) -> list[dict]:
        """A verification read of a content provider: `content query --uri URI [--projection a:b] [--where W]`."""
        if not CONTENT_URI.fullmatch(uri or ""):
            raise ValueError("a content URI is content://authority/path")
        argv = ["content", "query", "--uri", uri]
        if projection:
            argv += ["--projection", ":".join(projection)]
        if where is not None:
            argv += ["--where", where]
        return parse_rows(self.shell(argv), projection)

    def screencap(self) -> bytes:
        """The screen as PNG bytes (`exec-out screencap -p`), for the vision level."""
        data = self.runner.exec_out(["screencap", "-p"], TIMEOUT)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AdbError("exit_nonzero", "screencap gave no PNG")
        return data

    def identity(self) -> dict:
        """Device facts: serial, model, Android release and SDK, screen [w, h] (from a dump's root bounds)."""
        out = {"serial": self.runner.serial}
        for key, prop in (("model", "ro.product.model"), ("release", "ro.build.version.release"),
                          ("sdk", "ro.build.version.sdk")):
            try:
                out[key] = self.shell(["getprop", prop]).strip() or None
            except AdbError:
                out[key] = None
        try:
            out["screen"] = list(nodes_from_xml(self.dump())[1] or ()) or None
        except (AdbError, ValueError, ET.ParseError):
            out["screen"] = None
        return out


def typeable(value) -> bool:
    return isinstance(value, str) and 0 < len(value) <= MAX_TYPE and "%s" not in value and \
        all(" " <= c <= "~" for c in value)


# ---- the closed command set ----------------------------------------------------------------------------------------

def command(text) -> dict | None:
    """The command of `text` in COMMANDS: {"name", "argv", "surface", "writes", "risk", "package", "uri"}; None for
    anything else (unknown words, a malformed package, URI, setting or binding)."""
    try:
        words = shlex.split(text) if isinstance(text, str) and len(text) <= 4000 else None
    except ValueError:
        return None
    if not words:
        return None

    def out(name, argv, surface, package=None, uri=None):
        risk = PHONE_COMMANDS[name][0]                     # the risk as built, from the one table (X3)
        return {"name": name, "argv": tuple(argv), "surface": surface, "writes": risk not in ("observe",),
                "risk": risk, "package": package, "uri": uri}
    head, rest = words[0], words[1:]
    if head == "start" and len(rest) == 1 and PACKAGE.fullmatch(rest[0]):
        return out("start", ["am", "start", "-W", "-a", "android.intent.action.MAIN", "-c",
                             "android.intent.category.LAUNCHER", rest[0]], "am", rest[0])
    if head == "stop" and len(rest) == 1 and PACKAGE.fullmatch(rest[0]):
        return out("stop", ["am", "force-stop", rest[0]], "am", rest[0])
    if head == "intent" and len(rest) == 3 and rest[0] in INTENT_ACTIONS and MIME.fullmatch(rest[1]) \
            and PACKAGE.fullmatch(rest[2]):
        return out("intent", ["am", "start", "-W", "-a", rest[0], "-t", rest[1], rest[2]], "am", rest[2])
    if head == "settings" and rest[:1] == ["get"] and len(rest) == 3 and rest[1] in SETTINGS_NAMESPACES \
            and SETTING_KEY.fullmatch(rest[2]):
        return out("settings get", ["settings", "get", rest[1], rest[2]], "settings")
    if head == "settings" and rest[:1] == ["put"] and len(rest) == 4 and rest[1] in SETTINGS_NAMESPACES \
            and SETTING_KEY.fullmatch(rest[2]) and SETTING_VALUE.fullmatch(rest[3]):
        return out("settings put", ["settings", "put", rest[1], rest[2], rest[3]], "settings")
    if head == "content" and rest[:1] == ["query"] and len(rest) in (2, 3) and CONTENT_URI.fullmatch(rest[1]) \
            and (len(rest) == 2 or PROJECTION.fullmatch(rest[2])):
        argv = ["content", "query", "--uri", rest[1]] + (["--projection", rest[2]] if len(rest) == 3 else [])
        return out("content query", argv, "content", uri=rest[1])
    if head == "content" and rest[:1] == ["insert"] and 3 <= len(rest) <= PHONE_MAX_BINDINGS + 2 \
            and CONTENT_URI.fullmatch(rest[1]) and all(BINDING.fullmatch(b) for b in rest[2:]):
        argv = ["content", "insert", "--uri", rest[1]]
        for binding in rest[2:]:
            argv += ["--bind", binding]
        return out("content insert", argv, "content", uri=rest[1])
    if head == "packages" and not rest:
        return out("packages", ["pm", "list", "packages"], "pm")
    if head == "focus" and not rest:
        return out("focus", ["dumpsys", "window", "displays"], "dumpsys")
    return None


# ---- the providers -------------------------------------------------------------------------------------------------

def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def device_for(context, env) -> tuple[MobileDevice | None, str | None]:
    """(the device of `env`, None) or (None, the reason): the injected runner, else a real AdbRunner when the serial
    and the adb path pass."""
    injected = _opt(context, "adb_runner")
    if injected is not None:
        return MobileDevice(injected), None
    detail = env.detail or {}
    serial = detail.get("serial") or _opt(context, "mobile_serial")
    reason = serial_reason(serial, detail)
    if reason is not None:
        return None, reason
    adb = _opt(context, "adb")
    if not isinstance(adb, str) or not SAFE_PATH.fullmatch(adb) or not os.path.isfile(adb) \
            or not os.access(adb, os.X_OK):
        return None, NO_ADB
    port = _opt(context, "adb_port", DEFAULT_PORT)
    try:
        return MobileDevice(AdbRunner(adb, serial, port=port, home=_opt(context, "adb_home"))), None
    except ValueError as error:
        return None, str(error)


def listening(port: int, timeout: float = 0.5) -> bool:
    """Whether something accepts a connection on 127.0.0.1:`port` (connected and closed at once; nothing is sent)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def adb_reason(adb: str, data: str) -> str | None:
    """Why the practice phone's `adb` is not run (second security review finding 4), or None: it and every folder
    above it up to the data folder `data` (its real path) must exist, be no link, belong to this user and be writable
    by no other account (no group or world write bit); `adb` must be a regular file."""
    root, rel = os.path.realpath(data), os.path.relpath(adb, data)
    if rel == os.curdir or rel.split(os.sep)[0] == os.pardir:
        return ADB_UNSAFE.format(adb=adb, why="it is outside the practice phone's folder")
    here = path = os.path.join(root, rel)
    while True:
        what = "it" if here == path else f"the folder {here} above it"
        try:
            info = os.lstat(here)
        except OSError:
            return ADB_UNSAFE.format(adb=adb, why=f"{what} is missing")
        if stat.S_ISLNK(info.st_mode):
            return ADB_UNSAFE.format(adb=adb, why=f"{what} is a link")
        if here == path and not stat.S_ISREG(info.st_mode):
            return ADB_UNSAFE.format(adb=adb, why="it is not a regular file")
        if info.st_uid != os.getuid():
            return ADB_UNSAFE.format(adb=adb, why=f"{what} belongs to another account")
        if info.st_mode & 0o022:
            return ADB_UNSAFE.format(adb=adb, why=f"{what} can be changed by other accounts")
        if here == root:
            return None
        here = os.path.dirname(here)


def listener_reason(port: int) -> str | None:
    """Why nothing may be sent to the practice phone's loopback `port`, or None: the listening socket that would
    take the connection belongs to another account than this user's or root's (resources/monitor.stranger, the
    check behind the inference gateway and resources/idle.listener_refusal)."""
    from ...resources import monitor
    return monitor.stranger(("127.0.0.1",), port, what="the practice phone")


def practice_phone(context=None) -> tuple[dict, str | None]:
    """D2: the provider context keys of the practice phone while it runs, else ({}, why). It runs when both of its
    loopback ports answer: the phone's own adb port (PRACTICE_SERIAL, published by its container) and the adb server
    of its organs (DEFAULT_PORT); nothing is sent and nothing starts. It is used only when both listeners belong to
    this user or root (listener_reason) and its adb, and every folder above it up to the data folder, belong to this
    user and no other account can change them (adb_reason); `nsf nervous probe` says why when not. The keys:
    `mobile_serial` (always loopback), `adb` (the adb of its host tools, NSF_MOBILE_DATA/cf/host/bin/adb), `adb_home`
    and `adb_port`. NSF_MOBILE_DATA is the context key `mobile_data`, else the environment variable, else
    PRACTICE_DATA."""
    if not loopback_serial(PRACTICE_SERIAL):
        return {}, NOT_LOOPBACK.format(serial=PRACTICE_SERIAL)
    port = int(LOOPBACK_SERIAL.fullmatch(PRACTICE_SERIAL).group(1))
    if not (listening(port) and listening(DEFAULT_PORT)):
        return {}, PRACTICE_NOT_RUNNING
    for held in (port, DEFAULT_PORT):
        why = listener_reason(held)
        if why is not None:
            return {}, why
    data = os.path.expanduser(_opt(context, "mobile_data") or os.environ.get("NSF_MOBILE_DATA") or PRACTICE_DATA)
    adb = os.path.join(data, "cf", "host", "bin", "adb")
    why = adb_reason(adb, data)
    if why is not None:
        return {}, why
    return {"mobile_serial": PRACTICE_SERIAL, "adb": adb, "adb_home": os.path.join(data, "adb-home"),
            "adb_port": DEFAULT_PORT}, None


def connected_reason(device: MobileDevice) -> str | None:
    server = getattr(device.runner, "server_reason", None)
    reason = server() if callable(server) else None
    if reason is not None:
        return reason
    try:
        serials = device.runner.devices()
    except AdbError as error:
        return NO_ANSWER.format(word=error.word)
    return None if device.runner.serial in serials else NOT_CONNECTED.format(serial=device.runner.serial)


def read_facts(device: MobileDevice, screen) -> dict:
    package, activity = device.focus()
    return {"package": package, "activity": activity, "screen": screen}


class _Mobile:
    """What both native providers share: availability, the percept, closing."""
    environments = ("mobile",)

    def __init__(self, context=None):
        self._context = context

    def _secrets(self):
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        return tuple(values or ())

    def _device(self, env):
        return device_for(self._context, env)

    def available(self, env) -> str | None:
        try:
            if env.kind != "mobile":
                return "the phone level acts in mobile environments only"
            device, reason = self._device(env)
            return reason if device is None else connected_reason(device)
        except Exception as error:                 # available never raises
            return f"the phone cannot be checked here ({type(error).__name__})"

    def perceive(self, env) -> percept.Percept:
        started = time.monotonic()
        device, reason = self._device(env)
        if device is None:
            raise LookupError(reason)
        root, screen = nodes_from_xml(device.dump())
        items, cut = describe(root) if root is not None else ([], False)
        facts = read_facts(device, screen)
        clock = _opt(self._context, "clock")
        at = float(clock()) if callable(clock) else time.time()
        return build(env, items, facts, at=at, ms=int((time.monotonic() - started) * 1000), secrets=self._secrets(),
                     cut=cut)

    def capture(self, env) -> bytes:
        """The screen as PNG bytes, for the vision level."""
        device, reason = self._device(env)
        if device is None:
            raise LookupError(reason)
        return device.screencap()

    def close(self) -> None:
        pass


def hows_of(entity, affordance) -> set[str]:
    """The input level's hows an entity stands for, from its affordance's verbs (only activate, toggle, choose and
    enter_text give `create`; a scroll gives the read verbs alone), its role and its states."""
    out = set()
    if affordance is None or entity.box is None or "disabled" in entity.states:
        return out
    if "create" in affordance.verbs:
        out.add("activate")
        if "editable" in entity.states:
            out.add("enter_text")
        if entity.role in TOGGLE_ROLES:
            out.add("toggle")
        if entity.role in CHOICE_ROLES:
            out.add("choose")
    elif "discover" in affordance.verbs:
        out.add("read")
    return out


def pick(p, intention, how, target, able):
    """The one entity `how` acts on: the handle `target`, else the one able entity whose name equals the intention's
    object (exact, then case-insensitive, then whole words contained); None when there is not exactly one."""
    flagged = set(p.flags.get("injection") or ())
    if target is not None:
        entity = p.entity(target)
        return entity if entity is not None and entity.h in able else None
    obj = (intention.object or "").strip()
    candidates = [e for e in p.entities if e.name and e.h not in flagged and e.h in able]
    words = obj.casefold().split()
    for matches in (lambda e: e.name == obj, lambda e: e.name.casefold() == obj.casefold(),
                    lambda e: bool(words) and _contains(e.name.casefold().replace(",", " ").split(), words)):
        found = [e for e in candidates if matches(e)]
        if found:
            return found[0] if len(found) == 1 else None
    return None


def _contains(haystack, needle) -> bool:
    n = len(needle)
    return any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def value_source(value, intention, p):
    """(source, ref, literal) of an A4 value reference, or None when it cannot be one."""
    if value is None:
        return "none", None, None
    if isinstance(value, str):
        value = {"text": value}
    if not isinstance(value, dict) or len(value) != 1:
        return None
    (kind, ref), = value.items()
    if not isinstance(ref, str):
        return None
    if kind == "param":
        literal = intention.parameters.get(ref)
        return ("param", ref, literal) if isinstance(literal, str) else None
    if kind == "secret":
        return "secret", ref, None
    if kind == "entity":
        e = p.entity(ref)
        if e is None or ref in (p.flags.get("injection") or ()) or e.value is None or "secret" in e.states:
            return None
        return "entity", ref, e.value
    if kind == "text":
        return "text", ref, ref
    if kind == "key":
        return ("key", ref, ref) if valid_key(ref) else None
    return None


def _centre(box) -> tuple[int, int]:
    x, y, w, h = box
    return x + w // 2, y + h // 2


def _elapsed(started) -> int:
    return int((time.monotonic() - started) * 1000)


class MobileInput(_Mobile):
    """The `input` level in a `mobile` environment: taps, swipes, keys and text through `adb shell input`."""
    level = "input"

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "mobile":
            return None
        package = p.facts.get("package")
        if not isinstance(package, str) or not PACKAGE.fullmatch(package):
            return None
        targets = (Target("package", package),)
        try:
            if how == "press_key":
                got = value_source(value, intention, p)
                if got is None or got[0] != "key" or got[1] not in KEYCODES or target is not None:
                    return None
                return Operation("key_press", self.level, intention.verb, how, intention.i, targets,
                                 {"key": got[1], "keycode": KEYCODES[got[1]], "package": package}, "key", got[1])
            if how not in ("activate", "toggle", "choose", "enter_text", "read"):
                return None
            affordances = {a.h: a for a in p.affordances}
            able = {e.h for e in p.entities if how in hows_of(e, affordances.get(e.h))}
            entity = pick(p, intention, how, target, able)
            if entity is None:
                return None
            x, y = _centre(entity.box)
            args = {"package": package, "handle": entity.h, "role": entity.role, "name": (entity.name or "")[:200],
                    "x": x, "y": y}
            if how == "read":
                if value is not None:
                    return None
                ex, ey, ew, eh = entity.box
                args.update(x1=x, y1=ey + eh * 3 // 4, x2=x, y2=ey + eh // 4)
                return Operation("touch_swipe", self.level, intention.verb, how, intention.i, targets, args,
                                 target=entity.h, idempotent=False)
            if how in ("activate", "toggle", "choose"):
                if value is not None:
                    return None
                preds = []
                if how == "toggle" and "checked" not in entity.states:
                    preds.append({"p": "state_has", "target": {"h": entity.h}, "state": "checked"})
                return Operation("touch_tap", self.level, intention.verb, how, intention.i, targets, args,
                                 target=entity.h, predicates=tuple(predicates.parse(x_, literal=True) for x_ in preds))
            got = value_source(value, intention, p)
            if got is None or got[0] not in ("param", "secret", "entity", "text"):
                return None
            source, ref, literal = got
            if source != "secret" and not typeable(literal):
                return None
            args["clear"] = len(entity.value or "")
            if source in ("param", "entity"):
                args["value"] = literal
            preds = [] if source == "secret" else [{"p": "value_equals", "target": {"h": entity.h}, "value": literal}]
            return Operation("type_text", self.level, intention.verb, how, intention.i, targets, args, source, ref,
                             target=entity.h, predicates=tuple(predicates.parse(x_, literal=True) for x_ in preds),
                             idempotent=True)
        except (ValueError, predicates.PredicateError):
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop() or op.level != self.level or op.kind not in INPUT_KINDS:
            return Effect("not_performed", None, 0)
        package = next((t.value for t in op.targets if t.kind == "package"), None)
        value = None
        if op.kind == "type_text":
            if op.value_source == "secret":
                resolve = _opt(self._context, "secret")
                value = resolve(op.value_ref) if callable(resolve) else None
            elif op.value_source in ("param", "entity"):
                value = op.args.get("value")
            elif op.value_source == "text":
                value = op.value_ref
            if not isinstance(value, str):
                return Effect("error", "not_found", _elapsed(started), {"value": "unavailable"})
            if not typeable(value):
                return Effect("not_performed", None, _elapsed(started), {"reason": UNTYPEABLE})
        device, reason = self._device(env)
        if device is None:
            return Effect("error", "detached", _elapsed(started), {"reason": reason})
        try:
            now, _activity = device.focus()
            if package is None or now != package:
                return Effect("not_performed", None, _elapsed(started), {"refused": "out_of_scope", "package": now})
            a = op.args
            if op.kind == "touch_tap":
                device.tap(a["x"], a["y"])
            elif op.kind == "touch_swipe":
                device.swipe(a["x1"], a["y1"], a["x2"], a["y2"])
            elif op.kind == "key_press":
                device.keyevent(KEYCODES[op.value_ref])
            else:
                device.tap(a["x"], a["y"])
                clear = int(a.get("clear") or 0)
                if clear:
                    try:
                        device.keyevent(KEY_MOVE_END)     # a phone that refuses it has the cursor at the end
                    except AdbError as error:
                        if error.word != "exit_nonzero":
                            raise
                    for _ in range(clear):
                        if stop():
                            return Effect("not_performed", None, _elapsed(started), {"package": package})
                        device.keyevent(KEY_DEL)
                if stop():
                    return Effect("not_performed", None, _elapsed(started), {"package": package})
                device.text(value)
        except AdbError as error:
            return Effect("error", error.word, _elapsed(started), {"package": package})
        except (KeyError, TypeError, ValueError):
            return Effect("error", "not_found", _elapsed(started), {"package": package})
        return Effect("performed", None, _elapsed(started), {"package": package})


class MobileCli(_Mobile):
    """The `cli` level in a `mobile` environment: the closed command set (COMMANDS) through `adb shell`."""
    level = "cli"

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "mobile" or how != "run" or target is not None:
            return None
        got = value_source(value, intention, p)
        if got is None or got[0] not in ("param", "text"):
            return None
        found = command(got[2])
        if found is None:
            return None
        targets = [Target("argv", found["argv"])]
        if found["package"]:
            targets.append(Target("package", found["package"]))
        if found["uri"]:
            targets.append(Target("url", found["uri"]))
        args = {"argv": list(found["argv"]), "command": found["name"], "surface": found["surface"],
                "writes": found["writes"], "risk": found["risk"]}
        try:
            return Operation("run", self.level, intention.verb, how, intention.i, tuple(targets), args, got[0],
                             got[1], idempotent=not found["writes"])
        except ValueError:
            return None

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop() or op.level != self.level or op.kind != "run":
            return Effect("not_performed", None, 0)
        argv = op.args.get("argv")
        found = command(_unparse(argv))
        if found is None or list(found["argv"]) != argv:
            return Effect("not_performed", None, _elapsed(started), {"reason": "not a command of the closed set"})
        device, reason = self._device(env)
        if device is None:
            return Effect("error", "detached", _elapsed(started), {"reason": reason})
        try:
            output = device.shell(argv)
        except AdbError as error:
            return Effect("error", error.word, _elapsed(started), {"command": found["name"]})
        return Effect("performed", None, _elapsed(started), {"command": found["name"], "output": output[:2000]})


def _unparse(argv) -> str:
    """The `command` text an argv of the closed set came from (argv -> text -> argv must give the same argv)."""
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        return ""
    q = shlex.quote
    if argv[:2] == ["am", "force-stop"] and len(argv) == 3:
        return f"stop {q(argv[2])}"
    if argv[:3] == ["am", "start", "-W"] and len(argv) == 8 and argv[3:7] == ["-a", "android.intent.action.MAIN",
                                                                             "-c", "android.intent.category.LAUNCHER"]:
        return f"start {q(argv[7])}"
    if argv[:3] == ["am", "start", "-W"] and len(argv) == 8 and argv[3] == "-a" and argv[5] == "-t":
        return f"intent {q(argv[4])} {q(argv[6])} {q(argv[7])}"
    if argv[:1] == ["settings"]:
        return " ".join(q(a) for a in argv)
    if argv[:3] == ["content", "query", "--uri"] and len(argv) == 4:
        return f"content query {q(argv[3])}"
    if argv[:3] == ["content", "query", "--uri"] and len(argv) == 6 and argv[4] == "--projection":
        return f"content query {q(argv[3])} {q(argv[5])}"
    if argv[:2] == ["content", "insert"] and argv[2:3] == ["--uri"]:
        tail = argv[4:]
        if len(tail) % 2 or any(tail[i] != "--bind" for i in range(0, len(tail), 2)):
            return ""
        return f"content insert {q(argv[3])} " + " ".join(q(tail[i]) for i in range(1, len(tail), 2))
    if argv == ["pm", "list", "packages"]:
        return "packages"
    if argv == ["dumpsys", "window", "displays"]:
        return "focus"
    return ""


# ---- the fixture runner --------------------------------------------------------------------------------------------

class FixtureAdb:
    """A runner that replays recorded screens as a small state machine (SPEC 9.7; the evaluator's family E names it).

    `states` maps a state name to {"xml": a uiautomator dump, "package", "activity", "png" (optional bytes)};
    `transitions` maps a state name to {event: next state}. Events: "tap:<label>" for a tap whose deepest clickable
    node holding the point has that label (its resource-id, else content-desc, else text, else the first text below
    it), "key:<code>",
    "swipe", "start:<package>", "stop:<package>". A tap on an editable field focuses it (no transition needed);
    `input text` (%s read as a space) appends to the focused field and keyevent 67 deletes its last character, both
    shown by later dumps. It also answers `settings get|put`, `ime set`, `pm list packages`, `content query|insert`
    (rows kept per URI), `getprop` and `screencap -p`. Anything else raises AdbError. `log` keeps every argv."""

    def __init__(self, states: dict, transitions: dict, *, start: str, serial: str = "fixture-0",
                 settings: dict | None = None, packages=(), content: dict | None = None, props: dict | None = None):
        if start not in states:
            raise ValueError("the start state is one of the states")
        self.states, self.transitions, self.state, self.serial = states, transitions, start, serial
        self.settings = {ns: dict((settings or {}).get(ns, {})) for ns in SETTINGS_NAMESPACES}
        self.packages_installed = list(packages)
        self.content = {uri: [dict(r) for r in rows] for uri, rows in (content or {}).items()}
        self.props = dict(props or {})
        self.log: list[list[str]] = []
        self._typed: dict = {}
        self._focus = None

    def devices(self, timeout: float | None = None) -> list[str]:
        return [self.serial]

    def _tree(self):
        root = safe_xml(hierarchy_text(self.states[self.state]["xml"]))
        nodes = [el for el in root.iter() if el.tag == "node" or "class" in el.attrib]
        for i, el in enumerate(nodes):
            if i in self._typed:
                el.set("text", self._typed[i])
            if self._focus is not None:
                el.set("focused", "true" if i == self._focus else "false")
        return root, nodes

    def _move(self, event: str) -> None:
        nxt = (self.transitions.get(self.state) or {}).get(event)
        if nxt is not None:
            self.state, self._typed, self._focus = nxt, {}, None

    def _tap(self, x: int, y: int) -> None:
        _root, nodes = self._tree()
        hit = None
        for i, el in enumerate(nodes):
            box = _bounds(el.get("bounds"))
            if box and box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3] \
                    and el.get("clickable") == "true":
                hit = (i, el)
        if hit is None:
            raise AdbError("exit_nonzero", f"nothing to tap at {x},{y}")
        i, el = hit
        if el.get("class") in EDITABLE_CLASSES:
            self._focus = i
            return
        label = el.get("resource-id") or el.get("content-desc") or el.get("text") or \
            next((d.get("text") for d in el.iter() if d.get("text")), "")
        self._move(f"tap:{label}")

    def shell(self, argv, timeout: float | None = None) -> str:
        argv = [str(a) for a in argv]
        self.log.append(argv)
        state = self.states[self.state]
        if argv[:2] == ["uiautomator", "dump"]:
            root, _ = self._tree()
            return ET.tostring(root, encoding="unicode") + FIXTURE_DUMPED
        if argv[:2] == ["dumpsys", "window"]:
            return (f"  mCurrentFocus=Window{{f1x u0 {state['package']}/{state['activity']}}}\n"
                    f"  mFocusedApp=ActivityRecord{{f2x u0 {state['package']}/{state['activity']} t1}}\n")
        if argv[:1] == ["input"] and len(argv) >= 2:
            return self._input(argv)
        if argv[:2] == ["settings", "get"] and len(argv) == 4:
            return f"{self.settings[argv[2]].get(argv[3], 'null')}\n"
        if argv[:2] == ["settings", "put"] and len(argv) == 5:
            self.settings[argv[2]][argv[3]] = argv[4]
            return ""
        if argv[:2] == ["ime", "set"] and len(argv) == 3:
            self.settings["secure"]["default_input_method"] = argv[2]
            return f"Input method {argv[2]} selected for user #0\n"
        if argv[:3] == ["pm", "list", "packages"]:
            wanted = argv[3] if len(argv) > 3 else ""
            return "".join(f"package:{p}\n" for p in self.packages_installed if wanted in p)
        if argv[:2] == ["content", "query"]:
            return self._query(argv)
        if argv[:2] == ["content", "insert"] and argv[2:3] == ["--uri"]:
            row = {}
            for i in range(4, len(argv) - 1, 2):
                if argv[i] == "--bind":
                    key, _kind, value = argv[i + 1].split(":", 2)
                    row[key] = value
            self.content.setdefault(argv[3], []).append(row)
            return ""
        if argv[:2] == ["am", "start"]:
            self._move(f"start:{argv[-1]}")
            return "Status: ok\n"
        if argv[:2] == ["am", "force-stop"] and len(argv) == 3:
            self._move(f"stop:{argv[2]}")
            return ""
        if argv[:1] == ["getprop"] and len(argv) == 2:
            return f"{self.props.get(argv[1], '')}\n"
        if argv[:2] == ["rm", "-f"]:
            return ""
        raise AdbError("exit_nonzero", f"the fixture does not answer {' '.join(argv)}")

    def _input(self, argv) -> str:
        what = argv[1]
        if what == "tap" and len(argv) == 4:
            self._tap(int(argv[2]), int(argv[3]))
        elif what == "text" and len(argv) == 3:
            if self._focus is None:
                raise AdbError("exit_nonzero", "no field has the focus")
            _root, nodes = self._tree()
            el = nodes[self._focus]
            showing = el.get("hint") and el.get("text") == el.get("hint")
            self._typed[self._focus] = ("" if showing else el.get("text", "")) + argv[2].replace("%s", " ")
        elif what == "keyevent" and len(argv) == 3:
            code = int(argv[2])
            if code == KEY_DEL and self._focus is not None:
                _root, nodes = self._tree()
                el = nodes[self._focus]
                showing = el.get("hint") and el.get("text") == el.get("hint")
                self._typed[self._focus] = "" if showing else el.get("text", "")[:-1]
            elif code not in (KEY_DEL, KEY_MOVE_END):
                self._move(f"key:{code}")
        elif what == "swipe" and len(argv) >= 6:
            self._move("swipe")
        else:
            raise AdbError("exit_nonzero", f"the fixture does not answer {' '.join(argv)}")
        return ""

    def _query(self, argv) -> str:
        uri = argv[argv.index("--uri") + 1] if "--uri" in argv else ""
        projection = argv[argv.index("--projection") + 1].split(":") if "--projection" in argv else None
        where = argv[argv.index("--where") + 1] if "--where" in argv else None
        rows = self.content.get(uri, [])
        if where is not None:
            match = re.fullmatch(r"(\w+)='([^']*)'", where)
            rows = [r for r in rows if match and r.get(match.group(1)) == match.group(2)]
        if not rows:
            return "No result found.\n"
        lines = []
        for n, row in enumerate(rows):
            keys = projection or list(row)
            lines.append(f"Row: {n} " + ", ".join(f"{k}={row.get(k, 'NULL')}" for k in keys))
        return "\n".join(lines) + "\n"

    def exec_out(self, argv, timeout: float | None = None) -> bytes:
        argv = [str(a) for a in argv]
        self.log.append(argv)
        png = self.states[self.state].get("png")
        if argv == ["screencap", "-p"] and isinstance(png, bytes):
            return png
        raise AdbError("exit_nonzero", f"the fixture does not answer {' '.join(argv)}")


PROVIDERS = [MobileInput, MobileCli]

__all__ = ["ADB_ENV", "ADB_UNSAFE", "AdbError", "AdbRunner", "COMMANDS", "DEFAULT_ADB_HOME", "DEFAULT_PORT", "FixtureAdb",
           "INTENT_ACTIONS", "KEYCODES", "MobileCli", "MobileDevice", "MobileInput", "NOT_CONNECTED", "NOT_LOOPBACK",
           "NO_ADB", "NO_SERVER", "PRACTICE_NOT_RUNNING", "PRACTICE_SERIAL", "PROVIDERS", "ROLE_OF", "UNTYPEABLE",
           "adb_reason", "build", "command", "connected_reason", "describe", "device_for", "hierarchy_text", "hows_of",
           "listener_reason", "listening", "loopback_serial", "nodes_from_portal", "nodes_from_xml", "parse_focus", "parse_rows", "pick",
           "practice_phone", "read_facts", "role_of", "safe_xml", "serial_reason", "typeable", "value_source"]
