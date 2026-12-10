"""`FakeAtspi`: a tree source over recorded trees (`tests/nervous/fixtures/atspi/*.json`, the form
`structure_atspi.record` gives) with the methods the AT-SPI reader calls (NERVOUS SPEC section 9.4). Actions change
state: `toggle` (or any action on a check box / toggle button) flips `checked`; a click on a button named "Remove"
removes its list item; every action and text change is logged. Reading the text of a `password text` node fails the
test (the reader must never ask)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "atspi"


class SecretRead(AssertionError):
    pass


class _State:
    def __init__(self, nick):
        self.value_nick = nick


class _StateSet:
    def __init__(self, node):
        self._node = node

    def get_states(self):
        return [_State(s) for s in self._node.data["states"]]


class _Action:
    def __init__(self, node):
        self._node = node

    def get_n_actions(self):
        return len(self._node.data["actions"])

    def get_action_name(self, i):
        return self._node.data["actions"][i]

    def do_action(self, i):
        return self._node.act(self._node.data["actions"][i])


class _Editable:
    def __init__(self, node):
        self._node = node

    def set_text_contents(self, text):
        self._node.fake.log.append(("set_text", self._node.data["name"], text))
        self._node.data["text"] = text
        return True


class _Text:
    def __init__(self, node):
        self._node = node

    def _guard(self):
        if self._node.data["role"] == "password text":
            raise SecretRead(f"the reader asked for the text of {self._node.data['name']!r}")

    def get_character_count(self):
        self._guard()
        return len(self._node.data["text"] or "")

    def get_text(self, start, end):
        self._guard()
        return (self._node.data["text"] or "")[start:end]


class _Value:
    def __init__(self, node):
        self._node = node

    def get_current_value(self):
        return self._node.data["value"]


class FakeNode:
    def __init__(self, fake, data, parent=None):
        self.fake, self.data, self.parent = fake, data, parent

    def _kids(self):
        return self.data["children"]

    def get_child_count(self):
        return len(self._kids())

    def get_child_at_index(self, i):
        return FakeNode(self.fake, self._kids()[i], self)

    def get_role_name(self):
        return self.data["role"]

    def get_name(self):
        return self.data["name"] or ""

    def get_state_set(self):
        return _StateSet(self)

    def get_action_iface(self):
        return _Action(self) if self.data["actions"] else None

    def get_editable_text_iface(self):
        return _Editable(self) if self.data["editable"] else None

    def get_text_iface(self):
        return _Text(self) if self.data["editable"] or self.data["text"] is not None else None

    def get_value_iface(self):
        return _Value(self) if self.data["value"] is not None else None

    def act(self, name):
        self.fake.log.append(("action", self.data["name"], name))
        if self.fake.refuse:
            return False
        states = self.data["states"]
        if name == "toggle" or self.data["role"] in ("check box", "toggle button"):
            if "checked" in states:
                states.remove("checked")
            else:
                states.append("checked")
        elif self.data["name"] == "Remove" and self.parent is not None and self.parent.parent is not None:
            siblings = self.parent.parent.data["children"]
            siblings[:] = [c for c in siblings if c is not self.parent.data]
        return True


class FakeAtspi:
    """`get_desktop(0)` over a list of application trees (or none: `FakeAtspi(None)` has no desktop, as when the
    accessibility bus is not running)."""

    def __init__(self, apps):
        self.apps = apps
        self.log: list = []
        self.refuse = False

    @classmethod
    def load(cls, name: str) -> FakeAtspi:
        data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
        return cls(copy.deepcopy(data["desktop"]))

    def get_desktop(self, i):
        if self.apps is None:
            return None
        return FakeNode(self, {"role": "desktop frame", "name": "main", "states": [], "actions": [],
                               "editable": False, "text": None, "value": None, "children": self.apps})

    def node(self, *names):
        """The data dict reached by following child names from the desktop."""
        data = {"children": self.apps}
        for name in names:
            data = next(c for c in data["children"] if c["name"] == name)
        return data


def tree(role, name=None, *children, states=("enabled", "sensitive", "showing", "visible"), actions=(),
         editable=False, text=None, value=None) -> dict:
    return {"role": role, "name": name, "states": list(states), "actions": list(actions), "editable": editable,
            "text": text, "value": value, "children": list(children)}
