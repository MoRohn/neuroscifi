"""`nsf learning`: the learning cycle's record and the owner's decisions about it (spec RECURSIVE section 12).

  status              learning/status.py build: the setting (at `propose` with the sentence that proposing changes
                      is an experiment), the counts of the record (traces and how they settled, labels, gaps with
                      their causes, experiments, candidates, uses), what waits for you, the estimates, and what the
                      last night that worked on a gap did, in its own recorded words
  explain [id]        learning/explain.py build: five answers about a gap or a candidate (what was going wrong, what
                      evidence led to a change, where it applies, what is still uncertain, what is looked at next),
                      from the records, with their ids
  gaps                the gaps, newest first
  show <id>           one trace (lt_...), gap (lg_...) or candidate (lc_...)
  adopt <candidate>   an eligible candidate becomes the active one (record.activate: compare-and-set, one active at a
                      time, one improvement_ledger row, decided by you). It does not change the executive's rule: a
                      candidate changes decisions only while the rule is learned-v1, which you set with `nsf config
                      --executive-rule learned-v1`; the output says which rule is in force.
  rollback <candidate>
                      the active candidate is rolled back; the reference requests it left open are closed; its parent
                      becomes active again when the parent can be (it was adopted before and nothing invalidated it),
                      with a ledger row of its own ("active again after you rolled back ..."), else none is, and the
                      rules in force decide again. One ledger row for each change, in one transaction.
  pause | resume      `propose` becomes `observe` (the night step stops; decisions are still traced and settled), and
                      back. There is nothing to pause in `off` or `observe`.
  config              shows the settings, or sets --mode, --cost-vector, --settle-sources, --practice,
                      --match-min.

`nsf mcs status` gets one line from here (_with_learning_line): MCS imports nothing of learning. There is no `nsf
learning policy show | hold | revert`: no code path of this version proposes, tries or puts a learning policy in force
(spec 17.1's option (a) has nothing to act on), so status names the one in force only when a row says so.

Every line states a record: "adopted by you", "rolled back", "kept", "not kept". Nothing here says that Neuro got
better at anything; the figures are counts, and an error share from traces is a lower bound (an act nobody refutes
is counted as unrefuted). A gap opened from the scopes' own later readings (spec 19.3) is shown with
diagnose.evidence_sentence, which calls nothing wrong and nothing an error; status counts those labels apart, as
"did not fit; not an error count".
"""

from __future__ import annotations

import dataclasses
import json
import sys
import time

from ..instance import store
from ..instance.errors import InstanceError
from . import config, diagnose, estimate, explain, record
from . import status as owner_view
from . import rule as seam

BY = "owner:cli"
_now = time.time        # the commands' clock (tests set it)
_ADOPTABLE = ("eligible", "rolled_back", "superseded")


class Refused(Exception):
    """A command that cannot do what was asked: one line on stderr, exit 2."""


def status(db, now=None) -> dict:
    """The status record and its lines (learning/status.py build: one record for every surface)."""
    return owner_view.build(db, now)


def _cmd_status(db, args, now):
    shown = status(db, now)
    return shown["out"], shown["lines"]


def _cmd_explain(db, args, now):
    try:
        shown = explain.build(db, args.id, now)
    except explain.Unknown as unknown:
        raise Refused(str(unknown)) from None
    return {k: v for k, v in shown.items() if k != "lines"}, shown["lines"]


def _cmd_gaps(db, args, now):
    rows = db.execute("SELECT id, stratum, cause, status, origin, opened_at FROM learning_gaps "
                      "ORDER BY opened_at DESC, id LIMIT ?", (args.limit,)).fetchall()
    out = [dict(zip(("id", "stratum", "cause", "status", "origin", "opened_at"), r)) for r in rows]
    lines = []
    for g in out:
        lines.append(f"{g['id']}  {g['stratum']}  {g['cause']}  {g['status']}"
                     + ("  (planted)" if g["origin"] == "planted" else ""))
        if diagnose.evidence_sentence(g["cause"]):
            lines.append("  " + diagnose.evidence_sentence(g["cause"]))
    lines = lines or ["No gap is open."]
    return {"gaps": out}, lines


_SHOWN = {"lt_": ("learning_traces", "trace"), "lg_": ("learning_gaps", "gap"),
          "lc_": ("learning_candidates", "candidate")}


def _cmd_show(db, args, now):
    table, what = _SHOWN.get(args.id[:3], (None, None))
    if table is None:
        raise Refused(f"{args.id} is not the id of a trace (lt_...), a gap (lg_...) or a candidate (lc_...).")
    cursor = db.execute(f"SELECT * FROM {table} WHERE id=?", (args.id,))
    row = cursor.fetchone()
    if row is None:
        raise Refused(f"There is no {what} {args.id}.")
    out = dict(zip((c[0] for c in cursor.description), row))
    for key in ("features", "allowed", "lineage", "payload", "training", "test", "reconsider", "next_values"):
        if isinstance(out.get(key), str):
            out[key] = json.loads(out[key])
    if what == "trace":
        out["scopes"] = [dict(zip(("scope_digest", "scope_kind", "stratum", "probability", "outcome", "source"), r))
                         for r in db.execute("SELECT scope_digest, scope_kind, stratum, probability, outcome, "
                                             "outcome_source FROM learning_trace_scopes WHERE trace_id=? "
                                             "ORDER BY scope_digest", (args.id,))]
        use = db.execute("SELECT rules_action FROM learning_uses WHERE trace_id=?", (args.id,)).fetchone()
        out["rules_action"] = use[0] if use else out["action"]
    if what == "gap":
        figures = record.gap_figures(json.dumps(out["next_values"]) if out.get("next_values") is not None else None)
        if figures is not None:         # the figures of the gap's own branch, by name, in place of the list
            from . import hypotheses
            evidence = diagnose.evidence_sentence(out["cause"]) is not None
            out["figures"] = {k: v for k, v in figures.items() if (k in estimate.EVIDENCE_FIGURES) == evidence
                              and k not in hypotheses.REASONS}
            held = [k for k in hypotheses.REASONS if figures.get(k)]
            if held:                    # closed by an explanation without a shape: its odds, and why in plain words
                out["figures"] |= {k: figures[k] for k in held}
                out["closed_because"] = hypotheses.reason(held[0])
            del out["next_values"]
        if diagnose.evidence_sentence(out["cause"]):
            out["says"] = diagnose.evidence_sentence(out["cause"])
    lines = [f"{what} {args.id}"] + [f"  {k}: {json.dumps(v, sort_keys=True)}" for k, v in out.items() if k != "id"]
    return out, lines


def _rule_line(db):
    current = store.config(db).executive_rule
    if current == "learned-v1":
        return "The executive's rule is learned-v1: it decides with the active candidate."
    return (f"The executive's rule is {current}: the candidate changes no decision until you set "
            "`nsf config --executive-rule learned-v1`.")


def _cmd_adopt(db, args, now):
    try:
        seam.candidate_policy(db, args.candidate)
    except seam.Damaged as exc:
        raise Refused(f"Candidate {args.candidate} cannot be used by learned-v1 ({exc}); nothing was adopted.") \
            from None
    done = record.activate(db, args.candidate, now)
    lines = [f"Candidate {args.candidate}: adopted by you."]
    if done["superseded"]:
        lines.append(f"Candidate {done['superseded']} is no longer active (superseded).")
    return done | {"executive_rule": store.config(db).executive_rule}, lines + [_rule_line(db)]


def _cmd_rollback(db, args, now):
    with store.write(db):
        row = db.execute("SELECT parent_id FROM learning_candidates WHERE id=?", (args.candidate,)).fetchone()
        done = record.rollback(db, args.candidate, now)
        parent = row[0] if row else None
        restored = None
        if parent is not None:
            state = db.execute("SELECT state FROM learning_candidates WHERE id=?", (parent,)).fetchone()
            if state is not None and state[0] in _ADOPTABLE:
                record.activate(db, parent, now, restored_from=args.candidate)
                restored = parent
    lines = [f"Candidate {args.candidate}: rolled back."]
    if done["closed"]:
        lines.append(f"Its open reference request{'s' if len(done['closed']) > 1 else ''} "
                     + ", ".join(f"#{pid}" for pid in done["closed"]) + " closed.")
    lines.append(f"Candidate {restored}, its parent, is active again." if restored else
                 "No candidate is active: the rules in force decide.")
    return done | {"active": restored}, lines


def _set_mode(db, now, frm, to, verb):
    cfg = config.load(db).config
    if cfg.mode != frm:
        raise Refused(f"Learning is {cfg.mode}: there is nothing to {verb} (only {frm} can be).")
    config.save(db, _replace(cfg, mode=to), now, by=BY)
    return {"mode": to}


def _replace(cfg, **changes):
    """The settings with `changes` applied; every other field is carried over, whatever fields the settings have."""
    fields = {f.name: getattr(cfg, f.name) for f in dataclasses.fields(cfg)}
    fields["night"], fields["caps"] = dict(cfg.night), dict(cfg.caps)
    return config.LearningConfig(**(fields | changes))


def _cmd_pause(db, args, now):
    out = _set_mode(db, now, "propose", "observe", "pause")
    return out, ["Learning is paused: the night step stops; decisions are still traced and settled (observe)."]


def _cmd_resume(db, args, now):
    out = _set_mode(db, now, "observe", "propose", "resume")
    return out, ["Learning goes on: the night step runs again (propose).", owner_view.PROPOSE_SENTENCE]


def _cmd_config(db, args, now):
    changes = {k: v for k, v in (("mode", args.mode), ("cost_vector", args.cost_vector),
                                 ("settle_sources", args.settle_sources), ("practice", args.practice),
                                 ("match_min", args.match_min))
               if v is not None}
    loaded = config.load(db)
    if changes:
        loaded = config.save(db, _replace(loaded.config, **changes), now, by=BY)
    cfg = loaded.config
    out = {"mode": cfg.mode, "cost_vector": cfg.cost_vector, "settle_sources": cfg.settle_sources,
           "practice": cfg.practice, "match_min": cfg.match_min, "adapter": cfg.adapter, "night": dict(cfg.night), "caps": dict(cfg.caps), "problem": loaded.problem,
           "set_by": loaded.set_by, "set_at": loaded.set_at}
    lines = [("Saved. " if changes else "") + f"Learning: {cfg.mode}; costs {cfg.cost_vector}; act outcomes settled "
             f"by {cfg.settle_sources}."]
    if changes.get("mode") == "propose" and cfg.mode == "propose":
        lines.append(owner_view.PROPOSE_SENTENCE)
    if cfg.practice != config.PRACTICES[0]:
        lines.append(f"The night's search practises on {cfg.practice} situations, not the gap's own.")
    if cfg.match_min != config.MATCH_MIN:
        lines.append(f"Practice is matched once {cfg.match_min} of your decisions are traced.")
    if loaded.problem:
        lines.append(f"The saved setting could not be read ({loaded.problem}); the defaults (off) are in force.")
    return out, lines


def _handler(command):
    def run(args):
        try:
            db = store.open_existing(store.resolve_db(args), graph_migration=False)
        except InstanceError as error:
            print(f"nsf learning: {error}", file=sys.stderr)
            return 2
        try:
            out, lines = command(db, args, _now())
        except (Refused, InstanceError) as refused:
            print(f"nsf learning {args.learning_command}: {refused}", file=sys.stderr)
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
    p = sub.add_parser("learning", help="learning: what Neuro recorded about its decisions, and your decisions about "
                                        "the changes it proposes (off by default)")
    lsub = p.add_subparsers(dest="learning_command", required=True, metavar="COMMAND")

    def command(name, help_text, handler):
        q = lsub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(handler))
        return q

    command("status", "the setting, the counts of the record, the gaps and what the last night did", _cmd_status)
    q = command("explain", "why a gap was opened or a candidate built, from the records with their ids", _cmd_explain)
    q.add_argument("id", nargs="?", default=None,
                   help="a gap (lg_...) or a candidate (lc_...); default: the active candidate, else the latest gap")
    q = command("gaps", "the gaps, newest first", _cmd_gaps)
    q.add_argument("--limit", type=int, default=50, metavar="N", help="at most N gaps (default 50)")
    q = command("show", "one trace, gap or candidate", _cmd_show)
    q.add_argument("id", help="its id (lt_..., lg_... or lc_...)")
    q = command("adopt", "make an eligible candidate the active one (decided by you)", _cmd_adopt)
    q.add_argument("candidate", help="the candidate's id (lc_...)")
    q = command("rollback", "roll back the active candidate (its parent, if any, is active again)", _cmd_rollback)
    q.add_argument("candidate", help="the candidate's id (lc_...)")
    command("pause", "stop the night step (propose becomes observe)", _cmd_pause)
    command("resume", "let the night step run again (observe becomes propose)", _cmd_resume)
    q = command("config", "show or set the learning settings", _cmd_config)
    q.add_argument("--mode", choices=config.MODES, help="off, observe or propose")
    q.add_argument("--cost-vector", choices=tuple(config.COST_VECTORS), help="the costs in force (V1, V2, V3)")
    q.add_argument("--settle-sources", choices=config.SETTLE_SOURCES,
                   help="what settles an act's outcome: owner (default) or owner+reference")
    q.add_argument("--practice", choices=config.PRACTICES,
                   help="what the night's search practises on: own (default, the gap's own situations) or generic")
    q.add_argument("--match-min", type=int, metavar="N",
                   help=f"traced decisions practice is matched on, at least ({config.MATCH_MIN_LEAST} to "
                        f"{config.MATCH_MIN_MOST}; default {config.MATCH_MIN})")
    _with_learning_line(sub)


def _mcs_line(path):
    """The learning line for `nsf mcs status`, read through a read-only connection as that command reads; None at
    `off`, and None when it cannot be read (a learning failure never takes MCS's status down)."""
    from ..resources import shared

    try:
        with shared.read_database(path) as db:
            return owner_view.mcs_line(db)
    except Exception:           # noqa: BLE001 - the line is left out; MCS's own status stands as printed
        return None


def _with_learning_line(sub):
    """`nsf mcs status` prints one line about learning after MCS's own (spec RECURSIVE 12, 15.11): "Learning: n gaps
    open, m changes adopted by you; see `nsf learning status`", absent at `off`. MCS imports nothing of learning
    (tests/mcs/test_boundaries.py), so the line is added here, where the command line is composed: this package's
    register() runs after MCS's (cli.COMMAND_MODULES) and wraps the handler of `nsf mcs status`; with --json, or when
    MCS's command fails, its output is what it was."""
    import argparse

    mcs = sub.choices.get("mcs")
    commands = None if mcs is None else next(
        (a for a in mcs._actions if isinstance(a, argparse._SubParsersAction)), None)
    target = None if commands is None else commands.choices.get("status")
    if target is None:
        return
    inner = target.get_default("handler")

    def run(args):
        code = inner(args)
        if code == 0 and not args.json:
            line = _mcs_line(store.resolve_db(args))
            if line:
                print(line)
        return code
    target.set_defaults(handler=run)


__all__ = ["register", "status"]
