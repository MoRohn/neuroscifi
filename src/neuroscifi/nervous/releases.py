"""Compare a named device's granted version file with an independently retrieved public release.

A label alone is not authority. The exact project directory must be granted, the device enrolled
under the owner's label, and both sides must allow an observe-only file read. No home fallback.
"""
from __future__ import annotations

import re
import time

_REQUEST = re.compile(
    r"what version(?: of (?P<project>omarchy|github:[a-z0-9-]+/[a-z0-9_.-]+))? is installed on "
    r"(?:my |the )?(?P<device>[a-z0-9-]{3,40})(?: machine| computer| laptop| desktop)?[?,.]? "
    r"(?:and )?is (?:it|that|that version) (?:still )?(?:current|up[- ]to[- ]date|the latest)\??", re.I)
VERSION = re.compile(r"v?(?:0|[1-9]\d{0,7})(?:\.(?:0|[1-9]\d{0,7})){2}")


def request(text):
    match = _REQUEST.fullmatch(" ".join(text.split()))
    if not match:
        return None
    label = match["device"]
    project = match["project"]
    if not project and label.lower() != "omarchy":
        return None
    repo = "omacom/omarchy" if not project or project.lower() == "omarchy" else project[7:]
    return label, repo


def observe(run, label, project):
    from . import authority, config, intake, loop, places, record
    from .levels import Operation, Target, sandbox
    from .mesh import delegate, labels

    if (not run.checkpoint["device_release"]["observe"] or run.origin not in ("console", "voice", "cli", "owner")
            or run.family or run.resumed):
        return None, "this request cannot inspect the device"
    device = next((d for name, d in labels.enrolled_labels(run.db).items() if name.casefold() == label.casefold()), None)
    if not device:
        return None, "no enrolled device matches that label"
    row = record.device(run.db, device)
    if project.lower() == "omarchy" and (row.get("advert") or {}).get("os") != "linux":
        return None, "the device has not confirmed a Linux installation"
    now = run.clock()
    grants = [g for g in authority.load(run.db, device=device, environment="files")
              if g.live(now) and g.scope_kind == "path_prefix" and run.origin in g.origins
              and (intake.place_name(g) or "").casefold() == project.casefold()]
    if len(grants) != 1:
        return None, "no unique grant for the installation folder"
    grant = grants[0]
    env = places.environment(grant)
    op = Operation("read_file", "cli", "verify", "read", 0, (Target("path", env.root + "/version"),),
                   {"path": "version", "release_number": True}, idempotent=True)
    ctx = authority.TaskContext(run.id, run.origin, run.family, loop.digest(run.objective), intentions={0: "verify"})
    remote = delegate.RemoteProvider("cli", context={"task_id": run.id, "db_path": run.services_db_path(),
                                                    "clock": run.clock, "secret_values": loop.secret_values(run.db)})
    deadline = time.monotonic() + min(5, run.budget.max_seconds - run.elapsed())

    from ..webcortex import state

    def cancelled():
        row = run.db.execute("SELECT cancel_requested, lease_holder FROM web_tasks WHERE id=?", (run.id,)).fetchone()
        return not row or row[0] or row[1] != run.holder

    def stopped():
        return (time.monotonic() >= deadline or config.load(run.db).inert or
                not any(g.id == grant.id and g.live(run.clock()) for g in authority.load(run.db, device=device))
                or not state.get_config(run.db).enabled or cancelled())

    try:
        decision = authority.decide(run.db, ctx, op, env, now, level_reason=lambda _, e: remote.available(e),
                                    sandbox_reason=sandbox.available)
        if not decision.allowed or decision.risk != "observe" or decision.grant_id != grant.id:
            return None, decision.reason or "the selected grant did not match"
        effect = remote.perform(op, env, stop=stopped)
        version = effect.facts.get("release_number")
        if (effect.result != "performed" or stopped() or not isinstance(version, str)
                or not VERSION.fullmatch(version) or not any(
                    name.casefold() == label.casefold() and current == device
                    for name, current in labels.enrolled_labels(run.db).items())):
            return None, "no verified version returned by that device"
        return version.removeprefix("v"), None
    finally:
        remote.close()


def compare(run, report, target):
    label, repo = target
    run.check()
    try:
        installed, why = observe(run, label, repo.split("/")[-1])
    except (OSError, ValueError, RuntimeError):
        installed, why = None, "device observation unavailable"
    run.check()
    doc = next((d for d in run.documents if d.retrieval_mode == "api" and d.metadata.get("provider") == "github"
                and d.metadata.get("repo") == repo and d.metadata.get("latest_stable")
                and VERSION.fullmatch(d.metadata.get("tag", "")) and d.published_at and d.published_at <= run.clock()), None)
    source = next((s for s in report["sources"] if doc and s["url"] == doc.canonical_url), None)
    lines, citations = [], []
    if installed:
        lines.append(f"The named device reports {installed} in its version file.")
    else:
        lines.append(f"I couldn't verify the installed version ({why}).")
    if source:
        latest = doc.metadata["tag"].removeprefix("v")
        source["cited"] = True
        citations.append(source["n"])
        lines.append(f"The latest stable release of {repo} on GitHub is {latest}.")
        if installed:
            lines.append("The versions match." if installed == latest else "The versions differ.")
    else:
        lines.append("I couldn't verify the latest stable release.")
    report["answer"] = [{"text": " ".join(lines), "type": "template", "citations": citations,
                         "status": "comparison" if installed and source else "incomplete", "confidence": None}]
    report["observation"] = {"checked_at": run.clock(), "available": bool(installed), "field": "version"}
    report["live"] = bool(source)
    if why or not source:
        report["limitations"].append(why or "No current upstream release record.")
