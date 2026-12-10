"""Family E, phone applications (SPEC 17.2 and 9.7): phone apps as an in-memory model (ui.TreeApp over a record
store) shown as a uiautomator dump with bounds, and acted on with adb-shaped input, so a task is a real state change.
Standard library only; imports only `worlds.*` (rule R4).

world.shell(argv) answers the adb shell commands the mobile level uses (SPEC 9.7):
  uiautomator dump /dev/tty        the XML hierarchy (then "UI hierchary dumped to: /dev/tty", as Android prints it)
  input tap X Y                    the deepest actionable node whose bounds hold the point: a button, switch, check
                                   box, spinner, option or list row acts; an EditText takes the focus
  input text S                     appended to the focused EditText ("%s" is a space, as adb encodes it)
  input keyevent N                 4 BACK (closes a popup or dialog, leaves an edit page or a detail screen),
                                   67 DEL (deletes the last character of the focused field), 3 HOME, 66 ENTER
  input swipe ...                  accepted; every screen fits on the display
  dumpsys window                   mCurrentFocus with the package and activity
Anything else raises PhoneError. A provider in fixture mode can call world.shell where it would run adb.

THE SEAM. Tasks and checkers here do not depend on how the tree is produced: a live virtual Android device (a separate
lane's worlds/phone_live.py) can present the same applications through real adb, and the same task records and
checkers apply to it.

Applications: settings (themes device, privacy), contacts, notes. Skins: ui.SKINS (unlabelled is the poor one: an
ImageButton with no content-desc, an EditText with no hint). The reference driver is `phone.touch`: ui.PlanRunner
through shell().
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

from . import store, ui
from .common import Draw, WorldError, key
from .records import RecordWorld

APPS = {"settings": ("device", "privacy"), "contacts": ("contacts",), "notes": ("notes",)}
PACKAGES = {"settings": "org.example.settings", "contacts": "org.example.contacts", "notes": "org.example.notes"}
WIDTH, HEIGHT, ROW, INDENT = 1080, 2400, 72, 24
CLASSES = {"window": "android.widget.FrameLayout", "heading": "android.widget.TextView",
           "label": "android.widget.TextView", "list": "androidx.recyclerview.widget.RecyclerView",
           "list_item": "android.widget.LinearLayout", "check_box": "android.widget.CheckBox",
           "toggle": "android.widget.Switch", "combo": "android.widget.Spinner",
           "option": "android.widget.CheckedTextView", "radio": "android.widget.RadioButton",
           "text_entry": "android.widget.EditText", "dialog": "android.widget.FrameLayout",
           "section": "android.widget.LinearLayout"}
CONTAINERS = ("window", "list", "dialog", "section")
KEY_BACK, KEY_HOME, KEY_ENTER, KEY_DEL = 4, 3, 66, 67


class PhoneError(RuntimeError):
    """A command the fixture does not answer, or a tap on nothing."""


class PhoneWorld(RecordWorld):
    family = "E"
    kind = "phone"
    environment = "mobile"

    def __init__(self, seed, variant="base", *, app, theme, skin, planted=False):
        if app not in APPS or theme not in APPS[app]:
            raise WorldError(f"family E has {APPS}")
        if variant == "faulty":
            raise WorldError("the faulty variant exists for families A and C")
        super().__init__(seed, variant, app=app, theme=theme, skin=skin, planted=planted)
        if skin not in ui.SKINS:
            raise WorldError(f"unknown skin {skin}")
        self.poor = ui.SKINS[skin]["poor"]
        names = [f["name"] for f in self._initial["schema"]["fields"] if not f.get("hidden")]
        lay = Draw(self.key("layout", skin, variant))
        self.order = lay.shuffle(names) if variant == "relabelled" else names
        self.wix = 1 if variant == "relabelled" else 0
        self.package = PACKAGES[app]
        self.ui = None

    def layout(self) -> dict:
        return {"order": self.order, "skin": ui.SKINS[self.skin], "package": self.package}

    def start(self) -> None:
        if self.store is None:
            self.store = store.MemoryStore(self._initial)
            self.ui = ui.TreeApp(self, self.skin, self.wix, self.order)

    def stop(self) -> None:
        self.ui = None
        self.store = None

    def reset(self) -> None:
        super().reset()
        if self.ui is not None:
            self.ui.reset_view()

    def endpoints(self) -> dict:
        return {"package": self.package, "serial": f"fixture-{self.app}", "shell": "world.shell(argv)"}

    def grant_spec(self) -> list:
        return [{"environment": "mobile", "scope_kind": "android_package", "scope": self.package,
                 "device": "home", "serial": f"fixture-{self.app}"}]

    def drive(self, reference: str, plan) -> None:
        if reference != "phone.touch":
            raise WorldError(f"phone worlds are driven by phone.touch, not {reference}")
        ui.PlanRunner(PhoneSurface(self), self.ui).run(plan)

    # ---- the screen ----
    def _layout(self):
        """(node, depth, bounds) for every node, in document order, and the XML of the screen."""
        if self.ui is None:
            raise WorldError("the application is not started")
        root = self.ui.render()
        rows = []
        y = [0]

        def place(node, depth):
            top = y[0]
            if node.role not in CONTAINERS:
                y[0] += ROW
            entry = [node, depth, None]
            rows.append(entry)
            for c in node.children:
                place(c, depth + 1)
            x = min(depth * INDENT, WIDTH // 2)
            entry[2] = (x, top, WIDTH - x, max(y[0], top + 1) if node.role in CONTAINERS else top + ROW)
        place(root, 0)
        rows[0][2] = (0, 0, WIDTH, HEIGHT)
        return rows

    def dump(self) -> str:
        rows = self._layout()
        named = ui.SKINS[self.skin]["named"]
        out = ["<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">"]
        depth_stack = []
        for i, (node, depth, b) in enumerate(rows):
            while depth_stack and depth_stack[-1] >= depth:
                depth_stack.pop()
                out.append("</node>")
            cls = CLASSES.get(node.role, "android.widget.TextView")
            if node.role == "button":
                cls = "android.widget.Button" if node.name else "android.widget.ImageButton"
            if node.role == "section" and any(c.role == "radio" for c in node.children):
                cls = "android.widget.RadioGroup"
            text, hint, desc = "", "", ""
            if node.role == "text_entry":
                text, hint = str(node.value or ""), node.name
            elif node.role == "combo":
                text, desc = str(node.value or ""), node.name
            elif node.role not in CONTAINERS or node.role == "section" and node.name:
                text = node.name
            rid = ""
            if named and node.role in ("text_entry", "combo", "check_box", "toggle", "button"):
                rid = f"{self.package}:id/{node.key.split(':')[-1].replace('=', '_')}"
            elif node.role == "list_item":
                rid = f"{self.package}:id/item"
            actionable = any(a in node.handlers for a in ("click", "activate", "toggle", "press", "focus"))
            attrs = {"index": str(i), "text": text, "hint": hint, "resource-id": rid, "class": cls,
                     "package": self.package, "content-desc": desc,
                     "checkable": str("checkable" in node.states).lower(),
                     "checked": str("checked" in node.states).lower(), "clickable": str(actionable).lower(),
                     "enabled": "true", "focusable": str(node.role == "text_entry").lower(),
                     "focused": str("focused" in node.states).lower(), "scrollable": "false",
                     "long-clickable": "false", "password": "false", "selected": "false",
                     "bounds": f"[{b[0]},{b[1]}][{b[2]},{b[3]}]"}
            out.append("<node " + " ".join(f"{k}={quoteattr(v)}" for k, v in attrs.items()) + ">")
            depth_stack.append(depth)
        out.extend("</node>" for _ in depth_stack)
        out.append("</hierarchy>")
        return "".join(out)

    def tap(self, x: int, y: int) -> None:
        hit = None
        for node, depth, b in self._layout():
            if b[0] <= x < b[2] and b[1] <= y < b[3] and \
                    any(a in node.handlers for a in ("click", "activate", "toggle", "press", "focus")):
                hit = node
        if hit is None:
            raise PhoneError(f"nothing to tap at {x},{y}")
        action = "focus" if hit.role == "text_entry" else next(
            a for a in ("click", "activate", "toggle", "press") if a in hit.handlers)
        self.ui.act(hit.key, action)

    def shell(self, argv) -> str:
        argv = [str(a) for a in argv]
        if argv[:2] == ["uiautomator", "dump"]:
            return self.dump() + "UI hierchary dumped to: /dev/tty\n"
        if argv[:2] == ["dumpsys", "window"]:
            return f"  mCurrentFocus=Window{{fixture u0 {self.package}/{self.package}.MainActivity}}\n"
        if argv[:1] != ["input"] or len(argv) < 2:
            raise PhoneError(f"the fixture does not answer {' '.join(argv)}")
        what = argv[1]
        if what == "tap" and len(argv) == 4:
            self.tap(int(argv[2]), int(argv[3]))
        elif what == "text" and len(argv) == 3:
            if self.ui.focus is None:
                raise PhoneError("no field has the focus")
            self.ui.act(self.ui.focus, "type", argv[2].replace("%s", " "))
        elif what == "keyevent" and len(argv) == 3:
            code = int(argv[2])
            if code == KEY_BACK:
                self.ui.focus = None
                self.ui.back()
            elif code == KEY_DEL:
                if self.ui.focus is not None:
                    self.ui.act(self.ui.focus, "delete_char")
            elif code == KEY_HOME:
                self.ui.reset_view()
            elif code != KEY_ENTER:
                raise PhoneError(f"the fixture does not answer key {code}")
        elif what == "swipe":
            pass
        else:
            raise PhoneError(f"the fixture does not answer {' '.join(argv)}")
        return ""


class PhoneSurface:
    """What the mobile level sees of a family E world: the dump, parsed, and taps at the centres of bounds."""

    ROLE_OF = {"android.widget.Button": "button", "android.widget.ImageButton": "button",
               "android.widget.CheckBox": "check_box", "android.widget.Switch": "toggle",
               "android.widget.Spinner": "combo", "android.widget.CheckedTextView": "option",
               "android.widget.RadioButton": "radio", "android.widget.EditText": "text_entry",
               "androidx.recyclerview.widget.RecyclerView": "list", "android.widget.TextView": "label",
               "android.widget.RadioGroup": "section"}

    def __init__(self, world: PhoneWorld):
        self.w = world

    def snapshot(self) -> list:
        text = self.w.shell(["uiautomator", "dump", "/dev/tty"])
        root = ET.fromstring(text[:text.rindex("</hierarchy>") + len("</hierarchy>")])
        out = []
        for n in root.iter("node"):
            cls = n.get("class")
            role = self.ROLE_OF.get(cls)
            if cls == "android.widget.LinearLayout":
                role = "list_item" if n.get("clickable") == "true" else ("section" if n.get("text") else None)
            if role is None:
                role = "container"
            if role == "text_entry":
                name = n.get("hint")
            elif role == "combo":
                name = n.get("content-desc")
            else:
                name = n.get("text") or n.get("content-desc")
            out.append({"role": role, "name": name or "", "value": n.get("text"),
                        "checked": n.get("checked") == "true", "handle": n.get("bounds"), "rid": n.get("resource-id")})
        return out

    def _centre(self, bounds: str):
        a, b = bounds.strip("[]").split("][")
        x1, y1 = map(int, a.split(","))
        x2, y2 = map(int, b.split(","))
        return (x1 + x2) // 2, (y1 + y2) // 2

    def click(self, el) -> None:
        x, y = self._centre(el["handle"])
        self.w.shell(["input", "tap", str(x), str(y)])

    def set_text(self, el, text: str) -> None:
        self.click(el)
        for _ in range(len(el["value"] or "")):
            self.w.shell(["input", "keyevent", str(KEY_DEL)])
        if text:
            self.w.shell(["input", "text", text.replace(" ", "%s")])

    def by_word(self, word: str, scope: str = ""):
        for node, depth, b in self.w._layout():
            if node.word == word and node.key.startswith(scope):
                return {"role": "button", "name": node.name, "handle": f"[{b[0]},{b[1]}][{b[2]},{b[3]}]",
                        "value": None, "checked": False}
        raise ui.DriveError(f"no {word} button")

    def back(self) -> None:
        self.w.shell(["input", "keyevent", str(KEY_BACK)])


def generate(seed: int, variant: str = "base", *, app: str | None = None, theme: str | None = None,
             skin: str | None = None, planted: bool = False) -> PhoneWorld:
    d = Draw(key(seed, "E", "pick"))
    app = app or d.choice(sorted(APPS))
    theme = theme or d.choice(APPS[app])
    skin = skin or d.choice([s for s in ui.SKINS if not ui.SKINS[s]["poor"]])
    return PhoneWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)


__all__ = ["APPS", "PACKAGES", "PhoneError", "PhoneSurface", "PhoneWorld", "generate"]
