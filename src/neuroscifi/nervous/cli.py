"""`nsf nervous`: the owner's commands for the nervous system (NERVOUS SPEC 5.2, 6.1, 6.6, 16.3, 16.4, 19).

  config show | set FIELD VALUE | reset [FIELD] | pin FIELD | unpin FIELD
                      the settings row (nervous/config.py; written here and by `nsf setup` only)
  grant files|web|terminal|service|http|desktop|mobile VALUE --up-to RISK [...]
                      one grant (nervous/grants.py, the owner-only writer); prints its id and its line
  grants              every grant, those in force first
  revoke ID | --all   revoke one grant, or every grant in force
  secret set NAME     store a secret read from standard input (never from the command line); never printed
  stop [--revoke]     the kill switch (section 6.6): one transaction sets `halted`, cancels the queued and running
                      action tasks and revokes the open delegations, as far as the tables exist in this schema;
                      with --revoke every grant is revoked too (by `kill_switch`)
  resume              clears `halted`
  status              what is allowed where, the stop and web switches, action tasks, today's figures, results by
                      level, skills, devices (nervous/status.py, from the stored rows)
  explain [ID] [--trace]
                      the causal chain of an action task (its id, or an episode's ne_ id; the newest without one):
                      objective, percept, prediction, operation, observation, verdict, what the record holds now
                      (nervous/explain.py); with --trace the JSON lines of SPEC 16.4, one per event
  probe [LEVEL]       what each level can do on your machine right now, for each grant in force: every registered
                      provider's own `available` answer, and why not (a live check: an MCP grant's server is started
                      to list its tools); kinds with no grant are said to have none; the sandbox's own check
  trash list [PLACE]  what removals put in the trash of the folders you allowed (every files grant of your machine,
                      in force or not; PLACE: a grant id or the folder): each entry, its original path, when
  trash restore ENTRY [--place PLACE]
                      one entry back to its original path; refused when something is there now (never overwritten),
                      when the entry is not in such a folder, or when its recorded original path leaves the folder
  trash empty [PLACE] --older-than DAYS [--yes]
                      delete for good the entries older than DAYS days, after you confirm at the terminal (or --yes):
                      the only place the product deletes the trash for good, an owner command never reachable from a
                      task, the model, a skill or the mesh. All three are levels/cli.py's trash functions (lane N21)
  put-back KEPT       the earlier content of a file a task wrote over (KEPT: the name its "How to undo it" gives) back
                      in its folder, which must be a folder you allowed on your machine; what is there now goes to the
                      trash first, so nothing is lost (Day 1 package 4; levels/cli.py put_back)

The subcommands of later waves live in their own modules, CLI_MODULES (`nervous/cli_skills.py`: `skills`;
`nervous/mesh/cli.py`: `devices`, `mesh`, `embody`; `nervous/cli_foresight.py`: `foresight`, PREDICTIVE). Each is
imported by a literal statement in `_later_modules`; all are merged, so the tolerance of an absent module (SPEC 19,
AMENDMENTS C2) is gone. Such a module offers
`register(nsub, command)`:
`command(parent, name, help_text, handler)` adds a subcommand with `--db` and `--json` whose `handler(db, args, now)`
returns (the object `--json` prints, the lines printed otherwise) and raises `Refused` to refuse.

Step 2 of `stop` acts on `web_tasks` rows with `mode = 'act'`, which exist from migration 30 (its CHECK names the
status `acting`); step 3 on `nervous_requests`, which exists from migration 32. On a file without them each step
has nothing to act on and says so; neither is pretended. After the commit `stop` names each enrolled device and
whether it is in touch (`devices_in_touch`): a device has no listener, and while `halted` is set every answer it gets
is the home-signed halt (NSF-HALT-1), the one it waits on included; `resume` clears it the same way.

Every sentence is a plain literal rendered by `agent_words.words` (tokens, never an f-string); no sentence claims an
improvement. Exit 0 on success, 2 when the command is refused (one line on stderr).
"""

from __future__ import annotations

import dataclasses
import json
import os
import shlex
import sys
import time

from ..agent_words import words
from ..instance import store
from ..instance.errors import InstanceError, ValidationError
from . import authority, config, explain, grants, record, status, vocab

BY = "owner_cli"
_now = time.time        # the commands' clock (tests set it)
DAY = 86400.0
KINDS = {"files": ("files", "path_prefix"), "web": ("web", "domain"), "terminal": ("terminal", "command_family"),
         "service": ("service", "mcp_server"), "http": ("service", "http_host"), "desktop": ("desktop", "application"),
         "mobile": ("mobile", "android_package")}
SCOPE_WORDS = status.SCOPE_WORDS
STOP_REASON = "stopped by the owner"
HALTED = "Stopped: nothing acts until `nsf nervous resume`; {agent} does nothing in your environments meanwhile."
RESUMED = "Resumed: action tasks may run again within the grants you hold."
# what `stop` and `resume` say of each enrolled device (devices_in_touch)
DEVICE_HALTED = ("LABEL: in touch; every answer it gets from your machine now is the signed halt, so it stops before "
                 "its next operation.")
DEVICE_HALTS_LATER = "LABEL: not in touch; the first answer it gets when it calls again is the signed halt."
DEVICE_RESUMES = "LABEL: takes work again at its next call."
SECRET_STORED = "Stored {name}; the value is never shown to the model or sent to another device."
NO_GRANT = status.NO_GRANT
UNREADABLE = status.UNREADABLE
# `probe` (SPEC 16.3): one line per provider of each grant in force, then the kinds with no grant, then the sandbox.
PROBE_READY = "PLACE, level LEVEL (PROVIDER): ready."
PROBE_NOT = "PLACE, level LEVEL (PROVIDER): not available here: REASON."
PROBE_NO_PROVIDER = "PLACE: no level is built for KIND environments yet."
PROBE_NO_GRANT = "KIND (levels LEVELS): no grant, so nothing acts there."
PROBE_NO_GRANT_NO_LEVEL = "KIND (no level is built for it yet): no grant, so nothing acts there."
PROBE_PHONE = "PLACE: the practice phone runs on your machine (SERIAL); the phone levels below use it."
PROBE_NO_PHONE = "PLACE: the grant names no phone and REASON, so the phone levels below have none."
PROBE_SANDBOX = "The sandbox for commands and services: ready."
PROBE_NO_SANDBOX = "The sandbox for commands and services: not available here: REASON."
# SPEC 19: the subcommand modules of later waves, in the order `_later_modules` imports them (literal statements).
CLI_MODULES = ("neuroscifi.nervous.cli_skills", "neuroscifi.nervous.mesh.cli", "neuroscifi.nervous.cli_foresight")


class Refused(Exception):
    """A command that cannot do what was asked: one line on stderr, exit 2."""


# ---- config ----------------------------------------------------------------------------------------------------------

def _shown(value):
    if isinstance(value, (tuple, list)):
        return ",".join(value) if value else "(none)"
    if dataclasses.is_dataclass(value) or hasattr(value, "items"):
        return json.dumps(dict(value), sort_keys=True)
    return json.dumps(value) if value is None or isinstance(value, bool) else str(value)


def _value(field_name, text):
    """The value of `config set FIELD VALUE`: JSON for lists and objects, a comma list for origins and pinned."""
    if field_name in ("origins", "pinned"):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = [w for w in text.split(",") if w]
        return tuple(parsed) if isinstance(parsed, list) else parsed
    if field_name in ("promotion", "mesh_address"):
        return None if text == "null" else text
    try:
        return json.loads(text)
    except ValueError:
        return text


def _write(db, cfg, now):
    with store.write(db):
        config.write_row(db, cfg, now, by=BY)


def _settable(field_name):
    if field_name not in config.FIELDS or field_name == "version":
        raise Refused(f"unknown_field: the settings are {', '.join(f for f in config.FIELDS if f != 'version')}")


def _cmd_config(db, args, now):
    loaded = config.load(db)
    action = args.config_action
    if action == "show":
        cfg = loaded.config
        out = {"config": cfg.as_row(), "problem": loaded.problem, "set_by": loaded.set_by, "set_at": loaded.set_at}
        lines = [f"{name} = {_shown(getattr(cfg, name))}" for name in config.FIELDS if name != "version"]
        lines.append(f"written by {loaded.set_by}" if loaded.set_by else "never written: the defaults")
        if loaded.problem:
            lines.insert(0, words(UNREADABLE).replace("WORD", loaded.problem))
        return out, lines
    if action != "reset" and loaded.problem:
        raise Refused(f"{loaded.problem}: the settings could not be read; run `nsf nervous config reset` first")
    cfg, field_name = loaded.config, getattr(args, "field", None)
    if field_name is not None:
        _settable(field_name)
    try:
        if action == "set":
            cfg = dataclasses.replace(cfg, **{field_name: _value(field_name, args.value)})
        elif action == "reset":
            default = config.NervousConfig()
            cfg = default if field_name is None or loaded.problem else dataclasses.replace(
                cfg, **{field_name: getattr(default, field_name)})
        else:                                   # pin, unpin
            if field_name not in vocab.REGULATED_FIELDS:
                raise Refused(f"only {', '.join(vocab.REGULATED_FIELDS)} can be pinned")
            pinned = set(cfg.pinned) | {field_name} if action == "pin" else set(cfg.pinned) - {field_name}
            cfg = dataclasses.replace(cfg, pinned=tuple(pinned))
    except (TypeError, ValueError, ValidationError) as error:
        bound = config.INTS.get(field_name) or config.FLOATS.get(field_name)
        raise Refused(str(error) + (f" (from {bound[0]} to {bound[1]})" if bound else "")) from None
    _write(db, cfg, now)
    shown = "pinned" if action in ("pin", "unpin") else field_name
    return {"config": cfg.as_row()}, ["every setting is back to its default" if shown is None else
                                     f"{shown} = {_shown(getattr(cfg, shown))}"]


# ---- grants ----------------------------------------------------------------------------------------------------------

def line(grant, used=None) -> str:
    """One line per grant (section 16.3): "ng_… the folder Notes, up to lasting changes, from console, cli; 12 of 1000
    operations today; no expiry"."""
    used = used or {"operations": 0}
    when = "revoked" if grant.revoked_at is not None else "no expiry" if grant.expires_at is None else \
        "expires " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(grant.expires_at))
    extra = [w for w, on in (("network", grant.network), ("live session", grant.live_session),
                             ("loopback", (grant.detail or {}).get("loopback") == 1),
                             ("your word that it sends nothing anywhere", authority.local_only(grant)),
                             ("removals for good, not to the trash", (grant.detail or {}).get("trash") == 0),
                             ("runs a script or command your request names", (grant.detail or {}).get("run") == 1),
                             (f"the Cua computer at {(grant.detail or {}).get('cua')}"
                              + (f" (its key: the secret {grant.detail['cua_secret']})"
                                 if (grant.detail or {}).get("cua_secret") else ""),
                              bool((grant.detail or {}).get("cua")))) if on]
    names = grant.secrets
    return (f"{grant.id} {SCOPE_WORDS[grant.scope_kind]} {grant.scope_value}"
            + (f" in {grant.detail['cwd']}" if grant.scope_kind == "command_family" else "")
            + f" ({grant.environment}), up to {vocab.RISK_WORDS[grant.risk_max]}, from {', '.join(grant.origins)}"
            + (f", with {', '.join(extra)}" if extra else "")
            + (f", secrets {', '.join(names)}" if names else "")
            + f"; {used['operations']} of {grant.budget['operations_per_day']} operations today; {when}")


def enrolled_device(db, label: str) -> dict:
    """The device row of `label` (`nsf nervous devices`), refused unless the owner approved it and has not revoked
    it."""
    from .mesh import labels
    found = [r for r in record.devices(db) if labels.name(r) == label]        # the owner's name for it (schema 33)
    row = next((r for r in found if r["state"] != "revoked"), found[-1] if found else None)
    if row is None:
        raise Refused(f"no device called {label} (see `nsf nervous devices`)")
    if row["state"] == "pending":
        raise Refused(f"{label} waits for your approval (`nsf nervous approve FINGERPRINT`); it can be granted after")
    if row["state"] != "enrolled":
        raise Refused(f"{label} was revoked: nothing can be granted to it")
    return row


def _cmd_grant(db, args, now):
    environment, scope_kind = KINDS[args.grant_kind]
    if args.up_to == "irreversible" and not args.yes_irreversible:
        raise Refused("a grant up to irreversible changes needs --yes-irreversible as well")
    if getattr(args, "live_session", False) and not args.yes_live_session:
        raise Refused("a live session grant needs --yes-live-session as well")
    spec = {"environment": environment, "scope_kind": scope_kind, "scope_value": args.value, "risk_max": args.up_to,
            "budget": {"tasks_per_day": args.tasks, "operations_per_day": args.ops, "outward_per_day": args.outward},
            "secrets": args.secret or [], "note": args.note}
    if args.device is not None:
        spec["device"] = enrolled_device(db, args.device)["id"]
    if args.origins is not None:
        spec["origins"] = [w.strip() for w in args.origins.split(",") if w.strip()]
    if args.days is not None:
        if not 0 < args.days <= 3650:
            raise Refused("--days is from 1 to 3650")
        spec["expires_at"] = now + args.days * DAY
    for name in ("loopback", "network", "live_session", "local_only"):
        if getattr(args, name, False):
            spec[name] = True
    if getattr(args, "cwd", None) is not None:
        spec["cwd"] = args.cwd
    for name in ("cua", "cua_secret"):
        if getattr(args, name, None) is not None:
            spec[name] = getattr(args, name)
    if getattr(args, "run", False):
        spec["run"] = 1
    if getattr(args, "delete_for_good", False):
        if args.up_to != "irreversible":
            raise Refused("--delete-for-good needs a grant up to irreversible changes")
        spec["trash"] = 0
    if args.grant_kind == "service":
        risks = {}
        for item in args.tool_risk or []:
            tool, _, risk = item.partition("=")
            risks[tool] = risk
        spec["tool_risks"] = risks
        try:
            argv = shlex.split(args.command or "")
        except ValueError:
            raise Refused("--command is a command line in shell quoting") from None
        if not argv:
            raise Refused("a service grant names the command that starts its server (--command)")
        spec["command"] = argv
    grant_id = grants.grant(db, spec, now, by=BY)
    granted = next(g for g in authority.load(db) if g.id == grant_id)
    return {"id": grant_id}, [grant_id, line(granted)]


def _cmd_grants(db, args, now):
    day = record.day_of(now)
    every = authority.load(db, revoked=True) if record.present(db, "nervous_grants") else []
    every.sort(key=lambda g: (not g.live(now), g.created_at, g.id))
    out = [{"id": g.id, "environment": g.environment, "scope_kind": g.scope_kind, "scope_value": g.scope_value,
            "risk_max": g.risk_max, "live": g.live(now)} for g in every]
    lines = [line(g, record.usage(db, g.id, day)) for g in every] or [words(NO_GRANT)]
    return out, lines


def _cmd_revoke(db, args, now):
    if args.all == (args.id is not None):
        raise Refused("name one grant (its id) or --all")
    if args.all:
        n = grants.revoke_all(db, now, by=BY)
        return {"revoked": n}, [f"Revoked {n} grant{'s' if n != 1 else ''}."]
    grants.revoke(db, args.id, now, by=BY)
    return {"revoked": 1}, [f"Revoked {args.id}."]


def _cmd_secret(db, args, now):
    value = sys.stdin.read()
    if value.endswith("\n"):
        value = value[:-1]
    grants.set_secret(db, args.name, value)
    return {"stored": args.name}, [words(SECRET_STORED.replace("{name}", args.name))]


# ---- the kill switch -------------------------------------------------------------------------------------------------

def _acting_tasks_exist(db) -> bool:
    """Whether web_tasks can hold action tasks (migration 30's CHECK names the status `acting`)."""
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='web_tasks'").fetchone()
    return bool(row and "'acting'" in (row[0] or ""))


def stop(db, now: float, *, revoke: bool = False) -> dict:
    """Section 6.6, in one transaction: settings `halted` (by owner_cli); every action task queued or acting asked to
    cancel, a queued one cancelled at once with its event; every open delegation request revoked; with `revoke` every
    grant in force revoked by `kill_switch`. Steps 2 and 3 act only where their tables exist (module doc). Returns
    the counts, with None for a step whose table this schema does not have."""
    out = {"halted": True, "tasks_cancelled": None, "tasks_asked": None, "requests_revoked": None, "grants_revoked": 0}
    with store.write(db):
        loaded = config.load(db)
        base = config.NervousConfig() if loaded.problem else loaded.config
        config.write_row(db, dataclasses.replace(base, halted=True), now, by=BY)
        if _acting_tasks_exist(db):
            queued = [r[0] for r in db.execute("SELECT id FROM web_tasks WHERE mode='act' AND status='queued'")]
            for task_id in queued:
                db.execute("UPDATE web_tasks SET status='cancelled', cancel_requested=1, finished_at=?, updated_at=?, "
                           "lease_holder=NULL, lease_expires_at=NULL WHERE id=? AND status='queued'",
                           (now, now, task_id))
                db.execute("INSERT INTO web_events(task_id, kind, detail, created_at) VALUES(?, 'cancelled', ?, ?)",
                           (task_id, json.dumps({"reason": STOP_REASON}), now))
            asked = db.execute("UPDATE web_tasks SET cancel_requested=1, updated_at=? WHERE mode='act' AND "
                               "status='acting' AND cancel_requested=0", (now,)).rowcount
            out["tasks_cancelled"], out["tasks_asked"] = len(queued), asked
        if record.present(db, "nervous_requests"):
            out["requests_revoked"] = db.execute("UPDATE nervous_requests SET state='revoked' WHERE state IN "
                                                 "('sent', 'accepted')").rowcount
        if revoke:
            out["grants_revoked"] = grants.revoke_all(db, now, by="kill_switch")
    out["devices"] = devices_in_touch(db, now)
    return out


def devices_in_touch(db, now: float) -> list:
    """The enrolled devices, each {"device", "label", "reachable"}: reachable when it called within the mesh's
    OFFLINE_SECONDS. A device has no listener (SPEC 15.2): it waits on its home in a long poll, and while `halted` is
    set every answer it gets is the home-signed halt (NSF-HALT-1, mesh/home.py), so a reachable device gets it at
    once, on the call it is waiting on, and stops before its next operation; one out of touch gets it at its next
    call, before anything else. `resume` clears `halted`, and the next answer clears the device's halt."""
    from .mesh import delegate, labels
    return [{"device": r["id"], "label": labels.name(r),
             "reachable": r["last_seen"] is not None and now - r["last_seen"] <= delegate.OFFLINE_SECONDS}
            for r in record.devices(db) if r["state"] == "enrolled"]


def _device_lines(devices, reachable: str, away: str) -> list:
    return [(reachable if d["reachable"] else away).replace("LABEL", d["label"]) for d in devices]


def _cmd_stop(db, args, now):
    out = stop(db, now, revoke=args.revoke)
    running = (out["tasks_cancelled"] or 0) + (out["tasks_asked"] or 0)
    parts = ["no action task can exist in this version yet" if out["tasks_cancelled"] is None else
             f"{running} queued or running action{'s' if running != 1 else ''} cancelled",
             "no delegation can exist in this version yet" if out["requests_revoked"] is None else
             f"{out['requests_revoked']} delegations revoked",
             f"{out['grants_revoked']} grants revoked"]
    lines = ["Stopped: " + ", ".join(parts) + ".", words(HALTED)]
    return out, lines + _device_lines(out["devices"], DEVICE_HALTED, DEVICE_HALTS_LATER)


def _cmd_resume(db, args, now):
    loaded = config.load(db)
    if loaded.problem:
        raise Refused(f"{loaded.problem}: the settings could not be read; run `nsf nervous config reset` first")
    with store.write(db):
        config.write_row(db, dataclasses.replace(loaded.config, halted=False), now, by=BY)
    devices = devices_in_touch(db, now)
    return {"halted": False, "devices": devices}, [RESUMED] + _device_lines(devices, DEVICE_RESUMES, DEVICE_RESUMES)


# ---- what the owner reads: status, explain, probe --------------------------------------------------------------------

def _web_on(db) -> bool:
    """Whether web access is on (`status` says so; actions do not need it: owner decision D-N7)."""
    from ..webcortex import state as wstate
    return bool(wstate.get_config(db).enabled)


def _cmd_status(db, args, now):
    return status.build(db, now, web_on=_web_on(db))


def _cmd_explain(db, args, now):
    try:
        if args.trace:
            row, episode = explain.resolve(db, args.id)
            if row is None:
                raise Refused("no action task to trace" if episode is None else
                              "the episode belongs to no task (an exploration has no events)")
            return explain.trace(db, row["id"]), explain.trace_lines(db, row["id"])
        return explain.explain(db, args.id, now)
    except explain.Unknown as unknown:
        raise Refused(str(unknown)) from None


def probe(db, now, *, level=None, factories=None) -> tuple[list, list]:
    """What each level can do on your machine right now (SPEC 16.3): for each grant in force, every provider
    registered for its environment kind (of `level` only, when given) with its own `available` answer; then the kinds
    no grant opens, with their levels; then the sandbox's own check. Every provider made is closed again. The context
    is the runner's without `decided` (no MCP server starts) and with the vision level's keys (B5: the individual's
    db for its vision endpoint, and on a phone the phone's capture, never called): an answer is the provider's own
    check, which starts no server, browser, phone or model. N17 D2, D3: a phone grant that names no serial gets the
    practice phone's keys while it runs, as the runner does, and a line saying which; the phone level asks whether
    an adb server listens before any adb command (none starts); the vision gateway leaves no wake request (`wake`)."""
    from . import environments, levels, places
    from .levels import sandbox
    path = store.database_path(db)
    context = environments.provider_context(path) if path else None     # the keys the levels read (S1, L6)
    if context is not None:
        context["db"] = db          # B5: the vision level reads the individual's own vision endpoint settings
        context["wake"] = False     # D3: asking leaves no wake request for the on-demand vision server

    def phone_capture(env):         # B5: the phone level's capture is wired, as the runner wires it; never used here
        raise LookupError("the probe captures no screen")
    table = levels.registry(factories)
    out, lines = [], []
    live = [g for g in authority.load(db) if g.live(now)] if record.present(db, "nervous_grants") else []
    for grant in live:
        place = status.place_words({"scope_kind": grant.scope_kind, "scope_value": grant.scope_value,
                                    "risk_max": grant.risk_max, "detail": dict(grant.detail or {})})
        env = places.environment(grant, path)       # the one Environment builder (the runner's too)
        if not any((lv, env.kind) in table for lv in vocab.LEVELS):
            lines.append(PROBE_NO_PROVIDER.replace("PLACE", place).replace("KIND", env.kind))
            out.append({"grant": grant.id, "environment": env.kind, "level": None, "provider": None,
                        "reason": "no level is built for this kind"})
            continue
        here = dict(context, screencap=phone_capture) if context is not None and env.kind == "mobile" else context
        if env.kind == "mobile" and not (env.detail or {}).get("serial"):    # D2: what the runner would be given
            from .levels import mobile
            keys, why = mobile.practice_phone(here)
            here = dict(here or {}, **keys)
            lines.append((PROBE_PHONE.replace("SERIAL", keys["mobile_serial"]) if why is None else
                          PROBE_NO_PHONE.replace("REASON", why)).replace("PLACE", place))
        for provider, reason in levels.availability(env, context=here, factories=factories):
            try:
                if level not in (None, provider.level):
                    continue
                name = type(provider).__name__
                out.append({"grant": grant.id, "environment": env.kind, "level": provider.level, "provider": name,
                            "reason": reason})
                said = PROBE_READY if reason is None else PROBE_NOT.replace("REASON", str(reason))
                lines.append(said.replace("PLACE", place).replace("LEVEL", provider.level).replace("PROVIDER", name))
            finally:
                provider.close()
    granted = {g.environment for g in live}
    for kind in vocab.ENVIRONMENT_KINDS:
        built = [lv for lv in vocab.LEVELS if (lv, kind) in table and level in (None, lv)]
        if kind not in granted and (built or level is None):
            said = PROBE_NO_GRANT.replace("LEVELS", ", ".join(built)) if built else PROBE_NO_GRANT_NO_LEVEL
            lines.append(said.replace("KIND", kind))
    reason = sandbox.available()
    out.append({"grant": None, "environment": None, "level": None, "provider": "sandbox", "reason": reason})
    lines.append(PROBE_SANDBOX if reason is None else PROBE_NO_SANDBOX.replace("REASON", str(reason)))
    return out, lines


def _cmd_probe(db, args, now):
    return probe(db, now, level=args.level)


# ---- the trash (lane N21): see levels/cli.py, the one implementation ---------------------------------------------------

TRASH_HEAD = "The trash of FOLDER: COUNT."
TRASH_NONE = "The trash of FOLDER is empty."
TRASH_LINE = "ENTRY: PATH (KIND), moved to the trash WHEN, SOURCE."
TRASH_BY_TASK = "by {agent} in the task TASK"
TRASH_BY_PATH = "its original path read from its place in the trash"
TRASH_ODD = "ENTRY: left as it is, because PROBLEM."
TRASH_RESTORED = "Put back: PATH in FOLDER (from the trash entry ENTRY)."
TRASH_EMPTIED = "Deleted for good from the trash of FOLDER: COUNT older than DAYS (ENTRIES)."
TRASH_NOTHING_DUE = "Nothing in the trash of FOLDER is older than DAYS."
TRASH_ASK = "Delete COUNT from the trash for good? They cannot be put back. Type yes to delete: "
TRASH_KEPT = "Nothing was deleted."
TRASH_TYPE = "trash.empty"      # its type of approval (instance/approvals.py)
TRASH_ALLOWED = "Not asked: allowed by your standing choice (empty the trash for good)."
KIND_WORDS = {"file": "a file", "folder": "a folder", "link": "a link", "other": "a special file", None: "unknown"}


def _trash_folders(db, place=None) -> list:
    """The folders whose trash the commands read: every files grant of your machine (device home), in force or not,
    each once [(folder, grant ids)]; `place` (a grant id, or a folder) picks one, refused when it is none of them."""
    every = authority.load(db, revoked=True) if record.present(db, "nervous_grants") else []
    folders: dict = {}
    for g in every:
        if g.environment == "files" and g.scope_kind == "path_prefix" and g.device == "home":
            folders.setdefault(os.path.realpath(g.scope_value), []).append(g.id)
    if not folders:
        raise Refused("no folder was ever allowed on your machine, so there is no trash to read")
    if place is None:
        return sorted(folders.items())
    wanted = os.path.realpath(os.path.expanduser(place))
    found = [(f, ids) for f, ids in sorted(folders.items()) if place in ids or f == wanted]
    if not found:
        raise Refused(f"{place} is not the folder of a files grant you made, in force or not (see `nsf nervous "
                      "grants`)")
    return found


def _trash_records(db) -> dict:
    """entry name -> [(original path, its place in the trash, task id)]: the undo notes of removals that went to the
    trash, from the stored results of action tasks (levels/cli.py, lane N18's rule)."""
    from .levels import cli as cli_level
    if not _acting_tasks_exist(db):
        return {}
    out: dict = {}
    rows = db.execute("WITH t AS MATERIALIZED (SELECT id, result FROM web_tasks WHERE mode='act' AND result IS NOT NULL "
                      "AND json_valid(result) AND json_type(result, '$.action.undo') = 'array') "
                      "SELECT t.id, json_extract(u.value, '$.to'), json_extract(u.value, '$.from') FROM t, "
                      "json_each(t.result, '$.action.undo') u WHERE u.type = 'object' AND "
                      "json_extract(u.value, '$.undo') = 'move_path' AND substr(json_extract(u.value, '$.from'), 1, ?) "
                      "= ?", (len(cli_level.TRASH) + 1, cli_level.TRASH + "/")).fetchall()
    for task_id, to, frm in rows:
        entry = frm.split("/")[1] if isinstance(frm, str) and frm.count("/") >= 2 else None
        if entry:
            out.setdefault(entry, []).append((to, frm, task_id))
    return out


def _days(n: int) -> str:
    return f"{n} day{'s' if n != 1 else ''}"


def _confirm(question: str, option: str) -> str:
    """The owner's answer at the terminal, as typed; Refused when there is no terminal to ask at."""
    if not sys.stdin.isatty():
        raise Refused("emptying the trash deletes for good: run it at a terminal to confirm, or add --yes")
    print(option, file=sys.stderr, flush=True)
    print(question, end="", file=sys.stderr, flush=True)
    return sys.stdin.readline()


def _cmd_trash(db, args, now):
    from .levels import cli as cli_level
    action = args.trash_action
    try:
        if action == "list":
            out, lines = [], []
            records = _trash_records(db)
            for folder, ids in _trash_folders(db, args.place):
                items = cli_level.trash_entries(folder, records)
                out.append({"folder": folder, "grants": ids, "entries": items})
                good = [i for i in items if i["problem"] is None]
                lines.append(TRASH_HEAD.replace("FOLDER", folder).replace(
                    "COUNT", f"{len(good)} entr{'y' if len(good) == 1 else 'ies'}") if items else
                    TRASH_NONE.replace("FOLDER", folder))
                for i in items:
                    if i["problem"] is not None:
                        lines.append(TRASH_ODD.replace("ENTRY", i["entry"])
                                     .replace("PROBLEM", cli_level.TRASH_PROBLEMS[i["problem"]]))
                        continue
                    source = words(TRASH_BY_TASK).replace("TASK", i["task"]) if i["recorded"] else TRASH_BY_PATH
                    lines.append(TRASH_LINE.replace("ENTRY", i["entry"]).replace("PATH", i["path"])
                                 .replace("KIND", KIND_WORDS.get(i["kind"], "unknown"))
                                 .replace("WHEN", status.when(i["at"])).replace("SOURCE", source))
            return out, lines
        if action == "restore":
            records = _trash_records(db)
            folders = [(f, ids) for f, ids in _trash_folders(db, args.place)
                       if any(i["entry"] == args.entry for i in cli_level.trash_entries(f))]
            if not folders:
                raise Refused(f"there is no trash entry {args.entry} in the folders you allowed (see `nsf nervous "
                              "trash list`)")
            if len(folders) > 1:
                raise Refused(f"{args.entry} is in the trash of {len(folders)} folders; name one with --place")
            folder, ids = folders[0]
            item = cli_level.trash_restore(folder, args.entry, records)
            return ({"folder": folder, "grants": ids, "entry": item["entry"], "path": item["path"]},
                    [TRASH_RESTORED.replace("PATH", item["path"]).replace("FOLDER", folder)
                     .replace("ENTRY", item["entry"])])
        # empty
        if args.older_than < 0:
            raise Refused("--older-than is a number of days, 0 or more")
        folders = _trash_folders(db, args.place)
        due = [(folder, ids, cli_level.trash_due(folder, args.older_than * DAY, now)) for folder, ids in folders]
        count = sum(len(names) for _, _, names in due)
        how = None
        if count and not args.yes:
            from ..instance import approvals        # the owner's standing choice answers it, or the owner here
            how, answer = approvals.at_terminal(db, TRASH_TYPE, now, lambda: _confirm(TRASH_ASK.replace(
                "COUNT", f"{count} entr{'y' if count == 1 else 'ies'}"), approvals.terminal_option(TRASH_TYPE)))
            if how == "asked" and answer.strip().lower() != "yes":
                return {"deleted": [], "confirmed": False}, [TRASH_KEPT]
        out, lines = {"deleted": [], "confirmed": bool(count)}, []
        if how == "standing":
            from ..instance import approvals
            out["allowed"] = approvals.ALLOWED
            lines.append(TRASH_ALLOWED)
        for folder, ids, names in due:
            gone = cli_level.trash_empty(folder, names) if names else []
            out["deleted"].append({"folder": folder, "grants": ids, "entries": gone})
            lines.append(TRASH_EMPTIED.replace("FOLDER", folder).replace(
                "COUNT", f"{len(gone)} entr{'y' if len(gone) == 1 else 'ies'}")
                .replace("DAYS", _days(args.older_than)).replace("ENTRIES", ", ".join(gone)) if gone else
                TRASH_NOTHING_DUE.replace("FOLDER", folder).replace("DAYS", _days(args.older_than)))
        return out, lines
    except cli_level.Refused as refused:
        raise Refused(str(refused)) from None
    except OSError as error:
        raise Refused(f"the trash could not be read or changed: {error.strerror or type(error).__name__}") from None


PUT_BACK = "Put back: the earlier content of PATH in FOLDER."
PUT_BACK_TRASH = "What was there is in the trash: TRASHED (`nsf nervous trash restore ENTRY` brings it back)."


def _cmd_put_back(db, args, now):
    """Day 1 package 4 (review item 5): the earlier content a task kept when it wrote over a file (its undo note's
    capture), put back in its folder, which must be a folder you allowed on your machine; what is there now goes to the
    trash first (levels/cli.py put_back)."""
    import base64
    from . import environments, sidecar
    from .levels import cli as cli_level
    path = store.database_path(db)
    try:
        held = sidecar.read(environments.nervous_dir(path), args.capture) if path else None
    except ValueError:
        raise Refused(f"{args.capture} is not the name of an earlier content (see the task's “How to undo it”)") \
            from None
    try:
        body = json.loads(held["body"]) if held and held.get("kind") == "overwritten" else None
        folder, rel, data = body["root"], body["path"], base64.b64decode(body["base64"], validate=True)
    except (TypeError, KeyError, ValueError):
        body = None
    if body is None or not isinstance(folder, str) or not isinstance(rel, str):
        raise Refused(f"the earlier content {args.capture} is not kept (any more), or was kept before it said "
                      "where to go")
    folder = _trash_folders(db, folder)[0][0]          # only a folder you allowed on your machine
    try:
        moved = cli_level.put_back(folder, rel, data, now)
    except cli_level.Refused as refused:
        raise Refused(str(refused)) from None
    except OSError as error:
        raise Refused(f"the file could not be put back: {error.strerror or type(error).__name__}") from None
    lines = [PUT_BACK.replace("PATH", rel).replace("FOLDER", folder)]
    if moved:
        lines.append(PUT_BACK_TRASH.replace("TRASHED", moved).replace("ENTRY", moved.split("/")[1]))
    return {"folder": folder, "path": rel, "trashed": moved}, lines


# ---- the Trash page of the console (Day 1 package 6, docs/release/day1-2026-12-16/MANAGE_PAGES.md) -------------------
# The page names an entry or an earlier content by its name only, never a path. Only folders allowed now are read or
# changed; at the moment of a restore the folder is checked again (still allowed, the original name free, every step of
# the way inside it: levels/cli.py). Emptying the trash for good stays `nsf nervous trash empty` (ADR-144).

def _allowed_now(db) -> list:
    """The folders of the files grants in force on your machine [(folder, grant ids)]."""
    folders: dict = {}
    for g in authority.load(db) if record.present(db, "nervous_grants") else []:
        if g.environment == "files" and g.scope_kind == "path_prefix" and g.device == "home":
            folders.setdefault(os.path.realpath(g.scope_value), []).append(g.id)
    return sorted(folders.items())


def page_trash(db) -> dict:
    """{"folders": [{"folder", "entries": [{"entry", "path", "kind", "at", "task", "problem"}]}], "put_back": [{"capture",
    "path", "folder", "task"}]}: what the page lists."""
    from .levels import cli as cli_level
    records, out = _trash_records(db), []
    for folder, _ in _allowed_now(db):
        try:
            items = cli_level.trash_entries(folder, records)
        except OSError:
            items = []
        out.append({"folder": folder, "entries": [{k: i[k] for k in ("entry", "path", "kind", "at", "task", "problem")} for i in items]})
    backs = []
    if _acting_tasks_exist(db):
        for task_id, capture, rel in db.execute(
                "WITH t AS MATERIALIZED (SELECT id, result FROM web_tasks WHERE mode='act' AND result IS NOT NULL AND json_valid(result) "
                "AND json_type(result, '$.action.undo') = 'array') SELECT t.id, json_extract(u.value, '$.undo_capture'), "
                "json_extract(u.value, '$.path') FROM t, json_each(t.result, '$.action.undo') u WHERE u.type = 'object' AND "
                "json_extract(u.value, '$.undo') = 'write_file' AND json_type(u.value, '$.undo_capture') = 'text' ORDER BY t.id DESC LIMIT 50"):
            backs.append({"capture": capture, "path": rel, "task": task_id})
    return {"folders": out, "put_back": backs}


def page_restore(db, entry, now) -> dict:
    """Restore one trash entry, by its name, into the folder allowed now that holds it; Refused in plain words else."""
    from .levels import cli as cli_level
    if not isinstance(entry, str) or not cli_level.TRASH_ENTRY.fullmatch(entry):
        raise Refused("that is not the name of something in the trash")
    held = []
    for folder, _ in _allowed_now(db):
        try:
            if any(i["entry"] == entry for i in cli_level.trash_entries(folder)):
                held.append(folder)
        except OSError:
            continue
    if not held:
        raise Refused("it is not in the trash of a folder you allow now, so nothing was changed. If you took the folder "
                      "back, allow it again under Allowed places first")
    if len(held) > 1:
        raise Refused("it is in the trash of more than one folder; restore it with `nsf nervous trash restore` and --place")
    out, _ = _cmd_trash(db, argparse_like(trash_action="restore", place=held[0], entry=entry), now)
    return out


def page_put_back(db, capture, now) -> dict:
    """Put back the earlier content a task kept when it wrote over a file, into its folder, which must be allowed now;
    what is there now goes to the trash first (`nsf nervous put-back`)."""
    if not isinstance(capture, str) or not capture or len(capture) > 200 or "/" in capture:
        raise Refused("that is not the name of an earlier content")
    from . import environments, sidecar
    path = store.database_path(db)
    try:
        held = sidecar.read(environments.nervous_dir(path), capture) if path else None
        body = json.loads(held["body"]) if held and held.get("kind") == "overwritten" else None
    except (ValueError, TypeError, KeyError):
        body = None
    allowed = {f for f, _ in _allowed_now(db)}
    if not isinstance(body, dict) or not isinstance(body.get("root"), str) or os.path.realpath(body["root"]) not in allowed:
        raise Refused("its folder is not allowed now, or the earlier content is not kept any more, so nothing was changed")
    out, _ = _cmd_put_back(db, argparse_like(capture=capture), now)
    return out


def argparse_like(**kw):
    import types
    return types.SimpleNamespace(**kw)


def _later_modules() -> list:
    """The modules of CLI_MODULES, in that order, each imported by a literal statement (module doc)."""
    from . import cli_skills
    from .mesh import cli as mesh_cli
    from . import cli_foresight
    return [cli_skills, mesh_cli, cli_foresight]


# ---- the parser ------------------------------------------------------------------------------------------------------

def _handler(command):
    def run(args):
        try:
            db = store.open_existing(store.resolve_db(args), graph_migration=False)
        except InstanceError as error:
            print(f"nsf nervous: {error}", file=sys.stderr)
            return 2
        try:
            out, lines = command(db, args, _now())
        except (Refused, InstanceError) as refused:
            print(f"nsf nervous {args.nervous_command}: {refused}", file=sys.stderr)
            return 2
        finally:
            db.close()
        if args.json:
            print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False))
        else:
            print("\n".join(lines))
        return 0
    return run


def register(sub):
    p = sub.add_parser("nervous", help="actions: what you allow on your machine (grants, settings, the stop switch)")
    nsub = p.add_subparsers(dest="nervous_command", required=True, metavar="COMMAND")

    def command(parent, name, help_text, handler):
        q = parent.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(handler))
        return q

    c = nsub.add_parser("config", help="show or change the action settings")
    csub = c.add_subparsers(dest="config_action", required=True, metavar="ACTION")
    command(csub, "show", "every setting and who wrote it", _cmd_config)
    q = command(csub, "set", "set one setting (JSON for lists and objects)", _cmd_config)
    q.add_argument("field")
    q.add_argument("value")
    q = command(csub, "reset", "one setting, or all of them, back to the default", _cmd_config)
    q.add_argument("field", nargs="?", default=None)
    for action in ("pin", "unpin"):
        q = command(csub, action, f"{action} a setting regulation may change", _cmd_config)
        q.add_argument("field")

    g = nsub.add_parser("grant", help="allow actions in one place, up to one risk")
    gsub = g.add_subparsers(dest="grant_kind", required=True, metavar="KIND")
    shown = {"files": "PATH", "web": "DOMAIN", "terminal": "FAMILY", "service": "NAME", "http": "HOST",
             "desktop": "APP", "mobile": "PACKAGE"}
    for kind, metavar in shown.items():
        q = command(gsub, kind, f"a grant for {KINDS[kind][0]} ({metavar})", _cmd_grant)
        q.add_argument("value", metavar=metavar)
        q.add_argument("--up-to", required=True, choices=vocab.RISK_CLASSES, help="the highest risk allowed")
        q.add_argument("--origins", help="where a task may come from, some of " + ",".join(vocab.GRANT_ORIGINS))
        q.add_argument("--days", type=int, help="expires after N days (default: no expiry)")
        q.add_argument("--tasks", type=int, default=grants.DEFAULT_BUDGET["tasks_per_day"], help="tasks a day")
        q.add_argument("--ops", type=int, default=grants.DEFAULT_BUDGET["operations_per_day"],
                       help="operations a day")
        q.add_argument("--outward", type=int, default=grants.DEFAULT_BUDGET["outward_per_day"],
                       help="operations a day that send something out")
        q.add_argument("--secret", action="append", metavar="NAME", help="a secret operations may use (repeatable)")
        q.add_argument("--device", metavar="LABEL",
                       help="the place is on an enrolled device (its label in `nsf nervous devices`), not here")
        q.add_argument("--note", help="a note of up to 200 characters")
        q.add_argument("--yes-irreversible", action="store_true", help="confirm a grant up to irreversible")
        if kind in ("web", "http"):
            q.add_argument("--loopback", action="store_true", help="a service on this machine (127.0.0.1)")
        if kind == "files":
            q.add_argument("--run", action="store_true",
                           help="a script or command your request names may run there, in the sandbox "
                                "(needs --up-to persistent)")
            q.add_argument("--delete-for-good", action="store_true",
                           help="removals here are for good, not to the trash (needs --up-to irreversible)")
        if kind == "terminal":
            q.add_argument("--cwd", required=True, help="the folder the commands run in")
        if kind in ("terminal", "service"):
            q.add_argument("--network", action="store_true", help="let the commands reach the network")
        if kind == "service":
            q.add_argument("--command", help="the command line that starts the server")
            q.add_argument("--tool-risk", action="append", metavar="TOOL=RISK",
                           help="the risk of one of the service's tools, RISK one of " + ", ".join(vocab.RISK_CLASSES)
                                + " (repeatable); a tool not named here counts as irreversible, so it is refused "
                                  "unless the request and this permission allow changes that cannot be undone")
        if kind == "desktop":
            q.add_argument("--live-session", action="store_true", help="act in your live desktop session")
            q.add_argument("--yes-live-session", action="store_true", help="confirm a live session grant")
            q.add_argument("--cua", metavar="URL", help="a Cua computer on this machine (a loopback URL) that runs "
                                                         "the application")
            q.add_argument("--cua-secret", metavar="NAME", help="the stored secret that is the Cua computer's key "
                                                                 "(its name; set it with nsf nervous secret)")
        if kind in ("desktop", "mobile"):                  # R-9, R-11
            q.add_argument("--local-only", action="store_true",
                           help="this application sends nothing anywhere (its buttons are lasting changes, not "
                                "sending things out)")

    command(nsub, "grants", "every grant, those in force first", _cmd_grants)
    q = command(nsub, "revoke", "revoke one grant, or every grant in force", _cmd_revoke)
    q.add_argument("id", nargs="?", default=None)
    q.add_argument("--all", action="store_true")
    s = nsub.add_parser("secret", help="secrets action tasks may use")
    ssub = s.add_subparsers(dest="secret_action", required=True, metavar="ACTION")
    q = command(ssub, "set", "store a secret read from standard input", _cmd_secret)
    q.add_argument("name")
    q = command(nsub, "stop", "stop every action now (and with --revoke, revoke every grant)", _cmd_stop)
    q.add_argument("--revoke", action="store_true")
    command(nsub, "resume", "let action tasks run again", _cmd_resume)
    command(nsub, "status", "what is allowed where, and what acted today", _cmd_status)
    q = command(nsub, "explain", "the causal chain of an action task, step by step", _cmd_explain)
    q.add_argument("id", nargs="?", default=None, help="a task id, or an episode id (ne_...); the newest by default")
    q.add_argument("--trace", action="store_true", help="the task's events as JSON lines (digests and handles only)")
    q = command(nsub, "probe", "what each level can do on your machine right now, and why not", _cmd_probe)
    q.add_argument("level", nargs="?", default=None, choices=vocab.LEVELS, help="one level only")
    t = nsub.add_parser("trash", help="what removals put in the trash of the folders you allowed: list, put back, "
                                      "delete for good")
    tsub = t.add_subparsers(dest="trash_action", required=True, metavar="ACTION")
    q = command(tsub, "list", "every entry in the trash of the folders you allowed, with its original path",
                _cmd_trash)
    q.add_argument("place", nargs="?", default=None, metavar="PLACE", help="a grant id or the folder (default: all)")
    q = command(tsub, "restore", "put one entry back where it was (never over something there now)", _cmd_trash)
    q.add_argument("entry", metavar="ENTRY", help="the entry's name, as `trash list` shows it")
    q.add_argument("--place", default=None, help="a grant id or the folder, when the name is in two trashes")
    q = command(tsub, "empty", "delete for good the entries older than some days (asks you to confirm)", _cmd_trash)
    q.add_argument("place", nargs="?", default=None, metavar="PLACE", help="a grant id or the folder (default: all)")
    q.add_argument("--older-than", type=int, required=True, metavar="DAYS", help="only entries older than this")
    q.add_argument("--yes", action="store_true", help="do not ask: delete them")
    q = command(nsub, "put-back", "put back the earlier content of a file a task wrote over (what is there now goes "
                "to the trash)", _cmd_put_back)
    q.add_argument("capture", metavar="KEPT", help="the name the task's “How to undo it” gives")
    for module in _later_modules():
        module.register(nsub, command)


__all__ = ["CLI_MODULES", "Refused", "line", "probe", "register", "stop"]
