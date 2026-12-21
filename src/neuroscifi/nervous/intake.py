"""Where an action task begins (NERVOUS SPEC 10.4-10.6 with AMENDMENTS A3, E3, E6 and ruling R-8): what kind choice
may offer, the budget an action task is given, the objective's risk ceiling and the action questions' own limit.

- `offer(db, origin, family, now=None)` -> the granted places `[{"kind", "name"}]` (at most MAX_PLACES), or None when
  no action may be offered: no live grant for this origin, the settings unreadable or halted, an origin outside the
  settings' `origins`, a family (Pocket's family devices never act in the first landing, D-N6), an autonomous origin,
  a monitor or `mcp` (SPEC 10.5). A place's name is a grant's path base name (files; a terminal grant's folder), its
  domain (web, http_host; no `*.` and no port), its server (mcp_server), its application or its package. Grants have
  no label at schema 30 (the device labels of SPEC 4.3 come with migration 32), so none is offered.
- `act_cue(objective, places, name=None)`: the rules path of kind choice (intent.act_cue, AMENDMENTS E6).
- `actions_open(db, now=None)` -> whether an action task may run now: a live grant and the nervous settings readable
  and not halted. The web-research switch is not read (owner decision D-N7, 2026-12-10: actions do not need web
  research on). The worker reads it to run action tasks while web research is off (webcortex/scheduler.py work);
  `offer` is the same rule for one origin and family.
- `budget(db)` -> the per-task budget of an action task: the settings' max_* values at submission (SPEC 10.6).
- `ceiling(db, objective, now=None)` -> (risk word, reason word of vocab.CEILING_REASONS), computed once at submission
  from the objective's text and the grants table only (ruling R-8): `intent.ceiling(objective)`, raised from
  `persistent` to `outward` only when the objective names the place of a live remote grant (`cue_and_granted_place`);
  remote is a domain or http_host grant without loopback, an mcp_server grant, an application or android_package
  grant without the owner's `local_only` (rulings R-9, R-11: its buttons may send), or any grant on a device other
  than home. Place naming is act_cue's: a whole word or phrase. Nothing else raises a ceiling:
  reversible and observe never move, irreversible still needs A3's two cues. The grant's risk_max and the outward
  budget still bound every operation (authority.decide).
- `open_action_question(db, task_id, question, now)` -> the pending id, or None when settings
  `max_open_action_questions` action questions are already open (AMENDMENTS E3: scope ACTION_SCOPE + task id, not
  counted by knowledge.web_question_load). Caller owns the transaction.

Nothing here writes outside `open_action_question`, and nothing reads an environment: a page, a file or a model's
answer cannot reach `offer` or `ceiling`.
"""

from __future__ import annotations

import os
import posixpath
import re
import time

from . import authority, config, intent, record

MAX_PLACES = 12
ACTION_SCOPE = "web:action:"
REMOTE_SCOPES = ("mcp_server",)                         # remote whatever their device
LOCAL_ONLY_SCOPES = ("application", "android_package")   # remote unless the owner's local_only (R-9, R-11)
WEB_SCOPES = ("domain", "http_host")                     # remote unless loopback
NEVER_OFFERED = ("mcp",)
_AUTONOMOUS = re.compile(r"(?:curiosity|refresh:.*|monitor:.*)")
BUDGET_FIELDS = ("max_steps", "max_seconds", "max_tokens", "max_rounds", "max_replans")


def _host_name(value: str) -> str:
    host = value[2:] if value.startswith("*.") else value
    if host.startswith("["):
        return host[1:host.index("]")] if "]" in host else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def _base(path) -> str | None:
    if not isinstance(path, str) or not path:
        return None
    name = posixpath.basename(path.rstrip("/"))
    return name or None


def place_name(grant: authority.Grant) -> str | None:
    """The name a request uses for the place `grant` covers (module doc), or None."""
    kind, value = grant.scope_kind, grant.scope_value
    if kind == "path_prefix":
        return _base(value)
    if kind == "command_family":
        return _base((grant.detail or {}).get("cwd"))
    if kind in WEB_SCOPES:
        return _host_name(value)
    return value if isinstance(value, str) and value else None


def remote(grant: authority.Grant) -> bool:
    """Whether the grant's place is outside this machine or may send out of it (rulings R-8, R-9, R-11)."""
    if grant.device != "home" or grant.scope_kind in REMOTE_SCOPES:
        return True
    if grant.scope_kind in LOCAL_ONLY_SCOPES:
        return not authority.local_only(grant)
    return grant.scope_kind in WEB_SCOPES and (grant.detail or {}).get("loopback") != 1


def _live(db, now: float) -> list:
    if not record.present(db, "nervous_grants"):
        return []
    return [g for g in authority.load(db) if g.live(now)]


def offer(db, origin, family, now: float | None = None) -> list[dict] | None:
    """The granted places kind choice may offer `act` for, or None (module doc)."""
    if family is not None or not isinstance(origin, str) or origin in NEVER_OFFERED or _AUTONOMOUS.fullmatch(origin):
        return None
    loaded = config.load(db)
    if loaded.inert or origin not in loaded.config.origins:
        return None
    now = time.time() if now is None else now
    places = []
    for grant in _live(db, now):
        name = place_name(grant)
        place = {"kind": grant.environment, "name": name}
        if origin in grant.origins and name and place not in places:
            places.append(place)
    return places[:MAX_PLACES] or None


def actions_open(db, now: float | None = None) -> bool:
    """Whether an action task may run now: a live grant, the settings readable and not halted (module doc, D-N7)."""
    if config.load(db).inert:
        return False
    return bool(_live(db, time.time() if now is None else now))


def act_cue(objective: str, places, name: str | None = None) -> bool:
    """The rules path of kind choice: an act opener first and a granted place named (intent.act_cue)."""
    return bool(places) and intent.act_cue(objective, places, name=name)


def inside_place(db, origin, family, path: str, now: float | None = None) -> bool:
    """Day 1 package 5 (UAT-08): whether `path` (a path a request says; "~/" is the owner's home) lies in a folder the
    owner allowed this origin to act in: a live files or terminal grant that `offer` would offer. Such a path names a
    place of theirs, not private data to keep from the model on their own machine."""
    if offer(db, origin, family, now) is None or not isinstance(path, str):
        return False
    from . import environments, places
    now = time.time() if now is None else now
    target = os.path.expanduser(path)
    return any(origin in g.origins and g.environment in environments.ROOTED
               and (root := places.environment(g).root) and environments.within(root, target) for g in _live(db, now))


def asks_to_act(text: str) -> bool:
    """Whether a message asks to do something, whatever is allowed (intent.asks_to_act; Day 1 package 5)."""
    return intent.asks_to_act(text)


def any_place(db, now: float | None = None) -> bool:
    """Whether any grant is live now, whatever the settings say (Day 1 package 5)."""
    return bool(_live(db, time.time() if now is None else now))


def names_own_files(text: str) -> bool:
    """Whether a message names the person's own files (intent.names_own_files; Day 1 package 5)."""
    return intent.names_own_files(text)


def opens_as_action(text: str) -> bool:
    """Whether a message begins as a request to do something (intent.opens_as_action), whatever is allowed."""
    return intent.opens_as_action(text)


# Quotes can delimit actual operands. Do not treat these as evidence of
# permission or broaden the action runner's classifier.
_FILE_OPERATION = re.compile(
    r"^(?:(?:please|can you|could you|would you)[,\s]+)*(?:rename|move|copy|delete|remove|edit)\s+"
    r"(?:(?:the|my|our)\s+)?(?:(?:old |new )?(?:files?|folders?)\b|[^\s/]+\.[a-z0-9]{1,16}\b|[\"“'`][^\"”'`\n]+\.\w+)", re.I)


def file_refusal(db, text, origin, now):
    """Keep a local instruction local even when kind choice cannot offer actions."""
    if not (names_own_files(text) and asks_to_act(text)) and not _FILE_OPERATION.match(text.strip()):
        return None
    if config.load(db).inert:
        return "Actions are paused or unavailable. Check action settings and Allowed places before asking again."
    roots = [p for p in offer(db, origin, None, now) or () if p["kind"] in ("files", "terminal")]
    if act_cue(text, roots):
        return None
    if roots:
        return "I couldn't match that file to an action. Name the allowed folder and the file, and ask again."
    if any_place(db, now):
        return "No eligible folder is allowed here. Check this device and folder in Allowed places and ask again."
    return "Allow a folder first: open Allowed places in the Menu, choose the folder, and ask again."


def budget(db) -> dict:
    """An action task's budget: the settings' max_* values now (the defaults when the row cannot be read)."""
    cfg = config.load(db).config
    return {name: getattr(cfg, name) for name in BUDGET_FIELDS}


def ceiling(db, objective: str, now: float | None = None) -> tuple[str, str]:
    """(the objective's risk ceiling, why: a CEILING_REASONS word), from the objective and the grants only."""
    found = intent.ceiling(objective)
    if found != "persistent":
        return found, "cue"
    now = time.time() if now is None else now
    for grant in _live(db, now):
        name = place_name(grant)
        if remote(grant) and name and intent._whole_word(name, objective):
            return "outward", "cue_and_granted_place"
    return found, "cue"


def open_action_question(db, task_id: str, question: str, now: float) -> int | None:
    """Open (or add to) the action question of `task_id`, within settings `max_open_action_questions`; None when the
    limit is reached and no question of this task is open. Caller owns the transaction."""
    from ..webcortex import knowledge
    scope = ACTION_SCOPE + task_id
    held = db.execute("SELECT 1 FROM pending WHERE scope=? AND resolved_at IS NULL LIMIT 1", (scope,)).fetchone()
    if held is None:
        limit = config.load(db).config.max_open_action_questions
        open_now = db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL AND substr(scope, 1, ?) = ?",
                              (len(ACTION_SCOPE), ACTION_SCOPE)).fetchone()[0]
        if open_now >= limit:
            return None
    return knowledge.open_question(db, scope, question, now)


__all__ = ["ACTION_SCOPE", "BUDGET_FIELDS", "MAX_PLACES", "act_cue", "actions_open", "budget", "ceiling", "offer", "any_place", "file_refusal", "asks_to_act", "inside_place", "names_own_files", "opens_as_action",
           "open_action_question", "place_name", "remote"]
