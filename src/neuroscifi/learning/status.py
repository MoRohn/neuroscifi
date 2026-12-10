"""What the owner can read of the learning cycle: one record, read from the learning tables as they stand, that every
surface shows (spec RECURSIVE 12, 15.5 R12, 20.9; RECURSIVE R8-A).

build(db, now) is `nsf learning status`: the setting (and, at `propose`, PROPOSE_SENTENCE, fixed text: proposing changes
is an experiment that has not yet produced a change that passed its own checks); the traces kept and closed, the act
outcomes by word and the questions' and requests' outcomes; the labels from later readings, apart ("did not fit; not an
error count"); the gaps by state, and each gap not yet settled with its cause in plain words; the experiments run (the
night step's own bookkeeping rows apart); the candidates by state, the active one with its gap; the decisions a
candidate changed (their count and the last five, with ids); the learning policy in force (none in this version: no
code path puts one in force); what waits for the owner (a candidate that passed its own practice test, to adopt or not);
the estimates of learning/estimate.py per stratum, whose share of wrong outcomes is a lower bound; and the last night
that worked on a gap: what it did, in the product's own recorded words, read from that night's rows (their `ran`,
`stage`, `stopped`, the failed fidelity checks, the waiting row) and never recomputed, with the budget it spent.

After spec 20.9 the usual record is one with gaps and no candidate: practice matched to the individual never passed
its fidelity check, so nothing is searched, tested or adopted. That is the normal case here, not an edge: every line
reads well with no candidate and no experiment.

mcs_line(db) is the one line `nsf mcs status` shows beside MCS's figures (learning/cli.py adds it where that command's
output is printed; mcs/ imports nothing of learning/), None at `off`.

Nothing here writes, and no sentence is generated: each is a fixed template filled with counts, fixed words and ids.
No sentence says that anything got better: the figures are counts, and an error share from traces is a lower bound.
"""

from __future__ import annotations

from datetime import datetime
import json
import time

from ..instance import schema, store
from . import config, estimate, record

# Spec 20.9 (i): what the owner is told while learning is at `propose` (fixed text, the owner's instruction of 2026-12-10).
PROPOSE_SENTENCE = ("Proposing changes is an experiment: in testing it has not yet produced a change that passed its own "
                    "checks. Your Neuro agent keeps its current rules unless you adopt a change yourself.")
# A gap not yet settled: open, being worked on, or with a candidate (schema.LEARNING_GAP_SETTLED are the others).
OPEN = tuple(s for s in schema.LEARNING_GAP_STATUSES if s not in schema.LEARNING_GAP_SETTLED)
# The causes in plain words (learning/diagnose.py's tests, said for the owner).
CAUSE_WORDS = {
    "change_building": "the decisions were made while a change seemed to be building up",
    "few_readings": "the decisions were made when few readings had come in since the last settled act",
    "missing_information": "what would have told right from wrong was not there when your Neuro agent acted",
    "mistaken_belief": "the acts carried over what an earlier setup had shown",
    "retrieval_failure": "an earlier setup that matched was not used",
    "poor_decision": "the information was there and another allowed action scored higher on what was recorded",
    "tool_failure": "the reference requested before these acts closed with no reading",
    "environment_change": "the world changed too soon before the acts for any check to see it",
    "unreliable_evaluation": "your answers about these changes contradict each other",
    "undetermined": "no cause could be told from the records",
}
# The regions of spec 15.9 and the kinds of scope, for a stratum in plain words.
REGION_WORDS = {"a": "while a change was suspected but unclear", "b": "while the mechanism was not yet identified",
                "c": "about an unclear partner", "d": "while a change signal stayed below the threshold",
                "d_prime": "with no change signal"}
KIND_WORDS = {"camera": "camera", "word": "partner", "mechanism": "mechanism"}
# The fidelity checks of spec 20.4 (practice.fidelity), each by its number and in plain words.
FIDELITY_WORDS = {1: "practice reaches too few of your situations",
                  2: "practice acts or asks for a reference at another rate than your Neuro agent",
                  3: "later readings fit differently in practice than in your record",
                  4: "practice situations look different from yours"}
# What a night's row says it did, by its `stopped` word (learning/cycle.py); practice_unmatched and the explanations
# held have sentences of their own (night_sentences).
STOPPED_WORDS = {
    "search_limit": "the gap was searched on its last allowed night with no change kept; it waits for new outcomes",
    "gap_moved": "the gap moved while the night worked on it (a forget, or your decision); the night stopped there",
    "parent_changed": "the rules in force changed while the night worked; nothing was proposed",
    "interrupted": "the test was interrupted from outside; the candidate waits to be tested again",
    "test_lost": "the test left no result; the candidate was not kept",
}
TESTED_WORDS = {"as_predicted": "A candidate passed its own practice test; it waits for you",
                "not_as_predicted": "A candidate did not pass its own practice test",
                "not_run": "A candidate's test did not complete; it was not kept"}
NOTHING_WAITS = "Waiting for you: nothing."
LAST_USES = 5
GAPS_SHOWN = 5


def stratum_words(stratum) -> str:
    region, kind = stratum.split(".")
    return f"{KIND_WORDS[kind]} decisions {REGION_WORDS[region]}"


def when(db, at) -> str:
    """A time in Sleep's zone (the owner's), to the minute."""
    from . import cycle

    try:
        zone = cycle._zone(db)
    except Exception:           # noqa: BLE001 - an unreadable sleep setting: the host's zone
        zone = None
    return datetime.fromtimestamp(at, zone).strftime("%Y-%m-%d %H:%M")


def checks_words(failed) -> str:
    return "; ".join(f"F{k}: {FIDELITY_WORDS.get(k, 'a check')}" for k in failed)


def night_sentences(rows, match_min) -> list:
    """What one night did, in the product's own recorded words: `rows` its learning_experiments rows of one cycle as
    (result dict, result_word, cost dict, gap id), in sub-step order. Read from the rows only."""
    from . import cycle, hypotheses

    out = []
    for result, word, cost, gap in rows:
        ran, stage, stopped = result.get("ran"), result.get("stage"), result.get("stopped")
        if stopped == "practice_unmatched":
            said = cycle.unmatched_sentence(result, match_min)
            if "fidelity" in result:
                said += f" The checks that failed: {checks_words(result['fidelity'])}."
                if not (cost or {}).get("decisions"):      # the gate's own row spent the pool lives; this one waits
                    said += (f" Waiting: {result.get('n', 0)} of {match_min} new decisions recorded since the "
                             "check failed.")
            out.append(said)
        elif stopped in hypotheses.REASONS:
            out.append(f"Gap {gap} was closed: an explanation that proposes no change was held "
                       f"({stopped}); it waits for new outcomes.")
        elif stopped in STOPPED_WORDS:
            out.append(f"Gap {gap}: {STOPPED_WORDS[stopped]}.")
        elif ran == "detect":
            out.append(f"Gap {gap} was taken up" + (" again where an earlier night left it." if stage in
                                                    ("slice", "test") else "."))
        elif ran == "test":
            out.append(TESTED_WORDS.get(word, TESTED_WORDS["not_run"]) + ".")
        elif ran in ("sets", "slice"):
            out.append({"slice": "A search in practice went on.", "test": "A search in practice found a change; it "
                        "waits for its test.", "done": "A search in practice ended with no change to test."}
                       .get(stage, "A search in practice went on."))
    return out


def last_night(db) -> dict | None:
    """The last night whose learning step worked on a gap: its cycle, gaps, rows and sentences, and its budget spent;
    None when no night has (or the storage limits removed its rows)."""
    from . import cycle

    row = db.execute("SELECT e.cycle_id, c.window_start FROM learning_experiments e JOIN sleep_cycles c ON "
                     "c.id = e.cycle_id WHERE e.cycle_id IS NOT NULL ORDER BY c.window_start DESC, e.created_at DESC "
                     "LIMIT 1").fetchone()
    if row is None:
        return None
    cycle_id, start = row
    rows = [(json.loads(r), w, json.loads(c) if c else {}, g) for r, w, c, g in db.execute(
        "SELECT result, result_word, cost, gap_id FROM learning_experiments WHERE cycle_id=? ORDER BY substep",
        (cycle_id,))]
    match_min = config.load(db).config.match_min
    budget = json.loads(db.execute("SELECT budget FROM learning_experiments WHERE cycle_id=? ORDER BY substep DESC "
                                   "LIMIT 1", (cycle_id,)).fetchone()[0])
    return {"cycle": cycle_id, "window_start": start, "gaps": list(dict.fromkeys(g for *_, g in rows)),
            "rows": [{"ran": r.get("ran"), "stage": r.get("stage"), "stopped": r.get("stopped"),
                      "fidelity": r.get("fidelity"), "n": r.get("n"), "word": w, "decisions": c.get("decisions", 0)}
                     for r, w, c, _ in rows],
            "says": night_sentences(rows, match_min), "spent": cycle.spent(db, cycle_id), "budget": budget}


def _count(db, sql, params=()):
    return db.execute(sql, params).fetchone()[0]


def _by(db, sql):
    return dict(db.execute(sql).fetchall())


def _estimates(db, now) -> list:
    """estimate.estimate's strata that hold anything, each with its plain sentence, its share of wrong outcomes (a
    lower bound) and its later readings (not an error count)."""
    out = []
    for item in estimate.estimate(db, now)["strata"]:
        later = item["later_readings"]
        if not item["settled"] and not later["labelled"]:
            continue
        out.append({"stratum": item["stratum"], "settled": item["settled"], "wrong": item["wrong"],
                    "unrefuted": item["unrefuted"], "error_share": item.get("error_share"), "says": item["says"],
                    "later_readings": {k: later[k] for k in ("labelled", "suspect", "reads_as")}})
    return out


def build(db, now=None) -> dict:
    """The status record and its lines (module doc): {"out": the record, "lines": plain sentences}."""
    now = time.time() if now is None else now
    loaded = config.load(db)
    cfg = loaded.config
    active = record.active(db)
    gaps = [dict(zip(("id", "stratum", "cause", "status", "next_word", "opened_at"), r)) for r in db.execute(
        f"SELECT id, stratum, cause, status, next_word, opened_at FROM learning_gaps WHERE status IN "
        f"({','.join('?' * len(OPEN))}) ORDER BY opened_at DESC, id", OPEN)]
    uses = [dict(zip(("decision_id", "candidate_id", "trace_id", "rules_action", "taken_action", "at"), r))
            for r in db.execute("SELECT decision_id, candidate_id, trace_id, rules_action, taken_action, at FROM "
                                "learning_uses ORDER BY at DESC, decision_id DESC LIMIT ?", (LAST_USES,))]
    policy = db.execute("SELECT id, generation, origin, decided_by FROM learning_policies WHERE state='active'"
                        ).fetchone()
    waiting = [dict(zip(("id", "gap_id"), r)) for r in db.execute(
        "SELECT id, gap_id FROM learning_candidates WHERE state='eligible' ORDER BY updated_at, id")]
    out = {"mode": cfg.mode, "cost_vector": cfg.cost_vector, "settle_sources": cfg.settle_sources,
           "practice": cfg.practice, "match_min": cfg.match_min, "problem": loaded.problem,
           "experiment_sentence": PROPOSE_SENTENCE if cfg.mode == "propose" else None,
           "executive_rule": store.config(db).executive_rule, "active": active,
           "active_gap": None if active is None else db.execute("SELECT gap_id FROM learning_candidates WHERE id=?",
                                                                 (active,)).fetchone()[0],
           "traces": _count(db, "SELECT count(*) FROM learning_traces"),
           "traces_settled": _count(db, "SELECT count(*) FROM learning_traces WHERE settled_at IS NOT NULL"),
           "outcomes": _by(db, "SELECT outcome, count(*) FROM learning_traces WHERE outcome IS NOT NULL "
                               "GROUP BY outcome"),
           "outcome_sources": {f"{o}:{s}": n for o, s, n in db.execute(
               "SELECT outcome, outcome_source, count(*) FROM learning_traces WHERE outcome IS NOT NULL GROUP BY 1, 2 "
               "UNION ALL SELECT outcome, outcome_source, count(*) FROM learning_trace_scopes WHERE outcome IS NOT "
               "NULL GROUP BY 1, 2")},
           "scope_outcomes": _by(db, "SELECT coalesce(outcome, 'open'), count(*) FROM learning_trace_scopes "
                                     "GROUP BY 1"),
           "labels": _by(db, "SELECT label, count(*) FROM learning_trace_scopes WHERE label IS NOT NULL "
                             "GROUP BY label"),
           "gaps": _by(db, "SELECT status, count(*) FROM learning_gaps GROUP BY status"),
           "gaps_by_cause": {f"{s}:{c}": n for s, c, n in db.execute(
               "SELECT status, cause, count(*) FROM learning_gaps GROUP BY 1, 2")},
           "open_gaps": gaps,
           "experiments": _by(db, "SELECT kind, count(*) FROM learning_experiments WHERE cycle_id IS NULL AND "
                                  "state IN ('done','stopped') GROUP BY kind"),
           "night_steps": _count(db, "SELECT count(*) FROM learning_experiments WHERE cycle_id IS NOT NULL"),
           "candidates": _by(db, "SELECT state, count(*) FROM learning_candidates GROUP BY state"),
           "uses": _count(db, "SELECT count(*) FROM learning_uses"), "last_uses": uses,
           "policy": None if policy is None else dict(zip(("id", "generation", "origin", "decided_by"), policy)),
           "waiting_for_you": waiting, "estimates": _estimates(db, now), "last_night": last_night(db)}
    return {"out": out, "lines": _lines(db, out, loaded.problem)}


def _lines(db, out, problem) -> list:
    lines = [f"Learning is {out['mode']}" + (f" (the saved setting could not be read: {problem})" if problem else "")
             + "."]
    if out["experiment_sentence"]:
        lines.append(out["experiment_sentence"])
    lines.append(f"Outcomes of acts are settled by: {out['settle_sources']}. Costs in force: {out['cost_vector']}.")
    if out["active"]:
        lines.append(f"Active candidate: {out['active']}. The executive's rule is {out['executive_rule']}"
                     + ("." if out["executive_rule"] == "learned-v1" else
                        "; the candidate changes no decision until you set it to learned-v1."))
        lines.append(f"  It was built for gap {out['active_gap']}.")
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
    for gap in out["open_gaps"][:GAPS_SHOWN]:
        lines.append(f"  {gap['id']}: {gap['status']}, in {stratum_words(gap['stratum'])} ({gap['stratum']}); cause "
                     f"{gap['cause']}: {CAUSE_WORDS[gap['cause']]}.")
    if len(out["open_gaps"]) > GAPS_SHOWN:
        lines.append(f"  and {len(out['open_gaps']) - GAPS_SHOWN} more (`nsf learning gaps`).")
    ran = out["experiments"]
    lines.append("Experiments run: " + (", ".join(f"{n} {kind}" for kind, n in sorted(ran.items())) if ran else
                                        "none (no practice has been searched or tested)") + ".")
    lines.append("Candidates: " + (", ".join(f"{n} {word}" for word, n in sorted(out["candidates"].items()))
                                   or "none") + f". Decisions a candidate changed: {out['uses']}.")
    for use in out["last_uses"]:
        lines.append(f"  decision {use['decision_id']} (trace {use['trace_id']}, candidate {use['candidate_id']}): "
                     f"{use['taken_action']} where the rules in force would {use['rules_action']}.")
    if out["policy"]:
        lines.append(f"Learning policy in force: {out['policy']['id']} (generation {out['policy']['generation']}).")
    if out["waiting_for_you"]:
        for item in out["waiting_for_you"]:
            lines.append(f"Waiting for you: candidate {item['id']} (gap {item['gap_id']}) passed its own practice "
                         f"test; `nsf learning adopt {item['id']}` adopts it.")
    else:
        lines.append(NOTHING_WAITS)
    if out["estimates"]:
        lines.append("Estimates (a share of wrong outcomes is a lower bound; later readings are not an error count):")
        for item in out["estimates"]:
            later = item["later_readings"]
            lines.append(f"  {item['stratum']}: {item['says']}"
                         + (f" Later readings: {later['suspect']} of {later['labelled']} labelled decisions did not "
                            "fit." if later["labelled"] else ""))
    night = out["last_night"]
    if night:
        lines.append(f"Last night that worked on a gap ({when(db, night['window_start'])}, cycle {night['cycle']}):")
        lines += [f"  {s}" for s in night["says"]]
        from . import cycle

        lines.append("  Budget spent that night: " + ", ".join(
            f"{cycle._amount(night['spent'][k])} of {cycle._amount(night['budget'][k])} {cycle.BUDGET_WORDS[k]}"
            for k in config.NIGHT if k in night["budget"]) + ".")
    if out["gaps"]:
        lines.append("`nsf learning explain [gap or candidate]` says why, with the records' ids.")
    return lines


def mcs_line(db) -> str | None:
    """The line `nsf mcs status` shows beside MCS's figures (spec 15.11); None at `off`."""
    if config.load(db).config.mode == "off":
        return None
    gaps = _count(db, f"SELECT count(*) FROM learning_gaps WHERE status IN ({','.join('?' * len(OPEN))})", OPEN)
    adopted = _count(db, "SELECT count(*) FROM learning_candidates WHERE decided_by='owner'")
    return (f"Learning: {gaps} gap{'' if gaps == 1 else 's'} open, {adopted} change{'' if adopted == 1 else 's'} "
            "adopted by you; see `nsf learning status`.")


__all__ = ["CAUSE_WORDS", "FIDELITY_WORDS", "OPEN", "PROPOSE_SENTENCE", "build", "last_night", "mcs_line",
           "night_sentences", "stratum_words", "when"]
