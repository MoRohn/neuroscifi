"""Learning how one person likes to be talked to, at two speeds.

observe() is fast: after each message it writes what the message showed (an instruction, a reaction to the last reply, and,
weakly, the person's own manner). An instruction or reaction counts at once in its conversation; a standing instruction
counts from then on (style.resolve).

consolidate() is slow (idle time, a sleep cycle, `nsf talk reflect`): it looks for a direction that shows across separate
conversations. The earlier two thirds of the conversations propose it; the latest third, not used to propose it, must agree
(HELD_OUT). With a model at hand the person's own earlier messages are answered again with and without the candidate
(replay): it is kept only if it measurably moves replies its way and brings no new problem (grace.py). Then the learning
gate decides (instance/learning_gate.py, Day 1 package 8), and never asks: a change is tried first, in half of the
conversations (state 'trial'), and adopted only when the other half, the person's own baseline, shows no less trouble
(settle_trial); one that touches something sensitive is never learned. A habit moves the manner by one step. Later reactions against it, or a forget that takes its support, retire it. An instruction the person gave
("keep it short") is not a learning: it holds at once, and a habit never overrides it (style.resolve).

Never a signal of success: how long someone talks, that they come back, that they agree, or how strongly they feel. Nothing is
learned from a message about something painful or dangerous."""
from __future__ import annotations

from dataclasses import replace
import json
import re

from ..instance import store as instance_store
from . import compose, cues, grace, style
from . import store

WEIGHT = {"set": 4.0, "said": 3.0, "feedback": 1.0, "manner": 0.2}
MIN_THREADS, MIN_WEIGHT, HELD_OUT = 3, 1.0, 2.0
HALF_LIFE = 90 * 86400.0          # instance/learning_gate.py LIMITS["half_life_days"]
EVERY = 6 * 3600.0
COUNTER = "dialogue_consolidated_at"
REPLAYS = 4
# What replay can measure of a dimension: (reading of grace.facts, sign of the change a +1 habit should bring)
MEASURE = {"length": ("words", 1), "formatting": ("structure", 1), "initiative": ("questions", 1),
           "expressiveness": ("exclamations", 1), "depth": ("words", 1), "focus": ("words", -1)}
_CONTRACTED = re.compile(r"\b(?:\w+'(?:s|re|ve|ll|d|t|m)|gonna|wanna|gotta|kinda|yeah|nah|yep|u|ur|btw|tbh|idk)\b", re.IGNORECASE)


def observe(db, *, person, thread, turn_id, reading, text, after_reply, now, told_only=False, pasted=False) -> list:
    """Write what this message showed (`told_only`: learning is off, so only a standing instruction is kept). Only the
    person's own typed words count (cues.own_words): a page, a file or a tool's output pasted into the message, quoted or
    fenced, never becomes a learning. Caller owns the transaction. Returns the evidence ids."""
    own = cues.own_words(text, pasted=pasted)
    if not own:
        return []
    if own != (text or "").strip():
        text, reading = own, replace(cues.read(own, after_reply=after_reply), situation=reading.situation)
    if reading.cues & {"heavy", "risk"} and not any(d.source == "said" for d in reading.directives):
        return []
    out = []
    for d in reading.directives:
        if re.search(r"\b(?:this once|just this time|on this one)\b", d.said or "", re.I):
            continue
        if told_only and d.source != "said":
            continue
        out.append(store.add_evidence(
            db, person=person, dimension=d.dimension, direction=d.direction, scope=d.scope, source=d.source,
            situation=d.situation if d.scope == "situation" else reading.situation if d.scope == "thread" else "any",
            weight=WEIGHT[d.source], said=d.said if d.source == "said" else None, turn_id=turn_id, thread=thread, now=now))
    if told_only:
        return out
    # the person's own manner: weak, once per conversation and dimension, so no single conversation adds up to much
    seen = {r[0] for r in db.execute("SELECT dimension FROM dialogue_evidence WHERE person=? AND thread=? AND source='manner'",
                                     (person, thread))}
    for dimension, direction in _manner(text, reading).items():
        if dimension not in seen:
            out.append(store.add_evidence(db, person=person, dimension=dimension, direction=direction, scope="thread",
                                          situation=reading.situation, source="manner", weight=WEIGHT["manner"],
                                          turn_id=turn_id, thread=thread, now=now))
    return out


def _manner(text, reading) -> dict:
    """The person's own register where it is plain: casual or formal writing, and joking."""
    out = {}
    if reading.words >= 6 and "technical" not in reading.cues:
        loose = len(_CONTRACTED.findall(text)) + (text[:1].islower()) + ("humour" in reading.cues)
        if loose >= 2:
            out["formality"] = -1
        elif not loose and reading.words >= 20 and re.search(r"\b(?:I would|do not|cannot|could you please|kindly|regarding)\b", text):
            out["formality"] = 1
    if "humour" in reading.cues:
        out["humour"] = 1
    return out


# ---- slow ----------------------------------------------------------------------------------------------------------

def _score(rows, now) -> float:
    """Signed, decayed support: positive for +1, negative for -1."""
    return sum(r["direction"] * r["weight"] * 0.5 ** (max(0.0, now - r["at"]) / HALF_LIFE) for r in rows)


def _threads(rows) -> list:
    seen = {}
    for r in rows:
        seen.setdefault(r["thread"] or r["id"], r["at"])
    return sorted(seen, key=seen.get)


def candidates(evidence, now) -> list:
    """[(dimension, situation, direction, basis)] whose earlier conversations propose it and whose latest, unseen third
    agrees. A situation is proposed only where it differs from, or is all there is of, the general direction."""
    out = []
    usable = [e for e in evidence if e["source"] in ("feedback", "manner", "said") and e["direction"]]
    for dimension in style.DIMENSIONS:
        mine = [e for e in usable if e["dimension"] == dimension]
        general = None
        for situation in ("any", *sorted({e["situation"] for e in mine} - {"any"})):
            rows = mine if situation == "any" else [e for e in mine if e["situation"] == situation]
            order = _threads(rows)
            if len(order) < MIN_THREADS:
                continue
            cut = max(1, len(order) - max(1, len(order) // 3))
            early, late = set(order[:cut]), set(order[cut:])
            formed = _score([e for e in rows if (e["thread"] or e["id"]) in early], now)
            direction = 1 if formed > 0 else -1
            held = [e for e in rows if (e["thread"] or e["id"]) in late]
            agree = sum(e["weight"] for e in held if e["direction"] == direction)
            against = sum(e["weight"] for e in held if e["direction"] != direction)
            total = sum(e["weight"] for e in rows if e["direction"] == direction)
            if total < MIN_WEIGHT or agree <= 0 or agree < HELD_OUT * against:
                continue
            basis = {"conversations": len(order), "support": round(total, 2), "held_out_for": round(agree, 2),
                     "held_out_against": round(against, 2)}
            if situation == "any":
                general = direction
            elif general == direction:
                continue
            out.append((dimension, situation, direction, basis))
    return out


def replay(gateway, db, person, dimension, situation, direction, *, name, limit=REPLAYS, stop=None) -> dict | None:
    """Answer the person's own earlier messages again, with and without the candidate, and measure both. Nothing is
    written. {"measured": bool, "n", "moved", "problems_with", "problems_without"}; None when it was cut short (the person
    came back, the model failed): then nothing is known, and the candidate waits for the next pass."""
    rows = [t for t in store.turns(db, person, limit=60) if (situation in ("any", t["situation"])) and t["situation"] != "heavy"
            and len(t["said"].split()) >= 4 and cues.attributable(t["said"])][-limit:]
    out = {"measured": False, "n": 0, "moved": 0.0, "problems_with": 0, "problems_without": 0}
    if dimension not in MEASURE or len(rows) < 2:
        return out
    from ..inference.gateway import InferenceError
    key, sign = MEASURE[dimension]
    moved = []
    for t in rows:
        if stop is not None and stop():
            return None
        pair = []
        for levels in ({}, {dimension: style.Level(dimension, direction, "habit")}):
            reading = cues.read(t["said"])
            system = compose.system(name=name, reading=reading, situation=t["situation"], levels=levels, notes=())
            try:
                text = gateway.chat(compose.messages(system_text=system, thread=(), said=t["said"]), max_tokens=400,
                                    purpose="conversation_replay", temperature=0.0, timeout=30).text
            except InferenceError:
                return None
            lines = compose.LENGTH[(t["detail"].get("read") or {}).get("length", "few")]
            text, problems = grace.review(text, words=lines, structure_ok=(levels.get("formatting") and direction > 0)
                                          or t["situation"] in ("technical", "task"))
            pair.append((grace.facts(text)[key], len(problems)))
        moved.append((pair[1][0] - pair[0][0]) * sign * direction)
        out["problems_without"] += pair[0][1]
        out["problems_with"] += pair[1][1]
    return out | {"measured": True, "n": len(moved), "moved": round(sum(moved) / len(moved), 2)}


def _retire(db, habit, reason, now):
    db.execute("UPDATE dialogue_habits SET state='retired', reason=?, changed_at=? WHERE id=?",
               (reason, max(now, habit["changed_at"]), habit["id"]))


def recheck(db, now) -> int:
    """Retire every habit on trial or adopted that its person's evidence no longer carries (a forget, a withdrawal) or now
    speaks against (two later conversations reacted the other way), and settle each trial (settle_trial). Caller owns the
    transaction. Returns how many."""
    n = 0
    for (person,) in db.execute("SELECT DISTINCT person FROM dialogue_habits WHERE state IN ('adopted','trial')").fetchall():
        rows = store.evidence(db, person)
        for h in store.habits(db, person, states=("adopted", "trial")):
            mine = [e for e in rows if e["dimension"] == h["dimension"] and h["situation"] in ("any", e["situation"])]
            contrary = {e["thread"] for e in mine if e["source"] in ("feedback", "said") and e["direction"] == -h["direction"]
                        and e["at"] > h["created_at"]}
            # evidence outlives its turn's expiry, so support only ever falls by this person's forget or withdrawal
            support = {e["thread"] or e["id"] for e in mine if e["direction"] == h["direction"]}
            lost = h["basis"].get("conversations", 0) and len(support) < 2
            if len(contrary) >= 2 or lost:
                _retire(db, h, "contradicted" if len(contrary) >= 2 else "support_forgotten", now)
                n += 1
            elif h["state"] == "trial":
                n += settle_trial(db, h, now)
    return n


def _arms(db, habit, since) -> dict:
    """{True: the trial arm, False: the baseline}: per arm its conversations, exchanges and trouble (corrections,
    frustration, re-drafts, and reactions against the habit's dimension), from the person's turns since the trial began."""
    out = {arm: {"threads": set(), "exchanges": 0, "trouble": 0} for arm in (True, False)}
    against = {(e["thread"], e["turn_id"]) for e in store.evidence(db, habit["person"])
               if e["dimension"] == habit["dimension"] and e["source"] in ("feedback", "said")
               and e["direction"] == -habit["direction"] and e["at"] >= since}
    for t in store.turns(db, habit["person"], limit=100_000, since=since):
        if habit["situation"] not in ("any", t["situation"]):
            continue
        treated = learning_gate_arm(habit["id"], t["thread"])
        # Assignment is not exposure. The style may have been masked by a direct instruction,
        # another habit or the per-reply cap. Old turns without provenance cannot qualify a trial.
        detail = t["detail"]
        if "style" not in detail or not detail.get("drafts", 1):
            continue
        dimension = habit["dimension"]
        if treated:
            if detail.get("habit_ids", {}).get(dimension) != habit["id"]:
                continue
        elif dimension in detail["style"]:
            continue
        arm = out[treated]
        cues_seen = set(t["detail"].get("cues", ()))
        arm["threads"].add(t["thread"])
        arm["exchanges"] += 1
        arm["trouble"] += ("correction" in cues_seen) + ("frustration" in cues_seen) + (t["detail"].get("drafts", 1) > 1) \
            + ((t["thread"], t["id"]) in against)
    return out


def learning_gate_arm(habit_id, thread) -> bool:
    from ..instance import learning_gate
    return learning_gate.trial_arm(habit_id, thread)


def settle_trial(db, habit, now) -> int:
    """A habit on trial (instance/learning_gate.py) is settled once each arm has LIMITS["trial_conversations"]
    conversations, or after LIMITS["trial_days"]: adopted when the trial arm's trouble per exchange is no worse than the
    baseline's plus LIMITS["trial_margin"], else retired `worsened`; too few to compare by then: retired `unmeasured`.
    It shows harm when it is clear, never a gain. Caller owns the transaction. Returns 1 when it retired the habit."""
    from ..instance import learning_gate
    limits = learning_gate.LIMITS
    since = float(habit["basis"].get("trial_at", habit["created_at"]))
    arms = _arms(db, habit, since)
    enough = all(len(a["threads"]) >= limits["trial_conversations"] for a in arms.values())
    if not enough and now - since < limits["trial_days"] * 86400.0:
        return 0
    if not enough:
        _retire(db, habit, "unmeasured", now)
        return 1
    rate = {arm: a["trouble"] / a["exchanges"] for arm, a in arms.items()}
    basis = habit["basis"] | {"trial": {arm: {"conversations": len(a["threads"]), "exchanges": a["exchanges"],
                                              "trouble": a["trouble"]} for arm, a in (("with", arms[True]),
                                                                                      ("without", arms[False]))}}
    if rate[True] > rate[False] + limits["trial_margin"]:
        _retire(db, habit, "worsened", now)
        return 1
    for other in store.habits(db, habit["person"]):
        if (other["dimension"], other["situation"]) == (habit["dimension"], habit["situation"]):
            _retire(db, other, "replaced", now)
    db.execute("UPDATE dialogue_habits SET state='adopted', basis=?, changed_at=? WHERE id=?",
               (json.dumps(basis, sort_keys=True), max(now, habit["changed_at"]), habit["id"]))
    return 0


def due(db, now) -> bool:
    """EVERY has passed since the last pass, and something was observed since, or left unexamined by a pass cut short,
    or something said has outlived keep_days (its expiry waits neither for new conversation nor for learning to be on)."""
    from . import config
    last = instance_store.counter(db, COUNTER)
    if now - last < EVERY:
        return False
    old = now - config.get(db)["keep_days"] * 86400.0
    return db.execute("SELECT 1 FROM dialogue_evidence WHERE at>? UNION ALL SELECT 1 FROM dialogue_turns WHERE at<? "
                      "UNION ALL SELECT 1 FROM dialogue_evidence e JOIN dialogue_turns t ON t.id=e.turn_id "
                      "WHERE t.examined=0 LIMIT 1", (last, old)).fetchone() is not None


def consolidate(db, now, *, gateway=None, name="Neuro", stop=None) -> dict:
    """One pass over every person. The model calls run outside any transaction; each person's changes are one write.
    Each candidate passes the learning gate (instance/learning_gate.py): automatic, it starts on trial; never, it is
    retired `not_learnable`; wait, nothing is written. Nobody is asked. A person who chose not to keep signs of how they
    talk (the dialogue setting `learn`) is not looked at."""
    from ..instance import learning_gate
    from . import config
    learning_gate.ensure(db, now)
    cfg, cut = config.get(db), False
    out = {"expired": store.expire(db, now, cfg["keep_days"]), "adopted": 0, "retired": 0, "refused": 0}
    if cfg["learn"]:
        for person in store.persons(db):
            if not config.get(db, person)["learn"]:
                continue
            if cut or stop is not None and stop():
                cut = True
                break
            held = {(h["dimension"], h["situation"]): h for h in store.habits(db, person, states=("adopted", "trial"))}
            retired = store.habits(db, person, states=("retired",))
            tried = {(h["dimension"], h["situation"], h["direction"], h["basis"].get("conversations")) for h in retired}
            refused = {(h["dimension"], h["situation"], h["direction"])
                       for h in retired if h["reason"] in ("withdrawn", "not_learnable")}
            kept = []
            evidence = store.evidence(db, person)
            for dimension, situation, direction, basis in candidates(evidence, now):
                current = held.get((dimension, situation))
                if (current and current["direction"] == direction) or \
                        (dimension, situation, direction) in refused or \
                        (dimension, situation, direction, basis["conversations"]) in tried:
                    continue
                if learning_gate.tier(db, learning_gate.manner_change(
                        db, person, dimension, situation, direction, basis,
                        before=current["direction"] if current else 0), now=now).tier == "wait":
                    continue                     # not yet: nothing is tried or written
                test = replay(gateway, db, person, dimension, situation, direction, name=name, stop=stop) if gateway else None
                if gateway and test is None:
                    cut = True
                    break
                ok = test is None or not test["measured"] or (
                    test["moved"] > 0 and test["problems_with"] <= test["problems_without"])
                kept.append((dimension, situation, direction, basis | ({"replay": test} if test else {}), ok))
            with instance_store.write(db):
                # Replay can take seconds. A new decision or withdrawal invalidates its inputs.
                if kept and (not config.get(db, person)["learn"] or store.evidence(db, person) != evidence
                             or store.habits(db, person, states=("retired",)) != retired
                             or {(h["dimension"], h["situation"]): h for h in
                                 store.habits(db, person, states=("adopted", "trial"))} != held):
                    cut = True
                    continue
                for dimension, situation, direction, basis, ok in kept:
                    said = _learn_one(db, person, dimension, situation, direction, basis, ok, held, now)
                    out[said] = out.get(said, 0) + 1
                out["retired"] += recheck(db, now)
                instance_store.bump_state_version(db)
    with instance_store.write(db):
        if not cut:                        # those of people who switched learning off too: they are never due
            db.execute("UPDATE dialogue_turns SET examined=1 WHERE examined=0")
        # a pass cut short is due again in a quarter of the time, not at once
        db.execute("INSERT INTO counters(name,value) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                   (COUNTER, int(now - (0.75 * EVERY if cut else 0))))
    return out


def _learn_one(db, person, dimension, situation, direction, basis, ok, held, now) -> str:
    """Write one candidate as the gate decides it (consolidate's docstring). Caller owns the transaction. Returns the
    count it adds to: adopted (on trial), refused, retired or waited."""
    from ..instance import learning_gate as gate

    def insert(state, reason, extra=None):
        hid = store.new_id("db_")
        db.execute("INSERT INTO dialogue_habits(id,person,dimension,situation,direction,state,basis,reason,created_at,"
                   "changed_at) VALUES(?,?,?,?,?,?,?,?,?,?)", (hid, person, dimension, situation, direction, state,
                                                               json.dumps(basis | (extra or {}), sort_keys=True), reason,
                                                               now, now))
        return hid
    if not ok:
        insert("retired", "replay_refused")
        return "refused"
    current = held.get((dimension, situation))
    change = gate.manner_change(db, person, dimension, situation, direction, basis,
                                before=current["direction"] if current else 0)
    decision = gate.tier(db, change, now=now)
    if decision.tier == "never":
        insert("retired", "not_learnable")
        return "retired"
    if decision.tier != "automatic":
        return "waited"
    if current is not None:              # the other direction: the habit in use stops while this one is tried
        _retire(db, current, "replaced", now)
    insert("trial", "", {"auto_at": now, "trial_at": now})
    return "adopted"


def asleep(db, now, *, stop=None) -> dict:
    """Sleep's share of the slow pass: with an answer model set up only the expiry, because the habits then wait for the
    worker's idle pass, which tests them by replay; with none, the whole pass. Sleep itself never calls a model."""
    from ..inference import config as iconfig
    from . import config
    model = iconfig.get_config(db)
    if model.configured and model.reasoning:
        return {"expired": store.expire(db, now, config.get(db)["keep_days"])}
    return consolidate(db, now, gateway=None, stop=stop)


def health(db, person, now, *, days=14) -> dict:
    """How conversation has been going, for the person and for Neuro's own view of itself: counts over the last `days` and the
    same before, so a drift shows. Counts of trouble, never of engagement."""
    def span(lo, hi):
        rows = [t for t in store.turns(db, person, limit=2000, since=lo) if t["at"] < hi]
        c = [set(t["detail"].get("cues", ())) for t in rows]
        n = len(rows)
        return {"exchanges": n, "misread": sum("correction" in x for x in c), "frustrated": sum("frustration" in x for x in c),
                "redrawn": sum(t["detail"].get("drafts", 1) > 1 for t in rows),
                "median_words": sorted(t["detail"].get("words", 0) for t in rows)[n // 2] if n else 0}
    return {"now": span(now - days * 86400, now + 1), "before": span(now - 2 * days * 86400, now - days * 86400)}


__all__ = ["COUNTER", "EVERY", "asleep", "candidates", "consolidate", "due", "health", "observe", "recheck", "replay",
           "settle_trial"]
