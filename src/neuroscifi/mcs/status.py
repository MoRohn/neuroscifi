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
from . import competence, contracts, ledger, lineage, registry

SCOPES = ("owner", "agent", "family")
OBSERVE_ON = "nsf mcs observe on"
OBSERVE_OFF = "nsf mcs observe off"
# The setting mcs_plasticity in plain words (section 15), and what the owner is told where M1 does not run
# (Correction 47 item 2) or is not promoted (12.4).
MEASURES_ONLY = ("MCS only measures now: the setting mcs_plasticity is off, so it records no shortcoming, proposes no "
                 "change and changes no setting (`nsf mcs mode propose` lets it suggest changes for your approval, "
                 "but only once the tuning has been approved for use on this individual: `nsf mcs promote --help` "
                 "says how).")
SHADOW_SENTENCE = ("The setting mcs_plasticity is shadow: NeuroSciFi works out where another setting might fit better "
                   "and shows it, but starts no check and changes nothing.")
PROPOSE_SENTENCE = ("The setting mcs_plasticity is propose: NeuroSciFi may suggest a change of setting for a source, "
                    "after checking it on that source's own new readings, and changes nothing until you approve it.")
NOT_PROMOTED = ("The tuning has not been approved for use on this individual yet (that needs a supported and "
                "replicated test result and your promotion: `nsf mcs promote --help` says how), so nothing is suggested or "
                "changed.")
REVERTED = ("You stopped the tuning on this individual, so nothing is suggested or changed; promoting it again on a "
            "supported, replicated look result allows it again (`nsf mcs promote --help` says how).")
# Each kind of hold (mcs_holds.reason) in words; a reason not known here is "a pause set by the safety check".
HOLD_WORDS = {"owner_pause": "your pause", "reversals": "a source whose suggested changes went back and forth",
              "change_rate": "changes coming faster than the limit allows", "registry_integrity":
              "the fixed limits of the tuning not being what they should be, so every tuned setting was put back to the "
              "standard when this pause was set"}
OTHER_HOLD = "a pause set by the safety check"
# The same, said of the one source a hold on a source covers (it is named before these words).
SOURCE_HOLD_WORDS = {"reversals": "its suggested changes went back and forth",
                     "change_rate": "its changes came faster than the limit allows", "owner_pause": "your pause"}
# What a pause or hold does not stop (the critic's ruling Q1), said wherever a pause is.
STILL_COUNTING = ("Suggestions already being checked keep counting their readings; a result that falls due meanwhile "
                  "is given at the first `nsf mcs session --once` after you resume.")
# Where a proposal in each open state stands, as the owner is told it everywhere (one source for every command):
# "checking": its test on new readings runs; "waiting": it waits for the owner's decision; "approved": approved, not
# in use yet; "applied": its change was applied (whether it is still in use is the scope's latest revision's).
STAGE = {"drafted": "checking", "experimenting": "checking", "supported": "waiting", "approved": "approved",
         "applied": "applied"}


def hold_sentence(holds, names=None) -> str | None:
    """The holds in force (plasticity_view's "holds"), each named, in one sentence; None when there is none. A hold on
    one source stops changes of that source only, and names it (`names`: source_names); a hold on everything or on the
    tuning stops every change."""
    if not holds:
        return None
    wide = [h for h in holds if h["target"] != "scope"]
    narrow = [h for h in holds if h["target"] == "scope"]
    n = len(holds)
    if wide:
        named = "; ".join(HOLD_WORDS.get(h["reason"], OTHER_HOLD) for h in wide + narrow)
        return (f"Changes are paused ({n} pause{'' if n == 1 else 's'}: {named}): nothing new is suggested, no result "
                "is given and no change is applied until you run `nsf mcs resume`. " + STILL_COUNTING)
    scopes = list(dict.fromkeys(h.get("scope") for h in narrow))
    who = [(names or {}).get(s, "a source that has since been forgotten") for s in scopes]
    who = who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]
    why = "; ".join(dict.fromkeys(SOURCE_HOLD_WORDS.get(h["reason"], HOLD_WORDS.get(h["reason"], OTHER_HOLD))
                                  for h in narrow))
    one = len(scopes) == 1
    return (f"Changes are paused for {who} only ({why}): nothing new is suggested for {'it' if one else 'them'}, no "
            "result is given and no change is applied there until you run `nsf mcs resume`; other sources go on as "
            "usual. " + STILL_COUNTING)


def source_names(db) -> dict:
    """{scope or epoch digest: words} of every setup, camera and word partner held, for the owner's own view (names
    never leave it): "setup 'room'", "the camera 'cam-a' in setup 'room'", "the word partner 'Pal' in setup 'room'"."""
    out = {}
    for (epoch,) in db.execute("SELECT name FROM epochs ORDER BY name"):
        out[lineage.digest(db, epoch)] = f"setup '{epoch}'"
        for channel, root in db.execute(
                "SELECT channel, root FROM evidence WHERE epoch=?1 AND channel IN ('camera','word') UNION SELECT "
                "channel, root FROM evidence_consolidated WHERE epoch=?1 AND channel IN ('camera','word')", (epoch,)):
            kind = "camera" if channel == "camera" else "word partner"
            out[lineage.digest(db, epoch, channel, root)] = f"the {kind} '{root}' in setup '{epoch}'"
    return out


def open_fate(view) -> str | None:
    """What the next pass does to every open proposal (lifecycle.step), as the end of a sentence; None while open
    proposals go on (the tuning is in use and expired readings are kept). The one reading of this fact for every
    command: where it is not None, no open proposal is said to wait, be checked or be applied, and no approve or
    reject is offered (an approve is refused while readings are not kept)."""
    if not view["active"]:
        return f"withdrawn at {LATER}, because the tuning is not in use on this individual"
    if not view["adapts"]:
        return (f"ended at {LATER}, because expired readings are not kept on this individual ({view['why']}); "
                + KEEP_AGAIN[view["why_key"]])
    return None


def stage(p) -> str | None:
    """Where a proposal stands for every command, from lifecycle.waiting(db, now)'s own fields (this module may not
    import the lifecycle: the rows are passed in): STAGE's word; "lapsed" for an open one not yet applied that was made
    before expired readings stopped being kept (`lapsed`: approve and apply refuse it, the next pass ends it, even with
    readings kept again); "expiring" for a waiting or approved one past its 30 days (`overdue`)."""
    word = STAGE.get(p["state"])
    if word in ("checking", "waiting", "approved") and p.get("lapsed"):
        return "lapsed"
    if word == "waiting" and p.get("room") is False and not p.get("overdue"):
        return "full"
    if word in ("waiting", "approved") and p.get("overdue"):
        return "expiring"
    return word


LATER = "the next `nsf mcs session --once`"
# What keeping expired readings again does to the suggestions on record, by why they are not kept (cleanup's and
# _kept's keys), after "ended at the next session, because ...; ". Turning consolidation off ends every suggestion made
# before it, even if it is turned on again before the next session (lifecycle `lapsed`); the moment the limit was
# reached is not recorded, so a limit lifted before the next session lets them go on.
KEEP_AGAIN = {"consolidation_off": "none can be approved, and turning consolidation on again does not keep them "
                                   "(`nsf config --consolidation` keeps readings again from now on; new suggestions are "
                                   "then checked on new readings)",
              "limit_reached": "none can be approved while that lasts (`nsf config --max-consolidated-rows 0` "
                               "removes the limit; if that is done before then, they go on)"}
_NOT_KEPT = {"consolidation_off": "consolidation is off", "limit_reached": "the limit on kept readings is reached"}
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
            "--max-consolidated-rows 0` removes the limit; a larger number than the one now set makes room).")


def _kept(cfg, room) -> dict:
    """Whether answered alarms and earlier-setup questions outlive their readings' lifetime: only while expiring readings
    are kept as consolidated readings (a stored prediction goes when a reading of its epoch leaves it)."""
    reason = "consolidation_off" if not cfg.consolidation else "limit_reached" if room == 0 else None
    return {"consolidation": cfg.consolidation, "room": room, "stored_outcomes_kept": reason is None,
            "reason": reason}


def _owner(db, now, proposals=None) -> dict:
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
    view = plasticity_view(db, now, proposals)
    summary += view["sentences"]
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
            "cleanup": swept, "readings_kept": kept, "min_outcomes": contracts.MIN_OUTCOMES, "plasticity": view}


def not_adapting(why) -> str:
    """Correction 47 item 2, said plainly: M1 does not adapt on this individual, and why."""
    return (f"Tuning does not run on this individual: {why}, so readings leave as they expire and no check of another "
            "setting could ever finish. Nothing new is suggested; settings already changed stay and are still "
            "watched by the safety check.")


def plasticity_view(db, now, proposals=None) -> dict:
    """M1 on this individual, from the stored rows (owner scope; section 15 from Wave 4). `proposals`: the rows of
    lifecycle.waiting(db, now), which the commands pass in (their `lapsed` and `overdue` decide each one's stage:
    stage()); without them the open proposals are counted, not staged. {"mode", "promoted",
    "reverted" (the latest ledger row is a revert), "active" (the belief path uses the profiles), "adapts", "why" (None,
    or why expired readings are not kept, in words), "why_key" (the same as a key of KEEP_AGAIN), "holds": [{"target",
    "reason", "by", "at", "scope"}],
    "deficiencies": open ones, "proposals": {state: n}, "waiting_for_you": supported ones, "in_force": scopes whose
    value in force is not the standard, "sentences": plain words, first the setting}. Counts only; no digest."""
    cfg = store.config(db)
    mode = cfg.mcs_plasticity if cfg.mcs_plasticity in contracts.SETTABLE_PLASTICITY_MODES else "off"
    why = "consolidation_off" if not cfg.consolidation else "limit_reached" if store.consolidation_room(db, cfg) == 0 \
        else None
    latest = (db.execute("SELECT decision FROM improvement_ledger WHERE capability=? ORDER BY id DESC LIMIT 1",
                         (contracts.PLASTICITY_CAPABILITY,)).fetchone() or (None,))[0] \
        if shared_table(db, "improvement_ledger") else None
    promoted, reverted = latest == "retain", latest == "revert"
    # whether the belief path uses the profiles at all (plasticity.active, which this module may not import: the same
    # two reads, the setting and the latest improvement-ledger row)
    active = promoted and cfg.mcs_plasticity in contracts.ACTIVE_MODES
    out = {"mode": mode, "promoted": promoted, "reverted": reverted, "active": active, "adapts": why is None,
           "why": _NOT_KEPT.get(why), "why_key": why, "holds": [], "deficiencies": 0, "proposals": {},
           "waiting_for_you": 0,
           "in_force": 0, "sentences": []}
    stale = 0
    if lineage.present_w4(db):
        out["holds"] = [{"target": t, "reason": r, "by": b, "at": at, "scope": s} for t, r, b, at, s in db.execute(
            "SELECT target, reason, by, at, scope_digest FROM mcs_holds WHERE cleared_at IS NULL ORDER BY at, id")]
        out["deficiencies"] = db.execute("SELECT count(*) FROM mcs_deficiencies WHERE status='open'").fetchone()[0]
        out["proposals"] = dict(db.execute("SELECT state, count(*) FROM mcs_proposals GROUP BY state ORDER BY state"))
        out["waiting_for_you"] = out["proposals"].get(contracts.SUPPORTED, 0)
        tuned = db.execute(
            "SELECT count(*) FROM mcs_profiles p WHERE p.revision=(SELECT max(q.revision) FROM mcs_profiles q WHERE "
            "q.scope_digest=p.scope_digest AND q.parameter=p.parameter) AND p.value_index != ?",
            (registry.PARAMETERS[registry.READING_ERROR].default,)).fetchone()[0]
        # in force is what plasticity.profiles gives the belief path: nothing while the mechanism is not active, even
        # when a latest revision still holds a tuned value (resets a revert or an `off` left to the next session)
        out["in_force"], stale = (tuned, 0) if active else (0, tuned)
    said = out["sentences"]
    said.append({"off": MEASURES_ONLY, "shadow": SHADOW_SENTENCE}.get(mode, PROPOSE_SENTENCE))
    if mode == "propose" and not promoted:
        said.append(REVERTED if reverted else NOT_PROMOTED)
    if why is not None and active:      # not in use: the sentence above already says nothing is suggested or changed
        said.append(not_adapting(out["why"]))
    if out["holds"]:
        said.append(hold_sentence(out["holds"], source_names(db)))
    out["counts_from"] = len(said)      # the sentences from here on count the whole individual's proposals and settings
    by_stage = {}
    for p in proposals or []:
        by_stage[stage(p)] = by_stage.get(stage(p), 0) + 1
    open_ = sum(n for s, n in out["proposals"].items() if STAGE.get(s) in ("checking", "waiting", "approved"))
    fate = open_fate(out)
    applied = out["proposals"].get("applied", 0)
    if (open_ or applied) and fate:     # the next pass withdraws or ends every open one, applied too (lifecycle.step)
        n = open_ + applied
        said.append(f"{n} suggested change{'' if n == 1 else 's'} on record {'is' if n == 1 else 'are'} {fate}."
                    # (not in use: the reset of their changes is said by the sentence on tuned settings below)
                    + ("" if not applied or not out["active"] else
                       f" {applied} of {'it' if n == 1 else 'them'} had been applied: "
                       + ("its change stays in use; only the record of how it was tested ends." if applied == 1 else
                          "their changes stay in use; only the record of how they were tested ends.")))
    elif open_ and proposals is None:   # no rows given (the self-description record): nothing said of their stage
        said.append(f"{open_} suggested change{'' if open_ == 1 else 's'} {'is' if open_ == 1 else 'are'} open "
                    "(`nsf mcs proposals` says where each stands).")
    elif open_:
        for word, words in (("waiting", "{n} suggested change{s} wait{v} for your decision (`nsf mcs proposals`)."),
                             ("approved", "{n} change{s} you approved {w} not in use yet (`nsf mcs proposals`)."),
                             ("checking", "{n} suggested change{s} {w} being checked on new readings before "
                                          "anything is shown to you."),
                             ("expiring", "{n} suggested change{s} {w} past 30 days without your decision or without "
                                          "being put into use, so {it} can no longer be approved or applied; {it} "
                                          "end{v} as expired at the next `nsf mcs session --once` (after `nsf mcs "
                                          "resume`, if changes are paused)."),
                             ("full", "{n} suggested change{s} shown to you cannot be approved, because {its} record "
                                      "has no room left for an approval (`nsf mcs proposals` says how to withdraw "
                                      "{it})."),
                             ("lapsed", "{n} suggested change{s} end{v} at the next `nsf mcs session --once` and "
                                        "can no longer be approved, because {it} {was} made before expired readings "
                                        "stopped being kept on this individual; readings are kept again now, so new "
                                        "suggestions are checked on new readings.")):
            n = by_stage.get(word, 0)
            if n:
                said.append(words.format(n=n, s="" if n == 1 else "s", v="s" if n == 1 else "",
                                         w="is" if n == 1 else "are", it="it" if n == 1 else "they",
                                         was="was" if n == 1 else "were", its="its" if n == 1 else "their"))
    if out["in_force"]:
        n = out["in_force"]
        said.append(f"{n} source{'' if n == 1 else 's'} use{'s' if n == 1 else ''} a tuned setting (`nsf mcs "
                    "history` lists the changes; `nsf mcs plasticity` prints the command that undoes each).")
    if stale:
        said.append(f"Every source uses the standard setting, because the tuning is not in use on this individual; "
                    f"{stale} tuned setting{'' if stale == 1 else 's'} on record {'is' if stale == 1 else 'are'} reset "
                    "at the next `nsf mcs session --once`.")
    return out


def shared_table(db, name) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def section(db, db_path, now, scope, proposals=None):
    """The MCS section for `scope` (see the module docstring), computed from every settled record held now.
    `proposals`: lifecycle.waiting(db, now)'s rows, passed in by `nsf mcs status` (plasticity_view).
    `db_path` is the individual's file (ARCHITECTURE 2 fixes the signature; Wave 1 reads nothing beside the file).
    `now` is the time of the record: it says which readings have passed their lifetime and wait for the clean-up;
    nothing is filtered by it (a reading recorded under a skewed clock still counts). Owner: {"summary":
    [sentences], "settings": {"mcs_observe", "problems"}, "families": {family: {capability, outcome_source, n,
    needed, first_settled, last_settled, and "status": "not enough outcomes" or measure, score, reference (and
    successes for a binary family)}}, "waiting": {family: {status: n}}, "settled_by_the_system_itself": {family:
    {"n"}}, "missing": [sentences], "cleanup": cleanup(), "readings_kept": {consolidation, room,
    stored_outcomes_kept, reason}, "min_outcomes", "plasticity": plasticity_view()}. Agent:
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
    return _owner(db, now, proposals)


__all__ = ["HOLD_WORDS", "KEEP_AGAIN", "SCOPES", "STAGE", "cleanup", "cleanup_sentence", "figure_sentence",
           "hold_sentence", "not_adapting", "not_enough", "open_fate", "plasticity_view", "source_names",
           "section", "waiting", "when"]
