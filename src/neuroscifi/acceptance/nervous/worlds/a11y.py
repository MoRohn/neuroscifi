"""Family D, accessibility-tree applications (SPEC 17.2): desktop applications as an in-memory model (ui.TreeApp
over a record store) shown as an AT-SPI-shaped accessible hierarchy with state transitions, so a task is a real
change of the application's state. Standard library only; imports only `worlds.*` (rule R4).

world.accessible() is the application's root accessible. Each accessible offers the subset of the AT-SPI API that
the structure level's reader uses (SPEC 9.4): get_role_name, get_name, get_description, get_child_count,
get_child_at_index, get_index_in_parent, get_state_set (contains, get_states), get_action_iface (get_n_actions,
get_action_name, do_action), get_editable_text_iface (set_text_contents) and get_text_iface (get_text). Role names
are AT-SPI's ("push button", "check box", "toggle button", "combo box", "menu item", "radio button", "text",
"list item", ...). An accessible is a snapshot: after an action, walk again from accessible(); an action on a widget
the application no longer shows raises A11yError ("defunct"), as AT-SPI does.

Applications: preferences (themes device, privacy, account), address_book (contacts), todo (todo). Skins: ui.SKINS
(unlabelled is the poor one). The reference driver is `a11y.tree`: ui.PlanRunner through this API.
"""
from __future__ import annotations

from . import store, ui
from .common import Draw, WorldError, key
from .records import RecordWorld

APPS = {"preferences": ("device", "privacy", "account"), "address_book": ("contacts",), "todo": ("todo",)}
APP_TITLES = {"preferences": "Preferences", "address_book": "Address Book", "todo": "Tasks"}
ROLE_NAMES = {"window": "frame", "heading": "heading", "label": "label", "list": "list", "list_item": "list item",
              "button": "push button", "check_box": "check box", "toggle": "toggle button", "combo": "combo box",
              "option": "menu item", "radio": "radio button", "text_entry": "text", "dialog": "dialog",
              "section": "panel"}
ROLES_BACK = {v: k for k, v in ROLE_NAMES.items()}
ACTION_ORDER = ("click", "activate", "press", "toggle")
BASE_STATES = ("enabled", "sensitive", "showing", "visible")


class A11yError(RuntimeError):
    """An accessible that is gone, or an action it does not offer."""


class StateSet:
    def __init__(self, states):
        self._s = frozenset(states)

    def contains(self, state: str) -> bool:
        return state in self._s

    def get_states(self) -> list:
        return sorted(self._s)


class _Action:
    def __init__(self, acc, names):
        self._acc, self._names = acc, names

    def get_n_actions(self) -> int:
        return len(self._names)

    def get_action_name(self, i: int) -> str:
        return self._names[i]

    def do_action(self, i: int) -> bool:
        self._acc._do(self._names[i])
        return True


class _EditableText:
    def __init__(self, acc):
        self._acc = acc

    def set_text_contents(self, text: str) -> bool:
        self._acc._do("set_text", text)
        return True


class _Text:
    def __init__(self, text: str):
        self._t = text

    def get_text(self, start: int = 0, end: int = -1) -> str:
        return self._t[start:] if end == -1 else self._t[start:end]

    def get_character_count(self) -> int:
        return len(self._t)


class Accessible:
    """A snapshot of one widget (module docstring)."""

    def __init__(self, world: "A11yWorld", node: ui.Node, index: int = 0):
        self._w, self._node, self._index = world, node, index

    def get_role_name(self) -> str:
        return ROLE_NAMES[self._node.role]

    def get_name(self) -> str:
        return self._node.name

    def get_description(self) -> str:
        return ""

    def get_child_count(self) -> int:
        return len(self._node.children)

    def get_child_at_index(self, i: int) -> "Accessible":
        return Accessible(self._w, self._node.children[i], i)

    def get_index_in_parent(self) -> int:
        return self._index

    def get_state_set(self) -> StateSet:
        return StateSet(set(BASE_STATES) | set(self._node.states))

    def get_action_iface(self):
        names = tuple(a for a in ACTION_ORDER if a in self._node.handlers)
        return _Action(self, names) if names else None

    def get_editable_text_iface(self):
        return _EditableText(self) if "set_text" in self._node.handlers else None

    def get_text_iface(self):
        if self._node.role == "text_entry":
            return _Text(str(self._node.value or ""))
        if self._node.role in ("label", "heading"):
            return _Text(self._node.name)
        return None

    def _do(self, action: str, value=None) -> None:
        try:
            self._w.ui.act(self._node.key, action, value)
        except ui.UiError as exc:
            raise A11yError(str(exc)) from exc


class A11yWorld(RecordWorld):
    family = "D"
    kind = "a11y"
    environment = "desktop"

    def __init__(self, seed, variant="base", *, app, theme, skin, planted=False):
        if app not in APPS or theme not in APPS[app]:
            raise WorldError(f"family D has {APPS}")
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
        self.ui = None               # the running application model (ui.TreeApp), after start()

    def layout(self) -> dict:
        return {"order": self.order, "skin": ui.SKINS[self.skin]}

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

    def accessible(self) -> Accessible:
        if self.ui is None:
            raise WorldError("the application is not started")
        root = self.ui.render()
        root.name = APP_TITLES[self.app]
        return Accessible(self, root)

    def endpoints(self) -> dict:
        return {"application": APP_TITLES[self.app], "tree": "world.accessible()"}

    def grant_spec(self) -> list:
        return [{"environment": "desktop", "scope_kind": "application", "scope": APP_TITLES[self.app],
                 "device": "home"}]

    def drive(self, reference: str, plan) -> None:
        if reference != "a11y.tree":
            raise WorldError(f"accessibility worlds are driven by a11y.tree, not {reference}")
        ui.PlanRunner(A11ySurface(self), self.ui).run(plan)


class A11ySurface:
    """What the structure level sees of a family D world: the accessible tree, walked from the root."""

    def __init__(self, world: A11yWorld):
        self.w = world

    def snapshot(self) -> list:
        out = []

        def walk(acc):
            role = ROLES_BACK[acc.get_role_name()]
            states = acc.get_state_set()
            text = acc.get_text_iface()
            out.append({"role": role, "name": acc.get_name(), "checked": states.contains("checked"),
                        "value": text.get_text(0, -1) if text and role == "text_entry" else
                        (acc._node.value if role == "combo" else None), "handle": acc})
            for i in range(acc.get_child_count()):
                walk(acc.get_child_at_index(i))
        walk(self.w.accessible())
        return out

    def click(self, el) -> None:
        iface = el["handle"].get_action_iface()
        if iface is None:
            raise ui.DriveError(f"the {el['role']} offers no action")
        iface.do_action(0)

    def set_text(self, el, text: str) -> None:
        iface = el["handle"].get_editable_text_iface()
        if iface is None:
            raise ui.DriveError("not editable")
        iface.set_text_contents(text)

    def by_word(self, word: str, scope: str = ""):
        for el in self.snapshot():
            node = el["handle"]._node
            if node.word == word and node.key.startswith(scope):
                return el
        raise ui.DriveError(f"no {word} button")

    def back(self) -> None:
        for word in ("cancel", "back"):
            try:
                self.click(self.by_word(word))
                return
            except ui.DriveError:
                continue
        raise ui.DriveError("no way back")


def generate(seed: int, variant: str = "base", *, app: str | None = None, theme: str | None = None,
             skin: str | None = None, planted: bool = False) -> A11yWorld:
    d = Draw(key(seed, "D", "pick"))
    app = app or d.choice(sorted(APPS))
    theme = theme or d.choice(APPS[app])
    skin = skin or d.choice([s for s in ui.SKINS if not ui.SKINS[s]["poor"]])
    return A11yWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)


__all__ = ["A11yError", "A11ySurface", "A11yWorld", "APPS", "APP_TITLES", "Accessible", "ROLE_NAMES", "generate"]
