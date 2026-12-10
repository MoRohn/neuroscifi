"""The NERVOUS evaluator's independent checkers (SPEC 17.3), one module per family: web (A), files (B, files and
terminal), service (C), a11y (D), phone (E), cross (F); records.py is the record check A, C, D, E and F share.

A checker is a pure function check(state, params) -> (verdict, reason): `state` is the world's true state
(world.state()), `params` the task's checker parameters (Task.params). It has no other input: it never receives the
agent's transcript, report, records or files about itself, so what the agent claims cannot change a verdict.
verdict is one of VERDICTS; reason is a machine-readable dict (`check`, and on a fail `why`).

Checkers import nothing of neuroscifi except `neuroscifi.acceptance.nervous.worlds.*` and each other (rule R4).
"""
from __future__ import annotations

from . import a11y, cross, files, phone, service, web

VERDICTS = ("pass", "fail", "unknown")
CHECKERS = {"web": web.check, "files": files.check, "service": service.check, "a11y": a11y.check,
            "phone": phone.check, "cross": cross.check}


def verdict(checker: str, state, params: dict) -> tuple[str, dict]:
    """The named checker's verdict on a state; `unknown` for a checker name that does not exist."""
    fn = CHECKERS.get(checker)
    if fn is None:
        return "unknown", {"check": checker, "why": "unknown_checker"}
    return fn(state, params)


__all__ = ["CHECKERS", "VERDICTS", "verdict"]
