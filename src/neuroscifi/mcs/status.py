"""The one read function behind every surface of MCS (docs/mcs/ARCHITECTURE.md 15, "Status"): `nsf mcs status` and
the `development` section of the self-description record (self_description._build calls `section` inside the
record's one read transaction).

    section(db, db_path, now, scope)
        scope "owner": plain sentences first (what has been measured so far, how many outcomes there are, whether that
                       is enough), then the setting, per family n and score with 90 % intervals, the predictions
                       waiting for the owner's answer, what is missing, and what this version does not have.
        scope "agent": counts only (the MCP self_status tool): settled outcomes per family. No digest, no sentence,
                       no score.
        scope "family": None (Pocket): nothing.

A new individual with no reading, or a handful, is the normal case: every family then says how many outcomes it has
and that a figure needs at least contracts.MIN_OUTCOMES; it never shows a zero score or an empty table. Nothing here
writes, takes the write lock or moves state_version; no model is called. No intelligence score, milestone, state of
mind or single overall number is computed.
"""
from __future__ import annotations

import time

from ..instance import store
from . import competence, contracts, ledger, lineage

SCOPES = ("owner", "agent", "family")
OBSERVE_ON = "nsf mcs observe on"
OBSERVE_OFF = "nsf mcs observe off"
# What Wave 1 does not have (section 15 lists them for the owner scope; they arrive with Wave 4).
NOT_IN_THIS_VERSION = ("holds", "deficiencies", "proposals", "profiles")
MEASURES_ONLY = ("In this version MCS only measures: it records no shortcoming, proposes no change, changes no "
                 "setting, and so has nothing to pause.")
NO_OUTSIDE_OUTCOME = ("Knowledge coverage, retrieval, reasoning and generalisation have no outside outcome in "
                      "NeuroSciFi itself: they are measured only in the benchmark.")
# Plain words for each family: one outcome, several, and none (with observation off; with it on).
_OFF = (" are not recorded, because observation is off (`" + OBSERVE_ON + "` turns it on; it changes nothing "
        "NeuroSciFi decides).")
WORDS = {"reading.next": ("guess about the next reading of a camera or word partner",
                          "guesses about the next reading of a camera or word partner",
                          "No guess about a next reading has been checked yet: there is no reading of a camera or "
                          "word partner to check one against.", None),
         "change.alarm": ("change alarm you answered", "change alarms you answered",
                          "Change alarms and your answers to them" + _OFF,
                          "No change alarm you answered is on record yet."),
         "epoch.match": ("earlier-setup question you answered", "earlier-setup questions you answered",
                         "Earlier-setup questions and your answers to them" + _OFF,
                         "No earlier-setup question you answered is on record yet.")}
CAPABILITY_WORDS = {"reading_prediction": "predicting the next reading", "change_detection": "noticing a change",
                    "setup_recognition": "recognising an earlier setup"}
STRATUM_WORDS = {"camera": "cameras", "word": "word partners", "mechanism": "the mechanism", "epoch": "setups",
                 competence.UNSTATED: "kind not recorded"}


NOT_COMPUTABLE = "cannot be computed yet"


def num(value) -> str:
    """A share, a chance or a score in plain words, two decimals: a missing one (the ledger gives None where it cannot
    compute one) says so; exactly 0 and 1 print as 0 and 1, and a value that is neither never prints as 0.00 or 1.00
    (0.996 is "more than 0.99", 0.004 "less than 0.01")."""
    if value is None:
        return NOT_COMPUTABLE
    for exact in (0, 1):           # float noise around an exact 0 or 1 (a Wilson bound of 0 of n) is that value
        if abs(value - exact) <= 1e-12:
            value = exact
    if value in (0, 1):
        return str(int(value))
    text = f"{value:.2f}"
    if text in ("0.00", "-0.00"):
        return "less than 0.01" if value > 0 else "more than -0.01"
    if text == "1.00":
        return "more than 0.99" if value < 1 else "less than 1.01"
    return text


def interval(figure) -> str:
    low, high = figure.get("interval") or (None, None)
    if low is None or high is None:
        return f"its 90% interval {NOT_COMPUTABLE}"
    return f"90% interval {num(low)} to {num(high)}"


def not_enough(n) -> str:
    """The sentence for fewer than MIN_OUTCOMES outcomes (the tone of ARCHITECTURE 7.14)."""
    more = contracts.MIN_OUTCOMES - n
    return (f"Not enough outcomes yet to give a figure: {n} so far; a figure needs at least "
            f"{contracts.MIN_OUTCOMES} ({more} more).")


def figure_sentence(family, entry) -> str:
    """The figure of an entry with at least MIN_OUTCOMES outcomes (a registry stratum or a status family), in words."""
    score = entry["score"]
    if family == "reading.next":
        return (f"Average score {num(score['value'])} ({interval(score)}); closer to 0 is better, and a coin toss "
                f"scores {num(entry['reference']['coin'])}.")
    yes = entry["successes"]
    said = "confirmed a change" if family == "change.alarm" else "said it was the earlier setup"
    return (f"You {said} {yes['k']} of {entry['n']} times (share {num(yes['value'])}, {interval(yes)}). "
            f"Brier score of its stated chances {num(score['value'])} ({interval(score)}); lower is better, and always "
            f"guessing the usual answer would score {num(entry['reference']['base_rate'])}.")


def waiting(db) -> dict:
    """{family: {status: n}} of the stored predictions that are not settled (open, void, expired)."""
    if not lineage.present(db):
        return {}
    out = {}
    for family, status, n in db.execute("SELECT family, status, count(*) FROM mcs_predictions WHERE status!='settled' "
                                        "GROUP BY family, status ORDER BY family, status"):
        out.setdefault(family, {})[status] = n
    return out


def when(t) -> str:
    return "an unknown time" if t is None else time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))


# The journal rows the next sweep removes (governance.sweep: the same condition), of the channels a reading.next
# record is made of, learning events only (a memory-only event never counted and is not kept either). Until that sweep they are counted as they stand; after it, as a consolidated reading or not at all.
_PAST_LIFETIME = ("SELECT count(*) FROM evidence WHERE expires_at IS NOT NULL AND expires_at<=? AND "
                  "retention!='promoted' AND channel IN ('camera','word') AND consent='learn'")


def cleanup(db, now) -> dict:
    """{"past_lifetime": readings past their lifetime that the next clean-up (the sweep) has not yet reached,
    "kept": how many of them the next clean-up keeps as consolidated readings (all with consolidation on and room for
    them; as many as there is room for at the limit; none with consolidation off, a damaged value reading as off),
    "why_not_kept" (None when all are kept, else "consolidation_off" or "limit_reached"), "last_cleanup_at": when the last sweep that removed anything ran, or None}. The read-only commands never sweep, so
    their figures are as of the last clean-up; this says by how much, and what the clean-up will do."""
    past = db.execute(_PAST_LIFETIME, (float(now),)).fetchone()[0]
    last = db.execute("SELECT max(requested_at) FROM deletion_log WHERE target_kind='sweep'").fetchone()[0]
    cfg = store.config(db)
    room = store.consolidation_room(db, cfg) if cfg.consolidation else 0
    kept = past if room is None else min(past, room)
    why = None if kept == past else "consolidation_off" if not cfg.consolidation else "limit_reached"
    return {"past_lifetime": past, "kept": kept, "why_not_kept": why, "last_cleanup_at": last}


def cleanup_sentence(state) -> str | None:
    """The plain sentence for cleanup(), or None when no reading waits for the clean-up. It says truthfully what the
    next clean-up does: keep them (they still count), remove them (consolidation off), or keep some and remove the
    rest (the limit on kept readings); a reading that goes takes predictions with it (GOES)."""
    n, kept = state["past_lifetime"], state["kept"]
    if not n:
        return None
    last = state["last_cleanup_at"]
    readings = f"{n} reading{'' if n == 1 else 's'} of a camera or word partner"
    if last is None:
        head = (f"{readings[0].upper()}{readings[1:]} {'has' if n == 1 else 'have'} passed "
                f"{'its' if n == 1 else 'their'} lifetime, and no clean-up has removed anything yet, so these figures "
                f"still count {'it' if n == 1 else 'them'}. ")
    else:
        head = (f"These figures are as of the last clean-up ({when(last)}): {readings} {'has' if n == 1 else 'have'} "
                f"passed {'its' if n == 1 else 'their'} lifetime since. ")
    then = " (`nsf sweep`, or any `nsf` command that changes the individual)"
    them = "it" if n == 1 else "them"
    if kept == n:
        return head + (f"The next clean-up{then} keeps {them} as consolidated reading{'' if n == 1 else 's'}, so "
                       f"{'it still counts' if n == 1 else 'they still count'}.")
    gone = ("For each reading that goes, " + GOES + ", so these figures will then be lower.")
    because = ("readings are not kept after they expire on this individual" if state["why_not_kept"] ==
               "consolidation_off" else "the limit on kept readings is reached")
    if kept == 0:
        return head + f"The next clean-up{then} removes {them}, because {because}. {gone}"
    return head + f"The next clean-up{then} keeps {kept} of them and removes the other {n - kept}, because {because}. {gone}"


def _family(db, family, n) -> dict:
    """The status entry of one family: from its count alone while it has no settled record; else from its records
    (first and last settlement, and the figures from MIN_OUTCOMES on)."""
    rows = list(ledger.settled(db, family)) if n else []
    entry = competence.entry((competence.CAPABILITIES[family], family, None), rows)
    entry.pop("stratum")
    return entry | {"needed": max(0, contracts.MIN_OUTCOMES - len(rows))}


def _sentence(family, entry, observing, closed=0) -> str:
    """`closed`: stored predictions of the family closed without counting (void: a question closed without a yes or
    no; expired: it ran out)."""
    n = entry["n"]
    one, many, off, on = WORDS[family]
    if n == 0:
        if closed:
            what = "change alarm" if family == "change.alarm" else "earlier-setup question"
            return (f"No {what} you answered with a yes or no is on record yet: {closed} "
                    f"{'was' if closed == 1 else 'were'} closed without a yes or no, or ran out, and "
                    f"{'that does' if closed == 1 else 'those do'} not count.")
        return off if family == "reading.next" or not observing else on
    head = f"{n} {one if n == 1 else many}" + (" checked against what was read next" if family == "reading.next" else "")
    return f"{head[0].upper()}{head[1:]}. " + (not_enough(n) if n < contracts.MIN_OUTCOMES else
                                             figure_sentence(family, entry))


# What goes when a learning reading leaves an epoch (the ledger's rule): every change alarm of its epoch, answered or
# not, and every earlier-setup question on record.
GOES = ("the change alarms of its epoch go with it, answered or not, and so does every earlier-setup question on "
        "record")
LOST_OFF = ("Readings are not kept after they expire on this individual (consolidation is off). When a reading "
            f"expires, {GOES}; these two figures will stay empty until readings are kept (`nsf config "
            "--consolidation`).")


def lost_full(limit) -> str:
    return (f"The limit on kept readings is reached ({limit} of {limit}), so readings that expire from now on are not "
            f"kept. When one of them goes, {GOES}; these two figures cannot grow until there is room (`nsf config "
            "--max-consolidated-rows N`, 0 = no limit).")


def _kept(cfg, room) -> dict:
    """Whether answered alarms and earlier-setup questions outlive their readings' lifetime: only while expiring readings
    are kept as consolidated readings (a stored prediction goes when a reading of its epoch leaves it)."""
    reason = "consolidation_off" if not cfg.consolidation else "limit_reached" if room == 0 else None
    return {"consolidation": cfg.consolidation, "room": room, "stored_outcomes_kept": reason is None,
            "reason": reason}


def _owner(db, now) -> dict:
    cfg = store.config(db)
    problems = [p for p in store.setting_problems(db)
                if contracts.OBSERVE_SETTING in p or p.startswith("the saved consolidation ")]
    kept = _kept(cfg, store.consolidation_room(db, cfg))
    lost = {"consolidation_off": LOST_OFF, "limit_reached": lost_full(cfg.max_consolidated_rows)}.get(kept["reason"])
    counted = ledger.counts(db)
    families = {f: _family(db, f, counted[f]) for f in competence.EXTERNAL_FAMILIES}
    own = {f: {"n": counted[f]} for f in contracts.OWN_PIPELINE_FAMILIES}
    swept = cleanup(db, now)
    held = waiting(db)
    settled = sum(e["n"] for e in families.values())
    summary = ["NeuroSciFi has not yet checked any of its predictions against what really happened, so there is "
               "nothing to measure yet." if settled == 0 else
               "NeuroSciFi checks some of its predictions against what really happened afterwards. This is what it "
               "can say so far."]
    summary += [_sentence(f, e, cfg.mcs_observe, sum(n for k, n in held.get(f, {}).items() if k != "open"))
                for f, e in families.items()]
    open_ = sum(by.get("open", 0) for by in held.values())
    if open_:
        summary.append(f"{open_} of its predictions {'is' if open_ == 1 else 'are'} waiting for your answer to the "
                       "question it rides on." + ("" if cfg.mcs_observe else
                                                  " Observation is off, so your answers to "
                                                  + ("it" if open_ == 1 else "them") + " are not recorded and "
                                                  + ("it stays" if open_ == 1 else "they stay") + " open until "
                                                  f"observation is on again (`{OBSERVE_ON}`)."))
    by_itself = sum(item["n"] for item in own.values())
    if by_itself:
        summary.append(f"Separately, {by_itself} of its own web predictions {'was' if by_itself == 1 else 'were'} "
                       "settled by its own checks: those are shown apart and never count as competence.")
    if lost:
        summary.append(lost)
    summary.append(MEASURES_ONLY)
    if cleanup_sentence(swept):
        summary.append(cleanup_sentence(swept))
    summary += [p[0].upper() + p[1:] for p in problems]
    missing = [f"{CAPABILITY_WORDS[e['capability']].capitalize()}: {e['needed']} more outcome"
               f"{'' if e['needed'] == 1 else 's'} before a first figure."
               + (" It cannot come while answered questions are removed with their readings (below)."
                  if lost and f in contracts.STORED_FAMILIES else "")
               for f, e in families.items() if e["needed"]]
    if lost:
        missing.append(lost)
    if not cfg.mcs_observe:
        missing.append("Observation is off, so change alarms and earlier-setup questions are not recorded "
                       f"(`{OBSERVE_ON}`).")
    missing.append(NO_OUTSIDE_OUTCOME)
    return {"summary": summary,
            "settings": {contracts.OBSERVE_SETTING: cfg.mcs_observe, "problems": problems},
            "families": families, "waiting": held, "settled_by_the_system_itself": own, "missing": missing,
            "cleanup": swept, "readings_kept": kept, "min_outcomes": contracts.MIN_OUTCOMES,
            "not_in_this_version": list(NOT_IN_THIS_VERSION)}


def section(db, db_path, now, scope):
    """The MCS section for `scope` (see the module docstring), computed from every settled record held now.
    `db_path` is the individual's file (ARCHITECTURE 2 fixes the signature; Wave 1 reads nothing beside the file).
    `now` is the time of the record: it says which readings have passed their lifetime and wait for the clean-up;
    nothing is filtered by it (a reading recorded under a skewed clock still counts). Owner: {"summary":
    [sentences], "settings": {"mcs_observe", "problems"}, "families": {family: {capability, outcome_source, n,
    needed, first_settled, last_settled, and "status": "not enough outcomes" or measure, score, reference (and
    successes for a binary family)}}, "waiting": {family: {status: n}}, "settled_by_the_system_itself": {family:
    {"n"}}, "missing": [sentences], "cleanup": cleanup(), "readings_kept": {consolidation, room,
    stored_outcomes_kept, reason}, "min_outcomes", "not_in_this_version": [words]}. Agent:
    {"settled": {family: n}, "settled_by_the_system_itself": {family: n}}, counted with no record built
    (ledger.counts). Family: None. ValueError for another scope."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    if scope == "family":
        return None
    if scope == "agent":
        counted = ledger.counts(db)
        return {"settled": {f: counted[f] for f in competence.EXTERNAL_FAMILIES},
                "settled_by_the_system_itself": {f: counted[f] for f in contracts.OWN_PIPELINE_FAMILIES}}
    return _owner(db, now)


__all__ = ["SCOPES", "cleanup", "cleanup_sentence", "figure_sentence", "not_enough", "section", "waiting", "when"]
