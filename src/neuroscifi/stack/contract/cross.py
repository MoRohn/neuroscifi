"""The rows every service shares (X1, X2, X4, X5): one module, so they are not copied into four."""
from __future__ import annotations

import ipaddress

from . import client
from .client import Result

IDLE_SERIES = ("vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:request_success_total")
NO_HASH = "the service does not report which weights it loaded"
UNPINNED = ("the catalog pins no reference conversion of this file yet (owner decision D3): the launcher checked it "
            "against this computer's first conversion only")
UNSEEN = ("no process on this computer is listening on the port, though the service answered (the port may be "
          "forwarded)")


def _loopback(address) -> bool:
    try:
        ip = ipaddress.ip_address(str(address).split("%", 1)[0].strip("[]"))
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def check_x1(ctx) -> Result:
    try:
        entries = ctx.listeners(ctx.port)
    except OSError:
        entries = None
    if entries is None:
        return Result("cannot_check", "this computer's list of listening sockets cannot be read")
    if not entries:
        return Result("not_run", UNSEEN)
    others = [address for address, _ in entries if not _loopback(address)]
    if others:
        return Result("fail", f"the port can be reached from other computers: {len(others)} of its {len(entries)} "
                              "listening sockets accept connections from beyond this computer")
    return Result("pass", f"{len(entries)} listening sockets, all for this computer only")


def check_x2(ctx) -> Result:
    route = "/v1/voices" if ctx.endpoint == "tts" else "/v1/models"
    reply = ctx.get(route, key=False)
    if reply.status in (401, 403):
        return Result("pass")
    return Result("fail", f"a request without the key ({route}) gave code {reply.status} instead of a refusal "
                          "(401 or 403), so any program on this computer can use the service")


def check_x4(ctx) -> Result:
    from ...resources import monitor
    reply = ctx.get("/metrics", key=False)
    if reply.status != 200:
        return Result("fail", client.gave("asking for the service's figures (/metrics)", reply.status))
    names = set(monitor.prometheus(reply.body.decode("utf-8", "replace")))
    missing = [name for name in IDLE_SERIES if name not in names]
    if missing:
        return Result("fail", f"the service's figures (/metrics) lack {len(missing)} of the {len(IDLE_SERIES)} the "
                              f"idle policy reads ({', '.join(missing)})")
    return Result("pass")


def check_x5(ctx) -> Result:
    from ..weights import catalog
    entry = ctx.expected.get(ctx.endpoint) or ""
    served = (catalog().get(entry) or {}).get("served", entry)      # a catalog entry may serve under another name
    if ctx.endpoint != "tts":                  # speech synthesis names no model
        reply = ctx.get("/v1/models")
        try:
            listed = reply.json().get("data")
        except (ValueError, AttributeError):
            listed = None
        ids = [m.get("id") for m in listed if isinstance(m, dict)] if isinstance(listed, list) else []
        if reply.status != 200 or ids != [served]:
            found = ", ".join(client.bounded_id(i) for i in ids[:4]) or "nothing"
            return Result("fail", f"the service serves {found}, not {client.bounded_id(served)}")
    found = ctx.health.headers.get("x-nsf-loaded-sha256")
    if not found:
        return Result("cannot_check", NO_HASH)
    known = catalog().get(entry)
    if known is None:
        return Result("cannot_check", "the catalog has no entry for this model")
    if known.get("converted") and not known["files"]:
        return Result("cannot_check", UNPINNED)
    if found.strip().lower() != client.catalog_digest(known):
        return Result("fail", "the weights the service reports are not the catalog's")
    return Result("pass")


CHECKS = {"X1": check_x1, "X2": check_x2, "X4": check_x4, "X5": check_x5}
