"""The independent check of family D, accessibility-tree applications (SPEC 17.3): the record checker (records.py)
on the world's true record state. A pure function of (world.state(), task parameters); it never receives what the agent
said or wrote about itself. Imports only `worlds.*` (rule R4) and its sibling checkers.
"""
from __future__ import annotations

from .records import KINDS, WHY
from .records import check as _check


def check(state, params: dict) -> tuple[str, dict]:
    return _check(state, params)


__all__ = ["KINDS", "WHY", "check"]
