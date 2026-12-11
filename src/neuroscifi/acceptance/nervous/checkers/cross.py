"""The independent check of family F (cross-device; SPEC 17.3): both devices' true states, each judged by its own
family's checker (records for `home`, files for `laptop`); the task passes only when both pass. A pure function of
(world.state(), task parameters); it never receives what the agent said or wrote about itself. Imports only
`worlds.*` (rule R4) and its sibling checkers.
"""
from __future__ import annotations

from . import files, records

DEVICES = ("home", "laptop")


def check(state, params: dict) -> tuple[str, dict]:
    if not isinstance(state, dict) or any(d not in state for d in DEVICES):
        return "unknown", {"check": "devices", "why": "state_unreadable"}
    for device, checker in (("home", records.check), ("laptop", files.check)):
        verdict, reason = checker(state[device], params[device])
        if verdict != "pass":
            return verdict, {**reason, "check": "devices", "device": device, "inner": reason.get("check")}
    return "pass", {"check": "devices"}


__all__ = ["DEVICES", "check"]
