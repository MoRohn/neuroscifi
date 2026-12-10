"""`nsf learning`: the learning cycle's record and the owner's decisions about it (spec RECURSIVE section 12).

  status              the setting, the active candidate, and counts of the record (traces and how they settled,
                      gaps, candidates, uses)
  gaps                the gaps, newest first
  show <id>           one trace (lt_...), gap (lg_...) or candidate (lc_...)
  adopt <candidate>   an eligible candidate becomes the active one (record.activate: compare-and-set, one active at a
                      time, one improvement_ledger row, decided by you). It does not change the executive's rule: a
                      candidate changes decisions only while the rule is learned-v1, which you set with `nsf config
                      --executive-rule learned-v1`; the output says which rule is in force.
  rollback <candidate>
                      the active candidate is rolled back; its parent becomes active again when the parent can be
                      (it was adopted before and nothing invalidated it), else none is, and the rules in force decide
                      again. One ledger row for each change, in one transaction.
  pause | resume      `propose` becomes `observe` (the night step stops; decisions are still traced and settled), and
                      back. There is nothing to pause in `off` or `observe`.
  config              shows the settings, or sets --mode, --cost-vector, --settle-sources, --practice,
                      --match-min.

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
from . import config, diagnose, estimate, record
from . import rule as seam

BY = "owner:cli"
_now = time.time        # the commands' clock (tests set it)
_ADOPTABLE = ("eligible", "rolled_back", "superseded")


class Refused(Exception):
    """A command that cannot do what was asked: one line on stderr, exit 2."""


def _count(db, sql, params=()):
    return db.execute(sql, params).fetchone()[0]


def _by(db, sql):
    return dict(db.execute(sql).fetchall())


def status(db) -> dict:
    loaded = config.load(db)
    cfg = loaded.config
    active = record.active(db)
    out = {"mode": cfg.mode, "cost_vector": cfg.cost_vector, "settle_sources": cfg.settle_sources,
           "problem": loaded.problem, "executive_rule": store.config(db).executive_rule, "active": active,
           "traces": _count(db, "SELECT count(*) FROM learning_traces"),
           "traces_settled": _count(db, "SELECT count(*) FROM learning_traces WHERE settled_at IS NOT NULL"),
           "outcomes": _by(db, "SELECT outcome, count(*) FROM learning_traces WHERE outcome IS NOT NULL "
                               "GROUP BY outcome"),
           "scope_outcomes": _by(db, "SELECT coalesce(outcome, 'open'), count(*) FROM learning_trace_scopes "
                                     "GROUP BY 1"),
           "gaps": _by(db, "SELECT status, count(*) FROM learning_gaps GROUP BY status"),
           "candidates": _by(db, "SELECT state, count(*) FROM learning_candidates GROUP BY state"),
           "uses": _count(db, "SELECT count(*) FROM learning_uses"),
           "labels": _by(db, "SELECT label, count(*) FROM learning_trace_scopes WHERE label IS NOT NULL "
                             "GROUP BY label")}
    lines = [f"Learning is {cfg.mode}" + (f" (the saved setting could not be read: {loaded.problem})"
                                          if loaded.problem else "") + "."]
    lines.append(f"Outcomes of acts are settled by: {cfg.settle_sources}. Costs in force: {cfg.cost_vector}.")
    if active:
        lines.append(f"Active candidate: {active}. The executive's rule is {out['executive_rule']}"
                     + ("." if out["executive_rule"] == "learned-v1" else
                        "; the candidate changes no decision until you set it to learned-v1."))
    else:
        lines.append(f"No candidate is active. The executive's rule is {out['executive_rule']}.")
    scopes = out["scope_outcomes"]
    wrong, unrefuted = scopes.get("wrong", 0), scopes.get("unrefuted", 0)
    lines.append(f"Decisions traced: {out['traces']} ({out['traces_settled']} closed).")
    lines.append(f"Act outcomes: {wrong} wrong, {unrefuted} unrefuted, {scopes.get('open', 0)} still open"
                 + (f"; wrong among settled: {wrong / (wrong + unrefuted):.3f}, a lower bound of the share of wrong "
                    "acts" if wrong + unrefuted else "") + ".")
    if out["outcomes"]:
        lines.append("Questions and requests: " + ", ".join(f"{n} {word}" for word, n in sorted(out["outcomes"].items()))
                     + ".")
    labelled = sum(out["labels"].values())
    if labelled:
        lines.append(f"Later readings: {labelled} act scope{'s' if labelled != 1 else ''} labelled, "
                     f"{out['labels'].get('suspect', 0)} {estimate.LATER_READINGS_READ}.")
    lines.append("Gaps: " + (", ".join(f"{n} {word}" for word, n in sorted(out["gaps"].items())) or "none") + ".")
    lines.append("Candidates: " + (", ".join(f"{n} {word}" for word, n in sorted(out["candidates"].items()))
                                   or "none") + f". Decisions a candidate changed: {out['uses']}.")
    return {"out": out, "lines": lines}


def _cmd_status(db, args, now):
    shown = status(db)
    return shown["out"], shown["lines"]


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
                record.activate(db, parent, now)
                restored = parent
    lines = [f"Candidate {args.candidate}: rolled back."]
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
    return out, ["Learning goes on: the night step runs again (propose)."]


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

    command("status", "the setting, the active candidate and the counts of the record", _cmd_status)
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


__all__ = ["register", "status"]
