"""`nsf learning explain [id]`: five answers about one gap or candidate, each from records with their ids (spec RECURSIVE
12; RECURSIVE R8-A).

build(db, target=None, now=None) answers, for a gap (lg_...) or a candidate (lc_...; its gap is explained with it):

  going_wrong  what was going wrong. For a gap from later readings (spec 19.4): how many labelled decisions in the
               gap's cell had readings that did not fit what was acted on, against the rest of its stratum, the two
               shares and the stored lower end of their difference (the gap's own figures, counted in decisions,
               19.12), said as labels and never as errors; for a gap of the owner's outcomes: how many acts the owner's
               confirmations settled wrong, and the stratum's wrong and settled outcomes when it opened (a lower
               bound). Then the cause in plain words, and the decisions the gap rests on (its trace references).
  evidence     what evidence led to a change: the explanations of the gap with their state (open, held, refuted,
               dropped) and the experiments finished before each moved; every experiment with the prediction its design
               made beforehand and its result; and the nights that worked on the gap, in their own recorded words
               (status.night_sentences). With no candidate it says that no change was made.
  applies      where a change applies: with no candidate, nowhere (the rules in force decide); with one, the stratum
               it was built for, the practice situations its test ran on and how many of the decisions it changed lay
               in the gap's cell, that it was tested on practice and not on the owner's own decisions, and the
               decisions it changed.
  uncertain    what is still uncertain: the blind spot (an act nobody refutes counts as unrefuted, so every share of
               wrong outcomes is a lower bound), that a label is not an outcome, the explanations still open, and that
               practice never matched when the gap's nights said so.
  next         what will be looked at next: the gap's next question, the wait after a failed fidelity check (the
               traces recorded since and how many it waits for), when a cause that proposes no change is looked at
               again, or that the night step does not run at `observe`.

With no target it explains the active candidate, else the gap updated last that a forget has not invalidated, else
the last gap. Every number comes from a stored record (a share is the quotient of two stored counts), every id named
in the text is collected in "ids" and exists in the database when the answer is built: a forgotten trace leaves the
gap's references with it (a trigger), so it is never named. No sentence is generated and no model is called. No
sentence says that anything got better, and a label from later readings is never called wrong or an error.

short(db, now) is the same answers in short form (the first sentence of each) for the self-description's
`development` section, or None at `off`.
"""

from __future__ import annotations

import json
import time

from ..instance import store
from . import config, diagnose, estimate, record, status

ANSWERS = ("going_wrong", "evidence", "applies", "uncertain", "next")
HEADINGS = {"going_wrong": "What was going wrong", "evidence": "What evidence led to a change",
            "applies": "Where a change applies", "uncertain": "What is still uncertain",
            "next": "What will be looked at next"}
# The explanations of learning/hypotheses.py's table, in plain words (the owner's; a label is never called an error).
LABEL_WORDS = {
    "acted_during_change": "acting while a change builds; deferring or testing the reference then would fit",
    "reference_late": "a reference was there and was not requested early enough",
    "threshold_too_strict": "the evidence threshold is too strict for how often things change here",
    "acted_on_few_readings": "acting too soon after a settled act; waiting for more readings would fit",
    "mapping_carried_too_long": "an earlier setup's mapping was carried too long",
    "readings_too_noisy": "the readings are too noisy for any way of deciding to do more here",
    "world_changed": "the world changed, and acting as it did was right at the time",
    "earlier_setup_missed": "an earlier setup that matched was not used",
    "reference_unreliable": "the reference itself failed",
    "outcome_source_unreliable": "the answers the outcomes rest on contradict each other",
}
STATE_WORDS = {"open": "still open", "held": "held", "refuted": "refuted", "dropped": "dropped when another was held"}
RESULT_WORDS = {"as_predicted": "as predicted", "not_as_predicted": "not as predicted", "no_difference":
                "no difference", "not_run": "not run"}
NEXT_WORDS = {"replay": "re-decide the recorded decisions with each explanation",
              "environment": "practise on situations like these",
              "search": "search in practice for another way of deciding here",
              "local_rl": "practise by trial and error", "teach": "wait to be taught by you",
              "test": "test the candidate on unseen practice situations",
              "wait_for_outcomes": "wait for new outcomes or labels", None: "do nothing on this gap"}
CANDIDATE_WORDS = {"proposed": "found in practice, not yet tested", "rejected": "did not pass its own practice test",
                   "eligible": "passed its own practice test and waits for you", "active": "adopted by you, in force",
                   "rolled_back": "rolled back", "superseded": "no longer in force (another was adopted)",
                   "invalidated": "invalidated by a forget"}
OBSERVATION_WORDS = {"test_completes": "its test did not complete",
                     "fewer_interruptions": "it interrupted you more than its bound",
                     "earlier_sets_kept": "it lost ground on an earlier gap's kept situations",
                     "new_outcomes": "it gained nothing over the rules in force",
                     "larger_gain": "its gain was under the least useful size",
                     "more_variants": "the lower end of its gain was not above zero",
                     "not_local": "it changed decisions mostly outside its gap's situations",
                     "interrupted": "its test was interrupted too often",
                     "parent_changed": "the rules in force changed under it", "gap_moved": "its gap moved",
                     "search_limit": "its gap reached its nights of search", "test_lost": "its test left no result"}
BLIND_SPOT = ("An act nobody refutes counts as unrefuted, and a way of deciding that never asks is never refuted: "
              "every share of wrong outcomes here is a lower bound.")
NOT_AN_OUTCOME = ("A label from later readings is not an outcome: a decision whose readings did not fit may still have "
                  "been right, and one that fit may have been wrong.")
NOTHING = "No gap is recorded: there is nothing to explain yet."
TRACES_NAMED = 5
NIGHTS_NAMED = 3


class Unknown(LookupError):
    """No gap or candidate has that id."""


def _f(x) -> str:
    return f"{x:.3f}"


def _share(k, n) -> str:
    return _f(k / n) if n else "none"


def _target(db, target):
    """(gap id, candidate id or None) of `target`, or of the default (module doc); (None, None) when there is none."""
    if target is None:
        active = record.active(db)
        if active is not None:
            target = active
        else:
            row = db.execute("SELECT id FROM learning_gaps ORDER BY status='invalidated', updated_at DESC, id DESC "
                             "LIMIT 1").fetchone()
            return (row[0], None) if row else (None, None)
    if target.startswith("lc_"):
        row = db.execute("SELECT gap_id FROM learning_candidates WHERE id=?", (target,)).fetchone()
        if row is None:
            raise Unknown(f"There is no candidate {target}.")
        return row[0], target
    if target.startswith("lg_") and db.execute("SELECT 1 FROM learning_gaps WHERE id=?", (target,)).fetchone():
        return target, None
    raise Unknown(f"There is no gap or candidate {target} (a gap is lg_..., a candidate lc_...).")


def build(db, target=None, now=None) -> dict:
    """The five answers (module doc): {"gap", "candidate", "answers": {name: [sentences]}, "figures", "ids": [every id
    named], "lines"}. Unknown for an id that is no gap or candidate."""
    now = time.time() if now is None else now
    gap_id, candidate_id = _target(db, target)
    mode = config.load(db).config.mode
    if gap_id is None:
        answers = {name: [] for name in ANSWERS}
        answers["going_wrong"] = [NOTHING]
        answers["next"] = [_mode_next(mode) or "The gap rule looks at the decisions traced from now on."]
        return {"gap": None, "candidate": None, "answers": answers, "figures": None, "ids": [],
                "lines": _lines(None, None, answers, mode)}
    ids = [gap_id] + ([candidate_id] if candidate_id else [])
    gap = dict(zip(("id", "stratum", "cause", "status", "next_word", "next_values", "opened_at", "updated_at",
                    "boundary_settled", "boundary_wrong", "invalidated_at"), db.execute(
        "SELECT id, stratum, cause, status, next_word, next_values, opened_at, updated_at, boundary_settled, "
        "boundary_wrong, invalidated_at FROM learning_gaps WHERE id=?", (gap_id,)).fetchone()))
    figures = record.gap_figures(gap["next_values"])
    traces = [t for (t,) in db.execute(
        "SELECT r.ref FROM learning_refs r JOIN learning_traces t ON t.id = r.ref WHERE r.gap_id=? AND r.kind='trace' "
        "ORDER BY t.issued_at, t.id", (gap_id,))]
    from .hypotheses import labels as table

    order = table(gap["cause"])
    hypotheses = sorted(db.execute("SELECT id, label, status, posterior, created_at, updated_at FROM "
                                   "learning_hypotheses WHERE gap_id=?", (gap_id,)).fetchall(),
                        key=lambda h: (h[4], order.index(h[1]) if h[1] in order else len(order), h[1], h[0]))
    experiments = [(eid, kind, json.loads(d) if d else {}, json.loads(r) if r else {}, w, finished) for
                   eid, kind, d, r, w, finished in db.execute(
        "SELECT id, kind, design, result, result_word, finished_at FROM learning_experiments WHERE gap_id=? AND "
        "cycle_id IS NULL AND state IN ('done','stopped') ORDER BY finished_at, created_at, id", (gap_id,))]
    nights = _nights(db, gap_id)
    candidate = None if candidate_id is None else dict(zip(
        ("id", "state", "rule_word", "test", "reconsider", "decided_by"), db.execute(
            "SELECT id, state, rule_word, test, reconsider, decided_by FROM learning_candidates WHERE id=?",
            (candidate_id,)).fetchone()))
    answers = {
        "going_wrong": _going_wrong(db, gap, figures, traces, ids),
        "evidence": _evidence(db, gap, candidate, hypotheses, experiments, nights, ids),
        "applies": _applies(db, gap, candidate, ids),
        "uncertain": _uncertain(gap, figures, hypotheses, nights),
        "next": _next(db, gap, candidate, mode, ids),
    }
    shown = {k: v for k, v in (figures or {}).items() if v} if figures else None
    return {"gap": gap_id, "candidate": candidate_id, "answers": answers, "figures": shown,
            "ids": list(dict.fromkeys(ids)), "lines": _lines(gap, candidate_id, answers, mode)}


def _nights(db, gap_id) -> list:
    """[(cycle id, window start, sentences)] of the last NIGHTS_NAMED nights that worked on the gap, oldest first."""
    match_min = config.load(db).config.match_min
    cycles = db.execute("SELECT e.cycle_id, c.window_start FROM learning_experiments e JOIN sleep_cycles c ON "
                        "c.id = e.cycle_id WHERE e.gap_id=? GROUP BY e.cycle_id ORDER BY c.window_start DESC LIMIT ?",
                        (gap_id, NIGHTS_NAMED)).fetchall()
    out = []
    for cycle_id, start in reversed(cycles):
        rows = [(json.loads(r), w, json.loads(c) if c else {}, g) for r, w, c, g in db.execute(
            "SELECT result, result_word, cost, gap_id FROM learning_experiments WHERE cycle_id=? AND gap_id=? ORDER BY "
            "substep", (cycle_id, gap_id))]
        out.append((cycle_id, start, status.night_sentences(rows, match_min), rows))
    return out


def _going_wrong(db, gap, figures, traces, ids) -> list:
    stratum = f"{status.stratum_words(gap['stratum'])} ({gap['stratum']})"
    out = []
    if gap["cause"] in diagnose.EVIDENCE_CAUSES and figures:
        cs, cl, rs, rl = (int(figures[k]) for k in ("cell_suspect", "cell_labelled", "rest_suspect",
                                                     "rest_labelled"))
        out.append(f"Among {stratum}, {cs} of {cl} labelled decisions made when "
                   f"{diagnose.CELL_WORDS[gap['cause']]} had later readings that did not fit what your Neuro agent "
                   f"acted on, against {rs} of {rl} of the other labelled decisions there ({_share(cs, cl)} against "
                   f"{_share(rs, rl)}; the lower end of the difference, at 90 %, is {_f(figures['difference_low'])}).")
        out.append(f"These are labels from later readings ({estimate.LATER_READINGS_READ}).")
    elif figures and figures["failing"]:
        out.append(f"Among {stratum}, {int(figures['failing'])} act outcome{'s were' if figures['failing'] != 1 else ' was'}"
                   " settled wrong after you confirmed a change the acts missed.")
    else:
        out.append(f"Among {stratum}, the gap rule held on the outcomes settled when the gap opened.")
    out.append(f"The gap was opened {status.when(db, gap['opened_at'])}" + (
        f"; the stratum then held {gap['boundary_wrong']} wrong among {gap['boundary_settled']} settled act outcomes "
        "(a lower bound of the share of wrong acts)" if gap["boundary_settled"] else "") + ".")
    out.append(f"Cause ({gap['cause']}): {status.CAUSE_WORDS[gap['cause']]}.")
    if traces:
        named = traces[:TRACES_NAMED]
        ids.extend(named)
        out.append(f"The gap rests on {len(traces)} recorded decision{'s' if len(traces) != 1 else ''}: "
                   + ", ".join(named) + (f" and {len(traces) - len(named)} more" if len(traces) > len(named) else "")
                   + " (`nsf learning show <id>`).")
    else:
        out.append("None of the decisions it rested on is still kept.")
    if gap["status"] == "invalidated":
        out.append(f"The gap was invalidated ({status.when(db, gap['invalidated_at'])}): a record it rested on was "
                   "forgotten, and nothing of it is used.")
    return out


def _prediction(design) -> str:
    said = design.get("prediction") or {}
    if "control" in said:
        return f"predicted beforehand: {said['control']}"
    if "gain" in said:
        return f"predicted beforehand: a gain of {_f(said['gain'])} per decision"
    return "no prediction recorded"


def _result(result, word) -> str:
    parts = [RESULT_WORDS.get(word, "no result")]
    if "control" in result:
        parts.append(f"outcome {result['control']}")
    if isinstance(result.get("gain"), (int, float)):
        parts.append(f"gain {_f(result['gain'])}")
    if isinstance(result.get("gain_low"), (int, float)):
        parts.append(f"its lower end {_f(result['gain_low'])}")
    if "n" in result:
        parts.append(f"on {result['n']} situations")
    if result.get("stopped"):
        parts.append(f"stopped: {result['stopped']}")
    return ", ".join(parts)


def _evidence(db, gap, candidate, hypotheses, experiments, nights, ids) -> list:
    out = [] if candidate else ["No change was made for this gap: no candidate was built."]
    if not hypotheses:
        out.append("No explanation of the gap has been written yet (the night step writes them when it takes the gap "
                   "up).")
    for hid, label, state, posterior, created, updated in hypotheses:
        ids.append(hid)
        said = f"Explanation {hid} ({label}): {LABEL_WORDS[label]}; {STATE_WORDS[state]}"
        if state != "open":
            on = [e[0] for e in experiments if e[5] is not None and created <= e[5] <= updated]
            ids.extend(on)
            said += (f" at odds {_f(posterior)}" if posterior is not None else "") + (
                f", after experiment{'s' if len(on) != 1 else ''} {', '.join(on)}" if on else
                ", with no experiment of its own")
        out.append(said + ".")
    if experiments:
        for eid, kind, design, result, word, _ in experiments:
            ids.append(eid)
            out.append(f"Experiment {eid} ({kind}): {_prediction(design)}; result: {_result(result, word)}.")
    else:
        out.append("No experiment has tested these explanations: nothing was searched or tested in practice.")
    for cycle_id, start, says, _ in nights:
        ids.append(cycle_id)
        out.append(f"Night of {status.when(db, start)} (cycle {cycle_id}): " + " ".join(says))
    return out


def _applies(db, gap, candidate, ids) -> list:
    rule = store.config(db).executive_rule
    stratum = f"{status.stratum_words(gap['stratum'])} ({gap['stratum']})"
    if candidate is None:
        return [f"No change applies: your Neuro agent decides {stratum} by the rules in force ({rule})."]
    out = [f"Candidate {candidate['id']} ({CANDIDATE_WORDS[candidate['state']]}) was built for {stratum}; it changes a "
           f"decision only while the executive's rule is learned-v1 (now {rule})."]
    test = json.loads(candidate["test"]) if candidate["test"] else {}
    if test.get("n"):
        said = f"Its test ran on {test['n']} unseen practice situations"
        if "gain" in test:
            said += f": a gain of {_f(test['gain'])} per decision over the rules in force"
            if "gain_low" in test:
                said += f", its lower end {_f(test['gain_low'])}"
        out.append(said + ".")
    if test.get("local"):
        local, differ = test["local"][0], test["local"][1]
        out.append(f"Of the {differ} decisions it changed in its test, {local} lay in the gap's situations.")
    if candidate["reconsider"]:
        observation = json.loads(candidate["reconsider"]).get("observation")
        if observation in OBSERVATION_WORDS:
            out.append(f"It was not kept: {OBSERVATION_WORDS[observation]}.")
    out.append("It was tested on practice situations only, not on your own recorded decisions.")
    uses = db.execute("SELECT count(*), max(decision_id) FROM learning_uses WHERE candidate_id=?",
                      (candidate["id"],)).fetchone()
    if uses[0]:
        trace = db.execute("SELECT trace_id FROM learning_uses WHERE decision_id=?", (uses[1],)).fetchone()[0]
        ids.append(trace)
        out.append(f"It changed {uses[0]} of your decisions; the last: decision {uses[1]} (trace {trace}).")
    else:
        out.append("It has changed none of your decisions.")
    return out


def _uncertain(gap, figures, hypotheses, nights) -> list:
    out = [BLIND_SPOT]
    if gap["cause"] in diagnose.EVIDENCE_CAUSES:
        out.append(NOT_AN_OUTCOME)
        if figures:
            out.append(f"Only the lower end of the difference is stored ({_f(figures['difference_low'])}); how large it "
                       "is above that is not known.")
    still = [label for _, label, state, *_ in hypotheses if state == "open"]
    if still:
        out.append("Explanations still open: " + ", ".join(still) + ".")
    if any(r[0].get("stopped") == "practice_unmatched" for *_, rows in nights for r in rows):
        out.append("Practice has not matched your situations, so no change was tried here: what would help is not "
                   "known.")
    return out


def _mode_next(mode) -> str | None:
    if mode == "propose":
        return None
    if mode == "observe":
        return ("Learning is observe: the night step does not run, so nothing is practised; decisions are still "
                "traced and settled.")
    return "Learning is off: nothing is traced or practised."


def _next(db, gap, candidate, mode, ids) -> list:
    from . import cycle

    out = []
    if candidate is not None and candidate["state"] == "eligible":
        out.append(f"Candidate {candidate['id']} waits for you: `nsf learning adopt {candidate['id']}` adopts it.")
    elif candidate is not None and candidate["state"] == "active":
        out.append(f"Candidate {candidate['id']} is in force until you roll it back "
                   f"(`nsf learning rollback {candidate['id']}`).")
    moved = _mode_next(mode)
    if gap["status"] == "invalidated":
        return out + ["Nothing: an invalidated gap is never taken up again."]
    if moved:
        out.append(moved)
    lead = "Once learning is propose, t" if moved else "T"
    if gap["cause"] in diagnose.NO_CHANGE:
        out.append(f"No change is proposed for this cause; it is looked at again when {diagnose.REOPENS[gap['cause']]}.")
    elif gap["status"] == "closed":
        out.append(f"The gap is closed: it is taken up again only on outcomes or labels recorded after "
                   f"{status.when(db, gap['updated_at'])}.")
    else:
        waiting = cycle._waiting(db, gap["id"])
        if waiting is not None:
            failed, since = waiting
            out.append(f"{lead}he gap waits until {config.load(db).config.match_min} new decisions are recorded "
                       f"({since} so far): practice failed its check on its last try "
                       f"({status.checks_words(failed)}), and it is checked again then.")
        else:
            out.append(f"{lead}he night step will next {NEXT_WORDS.get(gap['next_word'], NEXT_WORDS[None])}.")
    return out


def _lines(gap, candidate_id, answers, mode) -> list:
    if gap is None:
        return [NOTHING] + answers["next"]
    lines = [(f"Candidate {candidate_id}, for gap {gap['id']}" if candidate_id else f"Gap {gap['id']}")
             + f" ({gap['cause']} in {gap['stratum']}, {gap['status']}):"]
    if mode == "propose":
        lines.append(status.PROPOSE_SENTENCE)
    for name in ANSWERS:
        lines.append(HEADINGS[name] + ":")
        lines += [f"  {s}" for s in answers[name]]
    return lines


def short(db, now=None) -> dict | None:
    """The answers in short form for the self-description (module doc); None at `off`."""
    mode = config.load(db).config.mode
    if mode == "off":
        return None
    shown = build(db, None, now)
    return {"setting": mode, "experiment": status.PROPOSE_SENTENCE if mode == "propose" else None,
            "gap": shown["gap"], "candidate": shown["candidate"],
            "answers": {name: (shown["answers"][name] or [None])[0] for name in ANSWERS}}


__all__ = ["ANSWERS", "BLIND_SPOT", "NOT_AN_OUTCOME", "Unknown", "build", "short"]
