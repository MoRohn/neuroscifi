"""`nsf nervous`: the owner's commands for the nervous system (NERVOUS SPEC 5.2, 6.1, 6.6, 16.3), wave W1 part.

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

Step 2 of `stop` acts on `web_tasks` rows with `mode = 'act'`, which exist from migration 30 (its CHECK names the
status `acting`); step 3 on `nervous_requests`, which exists from migration 32. On a file without them each step
has nothing to act on and says so; neither is pretended. The signed `halt` to enrolled devices comes with W5.

Every sentence is a plain literal rendered by `agent_words.words` (tokens, never an f-string); no sentence claims an
improvement. Exit 0 on success, 2 when the command is refused (one line on stderr).
"""

from __future__ import annotations

import dataclasses
import json
import shlex
import sys
import time

from ..agent_words import words
from ..instance import store
from ..instance.errors import InstanceError, ValidationError
from . import authority, config, grants, record, vocab

BY = "owner_cli"
_now = time.time        # the commands' clock (tests set it)
DAY = 86400.0
KINDS = {"files": ("files", "path_prefix"), "web": ("web", "domain"), "terminal": ("terminal", "command_family"),
         "service": ("service", "mcp_server"), "http": ("service", "http_host"), "desktop": ("desktop", "application"),
         "mobile": ("mobile", "android_package")}
SCOPE_WORDS = {"path_prefix": "the folder", "domain": "the site", "command_family": "the commands",
               "mcp_server": "the service", "http_host": "the address", "application": "the application",
               "android_package": "the app"}
STOP_REASON = "stopped by the owner"
HALTED = "Stopped: nothing acts until `nsf nervous resume`; {agent} does nothing in your environments meanwhile."
RESUMED = "Resumed: action tasks may run again within the grants you hold."
SECRET_STORED = "Stored {name}; the value is never shown to the model or sent to another device."
NO_GRANT = "No grant: {agent} does not act anywhere."
UNREADABLE = ("The nervous settings could not be read (WORD); {agent} does nothing in your environments until you run "
              "`nsf nervous config reset`.")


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
                             ("loopback", (grant.detail or {}).get("loopback") == 1)) if on]
    names = grant.secrets
    return (f"{grant.id} {SCOPE_WORDS[grant.scope_kind]} {grant.scope_value}"
            + (f" in {grant.detail['cwd']}" if grant.scope_kind == "command_family" else "")
            + f" ({grant.environment}), up to {vocab.RISK_WORDS[grant.risk_max]}, from {', '.join(grant.origins)}"
            + (f", with {', '.join(extra)}" if extra else "")
            + (f", secrets {', '.join(names)}" if names else "")
            + f"; {used['operations']} of {grant.budget['operations_per_day']} operations today; {when}")


def _cmd_grant(db, args, now):
    environment, scope_kind = KINDS[args.grant_kind]
    if args.up_to == "irreversible" and not args.yes_irreversible:
        raise Refused("a grant up to irreversible changes needs --yes-irreversible as well")
    if getattr(args, "live_session", False) and not args.yes_live_session:
        raise Refused("a live session grant needs --yes-live-session as well")
    if args.device is not None:
        raise Refused("no device of that name: only this machine can be granted for now")
    spec = {"environment": environment, "scope_kind": scope_kind, "scope_value": args.value, "risk_max": args.up_to,
            "budget": {"tasks_per_day": args.tasks, "operations_per_day": args.ops, "outward_per_day": args.outward},
            "secrets": args.secret or [], "note": args.note}
    if args.origins is not None:
        spec["origins"] = [w.strip() for w in args.origins.split(",") if w.strip()]
    if args.days is not None:
        if not 0 < args.days <= 3650:
            raise Refused("--days is from 1 to 3650")
        spec["expires_at"] = now + args.days * DAY
    for name in ("loopback", "network", "live_session"):
        if getattr(args, name, False):
            spec[name] = True
    if getattr(args, "cwd", None) is not None:
        spec["cwd"] = args.cwd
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
    return out


def _cmd_stop(db, args, now):
    out = stop(db, now, revoke=args.revoke)
    running = (out["tasks_cancelled"] or 0) + (out["tasks_asked"] or 0)
    parts = ["no action task can exist in this version yet" if out["tasks_cancelled"] is None else
             f"{running} queued or running action{'s' if running != 1 else ''} cancelled",
             "no delegation can exist in this version yet" if out["requests_revoked"] is None else
             f"{out['requests_revoked']} delegations revoked",
             f"{out['grants_revoked']} grants revoked"]
    lines = ["Stopped: " + ", ".join(parts) + ".", words(HALTED)]
    return out, lines


def _cmd_resume(db, args, now):
    loaded = config.load(db)
    if loaded.problem:
        raise Refused(f"{loaded.problem}: the settings could not be read; run `nsf nervous config reset` first")
    with store.write(db):
        config.write_row(db, dataclasses.replace(loaded.config, halted=False), now, by=BY)
    return {"halted": False}, [RESUMED]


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
        q.add_argument("--device", help="an enrolled device (not yet available)")
        q.add_argument("--note", help="a note of up to 200 characters")
        q.add_argument("--yes-irreversible", action="store_true", help="confirm a grant up to irreversible")
        if kind in ("web", "http"):
            q.add_argument("--loopback", action="store_true", help="a service on this machine (127.0.0.1)")
        if kind == "terminal":
            q.add_argument("--cwd", required=True, help="the folder the commands run in")
        if kind in ("terminal", "service"):
            q.add_argument("--network", action="store_true", help="let the commands reach the network")
        if kind == "service":
            q.add_argument("--command", help="the command line that starts the server")
            q.add_argument("--tool-risk", action="append", metavar="TOOL=RISK", help="a tool's risk (repeatable)")
        if kind == "desktop":
            q.add_argument("--live-session", action="store_true", help="act in your live desktop session")
            q.add_argument("--yes-live-session", action="store_true", help="confirm a live session grant")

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


__all__ = ["register", "stop", "line"]
