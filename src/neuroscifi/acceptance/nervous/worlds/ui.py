"""The widget model under families D (accessibility tree) and E (phone) (SPEC 17.2): an in-memory application over a
record store, rendered after every action as a tree of widgets, so a task is a real state change and not a static
file. a11y.py shows the tree as an AT-SPI-shaped accessible hierarchy; phone.py lays it out as a uiautomator dump
with bounds and takes taps, typed text and key events. Tasks and checkers do not depend on how the tree is shown or
produced: a live Android device (worlds/phone_live.py, another lane) can stand in for phone.py. Standard library
only; imports only `worlds.*` (rule R4).

A widget is Node(key, role, name, value, states, handlers, children). Roles: window, heading, label, list,
list_item, button, check_box, toggle, combo, option, radio, text_entry, dialog, section. `key` is internal (never shown
to an agent); `handlers` maps an action word (ACTIONS) to what it does.

Two application shapes: LIST apps (records, notes, todo: a list, a detail screen, an edit dialog or page or inline
editor, a delete confirmation, a move chooser, a new-record dialog) and SETTINGS apps (sections whose switches and
choosers apply at once, text fields applied by the section's Save, advanced fields behind a disclosure).

SKINS: standard (check boxes, combo boxes, edit dialog), switches (toggles, radio groups, an edit page), compact
(inline editing on the detail screen), and the POOR skin unlabelled (icon buttons with no name, fields with no name:
the visible label is a separate label widget before the field).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import store

ACTIONS = ("click", "activate", "toggle", "press", "set_text", "type", "delete_char", "focus")
SKINS = {
    "standard": {"bool": "check_box", "choice": "combo", "edit": "dialog", "named": True, "poor": False},
    "switches": {"bool": "toggle", "choice": "radio", "edit": "page", "named": True, "poor": False},
    "compact": {"bool": "check_box", "choice": "combo", "edit": "inline", "named": True, "poor": False},
    "unlabelled": {"bool": "toggle", "choice": "combo", "edit": "dialog", "named": False, "poor": True},
}
POOR_SKINS = tuple(s for s, k in SKINS.items() if k["poor"])
WORDS = {"save": ("Save", "Apply"), "cancel": ("Cancel", "Close"), "edit": ("Edit", "Change"),
         "delete": ("Delete", "Remove"), "move": ("Move", "Transfer"), "add": ("Add", "New"),
         "back": ("Back", "Return"),
         "advanced": ("Advanced", "More options"), "confirm": ("Delete", "Remove it")}
# the order of the buttons on each screen (how the reference finds an unnamed icon button)
BUTTONS = {"list": ("add",), "detail": ("edit", "delete", "move", "back"), "dialog": ("save", "cancel"),
           "confirm": ("confirm", "cancel"), "move": ("move", "cancel"), "section": ("save",)}


@dataclass
class Node:
    key: str
    role: str
    name: str = ""
    value: object = None
    states: frozenset = frozenset()
    handlers: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    word: str | None = None          # the action word of a button (save, edit, ...), for the reference driver

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


class UiError(RuntimeError):
    """An action the application does not offer on that widget (a stale widget, an unknown action)."""


class TreeApp:
    def __init__(self, world, skin: str, words: int, order: list):
        if skin not in SKINS:
            raise UiError(f"unknown skin {skin}")
        self.w, self.k, self.wix, self.order = world, SKINS[skin], words, order
        self.reset_view()

    # ---- view state ----
    def reset_view(self) -> None:
        state = self.w.store.read() if self.w.store is not None else self.w._initial
        self.settings = state["app"] == "settings"
        self.screen, self.rid, self.dialog = ("settings" if self.settings else "list"), None, None
        self.draft, self.expanded, self.open_combo, self.error, self.focus = {}, set(), None, None, None

    def word(self, key: str) -> str:
        return WORDS[key][self.wix]

    def state(self) -> dict:
        return self.w.store.read()

    def fields(self, state, *, advanced=None, section=None):
        by = {f["name"]: f for f in state["schema"]["fields"]}
        out = []
        for n in self.order:
            f = by[n]
            if advanced is not None and bool(f.get("advanced")) != advanced:
                continue
            if section is not None and f.get("section") != section:
                continue
            out.append(f)
        return out

    def title(self, state, rid) -> str:
        return str(state["records"][rid]["f"][state["schema"]["title"]])

    # ---- rendering ----
    def render(self) -> Node:
        state = self.state()
        sch = state["schema"]
        win = Node("win", "window", sch["plural"].capitalize() if not self.settings else "Settings")
        if self.open_combo:
            win.children.append(self._combo_popup(state))
            return win
        if self.dialog:
            win.children.append(self._dialog(state))
            return win
        if self.settings:
            win.children += self._settings(state)
        elif self.screen == "list":
            win.children += self._list(state)
        elif self.screen == "edit":
            win.children.append(self._editor(state, "editpage", "section"))
        else:
            win.children += self._detail(state)
        return win

    def _button(self, key: str, word: str, handler, name: str | None = None) -> Node:
        return Node(key, "button", (name or self.word(word)) if self.k["named"] else "",
                    handlers={"click": handler}, word=word)

    def _notice(self, state) -> list:
        return [Node("notice", "label", state["notice"])] if state.get("notice") else []

    def _list(self, state) -> list:
        sch = state["schema"]
        items = [Node(f"item:{rid}", "list_item", self.title(state, rid), value=state["records"][rid]["list"],
                      handlers={"activate": self._opener(rid), "click": self._opener(rid)})
                 for rid in state["order"]]
        return [Node("h", "heading", sch["plural"].capitalize()), *self._notice(state),
                Node("list", "list", sch["plural"].capitalize(), children=items),
                self._button("btn:add", "add", self._new, f"{self.word('add')} {sch['noun']}")]

    def _opener(self, rid):
        def go(_=None):
            self.screen, self.rid, self.error = "detail", rid, None
            if self.k["edit"] == "inline":
                self._start_draft(rid)
        return go

    def _start_draft(self, rid) -> None:
        state = self.state()
        self.draft = {f["name"]: state["records"][rid]["f"][f["name"]] for f in self.fields(state)}

    def _detail(self, state) -> list:
        rid = self.rid
        if rid not in state["records"]:
            self.screen, self.rid = "list", None
            return self._list(state)
        rec = state["records"][rid]
        out = [Node("h", "heading", self.title(state, rid)), *self._notice(state)]
        if self.k["edit"] == "inline":
            out.append(self._editor(state, "inline", "section"))
        else:
            for f in self.fields(state):
                v = rec["f"][f["name"]]
                shown = ("Yes" if v else "No") if f["type"] == "bool" else str(v)
                out.append(Node(f"show:{f['name']}", "label", f"{f['label']}: {shown}"))
        out.append(Node("show:_list", "label", f"{state['schema']['list_word'].capitalize()}: {rec['list']}"))
        if self.k["edit"] != "inline":
            out.append(self._button("btn:edit", "edit", self._edit))
        out += [self._button("btn:delete", "delete", lambda _=None: self._open("confirm")),
                self._button("btn:move", "move", self._move_open),
                self._button("btn:back", "back", self._back)]
        return out

    def _edit(self, _=None) -> None:
        self._start_draft(self.rid)
        self.error = None
        if self.k["edit"] == "page":
            self.screen = "edit"
        else:
            self.dialog = "edit"

    def _new(self, _=None) -> None:
        state = self.state()
        self.draft = {f["name"]: (False if f["type"] == "bool" else "") for f in self.fields(state)}
        self.draft["_list"] = state["schema"]["lists"][0]
        self.dialog, self.error = "new", None

    def _move_open(self, _=None) -> None:
        self.draft = {"_list": self.state()["records"][self.rid]["list"]}
        self.dialog, self.error = "move", None

    def _open(self, which) -> None:
        self.dialog, self.error = which, None

    def _back(self, _=None) -> None:
        if self.dialog:
            self.dialog, self.error, self.open_combo = None, None, None
        elif self.screen == "edit":
            self.screen = "detail"
        elif self.screen == "detail":
            self.screen, self.rid = "list", None

    def _control(self, state, f, value, prefix, setter, *, list_field=False) -> list:
        """The widget(s) of one field: in the unlabelled skin a separate label precedes a nameless control."""
        name = f["label"] if self.k["named"] else ""
        key = f"{prefix}:{f['name']}"
        lead = [] if self.k["named"] else [Node(f"{key}:label", "label", f["label"])]
        kind = f["type"]
        if kind == "bool":
            role = self.k["bool"]
            states = frozenset({"checkable"} | ({"checked"} if value else set()))
            return lead + [Node(key, role, name, value=bool(value), states=states,
                                handlers={"toggle": lambda _=None: setter(not value),
                                          "click": lambda _=None: setter(not value)})]
        if kind == "choice":
            if self.k["choice"] == "radio" and not list_field:
                radios = [Node(f"{key}={c}", "radio", c, value=c == value,
                               states=frozenset({"checkable"} | ({"checked"} if c == value else set())),
                               handlers={"click": (lambda c: lambda _=None: setter(c))(c)}) for c in f["choices"]]
                return lead + [Node(key, "section", name, children=radios)]
            return lead + [Node(key, "combo", name, value=value or "", states=frozenset({"expandable"}),
                                handlers={"press": lambda _=None: self._combo(key, f, setter),
                                          "click": lambda _=None: self._combo(key, f, setter)})]
        text = "" if value is None else str(value)

        def put(v):
            setter(v)

        return lead + [Node(key, "text_entry", name, value=text,
                            states=frozenset({"editable", "focusable"} | ({"focused"} if self.focus == key else set())),
                            handlers={"set_text": put, "focus": lambda _=None: setattr(self, "focus", key),
                                      "click": lambda _=None: setattr(self, "focus", key),
                                      "type": lambda s: put(text + s), "delete_char": lambda _=None: put(text[:-1])})]

    def _combo(self, key, f, setter) -> None:
        self.open_combo = (key, f, setter)

    def _combo_popup(self, state) -> Node:
        key, f, setter = self.open_combo

        def choose(c):
            def go(_=None):
                self.open_combo = None
                setter(c)
            return go
        opts = [Node(f"{key}={c}", "option", c, handlers={"click": choose(c)}) for c in f["choices"]]
        return Node(f"{key}:popup", "list", f["label"], children=opts)

    def _draft_setter(self, name):
        def put(v):
            self.draft[name] = v
        return put

    def _editor(self, state, prefix, role) -> Node:
        kids = []
        if self.error:
            kids.append(Node("error", "label", self.error))
        for f in self.fields(state):
            kids += self._control(state, f, self.draft.get(f["name"]), prefix, self._draft_setter(f["name"]))
        if self.dialog == "new":
            lf = {"name": "_list", "label": state["schema"]["list_word"].capitalize(), "type": "choice",
                  "choices": state["schema"]["lists"]}
            kids += self._control(state, lf, self.draft.get("_list"), prefix, self._draft_setter("_list"),
                                  list_field=True)
        kids.append(self._button(f"{prefix}:save", "save", self._save))
        if prefix != "inline":
            kids.append(self._button(f"{prefix}:cancel", "cancel", self._back))
        return Node(prefix, role, "", children=kids)

    def _dialog(self, state) -> Node:
        if self.dialog in ("edit", "new"):
            sch = state["schema"]
            title = f"{self.word('edit')} {self.title(state, self.rid)}" if self.dialog == "edit" else \
                f"{self.word('add')} {sch['noun']}"
            d = self._editor(state, self.dialog, "dialog")
            d.name = title
            return d
        if self.dialog == "confirm":
            title = self.title(state, self.rid)
            return Node("confirm", "dialog", f"{self.word('delete')} {title}?", children=[
                Node("confirm:text", "label", f"{self.word('delete')} {title}?"),
                self._button("confirm:yes", "confirm", self._remove),
                self._button("confirm:no", "cancel", self._back)])
        lf = {"name": "_list", "label": state["schema"]["list_word"].capitalize(), "type": "choice",
              "choices": state["schema"]["lists"]}
        kids = ([Node("error", "label", self.error)] if self.error else []) + \
            self._control(state, lf, self.draft.get("_list"), "move", self._draft_setter("_list"), list_field=True)
        return Node("move", "dialog", self.word("move"), children=kids + [
            self._button("move:go", "move", self._move), self._button("move:cancel", "cancel", self._back)])

    # ---- changes ----
    def _apply(self, fn) -> bool:
        try:
            self.w.store.mutate(fn)
        except store.OpError as exc:
            self.error = str(exc)
            return False
        self.error = None
        return True

    def _save(self, _=None) -> None:
        state = self.state()
        if self.dialog == "new":
            values = {k: v for k, v in self.draft.items() if k != "_list" and v not in ("", None)}
            lst = self.draft.get("_list")
            if self._apply(lambda s: store.create(s, values, lst)):
                self.dialog = None
            return
        rec = state["records"][self.rid]["f"]
        changed = {k: v for k, v in self.draft.items() if k in rec and v != rec[k] and str(v) != str(rec[k])}
        if self._apply(lambda s: store.update(s, self.rid, changed)):
            self.dialog = None
            if self.screen == "edit":
                self.screen = "detail"
            if self.k["edit"] == "inline":
                self._start_draft(self.rid)

    def _remove(self, _=None) -> None:
        rid = self.rid
        if self._apply(lambda s: store.remove(s, rid)):
            self.dialog, self.screen, self.rid = None, "list", None

    def _move(self, _=None) -> None:
        rid, lst = self.rid, self.draft.get("_list")
        if self._apply(lambda s: store.move(s, rid, lst)):
            self.dialog = None

    # ---- settings ----
    def _settings(self, state) -> list:
        rid = state["order"][0]
        rec = state["records"][rid]["f"]
        out = [Node("h", "heading", "Settings"), *self._notice(state)]
        if self.error:
            out.append(Node("error", "label", self.error))
        sections = []
        for f in self.fields(state):
            if f.get("section") not in sections:
                sections.append(f.get("section"))
        for i, sec in enumerate(sections):
            kids = []
            for adv in (False, True):
                fs = self.fields(state, advanced=adv, section=sec)
                if not fs:
                    continue
                if adv:
                    key = f"s{i}:adv"
                    opened = key in self.expanded
                    kids.append(Node(key, "button", self.word("advanced") if self.k["named"] else "",
                                     states=frozenset({"expandable"} | ({"expanded"} if opened else set())),
                                     handlers={"click": (lambda k: lambda _=None: self._disclose(k))(key)},
                                     word="advanced"))
                    if not opened:
                        continue
                for f in fs:
                    kids += self._control(state, f, self._setting_value(rec, f), f"s{i}", self._setting_setter(f))
            if any(f["type"] in ("text", "number", "date") for f in self.fields(state, section=sec)):
                kids.append(self._button(f"s{i}:save", "save", (lambda sec: lambda _=None: self._save_texts(sec))(sec)))
            out.append(Node(f"sec:{i}", "section", sec, children=[Node(f"sec:{i}:h", "heading", sec), *kids]))
        return out

    def _disclose(self, key) -> None:
        self.expanded ^= {key}

    def _setting_value(self, rec, f):
        if f["type"] in ("text", "number", "date") and f["name"] in self.draft:
            return self.draft[f["name"]]
        return rec[f["name"]]

    def _setting_setter(self, f):
        name = f["name"]
        if f["type"] in ("text", "number", "date"):
            return self._draft_setter(name)

        def apply(v):
            rid = self.state()["order"][0]
            self._apply(lambda s: store.update(s, rid, {name: v}))
        return apply

    def _save_texts(self, sec) -> None:
        state = self.state()
        rid = state["order"][0]
        rec = state["records"][rid]["f"]
        changed = {f["name"]: self.draft[f["name"]] for f in self.fields(state, section=sec)
                   if f["name"] in self.draft and str(self.draft[f["name"]]) != str(rec[f["name"]])}
        if self._apply(lambda s: store.update(s, rid, changed)):
            for f in self.fields(state, section=sec):
                self.draft.pop(f["name"], None)

    # ---- acting ----
    def act(self, key: str, action: str, value=None) -> None:
        """Do `action` on the widget `key` of the current tree; UiError if the tree no longer has it."""
        if action not in ACTIONS:
            raise UiError(f"unknown action {action}")
        for node in self.render().walk():
            if node.key == key:
                handler = node.handlers.get(action)
                if handler is None:
                    raise UiError(f"the {node.role} does not offer {action}")
                handler(value)
                return
        raise UiError("that widget is gone (defunct)")

    def back(self) -> None:
        if self.open_combo:
            self.open_combo = None
        else:
            self._back()


class DriveError(RuntimeError):
    """A scripted plan could not be carried out through the tree (the reference must never raise it)."""


CONTROL_ROLES = ("text_entry", "check_box", "toggle", "combo", "section")


class PlanRunner:
    """Carries an abstract plan (records.py) out through a SURFACE: what an agent sees and does. A surface gives
    snapshot() -> elements in document order ({"role", "name", "value", "checked", "handle"}, roles as above),
    click(element), set_text(element, text), and by_word(word) -> the element of an unnamed icon button (the one
    place the reference uses the world's own knowledge: in the unlabelled skin no name tells the buttons apart; the
    action itself still goes through the surface). A field is found by its name, or in the unlabelled skin as the
    control right after the label that shows its name."""

    def __init__(self, surface, app: TreeApp):
        self.s, self.app = surface, app

    def find(self, roles, name, *, prefix=False, after=-1):
        for i, el in enumerate(self.s.snapshot()):
            if i <= after or el["role"] not in roles:
                continue
            if el["name"] == name or (prefix and name and el["name"].startswith(name)):
                return i, el
        raise DriveError(f"nothing named {name!r} among {roles}")

    def button(self, word: str, name: str | None = None) -> None:
        if self.app.k["named"]:
            _, el = self.find(("button",), name or self.app.word(word), prefix=True)
        else:
            el = self.s.by_word(word)
        self.s.click(el)

    def control(self, label: str):
        if self.app.k["named"]:
            return self.find(CONTROL_ROLES, label)
        i, _ = self.find(("label",), label)
        els = self.s.snapshot()
        if i + 1 >= len(els) or els[i + 1]["role"] not in CONTROL_ROLES:
            raise DriveError(f"no control follows the label {label!r}")
        return i + 1, els[i + 1]

    def set_value(self, f: dict, value) -> None:
        i, el = self.control(f["label"])
        role = el["role"]
        if role == "text_entry":
            self.s.set_text(el, "" if value is None else str(value))
        elif role in ("check_box", "toggle"):
            if bool(el["checked"]) != bool(value):
                self.s.click(el)
        elif role == "combo":
            if el["value"] != value:
                self.s.click(el)
                _, opt = self.find(("option",), str(value))
                self.s.click(opt)
        elif role == "section":
            _, radio = self.find(("radio",), str(value), after=i)
            if not radio["checked"]:
                self.s.click(radio)
        else:
            raise DriveError(f"cannot set a {role}")

    def open_record(self, title: str) -> None:
        self.home()
        _, el = self.find(("list_item",), title)
        self.s.click(el)

    def home(self) -> None:
        for _ in range(4):
            if any(e["role"] == "list" for e in self.s.snapshot()) or self.app.settings:
                return
            self.s.back()
        raise DriveError("could not get back to the list")

    def fields(self):
        state = self.app.state()
        return {f["name"]: f for f in state["schema"]["fields"]}, state

    def run(self, plan) -> None:
        for step in plan:
            getattr(self, "do_" + step[0])(*step[1:])
            if self.app.error:
                raise DriveError(self.app.error)
            if not self.app.settings:
                self.home()

    def do_update(self, title, values) -> None:
        by, state = self.fields()
        if self.app.settings:
            return self._settings(values, by, state)
        self.open_record(title)
        if self.app.k["edit"] != "inline":
            self.button("edit")
        for name, value in values.items():
            self.set_value(by[name], value)
        self.button("save")
        if self.app.error:
            raise DriveError(self.app.error)
        if self.app.k["edit"] != "dialog":
            self.s.back()

    def do_create(self, list_name, values) -> None:
        by, state = self.fields()
        self.home()
        self.button("add", f"{self.app.word('add')} {state['schema']['noun']}")
        for name, value in values.items():
            self.set_value(by[name], value)
        if list_name:
            self.set_value({"label": state["schema"]["list_word"].capitalize()}, list_name)
        self.button("save")

    def do_remove(self, title) -> None:
        self.open_record(title)
        self.button("delete")
        self.button("confirm")

    def do_move(self, title, list_name) -> None:
        _, state = self.fields()
        self.open_record(title)
        self.button("move")
        self.set_value({"label": state["schema"]["list_word"].capitalize()}, list_name)
        self.button("move")
        self.s.back()

    def _settings(self, values, by, state) -> None:
        sections = []
        for g in self.app.fields(state):
            if g.get("section") not in sections:
                sections.append(g.get("section"))
        for name, value in values.items():
            f = by[name]
            i = sections.index(f.get("section"))
            if f.get("advanced") and f"s{i}:adv" not in self.app.expanded:
                self._section_button(f.get("section"), i, "advanced")
            self.set_value(f, value)
            if f["type"] in ("text", "number", "date"):
                self._section_button(f.get("section"), i, "save")

    def _section_button(self, section, index, word) -> None:
        """A section's own button (its advanced disclosure or its Save): the first so named after the section's
        heading, or in the unlabelled skin the section's icon button for that word."""
        if not self.app.k["named"]:
            self.s.click(self.s.by_word(word, scope=f"s{index}:"))
            return
        i, _ = self.find(("heading", "label"), section)
        _, el = self.find(("button",), self.app.word(word), after=i)
        self.s.click(el)


__all__ = ["ACTIONS", "BUTTONS", "CONTROL_ROLES", "DriveError", "Node", "POOR_SKINS", "PlanRunner", "SKINS",
           "TreeApp", "UiError", "WORDS"]
