"""The console's "Add a device" (ADR-043): two QR codes for the owner's phone camera, made from what the running Pocket
bridge reports over its owner-only control socket (pocket/server.py `request_invitation`).

Code 1 opens the phone setup page (plain HTTP on the LAN: the CA certificate and the steps, nothing secret). Code 2 is
the Pocket app's https:// URL with the one-use pairing code in its fragment, which a browser never sends to a server;
Pocket reads it, removes it from the address bar and pairs when the person taps Pair. Both are drawn by the console
page from the module matrices returned here, so no image or markup crosses from the bridge into the page.
"""
from __future__ import annotations

from pathlib import Path

QR_ERROR = "m"     # 15 % recovery: a phone camera reads it off a laptop screen at an angle


def pocket_db(server) -> Path:
    """The Pocket pairing database the bridge serves: `nsf console --pocket-db`, else `nsf setup`'s default name next
    to the individual (<name>.pocket.sqlite)."""
    chosen = getattr(server, "pocket_db", None)
    return Path(chosen) if chosen else server.db_path.with_name(server.db_path.stem + ".pocket.sqlite")


def qr_rows(text: str) -> list[str] | None:
    """The QR code of `text` as rows of '0'/'1' (no quiet zone), or None when segno is not installed."""
    try:
        import segno
    except ImportError:
        return None
    code = segno.make(text, error=QR_ERROR, micro=False, boost_error=False)
    return ["".join("1" if bit else "0" for bit in row) for row in code.matrix]


def grouped(code: str) -> str:
    return " ".join(code[i:i + 4] for i in range(0, len(code), 4))


def invite(server, renew=False) -> dict:
    """A new invitation from the running bridge, with both QR codes; {"running": False, ...} when no bridge answers.
    `renew`: the view's automatic renewal of expired codes, which leaves the setup page's window as it is."""
    from ..pocket import server as bridge
    from ..pocket.setup_page import fingerprint_groups
    db = pocket_db(server)
    try:
        reply = bridge.request_invitation(db, renew=renew)
    except OSError:
        return {"running": False, "pocket_db": db.name}
    return {"running": True, "id": reply.get("id"), "expires_in": reply.get("expires_in"),
            "local_only": reply.get("local_only", False),
            "manual_code": grouped(reply.get("manual_code") or reply["code"]),
            "pair_url": reply["pair_url"], "app_url": reply.get("app_url"), "setup_url": reply.get("setup_url"),
            "setup_seconds": reply.get("setup_seconds"), "code": grouped(reply["code"]),
            "fingerprint": fingerprint_groups(reply.get("ca_sha256")),
            "qr": {"pair": qr_rows(reply["pair_url"]) if reply["pair_url"] else None,
                   "setup": qr_rows(reply["setup_url"]) if reply.get("setup_url") else None}}


def status(server, ident: str) -> dict:
    """{"state": "used" | "pending" | "expired" | "replaced" | "unknown" | "stopped"} of an id from invite()."""
    from ..pocket import server as bridge
    try:
        return bridge.invitation_result(pocket_db(server), ident)
    except OSError:
        return {"state": "stopped"}


def own(server, ident: str, on: bool) -> dict:
    """The answer to "Is this your own phone?" for the phone that used invitation `ident`: {"own": True} when it was set
    (yes: it talks as you and follows your work, as `nsf pocket own` sets; no: it keeps its own history), {"own": False}
    when no phone used that invitation, {"state": "stopped"} without a bridge."""
    from ..pocket import server as bridge
    try:
        return {"own": bridge.mark_own(pocket_db(server), ident, on)}
    except OSError:
        return {"state": "stopped"}


def devices(server) -> dict:
    """Day 1 package 7 (DAY1-M01, O-3): every paired device, for the console's list: {"devices": [{"label", "paired_at"
    (epoch or None), "own"}]}, oldest first. No credential, fingerprint or family key leaves the Pocket database."""
    from contextlib import closing

    from ..pocket import server as bridge
    db = pocket_db(server)
    if not db.is_file():
        return {"devices": []}
    bridge.Store(db)                    # an older Pocket database gets the tables this reads
    with closing(bridge.connect(db)) as con:
        rows = con.execute("SELECT d.label, m.created, EXISTS (SELECT 1 FROM own_families o WHERE o.family=m.family), "
                           "m.sponsor, m.used FROM devices d LEFT JOIN members m ON m.device=d.key ORDER BY d.rowid"
                           ).fetchall()
    store = bridge.Store(db)
    labels = {row[0] for row in rows}
    # K-1, K-4: who linked whom, what Unpair takes with it (said before the press), and when each was last used
    return {"devices": [{"label": label, "paired_at": created, "own": bool(own),
                         "linked_by": sponsor if sponsor in labels else None, "takes": store.linked_through(label),
                         "last_used": used} for label, created, own, sponsor, used in rows]}


def unpair(server, label: str) -> dict:
    """Unpair one device and every device linked through it (devices() lists them as "takes"), at once: their rows
    go, so their next request is refused (a phone then drops the copy it kept sealed); a family left with no device
    (but for the research of the owner's own phone, which is the owner's)
    has what it said and asked for, and what was learned from it, go through the one forget
    (pocket.server.forget_family), as `nsf pocket erase-pairing` does. {"unpaired": n, "forgotten": bool}."""
    from ..pocket import server as bridge
    db = pocket_db(server)
    if not db.is_file():
        return {"unpaired": 0, "forgotten": False}
    store = bridge.Store(db)
    # K-1: every device linked through this one goes with it; K-3: the devices go first, so a request that lands
    # while their family is forgotten is refused instead of leaving something behind with no device to forget it
    going = [label, *store.linked_through(label)]
    families = {store.label_family(x) for x in going} - {None}
    own = {family for family in families if store.is_own(family)}   # the owner's own phone asked as the owner
    erased = sum(store.erase(x) for x in going)
    forgotten = False
    for family in families:
        if store.left(family):
            kept = {"keep_research": True} if family in own else {}     # the owner's own phone asked as the owner
            forgotten = bridge.forget_family(server.db_path, family, **kept) or forgotten
    return {"unpaired": erased, "forgotten": bool(forgotten)}
