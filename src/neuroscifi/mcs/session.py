"""One bounded pass of MCS (ARCHITECTURE 11, 15; PREREGISTRATION Correction 48): the deficiency sweep, the lifecycle's
step, then the sentinel's checks and what it does about them, each in its own transaction. `nsf mcs session --once`
and the benchmark arms call `once` and nothing else, so the look derives its pinned files from this module: it imports
only what one pass needs."""
from __future__ import annotations

from . import diagnose, lifecycle, sentinel


def once(db, now, *, variant_name) -> dict:
    """{"sweep", "step", "findings" (the sentinel's check words), "sentinel" (what it did)}. `variant_name`: the
    registered variant of M1 the pass runs (registry.VARIANTS; no default, Correction 36): the CLI passes
    registry.DEFAULT_VARIANT, an arm its own. The sweep is told which scopes are closed to opening by
    lifecycle.closed_to_opening (held, or change_allowed refusing the candidate: Correction 48 Q2), which reads them
    inside the sweep's own transaction."""
    swept = diagnose.sweep(db, now, variant_name=variant_name, closed=lifecycle.closed_to_opening(db, now))
    stepped = lifecycle.step(db, now, variant_name=variant_name)
    findings = sentinel.check(db, now)
    return {"sweep": swept, "step": stepped, "findings": [f.check for f in findings],
            "sentinel": sentinel.enforce(db, findings, now)}


__all__ = ["once"]
