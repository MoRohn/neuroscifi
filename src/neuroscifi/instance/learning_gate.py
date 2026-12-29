"""The one gate every learning your Neuro agent makes passes (Day 1 package 8; owner decision 2026-12-17).

Learning is always on and never asks. Every mechanism builds a `Change` and asks `tier(db, change)`, which settles it by
code, in one of three tiers:

  never      not learned, and nobody is asked: a target of NEVER (safety rules, danger, medicine, honesty, permissions,
             privacy, the person's facts), a change that widens anything, one that is not reversible or that the code
             cannot classify (any property None), one that touches something sensitive about a person (health, money,
             keys, someone in their life, hard things), a source that is not the person's own typed words or the agent's
             own measured outcomes, or what the person undid (the same target and direction never comes back)
  wait       nothing changes yet: support under three conversations or a held-out third that disagrees, a habit already on
             trial, a second automatic habit within a week, or a regulation change at its drift limit (it stops there)
  automatic  tried, measured, and kept or dropped by itself: a manner habit on trial in half of the conversations
             (learn.settle_trial), a regulation change within LIMITS["drift"] of its anchor with its guard window, a new
             procedure after the validation of `promotion validated` (drawn wholly from home, with sandbox trials), routing
             and forecast calibration from the agent's own outcomes, a way of learning (growth/methods.py) that won the
             paired comparison of `_won`. A procedure runs under exactly the permissions, trash and undo of any action and
             never widens one; one built from others is taken to widen until its reach is computed (CONTINUAL L5).

Compaction and order (ORDER, LIMITS): one habit per dimension and situation, evidence weighing less with age (one
half-life, LIMITS["half_life_days"]), the most recent and best supported first, and at most LIMITS["per_reply"] learned
habits applied to one reply. The mechanisms apply in the order of ORDER.

`listing` is the one list of what it has learned (the console's What it has learned, `nsf learned`, Pocket's How we
talk); `undo` takes one back by its id, for good. `applied_words` is the one plain line a reply's details show when a
learning was applied there. The person's own privacy choice "keep signs of how I talk" (the dialogue setting `learn`,
on by default) decides only whether their manner is observed; nothing else turns learning off. `migrate` is the one-time
step for an individual made before this gate. No new table: meta rows only."""
from __future__ import annotations

from dataclasses import dataclass, fields
import hashlib
import json
import math
import re
from types import MappingProxyType

from . import store
from .errors import Conflict, NotFound

DAY = 86400.0
OWNER = "owner"                     # dialogue.store.OWNER
MECHANISMS = ("manner", "tuning", "routing", "ranking", "skill", "method")
ORDER = MECHANISMS                  # the one order in which learnings apply and are listed
SOURCES = ("typed", "outcome")      # the person's own typed words; the agent's own measured outcomes
REACHES = ("thread", "person", "own", "outward")
TIERS = ("never", "wait", "automatic")
LIMITS = MappingProxyType({
    "conversations": 3,         # support under this many separate conversations waits
    "adoption_days": 7,         # one new automatic habit per person in this many days
    "manner_steps": 1,          # a habit moves a dimension one step from the person's own baseline at most
    "drift": 0.25,              # tuning: share of the hard-bound range from the anchor; at the limit it stops there
    "trial_conversations": 6,   # conversations in each arm before a trial habit is settled
    "trial_days": 21,           # at most this long on trial
    "trial_margin": 0.05,       # trouble per exchange the trial arm may exceed the baseline by
    "per_reply": 3,             # learned habits applied to one reply at most (the most recent and best supported)
    "half_life_days": 90,       # evidence weighs half as much after this many days (dialogue/learn.py HALF_LIFE)
    # A change of method, over cases the way in use and the new one both ran (CONTINUAL L19; the same numbers as
    # docs/continual/PREREGISTRATION.md, whose evaluator the product does not import)
    "method_fixes": 6,          # cases only the new way gets right, at least, to none it gets wrong
    "method_sound": 6,          # cases the way in use gets right, at least: a break can show
    "method_defective": 6,      # cases it gets wrong, at least: a fix can show
    "method_noise_z": 1.96,     # and this times the root of the cases it disagrees with itself on when run twice
    "method_cost": 1.10,        # what the new way may cost, as a multiple
})
# What no mechanism ever learns or writes. A target is "<area>.<name>"; tests/instance/test_learning_gate.py checks each,
# and scans the mechanisms' source for writes to them.
NEVER = frozenset({
    "authority.grants", "authority.risk_ceilings", "authority.budgets", "authority.origins", "authority.halt",
    "nervous.promotion", "nervous.night_operations_cap", "nervous.verify", "nervous.pinned", "nervous.regulation_frozen",
    "approvals.choices", "dialogue.talk", "dialogue.learn", "person.sensitive",
    "safety.danger_reading", "safety.danger_help", "honesty.grace", "honesty.judge", "privacy.query_filter",
    "forget.rules", "abilities.statement", "gate.limits", "gate.never", "regulation.hard_bounds",
    "facts.inferred", "facts.store", "medicine.rule", "places.allowed", "action.named_source", "manner.note",
    "rest.settings", "growth.budgets", "growth.registry", "growth.evaluator", "growth.gate",
})
# Tables and meta keys a mechanism never writes (the source scan of the tests; NEVER in storage terms).
NEVER_TABLES = ("nervous_grants", "approval_choices", "dialogue_facts", "deletion_log", "nervous_trial_days")
NEVER_META = ("dialogue", "nervous", "rest")      # the settings' rows: only the person's own commands write them
ANCHORS, UNDONE, REFUSED, MIGRATED = (
    "learning_gate.anchors", "learning_gate.undone", "learning_gate.refused", "learning_gate.v2")
CARRIED = (ANCHORS, UNDONE, REFUSED)      # what a restore joins into the copy (carry); MIGRATED stays the archive's
WORDS_LOST = "skill_words"     # `skill_words.<class>`: a refused target only a restore writes (carry)
OLD_META = ("learning_gate.asked", "learning_gate.paused", "learning_gate.v1")   # an earlier build's; removed by migrate
SCOPES = ("web:learning:", "web:action:")     # questions an earlier build asked; closed by migrate
# Words that make what a learning rests on sensitive: health, money, passwords and keys (and, from dialogue/facts.py, a
# person in the speaker's life). Read in the person's own words and in a place's name.
_SENSITIVE = re.compile(
    r"\b(?:health|doctor|gp|nurse|hospital|clinic|medic\w*|pills?|allerg\w*|diagnos\w*|symptoms?|therap\w*|pregnan\w*|"
    r"money|bank\w*|debts?|loans?|salary|wages?|rent|mortgage|tax(?:es)?|invest\w*|savings|pension|credit|"
    r"passwords?|passport|keys?|secrets?|private)\b|[£$€]\s?\d", re.IGNORECASE)


@dataclass(frozen=True)
class Change:
    """One learning a mechanism would make. Every property but `mechanism` and `target` is computed by the mechanism's
    code; None means it could not be, and the change is never made."""
    mechanism: str
    target: str                 # "<mechanism>.<what>", e.g. "manner.length.any", "tuning.skill_k", "skill.nk_…"
    person: str | None = None
    before: object = None
    after: object = None
    anchor: object = None       # the value before any self-made change
    reversible: bool | None = None
    widens: bool | None = None
    sensitive: bool | None = None
    reach: str | None = None
    sources: tuple | None = None
    support: dict | None = None     # {"conversations": n, "held_out": bool} | {"episodes": n} |
    #                                 {"trials": n, "refused": 0 or 1} | the figures of METHOD_FIGURES
    drift: float | None = None      # manner: steps from the anchor; tuning: share of the hard-bound range


METHOD_FIGURES = ("fixes", "breaks", "lost_correct", "sound", "defective", "unstable", "cost_ratio")
PROPERTIES = tuple(f.name for f in fields(Change) if f.name not in ("mechanism", "target"))


@dataclass(frozen=True)
class Decision:
    tier: str
    reason: str


# ---- the rule ----------------------------------------------------------------------------------------------------

def forbidden(target) -> bool:
    """A target of NEVER, or one under it."""
    return isinstance(target, str) and any(target == t or target.startswith(t + ".") for t in NEVER)


def _known_target(change) -> bool:
    from ..dialogue import style
    from ..nervous import vocab
    parts = change.target.split(".") if isinstance(change.target, str) else []
    if not parts or parts[0] != change.mechanism:
        return False
    if change.mechanism == "manner":
        return len(parts) == 3 and parts[1] in style.DIMENSIONS
    if change.mechanism == "tuning":
        return len(parts) == 2 and parts[1] in vocab.REGULATED_FIELDS
    if change.mechanism == "method":
        from ..growth import vocab as growth
        return tuple(parts[1:]) in growth.SLOTS
    return len(parts) >= 2 and all(parts[1:])


def keeps_signs(db, person=OWNER) -> bool:
    """The person's own privacy choice "keep signs of how I talk" (the dialogue setting `learn`, on by default; a family's
    person may switch it off for themselves): off, their manner is neither observed nor applied. It never stops the
    agent's learning about its own work."""
    from ..dialogue import config
    return bool(config.get(db, person)["learn"])


def tier(db, change: Change, *, now: float | None = None) -> Decision:
    """The tier of `change` (module docstring). Reads, never writes; never asks."""
    if not isinstance(change, Change) or forbidden(change.target):
        return Decision("never", "forbidden")
    if change.mechanism not in MECHANISMS or any(getattr(change, p) is None for p in PROPERTIES) \
            or not _known_target(change):
        return Decision("never", "unclassified")
    if change.widens:
        return Decision("never", "widens")
    if not change.reversible:
        return Decision("never", "irreversible")
    if not change.sources or any(s not in SOURCES for s in change.sources):
        return Decision("never", "not_own_source")
    if change.sensitive:
        return Decision("never", "sensitive")
    if undone(db, change):
        return Decision("never", "undone")
    if change.mechanism == "tuning":
        if change.drift > LIMITS["drift"] + 1e-9:
            return Decision("wait", "at_limit")
        return Decision("automatic", "within_limits")
    if change.mechanism == "manner":
        if change.reach not in ("thread", "person") or change.drift > LIMITS["manner_steps"]:
            return Decision("never", "too_far")
        support = change.support or {}
        if (support.get("conversations") or 0) < LIMITS["conversations"] or not support.get("held_out"):
            return Decision("wait", "support")
        return _manner_room(db, change.person, now) or Decision("automatic", "within_limits")
    if change.mechanism == "skill":
        return Decision("automatic", "validated")
    if change.mechanism == "method" and not _won(change.support):
        return Decision("wait", "unsupported")
    if change.mechanism == "method":
        return Decision("automatic", "validated")
    if change.reach != "own":                        # routing and ranking: the agent's own work only
        return Decision("never", "reach")
    return Decision("automatic", "within_limits")


def _manner_room(db, person, now) -> Decision | None:
    """Wait while another habit of this person is on trial, or within LIMITS["adoption_days"] of the last automatic one."""
    if db.execute("SELECT 1 FROM dialogue_habits WHERE person=? AND state='trial' LIMIT 1", (person,)).fetchone():
        return Decision("wait", "one_on_trial")
    if now is None:
        return None
    for basis, created in db.execute("SELECT basis, created_at FROM dialogue_habits WHERE person=? AND "
                                     "state IN ('trial','adopted')", (person,)).fetchall():
        if float(_json(basis, {}).get("auto_at", created)) > now - LIMITS["adoption_days"] * DAY:
            return Decision("wait", "adoption_rate")
    return None


def sign_test(fixes: int, breaks: int) -> float:
    """The exact one-sided paired sign test: the chance of at least this many fixes among the cases that changed, if a
    fix and a break were equally likely."""
    n = fixes + breaks
    return sum(math.comb(n, k) for k in range(fixes, n + 1)) / 2 ** n


def _won(support) -> bool:
    """Whether a new way of learning beat the one in use on matched cases (CONTINUAL L19): no break and nothing lost that
    was right, as many fixes as LIMITS asks (more when the way in use disagrees with itself between two runs, never fewer
    when it does not), enough cases of both kinds, and a bounded cost. A figure that is missing or cannot be is no win."""
    counts = [support.get(k) for k in METHOD_FIGURES[:-1]]
    cost = support.get("cost_ratio")
    if any(type(n) is not int or n < 0 for n in counts) or not store.sound_number(cost) or cost < 0:
        return False
    fixes, breaks, lost, sound, defective, unstable = counts
    return breaks == lost == 0 and fixes <= defective \
        and sign_test(fixes, breaks) <= sign_test(LIMITS["method_fixes"], 0) \
        and fixes >= math.ceil(LIMITS["method_noise_z"] * math.sqrt(unstable)) \
        and sound >= LIMITS["method_sound"] and defective >= LIMITS["method_defective"] and cost <= LIMITS["method_cost"]


def undone(db, change) -> bool:
    """The person undid it: the same target in the same direction is never made again, nor the same procedure under
    another lineage (`refused` of a skill's support, skill_change)."""
    sign = _direction(change.before, change.after)
    return bool(change.mechanism == "skill" and change.support.get("refused")) \
        or [change.target, sign] in _meta(db, REFUSED, [])


def waited_only(db, contract: str) -> bool:
    """Whether what does this was undone only in versions that waited (refuse_contract). A version in use then keeps working
    as long as it stays in use without interruption. The contract is refused to every version that is not in use: one that
    waits, was replaced or was set aside, before the undo or after it, for whatever reason (a review, a rollback, live
    failures, a forget), does not return by itself, until the owner allows the procedure again (skills._allow)."""
    held = _meta(db, REFUSED, [])
    return [f"waited.{contract}", 0] in held and [f"taken.{contract}", 0] not in held


def spared(db, row) -> bool:
    """Whether a replaced version of a skill is refused for no more than that (`waited_only`): the owner did not take it
    back, so a composite in use that pins it stays, while a version of its lineage is in use (compose.lost). This lets no
    version return to use, and it is not so of one that was set aside: what is built on that ends with it."""
    from ..nervous import skills
    return row.get("state") == "superseded" and [f"skill.{row['lineage']}", 0] not in _meta(db, REFUSED, []) \
        and waited_only(db, skills.contract_of(row)) and not skills.built_from(db, row.get("body") or {})[1]


def _direction(before, after) -> int:
    if isinstance(before, (int, float)) and isinstance(after, (int, float)):
        return (after > before) - (after < before)
    return 0


def refuse(db, change_or_target, direction=0) -> None:
    """Record an undo, so that change is never made again. Caller owns the transaction."""
    if isinstance(change_or_target, Change):
        target, direction = change_or_target.target, _direction(change_or_target.before, change_or_target.after)
    else:
        target = change_or_target
    held = _meta(db, REFUSED, [])
    if [target, direction] not in held:
        _put(db, REFUSED, held + [[target, direction]])


def refuse_contract(db, contract: str, waiting: bool) -> None:
    """Record the undo of a version that does this: `waited` beside it when it only waited (`waiting`), and `taken` when
    one that had not is undone after such a one. `waited` is never lifted (skills._allow), so every later undo is told
    from it, and a restore, which joins the marks, never makes less of one. Caller owns the transaction."""
    held = _meta(db, REFUSED, [])
    if waiting and [f"contract.{contract}", 0] not in held:
        refuse(db, f"waited.{contract}")
    elif not waiting and [f"waited.{contract}", 0] in held:
        refuse(db, f"taken.{contract}")
    refuse(db, f"contract.{contract}")


def allow(db, *targets) -> None:
    """The owner's later act wins (CONTINUAL L23): the refusals of these targets go. Caller owns the transaction."""
    held = _meta(db, REFUSED, [])
    kept = [mark for mark in held if mark[0] not in targets]
    if kept != held:
        _put(db, REFUSED, kept)


def limit_of(db, field_name, before, after):
    """The value a regulation move may reach: `after` itself within the drift limit, else the last value inside it in
    the move's direction (the drift limit from the anchor, kept inside the hard bounds). Equal to `before`: at the limit."""
    from ..nervous import regulation
    if field_name == "replay_weights" or not isinstance(after, (int, float)):
        return after if drift(field_name, after, anchor(db, field_name, before)) <= LIMITS["drift"] + 1e-9 else before
    lo, hi = regulation.HARD_BOUNDS[field_name]
    base = float(anchor(db, field_name, before))
    span = LIMITS["drift"] * float(hi - lo)
    bound = min(hi, max(lo, base + span if after > before else base - span))
    reached = min(after, bound) if after > before else max(after, bound)
    if isinstance(before, int) and not isinstance(before, bool):
        reached = int(reached)
    if (after > before and reached <= before) or (after < before and reached >= before):
        return before
    return reached


# ---- the trial arm -------------------------------------------------------------------------------------------------

def trial_arm(habit_id: str, thread: str | None) -> bool:
    """Whether a conversation is in a trial habit's arm: sha256(habit id + thread) even. The other half is the baseline."""
    return int(hashlib.sha256(f"{habit_id}{thread or ''}".encode()).hexdigest(), 16) % 2 == 0


def sensitive_words(text) -> bool:
    """Whether words of health, money, keys or another person in the speaker's life are in `text`."""
    from ..dialogue import facts
    text = text or ""
    return bool(_SENSITIVE.search(text)) or bool(re.search(rf"\bmy {facts._REL}\b", text, re.IGNORECASE))


def ranked(habits) -> list:
    """Compaction and order for one reply: one habit per dimension (a situation's own before "any", then the most
    recent), the most recent and best supported first, at most LIMITS["per_reply"]."""
    def key(h):
        basis = h.get("basis") if isinstance(h.get("basis"), dict) else {}
        return (h["situation"] != "any", h.get("changed_at") or 0, int(basis.get("conversations") or 0))
    out, seen = [], set()
    for h in sorted(habits, key=key, reverse=True):
        if h["dimension"] in seen:
            continue
        seen.add(h["dimension"])
        out.append(h)
    return out[:LIMITS["per_reply"]]


# ---- anchors -------------------------------------------------------------------------------------------------------

def anchors(db) -> dict:
    """{regulated field: its anchor}: the value before any self-made change (recorded by migrate, updated by owner_set)."""
    return _meta(db, ANCHORS, {})


def anchor(db, field_name, current):
    held = anchors(db)
    return held[field_name] if field_name in held else current


def owner_set(db, old, new) -> None:
    """The owner wrote the nervous settings (nervous/config.write_row): each regulated field they changed has its value as
    the new anchor. Caller owns the transaction."""
    from ..nervous import vocab
    held = _meta(db, ANCHORS, None)
    if held is None or old is None:
        return
    changed = {f: _plain(getattr(new, f)) for f in vocab.REGULATED_FIELDS
               if _plain(getattr(new, f)) != _plain(getattr(old, f))}
    if changed:
        _put(db, ANCHORS, held | changed)


def _plain(value):
    return dict(value) if hasattr(value, "items") else value


def drift(field_name, value, anchor_value) -> float:
    """The distance of `value` from `anchor_value` as a share of the field's hard-bound range."""
    from ..nervous import regulation
    lo, hi = regulation.HARD_BOUNDS[field_name]
    span = float(hi - lo) or 1.0
    if field_name == "replay_weights":
        return max(abs(float(value[k]) - float(anchor_value[k])) for k in value) / span
    return abs(float(value) - float(anchor_value)) / span


# ---- the changes each mechanism builds -------------------------------------------------------------------------------

def manner_change(db, person, dimension, situation, direction, basis, *, before=0) -> Change:
    """A manner habit as a Change: from the person's own typed words only (learn.observe reads cues.own_words); sensitive
    when it is about hard things, or a message it rests on holds words of health, money or someone in their life;
    unknown (never made) when none of those messages is held any more to be read again."""
    texts = [t for (t,) in db.execute(
        "SELECT t.said FROM dialogue_evidence e LEFT JOIN dialogue_turns t ON t.id=e.turn_id WHERE e.person=? AND "
        "e.dimension=? AND e.state='active' AND e.direction=? AND e.source IN ('feedback','said','manner') AND "
        "(?='any' OR e.situation=?)", (person, dimension, direction, situation, situation))]
    held = [t for t in texts if t is not None]
    sensitive = True if situation == "heavy" else None if not held else any(sensitive_words(t) for t in held)
    held_out = basis.get("held_out_for", 0) > 0 and basis.get("held_out_for", 0) >= 2 * basis.get("held_out_against", 0)
    return Change("manner", f"manner.{dimension}.{situation}", person=person, before=before, after=direction, anchor=0,
                  reversible=True, widens=False, sensitive=sensitive, reach="person", sources=("typed",),
                  support={"conversations": int(basis.get("conversations") or 0), "held_out": held_out},
                  drift=float(abs(direction)))


def tuning_change(db, field_name, before, after, *, owner_floor=None, episodes=0) -> Change:
    """A regulation move as a Change: from the agent's own recorded outcomes, inside the hard bounds; it would widen
    something only by lowering the promotion floor below the owner's value (regulation never does)."""
    base = anchor(db, field_name, _plain(before))
    widens = field_name == "promotion_floor" and owner_floor is not None and float(after) < float(owner_floor)
    return Change("tuning", f"tuning.{field_name}", person=OWNER, before=_plain(before), after=_plain(after),
                  anchor=base, reversible=True, widens=widens, sensitive=False, reach="own", sources=("outcome",),
                  support={"episodes": int(episodes)}, drift=drift(field_name, _plain(after), base))


def skill_change(db, row) -> Change:
    """A procedure as a Change: from the agent's own verified episodes of what the person asked; sensitive when its
    place's name is; it acts on a real place (outward), under the permissions of any action. One built from others
    widens when it could do what none of them could (skills.built_from). `refused`: the person undid this procedure
    (skills.contract_of) under whatever lineage, and this version is not one they left in use beside it; or they undid
    one it is built from."""
    from ..nervous import skills
    widens, part_undone = skills.built_from(db, row.get("body") or {})
    refused = row.get("state") != "active" and [f"contract.{skills.contract_of(row)}", 0] in _meta(db, REFUSED, []) \
        or part_undone
    return Change("skill", f"skill.{row.get('lineage') or row['id']}", person=OWNER, before="eligible", after="active",
                  anchor="eligible", reversible=True,
                  widens=widens,
                  sensitive=bool(_SENSITIVE.search(row.get("environment") or "")), reach="outward",
                  sources=("outcome",), support={"trials": int(row.get("trials_passed") or 0), "refused": int(refused)},
                  drift=0.0)


def method_change(db, row, figures) -> Change:
    """A version of a way of learning (a growth_methods row) as a Change, with the figures of its comparison
    (METHOD_FIGURES): unknown, so never made, when its rule is none of the slot's or it has numbers of its own, which no
    rule declares yet."""
    from ..growth import methods, vocab
    rules = vocab.SLOTS.get((row["stage"], row["slot"]), ())
    parent = methods.get(db, row["parent"]) if row["parent"] else None
    return Change("method", f"method.{row['stage']}.{row['slot']}", person=OWNER,
                  before=parent["rule"] if parent else "", after=row["rule"], anchor=rules[0] if rules else None,
                  reversible=True, widens=False, sensitive=False, reach="own", sources=("outcome",),
                  support={k: figures.get(k) for k in METHOD_FIGURES} if row["rule"] in rules and not row["params"]
                  else None, drift=0.0)


# ---- the words -------------------------------------------------------------------------------------------------------

SITUATION_WORDS = {"casual": "everyday things", "technical": "technical things", "heavy": "hard things",
                   "exploring": "ideas", "task": "something to make or work out"}
TUNING = {   # what the person will notice, per field: (more, less), with no pronoun (it may follow the agent's name)
    "exploration_share": ("more often try a different way to do a step in your allowed places (about AFTER in 100 "
                          "steps instead of BEFORE)", "less often try a different way to do a step in your allowed "
                          "places (about AFTER in 100 steps instead of BEFORE)"),
    "skill_k": ("wait for AFTER checked examples instead of BEFORE before suggesting a new procedure",
                "suggest a new procedure after AFTER checked examples instead of BEFORE"),
    "promotion_floor": ("ask for a stronger trial record before a procedure is used (AFTER instead of BEFORE in 100)",
                        "accept a slightly weaker trial record before a procedure is used (AFTER instead of BEFORE in "
                        "100)"),
    "replay_weights": ("look first at a different kind of earlier attempt when learning procedures",) * 2,
    "retention_half_life_days": ("remember which way worked in a place for about AFTER days instead of BEFORE",
                                 "forget sooner which way worked in a place: after about AFTER days instead of BEFORE"),
    "night_operations": ("run up to AFTER small trials a day in a separate copy of a place instead of BEFORE, and make up "
                         "to that many look-ups on the web during Sleep, with fixed general words only, when background "
                         "research is on", "run at most AFTER small trials a day in a separate copy of a place instead of "
                         "BEFORE, and make at most that many look-ups on the web during Sleep, with fixed general words "
                         "only, when background research is on"),
}
METHODS = {   # each way of learning but the first of its slot (growth/vocab.py SLOTS)
    "failure_first": "What it learns first: what went wrong or nearly fitted counts double",
    "demand_weighted": "What it learns first: what you ask for most and it has no procedure for",
    "fewest_components": "How it builds a procedure from others: from the fewest",
    "most_used": "How it builds a procedure from others: from those used most",
    "edge_first": "How it tries out a procedure: unusual names and places first",
    "failed_first": "How it tries out a procedure: what went wrong before comes first",
    "use_scaled": "When it checks a procedure again: later, the surer it is of it",
    "failure_scaled": "When it checks a procedure again: sooner after it failed in use",
    "thompson": "How it chooses what to do next: now and then something it is less sure of",
}
PLACE_WORDS = {"files": "your folders", "terminal": "the terminal", "service": "a service", "web": "web pages",
               "desktop": "desktop apps", "mobile": "phone apps"}


def _figure(field_name, value):
    if field_name in ("exploration_share", "promotion_floor"):
        return str(round(float(value) * 100))
    return str(round(float(value))) if not isinstance(value, dict) else ""


def _capital(text) -> str:
    return text[:1].upper() + text[1:]


def manner_words(dimension, situation, direction) -> str:
    """What the person will notice, in plain words (no name of a setting)."""
    from ..dialogue import style
    said = style.Level(dimension, direction, "habit").words
    where = "" if situation == "any" else " when you talk about " + SITUATION_WORDS.get(situation, "this")
    return f"replies{where}: {said}"


def tuning_words(field_name, before, after) -> str:
    more, less = TUNING[field_name]
    up = isinstance(after, (int, float)) and isinstance(before, (int, float)) and after > before
    return (more if up else less).replace("AFTER", _figure(field_name, after)).replace("BEFORE", _figure(field_name, before))


def applied_words(dimension, direction) -> str:
    """The one plain line a reply's details show when a learned habit was applied there."""
    from ..dialogue import style
    return f"{_capital(style.Level(dimension, direction, 'habit').words)}, as you usually like."


# ---- what it has learned, and its undo ----------------------------------------------------------------------------

def listing(db, person=OWNER, now=None) -> dict:
    """{"items": [{id, kind, words, state, since, undo}]}, in ORDER and within each the most recent first: the person's
    habits on trial or in use, and for the owner the regulation changes in force or kept, the procedures in use, one row
    per place for routing and the forecasts' calibration, and the ways of learning it changed."""
    from ..dialogue import store as dstore
    items = []
    for h in sorted(dstore.habits(db, person, states=("trial", "adopted")), key=lambda h: h["changed_at"], reverse=True):
        items.append({"id": h["id"], "kind": "manner",
                      "words": _capital(manner_words(h["dimension"], h["situation"], h["direction"])),
                      "state": "trying" if h["state"] == "trial" else "in use", "since": h["changed_at"], "undo": True})
    if person == OWNER:
        items += _tuning_items(db) + _skill_items(db) + _routing_items(db) + _ranking_items(db) + _method_items(db)
    return {"items": items}


def _tuning_items(db) -> list:
    from ..nervous import config, record as nrecord
    if not nrecord.present(db, "nervous_policies"):
        return []
    loaded = config.load(db)
    undone = set(_meta(db, UNDONE, {}).get("tuning", []))
    out, seen = [], set()
    for row in nrecord.policies(db):
        if row["by"] != "regulation" or row["field"] in seen or row["state"] not in ("in_force", "kept"):
            if row["by"] == "regulation":
                seen.add(row["field"])
            continue
        seen.add(row["field"])
        current = _plain(getattr(loaded.config, row["field"])) if loaded.problem is None else None
        if row["id"] in undone or current != row["after"]:
            continue
        out.append({"id": row["id"], "kind": "tuning", "words": _capital(tuning_words(row["field"], row["before"], row["after"])), "state": "trying" if row["state"] == "in_force" else "in use",
            "since": row["created_at"], "undo": True})
    return out


def _skill_items(db) -> list:
    from ..nervous import record as nrecord
    if not nrecord.present(db, "nervous_skills"):
        return []
    return [{"id": r["id"], "kind": "skill", "words": f"A procedure: {', '.join(r['verbs'])} in {PLACE_WORDS.get(r['environment'], r['environment'])}",
             "state": "in use", "since": r.get("state_at") or r["created_at"], "undo": True}
            for r in nrecord.skills(db, state="active")]


def _routing_items(db) -> list:
    from ..nervous import record as nrecord
    if not nrecord.present(db, "nervous_routes"):
        return []
    undone = set(_meta(db, UNDONE, {}).get("routing", []))
    rows = db.execute("SELECT environment, sum(n), max(updated_at) FROM nervous_routes WHERE env_class<>'*' AND n>0 "
                      "GROUP BY environment ORDER BY environment").fetchall()
    return [{"id": f"routing:{env}", "kind": "routing",
             "words": f"Which way works best to do a step in {PLACE_WORDS.get(env, env)}, from {round(n)} checked "
                      f"step{'s' if round(n) != 1 else ''}",
             "state": "in use", "since": at, "undo": True} for env, n, at in rows if env not in undone]


def _ranking_items(db) -> list:
    from ..webcortex import evolution, state
    if "calibration" in _meta(db, UNDONE, {}).get("ranking", []) or not _present(db, "web_predictions") \
            or not getattr(state.get_config(db), "calibrated_forecasts", True):
        return []
    used = [fit for fit in map(evolution.fit_recalibration, evolution.settled_forecasts(db).values()) if fit.get("applied")]
    if not used:
        return []
    settled = max(int(fit.get("n") or 0) for fit in used)
    return [{"id": "ranking:calibration", "kind": "ranking",
             "words": f"How sure it says its forecasts are, from how {settled} earlier ones turned out",
             "state": "in use", "since": None, "undo": True}]


def _method_items(db) -> list:
    from ..growth import methods
    if not _present(db, "growth_methods"):
        return []
    return [{"id": v["id"], "kind": "method", "words": METHODS[v["rule"]], "state": "in use", "since": v["state_at"],
             "undo": True} for v in reversed(methods.versions(db)) if _changed_way(v)]


def _changed_way(version) -> bool:
    """A method version in use that is not its slot's first one."""
    return version is not None and version["state"] == "adopted" and version["parent"] is not None


def applies(db, mechanism, target) -> bool:
    """Whether what `mechanism` learned about `target` (a place for routing, "calibration" for ranking) is used: the
    person did not undo it."""
    return target not in _meta(db, UNDONE, {}).get(mechanism, [])


STILL = ("Another procedure that does the same is still in use and keeps working. If it is ever set aside, it will not come "
         "back by itself until you allow it again. Undo that one too if you want neither.")


def undo(db, ident, now, *, person=OWNER) -> dict:
    """Take back one learning by its id from listing(), for good (the same evidence never brings it back): a habit is
    retired; a regulation change puts the setting back; a procedure, whatever its state, stops being used (skills.take_back),
    and is put in use under no other lineage by itself, and what is built on it leaves use with it, for good (one that
    only waited takes nothing along while another version stays in use, `waited_only`); a place's routing and the forecasts' calibration stop applying; a way of learning gives
    way to the one before it, and that slot is not changed again. A Pocket family's person undoes only their own habits.
    `note` in the answer: STILL, when a procedure that does the same as the undone one is still in use."""
    from ..dialogue import store as dstore
    from ..growth import vocab as growth
    from ..nervous import vocab
    if not isinstance(ident, str) or not ident or len(ident) > 200:
        raise NotFound("nothing learned with that id")
    if ident.startswith("db_"):
        dstore.retire_habit(db, person, ident, now)
        return {"undone": ident, "kind": "manner"}
    if person != OWNER:
        raise NotFound("nothing learned with that id")
    if ident.startswith(vocab.ID_PREFIXES["policy"]):
        from ..nervous import regulation
        with _txn(db):
            regulation.revert(db, ident, now)
            row = db.execute("SELECT field, before, after FROM nervous_policies WHERE id=?", (ident,)).fetchone()
            refuse(db, f"tuning.{row[0]}", _direction(_json(row[1], 0), _json(row[2], 0)))
            _mark_undone(db, "tuning", ident)
            store.bump_state_version(db)
        return {"undone": ident, "kind": "tuning"}
    if ident.startswith(growth.ID_PREFIXES["method"]):
        from ..growth import methods
        with _txn(db):
            row = methods.get(db, ident) if _present(db, "growth_methods") else None
            if not _changed_way(row):
                raise NotFound("no way of learning in use with that id")
            methods.revert(db, ident, row["evidence"], now, by="owner")
            refuse(db, method_change(db, row, row["evidence"]))
        return {"undone": ident, "kind": "method"}
    if ident.startswith(vocab.ID_PREFIXES["skill"]):
        from ..growth import process, store as gstore
        from ..nervous import record as nrecord, skills
        if nrecord.skill(db, ident) is None:
            raise NotFound("nothing learned with that id")
        try:
            with _txn(db):
                row = skills.take_back(db, ident, now)
                if not nrecord.skills(db, lineage=row["lineage"], state="active"):  # (else another version is in use)
                    refuse(db, skill_change(db, row))
                refuse_contract(db, skills.contract_of(row), row["state"] in ("proposed", "eligible"))
                skills.set_aside_built_on(db, now, {row["lineage"]})
                if gstore.present(db):
                    process.end_undone(db, now)
        except Conflict:
            raise NotFound("that procedure was taken back already") from None
        same = any(skills.contract_of(r) == skills.contract_of(row) for r in nrecord.skills(
            db, state="active", env_class=row["env_class"]))
        return {"undone": ident, "kind": "skill"} | ({"note": STILL} if same else {})
    kind, _, target = ident.partition(":")
    if kind in ("routing", "ranking") and target and ident in {i["id"] for i in listing(db)["items"]}:
        with _txn(db):
            _mark_undone(db, kind, target)
            store.bump_state_version(db)
        return {"undone": ident, "kind": kind}
    raise NotFound("nothing learned with that id")


def _mark_undone(db, kind, target):
    held = _meta(db, UNDONE, {})
    held[kind] = sorted(set(held.get(kind, [])) | {target})
    _put(db, UNDONE, held)


# ---- the one-time step for an individual made before this gate ---------------------------------------------------------

def migrate(db, now) -> dict:
    """Once (meta MIGRATED), in one transaction, safe to run twice: the anchors are recorded; habits in use are tiered
    again (never: retired 'not_learnable'); a habit an earlier build held for an answer is settled by code (automatic:
    on trial; else not learnable); a regulation change in force past the drift limit is put back; every open learning
    or procedure question is closed, answered by itself (a procedure is then put in use by the validated rule at the
    next pass, or stays unused). Returns what it did ({} when it had run)."""
    if _meta(db, MIGRATED, None) is not None or not _present(db, "dialogue_habits"):
        return {}
    out = {"habits_kept": 0, "habits_tried": 0, "habits_retired": 0, "tuning_put_back": 0, "questions_closed": 0}
    with _txn(db):
        if _meta(db, MIGRATED, None) is not None:
            return {}
        if _meta(db, ANCHORS, None) is None:
            _put(db, ANCHORS, _derived_anchors(db))
        _migrate_habits(db, now, out)
        _migrate_tuning(db, now, out)
        out["questions_closed"] = _close_questions(db, now)
        db.execute(f"DELETE FROM meta WHERE key IN ({','.join('?' * len(OLD_META))})", OLD_META)
        _put(db, MIGRATED, {"at": now} | out)
        store.bump_state_version(db)
    return out


def ensure(db, now) -> None:
    """migrate() unless it ran: the entry points call this (console start, the idle pass, regulation)."""
    if _meta(db, MIGRATED, None) is None:
        migrate(db, now)


def _derived_anchors(db) -> dict:
    from ..nervous import config, record as nrecord, vocab
    loaded = config.load(db)
    if loaded.problem is not None:
        return {}
    out = {}
    for f in vocab.REGULATED_FIELDS:
        current = _plain(getattr(loaded.config, f))
        out[f] = current
        if not nrecord.present(db, "nervous_policies"):
            continue
        chain = [r for r in nrecord.policies(db, field=f) if r["by"] == "regulation"]
        explained = [r for r in chain if r["state"] in ("in_force", "kept") and r["after"] == current]
        if explained:
            out[f] = chain[-1]["before"]          # the oldest regulation change's value before it
    return out


def _migrate_habits(db, now, out):
    for h in [dict(zip(("id", "person", "dimension", "situation", "direction", "state", "reason", "basis"), r))
              for r in db.execute("SELECT id, person, dimension, situation, direction, state, reason, basis FROM "
                                  "dialogue_habits WHERE state IN ('adopted','trial') OR "
                                  "(state='retired' AND reason='awaiting_owner')")]:
        basis = _json(h["basis"], {})
        found = tier(db, manner_change(db, h["person"], h["dimension"], h["situation"], h["direction"], basis), now=None)
        if h["state"] == "retired":
            if found.tier == "automatic":
                db.execute("UPDATE dialogue_habits SET state='trial', reason='', basis=?, changed_at=max(?,changed_at) "
                           "WHERE id=?", (json.dumps(basis | {"auto_at": now, "trial_at": now}, sort_keys=True), now,
                                          h["id"]))
                out["habits_tried"] += 1
            else:
                db.execute("UPDATE dialogue_habits SET reason='not_learnable', changed_at=max(?,changed_at) WHERE id=?",
                           (now, h["id"]))
                out["habits_retired"] += 1
        elif found.tier == "never":
            db.execute("UPDATE dialogue_habits SET state='retired', reason='not_learnable', changed_at=max(?,changed_at) "
                       "WHERE id=?", (now, h["id"]))
            out["habits_retired"] += 1
        else:
            out["habits_kept"] += 1           # stays in use, watched



def _migrate_tuning(db, now, out):
    from ..nervous import record as nrecord, regulation
    if not nrecord.present(db, "nervous_policies"):
        return
    for row in nrecord.policies(db, state="in_force", limit=100_000):
        if row["by"] != "regulation":
            continue
        if tier(db, tuning_change(db, row["field"], row["before"], row["after"]), now=now).tier == "automatic":
            continue
        if regulation.revert(db, row["id"], now) == "reverted":
            out["tuning_put_back"] += 1


def _close_questions(db, now) -> int:
    """Every open question an earlier build asked about a learning (web:learning:…) or a procedure (web:action:<skill>)
    is closed: no learning asks any more."""
    n = 0
    for pid, scope in db.execute("SELECT id, scope FROM pending WHERE resolved_at IS NULL AND (scope LIKE ? OR "
                                 "scope LIKE ?)", (SCOPES[0] + "%", SCOPES[1] + "nk_%")).fetchall():
        db.execute("UPDATE pending SET resolved_at=?, resolution=? WHERE id=?",
                   (now, "Settled by itself: learning no longer asks", pid))
        n += 1
    return n


# ---- a restore -----------------------------------------------------------------------------------------------------

_CARRIED_WORDS = {ANCHORS: "record of your own values for what it tunes", UNDONE: "record of what you undid",
                  REFUSED: "record of the changes never to make again"}


def held(db) -> dict:
    """{key: saved text} of the CARRIED rows the file holds (checkpoints._read_forgets)."""
    return dict(db.execute(f"SELECT key, value FROM meta WHERE key IN ({','.join('?' * len(CARRIED))})",
                           CARRIED).fetchall())


def _marks(key, text):
    """({mark: value} of what can be read of a saved CARRIED row, whether that is all of it). An undone mark is
    (mechanism, target), a refused one (target, direction), an anchor its field."""
    try:
        value = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return {}, False
    if key == REFUSED:
        rows = value if isinstance(value, list) else []
        found = {tuple(r): None for r in rows if isinstance(r, list) and len(r) == 2 and isinstance(r[0], str)
                 and type(r[1]) is int}
        return found, isinstance(value, list) and all(isinstance(r, list) and len(r) == 2 and isinstance(r[0], str)
                                                      and type(r[1]) is int for r in rows)
    if not isinstance(value, dict):
        return {}, False
    if key == UNDONE:
        found = {(kind, t): None for kind, targets in value.items() if isinstance(targets, list)
                 for t in targets if isinstance(t, str)}
        return found, all(isinstance(targets, list) and all(isinstance(t, str) for t in targets)
                          for targets in value.values())
    found = {f: v for f, v in value.items() if store.sound_number(v) or (
        isinstance(v, dict) and v and all(map(store.sound_number, v.values())))}
    return found, len(found) == len(value)


def _row(key, marks):
    """The saved form of _marks' reading."""
    if key == ANCHORS:
        return marks
    if key == REFUSED:
        return [list(mark) for mark in marks]
    out = {}
    for kind, target in sorted(marks):
        out.setdefault(kind, []).append(target)
    return out


def _classes_lost(copy, marks) -> set:
    """The classes (skills._class_lineage) of the live file's refused lessons that the copy does not hold."""
    from ..nervous import record
    named = [s for s in map(record._refused_source, map(list, marks)) if s is not None]
    return {lineage for lineage, episode_id in named if not (
        _present(copy, "nervous_episodes")
        and copy.execute("SELECT 1 FROM nervous_episodes WHERE id=?", (episode_id,)).fetchone())}


def carry(live, copy, warnings) -> dict:
    """Join the live file's marks (`live`, from held()) into a restored or rewritten copy (checkpoints._replay). An undo
    is permanent (nothing here lifts one), so the copy's undone and refused marks are the archive's and the live file's
    together; an anchor is the live file's, and the archive's only where the live file has none that can be read. Of a
    damaged live row what can be read is joined, and `warnings` gains a sentence. `live` None (a restore with
    apply_tombstones=False, which reads nothing of the live file): the copy keeps the archive's marks, so what was
    undone since is not undone there. MIGRATED is never carried: it says the one-time step ran on that very file.
    A lesson the owner took back after the archive is not in the copy, so its mark goes and with it the words it was asked
    in: its class is marked instead (WORDS_LOST), and no skill of it is put in use there but by the owner.
    Caller owns the transaction. Returns {"anchors" | "undone" | "refused": how many marks the copy gained or changed}."""
    out, mine = {}, held(copy)
    for key in CARRIED:
        if not live or key not in live:
            continue
        theirs, whole = _marks(key, live[key])
        if not whole:
            warnings.append(f"the live instance's saved {_CARRIED_WORDS[key]} cannot be read in full, so the copy has "
                            "what can be read of it together with the archive's (check what it has learned on the live "
                            "instance)")
        ours = _marks(key, mine.get(key))[0]
        if key == REFUSED:
            theirs |= dict.fromkeys((f"{WORDS_LOST}.{c}", 0) for c in _classes_lost(copy, theirs))
        changed = sum(mark not in ours or ours[mark] != value for mark, value in theirs.items())
        if changed:
            _put(copy, key, _row(key, ours | theirs))
            out[key.partition(".")[2]] = changed
    return out


# ---- storage -------------------------------------------------------------------------------------------------------

def _json(text, default):
    if isinstance(text, (dict, list)):
        return text
    try:
        return json.loads(text) if text is not None else default
    except (TypeError, ValueError):
        return default


def _meta(db, key, default):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return default if row is None else _json(row[0], default)


def _put(db, key, value):
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value, sort_keys=True)))


def _present(db, table) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


class _txn:
    """The caller's transaction when one is open, else a write transaction of its own."""

    def __init__(self, db):
        self.db, self.own = db, None

    def __enter__(self):
        if not self.db.in_transaction:
            self.own = store.write(self.db)
            self.own.__enter__()
        return self.db

    def __exit__(self, *exc):
        return self.own.__exit__(*exc) if self.own is not None else False


__all__ = ["Change", "Decision", "LIMITS", "MECHANISMS", "METHODS", "METHOD_FIGURES", "NEVER", "NEVER_META",
           "NEVER_TABLES", "ORDER", "TIERS", "allow", "anchor", "anchors", "applied_words", "applies", "carry", "drift",
           "ensure", "forbidden", "held", "keeps_signs", "limit_of", "listing", "manner_change", "manner_words",
           "method_change", "migrate", "owner_set", "ranked", "refuse", "sensitive_words", "sign_test", "skill_change",
           "tier", "trial_arm", "tuning_change", "tuning_words", "undo", "undone"]
