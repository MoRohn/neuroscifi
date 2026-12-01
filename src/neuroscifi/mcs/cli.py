"""`nsf mcs`: what the Metaplastic Cognitive System has measured, in plain words first (docs/mcs/ARCHITECTURE.md 15,
Wave 1 commands).

    nsf mcs status                     what has been measured so far, the setting, what is missing
    nsf mcs predictions [--family F]   the settled predictions of each family with their scores and intervals
    nsf mcs competencies [--as-of T]   the competence registry (mcs/competence.py), as it stood at T
    nsf mcs inspect ID                 one MCS record (a stored prediction, or a record the ledger reads on demand)
    nsf mcs observe on|off             the owner's switch `mcs_observe` (ARCHITECTURE 15)

The four read commands open the individual's file read-only (mode=ro, query_only: resources.shared.read_database, as
`nsf readiness` does): they never migrate or write it, never take the write lock and never move state_version. `nsf
mcs observe` is the only command here that writes: one setting, through store.set_config (the only call of it in
neuroscifi.mcs, ARCHITECTURE 2). Every command prints plain words; --json prints one JSON object instead. Exit status:
0 done; 2 when the individual cannot be read or the id is not held (one line on stderr).
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import sqlite3
import sys
import time

from ..instance import store
from ..instance.errors import InstanceError, NotFound
from ..resources import shared
from . import competence, contracts, ledger, status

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
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"expected a finite time, got {text!r}")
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
            lines.append("  Latest (`nsf mcs inspect ID` shows one):")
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

def _status(db, args, now):
    value = status.section(db, store.resolve_db(args), now, "owner")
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
        except json.JSONDecodeError as error:
            raise _Damaged(f"the stored prediction's {key} is not valid JSON: {error}") from None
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
    return [f"{head} {tail}", ""] + [f"  {k}: {json.dumps(v, sort_keys=True)}" for k, v in sorted(r.items())]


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
    return value, [head, ""] + [f"  {k}: {json.dumps(v, sort_keys=True)}" for k, v in sorted(value.items())]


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


DAMAGED = ("This individual's file holds damaged data that cannot be read ({error}); nothing was shown and nothing "
           "was changed.")


def _is_individual(db) -> bool:
    return bool(shared.table(db, "meta")) and db.execute("SELECT 1 FROM meta WHERE key='birth'").fetchone() is not None


class _Damaged(Exception):
    """A stored record that cannot be parsed (raised only where one is parsed: _records_read, _stored)."""


def _records_read(db):
    """Parse, first and once, the stored records every command here depends on: the birth record and the settings
    (store.birth, store.config). Only a failure of that parse is called damaged data; nothing else is."""
    try:
        store.birth(db)
        store.config(db)
    except (ValueError, TypeError, AttributeError) as error:     # invalid JSON, or JSON of the wrong shape
        raise _Damaged(f"invalid JSON: {error}" if isinstance(error, json.JSONDecodeError) else
                       f"a saved record has the wrong shape: {type(error).__name__}") from None


def _errors(path, run):
    """run() with the failures the other `nsf` commands report as one line (instance.cli.run: exit status 2) reported
    the same way, and damaged stored data (_Damaged) in plain words. Any other exception is an internal error and
    surfaces as one, as in every other `nsf` command (a traceback): it is never called damaged data."""
    try:
        return run()
    except _Damaged as error:
        return _fail(DAMAGED.format(error=error))
    except FileNotFoundError:
        return _fail(f"No instance at {path}; create one with `nsf init --db {path}`")
    except IsADirectoryError as error:
        return _fail(f"is a directory: {error.filename}")
    except shared.NotAFile as error:
        return _fail(str(error))
    except InstanceError as error:
        return _fail(str(error))
    except PermissionError as error:
        return _fail(f"permission denied: {error}")
    except OverflowError as error:
        return _fail(f"number out of range: {error}")
    except json.JSONDecodeError as error:
        return _fail(f"invalid JSON: {error}")
    except sqlite3.Error as error:
        busy = "locked" in str(error) or "busy" in str(error)
        return _fail("instance busy; retry" if busy else f"database error: {error}")


def _reading(handler):
    """handler(db, args, now) -> (value, lines) on a read-only connection to an existing individual."""
    def run(args):
        path = store.resolve_db(args)

        def read():
            with shared.read_database(path) as db:
                if not _is_individual(db):
                    return _fail(_not_an_individual(path))
                _records_read(db)
                value, lines = handler(db, args, time.time())
            return _print(args, value, lines)
        return _errors(path, read)
    return run


def _observe(args):
    path = store.resolve_db(args)
    return _errors(path, lambda: _set_observe(args, path))


def _set_observe(args, path):
    on = args.state == "on"
    with shared.read_database(path) as db:       # look first: a file that is not an individual is never opened to write
        if not _is_individual(db):
            return _fail(_not_an_individual(path))
        _records_read(db)
    db = store.open_existing(path, graph_migration=False)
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


def register(sub):
    p = sub.add_parser("mcs", help="what the Metaplastic Cognitive System has measured (plain words; read only, "
                                   "except `observe`)")
    msub = p.add_subparsers(dest="mcs_command", required=True, metavar="COMMAND")

    def command(name, help_text, handler):
        q = msub.add_parser(name, help=help_text)
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=handler)
        return q

    command("status", "what has been measured so far, the setting, and what is missing", _reading(_status))
    q = command("predictions", "the settled predictions of each family, with scores, intervals and where each "
                               "outcome came from", _reading(_predictions))
    q.add_argument("--family", choices=contracts.WAVE1_FAMILIES, help="one family only")
    q = command("competencies", "the competence registry: per capability, family and kind, from outside outcomes "
                                "only", _reading(_competencies))
    q.add_argument("--as-of", type=as_of, default=None, metavar="T",
                   help="as it stood at T: a date (2026-11-30), a date and time (UTC unless a zone is given), or "
                        "seconds")
    q = command("inspect", "one MCS record by its id (as `nsf mcs predictions` lists them)", _reading(_inspect))
    q.add_argument("id")
    q = command("observe", "turn MCS observation on or off (off by default; it changes nothing NeuroSciFi decides)",
                _observe)
    q.add_argument("state", choices=("on", "off"))


__all__ = ["register"]
