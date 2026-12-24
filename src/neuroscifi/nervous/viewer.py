"""An opted-in active Okular window, in the receiving account's D-Bus session. No launch or keyboard input."""
import os
import time

from .levels import structure_atspi as tree


class Okular:
    def __init__(self):
        from gi.repository import Gio, GLib
        self.gio, self.variant = Gio, GLib.Variant
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.source = tree._atspi()
        names = self.bus_call("ListNames")[0]
        owners = {self.bus_call("GetNameOwner", "(s)", name)[0] for name in names
                  if name == "org.kde.okular" or name.startswith("org.kde.okular-")}
        if len(owners) != 1:
            raise ValueError("ambiguous viewer")
        self.owner = owners.pop()
        self.pid = self.bus_call("GetConnectionUnixProcessID", "(s)", self.owner)[0]

    def bus_call(self, method, signature=None, *args):
        return self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method,
                                  self.variant(signature, args) if signature else None, None,
                                  self.gio.DBusCallFlags.NO_AUTO_START, 700, None).unpack()

    def call(self, method, signature=None, *args):
        return self.bus.call_sync(self.owner, "/okular", "org.kde.okular", method,
                                  self.variant(signature, args) if signature else None, None,
                                  self.gio.DBusCallFlags.NO_AUTO_START, 900, None).unpack()

    def focused(self):
        desktop = self.source.get_desktop(0)
        apps = [a for a in tree._children(desktop) if (tree._name(a) or "").casefold() == "okular"
                and a.get_process_id() == self.pid]
        if len(apps) != 1:
            return False
        frames = [f for f in tree._children(apps[0]) if tree._role(f) in tree.FRAME_ROLES]
        return len(frames) == 1 and {"active", "showing"} <= tree.state_names(frames[0])


def present(path, page, stop, *, adapter=Okular):
    """Only navigate an empty viewer or this exact file. Reconcile state after each call, never blindly retry."""
    if not os.path.isabs(path) or type(page) is not int or not 1 <= page <= 750:
        return False
    reader = adapter()

    def ready():
        return not stop() and reader.focused()

    def current():
        return reader.call("currentDocument")[0]

    if not ready() or current() not in ("", path):
        return False
    if current() == "":
        if not ready():
            return False
        reader.call("openDocument", "(s)", path)
    moved = False
    for _ in range(30):
        if not ready():
            return False
        document = current()
        if document and document != path:
            return False
        if document == path:
            at = reader.call("currentPage")[0]
            if at == page:
                return ready() and current() == path and reader.call("currentPage")[0] == page
            if at and not moved and ready() and current() == path:
                reader.call("goToPage", "(u)", page)
                moved = True
        time.sleep(.08)
    return False
