"""`nsf mcs`: what the Metaplastic Cognitive System has measured, in plain words first (docs/mcs/ARCHITECTURE.md 15,
Wave 1 commands).

    nsf mcs status                     what has been measured so far, the setting, what is missing
    nsf mcs predictions [--family F]   the settled predictions of each family with their scores and intervals
    nsf mcs competencies [--as-of T]   the competence registry (mcs/competence.py), as it stood at T
    nsf mcs inspect ID                 one MCS record (a stored prediction, or a record the ledger reads on demand)
    nsf mcs observe on|off             the owner's switch `mcs_observe` (ARCHITECTURE 15)

Wave 4 (M1's lifecycle, ARCHITECTURE 7.14, 12, 15):
    nsf mcs mode off|shadow|propose    the owner's setting `mcs_plasticity`; off and shadow reset every tuned setting
    nsf mcs plasticity [--epoch E]     per source: the plain sentence of 7.14 first, then counts, estimate, odds
    nsf mcs deficiencies | proposals | history
                                       the stored records, in plain words
    nsf mcs session --once             one pass: session.once (sweep, lifecycle step, sentinel), as the arms run it
    nsf mcs approve ID | reject ID --reason CODE | cancel ID
    nsf mcs rollback --epoch E (--camera ROOT | --partner NAME)
                                       a source's last change undone, named by its source (Correction 46 B8)
    nsf mcs pause | resume             the owner's hold on everything; resume lifts every hold and says which
    nsf mcs promote --ledger PATH --result DIGEST [--report PATH] | revert CAPABILITY --reason CODE

The read commands open the individual's file read-only (mode=ro, query_only: resources.shared.read_database, as
`nsf readiness` does): they never migrate or write it, never take the write lock and never move state_version, and
run no sweep first. `observe` and `mode` write one setting each, through store.set_config (its only calls in
neuroscifi.mcs, ARCHITECTURE 2); the other Wave 4 commands write through lifecycle and sentinel, and `pause` and
`resume` write the owner's holds. Every command prints plain words; --json prints one JSON object instead.

Exit status, the same for every command: 0 done; 2 refused (the individual cannot be read, the id or name is not
held, a decision its state does not allow, a damaged record, a busy, read-only or full file), with one line on stderr
(saying so when the command had done part of its work before it failed), or a usage error (argparse's usage and
error lines); 1 an internal error (a traceback: a fault of the program, never said as anything else).

One fact, one function (each command that speaks of it calls it, so no two commands disagree):
    _in_use(p)          whether a proposal's change is what the belief path uses now (lifecycle.waiting's fields)
    _fit(row)           how a source's readings compare with the standard setting (sparse, fits, leans, better)
    _rest(allowed)      the longest limit in force on a source's next change and how many readings it still needs
    status.STAGE        whether an open proposal is being checked, waits for the owner, or is approved
"""
from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import json
import math
import secrets
import shlex
import sqlite3
import sys
import time

from ..instance import beliefs, store
from ..instance.errors import Conflict, InstanceError, NotFound, ValidationError
from ..resources import shared
from . import (competence, contracts, diagnose, homeostasis, ledger, lifecycle, lineage, plasticity, promotion,
               registry, sentinel, session, status)

HEADS = {"reading.next": "Guessing the next reading (reading.next), checked by the reading that followed",
         "change.alarm": "Change alarms (change.alarm), settled by your answer",
         "epoch.match": "Earlier-setup questions (epoch.match), settled by your answer",
         "retest.still_holds": "Re-checks of web knowledge (retest.still_holds), settled by the system itself",
         "hypothesis": "Web hypotheses (hypothesis), settled by the system itself"}
SOURCE_WORDS = {"later_reading": "the readings that followed", "owner": "your answers"}
LATEST = 5


# ---- plain words ----------------------------------------------------------------------------------------------------

when = status.when


def _finite(value):
    """`value` with every number that is not finite as None (JSON has no NaN)."""
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def as_of(text) -> float:
    """argparse type: a time in seconds, or an ISO date or date and time (UTC when no zone is given; a date alone
    is the start of that day)."""
    import argparse
    try:
        value = float(text)
    except ValueError:
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"expected a date like 2026-11-30, a date and time like "
                                             f"2026-11-30T18:00, or seconds; got {text!r}") from None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        value = moment.timestamp()
    try:                                 # a time the calendar can show (years 1 to 9999), as every line prints it
        datetime.fromtimestamp(value, timezone.utc)
        time.gmtime(value)
    except (OverflowError, OSError, ValueError):
        raise argparse.ArgumentTypeError(f"expected a date between the years 1 and 9999, got {text!r}") from None
    return value


# The plain words beside a family's id and a measure's name on their first use in the "In numbers" block.
FAMILY_WORDS = {"reading.next": "guessing the next reading", "change.alarm": "change alarms you answered",
                "epoch.match": "earlier-setup questions you answered",
                "retest.still_holds": "re-checks of web knowledge", "hypothesis": "web hypotheses"}
MEASURE_WORDS = {"log_score": ("log score, nats per reading", "the average log of the chance it gave to what was "
                               "read next: closer to 0 is better, and a coin toss scores -0.69"),
                 "brier": ("Brier score", "the average squared gap between its stated chance and what happened: "
                           "lower is better, and 0 is perfect")}


def _status_lines(value) -> list[str]:
    lines = list(value["summary"])
    lines += ["", "In numbers:",
              "  Setting mcs_observe (whether change alarms, earlier-setup questions and your answers are recorded): "
              + ("on" if value["settings"][contracts.OBSERVE_SETTING] else "off")]
    explained = set()
    for family, entry in value["families"].items():
        words = f"  {family} ({FAMILY_WORDS[family]}): {entry['n']} outcome{'' if entry['n'] == 1 else 's'}"
        if "score" in entry:
            name, meaning = MEASURE_WORDS[entry["measure"]]
            words += f"; {name} {status.num(entry['score']['value'])} ({status.interval(entry['score'])})"
            if entry["measure"] not in explained:
                explained.add(entry["measure"])
                words += f": {meaning}"
        else:
            words += f" ({contracts.NOT_ENOUGH}; a figure needs {contracts.MIN_OUTCOMES})"
        lines.append(words)
    for family, by in value["waiting"].items():
        lines.append(f"  {family} not settled: " + ", ".join(f"{n} {s}" for s, n in by.items())
                     + " (open: waiting for your answer; void: closed without a yes or no; expired: ran out)")
    for family, item in value["settled_by_the_system_itself"].items():
        lines.append(f"  {family} ({FAMILY_WORDS[family]}, settled by the system itself, not counted): {item['n']}")
    lines += ["", "Still missing:"] + [f"  {m}" for m in value["missing"]]
    return lines


def _record(r) -> dict:
    return {"id": r.id, "settled_at": r.settled_at, "p": r.distribution.get("p"), "outcome": r.outcome.get("value"),
            "outcome_source": r.outcome_source, "kind": (r.strata or {}).get("kind")}


OUTCOME_WORDS = {"reading.next": ("the reading was 0", "the reading was 1"),
                 "change.alarm": ("you said nothing had changed", "you confirmed the change"),
                 "epoch.match": ("you said it was a new setup", "you said to continue there"),
                 "retest.still_holds": ("its own check found an error", "its own check confirmed it"),
                 "hypothesis": ("its own check found an error", "its own check confirmed it")}


def _own_sentence(n, scored) -> str:
    if n == 0:
        return "Nothing settled yet. These are never counted as competence."
    if n < contracts.MIN_OUTCOMES:
        return f"{n} settled by its own checks. Never counted as competence. {status.not_enough(n)}"
    return (f"{n} settled by its own checks. Never counted as competence. Brier score "
            f"{status.num(scored['brier']['value'])} ({status.interval(scored['brier'])}); lower is better.")


def _predictions_lines(value) -> list[str]:
    lines = ["Predictions NeuroSciFi made that have since been settled, with how well they scored. Only outcomes it "
             "did not produce itself count as competence."]
    for family, item in value["families"].items():
        lines += ["", HEADS[family] + ":"]
        n = item["n"]
        if item["own_pipeline"]:
            lines.append("  " + _own_sentence(n, item["score"]))
        elif n == 0:
            lines.append("  Nothing settled yet.")
        elif n < contracts.MIN_OUTCOMES:
            lines.append(f"  {n} settled. {status.not_enough(n)}")
        else:
            lines.append(f"  {n} settled. " + status.figure_sentence(family, item["figures"]))
        for b in (item.get("calibration") or {}).get("bins", []):
            lines.append(f"  Stated chance {b['lower']:.1f} to {b['upper']:.1f}: it happened {b['happened']} of "
                         f"{b['n']} times (share {status.num(b['observed']['value'])}, "
                         f"{status.interval(b['observed'])}).")
        if item.get("waiting"):
            lines.append("  Not settled: " + ", ".join(f"{k} {s}" for s, k in item["waiting"].items()) + ".")
        if item["latest"]:
            lines.append(f"  Latest (`nsf mcs inspect {shlex.quote(item['latest'][0]['id'])}` shows the first; any id "
                         "below can be given to it the same way):")
        for r in item["latest"]:
            lines.append(f"    {r['id']}: settled {when(r['settled_at'])}, stated chance {status.num(r['p'])}; "
                         f"{OUTCOME_WORDS[family][r['outcome'] == 1]}")
    return lines


def _competencies_lines(value) -> list[str]:
    stood = "" if value["as_of"] is None else f" as it stood at {when(value['as_of'])}"
    lines = [f"What NeuroSciFi has shown it can predict{stood}, measured only against outcomes it did not produce "
             "itself (your answers and the readings that followed). There is no overall score: each line stands "
             "alone."]
    for family in value["families"]:
        n = family["n"]
        lines += ["", f"{status.CAPABILITY_WORDS[family['capability']].capitalize()} ({family['family']}), from "
                      f"{SOURCE_WORDS[family['outcome_source']]}: {n} outcome{'' if n == 1 else 's'}."]
        strata = [s for s in value["strata"] if s["family"] == family["family"]]
        if family["family"] == "reading.next" and value.get("history_note"):
            lines.append("  " + value["history_note"])
        if not strata:
            lines.append("  Nothing settled yet.")
        for s in strata:
            head = (f"  {status.STRATUM_WORDS[s['stratum']].capitalize()}: {s['n']} outcome{'' if s['n'] == 1 else 's'}"
                    f", first {when(s['first_settled'])}, last {when(s['last_settled'])}. ")
            lines.append(head + (status.not_enough(s["n"]) if "score" not in s else
                                 status.figure_sentence(s["family"], s)))
    lines += ["", "Not measured here, because NeuroSciFi has no outside outcome for them:"]
    lines += [f"  {d['dimension'].replace('_', ' ').capitalize()}: {d['reason']}." for d in value["no_external_outcome"]]
    own = value["settled_by_the_system_itself"]
    lines += ["", "Settled by the system itself, never counted as competence: "
              + ", ".join(f"{family} {n}" for family, n in own.items()) + "."]
    return lines


def _with_cleanup(lines, state):
    """The lines with the clean-up sentence after the first, when readings wait for the clean-up."""
    sentence = status.cleanup_sentence(state)
    return lines if sentence is None else [lines[0], sentence, *lines[1:]]


# ---- the commands ---------------------------------------------------------------------------------------------------

UNREADABLE_STATUS = ("The readings of a setup cannot be read now, so what has been measured cannot be counted; nothing "
                     "was shown and nothing was changed. `nsf mcs plasticity` shows the setups that can be read, "
                     "with the command that undoes each of their tuned settings.")
# A change of setting refused because the belief path cannot read its setup's readings now (its own words are not the
# owner's).
UNREADABLE_SETUP = ("The readings of that source's setup cannot be read now, so its setting cannot be changed; nothing "
                    "was changed. `nsf mcs plasticity` says which setups can be read.")


def _status(db, args, now):
    try:
        value = status.section(db, store.resolve_db(args), now, "owner", proposals=lifecycle.waiting(db, now))
    except ValidationError:          # the belief path refused a setup's readings (its own words are not the owner's)
        raise _Said(UNREADABLE_STATUS) from None
    return value, _status_lines(value)


def _predictions(db, args, now):
    families = [args.family] if args.family else list(contracts.WAVE1_FAMILIES)
    held = status.waiting(db)
    out = {}
    for family in families:
        rows = list(ledger.settled(db, family))
        own = family in contracts.OWN_PIPELINE_FAMILIES
        item = {"n": len(rows), "own_pipeline": own, "score": ledger.score(rows),
                "outcome_source": contracts.OUTCOME_SOURCES[4] if own else competence.SOURCES[family],
                "latest": [_record(r) for r in sorted(rows, key=lambda r: (r.settled_at or 0.0, r.id))[-LATEST:][::-1]]}
        if not own:
            item["figures"] = competence.entry((competence.CAPABILITIES[family], family, None), rows)
            item["calibration"] = competence.calibration(db, family)
        if family in contracts.STORED_FAMILIES:
            item["waiting"] = held.get(family, {})
        out[family] = item
    value = {"families": out, "min_outcomes": contracts.MIN_OUTCOMES, "cleanup": status.cleanup(db, now)}
    return value, _with_cleanup(_predictions_lines(value), value["cleanup"])


def _competencies(db, args, now):
    value = competence.registry(db, as_of=args.as_of) | {"cleanup": status.cleanup(db, now)}
    return value, _with_cleanup(_competencies_lines(value), value["cleanup"])


def _stored(db, pid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mcs_predictions'").fetchone():
        return None
    cursor = db.execute("SELECT * FROM mcs_predictions WHERE id=?", (pid,))
    row = cursor.fetchone()
    if row is None:
        return None
    out = dict(zip([c[0] for c in cursor.description], row))
    for key in ("distribution", "outcome"):
        try:
            out[key] = json.loads(out[key]) if out[key] else None
        except json.JSONDecodeError:
            raise _Damaged(RECORD_WORDS["mcs_predictions"]) from None
    out["refs"] = [{"kind": k, "id": i} for k, i in db.execute(
        "SELECT ref_kind, ref_id FROM mcs_refs WHERE owner_id=? ORDER BY ref_kind, ref_id", (pid,))]
    return out


def _stored_lines(r) -> list[str]:
    p = (r["distribution"] or {}).get("p")
    value = (r["outcome"] or {}).get("value")
    if r["family"] == "change.alarm":
        head = f"A change alarm raised {when(r['issued_at'])}: it put the chance of a change at {status.num(p)}."
        yes, no = "You confirmed the change", "You said nothing had changed"
    else:
        head = (f"An earlier-setup question asked {when(r['issued_at'])}: it put the chance that this is the earlier "
                f"setup at {status.num(p)}.")
        yes, no = "You said to continue there", "You said it was a new setup"
    tail = {"open": "It is waiting for your answer.",
            "void": f"The question closed {when(r['settled_at'])} without a yes or no, so it is not scored.",
            "expired": "Nobody answered it in time, so it is not scored.",
            "settled": f"{yes if value == 1 else no}, {when(r['settled_at'])}."}[r["status"]]
    return [f"{head} {tail}", INSPECT_JSON]


# What `inspect` says instead of the stored fields (digests and raw numbers are for --json, not for reading).
INSPECT_JSON = "The same command with --json added prints every stored field of this record."


def _read_record(db, pid):
    """A record the ledger reads on demand: `reading.next:<digest>:<seq>` or `web_predictions:<id>`."""
    if pid.startswith("reading.next:"):
        parts = pid.split(":")
        if len(parts) != 3:
            return None
        found = [r for r in ledger.settled(db, "reading.next", scope=parts[1]) if r.id == pid]
    elif pid.startswith("web_predictions:"):
        found = [r for family in contracts.OWN_PIPELINE_FAMILIES for r in ledger.settled(db, family) if r.id == pid]
    else:
        return None
    return found[0] if found else None


def _inspect(db, args, now):
    pid = args.id.strip()
    stored = _stored(db, pid) if pid.startswith(contracts.PREDICTION_ID_PREFIX) else None
    if stored is not None:
        return {"record": "stored_prediction"} | stored, _stored_lines(stored)
    r = _read_record(db, pid)
    if r is None:
        raise NotFound(f"There is no MCS record with the id {pid!r} in this individual. `nsf mcs predictions` lists "
                       "the ids of the latest settled predictions.")
    value = {"record": "read_on_demand", "id": r.id, "family": r.family, "scope_digest": r.scope_digest,
             "issued_at": r.issued_at, "distribution": r.distribution, "mechanism": r.mechanism,
             "mechanism_version": r.mechanism_version, "settlement_rule": r.settlement_rule, "outcome": r.outcome,
             "outcome_source": r.outcome_source, "settled_at": r.settled_at, "strata": r.strata}
    p, outcome = r.distribution.get("p"), r.outcome.get("value")
    if r.family == "reading.next":
        kind = {"camera": "camera", "word": "word partner"}.get(r.strata.get("kind"), "source")
        head = (f"A guess about the next reading of a {kind}: before the reading of {when(r.settled_at)} it put the "
                f"chance of a 1 at {status.num(p)}; the reading was {outcome}. Nothing of it is stored: it is "
                "recomputed from the readings.")
    else:
        head = (f"A web prediction settled by the system itself {when(r.settled_at)} (never counted as competence): "
                f"it put the chance at {status.num(p)}; the outcome was {'confirmed' if outcome == 1 else 'an error'}.")
    return value, [head, INSPECT_JSON]


def _print(args, value, lines):
    if args.json:
        print(json.dumps(_finite(value), indent=2, sort_keys=True, allow_nan=False))
    else:
        print("\n".join(lines))
    return 0


def _fail(message):
    print(f"nsf: {message}", file=sys.stderr)
    return 2


def _not_an_individual(path):
    return (f"{path} is not a NeuroSciFi individual's file (it holds no individual); `nsf init --db PATH` creates "
            "one in a new file.")


DAMAGED = ("This individual's file holds a damaged record ({record}) that cannot be read; nothing was shown and nothing "
           "was changed.")
# The stored records whose JSON a command parses, by where they are kept, as the owner is told which one is damaged.
RECORD_WORDS = {"birth": "the birth record", "config": "the settings", "mcs_predictions": "a stored prediction",
                "mcs_proposals": "a suggested change", "mcs_deficiencies": "a note that another setting may fit "
                "better", "mcs_profiles": "a change of setting", "mcs_holds": "a pause"}
# The JSON columns of the MCS tables with the shape each must have (a JSON type), checked before a command reads them
# and searched for the damaged one when a parse fails below a command: a value that is not valid JSON, or valid JSON of
# another shape, is a damaged record of that kind.
JSON_COLUMNS = {"mcs_predictions": {"distribution": "object", "outcome": "object"},
                "mcs_proposals": {"basis": "object", "history": "array"},
                "mcs_deficiencies": {"measure": "object"}, "mcs_profiles": {"basis": "object"}}
W4_TABLES = ("mcs_proposals", "mcs_deficiencies", "mcs_profiles", "mcs_holds")
CHECKED = tuple(JSON_COLUMNS) + ("mcs_holds",)
# What each stored key may hold (contracts.JSON_KINDS: a kind of number, or words), with the keys migration 26 adds to
# a proposal's basis (the critic's ruling Q1: a decided outcome waiting to be written, `due`, and its F, `due_f`) known
# here by name until contracts holds them. A key holding words is checked to hold text only: a word a later version
# adds is said neutrally by the commands, never called damaged.
_KINDS = {"due": (contracts.SUPPORTED, contracts.UNSUPPORTED), "due_f": "score"} | contracts.JSON_KINDS
_TOP = len(registry.PARAMETERS[registry.READING_ERROR].grid) - 1     # the highest grid index


def _kind_bad(kind, value="t.atom", type_="t.type") -> str:
    """SQL: the JSON value (`value`, of JSON type `type_`) is not what `kind` allows (contracts.JSON_BOUNDS; an index
    within the grid; text for words)."""
    if not isinstance(kind, str):
        return f"({type_} IS NOT 'text')"
    low, high = (0, _TOP) if kind == "index" else contracts.JSON_BOUNDS[kind]
    types = "('integer')" if kind in ("count", "index", "bit") else "('integer', 'real')"
    return f"({type_} IS NULL OR {type_} NOT IN {types} OR {value} NOT BETWEEN {low} AND {high})"


def _object_bad(value, required, optional=()) -> str:
    """SQL: the JSON object `value` lacks a key of `required`, or holds a key of `required` or `optional` that is not
    of its kind (_KINDS). Keys not named are not read by any command and are left alone."""
    wrong = " OR ".join(f"(t.key = '{k}' AND {_kind_bad(_KINDS[k])})" for k in required + optional)
    missing = "".join(f" OR json_type({value}, '$.{k}') IS NULL" for k in required)
    return f"(EXISTS (SELECT 1 FROM json_each({value}) t WHERE {wrong}){missing})"


# Below the top level: the keys the commands and the passes they run read from each JSON column, each of its kind (the
# reviewer's round-5 M5: a count that is null, a history entry with no state or a time in words, a candidate outside the
# grid, a chance of 2), so that no command fails or prints a false figure on them, and none writes before finding them.
_NESTED = {
    ("mcs_proposals", "basis"): (f"CASE WHEN state = 'ended' THEN {_object_bad('basis', contracts.ENDED_BASIS_KEYS)} "
                                 f"ELSE {_object_bad('basis', contracts.PROPOSAL_BASIS_KEYS, contracts.PROPOSAL_BASIS_OPTIONAL_KEYS + ('due', 'due_f'))} END"),
    ("mcs_proposals", "history"): ("EXISTS (SELECT 1 FROM json_each(history) e WHERE e.type != 'object' OR "
                                   + _object_bad("e.value", contracts.PROPOSAL_HISTORY_REQUIRED, tuple(
                                       k for k in contracts.PROPOSAL_HISTORY_KEYS
                                       if k not in contracts.PROPOSAL_HISTORY_REQUIRED)) + ")"),
    ("mcs_deficiencies", "measure"): _object_bad("measure", contracts.DEFICIENCY_MEASURE_KEYS),
    ("mcs_profiles", "basis"): _object_bad("basis", contracts.PROFILE_BASIS_KEYS),
    ("mcs_predictions", "distribution"): _object_bad("distribution", (), ("p", "llr")),
    ("mcs_predictions", "outcome"): _object_bad("outcome", (), ("value",))}


def _column_bad(column, kind, null=False) -> str:
    return (f"({column} IS NOT NULL AND " if null else "(") + _kind_bad(kind, column, f"typeof({column})") + ")"


# The plain columns the commands compute with, each of its kind (a grid index, a time): a damaged file can hold text
# or a number off the grid there as well.
_ROW_BAD = {"mcs_proposals": " OR ".join((_column_bad("from_index", "index"), _column_bad("to_index", "index"),
                                          _column_bad("created_at", "time"), _column_bad("updated_at", "time"))),
            "mcs_profiles": " OR ".join((_column_bad("value_index", "index"), _column_bad("revision", "count"),
                                         _column_bad("applied_at", "time"))),
            "mcs_deficiencies": " OR ".join((_column_bad("opened_at", "time", null=True),
                                             _column_bad("closed_at", "time", null=True))),
            "mcs_holds": " OR ".join((_column_bad("at", "time"), _column_bad("cleared_at", "time", null=True)))}


def _misshapen(db, table) -> bool:
    """Whether a row of `table` holds a JSON column that is not valid JSON or not of its shape (JSON_COLUMNS, _NESTED),
    or a plain column the commands compute with that is not of its kind (_ROW_BAD)."""
    if not shared.table(db, table):
        return False
    tests = [f"({c} IS NOT NULL AND (NOT json_valid({c}) OR CASE WHEN json_valid({c}) THEN json_type({c}) "
             f"IS NOT '{kind}' OR {_NESTED[(table, c)]} END))" for c, kind in JSON_COLUMNS.get(table, {}).items()]
    tests += [_ROW_BAD[table]] if table in _ROW_BAD else []
    return db.execute(f"SELECT 1 FROM {table} WHERE {' OR '.join(tests)} LIMIT 1").fetchone() is not None


def _shapes_read(db, tables=CHECKED):
    """The stored records of `tables` a command reads, checked first: _Damaged naming the first kind that is damaged
    (a record of the wrong shape would otherwise fail deep in a command, or after part of it was written)."""
    for table in tables:
        if _misshapen(db, table):
            raise _Damaged(RECORD_WORDS[table])


def _is_individual(db) -> bool:
    return bool(shared.table(db, "meta")) and db.execute("SELECT 1 FROM meta WHERE key='birth'").fetchone() is not None


class _Damaged(Exception):
    """A stored record that cannot be parsed; its argument is the record's kind in words (RECORD_WORDS)."""


def _records_read(db):
    """Parse, first and once, the stored records every command here depends on: the birth record and the settings
    (store.birth, store.config). Only a failure of that parse is called damaged data; nothing else is."""
    for key, read in (("birth", store.birth), ("config", store.config)):
        try:
            value = read(db)
        except (ValueError, TypeError, AttributeError):     # invalid JSON, or JSON of the wrong shape
            raise _Damaged(RECORD_WORDS[key]) from None
        if key == "birth" and not (isinstance(value, dict) and isinstance(value.get("instance_id"), str)):
            raise _Damaged(RECORD_WORDS[key])


def _damaged_kind(path) -> str:
    """Which stored record failed to parse (a JSON error raised below a command): the first table of CHECKED holding
    a value that is not of its shape, read again on a fresh read-only connection; "a stored record" when none is found
    there."""
    try:
        with shared.read_database(path) as db:
            for table in CHECKED:
                if _misshapen(db, table):
                    return RECORD_WORDS[table]
    except sqlite3.OperationalError as error:    # a damaged file: no kind can be named
        if getattr(error, "sqlite_errorname", None) == "SQLITE_ERROR":
            raise                                 # a fault of this probe (a column it names is not there)
    return "a stored record"


# What the sqlite error codes an owner can meet say, by their primary code name (sqlite3.Error.sqlite_errorname, its
# part before the first underscore after SQLITE_): a fixed sentence, never the database's own text. Any other
# database error is a fault of the program and surfaces as one (a traceback), as do a constraint refused (an
# IntegrityError) and a write refused as read-only on a command that writes nothing.
REFUSED_HEAD = "The individual's file refused a change this command tried to write, so that change was not made"
REFUSED_WRITE = (REFUSED_HEAD + ". `nsf mcs status` shows where things stand; if it happens again, please report it with "
                 "the command you ran.")
# Said instead of "nothing was changed" when the command had already committed part of its work (an approval
# recorded before its apply failed, a setting written before its resets failed): what failed, then this.
PART_DONE = ("Part of this command was done before that: `nsf mcs status` and `nsf mcs history` show what changed. Run "
             "the command again once the problem is fixed.")


def _part_done(said) -> str:
    """A failure's sentence for a command that committed part of its work: its kind, without "nothing was changed"."""
    head = REFUSED_HEAD if said == REFUSED_WRITE else said.split("; nothing", 1)[0].rstrip(".")
    return f"{head}. {PART_DONE}"


class _Said(Exception):
    """A refusal whose sentence already says everything, what was done included: printed as it is."""


class _Commits:
    """Whether this command's connection has committed a change so far, from sqlite's own trace of the statements it
    runs (Connection.set_trace_callback; the commands write only through BEGIN ... COMMIT, store.write): a transaction
    that changed rows counts once a statement other than ROLLBACK ran after its COMMIT (a COMMIT that fails is rolled
    back), or when the command failed right after it: with anything but a database error, or with one while the file
    shows a commit since the command began (PRAGMA data_version on a second, read-only connection: a COMMIT that
    itself failed leaves it as it was)."""

    def __init__(self, db, path):
        self.db, self.kept, self.begun, self.committing = db, False, None, False
        self.watch = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.version = self.watch.execute("PRAGMA data_version").fetchone()[0]
        db.set_trace_callback(self.saw)

    def saw(self, sql):
        changes = self.db.total_changes
        word = (sql.split(None, 1) or [""])[0].upper()
        if self.committing and word != "ROLLBACK":
            self.kept = True
        self.committing = False
        if word == "BEGIN":
            self.begun = changes
        elif word in ("COMMIT", "END"):
            self.committing = self.begun is not None and changes > self.begun
            self.begun = None
        elif word == "ROLLBACK":
            self.begun = None

    def done(self, error) -> bool:
        if self.kept or not self.committing:
            return self.kept
        if not isinstance(error, sqlite3.Error):
            return True
        try:
            return self.watch.execute("PRAGMA data_version").fetchone()[0] != self.version
        except sqlite3.Error:
            return False

    def close(self):
        self.db.set_trace_callback(None)
        self.watch.close()
BUSY = "The individual's file is busy (another `nsf` command is using it); nothing was changed. Try again in a moment."
DATABASE_WORDS = {
    "BUSY": BUSY, "LOCKED": BUSY,
    "CORRUPT": "This individual's file is damaged and cannot be read as a database; nothing was shown and nothing was "
               "changed.",
    "NOTADB": "This individual's file is damaged and cannot be read as a database; nothing was shown and nothing was "
              "changed.",
    "READONLY": "This individual's file cannot be written (it is read-only); nothing was changed.",
    "FULL": "The disk holding this individual's file is full; nothing was changed.",
    "IOERR": "The disk holding this individual's file failed to read or write it; nothing was changed.",
    "CANTOPEN": "This individual's file cannot be opened; nothing was shown and nothing was changed.",
    "PERM": "This individual's file may not be opened by this user; nothing was shown and nothing was changed."}


def _database_words(error, writes) -> str | None:
    """The sentence for a database error, from its sqlite error code name; None for a fault of the program."""
    name = getattr(error, "sqlite_errorname", None)
    if not isinstance(name, str) or not name.startswith("SQLITE_"):
        return None
    primary = name[len("SQLITE_"):].split("_", 1)[0]
    if primary == "CONSTRAINT":
        return REFUSED_WRITE if writes else None
    if primary == "READONLY" and not writes:
        return None
    return DATABASE_WORDS.get(primary)


def _errors(path, run, writes=False, progress=None):
    """run() with the failures the other `nsf` commands report as one line (instance.cli.run: exit status 2) reported
    the same way, and damaged stored data in plain words naming the kind of record. `writes`: whether the command
    writes; on one that does not, a refused write is a fault of the program. `progress`: {"done": bool}, set by the
    command when it fails after committing part of its work; the sentence then says so (PART_DONE) instead of
    "nothing was changed". Any other exception is an internal error and surfaces as one, as in every other `nsf`
    command (a traceback): it is never called damaged data."""
    def fail(said):
        return _fail(_part_done(said) if progress and progress["done"] else said)
    try:
        return run()
    except _Said as error:
        return _fail(str(error))
    except _Damaged as error:
        return fail(DAMAGED.format(record=error))
    except InstanceError as error:
        said = str(error)
        return _fail(f"{said.rstrip('.')}. {PART_DONE}" if progress and progress["done"] else said)
    except json.JSONDecodeError:
        return fail(DAMAGED.format(record=_damaged_kind(path)))
    except sqlite3.DatabaseError as error:          # IntegrityError and OperationalError among them
        said = _database_words(error, writes)
        if said is None:
            raise
        return fail(said)


def _opening(path, how):
    """how() (the open of the individual's file) with what the operating system refuses at the open said plainly; the
    same errors anywhere later in a command are faults of the program and surface as one."""
    try:
        return how()
    except FileNotFoundError:
        raise _Said(f"No instance at {path}; create one with `nsf init --db {path}`") from None
    except IsADirectoryError:
        raise _Said(f"{path} is a folder, not an individual's file; nothing was shown and nothing was changed.") from None
    except PermissionError:
        raise _Said(DATABASE_WORDS["PERM"]) from None
    except shared.NotAFile as error:
        raise _Said(str(error)) from None


def _looked_at(path, tables=()):
    """The individual's file looked at read-only first, as every command does: a file that is not an individual is
    refused (and never opened to write); the birth record, the settings and the records of `tables` are checked."""
    with contextlib.ExitStack() as stack:
        db = _opening(path, lambda: stack.enter_context(shared.read_database(path)))
        if not _is_individual(db):
            raise _Said(_not_an_individual(path))
        _records_read(db)
        _shapes_read(db, tables)


def _reading(handler, tables=()):
    """handler(db, args, now) -> (value, lines) on a read-only connection to an existing individual; `tables`: the
    MCS tables whose JSON records it reads (checked first, _shapes_read)."""
    def run(args):
        path = store.resolve_db(args)

        def read():
            with contextlib.ExitStack() as stack:
                db = _opening(path, lambda: stack.enter_context(shared.read_database(path)))
                if not _is_individual(db):
                    return _fail(_not_an_individual(path))
                _records_read(db)
                _shapes_read(db, tables)
                value, lines = handler(db, args, time.time())
            return _print(args, value, lines)
        return _errors(path, read)
    return run


def _observe(args):
    path = store.resolve_db(args)
    return _errors(path, lambda: _set_observe(args, path), writes=True)


def _set_observe(args, path):
    on = args.state == "on"
    _looked_at(path)
    db = _opening(path, lambda: store.open_existing(path, graph_migration=False))
    try:
        value = store.set_config(db, {contracts.OBSERVE_SETTING: on}, time.time())
    finally:
        db.close()
    changed = contracts.OBSERVE_SETTING in value["changed"]
    if on:
        lines = ["MCS observation is now on." if changed else "MCS observation was already on; nothing changed.",
                 "NeuroSciFi records its change alarms and earlier-setup questions and your answers to them, to "
                 "measure how often it is right. Nothing it decides or asks changes because of it. "
                 f"`{status.OBSERVE_OFF}` turns it off."]
    else:
        lines = ["MCS observation is now off." if changed else "MCS observation was already off; nothing changed.",
                 "No new MCS record is written; what was recorded stays until it ages out or is forgotten. "
                 f"`{status.OBSERVE_ON}` turns it on again."]
    return _print(args, {"mcs_observe": on, "changed": value["changed"]}, lines)


# ---- Wave 4: M1's lifecycle (ARCHITECTURE 7.14, 12, 15) ----------------------------------------------------------------

# The product's registered variant of M1 (registry.DEFAULT_VARIANT, Correction 36): the one every command runs.
VARIANT = registry.DEFAULT_VARIANT
GRID = registry.PARAMETERS[registry.READING_ERROR].grid
DEFAULT = registry.PARAMETERS[registry.READING_ERROR].default
# 7.14's first sentence: "a change is rarely suggested before about 20" readings. A rough guide in words only, proposed
# and to be measured and confirmed by the owner (PREREGISTRATION, Correction 45); not a registered constant, and
# nothing enforces it: a source with fewer readings whose odds open a shortcoming is said to lean towards another
# setting and is checked like any other (_fit, _untuned).
SPARSE_READINGS = 20
NOTHING_YET = ("There are no readings from cameras or word partners yet, so there is nothing to tune. NeuroSciFi uses "
               "its standard settings.")
ALL_SPARSE = ("No source has enough readings yet to tune. NeuroSciFi is using its standard settings everywhere.")
CHECKING = ("NeuroSciFi is checking whether a different setting would fit this one better. It keeps the standard "
            "setting until this one's own readings say so.")
# The sentence of a source with an open proposal, by status.STAGE (the same stage `status` and `proposals` say).
STAGE_SENTENCE = {"checking": CHECKING,
                  "waiting": "A change for this one waits for your decision (`nsf mcs proposals`). It keeps its "
                             "current setting until you approve it.",
                  "approved": "You approved a change for this one; it is not in use yet (`nsf mcs proposals`).",
                  "expiring": "A change suggested for this one is past 30 days without your decision or without being "
                              "put into use, so it can no longer be approved or applied; it ends as expired at the next "
                              "`nsf mcs session --once` (after `nsf mcs resume`, if changes are paused).",
                  "full": "A change for this one was shown to you, but its record has no room left for an approval "
                          "(`nsf mcs proposals` says how to withdraw it). It keeps its current setting.",
                  "lapsed": "A change suggested for this one was made before expired readings stopped being kept, so "
                            "it can no longer be approved; it ends at the next `nsf mcs session --once`, and a new one "
                            "is checked on new readings if they still favour it."}
# A forward test's outcome decided and waiting to be recorded (a proposal basis's `due`, migration 26), keyed by the
# stored word; a word not known here is not said.
DUE_WORDS = {"supported": "its new readings support the change, so it will be shown to you for your decision",
             "unsupported": "its new readings do not support the change, so it will not be shown to you"}
FITS = "The standard setting fits this one so far."
LEANS = ("Its readings lean a little towards another setting, not clearly enough to suggest a change (that needs odds "
         "of about 4 to 1). NeuroSciFi keeps the standard setting.")
ENDED_NOTE = ("A proposal that was waiting for your decision ends when a reading of its setup leaves this individual, "
              "or when the individual stops keeping its expired readings: it is then checked again on new readings, "
              "and shown again only if they support it.")
ENVELOPE = registry.ENVELOPE
# Why homeostasis.change_allowed refuses a change now (homeostasis.REFUSALS), as the end of a sentence; the dwell and
# the cooldown are said by _rest, with the readings the longest of them still needs.
REFUSAL_WORDS = {
    "held": "changes are paused (`nsf mcs resume` lifts the pause)",
    "budget": f"it already had {ENVELOPE.revisions} changes suggested within its last {ENVELOPE.revision_window} "
              "readings, the most allowed",
    "reversals": f"its suggested changes went back and forth more often than allowed within "
                 f"{ENVELOPE.reversal_window} of its readings"}
LATER = "the next `nsf mcs session --once`"


def _percent(index) -> str:
    return f"{GRID[index] * 100:g} %" + (" (the standard)" if index == DEFAULT else "")


def _rest(allowed) -> tuple[str, int] | None:
    """The longest of the dwell (ENVELOPE.dwell readings after any change of the source's setting) and the cooldown
    (ENVELOPE.cooldown after a rollback) still running, from homeostasis.change_allowed's own figures: (which, the
    readings it still needs); None when neither runs. The one figure every command gives for how long a source waits."""
    left = []
    if allowed.get("since_revision") is not None and allowed["since_revision"] < ENVELOPE.dwell:
        left.append(("dwell", ENVELOPE.dwell - allowed["since_revision"]))
    if allowed.get("since_rollback") is not None and allowed["since_rollback"] < ENVELOPE.cooldown:
        left.append(("cooldown", ENVELOPE.cooldown - allowed["since_rollback"]))
    return max(left, key=lambda x: x[1]) if left else None


def _rest_words(rest) -> str:
    which, n = rest
    why = "a change of its setting was rolled back recently" if which == "cooldown" else "its setting changed recently"
    return f"{why}, and nothing new is suggested for it until it has had {_n(n, 'more reading')}"


def _limit_words(allowed) -> str:
    """Why homeostasis.change_allowed refuses, as the end of a sentence (a wait said with its longest figure)."""
    rest = _rest(allowed)
    if allowed["reason"] in ("dwell", "cooldown") and rest is not None:
        return _rest_words(rest)
    return REFUSAL_WORDS.get(allowed["reason"], "a limit on how often settings change does not allow it now")


def _sparse(n) -> str:
    return ("Not enough readings yet to tune this one: NeuroSciFi uses its standard setting until it has seen more. "
            f"({_n(n, 'reading')} so far; as a rough guide, a change is rarely suggested before about "
            f"{SPARSE_READINGS}, and often needs a few hundred.)")


def _fit(row) -> str:
    """How a source's readings compare with the setting in force: "better" when its odds open a shortcoming
    (plasticity.opens, the sweep's own test, whatever the number of readings); else "sparse" under SPARSE_READINGS;
    else "fits" (odds not above even) or "leans". The one reading of this fact every command uses."""
    post = row.posterior
    if plasticity.opens(post):
        return "better"
    if row.a + row.b < SPARSE_READINGS:
        return "sparse"
    return "fits" if post.log_odds <= 0 else "leans"


_names = status.source_names


def _sources(db) -> dict:
    """{scope digest: (epoch, channel, root)} of every camera root and word partner held."""
    return {lineage.digest(db, epoch, channel, root): (epoch, channel, root)
            for (epoch,) in db.execute("SELECT name FROM epochs") for channel, root in db.execute(
                "SELECT channel, root FROM evidence WHERE epoch=?1 AND channel IN ('camera','word') UNION SELECT "
                "channel, root FROM evidence_consolidated WHERE epoch=?1 AND channel IN ('camera','word')", (epoch,))}


DECISION_WORDS = {"act": "act on what it believes", "observe": "keep watching", "ask": "ask you a question",
                  "test_reference": "ask you to check a reference", "defer": "wait"}


def _cap(text) -> str:
    """The first letter upper case, every other letter as it is (a name is shown as stored)."""
    return text[:1].upper() + text[1:]


def _rollback_command(where) -> str:
    """The rollback command for a source (epoch, channel, root), with its names exactly as stored and quoted for the
    shell, as it works when typed; for a source no longer held, `nsf mcs history` (it can no longer be named)."""
    if where is None:
        return "`nsf mcs history`"
    epoch, channel, root = where
    flag = "camera" if channel == "camera" else "partner"
    # NAME=VALUE form for a name that starts with a dash, which the parser would otherwise take for an option
    return (f"`nsf mcs rollback --epoch{'=' if epoch.startswith('-') else ' '}{shlex.quote(epoch)} "
            f"--{flag}{'=' if root.startswith('-') else ' '}{shlex.quote(root)}`")


def _preview(db, p, now, sources) -> dict | None:
    """beliefs.preview of a proposal's change (7.11; Correction 46): computed when shown, never stored, deciding
    nothing; `current` is exactly what plasticity.profiles gives the belief path now. None for a source no longer
    held, or for a return to the standard value of a source that has no profile in force (nothing would change)."""
    where = sources.get(p["scope"])
    if where is None:
        return None
    epoch, channel, root = where
    current = plasticity.profiles(db, epoch)
    key = (channel, root)
    if p["to"] == DEFAULT:
        if key not in (current or {}):
            return None
        change = {key: None}
    else:
        change = {key: plasticity.Profile(*plasticity.terms(p["to"]), p["to"], None)}
    try:
        return beliefs.preview(db, epoch, now, current=current, change=change)
    except ValidationError:            # the belief path cannot read the setup now: no preview (round-5 M6)
        return None


def _preview_lines(view, done=False) -> list[str]:
    """The preview in words: as what would happen (`done` False), or, once the change is in use, as what happened."""
    if view is None:
        return []
    before, after = view["before"], view["after"]
    flips = sum(1 for k in set(before["factors"]) | set(after["factors"])
                if before["factors"].get(k, {}).get("settled") != after["factors"].get(k, {}).get("settled"))
    beliefs_ = f"{'none' if flips == 0 else flips} of its setup's beliefs"
    nxt, now_ = (DECISION_WORDS.get(v["decision"]["decision"], str(v["decision"]["decision"]).replace("_", " "))
                 for v in (after, before))
    moved = bool(before["alarm"]["suspected"]) != bool(after["alarm"]["suspected"])
    if done:
        alarm = (" A change alarm in its setup " + ("started." if after["alarm"]["suspected"] else "stopped.")) \
            if moved else ""
        step = f"is still to {nxt}" if nxt == now_ else f"is now to {nxt} (before: {now_})"
        return [f"  With it, {beliefs_} changed whether they are shown as settled, and NeuroSciFi's next step "
                f"{step}.{alarm}"]
    alarm = (" A change alarm in its setup would " + ("start." if after["alarm"]["suspected"] else "stop.")) \
        if moved else ""
    step = f"would still be to {nxt}" if nxt == now_ else f"would be to {nxt} (now: {now_})"
    return [f"  If applied, {beliefs_} would change whether they are shown as settled, and NeuroSciFi's next step "
            f"{step}.{alarm} This is worked out for you now; it decides nothing."]


def _odds(log_odds) -> str:
    if log_odds > math.log(1000):
        return "more than 1000 to 1"
    return f"{math.exp(log_odds):.1f} to 1" if log_odds >= 0 else f"1 to {math.exp(-log_odds):.1f}"


def _not_suggested(db, digest, row, view, table, now) -> str:
    """Why no change is suggested for a scope whose odds open a deficiency (7.5), the first reason found, as the end
    of a sentence."""
    if view["mode"] != "propose":
        return (f"the setting mcs_plasticity is {view['mode']}, so nothing is suggested (`nsf mcs mode propose` lets "
                "it suggest changes for your approval)")
    if not view["promoted"]:
        if view["reverted"]:
            return "you stopped the tuning on this individual"
        return ("the tuning has not been approved for use on this individual yet (`nsf mcs promote --help` says "
                "how)")
    if not view["adapts"]:
        return f"expired readings are not kept on this individual ({view['why']})"
    if row.suspected:
        return "a change is suspected in it, and nothing is suggested until that is settled"
    if row.open_question:
        return "a question of yours in its setup is open, and nothing is suggested until you answer it"
    if lineage.present_w4(db):
        allowed = homeostasis.change_allowed(db, digest, now, row=row)
        if not allowed["allowed"]:
            return _limit_words(allowed)
    if plasticity.candidate(db, digest, variant_name=VARIANT, table=table) is None:
        return ("the settings its readings point to were turned down for this source (rejected, not supported by its "
                "readings, or rolled back) until its readings start a new stretch")
    if lineage.present_w4(db) and not homeostasis.attention(db, now)["allowed"]:
        return "as many suggestions are already waiting for you, or were shown to you recently, as are shown at a time"
    return f"it is noted at {LATER} and then checked on this one's own new readings"


def _untuned(db, digest, row, view, table, now) -> str:
    """The sentence of 7.14 for a scope with no check running and no tuned setting in use, chosen by _fit from the
    same figures as its odds line: too few readings; the standard fits; a lean too weak to act on; or another setting
    fits better (however few its readings) and why no change is suggested yet."""
    fit, n = _fit(row), row.a + row.b
    if fit == "sparse":
        return _sparse(n)
    if fit == "fits":
        return FITS
    if fit == "leans":
        return LEANS
    few = (f" Its readings are still few ({_n(n, 'reading')}), but the odds, not their number, decide whether a change "
           "is checked." if n < SPARSE_READINGS else "")
    return ("Another setting fits this one better on its readings so far, but no change is suggested yet: "
            f"{_not_suggested(db, digest, row, view, table, now)}.{few}")


def _mode_sentence(mode) -> str:
    return {"off": status.MEASURES_ONLY, "shadow": status.SHADOW_SENTENCE}.get(mode, status.PROPOSE_SENTENCE)


def _plasticity(db, args, now):
    table = plasticity.table(db, variant_name=VARIANT)
    names = _names(db)
    rows = lifecycle.waiting(db, now)
    view = status.plasticity_view(db, now, rows)
    wanted = lineage.digest(db, args.epoch) if args.epoch else None
    if args.epoch:
        epoch = _one(args.epoch, {e for (e,) in db.execute("SELECT name FROM epochs")})
        if db.execute("SELECT 1 FROM epochs WHERE name=?", (epoch,)).fetchone() is None:
            raise NotFound(f"There is no setup called {_quoted(args.epoch)} in this individual; `nsf mcs plasticity` "
                           "lists every setup and source.")
        wanted = lineage.digest(db, epoch)
    # an open proposal's stage (status.stage); where open proposals cannot go on (status.open_fate: the one decider),
    # what the next pass does to it instead
    stage = {p["scope"]: status.stage(p) for p in rows if status.STAGE.get(p["state"]) in STAGE_SENTENCE}
    fate = status.open_fate(view)
    active = plasticity.active(db, contracts.PLASTICITY_CAPABILITY)
    sources = _sources(db)
    paused = {h["scope"] for h in view["holds"] if h["target"] == "scope"}
    paused_all = any(h["target"] != "scope" for h in view["holds"])
    scopes = []
    for digest, row in table["scopes"].items():
        if wanted is not None and row.epoch != wanted:
            continue
        stored = homeostasis.in_force(db, digest) if lineage.present_w4(db) else DEFAULT
        c = stored if active else DEFAULT          # what plasticity.profiles gives the belief path (7.8)
        n = row.a + row.b
        if c != DEFAULT:
            sentence = (f"NeuroSciFi uses a tuned setting for this one: it takes {_percent(c)} of its readings to be "
                        f"wrong instead of the standard {GRID[DEFAULT] * 100:g} %. {_rollback_command(sources.get(digest))}"
                        " undoes it.")
        elif stored != DEFAULT:
            sentence = (f"NeuroSciFi uses the standard setting for this one again: tuning is not in use on this "
                        f"individual, so its tuned setting ({_percent(stored)}) is no longer used. The record of it is "
                        f"reset at {LATER}.")
        elif digest in stage and fate:
            sentence = f"A change suggested for this one is {fate.split('; ', 1)[0]}."
        elif digest in stage:
            sentence = STAGE_SENTENCE[stage[digest]]
        else:
            sentence = _untuned(db, digest, row, view, table, now)
        post = row.posterior
        scopes.append({"scope": digest, "name": names.get(digest, "a source"), "sentence": sentence, "readings": n,
                       "ones": row.a, "zeros": row.b, "estimate": post.mean, "in_force": c,
                       "in_force_value": GRID[c], "log_odds_against": post.log_odds,
                       "suspected": row.suspected, "open_question": row.open_question,
                       "stage": stage.get(digest), "fit": _fit(row), "paused": digest in paused and not paused_all,
                       # the pool has full weight in its prior (7.4): its estimate is made from all the pooled
                       # readings together, so sources in that case show one and the same figure
                       "shared": post.prior.scopes > 0 and post.prior.weight >= 1.0,
                       "own_estimate": plasticity.estimate(row.a, row.b, in_force=post.prior.in_force,
                                                           variant_name=VARIANT).mean})
    # the setting's sentence first, then holds, waiting, in force; for one setup, not the whole individual's counts
    lead = list(view["sentences"] if wanted is None else view["sentences"][:view["counts_from"]])
    if wanted is not None:
        lead.append(f"Only setup {_quoted(_one(args.epoch, {e for (e,) in db.execute('SELECT name FROM epochs')}))} "
                    "is shown; `nsf mcs plasticity` shows every setup, and `nsf mcs status` counts the suggestions "
                    "and tuned settings of all of them.")
    unreadable = [names.get(e, "a setup") for e in table["unreadable"] if wanted is None or e == wanted]
    if unreadable:
        lead.append(f"The readings of {', '.join(unreadable)} cannot be read by the belief path now, so "
                    f"{'its' if len(unreadable) == 1 else 'their'} sources are not shown here; nothing about them is "
                    "suggested until they can be read again (`nsf mcs history` lists every change of setting).")
        for digest, where in sources.items():          # their tuned settings can still be undone by name
            used = homeostasis.in_force(db, digest) if active and lineage.present_w4(db) else DEFAULT
            if used != DEFAULT and lineage.digest(db, where[0]) in table["unreadable"] and (
                    wanted is None or lineage.digest(db, where[0]) == wanted):
                lead.append(f"{_cap(names.get(digest, 'a source'))} uses a tuned setting, {_percent(used)}; it can be "
                            "undone once its setup's readings can be read again (this command then prints how).")
    if not scopes and not unreadable:
        lead.insert(0, NOTHING_YET)
    elif scopes and not unreadable and all(s["sentence"].startswith(_sparse(s["readings"])) for s in scopes):
        lead.insert(0, ALL_SPARSE)
    lines = list(lead)
    # sources whose pool has full weight and whose setting in force is the same: one and the same estimate (7.4)
    shared = [s for s in scopes if s["shared"] and sum(1 for o in scopes if o["shared"] and
                                                       o["in_force"] == s["in_force"]) > 1]
    for s in scopes:
        lines += ["", f"{_cap(s['name'])}: {s['sentence']}",
                  f"  readings counted (since its last confirmed change, if any): {_n(s['readings'], 'reading')}; setting in "
                  f"force: {_percent(s['in_force'])}; estimate from its readings and the others': "
                  f"{s['estimate'] * 100:.1f} %"
                  + (f" (from its own readings alone: {s['own_estimate'] * 100:.1f} %)" if s in shared else "")
                  + f"; odds that another setting fits better: {_odds(s['log_odds_against'])}"
                  + ("; paused while a change is suspected" if s["suspected"] else "")
                  + ("; paused while a question of yours is open" if s["open_question"] else "")
                  + ("; changes paused for this one (`nsf mcs resume` lifts it)" if s["paused"] else "")]
    if shared:
        who = [s["name"] for s in shared]
        lines += ["", f"{_cap(', '.join(who[:-1]))} and {who[-1]} have too few readings each to be judged on their own "
                      "yet, so they share one estimate, made from all their readings together; the figures separate "
                      "as readings come in."]
    return {"plasticity": view, "scopes": scopes, "unreadable": list(table["unreadable"])}, lines


def _state_words(state) -> str:
    """A proposal state in words (lifecycle.STATE_WORDS); a state not known here is said neutrally, never as the raw
    word."""
    return lifecycle.STATE_WORDS.get(state, "in a state this version of NeuroSciFi cannot describe "
                                            "(`nsf mcs history` shows what changed)")


def _was_approved(p) -> bool:
    return any(isinstance(h, dict) and h.get("state") == "approved" for h in p.get("history") or [])


def _in_use(p) -> bool:
    """Whether a proposal's change is what the belief path uses now: the scope's latest profile revision is its own
    apply (lifecycle.waiting's `in_force`) and the value used is that value (`value_in_use`: the mechanism is active).
    The one reading of this fact for every command (plasticity's tuned sentence reads the same two things)."""
    return bool(p.get("in_force")) and p.get("value_in_use") == p.get("value_in_force", p["to"])


def _was_applied(db, p) -> bool:
    """Whether the proposal was ever applied: its own history says so, or (an ended row keeps no history) a revision
    of its scope names it as applied."""
    if p["state"] in ("applied", "retained", "rolled_back") or any(
            isinstance(h, dict) and h.get("state") == "applied" for h in p.get("history") or []):
        return True
    return p["state"] == "ended" and any(r["proposal"] == p["id"] and r["state"] == "applied"
                                         for r in homeostasis.revisions(db, p["scope"]))


def _ended_words(view) -> str:
    """An `ended` proposal that was never applied: what ended it, said with what this individual does now."""
    if not view["adapts"]:
        return ("ended before it could be used, when a reading of its setup left this individual or the individual "
                f"stopped keeping its expired readings; it does not keep them now ({view['why']}), so no change is "
                "tested or used here while that lasts")
    return "ended before it was decided: a reading of its setup left this individual"


# An open proposal's stage, said where open proposals cannot go on (status.open_fate), before what happens to it.
STAGE_STOPPED = {"checking": "being checked, but the check cannot finish", "waiting": "shown to you, but it can no "
                 "longer be approved", "approved": "approved by you, but it will not be put into use"}


def _where(db, p, view) -> str:
    """Where a proposal stands, in words, from its state (status.stage, from lifecycle.waiting's fields) and, once
    applied, from whether its change is in use."""
    stage, fate = status.STAGE.get(p["state"]), status.open_fate(view)
    if fate and stage in STAGE_STOPPED:          # the clause on approvals is said once, above the proposals
        return f"{STAGE_STOPPED[stage]}: it is {fate.split('; ', 1)[0]}"
    if status.stage(p) == "full":
        return "shown to you, but its record has no room left for an approval, so it cannot be approved"
    if status.stage(p) == "lapsed":
        return ("ending: it was made before expired readings stopped being kept on this individual, so it can no "
                f"longer be approved or applied, and it ends at {LATER}")
    if status.stage(p) == "expiring":
        return ("past 30 days without your decision, so it can no longer be approved" if p["state"] == "supported"
                else "approved by you, but not put into use within 30 days, so it can no longer be applied")
    if _was_applied(db, p) and p["state"] in ("applied", "retained", "ended", "withdrawn", "rolled_back"):
        if _in_use(p):
            return ("in use: you approved it and it was applied" + (", and it has been kept" if p["state"] ==
                                                                    "retained" else ""))
        if p.get("in_force"):           # its revision is the latest, but the tuning is not in use here now
            return ("no longer in use: you approved it and it was applied, but the tuning is not in use on this "
                    f"individual now, so the source uses {_percent(DEFAULT)} (the record is reset at {LATER})")
        if p["state"] == "withdrawn" and _last_reason(p) == "segment_ended":    # the critic's ruling Q18
            return ("undone: you approved it and it was applied, but a change in its source was confirmed before it "
                    "was kept, so its readings start again and the setting went back to the standard")
        return ("undone: you approved it and it was applied, and it is no longer in use (`nsf mcs history` says "
                "when)")
    if p["state"] == "expired":
        return ("expired: you approved it, but it could not be put into use within 30 days of your approval"
                if _was_approved(p) else "expired: you did not decide it within 30 days")
    if p["state"] == "ended":
        return _ended_words(view)
    return _state_words(p["state"])


OTHER_REASONS = ", ".join(contracts.REJECT_REASONS[1:-1]) + " and " + contracts.REJECT_REASONS[-1]
# An approval that the proposal's record has no room left for (lifecycle.decide's TOO_MANY), in the owner's words.
NO_ROOM = ("This suggestion's record has no room left for an approval and what follows it (NeuroSciFi moved it back "
           "and forth too often), so it cannot be approved. `nsf mcs cancel {pid}` withdraws it; if the readings still "
           "favour the change, a new suggestion is checked on new readings and shown to you only if they support it.")


def _forward_words(score) -> str:
    """The forward score's odds in words: favouring the change, going against it, or neither (about 1 to 1)."""
    if score >= math.log(1.05):
        return f"favour the change by odds of {_odds(score)}"
    if score <= -math.log(1.05):
        return f"go against the change so far (odds of {_odds(score)})"
    return "do not favour the change or go against it yet (odds about 1 to 1)"


def _proposal_lines(db, p, names, view, now, *, sources=None) -> list[str]:
    who = names.get(p["scope"], "a source that has since been forgotten")
    head = (f"{p['id']}: for {who}, change how often its readings are taken to be wrong from {_percent(p['from'])} to "
            f"{_percent(p['to'])}. Now {_where(db, p, view)}.")
    out = [head]
    fate, stage = status.open_fate(view), status.stage(p)
    live = fate is None and stage in ("checking", "waiting", "approved", "full")       # it can still go on
    held = any(h["target"] != "scope" or h["scope"] == p["scope"] for h in view["holds"])
    if p["state"] == "expired":
        out.append("  If its readings still favour it, it is checked again on new readings and shown to you again "
                   "only if they support it.")
    score = p.get("forward_score")
    due = db.execute("SELECT json_extract(basis, '$.due') FROM mcs_proposals WHERE id=?", (p["id"],)).fetchone() \
        if p["state"] == "experimenting" else None
    if live and due and due[0] in DUE_WORDS:     # the critic's ruling Q1: decided, only its recording waits
        out.append(f"  Its check is finished: {DUE_WORDS[due[0]]}. That result is fixed; it is recorded at "
                   + ("the first `nsf mcs session --once` after you resume (`nsf mcs resume`)." if held else
                      f"{LATER}." if due[0] != contracts.SUPPORTED else
                      f"{LATER} that has room for it (at most {ENVELOPE.awaiting} suggestions wait for you at a time, "
                      f"and at most {ENVELOPE.shown} are shown in 30 days)."))
    elif live and isinstance(score, (int, float)) and math.isfinite(score):
        out.append(f"  Its own readings since it was suggested {_forward_words(score)}"
                   + ("; it can be shown to you once they favour it by 5 to 1 or more." if p["state"] == "experimenting"
                      else "."))
    if stage == "expiring" and fate is None:     # lifecycle.decide refuses its approval; the next pass not held expires it
        out.append("  It ends as expired at " + ("the first `nsf mcs session --once` after you resume (`nsf mcs "
                                                  "resume`)." if held else f"{LATER}."))
    elif stage == "full" and live:
        out.append("  " + NO_ROOM.format(pid=p["id"]))
    elif stage == "waiting" and live:
        out.append(f"  `nsf mcs approve {p['id']}` approves it. `nsf mcs reject {p['id']} --reason not_now` rejects it "
                   f"and keeps the setting in use, {_percent(p['from'])}; the other reasons are {OTHER_REASONS} (`nsf "
                   "mcs reject --help` says what each means). It can no longer be approved once 30 days have passed "
                   "since it was shown to you.")
    elif stage == "approved" and live and held:
        out.append(f"  It is not in use because changes are paused; after `nsf mcs resume`, {LATER} applies it when "
                   "the checks made before any change allow it, if that is within 30 days of your approval. `nsf mcs "
                   f"cancel {p['id']}` withdraws it.")
    elif stage == "approved" and live:
        out.append(f"  You approved it; {LATER} applies it when the checks made before any change allow it, and it "
                   f"expires if it cannot be put into use within 30 days of your approval. `nsf mcs cancel {p['id']}` "
                   "withdraws it.")
    if p["state"] == "ended" and _was_applied(db, p) and _in_use(p):
        out.append("  The record of how this change was tested has since been removed (a reading of its setup left, or "
                   "expired readings stopped being kept); the change itself stays in use."
                   + (f" {_rollback_command(sources[p['scope']])} goes back to {_percent(p['from'])}."
                      if p["scope"] in (sources or {}) else ""))
    elif p["state"] == "ended" and not _was_applied(db, p) and p["outcome"] == contracts.SUPPORTED and view["adapts"]:
        out.append("  It was waiting for you when a reading of its setup left; it will be checked again on new "
                   "readings and shown again only if they support it.")
    return out


def _proposals(db, args, now):
    names = _names(db)
    rows = lifecycle.waiting(db, now)
    view = status.plasticity_view(db, now, rows)
    if not rows:
        lines = ["There are no proposals: NeuroSciFi has not suggested any change of setting."
                 + ("" if view["mode"] == "propose" else " " + _mode_sentence(view["mode"]))]
    else:
        fate = status.open_fate(view)
        waiting = sum(1 for p in rows if status.stage(p) == "waiting") if fate is None else 0
        sources = _sources(db)
        lines = [f"{waiting} proposal{'' if waiting == 1 else 's'} wait{'s' if waiting == 1 else ''} for your "
                 f"decision; {len(rows)} in all. Most end with no change, which is the ordinary result."]
        lines += [s for s in view["sentences"] if s in (status.NOT_PROMOTED, status.REVERTED)]
        # every open one, applied too: the pass ends or withdraws them all (status counts the same, round-5 M7)
        still = sum(1 for p in rows if status.STAGE.get(p["state"]) in STAGE_SENTENCE or p["state"] == "applied")
        if fate and still:
            lines.append(f"{_n(still, 'proposal')} still open {'is' if still == 1 else 'are'} {fate}.")
        if any(p["state"] == "ended" and not _was_applied(db, p) and p["outcome"] == contracts.SUPPORTED for p in rows) \
                and view["adapts"]:
            lines.append(ENDED_NOTE)
        held = status.hold_sentence(view["holds"], names)
        if held and any(status.STAGE.get(p["state"]) in STAGE_SENTENCE for p in rows):
            lines.append(held)
        for p in rows:
            p["in_use"] = _in_use(p)
            lines += [""] + _proposal_lines(db, p, names, view, now, sources=sources)
            if status.stage(p) == "waiting" and fate is None:     # a change that can still be applied
                p["preview"] = _preview(db, p, now, sources)
                lines += _preview_lines(p["preview"])
    return {"proposals": rows, "plasticity": view}, lines


def _deficiencies(db, args, now):
    names = _names(db)
    found = sorted(diagnose.open(db), key=lambda d: (names.get(d["scope"], ""), d["opened_at"] or 0.0, d["id"]))
    view = status.plasticity_view(db, now)
    better = sum(1 for row in plasticity.table(db, variant_name=VARIANT)["scopes"].values() if _fit(row) == "better")
    if not found:
        lines = ["No shortcoming is on record."]
        if not view["active"]:
            lines.append("Shortcomings are kept only while the setting mcs_plasticity is propose and the tuning is "
                         "promoted on this individual (`nsf mcs status` says where it stands).")
        if better:
            lines.append(f"The readings of {_n(better, 'source')} favour another setting so far; `nsf mcs plasticity` "
                         "says for each why nothing is noted or suggested yet.")
        elif scopes_held(db):
            lines.append("`nsf mcs plasticity` shows how each source's readings compare with its setting.")
    else:
        lines = [f"{len(found)} source{'' if len(found) == 1 else 's'} may fit another setting better ("
                 "`nsf mcs plasticity` and `nsf mcs proposals` say where each check stands)."]
        if status.open_fate(view):
            lines.append("No check of another setting runs or finishes now: "
                         + (f"expired readings are not kept on this individual ({view['why']})" if view["active"]
                            else "the tuning is not in use on this individual")
                         + " (`nsf mcs status` says more).")
        used = plasticity.active(db, contracts.PLASTICITY_CAPABILITY)
        for d in found:
            frm = homeostasis.in_force(db, d["scope"]) if used else DEFAULT      # the setting the source uses now
            to = d["measure"]["to_index"]
            said = (f"noted {when(d['opened_at'])} that {_percent(to)} may fit better than {_percent(frm)}" if to != frm
                    else f"noted {when(d['opened_at'])} that {_percent(to)} may fit better; that is the setting it uses "
                         "now, so this note is settled at a later `nsf mcs session --once`")
            lines.append(f"  {_cap(names.get(d['scope'], 'a source'))}: {said}.")
    closed = dict(db.execute("SELECT close_reason, count(*) FROM mcs_deficiencies WHERE status='closed' GROUP BY "
                             "close_reason ORDER BY close_reason")) if lineage.present_w4(db) else {}
    if closed:
        lines.append("Earlier notes, now closed: " + "; ".join(
            f"{n} because {CLOSE_WORDS.get(reason, 'of a reason this version cannot describe')}"
            for reason, n in closed.items()) + ".")
    return {"deficiencies": found, "closed": closed}, lines


# Why a note that another setting may fit better was closed (contracts.DEFICIENCY_CLOSE_REASONS), keyed by the stored
# word; a word not known here is said neutrally.
CLOSE_WORDS = {"no_longer_holds": "the readings no longer favoured another setting",
               "segment_ended": "a change in its source was confirmed, so its readings start again",
               "mechanism_reverted": "the tuning was stopped or is not in use on this individual",
               "setting_off": "suggestions were switched off",
               "no_candidate": "no other setting was left to suggest for its source",
               "rolled_back": "the safety check undid the change it led to",
               "applied": "the change it led to was put into use"}


def scopes_held(db) -> bool:
    return bool(_sources(db))


def _history(db, args, now):
    names = _names(db)
    revs = [{"scope": s, "revision": r, "value": v, "state": st, "at": at, "by": by, "why": why}
            for s, r, v, st, at, by, why in db.execute(
                "SELECT scope_digest, revision, value_index, state, applied_at, by, (SELECT json_extract(q.history, "
                "'$[#-1].reason') FROM mcs_proposals q WHERE q.id=proposal_id AND q.state='withdrawn') FROM mcs_profiles "
                "ORDER BY applied_state_version, applied_at, scope_digest, revision")] if lineage.present_w4(db) else []
    if not revs:
        return {"revisions": []}, ["No setting has been changed: every source uses the standard setting."]
    lines = [f"{len(revs)} change{'' if len(revs) == 1 else 's'} of setting on record"
             + (":" if len(revs) == 1 else ", in the order they were made:")]
    for r in revs:
        lines.append(f"  {when(r['at'])}: {names.get(r['scope'], 'a source')} {VERB.get(r['state'], 'set to')} "
                     f"{_percent(r['value'])}{_history_why(r)}.")
    return {"revisions": revs}, lines


VERB = {"applied": "changed to", "rolled_back": "rolled back to", "reset": "reset to"}
# Who wrote a profile revision (migration 24 `by`; `integrity` from migration 25), by the revision's state; a word
# not known here adds nothing rather than the raw word.
ACTOR = {("applied", "lifecycle"): " after your approval", ("applied", "owner"): " after your approval",
         ("rolled_back", "owner"): " by you",
         ("rolled_back", "sentinel"): " by the safety check, because it fitted this source's readings worse than the "
                                      "standard did",
         ("rolled_back", "lifecycle"): " when its suggestion was withdrawn",
         ("rolled_back", "integrity"): ": the table of the tuning's fixed limits failed its integrity check, so every "
                                       "tuned setting was put back to the standard; nothing about this source's own "
                                       "readings caused it"}


def _history_why(r) -> str:
    if r["state"] == "reset" and r.get("why") == "segment_ended":      # the critic's ruling Q18
        return " when a change in this source was confirmed before the tuned setting was kept (its readings start again)"
    if r["state"] == "reset":
        return " when tuning was turned off or stopped"
    return ACTOR.get((r["state"], r["by"]), "")


def _last_reason(p) -> str | None:
    """The reason of a proposal's latest history entry (a withdrawal's `segment_ended`, for one), or None."""
    history = p.get("history") or []
    return history[-1].get("reason") if history and isinstance(history[-1], dict) else None


def _writing(handler):
    """handler(db, args, now) -> (value, lines) on a writable connection to an existing individual (looked at
    read-only first: a file that is not an individual is never opened to write)."""
    def run(args):
        path = store.resolve_db(args)
        progress = {"done": False}

        def write():
            _looked_at(path, CHECKED)        # every record the whole command may read, before its first write
            db = _opening(path, lambda: store.open_existing(path, graph_migration=False))
            try:
                commits = _Commits(db, path)
            except BaseException:
                db.close()
                raise
            try:
                value, lines = handler(db, args, time.time())
            except BaseException as error:
                progress["done"] = commits.done(error)
                raise
            finally:
                commits.close()
                db.close()
            return _print(args, value, lines)
        return _errors(path, write, writes=True, progress=progress)
    return run


def _n(n, one, many=None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _resets_sentences(reset, withdrawn, because, closed=0, applied=0) -> list[str]:
    """The resets, withdrawals and closed notes a stand-down wrote (an `off`, a revert, or what an earlier one left
    undone); `applied`: how many of the withdrawn proposals had been applied (their change was the one reset)."""
    out = []
    if reset:
        out.append(f"{_n(reset, 'tuned setting')} went back to the standard, because {because}.")
    if withdrawn:
        of = ("" if not applied else " (its change had been applied)" if withdrawn == 1 else
              f" ({applied} of them had been applied)" if applied < withdrawn else " (each had been applied)")
        out.append(f"{_n(withdrawn, 'proposal')} {'was' if withdrawn == 1 else 'were'} withdrawn{of}, because "
                   f"{because}.")
    if closed:
        out.append(f"{_n(closed, 'note')} that another setting may fit better {'was' if closed == 1 else 'were'} "
                   f"closed, because {because}.")
    return out


def _stood_down_because(db) -> str:
    view = status.plasticity_view(db, time.time())
    if view["mode"] != "propose":
        return f"the setting mcs_plasticity is {view['mode']}"
    if view["reverted"]:
        return "you stopped the tuning on this individual"
    return "the tuning has not been approved for use on this individual"


def _why(text) -> str:
    """diagnose.KEEPS_NOT's "expired readings are not kept: consolidation is off" as one clause, with no second colon:
    "expired readings are not kept (consolidation is off)"."""
    head, _, tail = (text or "expired readings are not kept").partition(": ")
    return f"{head} ({tail})" if tail else head


def _refused_words(reason, pid=None, why=None, allowed=None) -> str:
    """Why an approved change is not in use yet, and what will make it so: one plain sentence per refusal of
    lifecycle.apply (and homeostasis.REFUSALS); a refusal not known here still gets a plain sentence. `pid`: the
    proposal's id when it is known (else the owner is sent to `nsf mcs proposals`, which prints each command);
    `why`: the apply's own sentence for readings not kept (diagnose.KEEPS_NOT); `allowed`: change_allowed's figures,
    for the readings a wait still needs (_rest)."""
    if reason in ("dwell", "cooldown"):
        rest = _rest(allowed) if allowed else None
        limit = _rest_words(rest) if rest else ("its setting changed, or a change of it was rolled back, recently, and "
                                                "the next change waits for more of its readings")
        return (f"It is not in use yet: {limit}. {_cap(LATER)} after that applies it, if that is within 30 days of "
                "your approval.")
    if reason in REFUSAL_WORDS and reason != "held":
        return (f"It is not in use yet: {REFUSAL_WORDS[reason]}. {_cap(LATER)} applies it once the limit allows, if "
                "that is within 30 days of your approval.")
    cancel = f"`nsf mcs cancel {pid}` withdraws it." if pid else \
        "`nsf mcs proposals` lists it with the command that withdraws it."
    words = APPLY_WAIT.get(reason, APPLY_WAIT[None])
    return words.format(cancel=cancel, later=LATER, Later=_cap(LATER), why=_why(why))


def _sentinel_sentences(done, findings=()) -> list[str]:
    """What sentinel.enforce did, from its counts and the checks that found something (sentinel.check words)."""
    out = []
    integrity = "registry_integrity" in findings
    if integrity:
        out.append("The table of the tuning's fixed limits failed its integrity check, so the safety check put every "
                   "tuned setting back to the standard and paused everything; nothing about any source's own readings "
                   "caused it.")
    if done.get("rolled_back") and "regret" in findings and not integrity:
        out.append(f"The safety check rolled back {_n(done['rolled_back'], 'tuned setting')}, because each fitted its "
                   "source's readings worse than the standard since it was applied (`nsf mcs history` says which). "
                   f"Nothing new is suggested for those sources until each has had "
                   f"{_n(ENVELOPE.cooldown, 'more reading')}.")
    elif done.get("rolled_back") and not integrity:
        out.append(f"The safety check rolled back {_n(done['rolled_back'], 'tuned setting')} (`nsf mcs history` says "
                   "which).")
    if done.get("holds"):
        out.append(f"The safety check paused changes ({_n(done['holds'], 'pause')}; `nsf mcs status` names each; "
                   "`nsf mcs resume` lifts them).")
    return out


def _session_sentences(db, out, before, after, previews, names, now) -> list[str]:
    """What one pass did, each in one plain sentence, from the pass's own result and the proposals' states before
    and after it (`before`, `after`: {id: state}); empty when nothing changed."""
    sweep, step = out["sweep"], out["step"]
    did = []
    opened = sweep.get("opened", 0) if sweep.get("written") else 0
    # a stand-down in the same pass (the tuning not in use) closes what the sweep just opened: those are not reported
    stood_down = step.get("closed", 0) if not step.get("active") else 0
    kept_open, older_closed = max(0, opened - stood_down), max(0, stood_down - opened)
    if kept_open:
        did.append(f"{_n(kept_open, 'source')} newly noted as possibly fitting another setting better; each is "
                   "checked on its own new readings before anything is shown to you.")
    swept = (sweep.get("closed", 0) if sweep.get("written") else 0) + older_closed
    if swept:
        did.append(f"{_n(swept, 'earlier note')} that another setting may fit better "
                   f"{'was' if swept == 1 else 'were'} closed.")
    if step.get("drafted"):
        did.append(f"{_n(step['drafted'], 'new check')} started on new readings.")
    for state, n in sorted(step.get("moved", {}).items()):
        if state != "expired":
            did.append(f"{_n(n, 'proposal')} now {_state_words(state)}.")
    expired = [before.get(pid) for pid, state in after.items() if state == "expired" and before.get(pid) != "expired"]
    undecided, approved = expired.count(contracts.SUPPORTED), expired.count("approved")
    if undecided:
        did.append(f"{_n(undecided, 'suggestion')} you had not decided expired after 30 days.")
    if approved:
        did.append(f"{_n(approved, 'change')} you approved expired: {'it' if approved == 1 else 'each'} could not be "
                   "put into use within 30 days of your approval.")
    if undecided or approved:
        did.append("If the readings still favour a change, it is checked again on new readings and shown to you again "
                   "only if they support it.")
    for pid, (p, view) in previews.items():
        if after.get(pid) == "applied":
            did.append(f"The change you approved for {names.get(p['scope'], 'a source')} is now in use: from "
                       f"{_percent(p['from'])} to {_percent(p['to'])}.")
            did += [line.strip() for line in _preview_lines(view, done=True)]
    applied_shown = sum(1 for pid in previews if after.get(pid) == "applied")
    if step.get("applied", 0) > applied_shown:
        did.append(f"{_n(step['applied'] - applied_shown, 'other change')} you approved now in use.")
    still = [pid for pid, state in after.items() if state == "approved" and before.get(pid) == "approved"]
    one = still[0] if len(still) == 1 else None
    for reason, n in sorted(step.get("refused", {}).items()):
        allowed = None
        if one and reason in ("dwell", "cooldown"):
            scope = next(p["scope"] for p, _ in previews.values() if p["id"] == one)
            allowed = homeostasis.change_allowed(db, scope, now, proposal=one)
        words = _refused_words(reason, one, None, allowed)
        if n > 1:                       # said of each of them
            words = f"For each: {words[0].lower()}{words[1:]}"
        did.append(f"{_n(n, 'change')} you approved not applied in this pass. " + words)
    held = sum(1 for pid, state in after.items() if state == before.get(pid)
               and status.STAGE.get(state) == "checking" and homeostasis.holds(db, _scope_of(db, pid)))
    if held:
        did.append(f"{_n(held, 'suggestion')} being checked {'is' if held == 1 else 'are'} in "
                   f"{'a source' if held == 1 else 'sources'} where changes are paused: "
                   + ("its test kept" if held == 1 else "their tests kept")
                   + " counting readings, and a result that falls due is given at the first `nsf mcs session --once` "
                   "after you resume.")
    if step.get("ended"):           # the change of an applied one stays in use (lineage ends its record only)
        kept = sum(1 for pid, state in after.items() if state == "ended" and before.get(pid) == "applied")
        n = step["ended"] - kept
        why = (status.plasticity_view(db, now)["why"] or "see `nsf mcs status`") if step.get("why") else None
        because = (f"expired readings are not kept on this individual ({why})" if why
                   else f"{'it was' if n == 1 else 'they were'} made before expired readings stopped being kept on "
                        "this individual; readings are kept again now, so new suggestions are checked on new readings")
        if n:
            did.append(f"{_n(n, 'suggestion')} still open ended, because {because}.")
        if kept:
            did.append(f"{_n(kept, 'change')} already in use {'stays' if kept == 1 else 'stay'} in use; only the "
                       f"record of how {'it was' if kept == 1 else 'they were'} tested ended.")
    if step.get("reset") or step.get("withdrawn"):
        k = sum(1 for pid, state in after.items() if state == "withdrawn" and before.get(pid) == "applied")
        did += _resets_sentences(step["reset"], step["withdrawn"], _stood_down_because(db), applied=k)
    did += _sentinel_sentences(out["sentinel"], out.get("findings", ()))
    return did


def _scope_of(db, pid) -> str:
    return db.execute("SELECT scope_digest FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0]


def _session(db, args, now):
    names, sources = _names(db), _sources(db)
    before = {p["id"]: p["state"] for p in lifecycle.waiting(db)}
    previews = {}                   # each approved change's preview, worked out before the pass that may apply it
    for p in lifecycle.waiting(db):
        if p["state"] == "approved":
            previews[p["id"]] = (p, _preview(db, p, now, sources))
    out = session.once(db, now, variant_name=VARIANT)
    after = {p["id"]: p["state"] for p in lifecycle.waiting(db)}
    step = out["step"]
    view = status.plasticity_view(db, now)
    lines = [_mode_sentence(step["mode"])]
    if step["mode"] == "propose" and not view["promoted"]:
        lines.append(status.REVERTED if view["reverted"] else status.NOT_PROMOTED)
    if step.get("why") and view["active"]:      # as status says it (status.plasticity_view)
        lines.append(status.not_adapting(view["why"] or _why(step["why"])))
    if view["holds"]:
        lines.append(status.hold_sentence(view["holds"], names))
    did = _session_sentences(db, out, before, after, previews, names, now)
    lines += (["Done:"] + [f"  {s}" for s in did]) if did else ["Done: nothing needed to change."]
    return out, lines


def _refusal(db, shown, decision, view) -> str | None:
    """Why the owner's decision on a proposal is refused, in the words `proposals` uses for where it stands
    (_where), before lifecycle.decide is asked: every refusal of lifecycle.decide (not waiting, readings not kept, the
    tuning not in use, made before readings stopped being kept, 30 days passed, no room) is decided here first, from
    the same fields (status.open_fate, status.stage, lifecycle.waiting's `room`), so the owner never meets its words;
    None when lifecycle.decide decides. `shown`: the proposal's row of lifecycle.waiting(db, now)."""
    pid, state = shown["id"], shown["state"]
    if decision in ("approve", "reject") and state != contracts.SUPPORTED:
        return (f"That proposal is not waiting for your decision. Now {_where(db, shown, view)}. Only a proposal "
                "NeuroSciFi has shown you can be approved or rejected; nothing was changed.")
    if decision == "cancel" and state not in contracts.PROPOSAL_OPEN_STATES:
        return (f"That proposal is closed, so there is nothing to cancel; nothing was changed. Now "
                f"{_where(db, shown, view)}.")
    if decision != "approve":
        return None
    fate = status.open_fate(view)
    if fate:
        return (f"This suggestion cannot be approved now: it is {fate.split('; ', 1)[0]}. Nothing was changed. "
                + _cap(fate.split("; ", 1)[1]) + "." if "; " in fate else
                f"This suggestion cannot be approved now: it is {fate}. Nothing was changed.")
    if status.stage(shown) in ("lapsed", "expiring"):
        return f"This suggestion cannot be approved now: it is {_where(db, shown, view)}. Nothing was changed."
    if not shown["room"]:
        return NO_ROOM.format(pid=pid) + " Nothing was changed."
    return None


def _decided(db, args, now, decision):
    pid = args.id.strip()
    rows = lifecycle.waiting(db, now)
    shown = next((p for p in rows if p["id"] == pid), None)
    if shown is not None:
        refused = _refusal(db, shown, decision, status.plasticity_view(db, now, rows))
        if refused:
            raise Conflict(refused)
    preview = _preview(db, shown, now, _sources(db)) if decision == "approve" and shown is not None else None
    try:
        out = lifecycle.decide(db, pid, decision, now, reason=getattr(args, "reason", None), variant_name=VARIANT)
    except Conflict as error:            # a race since the rows above were read: the same sentence as _refusal's
        if str(error) == lifecycle.TOO_MANY.format(pid=pid):
            raise Conflict(NO_ROOM.format(pid=pid) + " Nothing was changed.") from None
        raise
    out["preview"] = preview            # recomputed at the approve step and shown; the apply-time checks decide
    lines = []
    if decision == "approve":
        applied = lifecycle.apply(db, pid, now, variant_name=VARIANT)
        findings = sentinel.check(db, now)
        out |= {"apply": applied, "sentinel": sentinel.enforce(db, findings, now)}
        if applied["applied"]:
            lines.append(f"Approved and applied: {_names(db).get(shown['scope'], 'that source')} now uses "
                         f"{_percent(shown['to'])} instead of {_percent(shown['from'])}." if shown else
                         "Approved and applied.")
            lines += [line.strip() for line in _preview_lines(preview, done=True)]
        else:
            allowed = homeostasis.change_allowed(db, shown["scope"], now, proposal=pid) \
                if shown is not None and applied["reason"] in ("dwell", "cooldown") else None
            lines.append("Approved: your approval is recorded. "
                         + _refused_words(applied["reason"], pid, applied.get("why"), allowed))
            lines += [line.strip() for line in _preview_lines(preview)]
        lines += _sentinel_sentences(out["sentinel"], [f.check for f in findings])
    elif decision == "reject":
        kept = f" at {_percent(shown['from'])}" if shown else ""
        lines.append(f"Rejected: the setting in use stays{kept}, and this value is not suggested again for this source "
                     "until its readings start a new stretch. "
                     + REJECT_WORDS.get(args.reason, "Your reason is recorded."))
    else:
        lines.append("Cancelled." + (" The change it made was rolled back first." if out["was"] == "applied" else ""))
    return out, lines


# One plain sentence per reject reason (contracts.REJECT_REASONS; proposed words, for the owner to confirm).
REJECT_WORDS = {"not_now": "You said now is not the time for this change.",
                "wrong_value": "You said the value suggested is wrong for this source.",
                "do_not_change_this": "You said this source's setting should not be changed.",
                "other": "Your reason is recorded as another reason than these."}
# Why an approved change is not in use yet and what makes it so, per refusal of lifecycle.apply (its complete list:
# not_approved, not_promoted, not_held, held, projection, segment, suspected, open_question, forward_score_fell, and
# homeostasis.REFUSALS through REFUSAL_WORDS); None is any refusal not known here.
APPLY_WAIT = {
    "forward_score_fell": "It was not applied: the newest readings no longer favour it clearly enough, so it is being "
                          "checked again on new readings and shown to you again only if they support it.",
    "open_question": "It is not in use yet: a question of yours in its setup is open. {Later} after you answer it "
                     "applies it, if that is within 30 days of your approval.",
    "held": "It is not in use yet: changes are paused. `nsf mcs resume` lifts the pause, and {later} then applies it, "
            "if that is within 30 days of your approval.",
    "suspected": "It is not in use yet: a change is suspected in that source. {Later} applies it once that is settled, "
                 "if that is within 30 days of your approval.",
    "not_promoted": "It cannot be used now: the tuning is not in use on this individual (it needs your promotion, "
                    "`nsf mcs promote --help` says how, and the setting mcs_plasticity at propose), so {later} "
                    "withdraws it.",
    "not_held": "It cannot be used: NeuroSciFi no longer holds readings of that source. {cancel}",
    "projection": "It cannot be used: the source's setting is no longer the one this change was suggested from, so "
                  "{later} withdraws it.",
    "segment": "It cannot be used: a change in that source was confirmed after it was suggested, so it was tested on "
               "readings from before that change; {later} withdraws it.",
    "not_approved": "It is not in use: it is not approved (`nsf mcs proposals` shows where it stands).",
    "not_kept": "It is not in use: {why}, and NeuroSciFi changes no setting on an individual that does not keep "
                "them, so {later} ends it.",
    "history_full": "It could not be used: its record of decisions is full, so it was withdrawn. If the readings still "
                    "favour the change, a new suggestion is checked on new readings and shown to you only if they "
                    "support it.",
    "expired": "It expired: it could not be put into use within 30 days of your approval. If its readings still "
               "favour it, it is checked again on new readings and shown to you again only if they support it.",
    None: "It is not in use yet: a check made before any change is applied does not allow it now. {Later} tries "
          "again; `nsf mcs proposals` shows where it stands."}


def _quoted(name) -> str:
    """A name as the commands print it: in single quotes, exactly as typed or stored."""
    return f"'{name}'"


def _one(given, held) -> str:
    """`given` as one of the names `held`: itself when held; else the one held name equal to it ignoring case and the
    quotes the commands print around a name; else `given` unchanged (the caller's own refusal then names it)."""
    text = given[1:-1] if len(given) > 1 and given[0] == given[-1] == "'" else given
    for name in (given, text):
        if name in held:
            return name
    alike = [name for name in held if name.casefold() == text.casefold()]
    return alike[0] if len(alike) == 1 else given


def _named(db, epoch, channel, root) -> tuple[str, str]:
    """(epoch, root) as stored, for the names the owner typed as any `nsf mcs` command shows them."""
    epoch = _one(epoch, {e for (e,) in db.execute("SELECT name FROM epochs")})
    roots = {r for e, c, r in _sources(db).values() if e == epoch and c == channel}
    return epoch, _one(root, roots)


def _rollback(db, args, now):
    channel = "camera" if args.camera else "word"
    epoch, root = _named(db, args.epoch, channel, args.camera or args.partner)
    scope = lineage.digest(db, epoch, channel, root)
    if (epoch, channel, root) not in set(_sources(db).values()):
        raise NotFound(f"There is no {'camera' if channel == 'camera' else 'word partner'} {_quoted(root)} in a setup "
                       f"called {_quoted(epoch)} in this individual; `nsf mcs plasticity` lists every setup and source "
                       "with the command that undoes its change.")
    if not lineage.present_w4(db) or not homeostasis.revisions(db, scope):
        raise NotFound("That source's setting has never been changed, so there is nothing to roll back; `nsf mcs "
                       "history` lists every change of setting.")
    try:                               # one transaction: a refusal of the belief path writes nothing
        out = lifecycle.rollback(db, scope, now, variant_name=VARIANT)
    except ValidationError:
        raise _Said(UNREADABLE_SETUP) from None
    if not out["rolled_back"]:
        return out, ["Nothing to roll back: that source's last change was already undone."]
    return out, [f"Rolled back: that source now uses {_percent(out['to'])} again. {_cap(_percent(out['from']))} is not "
                 "suggested again for it until its readings start a new stretch, and nothing new is suggested for it "
                 f"until it has had {_n(ENVELOPE.cooldown, 'more reading')}."]


def _pause(db, args, now):
    with store.write(db):
        standing = db.execute("SELECT 1 FROM mcs_holds WHERE target='all' AND reason='owner_pause' AND cleared_at IS NULL"
                              ).fetchone()
        if standing is None:
            db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, "
                       "cleared_by) VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                       (contracts.HOLD_ID_PREFIX + secrets.token_hex(contracts.HOLD_ID_HEX // 2), now))
    return {"paused": True, "already": standing is not None}, [
        f"Paused: NeuroSciFi suggests nothing new, gives no result and applies no change until you run `nsf mcs "
        f"resume`. {STILL_COUNTING} Settings already changed stay, and the safety check still watches them."
        if standing is None else "Already paused. " + STILL_COUNTING]


# What a pause or hold does not stop (the critic's ruling on M3), said wherever a pause is.
STILL_COUNTING = status.STILL_COUNTING


HOLD_WORDS = status.HOLD_WORDS


def _resume(db, args, now):
    with store.write(db):
        held = db.execute("SELECT id, reason, at FROM mcs_holds WHERE cleared_at IS NULL ORDER BY at, id").fetchall()
        for hid, _, at in held:        # cleared at the later of now and its own time: a clock set back still lifts it
            db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE id=? AND cleared_at IS NULL",
                       (max(now, at), hid))
    if not held:
        return {"cleared": []}, ["Nothing was paused."]
    ahead = sum(1 for _, _, at in held if at > now)
    lines = [f"Resumed. Lifted {_n(len(held), 'pause')}: "
             + "; ".join(HOLD_WORDS.get(r, status.OTHER_HOLD) for _, r, _ in held) + "."]
    lines.append("If a result fell due while changes were paused, it is given at the next `nsf mcs session --once`.")
    if ahead:
        lines.append(f"{'One pause was' if ahead == 1 else f'{ahead} pauses were'} set at a time later than this "
                     "computer's clock shows now (the clock was set back since); "
                     f"{'it is' if ahead == 1 else 'they are'} lifted all the same.")
    return {"cleared": [r for _, r, _ in held]}, lines


# The reason given for resets an earlier switch-off or revert left to be written (Correction 48), when a later
# command writes them.
LEFT_OVER = "an earlier switch-off or stop of the tuning had left this still to be done"
NOT_PROMOTED_FALLBACK = "That look result cannot promote the tuning, so nothing was changed."
SEAL_VERIFY = "python -m neuroscifi.acceptance.mcs.seal verify"     # test_boundaries.COMMAND_TEXT


def _promote(db, args, now):
    """lifecycle.promote, with the refusal said as the fixed sentence lifecycle.REFUSED holds for its key (a key not
    known there is still one plain sentence) and nothing else read from the ledger shown. Resets an earlier
    switch-off or revert left are written first and said, also when the promotion is then refused."""
    result = args.result.strip()
    report = {"report": args.report} if getattr(args, "report", None) is not None else {}
    checked = lifecycle.verify(args.ledger, result, **report)
    if not checked["ok"]:
        raise ValidationError(lifecycle.REFUSED.get(checked["refused"], NOT_PROMOTED_FALLBACK))
    pending = {"reset": 0, "withdrawn": 0, "closed": 0}
    if not status.plasticity_view(db, now)["promoted"]:
        pending = lifecycle.pending_resets(db, now, variant_name=VARIANT)
    done = _resets_sentences(pending["reset"], pending["withdrawn"], LEFT_OVER, pending.get("closed", 0))
    try:
        out = lifecycle.promote(db, contracts.PLASTICITY_CAPABILITY, args.ledger, result, now, variant_name=VARIANT,
                                **report)
    except ValidationError as error:
        if done:
            raise _Said(f"{error} Before that, {done[0][0].lower()}{done[0][1:]}"
                        + "".join(" " + d for d in done[1:])) from None
        raise
    mode = status.plasticity_view(db, now)["mode"]
    lines = ["Already promoted: nothing changed." if out["already"] and not done else
             "Already promoted." if out["already"] else
             "Promoted: the tuning may now be used on this individual, and every change waits for your approval."
             + ("" if mode == "propose" else f" It still suggests nothing while the setting mcs_plasticity is {mode} "
                                              "(`nsf mcs mode propose` lets it suggest changes).")]
    if not out["already"]:
        lines.append(promotion.TRUST)          # what the check proves, the promotion module's own sentence
    lines += done
    return {"promoted": out["promoted"], "already": out["already"]} | pending, lines


def _applied_ids(db) -> set:
    return {p["id"] for p in lifecycle.waiting(db) if p["state"] == "applied"}


def _withdrawn_of(db, ids) -> int:
    """How many of the proposals `ids` (applied before a stand-down) it withdrew."""
    return sum(1 for p in lifecycle.waiting(db) if p["id"] in ids and p["state"] == "withdrawn")


def _revert(db, args, now):
    was = status.plasticity_view(db, now)["promoted"]
    applied = _applied_ids(db)
    out = lifecycle.revert(db, args.capability, now, reason=args.reason, variant_name=VARIANT)
    k = _withdrawn_of(db, applied)
    if out.get("already"):
        done = _resets_sentences(out.get("reset", 0), out.get("withdrawn", 0), LEFT_OVER, out.get("closed", 0), k)
        return out, ["Already switched back: the tuning was stopped before" + (
            ", so there is nothing further to do." if not done else "; what that left to be done is done now.")] + done
    done = _resets_sentences(out["reset"], out["withdrawn"], "the tuning was stopped", out.get("closed", 0), k)
    if not was:
        return out, ["Recorded: the tuning is stopped on this individual. It had not been promoted, so nothing of it "
                     "was in use."] + done
    return out, ["Reverted: the tuning is no longer used."] + (
        done or ["No tuned setting or open proposal needed to be reset."])


def _mode(db, args, now):
    pending = {"reset": 0, "withdrawn": 0, "closed": 0}
    applied = _applied_ids(db)
    if args.value != "off":            # an earlier off's resets, if a crash left them undone, first (Correction 48)
        pending = lifecycle.pending_resets(db, now, variant_name=VARIANT)
    value = store.set_config(db, {contracts.PLASTICITY_SETTING: args.value}, now)
    changed = contracts.PLASTICITY_SETTING in value["changed"]
    out = {"mcs_plasticity": args.value, "changed": value["changed"], "reset": 0, "withdrawn": 0, "closed": 0,
           "left_over": pending}
    if args.value != "propose":
        out |= lifecycle.stand_down(db, now, contracts.DEFICIENCY_CLOSE_REASONS[3], variant_name=VARIANT)
    k = _withdrawn_of(db, applied)
    done = _resets_sentences(pending["reset"], pending["withdrawn"], LEFT_OVER, pending.get("closed", 0),
                             k if pending["withdrawn"] else 0)
    done += _resets_sentences(out["reset"], out["withdrawn"], f"the setting mcs_plasticity is {args.value}",
                              out.get("closed", 0), 0 if pending["withdrawn"] else k)
    first = (f"The setting mcs_plasticity is now {args.value}." if changed else
             f"The setting mcs_plasticity was already {args.value}" + ("." if done else "; nothing changed."))
    lines = [first, _mode_sentence(args.value)]
    if args.value == "propose":         # as status and the session say it
        view = status.plasticity_view(db, now)
        if not view["promoted"]:
            lines.append(status.REVERTED if view["reverted"] else status.NOT_PROMOTED)
    return out, lines + done


EXIT_WORDS = ("exit status: 0 done; 2 refused (the individual cannot be read, an id or name is not held, a decision "
              "its state does not allow, a damaged record, a busy, read-only or full file), with one line on stderr, "
              "or a usage error, with the command's usage and the error on stderr; 1 an internal error (a fault of "
              "the program).")
REVERT_WORDS = {"not_wanted": "you do not want the tuning", "worse_results": "the results got worse",
                "unexpected_behaviour": "NeuroSciFi behaved in a way you did not expect", "testing": "you are testing"}


def _codes(words) -> str:
    return "; ".join(f"{code}: {meaning}" for code, meaning in words.items())


def register(sub):
    import argparse
    p = sub.add_parser("mcs", help="what the Metaplastic Cognitive System has measured, and the tuning it proposes "
                                   "for your approval (plain words)", epilog=EXIT_WORDS)
    msub = p.add_subparsers(dest="mcs_command", required=True, metavar="COMMAND")

    def command(name, help_text, handler):
        q = msub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".",
                            epilog=EXIT_WORDS, formatter_class=argparse.RawDescriptionHelpFormatter)
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=handler)
        return q

    ident = "the proposal's id, as `nsf mcs proposals` prints it (mp_ and 32 letters and digits)"
    predictions = ("mcs_predictions",)
    command("status", "what has been measured so far, the setting, and what is missing",
            _reading(_status, CHECKED))
    q = command("predictions", "the settled predictions of each family, with scores, intervals and where each "
                               "outcome came from", _reading(_predictions, predictions))
    q.add_argument("--family", choices=contracts.WAVE1_FAMILIES, help="one family only")
    q = command("competencies", "the competence registry: per capability, family and kind, from outside outcomes "
                                "only", _reading(_competencies, predictions))
    q.add_argument("--as-of", type=as_of, default=None, metavar="T",
                   help="as it stood at T: a date (2026-11-30), a date and time (UTC unless a zone is given), or "
                        "seconds")
    q = command("inspect", "one MCS record by its id (as `nsf mcs predictions` lists them)",
                _reading(_inspect, predictions))
    q.add_argument("id", help="the record's id, as `nsf mcs predictions` prints it")
    q = command("observe", "turn MCS observation on or off (off by default; it changes nothing NeuroSciFi decides)",
                _observe)
    q.add_argument("state", choices=("on", "off"), help="on: record change alarms, earlier-setup questions and your "
                                                       "answers to them; off: record none")
    q = command("mode", "set mcs_plasticity: off (measure only), shadow (show what might fit, change nothing), "
                        "propose (suggest changes for your approval)", _writing(_mode))
    q.add_argument("value", choices=contracts.SETTABLE_PLASTICITY_MODES,
                   help="off: measure only, and every tuned setting goes back to the standard; shadow: show where "
                        "another setting might fit better, change nothing, and every tuned setting goes back to the "
                        "standard; propose: suggest changes, each one only after your approval")
    q = command("plasticity", "per source: whether its setting could be tuned, in plain words, then the figures",
                _reading(_plasticity, W4_TABLES))
    q.add_argument("--epoch", default=None, metavar="E", help="one setup only, by its name as the commands print it")
    command("deficiencies", "the sources where another setting may fit better",
            _reading(_deficiencies, W4_TABLES))
    command("proposals", "the proposed changes of setting and where each stands", _reading(_proposals, W4_TABLES))
    command("history", "every change of setting, applied, rolled back or reset", _reading(_history, W4_TABLES))
    q = command("session", "one pass now: note shortcomings, check proposals, apply what you approved, run the "
                           "safety check", _writing(_session))
    q.add_argument("--once", action="store_true", required=True, help="one pass (the only kind there is)")
    q = command("approve", "approve a proposal shown to you; it is applied at once if the checks made before any "
                           "change allow it, and otherwise it says why and what happens to it next", _writing(
        lambda db, args, now: _decided(db, args, now, "approve")))
    q.add_argument("id", help=ident)
    q = command("reject", "reject a proposal shown to you: the setting in use stays", _writing(
        lambda db, args, now: _decided(db, args, now, "reject")))
    q.add_argument("id", help=ident)
    q.add_argument("--reason", required=True, choices=contracts.REJECT_REASONS, metavar="CODE",
                   help="why, one of: " + _codes({"not_now": "now is not the time for this change",
                                                  "wrong_value": "the value suggested is wrong for this source",
                                                  "do_not_change_this": "this source's setting should not be changed",
                                                  "other": "another reason"}))
    q = command("cancel", "withdraw a proposal (a change it made is rolled back first)", _writing(
        lambda db, args, now: _decided(db, args, now, "cancel")))
    q.add_argument("id", help=ident)
    q = command("rollback", "undo the last change of setting of one source, named by its setup and name",
                _writing(_rollback))
    q.add_argument("--epoch", required=True, metavar="E", help="the setup's name, as the commands print it")
    who = q.add_mutually_exclusive_group(required=True)
    who.add_argument("--camera", metavar="ROOT", help="the camera's name, as the commands print it")
    who.add_argument("--partner", metavar="NAME", help="the word partner's name, as the commands print it (a name "
                                                       "that starts with a dash is given as --partner=-name)")
    command("pause", "pause every new check and change until `nsf mcs resume`", _writing(_pause))
    command("resume", "lift every pause, yours and the safety check's, and say which", _writing(_resume))
    q = command("promote", "allow the tuning on this individual, on a supported and replicated look result",
                _writing(_promote))
    q.add_argument("--ledger", required=True, metavar="PATH", help="the look tool's ledger file")
    q.add_argument("--result", required=True, metavar="DIGEST",
                   help="the digest (64 letters and digits) of the ledger line that holds the look's result")
    q.add_argument("--report", default=None, metavar="PATH",
                   help="the look tool's verify report (default: its committed place beside the ledger)")
    q = command("revert", "stop the tuning: every tuned setting goes back to the standard", _writing(_revert))
    q.add_argument("capability", choices=contracts.CAPABILITIES, help="the tuning to stop (the one there is)")
    q.add_argument("--reason", required=True, choices=lifecycle.REVERT_CODES, metavar="CODE",
                   help="why, one of: " + _codes({c: REVERT_WORDS.get(c, "a reason") for c in lifecycle.REVERT_CODES}))


__all__ = ["register"]
