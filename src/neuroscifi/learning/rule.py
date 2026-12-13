"""`learned-v1`, the one seam through which a kept change alters a decision (spec RECURSIVE 4, 15.9, 16.3; ADR-122).

executive._policy runs rules-v1 and hands its choice here. Rules 1, 2, 4 and 4b stand as they are (writes paused, an
unambiguous suspicion, no evidence yet, an earlier setup that matches). Where rules-v1 ran rule 3 or rules 5 to 7, the
decision lies in one of five regions, and the active candidate's policy (learning/policy.py) takes the best-scoring
action among those allowed there:

  region   where rules-v1 ran                                      allowed                       question form
  a        rule 3: a change suspected but ambiguous                test_reference, ask*, defer   rule 3's texts
  b        rule 5: the mechanism not identifiable                  test_reference, defer         rule 5's text
  c        rule 6: a partner whose meaning is ambiguous            ask, act, defer               rule 6's text
  d        rule 7, and the change test's best hypothesis lies      act, test_reference, defer    rule 3's reference
           below the threshold                                                                   text about it
  d_prime  rule 7, and the change test tried no hypothesis         act, defer                    none

  * `ask` only where rules-v1 itself asks: learned-v1 never puts a question to the owner where rules-v1 would not.

No new question text exists: an ask is rules-v1's own, a reference request is rule 3's or rule 5's (in region d about
the best hypothesis, its rival and "since evidence #N"), so `executive._rule_of` classifies every one as it does today.
A reference request in region d is the only interruption rules-v1 would not make there; each one counts against the
ask budget (executive._decide; rules-v1's own arithmetic is unchanged). While a request learned-v1 made is open and no
reference reading has arrived since its horizon, learned-v1 keeps wanting it in a region where a request is one of
the allowed actions (a, b, d), so the executive's hygiene step does not withdraw it; in c and d_prime the region's own
choice applies. When a reading arrives, the executive closes the request as served by a reading (served(); not an
answer of the owner's) and learned-v1 decides afresh. A request is learned-v1's when the use of the decision that
opened it names its id (learning_uses.pending_id); time and scope never decide that.

A candidate whose numbers lie outside policy.PARAMETER_BOUND, or whose scores leave the range a trace holds, cannot be
used: the decision is rules-v1's, with `rule_error`, as for any failure here (executive._decide also undoes a learned
decision whose trace or use cannot be written, and decides by rules-v1).

With no active candidate, a candidate whose payload holds no policy for these features, or any failure, the decision
is rules-v1's and says so (`rule_error`, as information-v1 does). The reason of a decision the candidate scored names
the rule, the candidate's id and the two largest contributions to the chosen action's score, in plain words.

Where beliefs reports less than this needs: beliefs._detect names the best hypothesis's scope and start only when it
passes the threshold. Below it, its result keeps the penalised gain and the runner-ups; the best scope is the one
tested scope that is not a runner-up (found from the change window as _detect finds the tested scopes), and its start
is found by the same walk over the window for that one scope, with the same arithmetic in the same order
(hypothesis(), since()). tests/learning holds both to _detect's own answer wherever _detect gives one.

Everything here only reads.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re

from ..instance import beliefs, executive, information, store
from . import features, policy, record

log = logging.getLogger(__name__)

NO_CANDIDATE = "learned-v1: no candidate is active; decided by rules-v1"
REGION_ACTIONS = {"a": ("test_reference", "ask", "defer"), "b": ("test_reference", "defer"),
                  "c": ("ask", "act", "defer"), "d": ("act", "test_reference", "defer"), "d_prime": ("act", "defer")}
KIND_OF = {"camera": "camera", "partner": "word", "mechanism": "mechanism"}
RECENT = 200            # settled outcomes of a stratum read for its confident-error share
_HORIZON = re.compile(r"\(evidence through #(\d+)\)")
# The open test_reference questions learned-v1 opened: the use of the decision that opened one names it by its id
# (learning_uses.pending_id), so a request rules-v1 opened at the same time and scope is never taken for one.
_LEARNED_REQUESTS = ("SELECT p.id, p.scope, p.question, p.created_at FROM pending p JOIN learning_uses u "
                     "ON u.pending_id = p.id WHERE p.epoch=? AND p.kind='test_reference' AND p.resolved_at IS NULL "
                     "AND u.taken_action = 'test_reference' ORDER BY p.id")


class Damaged(Exception):
    """The active candidate's payload is no policy of this rule; the message says why, in plain words."""


# ---- digests ----------------------------------------------------------------------------------------------------------

def _digest(salt, epoch, channel, root):
    text = json.dumps([salt, epoch, channel, root], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()[:16]


def digester(db):
    """A function (epoch, scope=None) -> the 16-hex digest that stands for the epoch (scope None or "mechanism": the
    epoch's own mechanism) or for a camera ("camera:<root>") or partner ("partner:<root>") scope of it: mcs.lineage's
    digest, byte for byte (a test holds them equal; the learning package does not import that module)."""
    salt = store.birth(db)["instance_id"]

    def named(epoch, scope=None):
        if scope is None or scope == "mechanism":
            return _digest(salt, epoch, None, None)
        prefix, root = scope.split(":", 1)
        return _digest(salt, epoch, beliefs._CHANNEL[prefix], root)
    return named


def kind_of(scope) -> str:
    return KIND_OF[scope.split(":", 1)[0]]


# ---- the region, the allowed actions and the change hypothesis --------------------------------------------------------

def region(assessed, rules_choice, late) -> str | None:
    """The region (REGION_ACTIONS) of a decision whose assessment is `assessed` and whose rules-v1 choice is
    `rules_choice`; `late`: rules 5 to 7 ran (executive seen["late"]). None outside the regions."""
    if assessed is None:
        return None
    change = assessed[0].get("change") or {}
    if change.get("suspected"):
        return "a" if change.get("ambiguous") else None
    if not late:
        return None
    return {"test_reference": "b", "ask": "c"}.get(rules_choice[0]) or (
        ("d" if change.get("tried") else "d_prime") if rules_choice[0] == "act" else None)


def allowed_actions(where, rules_choice) -> tuple:
    actions = REGION_ACTIONS[where]
    if where == "a" and rules_choice[0] != "ask":
        actions = tuple(a for a in actions if a != "ask")
    return actions


def _tested(db, epoch, known):
    """The change window and the scopes beliefs._detect tests on it ({scope: the window indices it may flip}), found as
    _detect finds them."""
    window = beliefs._window(db, epoch, beliefs.CHANGE_WINDOW)
    confirmed, rejected = known["confirmed"], known["rejected"]
    scopes = {"mechanism": []}
    for i, e in enumerate(window):
        scopes["mechanism"].append(i)
        if e["channel"] in beliefs._PREFIX:
            scopes.setdefault(beliefs.scope_of(e["channel"], e["root"]), []).append(i)
    tested = {}
    for scope, indices in scopes.items():
        since = confirmed.get(scope, [None])[-1]
        affected = [i for i in indices if since is None or window[i]["seq"] >= since]
        if scope in rejected and sum(window[i]["seq"] > rejected[scope] for i in affected) < beliefs.MIN_AFTER_CHANGE:
            continue
        if len(affected) > beliefs.MIN_AFTER_CHANGE:
            tested[scope] = affected
    return window, tested


def _walk(window, tested, known, terms, only):
    """{scope: (gain, since_seq)} of the best changepoint of each scope of `only`: beliefs._detect's walk, the same
    tallies in the same order and the same _infer calls, so the same numbers."""
    confirmed = known["confirmed"]
    mechanism = confirmed.get("mechanism", [])
    present = sorted({beliefs._segment(mechanism, e["seq"]) for e in window})
    remap = {m: i for i, m in enumerate(present)}
    keys, msegs, readings = [], [], []
    for e in window:
        channel, root = e["channel"], e["root"]
        fseg = 0 if channel == "reference" else beliefs._segment(confirmed.get(beliefs.scope_of(channel, root), []),
                                                                 e["seq"])
        keys.append((channel, root, fseg))
        msegs.append(remap[beliefs._segment(mechanism, e["seq"])])
        readings.append(e["bit"] ^ e["action"])
    tallies = {}
    for key, m, x in zip(keys, msegs, readings):
        tallies.setdefault(key, {}).setdefault(m, [0, 0])[x] += 1
    segments = len(present) or 1

    def factors(delta=None):
        out = []
        for key, by_m in tallies.items():
            counts = {}
            for m, (n0, n1) in sorted(by_m.items()):
                d0, d1 = delta.get((key, m), (0, 0)) if delta else (0, 0)
                counts[m] = (n0 - d0 + d1, n1 - d1 + d0)
            out.append((key, counts))
        return out

    pairs = {key: terms[key[:2]] for key in tallies if key[:2] in terms} if terms else None
    base = beliefs._infer(factors(), segments, pairs=pairs)["log_marginal"]
    out = {}
    for scope in only:
        affected, delta, best = tested[scope], {}, None
        for k in range(len(affected) - 1, 0, -1):
            i = affected[k]
            entry = delta.setdefault((keys[i], msegs[i]), [0, 0])
            entry[readings[i]] += 1
            if len(affected) - k >= beliefs.MIN_AFTER_CHANGE:
                gain = beliefs._infer(factors(delta), segments, pairs=pairs)["log_marginal"] - base
                if best is None or gain >= best[0]:
                    best = (gain, window[i]["seq"])
        out[scope] = best
    return out


def hypothesis(db, epoch, assessed) -> dict | None:
    """The change test's best hypothesis: {"scope", "llr", "rival", "since"} ("since" None until since() fills it for
    a hypothesis below the threshold); None when the test tried none."""
    result, inference, _, known = assessed
    change = result["change"]
    rival = change["alternatives"][0]["scope"] if change["alternatives"] else None
    if change["suspected"]:
        return {"scope": change["scope"], "llr": change["llr"], "rival": rival, "since": change["since_seq"]}
    if not change.get("tried"):
        return None
    window, tested = _tested(db, epoch, known)
    rest = {a["scope"] for a in change["alternatives"]}
    top = [s for s in tested if s not in rest]
    if len(top) != 1:                   # not expected (tests/learning): rank every tested scope as _detect does
        walked = _walk(window, tested, known, (inference or {}).get("terms"), list(tested))
        order = {"mechanism": 0, "camera": 1, "partner": 2}
        top = [sorted(walked.items(), key=lambda kv: (-kv[1][0], order[kv[0].split(":")[0]], kv[0]))[0][0]]
    return {"scope": top[0], "llr": change["llr"], "rival": rival, "since": None, "_window": (window, tested, known)}


def since(assessed, hyp) -> int:
    """The start (evidence seq) of a hypothesis below the threshold, by _detect's walk over that one scope."""
    if hyp["since"] is None:
        window, tested, known = hyp["_window"]
        hyp["since"] = _walk(window, tested, known, (assessed[1] or {}).get("terms"), [hyp["scope"]])[hyp["scope"]][1]
    return hyp["since"]


# ---- what the decision is about ---------------------------------------------------------------------------------------

def held(assessed, scope) -> float:
    """The probability the beliefs hold for the mapping acted on in `scope`: the mechanism's MAP bit, or the current
    segment's relation (w XOR the camera's or partner's bit, which its readings observe)."""
    result, inference = assessed[0], assessed[1]
    if scope == "mechanism":
        p = result["mechanism"]["p_inverted"]
    else:
        prefix, root = scope.split(":", 1)
        channel = beliefs._CHANNEL[prefix]
        keys = [key for key in inference["conditional"] if key[:2] == (channel, root)]
        if not keys:
            return 0.5
        p = beliefs._relation_p(inference, inference["conditional"][max(keys, key=lambda k: k[2])][0])
    return min(1.0, max(0.0, max(p, 1.0 - p)))


def _counts(db, epoch, scope, kind, stratum, digest):
    """The counts the feature vector takes from the record: readings of `scope` since its last settled outcome,
    confirmed changes of its kind and learning readings in this individual, and the stratum's recent settled
    outcomes and confident errors among them."""
    last = db.execute("SELECT max(t.horizon) FROM learning_trace_scopes s JOIN learning_traces t ON t.id = s.trace_id "
                      "WHERE s.scope_digest=? AND s.outcome IS NOT NULL", (digest(epoch, scope),)).fetchone()[0]
    since_last = executive._new_events(db, epoch, scope, last or 0)
    like = {"camera": "camera:%", "word": "partner:%", "mechanism": "mechanism"}[kind]
    changes = db.execute("SELECT count(*) FROM changepoints WHERE confirmed=1 AND scope LIKE ?", (like,)).fetchone()[0] \
        if beliefs._has_changepoints(db) else 0
    readings = db.execute("SELECT count(*) FROM evidence WHERE consent='learn'").fetchone()[0]
    if beliefs._has_table(db, "evidence_consolidated"):
        readings += db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0]
    rows = db.execute("SELECT outcome, probability FROM learning_trace_scopes WHERE stratum=? AND outcome IS NOT NULL "
                      "ORDER BY settled_at DESC, rowid DESC LIMIT ?", (stratum, RECENT)).fetchall()
    errors = sum(1 for outcome, p in rows if outcome == "wrong" and p >= features.CONFIDENT)
    return since_last, changes, readings, errors, len(rows)


def context(db, epoch, assessed, where, rules_choice, asks_used, budget, digest=None) -> dict:
    """What a decision in region `where` is about: {"region", "scope" (the scope it is about), "kind", "stratum",
    "x" (the feature vector), "hypothesis" (regions a and d), "confidence"}."""
    digest = digest or digester(db)
    result = assessed[0]
    hyp = hypothesis(db, epoch, assessed) if where in ("a", "d") else None
    scope = {"a": result["change"]["scope"], "b": "mechanism", "c": rules_choice[2], "d_prime": "mechanism"}.get(
        where) or hyp["scope"]
    kind = kind_of(scope)
    stratum = f"{where}.{kind}"
    if stratum not in record.STRATA:
        raise ValueError(f"no stratum {stratum}")
    since_last, changes, readings, errors, settled = _counts(db, epoch, scope, kind, stratum, digest)
    gains = information.assessed_gains(assessed) if result["evidence"]["learning"] else None
    x = features.vector(change=result["change"], mechanism_p=result["mechanism"]["p_inverted"], gains=gains,
                        asks_used=asks_used, ask_budget=budget, reference_root=result["reference_roots"] > 0,
                        scope_kind=kind, readings_since=since_last, confirmed_changes=changes,
                        learning_readings=readings, confident_errors=errors, settled=settled,
                        continues_setup=result["linked_from"] is not None)
    return {"region": where, "scope": scope, "kind": kind, "stratum": stratum, "x": x, "hypothesis": hyp,
            "confidence": held(assessed, scope)}


# ---- the candidate ----------------------------------------------------------------------------------------------------

def payload(params) -> dict:
    """The payload of a candidate for this rule: its policy's numbers and the digest of the features they score."""
    return {"parameters": list(policy.check(params)), "sha256": features.DIGEST}


def candidate_policy(db, candidate_id) -> tuple:
    """The active candidate's policy; Damaged when its payload is not payload()'s shape for these features."""
    row = db.execute("SELECT payload FROM learning_candidates WHERE id=?", (candidate_id,)).fetchone()
    try:
        value = json.loads(row[0]) if row and row[0] else None
    except (TypeError, ValueError):
        value = None
    if not isinstance(value, dict) or set(value) != {"parameters", "sha256"}:
        raise Damaged("it holds no policy for this rule")
    if value["sha256"] != features.DIGEST:
        raise Damaged("it was made for another list of features")
    try:
        return policy.check(value["parameters"])
    except ValueError:
        raise Damaged(f"its policy is not {policy.SIZE} finite numbers within +-{policy.PARAMETER_BOUND:g}") from None


# ---- requests learned-v1 made -----------------------------------------------------------------------------------------

def first_reference_after(db, epoch, after) -> int | None:
    """The seq of the epoch's first learning reference reading after evidence #`after`, raw or consolidated."""
    first = db.execute(f"SELECT min(seq) FROM evidence WHERE epoch=? AND channel='reference' AND seq>? AND "
                       f"{beliefs.learning_sql(db)}", (epoch, after)).fetchone()[0]
    if beliefs._has_table(db, "evidence_consolidated"):
        more = db.execute("SELECT min(seq) FROM evidence_consolidated WHERE epoch=? AND channel='reference' AND seq>?",
                          (epoch, after)).fetchone()[0]
        first = more if first is None else (first if more is None else min(first, more))
    return first


def _requests(db, epoch):
    for pid, scope, question, created in db.execute(_LEARNED_REQUESTS, (epoch,)).fetchall():
        match = _HORIZON.search(question or "")
        yield pid, scope, question, created, int(match.group(1)) if match else 0


def served(db, epoch) -> dict:
    """{question id: seq of the reference reading that served it} of the open requests learned-v1 made and a reference
    reading has answered since their horizon: the executive closes them as served by a reading."""
    out = {}
    for pid, _, _, _, horizon in _requests(db, epoch):
        seq = first_reference_after(db, epoch, horizon)
        if seq is not None:
            out[pid] = seq
    return out


def _open_request(db, epoch, now):
    """The latest open request learned-v1 made that no reference reading has served yet (within the questions'
    lifetime when `now` is known): (id, scope, question, horizon) or None."""
    found = None
    for pid, scope, question, created, horizon in _requests(db, epoch):
        if now is not None and created < now - executive.QUESTION_TTL_SECONDS:
            continue
        if first_reference_after(db, epoch, horizon) is None:
            found = (pid, scope, question, horizon)
    return found


def region_d_requests(db, epoch, now, window) -> int:
    """The reference requests the active candidate opened in region d in the ask budget's window (all of the epoch's
    with no window): the opening decision is one rules-v1 would have acted on. A candidate no longer active counts
    nothing (spec v1 L1: after a rollback the questions used are those of an individual that never adopted it)."""
    where = " AND p.created_at>?" if window else ""
    return db.execute(
        "SELECT count(*) FROM pending p JOIN learning_uses u ON u.pending_id = p.id WHERE p.epoch=? "
        "AND p.kind='test_reference'" + where + " AND u.rules_action='act' AND u.taken_action='test_reference' "
        "AND u.candidate_id IN (SELECT id FROM learning_candidates WHERE state='active')",
        (epoch, now - window) if window else (epoch,)).fetchone()[0]


# ---- the decision -----------------------------------------------------------------------------------------------------

def decide(db, epoch, chosen, horizon, seen, now):
    """learned-v1's decision (executive._policy): rules-v1's `chosen`, or the active candidate's choice in a region.
    Writes nothing; puts what it scored in seen["learned"] for the trace and the use."""
    if "assessed" not in seen:          # writes paused: rule 1 decided, as for every rule version
        return chosen
    try:
        candidate = record.active(db)
    except Exception as exc:            # noqa: BLE001 - shown with the decision and logged, never silent
        log.warning("executive rule learned-v1 could not read its candidate (%s); decided by rules-v1",
                    type(exc).__name__)
        seen["rule_error"] = f"learned-v1: the active candidate could not be read ({type(exc).__name__}); decided by " \
                             "rules-v1"
        return chosen
    if candidate is None:
        seen["rule_error"] = NO_CANDIDATE
        return chosen
    try:
        params = candidate_policy(db, candidate)
    except Damaged as exc:
        seen["rule_error"] = f"learned-v1: the active candidate {candidate} cannot be used ({exc}); decided by rules-v1"
        return chosen
    try:
        return _choose(db, epoch, chosen, horizon, seen, now, candidate, params)
    except Damaged as exc:
        seen.pop("learned", None)
        seen["rule_error"] = f"learned-v1: the active candidate {candidate} cannot be used ({exc}); decided by rules-v1"
        return chosen
    except Exception as exc:            # noqa: BLE001 - shown with the decision and logged, never silent
        seen.pop("learned", None)
        log.warning("executive rule learned-v1 failed (%s); this decision is made by rules-v1", type(exc).__name__)
        seen["rule_error"] = f"learned-v1 failed ({type(exc).__name__}); decided by rules-v1"
        return chosen


def _asks(db, epoch, now):
    """(questions counted against the ask budget, the budget) when executive._decide did not hand them in (wanted(),
    close_superseded()): counted to `now`, or to the epoch's latest decision when no time is given."""
    cfg = store.config(db)
    window, _ = executive._ask_window(cfg)
    if now is None:
        now = db.execute("SELECT coalesce(max(created_at), 0) FROM decisions WHERE epoch=?", (epoch,)).fetchone()[0]
    return executive._asks_used(db, epoch, now, window) + region_d_requests(db, epoch, now, window), \
        cfg.ask_budget_per_epoch


def _choose(db, epoch, chosen, horizon, seen, now, candidate, params):
    assessed = seen["assessed"]
    where = region(assessed, chosen, seen.get("late"))
    if where is None:
        return chosen
    asks_used, budget = seen.get("asks") or _asks(db, epoch, now)
    ctx = context(db, epoch, assessed, where, chosen, asks_used, budget)
    allowed = allowed_actions(where, chosen)
    scores = policy.scores(params, ctx["x"])
    if not all(math.isfinite(v) and abs(v) <= policy.SCORE_CAP for v in scores.values()):
        raise Damaged(f"its scores leave the range a trace holds (+-{policy.SCORE_CAP:g})")
    action = policy.choose(params, ctx["x"], allowed)
    # it keeps its own open request only where a request is one of the region's actions (not in c or d_prime)
    hold = _open_request(db, epoch, now) if "test_reference" in allowed else None
    seen["learned"] = {"candidate": candidate, "region": where, "context": ctx, "rules": chosen,
                       "allowed": {a: scores[a] for a in allowed}, "action": action, "hold": hold and hold[0]}
    if hold is not None:
        pid, scope, question, through = hold
        return ("test_reference", "test_reference", scope,
                f"learned-v1, candidate {candidate}: keeps its open request #{pid} for a reference reading, which "
                f"none has answered since evidence #{through}", question)
    top = policy.contributions(params, ctx["x"], action)[:2]
    words = (f"learned-v1, candidate {candidate}: {action} scored {scores[action]:.3f}, the highest of "
             + ", ".join(f"{a} {scores[a]:.3f}" for a in allowed)
             + "; its largest contributions: " + " and ".join(f"{features.WORDS[n]} ({v:+.3f})" for n, v in top))
    if action == chosen[0]:
        decision, kind, scope, reason, question = chosen
        return decision, kind, scope, f"{words}; {reason}", question
    result = assessed[0]
    change, hyp = result["change"], ctx["hypothesis"]
    if action == "test_reference":          # region a (rules-v1 asked or deferred) or region d
        scope, rival = hyp["scope"], hyp["rival"] or "another factor"
        start = since(assessed, hyp)
        state = (f"a change is suspected since evidence #{start} but ambiguous: {scope} at {hyp['llr']:.2f} nats"
                 if where == "a" else
                 f"no change passes the threshold; the strongest is {scope} since evidence #{start} at "
                 f"{hyp['llr']:.2f} nats, below log(19)={beliefs.CHANGE_THRESHOLD:.2f}")
        return ("test_reference", "test_reference", scope,
                f"{words}; {state}; {beliefs.LEGACY_REFERENCE_TEXT} to separate {scope} from {rival}",
                executive.reference_question(scope, rival, start, horizon))
    if action == "act":                     # region c: rules-v1 would ask the partner
        return ("act", None, None, f"{words}; act although {chosen[2]} is still ambiguous; "
                                   f"{beliefs.LEGACY_ACT_TEXT}", None)
    if action == "defer":
        scope = None if where == "d_prime" else ctx["scope"]
        about = {"a": f"an ambiguous change of {change.get('scope')}", "b": "the mechanism, not identifiable",
                 "c": f"the ambiguous partner {chosen[2]}", "d": f"a possible change of {ctx['scope']}",
                 "d_prime": "beliefs that are resolved"}[where]
        return ("defer", None, scope, f"{words}; defer: wait for more readings about {about}", None)
    raise ValueError(f"{action} is not built for region {where}")      # ask: only where rules-v1 asks (equal above)


__all__ = ["NO_CANDIDATE", "REGION_ACTIONS", "Damaged", "allowed_actions", "candidate_policy", "context", "decide",
           "digester", "first_reference_after", "held", "hypothesis", "kind_of", "payload", "region",
           "region_d_requests", "served", "since"]
