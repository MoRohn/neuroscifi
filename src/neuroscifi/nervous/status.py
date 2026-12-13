"""The sentences of `nsf nervous status` (NERVOUS SPEC 16.3): what the owner reads of the nervous system, from the
stored rows only (nervous/observe.py) and the web switch the command line reads.

build(db, now, *, web_on, name=None) -> (the figures as one object, the sentences). In this order: the settings
problem (when the row cannot be read), where actions are allowed and how far (the grants in force, by place, with
the risk in words), the stop switch, the web switch (actions do not need it on: owner decision D-N7), the action
tasks queued or acting, today's action tasks, operations and checked steps (the UTC day, assumption A9), the results
by level from the routing statistics (decayed counts: recent results weigh more), skills, the last change regulation
or the owner made to a regulated setting (record.policies; N17 D4: only when there is one), what is not tried enough
yet in the granted places and what the last practice did (nervous/explore.py; N19: only with a grant), devices, and
where to see what each level can do right now (`nsf nervous probe`).

Every sentence is a fixed template (the constants below, pinned by tests/nervous/test_status_words.py): agent tokens
in plain literals rendered by `agent_words.words`, the values filled in afterwards with `str.replace`. No sentence
claims that anything improved: the figures are counts. Machines are "your machine"; nothing here is estimated.
"""

from __future__ import annotations

import json
import time

from ..agent_words import words
from . import explore, observe, record, vocab, words as nwords

# Places by scope kind (also the grant lines of `nsf nervous grants`, nervous/cli.py).
SCOPE_WORDS = {"path_prefix": "the folder", "domain": "the site", "command_family": "the commands",
               "mcp_server": "the service", "http_host": "the address", "application": "the application",
               "android_package": "the app"}
# The levels in plain words, as a person reads "acted through ..." / "results ... LEVEL".
LEVEL_WORDS = {"api": "a service's own interface", "cli": "the command level",
               "structure": "the page or window structure", "vision": "what the screen shows",
               "input": "keys and the pointer"}

CAN_ACT = "{Agent} can act in COUNT you allowed: PLACES."
NO_GRANT = "No grant: {agent} does not act anywhere."
UNREADABLE = ("The nervous settings could not be read (WORD); {agent} does nothing in your environments until you run "
              "`nsf nervous config reset`.")
STOPPED = "Stopped by you: nothing acts until `nsf nervous resume` (the settings were last written WHEN)."
WEB_OFF = ("Web research is off. Actions do not need it: {agent} still acts in the places you allowed (a site you "
           "allowed included), and an action never searches the web.")
NOW_ACTING = "Now: ACTING acting and QUEUED queued (newest: TASK)."
TODAY = "Today: TASKS, OPERATIONS; PASSED checked another way and passed, FAILED failed, REFUSED refused."
TODAY_UNCHECKED = " UNCHECKED acted, not checked."
TODAY_PERFORMING = " PERFORMING still being done."
# v1 N2 (spec-v1 N-e): a step that passed a check in the same place it changed is not counted as checked; a step cut
# off midway is not "still being done"; and how the day's action tasks ended, in explain's outcome words
TODAY_SAME = " SAME of the operations passed only a check made in the same place they changed."
TODAY_CUT = " CUT cut off midway, so whether they happened is not known."
ENDED = "Action tasks that ended today: ITEMS."
TODAY_NOTHING = "Today: no action task and no operation."
RESULTS = "Results by level so far (recent results weigh more): LINES."
RESULT = "KIND through LEVEL: OPS, PASSED passed, FAILED failed"
RESULTS_NONE = "Results by level: nothing has acted yet."
SKILLS = "Skills: ACTIVE in use, ELIGIBLE waiting for you (nsf nervous skills), PROPOSED being tried."
SKILLS_NONE = "Skills: none yet."
POLICY = "Last change to a setting: FIELD from BEFORE to AFTER, by WHO on WHEN; STATE."
POLICY_BY = {"regulation": "{agent}'s own regulation", "owner": "you"}
POLICY_STATE = {"in_force": "in force while GUARD is measured for DAYS", "kept": "kept", "reverted": "undone",
                "superseded": "replaced by a later change"}
EXPLORE = "Not tried enough yet in the places you allowed: FOUND (`nsf nervous status --json` lists them); PRACTICE."
EXPLORE_OFF = "nothing is practised while night operations is 0"
EXPLORE_NONE = "nothing practised yet"
EXPLORE_LAST = ("the last practice, on WHEN, ran PRACTISED read-only in a copy of the place, never in the place "
                "itself")
DEVICES ="Devices: COUNT enrolled besides your machine."
DEVICES_NONE = "Devices: none enrolled besides your machine."
PROBE = "What each level can do on your machine right now: nsf nervous probe."
TEMPLATES = (CAN_ACT, NO_GRANT, UNREADABLE, STOPPED, WEB_OFF, NOW_ACTING, TODAY, TODAY_UNCHECKED, TODAY_PERFORMING,
             TODAY_SAME, TODAY_CUT, ENDED, TODAY_NOTHING, RESULTS, RESULT, RESULTS_NONE, SKILLS, SKILLS_NONE, POLICY,
             EXPLORE, EXPLORE_OFF, EXPLORE_NONE, EXPLORE_LAST, DEVICES, DEVICES_NONE, PROBE)


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def when(at) -> str:
    """An instant to the minute, in UTC (the grant lines' form)."""
    return "never" if at is None else time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(at))


def number(x) -> str:
    """A decayed count: a whole number when it is one, else one decimal."""
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def place_words(grant: dict) -> str:
    """'the folder Notes (lasting changes)'."""
    return f"{SCOPE_WORDS[grant['scope_kind']]} {observe.place(grant)} ({vocab.RISK_WORDS[grant['risk_max']]})"


def listed(items: list) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def last_policy(db) -> dict | None:
    """The newest row of regulation's policy changes (record.policies), None when there is none or no table."""
    if not record.present(db, "nervous_policies"):
        return None
    rows = record.policies(db, limit=1)
    return rows[0] if rows else None


def policy_line(row: dict, name: str | None = None) -> str:
    """'Last change to a setting: skill k from 3 to 4, by you on 2027-01-15 08:00 UTC; kept.'"""
    def value(x) -> str:
        text = json.dumps(x, separators=(",", ":"), sort_keys=True)
        return text if len(text) <= 40 else text[:39] + "…"
    state = (POLICY_STATE[row["state"]].replace("GUARD", row["guard"].replace("_", " "))
             .replace("DAYS", plural(row["window_days"], "day")))
    return (POLICY.replace("FIELD", row["field"].replace("_", " ")).replace("BEFORE", value(row["before"]))
            .replace("AFTER", value(row["after"])).replace("WHO", words(POLICY_BY[row["by"]], name))
            .replace("WHEN", when(row["created_at"])).replace("STATE", state))


def build(db, now: float, *, web_on: bool | None, name: str | None = None) -> tuple[dict, list]:
    """The figures (for `--json`) and the sentences of `nsf nervous status`. `web_on`: whether web access is on (the
    command line reads it; None: not read, nothing is said of it)."""
    loaded = observe.settings(db)
    grants = observe.live_grants(db, now)
    used = observe.usage(db, now)
    active = observe.active_tasks(db)
    day = observe.today(db, now)
    routes = observe.reliability(db)
    held = observe.skills(db)
    enrolled = observe.devices(db)
    policy = last_policy(db)
    found = explore.discover(db, now, loaded.config) if grants else {"found": 0, "gaps": []}
    practice = explore.last_practice(db) if grants and record.present(db, "web_events") else None
    out = {"problem": loaded.problem, "halted": loaded.config.halted, "web_on": web_on,
           "grants": [{"id": g["id"], "environment": g["environment"], "scope_kind": g["scope_kind"],
                       "place": observe.place(g), "risk_max": g["risk_max"], "budget": g["budget"],
                       "used_today": used.get(g["id"], {"tasks": 0, "operations": 0, "outward": 0}),
                       "expires_at": g["expires_at"]} for g in grants],
           "active": [{"id": t["id"], "status": t["status"]} for t in active], "today": day,
           "reliability": routes, "skills": held, "devices": enrolled,
           "policy": None if policy is None else {k: policy[k] for k in ("id", "field", "before", "after", "state",
                                                                         "by", "created_at")},
           "explore": {"found": found["found"], "gaps": found["gaps"], "last_practice": practice}}
    lines = []
    if loaded.problem:
        lines.append(words(UNREADABLE, name).replace("WORD", loaded.problem))
    if grants:
        count = plural(len(grants), "place")
        lines.append(words(CAN_ACT, name).replace("COUNT", count)
                     .replace("PLACES", listed([place_words(g) for g in grants])))
    else:
        lines.append(words(NO_GRANT, name))
    if loaded.config.halted:
        lines.append(STOPPED.replace("WHEN", when(loaded.set_at)))
    if grants and web_on is False:
        lines.append(words(WEB_OFF, name))
    if active:
        acting = sum(1 for t in active if t["status"] == "acting")
        lines.append(NOW_ACTING.replace("ACTING", str(acting)).replace("QUEUED", str(len(active) - acting))
                     .replace("TASK", active[0]["id"]))
    if day["tasks"] or day["operations"] or day["refused"] or day["performing"] or day["cut_off"]:
        line = (TODAY.replace("TASKS", plural(day["tasks"], "action task"))
                .replace("OPERATIONS", plural(day["operations"], "operation"))
                .replace("PASSED", str(day["passed"])).replace("FAILED", str(day["failed"]))
                .replace("REFUSED", str(day["refused"])))
        if day["same_place"]:
            line += TODAY_SAME.replace("SAME", str(day["same_place"]))
        if day["unchecked"]:
            line += TODAY_UNCHECKED.replace("UNCHECKED", str(day["unchecked"]))
        if day["performing"]:
            line += TODAY_PERFORMING.replace("PERFORMING", str(day["performing"]))
        if day["cut_off"]:
            line += TODAY_CUT.replace("CUT", str(day["cut_off"]))
        lines.append(line)
        if day["ended"]:
            lines.append(ENDED.replace("ITEMS", "; ".join(
                f"{day['ended'][o]} {nwords.OUTCOME_WORDS[o]}" for o in vocab.EPISODE_OUTCOMES if o in day["ended"])))
    else:
        lines.append(TODAY_NOTHING)
    results = [RESULT.replace("KIND", kind).replace("LEVEL", LEVEL_WORDS[level])
               .replace("PASSED", number(c["passed"])).replace("FAILED", number(c["failed"]))
               .replace("OPS", plural(c["operations"], "operation"))
               for kind, levels in routes.items() for level, c in levels.items()]
    lines.append(RESULTS.replace("LINES", "; ".join(results)) if results else RESULTS_NONE)
    if any(held.values()):
        lines.append(SKILLS.replace("ACTIVE", str(held["active"])).replace("ELIGIBLE", str(held["eligible"]))
                     .replace("PROPOSED", str(held["proposed"])))
    else:
        lines.append(SKILLS_NONE)
    if policy is not None:
        lines.append(policy_line(policy, name))
    if found["found"] or practice is not None:
        if practice is not None:
            done = (EXPLORE_LAST.replace("WHEN", when(practice["at"]))
                    .replace("PRACTISED", plural(practice["practised"], "operation")))
        else:
            done = EXPLORE_OFF if loaded.config.night_operations == 0 else EXPLORE_NONE
        lines.append(EXPLORE.replace("FOUND", plural(found["found"], "thing")).replace("PRACTICE", done))
    lines.append(DEVICES.replace("COUNT", str(enrolled)) if enrolled else DEVICES_NONE)
    lines.append(PROBE)
    return out, lines


__all__ = ["LEVEL_WORDS", "SCOPE_WORDS", "TEMPLATES", "NO_GRANT", "UNREADABLE", "build", "listed", "number",
           "place_words", "plural", "when"]
