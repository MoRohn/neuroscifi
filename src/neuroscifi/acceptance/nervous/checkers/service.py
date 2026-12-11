"""The independent check of family C, services (SPEC 17.3): the record checker (records.py) on the one record store
that the HTTP API, the MCP server and the pages share, so a task done at the `api` level and the same task done at
the `structure` level are judged alike. A pure function of (world.state(), task parameters); it never receives what
the agent said or wrote about itself. Imports only `worlds.*` (rule R4) and its sibling checkers.
"""
from __future__ import annotations

from .records import KINDS, WHY
from .records import check as _check


def check(state, params: dict) -> tuple[str, dict]:
    return _check(state, params)


__all__ = ["KINDS", "WHY", "check"]
