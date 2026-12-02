"""Exact expected information gain of the questions the executive could ask, a rule version that asks the most
informative one, and whether a decision came from a matched earlier setup (Project Cognitive Genesis, lane I;
ADR-051). Pure reads: nothing here writes, and beliefs are computed exactly as before (beliefs._assess).

gains(db, epoch)   For each subject a question could be about (one more reference reading from a new root: the
                   mechanism; each camera root; each word partner) the mutual information, in bits, between the
                   hidden bits of the belief model and the next READINGS readings of that subject:
                       EIG = H(Y) - H(Y | hidden bits)
                   H(Y) is exact: the probability of each possible sequence of readings is the ratio of the model's
                   marginal likelihood with and without it (beliefs._infer on the tallies plus the hypothetical
                   readings, the way the change detector rescores hypothetical counts). H(Y | hidden bits) is the
                   reading noise: READINGS x h(0.10) for camera and word readings; for a new reference root, whose
                   fixture polarity is integrated out (flip 0.15, error 0.10), the entropy of that mixture.
                   Beside it, `p_informative`: a check of the model against the subject's own readings. Two kinds of
                   reporter are compared on them: one the belief model assumes (reading error 0.10, either relation)
                   and an uninformative one (coin flips), with prior P_INFORMATIVE. A partner whose words are as often
                   one bit as the other over many readings is far likelier the second: its readings cannot teach
                   anything however uncertain its belief stays (the noisy TV). `score` = EIG x p_informative.
                   Shown beside every decision (`nsf decide`, `nsf explain`) without changing it.
RULES              "rules-v1" is the executive's fixed rule order (executive._policy), unchanged. "information-v1"
                   keeps rules 1-4b (writes paused, change suspected, no evidence, an earlier setup matches) and
                   replaces 5-7 (reference when the mechanism is unidentifiable, then the most ambiguous partner,
                   else act) by: the subject with the greatest score, if it reaches MIN_SCORE bits; else act. A
                   partner is scored by what its next words teach about its own convention (`own_bits`, not the
                   mechanism) and is asked only while its meaning is ambiguous as rule 6 defines it (at least 4
                   words, |p - .5| < .37); a partner question already answered is not asked again within 3 new events
                   (as in rules-v1). The owner adopts a version with `nsf config --executive-rule`. (information-v1
                   was amended before any release, review1 Q1: it asked partners whose meaning was settled, for what
                   their words teach about the mechanism, and partners with fewer than 4 words.)
processing(...)    Habitual or deliberate: a decision in an epoch that continues a matched earlier setup (an epoch
                   link, rule 4b answered "continue") reuses that setup's calibration (habitual); otherwise it rests on
                   the epoch's own evidence (deliberate). A change suspected in a linked epoch means the habit may no
                   longer apply. report() gives the rates over the recorded decisions.
"""
from __future__ import annotations

from bisect import bisect_left
import itertools
from math import comb, exp, log, log2

import numpy as np

from . import beliefs

READINGS = 3              # the readings one question (one investigation) is assumed to bring
P_INFORMATIVE = 0.5       # prior that a camera or partner reports as the belief model assumes (vs coin flips)
MIN_SCORE = 0.01          # bits: below this nothing is worth asking and information-v1 acts (chosen on development)
NEW_REFERENCE = "(a new reference root)"


def _h(p) -> float:
    return 0.0 if p <= 0.0 or p >= 1.0 else -(p * log2(p) + (1 - p) * log2(1 - p))


def _noise_entropy(channel, k, error=beliefs.READING_ERROR) -> float:
    """H(Y | hidden bits) of k readings, in bits; `error`: a camera or word scope's reading error in force."""
    if channel != "reference":
        return k * _h(error)
    f, e = beliefs.REFERENCE_FLIP, beliefs.REFERENCE_ERROR
    total = 0.0
    for j in range(k + 1):              # sequences with j readings agreeing with the mechanism
        p = (1 - f) * (1 - e) ** j * e ** (k - j) + f * e ** j * (1 - e) ** (k - j)
        total -= comb(k, j) * p * log2(p)
    return total


def _own(inference, key) -> float:
    """P(the factor's own bit = 1) under an inference (0.5 for a factor it does not hold)."""
    given = inference["conditional"].get(key)
    return 0.5 if given is None else beliefs._factor_p(inference, given[0])


def _gain_parts(factors, segments, keys, k=READINGS, terms=None, errors=None) -> list[tuple[float, float]]:
    """[(joint, own)] for each key: the exact mutual information (bits) between k readings of the key and all the
    hidden bits (see the module doc), and between them and the factor's own bit alone (a camera's alignment, a
    partner's convention): H(own) - E_Y H(own | Y), from the same exact posteriors. A key not among the factors is a
    new factor after them.

    Each posterior after j hypothetical ones is beliefs._infer's on the factors with the key's counts plus the
    readings, bit for bit, without re-running it over every factor for every key (which cost the square of the number
    of subjects, MCS baseline item 1). _infer sums each assignment's log weight factor by factor, in order, and a
    factor's term depends on its own counts only. So every factor's terms are computed once, with the running sums
    up to each factor; a hypothetical starts from the running sum before its key, adds the key's new term, then adds
    the terms of the factors after it one by one, in _infer's order (floating-point addition is not associative,
    so the old total minus the old term plus the new one would not be the same number). Those additions are the
    only work that grows with keys x factors; they run as numpy additions, the same IEEE operations.
    `terms`, `errors`: {(channel, root): (ln(1 - e), ln e)} and {(channel, root): e} of the scopes whose noise profile
    is in force (ARCHITECTURE 7.8), None when none is."""
    terms, errors = terms or {}, errors or {}
    assignments = list(itertools.product((0, 1), repeat=segments))
    factor_terms, conditional, running = [], {}, [[0.0] * len(assignments)]
    for key, counts in factors:
        t, given = beliefs._factor_terms(key, counts, assignments, segments, terms.get(key[:2]) if terms else None)
        factor_terms.append(t)
        running.append([w + x for w, x in zip(running[-1], t)])
        if given is not None:
            conditional[key] = given
    inference = beliefs._inference(running[-1], segments, assignments, conditional)
    position = {key: i for i, (key, _) in enumerate(factors)}
    base, m = inference["log_marginal"], segments - 1
    rows = []                           # (position of the key, key index, j, log weights so far, the key's given)
    for index, key in enumerate(keys):
        at = position.get(key, len(factors))
        counts = factors[at][1] if at < len(factors) else {}
        pair = terms.get(key[:2]) if terms else None
        for j in range(k + 1):          # j readings of 1; each such sequence has the same probability
            hypothetical = dict(counts)
            a, b = hypothetical.get(m, (0, 0))
            hypothetical[m] = (a + k - j, b + j)
            t, given = beliefs._factor_terms(key, hypothetical, assignments, segments, pair)
            rows.append((at, index, j, [w + x for w, x in zip(running[at], t)], given))
    rows.sort(key=lambda row: row[0])
    weights = np.array([row[3] for row in rows], dtype=np.float64).reshape(len(rows), len(assignments))
    starts = [row[0] for row in rows]
    for f, t in enumerate(factor_terms):    # factor f's term, added to every hypothetical whose key comes before it
        before = bisect_left(starts, f)
        if before:
            weights[:before] += np.array(t, dtype=np.float64)
    after = {}
    for (_, index, j, _, given), log_w in zip(rows, weights.tolist()):
        after[index, j] = beliefs._inference(log_w, segments, assignments, {} if given is None else {keys[index]: given})
    out = []
    for index, key in enumerate(keys):
        h_y, h_own = 0.0, 0.0
        for j in range(k + 1):
            p = exp(after[index, j]["log_marginal"] - base)
            if p > 0:
                h_y -= comb(k, j) * p * log2(p)
                h_own += comb(k, j) * p * _h(_own(after[index, j], key))
        joint = max(0.0, h_y - (_noise_entropy(key[0], k, errors[key[:2]]) if errors and key[:2] in errors
                                else _noise_entropy(key[0], k)))
        out.append((joint, 0.0 if key[0] == "reference" else max(0.0, _h(_own(inference, key)) - h_own)))
    return out


def _p_informative(counts, pair=None) -> float:
    """Posterior that a reporter with these readings reports as the belief model assumes rather than at random.

    Per mechanism segment (review1 CM4): an informative reporter's readings in segment m equal w_m XOR its own bit,
    and the mechanism bits of the segments are independent and uniform under the model's prior, so its readings of
    each segment agree among themselves (either way) with error READING_ERROR, independently of the other segments.
    Pooling the segments called a reporter whose readings flip exactly when the mechanism changed a coin. `pair`: the
    scope's (ln(1 - e), ln e) when its noise profile is in force (ARCHITECTURE 7.8)."""
    hit, miss = pair or (log(1 - beliefs.READING_ERROR), log(beliefs.READING_ERROR))
    model = coin = 0.0
    for n0, n1 in counts.values():
        model += log(0.5) + beliefs._lse(n1 * hit + n0 * miss, n1 * miss + n0 * hit)    # in logs: no underflow
        coin += (n0 + n1) * log(0.5)
    return beliefs._logistic(model - coin + log(P_INFORMATIVE / (1 - P_INFORMATIVE)))


def assessed_gains(assessed, k=READINGS) -> list[dict]:
    """gains() from an assessment already made (beliefs._assess's tuple). A scope whose noise profile is in force is
    scored with its terms (the inference's "terms") and its value in force (the result's "model")."""
    result, inference, factors, _ = assessed
    terms = (inference or {}).get("terms") or {}
    errors = {(beliefs._CHANNEL[p["scope"].split(":", 1)[0]], p["scope"].split(":", 1)[1]): p["value"]
              for p in (result.get("model") or {}).get("profiles") or ()}
    segments = len(result["segments"].get("mechanism") or [None])
    current = {}
    for key, counts in factors:
        channel, root, fseg = key
        if channel != "reference" and ((channel, root) not in current or fseg > current[(channel, root)][0][2]):
            current[(channel, root)] = (key, counts)
    subjects = sorted(current.items())
    parts = _gain_parts(factors, segments, [("reference", NEW_REFERENCE, 0)] + [key for _, (key, _) in subjects], k,
                        terms, errors)
    out = [{"subject": "reference", "scope": "mechanism", "decision": "test_reference",
            "eig_bits": parts[0][0], "p_informative": 1.0}]
    for ((channel, root), (key, counts)), (joint, own) in zip(subjects, parts[1:]):
        scope = beliefs.scope_of(channel, root)
        row = {"subject": scope, "scope": scope, "decision": "ask" if channel == "word" else "act",
               "eig_bits": joint, "p_informative": _p_informative(counts, terms.get((channel, root))),
               "readings": sum(a + b for a, b in counts.values())}
        if channel == "word":
            row["own_bits"] = round(own, 6)
        out.append(row)
    for row in out:
        # A question to a partner is scored by what it teaches about that partner's own convention (review1 Q1):
        # its words also inform the mechanism, but that is the reference readings' question, not the partner's.
        row["score"] = round(row.get("own_bits", row["eig_bits"]) * row["p_informative"], 6)
        row["eig_bits"] = round(row["eig_bits"], 6)
        row["p_informative"] = round(row["p_informative"], 6)
    out.sort(key=lambda r: (-r["score"], r["subject"]))
    return out


def gains(db, epoch, k=READINGS) -> dict:
    """{"readings_per_question", "candidates": [...] (best first), "note"} for the epoch (see the module doc)."""
    assessed = beliefs._assess(db, epoch, detect=False, legacy=False)
    if not assessed[0]["evidence"]["learning"]:
        return {"readings_per_question": k, "candidates": [], "note": "no learning evidence yet"}
    return {"readings_per_question": k, "candidates": assessed_gains(assessed, k),
            "note": f"exact mutual information (bits) between the hidden bits and the next {k} readings of each "
                    "subject; score = that x P(the subject's readings are informative)"}


def information_policy(db, epoch, result, assessed, horizon, answered):
    """Rules 5-7 of information-v1: (decision, pending kind, scope, reason, question)."""
    through = f" (evidence through #{horizon})"
    ranked = assessed_gains(assessed)
    skipped = []
    for row in ranked:
        if row["score"] < MIN_SCORE:
            break
        where = (f"score {row['score']:.3f} bits = expected gain {row['eig_bits']:.3f} bits of {READINGS} readings "
                 f"x P(informative) {row['p_informative']:.2f}")
        if row["decision"] == "test_reference":
            return ("test_reference", "test_reference", "mechanism",
                    f"information-v1: a new reference root is the most informative question ({where}); "
                    f"{beliefs.LEGACY_REFERENCE_TEXT}",
                    f"Please {beliefs.LEGACY_REFERENCE_TEXT} (the most informative next reading).{through}")
        if row["decision"] == "ask":
            # A partner is asked only while its own meaning is ambiguous, as rules-v1 defines it (at least
            # MIN_PARTNER_WORDS words, p_inverted within IDENTIFIABLE_MARGIN of 0.5; review1 Q1): its words would
            # otherwise be asked for what they teach about something else, or before it has said enough.
            from .executive import MIN_PARTNER_WORDS
            root = row["scope"].split(":", 1)[1]
            partner = result["partners"].get(root) or {"p_inverted": 0.5, "n": 0}
            if beliefs._identifiable(partner["p_inverted"]):
                skipped.append(f"{row['scope']} (its meaning is settled)")
                continue
            if partner["n"] < MIN_PARTNER_WORDS:
                skipped.append(f"{row['scope']} (fewer than {MIN_PARTNER_WORDS} words)")
                continue
            done = answered(db, epoch, "ask", row["scope"])
            if done is not None:
                skipped.append(f"{row['scope']} (question #{done} answered)")
                continue
            return ("ask", "ask", row["scope"],
                    f"information-v1: {row['scope']} is the most informative question ({where}); ask",
                    f"What does {root} mean by their words? Their next words are the most informative reading "
                    f"now.{through}")
        return ("act", None, row["scope"],
                f"information-v1: readings of {row['scope']} are the most informative ({where}); "
                f"{beliefs.LEGACY_ACT_TEXT}", None)
    p = result["mechanism"]["p_inverted"]
    note = f"; not asked: {', '.join(skipped)}" if skipped else ""
    return ("act", None, None,
            f"information-v1: no question reaches {MIN_SCORE} bits (mechanism p_inverted={p:.3f}); "
            f"{beliefs.LEGACY_ACT_TEXT}{note}", None)


# ---- habitual or deliberate ------------------------------------------------------------------------------------------

def processing(db, epoch, change=None) -> dict:
    """{"mode": "habitual" | "deliberate", "why", "habit_applies": True | False | None} for a decision now."""
    linked = beliefs.link(db, epoch)
    if linked is None:
        return {"mode": "deliberate", "why": "the epoch's own evidence (it continues no earlier setup)",
                "habit_applies": None}
    out = {"mode": "habitual", "why": f"continues the calibration of {linked['source_epoch']} (a matched earlier "
                                      f"setup, question #{linked['pending_id']})", "habit_applies": True}
    if change and change.get("suspected"):
        out["habit_applies"] = False
        out["why"] += (f"; the habit may no longer apply: a change of {change['scope']} is suspected since evidence "
                       f"#{change['since_seq']}")
    return out


def report(db) -> dict:
    """Rates over the recorded decisions: habitual (made while the epoch continued an earlier setup) or deliberate,
    and how often a linked epoch's habit stopped applying (a change question raised, or a change the owner
    confirmed, after the link)."""
    if not beliefs._has_table(db, "epoch_links"):
        links = {}
    else:
        links = {e: (at, pid) for e, at, pid in db.execute("SELECT epoch, created_at, pending_id FROM epoch_links")}
    total = habitual = 0
    for epoch, at in db.execute("SELECT epoch, created_at FROM decisions"):
        total += 1
        if epoch in links and links[epoch][0] <= at:
            habitual += 1
    suspected = confirmed = 0
    for epoch, (at, _) in links.items():
        suspected += db.execute("SELECT count(*) FROM pending WHERE epoch=? AND kind='calibrate' AND created_at>=?",
                                (epoch, at)).fetchone()[0]
        if beliefs._has_changepoints(db):
            confirmed += db.execute("SELECT count(*) FROM changepoints WHERE epoch=? AND confirmed=1 AND "
                                    "created_at>=?", (epoch, at)).fetchone()[0]
    return {"decisions": total, "habitual": habitual, "deliberate": total - habitual,
            "habitual_share": round(habitual / total, 6) if total else None, "linked_epochs": len(links),
            "habit_stopped_applying": {"change_questions_after_link": suspected,
                                       "changes_confirmed_after_link": confirmed}}


__all__ = ["MIN_SCORE", "P_INFORMATIVE", "READINGS", "assessed_gains", "gains", "information_policy", "processing",
           "report"]
