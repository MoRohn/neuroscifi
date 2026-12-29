"""`nsf nervous skills | skill ID | promote ID | demote ID | retire ID | rollback ID` (NERVOUS SPEC 11.4, 19; lane
N9), registered by nervous/cli.py through `register(nsub, command)`.

- `skills`: every skill, newest first, in plain words: what it does, where, its state, its trials and its uses.
- `skill ID`: its steps (what each acts on, how, at what risk, and what is checked after), its parameters (taken
  from each task's plan), its sources, its trials and the figures measured on its uses and on the tasks it was drawn
  from (numbers as recorded, side by side; nothing here says either is better).
- `promote ID` (eligible -> active: the owner's adoption, one ledger row), `demote ID` (active -> rolled back),
  `rollback ID` (active -> rolled back, the previous version back in use), `retire ID`: the owner's commands.

Every sentence is a plain literal rendered by `agent_words.words`, its UPPERCASE words filled after; none claims an
improvement. A refusal raises nervous/cli.py's `Refused` (one line, exit 2).
"""

from __future__ import annotations

import re

from ..agent_words import words
from ..instance.errors import Conflict, NotFound
from . import record, skills, vocab

HEAD = "Skills learned on your machine from tasks that were checked: COUNT."
NONE = ("No skills yet. A skill is drawn from at least three tasks of the same kind, each checked on an independent "
        "reading of the place.")
ROW = "ID (version VERSION): VERBS in PLACE. STATE."
TRIALS = "Trials: PASSED of COUNT passed (lower bound LOWER; NEEDED trials are given)."
REPLAY_ONLY = "Checked by replay only: this kind of place cannot be copied for a trial."
TRIVIAL = "Its checks already held before anything ran, so it can never be used."
USES = "Uses as a reflex: PASSED checked, FAILED failed."
STEP = "STEP. VERB: HOW TARGET (LEVEL OPERATION, RISK). Then checked: CHECKS."
PARAM = "NAME (KIND): the plan's KEY of intention INDEX."
PRE = "Checked before it starts: CHECKS."
POST = "Checked at the end: CHECKS."
SOURCES = "Drawn from COUNT tasks (EPISODES); held back for its trials: HELD."
FORGOTTEN = "Its steps were cleared when a task it was drawn from was forgotten."
MEASURED = ("Measured on its uses (COUNT): MODEL calls to the model, TOKENS tokens, SECONDS seconds on average. "
            "On the tasks it was drawn from (SOURCES): SMODEL, STOKENS, SSECONDS.")
PROMOTED = "Skill ID is now in use (version VERSION)."
REPLACED = "Version OLD of it is no longer used."
DEMOTED = "Skill ID is no longer used."
ROLLED_BACK = "Skill ID was rolled back."
RESTORED = "Version OLD is in use again."
NO_EARLIER = "There is no earlier version to return to."
RETIRED = "Skill ID is retired."
STATES = {"proposed": "proposed, waiting for its trials",
          "eligible": "passed its trials; adopt it with: nsf nervous promote ID",
          "active": "in use", "retired": "retired (REASON)", "rolled_back": "rolled back (REASON)",
          "superseded": "replaced by a newer version", "quarantined": "set aside, not in use (REASON)"}
REASONS = {"trial_failed": "it did not pass its trials", "regression_failed": "it broke another skill's checks",
           "owner": "by you", "live_failure": "it failed when used", "source_forgotten": "a task it came from was "
           "forgotten", "decayed": "unused for long", "superseded_by_version": "a newer version",
           "restored_by_rollback":
           "an earlier version returned", "induced": "new", "trials_passed": "trials passed", "validated": "validated",
           "dependency": "a skill it is built from changed", "review": "after a review", "restore": "it did not pass the "
           "checks of a restored copy", "revalidated": "validated again", "consolidated": "another skill does the same",
           "obsolete": "no longer of use", "recovered": "proposed again"}
_ROW_KEYS = ("id", "lineage", "version", "state", "reason", "environment", "verbs", "support", "trials_passed",
             "trials_failed", "regressions_failed", "live_passed", "live_failed", "live_streak_failed", "lower",
             "evidence", "ledger_id", "created_at", "state_at")


def _refused(error):
    from .cli import Refused
    return Refused(str(error))


def _fill(template: str, **values) -> str:
    """The rendered template with its UPPERCASE words filled in one pass (a value is never read again)."""
    if not values:
        return words(template)
    keys = re.compile(r"\b(" + "|".join(sorted(map(re.escape, values), key=len, reverse=True)) + r")\b")
    return keys.sub(lambda m: str(values[m.group(1)]), words(template))


def _line(row: dict) -> str:
    template = ROW.replace("STATE", STATES[row["state"]])
    return _fill(template, ID=row["id"], VERSION=row["version"], VERBS=", ".join(row["verbs"]),
                 PLACE=row["environment"], REASON=REASONS[row["reason"]])


def _lines(row: dict) -> list[str]:
    out = [_line(row)]
    n = row["trials_passed"] + row["trials_failed"]
    evidence = row["evidence"] or {}
    if n:
        out.append(_fill(TRIALS, PASSED=row["trials_passed"], COUNT=n, LOWER=f"{row['lower'] or 0.0:.2f}",
                         NEEDED=evidence.get("needed", n)))
    if evidence.get("replay_only"):
        out.append(words(REPLAY_ONLY))
    if evidence.get("trivial"):
        out.append(words(TRIVIAL))
    if row["live_passed"] or row["live_failed"]:
        out.append(_fill(USES, PASSED=row["live_passed"], FAILED=row["live_failed"]))
    return out


def _shown(row: dict) -> dict:
    return {k: row[k] for k in _ROW_KEYS}


def _cmd_skills(db, args, now):
    every = record.skills(db) if record.present(db, "nervous_skills") else []
    lines = [_fill(HEAD, COUNT=len(every))] if every else [words(NONE)]
    for row in every:
        lines += _lines(row)
    return {"skills": [_shown(r) for r in every]}, lines


def _row(db, ident):
    record.check_id(ident, "skill", "the skill")
    row = record.skill(db, ident)
    if row is None:
        raise _refused(f"no skill {ident}")
    return row


def _checks(preds) -> str:
    return "; ".join(_predicate(p) for p in preds) or "nothing"


def _predicate(p: dict) -> str:
    target = p.get("target")
    if isinstance(target, dict):
        where = target.get("role", "") + (f" {target['name']!r}" if "name" in target else "")
        rest = {k: v for k, v in p.items() if k not in ("p", "target")}
        return f"{p['p']} {where}" + "".join(f" {k}={v!r}" for k, v in sorted(rest.items()))
    return p["p"] + "".join(f" {k}={v!r}" for k, v in sorted(p.items()) if k != "p")


def _figures(db, where: str, params) -> tuple:
    return db.execute(f"SELECT count(*), avg(model_calls), avg(tokens), avg(seconds) FROM nervous_episodes "
                      f"WHERE {where}", params).fetchone()


def _mean(value) -> str:
    return "-" if value is None else f"{value:.1f}"


def _cmd_skill(db, args, now):
    row = _row(db, args.id)
    lines = _lines(row)
    body = row["body"]
    if body is None:
        lines.append(words(FORGOTTEN))
    else:
        for n, step in enumerate(body["steps"], 1):
            target = step["target"]
            shown = "nothing named" if target is None else \
                f"the {target['role']}" + (f" named {target['name']!r}" if "name" in target else "")
            lines.append(_fill(STEP, STEP=n, VERB=step["verb"], HOW=step["how"], TARGET=shown, LEVEL=step["level"],
                               OPERATION=step["op"], RISK=vocab.RISK_WORDS[vocab.OP_BASE_RISK[step["op"]]],
                               CHECKS=_checks(step["expect"])))
        for p in body["params"]:
            lines.append(_fill(PARAM, NAME=p["name"], KIND=p["type"], KEY=repr(p["key"]), INDEX=p["i"]))
        lines.append(_fill(PRE, CHECKS=_checks(body["pre"])))
        lines.append(_fill(POST, CHECKS=_checks(body["post"])))
        lines.append(_fill(SOURCES, COUNT=len(body["sources"]), EPISODES=", ".join(body["sources"]),
                           HELD=", ".join(body["held"]) or "none"))
    used = _figures(db, "skill_id=? AND reflex=1", (row["id"],))
    sources = body["sources"] if body is not None else record.skill_sources(db, row["id"])
    drawn = _figures(db, f"id IN ({','.join('?' * len(sources))})", sources) if sources else (0, None, None, None)
    if used[0]:
        lines.append(_fill(MEASURED, COUNT=used[0], MODEL=_mean(used[1]), TOKENS=_mean(used[2]),
                           SECONDS=_mean(used[3]), SOURCES=drawn[0], SMODEL=_mean(drawn[1]),
                           STOKENS=_mean(drawn[2]), SSECONDS=_mean(drawn[3])))
    keys = ("count", "model_calls", "tokens", "seconds")
    out = {"skill": _shown(row), "body": body, "trials": record.trials(db, row["id"]),
           "uses": dict(zip(keys, used)), "sources": dict(zip(keys, drawn))}
    return out, lines


def _owner(action):
    def command(db, args, now):
        row = _row(db, args.id)
        try:
            out = action(db, row, now)
        except (Conflict, NotFound) as error:
            raise _refused(error) from None
        return out
    return command


def _promote(db, row, now):
    out = skills.promote(db, row["id"], now, by="owner")
    lines = [_fill(PROMOTED, ID=row["id"], VERSION=row["version"])]
    if out["superseded"]:
        lines.append(_fill(REPLACED, OLD=record.skill(db, out["superseded"])["version"]))
    return out, lines


def _demote(db, row, now):
    return skills.demote(db, row["id"], now, reason="owner"), [_fill(DEMOTED, ID=row["id"])]


def _rollback(db, row, now):
    out = skills.rollback(db, row["id"], now)
    back = record.skill(db, out["restored"]) if out["restored"] else None
    lines = [_fill(ROLLED_BACK, ID=row["id"]),
             _fill(RESTORED, OLD=back["version"]) if back else words(NO_EARLIER)]
    return out, lines


def _retire(db, row, now):
    return skills.retire(db, row["id"], now), [_fill(RETIRED, ID=row["id"])]


def register(nsub, command) -> None:
    """The subcommands of this module (see the module docstring)."""
    command(nsub, "skills", "the skills learned on your machine, and their state", _cmd_skills)
    q = command(nsub, "skill", "one skill: its steps, its checks and what was measured", _cmd_skill)
    q.add_argument("id")
    for name, help_text, action in (("promote", "put an eligible skill in use", _promote),
                                    ("demote", "stop using a skill", _demote),
                                    ("rollback", "stop using a skill and return to its previous version", _rollback),
                                    ("retire", "retire a skill for good", _retire)):
        q = command(nsub, name, help_text, _owner(action))
        q.add_argument("id")


__all__ = ["register"]
