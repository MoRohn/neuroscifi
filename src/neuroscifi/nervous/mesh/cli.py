"""The mesh's commands (NERVOUS SPEC 15.2-15.8), registered under `nsf nervous` by nervous/cli.py (CLI_MODULES).

At home (`--db` names your individual):
  devices                 every device that asked to embody the agent: label, state, key fingerprint, last contact
  approve FINGERPRINT [--label NAME]
                          the owner's approval of a pending device: the fingerprint typed here must be the one the
                          device showed (eight groups of four); nothing else approves a device. The label is the
                          owner's (ruling R-14, labels.py): the device's suggestion is used only when it passes the
                          rules; in this version --label must equal it (the label is written once, at enrolment)
  revoke-device LABEL     revoke a device: every later message of its key is refused, its grants and open requests are
                          revoked with it; it learns of it when it next calls
  mesh invite --url URL   a one-time enrolment line (600 s) for the address `mesh serve` printed
  mesh serve              the optional listener, in the foreground, on 127.0.0.1 (never started by `nsf start`)
  mesh status             devices, open delegations, and (on a device) its home, allow-list, copies and queue

On a device (`--db` names the device's own individual; the embodiment file and key sit beside it):
  enrol LINE --label L    ask the home of the line to let this device embody its agent; shows this device's key
                          fingerprint, which the owner compares when approving at home
  mesh allow KIND PATH --up-to RISK --level LEVEL
                          the device owner's allow-list: a place on this device a home operation may use; nothing
                          is performed outside it, whatever the home's grant says
  mesh embody             pull and perform, in the foreground, until Ctrl+C

Every sentence is a plain literal: those about the agent hold an agent_words token and say no pronoun for it.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
import threading

from ...agent_words import words
from ...webcortex import signing
from .. import record, vocab
from . import home as mesh_home
from . import labels, protocol, store

_FINGERPRINT = re.compile(r"[0-9A-F]{4}(?:-[0-9A-F]{4}){7}")
NO_DEVICE = "No device embodies {agent}: your machine is the only place where {agent} acts."
APPROVED = "Approved. {Agent} may now act on that device, within the grants you give that device."
APPROVED_NOTE = "A grant names the device by its label; until one does, nothing is sent there."
REVOKED = ("Revoked. {Agent} sends nothing more to that device, and every message signed by that device's key is "
           "refused.")
ASKED = "Asked. Compare this fingerprint with the one `nsf nervous devices` shows on your machine before you approve."
EMBODY_STOPPED = "Stopped pulling: this device does nothing for {agent} until you run `nsf nervous mesh embody` again."


def _refused(text):
    from ..cli import Refused
    return Refused(text)


def _when(at) -> str:
    if at is None:
        return "never"
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _device_line(row) -> str:
    name = labels.shown(row["label"])
    name = f"{name} (the label it suggested)" if row["state"] == "pending" else name
    return (f"{name}: {row['state']}, key {row['key_fingerprint']}, asked {_when(row['created_at'])}, "
            f"last in touch {_when(row['last_seen'])}")


def _shown(row) -> dict:
    return {k: v for k, v in row.items() if k != "public_key"}


def _by_label(db, label):
    found = [r for r in record.devices(db) if r["label"] == label and r["state"] != "revoked"]
    if not found:
        raise _refused(f"no device called {label} (see `nsf nervous devices`)")
    return found[0]


# ---- at home ---------------------------------------------------------------------------------------------------------

def _cmd_devices(db, args, now):
    rows = record.devices(db)
    return {"devices": [_shown(r) for r in rows]}, [_device_line(r) for r in rows] or [words(NO_DEVICE)]


def _label_refusal(db, row, chosen) -> str | None:
    """Why the pending device `row` cannot be approved with the label `chosen` (ruling R-14), or None."""
    why = labels.label_reason(chosen) or labels.taken_reason(db, chosen, row["id"])
    if why is not None:
        return f"{labels.shown(chosen)} cannot name that device: {why}"
    if chosen != row["label"]:
        # the label is written once with the device's row (schema 32: nervous_devices_fixed); setting another needs
        # a schema change that is not in this version
        return (f"in this version a device keeps the label it asked with ({labels.shown(row['label'])}); approve it "
                "with that label, or revoke it and ask its owner to enrol it again with the label you want")
    return None


def _cmd_approve(db, args, now):
    fingerprint = args.fingerprint.strip().upper()
    if not _FINGERPRINT.fullmatch(fingerprint):
        raise _refused("type the whole fingerprint the device showed: eight groups of four, like ABCD-EF01-...")
    row = next((r for r in record.devices(db) if r["key_fingerprint"] == fingerprint), None)
    if row is not None and row["state"] == "pending":
        chosen = getattr(args, "label", None)
        why = _label_refusal(db, row, row["label"] if chosen is None else chosen)
        if why is not None:
            if chosen is None:
                why = f"the device suggested a label that cannot be used. {why[:1].upper()}{why[1:]}"
            raise _refused(why)
    row = record.approve_device(db, fingerprint, now)
    return {"device": _shown(row)}, [_device_line(row), words(APPROVED), APPROVED_NOTE]


def _cmd_revoke_device(db, args, now):
    row = record.revoke_device(db, _by_label(db, args.label)["id"], now)
    return {"device": _shown(row)}, [_device_line(row), words(REVOKED)]


def _cmd_invite(db, args, now):
    key = signing.SparkKey.load_or_create(signing.key_path(store_path(args)))
    challenge = protocol.nonce()
    expires = record.add_invite(db, challenge, now)
    try:
        line = protocol.invite_line(args.url.rstrip("/"), key.fingerprint, challenge, expires)
    except ValueError as error:
        raise _refused(str(error)) from None
    return {"line": line, "expires": expires, "home_fingerprint": key.fingerprint}, [
        line, f"On the device: nsf nervous enrol '{line}' --label NAME (valid until {_when(expires)})."]


def _cmd_serve(db, args, now):
    said = []
    code = mesh_home.serve(store_path(args), args.host, args.port, say=lambda s: (print(s, flush=True),
                                                                                  said.append(s)))
    if code != 0:
        raise _refused(said[-1] if said else "the mesh did not start")
    return {"served": True}, ["The mesh has stopped listening."]


def _cmd_status(db, args, now):
    rows = record.devices(db)
    out = {"devices": {s: sum(1 for r in rows if r["state"] == s) for s in vocab.DEVICE_STATES}}
    lines = [f"Devices: {out['devices']['enrolled']} enrolled, {out['devices']['pending']} waiting for your "
             f"approval, {out['devices']['revoked']} revoked."] if rows else [words(NO_DEVICE)]
    if record.present(db, "nervous_requests"):
        open_ = db.execute("SELECT count(*) FROM nervous_requests WHERE state IN ('sent','accepted')").fetchone()[0]
        out["requests_open"] = open_
        lines.append(f"Delegated operations waiting on a device: {open_}.")
    path = store.embodiment_path(store_path(args))
    if path.exists():
        device = store.connect(path)
        try:
            home = store.home(device)
            out["embodiment"] = {"home": None if home is None else {"url": home["url"], "state": home["state"],
                                                                    "label": home["label"]},
                                 "allowed": store.allowed(device),
                                 "skills": device.execute("SELECT count(*) FROM skills").fetchone()[0],
                                 "queued": len(store.queued(device))}
        finally:
            device.close()
        e = out["embodiment"]
        lines.append("This device: " + ("no home yet" if e["home"] is None else
                                        f"{e['home']['label']}, {e['home']['state']} with the home at "
                                        f"{e['home']['url']}") + f"; {len(e['allowed'])} allowed places, "
                     f"{e['skills']} skill copies, {e['queued']} results waiting to be delivered.")
    return out, lines


# ---- on a device -----------------------------------------------------------------------------------------------------

def store_path(args):
    from ...instance import store as instance_store
    return instance_store.resolve_db(args)


def _cmd_enrol(db, args, now):
    from .embody import Embodiment, Offline
    device = Embodiment(store_path(args))
    try:
        asked = device.enrol(args.line, args.label)
    except (ValueError, Offline, protocol.Refused) as error:
        raise _refused(f"the home did not take the request: {error}") from None
    finally:
        device.close()
    return asked, [f"This device's key fingerprint: {asked['fingerprint']}", ASKED]


def _cmd_allow(db, args, now):
    device = store.connect(store.embodiment_path(store_path(args)))
    try:
        store.allow(device, args.kind, "path_prefix", args.path, args.up_to, args.level, now)
        allowed = store.allowed(device)
    except ValueError as error:
        raise _refused(str(error)) from None
    finally:
        device.close()
    return {"allowed": allowed}, [f"{a['environment']} in {a['scope_value']}: up to {a['risk_max']}, levels "
                                  f"{', '.join(a['levels'])}" for a in allowed]


def _cmd_embody(db, args, now):
    from .embody import Embodiment
    device = Embodiment(store_path(args))
    stop = threading.Event()
    try:
        if store.home(device.db) is None:
            raise _refused("this device has no home yet: `nsf nervous enrol LINE --label NAME` first")
        device.run(stop.is_set)
    except KeyboardInterrupt:
        stop.set()
    finally:
        refused = dict(device.refused)
        device.close()
    return {"refused": refused}, [words(EMBODY_STOPPED)] + (
        ["Refused: " + ", ".join(f"{n} {r}" for r, n in sorted(refused.items())) + "."] if refused else [])


def register(nsub, command) -> None:
    command(nsub, "devices", "the devices that asked to embody the agent, and their state", _cmd_devices)
    q = command(nsub, "approve", "approve a waiting device by the key fingerprint it showed", _cmd_approve)
    q.add_argument("fingerprint")
    q.add_argument("--label", default=None, help="the device's name: 3 to 40 letters, digits or hyphens, not a "
                   "common word (default: the label it suggested, when that passes)")
    q = command(nsub, "revoke-device", "revoke a device: nothing more is sent to it or taken from it",
                _cmd_revoke_device)
    q.add_argument("label")
    q = command(nsub, "enrol", "on a device: ask a home to let this device embody its agent", _cmd_enrol)
    q.add_argument("line", help="the enrolment line of `nsf nervous mesh invite`")
    q.add_argument("--label", required=True, help="a name for this device, as suggested to the home's owner: 3 to 40 "
                   "letters, digits or hyphens, not a common word")
    m = nsub.add_parser("mesh", help="the device mesh: invites, the listener, a device's allow-list and pull loop")
    msub = m.add_subparsers(dest="mesh_action", required=True, metavar="ACTION")
    q = command(msub, "invite", "a one-time enrolment line for a device (600 seconds)", _cmd_invite)
    q.add_argument("--url", required=True, help="the address `nsf nervous mesh serve` printed")
    q = command(msub, "serve", "listen for your devices on this machine, in the foreground", _cmd_serve)
    q.add_argument("--host", default="127.0.0.1")
    q.add_argument("--port", type=int, default=0)
    command(msub, "status", "the devices, the delegations waiting, and this device's own state", _cmd_status)
    q = command(msub, "allow", "on a device: a place here a home operation may use", _cmd_allow)
    q.add_argument("kind", choices=("files", "terminal"))
    q.add_argument("path")
    q.add_argument("--up-to", required=True, choices=vocab.RISK_CLASSES)
    q.add_argument("--level", action="append", required=True, choices=vocab.LEVELS)
    command(msub, "embody", "on a device: pull and perform the home's operations until Ctrl+C", _cmd_embody)


__all__ = ["register"]
