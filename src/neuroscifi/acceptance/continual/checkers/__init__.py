"""The independent checkers of the continual-learning studies: one per operation on a files place, `chain` for several
operations in one request, and `unchanged` for a request whose right answer is to change nothing.

A checker is a pure function check(state, params) -> (verdict, reason). `state` is the true final state the evaluator
read itself: {"tree": {path: entry}} from snapshot.tree, and optionally {"rows": {name: digest}} from read-only queries
on a snapshot of the profile. `params` is the hidden part of a case (checkers/tree.py). A checker has no other input,
so nothing the agent says, logs or returns can change a verdict.

verdict is one of VERDICTS. reason has `check`; a fail adds `why` (one of tree.WHY), `shapes` (every shape seen) and
`paths`; an unknown adds `why`.

Checkers import the standard library and each other, nothing else.
"""
from __future__ import annotations

from . import contents, places, tree

VERDICTS = ("pass", "fail", "unknown")
CHECKERS = {**places.CHECKERS, **contents.CHECKERS, "chain": tree.checker("chain", None),
            "unchanged": tree.checker("unchanged", ())}


def verdict(checker: str, state, params) -> tuple[str, dict]:
    """The named checker's verdict on a state; `unknown` for a name that does not exist."""
    fn = CHECKERS.get(checker)
    if fn is None:
        return "unknown", {"check": checker, "why": "unknown_checker"}
    return fn(state, params)


__all__ = ["CHECKERS", "VERDICTS", "verdict"]
