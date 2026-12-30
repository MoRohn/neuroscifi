"""Regulated quantities and policy changes (NERVOUS SPEC section 13): the agent adjusts how it learns, inside bounds,
and undoes an adjustment that hurts (metaplastic regulation in the directive's words). Lane N10.

What regulation may move: the six fields of vocab.REGULATED_FIELDS and nothing else, each inside HARD_BOUNDS, fixed
here, inside the settings' own bounds, which regulation can never move. It never touches authority: no grant, no risk
ceiling, no budget of a grant, no origin, no halt, and not the promotion POLICY (`owner` or `validated` is the owner's
alone; regulation may move the promotion FLOOR, and only up from the owner's value). By construction: the only write
is `config.write_regulated`, which refuses any other field and any pinned one (tests/nervous/test_regulation.py also
scans this module's source).

`step(db, now)` is one regulation turn (Sleep's `nervous.regulate`, the background pass's last part), in order:
  1. the owner's freeze (settings `regulation_frozen`) or a damaged settings row: nothing at all is written;
  2. the sentinel (SPEC 13): the settings halted, a skill demoted in the last SENTINEL_HOURS hours, or the checked-step
     rate of the latest SENTINEL_STEPS steps more than SENTINEL_DROP below its SENTINEL_MEAN_DAYS-day mean: no change,
     and every regulation policy in force is reverted at once;
  3. every policy in force for its `window_days` is settled: its guard measured again over its own window from the
     recorded outcomes (`measured_after`); `kept` only when the guard did not worsen beyond its TOLERANCE, else
     `reverted` and the field restored to `before` through `write_regulated`; a guard that cannot be measured after
     (too few outcomes) is treated as not shown harmless: reverted. When the field no longer holds the policy's
     `after` (the owner changed it) or is pinned now, the policy is `superseded` and the setting is left as it is;
  4. at most one change per UTC day (a Sleep night or a background day), only with at least MIN_EPISODES episodes
     finished in the last WINDOW_DAYS days, and of the first field in RULES order whose rule fires (its signal over at
     least its minimum count), that is not pinned, that has no policy in force and none made in the last COOL_DAYS
     days, whose guard can be measured now, whose damped step still moves it inside its bounds, and (skill_k,
     promotion_floor) after a replay of every active skill passes. The change is one transaction: the
     `nervous_policies` row (`in_force`, by `regulation`, before, after, the signal's figures, the guard and
     `measured_before`, `window_days` = WINDOW_DAYS) and the settings write naming it.

Signals and guards are read from recorded rows only (episodes, steps, routes, skills, percept summaries, and the
background pass's own records for the replay categories); nothing here draws a random number, so the same record
gives the same turn. Regulation records what it changed and what the guards measured; it never says that anything
improved. `last_change(db)` is the plain facts of the newest policy change, for `nsf nervous status` (its line is
written by the lane that owns status.py).
"""

from __future__ import annotations

import json
import math
from types import MappingProxyType

from ..instance.errors import Conflict, ValidationError
from . import config, record, vocab

DAY = 86400.0
WINDOW_DAYS = 14                  # SPEC 13: signals and guards read the last 14 days; a change is judged after 14
COOL_DAYS = 7                     # SPEC 13: a field changed in the last 7 days is not moved
MIN_EPISODES = 30                 # lane N10: no change at all from fewer finished episodes in the window
SENTINEL_STEPS = 50               # SPEC 13: the latest 50 checked steps ...
SENTINEL_DROP = 0.15              # ... more than 0.15 below ...
SENTINEL_MEAN_DAYS = 30           # ... their 30-day mean
SENTINEL_HOURS = 24               # SPEC 13: a skill demoted in the last 24 h
DAMPING = 0.5                     # lane N10: each revert of a field in the last DAMP_DAYS days halves its next step
DAMP_DAYS = 60
RETIRED_FOLLOW_DAYS = 30          # SPEC 13: "re-induced within 30 days" of a `decayed` retirement
FLOOR_PLACES = 4                  # promotion_floor and exploration_share are kept to 4 decimals
WEIGHT_RANGE = (0.05, 0.9)        # SPEC 13: each replay weight
# The hard bounds regulation works inside (each within the settings' own bounds, config.INTS / config.FLOATS;
# night_operations also within the owner's night_operations_cap). Fixed here: nothing writes them.
HARD_BOUNDS = MappingProxyType({"exploration_share": (0.0, 0.30), "skill_k": (3, 10),
                                "promotion_floor": (0.60, 0.95), "retention_half_life_days": (14, 365),
                                "night_operations": (0, 200), "replay_weights": WEIGHT_RANGE})
# The fewest recorded outcomes a guard is measured from (below: unmeasured, and no change is made or kept).
GUARD_MIN = MappingProxyType({"verified_step_rate": 50, "skill_live_failure_rate": 20, "routing_regret": 50,
                              "reinduction_rate": 5, "tokens_per_verified_task": 10})
# How much worse a guard may get before a change is reverted (SPEC 13): rates by 0.05, tokens by 10 %.
TOLERANCE = MappingProxyType({"verified_step_rate": 0.05, "skill_live_failure_rate": 0.05, "routing_regret": 0.05,
                              "reinduction_rate": 0.05, "tokens_per_verified_task": 0.10})
HIGHER_IS_WORSE = ("skill_live_failure_rate", "routing_regret", "reinduction_rate", "tokens_per_verified_task")
WORDS = vocab.REGULATION_WORDS
REPLAY_KEYS = config.REPLAY_KEYS


# ---- the guards (SPEC 5.1 GUARD_METRICS), from recorded outcomes over [since, until) ---------------------------------

def _one(db, sql, params):
    return db.execute(sql, params).fetchone()


def verified_step_rate(db, since: float, until: float):
    """(rate, count): the share of the allowed steps checked in the window (verdict pass or fail) that passed."""
    passed, n = _one(db, "SELECT coalesce(sum(verdict='pass'),0), count(*) FROM nervous_steps WHERE decision='allowed' "
                         "AND verdict IN ('pass','fail') AND at>=? AND at<?", (since, until))
    return (passed / n if n else None), n


def skill_live_failure_rate(db, since: float, until: float):
    """(rate, count): the share of the reflex uses of a skill finished in the window that did not end verified."""
    failed, n = _one(db, "SELECT coalesce(sum(outcome<>'verified'),0), count(*) FROM nervous_episodes WHERE reflex=1 "
                         "AND skill_id IS NOT NULL AND outcome IS NOT NULL AND finished_at>=? AND finished_at<?",
                     (since, until))
    return (failed / n if n else None), n


def routing_regret(db, since: float, until: float):
    """(rate, count): of the performed, checked steps of the window, the share that failed on one level while a step of
    the same environment class and verb passed on another level in the window (the record's own stand-in for the
    evaluator's oracle regret, SPEC 12.4)."""
    rows = db.execute(
        "SELECT e.env_class, json_extract(s.intention,'$.verb'), s.level, s.verdict FROM nervous_steps s "
        "JOIN nervous_episodes e ON e.id = s.episode_id WHERE s.decision='allowed' AND s.result='performed' "
        "AND s.verdict IN ('pass','fail') AND s.at>=? AND s.at<?", (since, until)).fetchall()
    passed = {}
    for env_class, verb, level, verdict in rows:
        if verdict == "pass":
            passed.setdefault((env_class, verb), set()).add(level)
    regret = sum(1 for env_class, verb, level, verdict in rows
                 if verdict == "fail" and passed.get((env_class, verb), set()) - {level})
    return (regret / len(rows) if rows else None), len(rows)


def reinduction_rate(db, since: float, until: float):
    """(rate, count): of the skills induced in the window, the share whose lineage had lost an earlier version
    (retired or rolled back): a procedure learned again."""
    again, n = _one(db, "SELECT coalesce(sum(EXISTS (SELECT 1 FROM nervous_skills o WHERE o.lineage = s.lineage AND "
                        "o.version < s.version AND o.state IN ('retired','rolled_back'))),0), count(*) "
                        "FROM nervous_skills s WHERE s.created_at>=? AND s.created_at<?", (since, until))
    return (again / n if n else None), n


def tokens_per_verified_task(db, since: float, until: float):
    """(tokens, count): the model tokens of the action episodes finished in the window per verified one."""
    tokens, verified = _one(db, "SELECT coalesce(sum(tokens),0), coalesce(sum(outcome='verified'),0) FROM "
                                "nervous_episodes WHERE task_id IS NOT NULL AND outcome IS NOT NULL AND "
                                "finished_at>=? AND finished_at<?", (since, until))
    return (tokens / verified if verified else None), verified


GUARDS = MappingProxyType({"verified_step_rate": verified_step_rate,
                           "skill_live_failure_rate": skill_live_failure_rate, "routing_regret": routing_regret,
                           "reinduction_rate": reinduction_rate, "tokens_per_verified_task": tokens_per_verified_task})


def measure(db, guard: str, since: float, until: float) -> float | None:
    """A guard over [since, until), or None when fewer than GUARD_MIN outcomes were recorded there."""
    value, n = GUARDS[guard](db, since, until)
    return None if value is None or n < GUARD_MIN[guard] else round(float(value), 6)


def worsened(guard: str, before: float, after: float | None) -> bool:
    """Whether `after` is worse than `before` by more than the guard's TOLERANCE (None: not shown otherwise)."""
    if after is None:
        return True
    change = (after - before) if guard in HIGHER_IS_WORSE else (before - after)
    if guard == "tokens_per_verified_task":
        return change > TOLERANCE[guard] * max(before, 1.0)
    return change > TOLERANCE[guard] + 1e-12


# ---- the signals (SPEC 13's table), each (figure, count) over the window -----------------------------------------------

def _under_observed(db, since, until):
    """Share of the (env_class, verb) pairs with routes touched in the window whose least observed level has fewer
    than 5 observations (the levels with a route row: availability is not recorded)."""
    rows = db.execute("SELECT min(n) FROM nervous_routes WHERE env_class<>'*' AND updated_at>=? AND updated_at<? "
                      "GROUP BY env_class, verb", (since, until)).fetchall()
    return (sum(1 for (n,) in rows if n < 5) / len(rows) if rows else None), len(rows)


def _demoted_share(db, since, until):
    """Share of the skills induced in the window that were later demoted for live failures."""
    demoted, n = _one(db, "SELECT coalesce(sum(state='rolled_back' AND reason='live_failure'),0), count(*) "
                          "FROM nervous_skills WHERE created_at>=? AND created_at<?", (since, until))
    return (demoted / n if n else None), n


def _live_failures(db, since, until):
    return skill_live_failure_rate(db, since, until)


def _became_eligible(db, since, until):
    """(the replay category that brought the most skills to eligible, {category: count}), with the count of skills
    that became eligible among those the background pass or Sleep induced in the window (their category is in the
    pass records)."""
    categories = _categories(db, since, until)
    if not categories:
        return None, 0
    marks = ",".join("?" * len(categories))
    rows = db.execute(f"SELECT id FROM nervous_skills WHERE id IN ({marks}) AND (state IN ('eligible','active',"
                      "'superseded','rolled_back','quarantined') OR (state='retired' AND reason IN "
                      "('decayed','review')))",
                      list(categories)).fetchall()
    counts = dict.fromkeys(REPLAY_KEYS, 0)
    for (skill_id,) in rows:
        counts[categories[skill_id]] += 1
    return counts, len(rows)


def _categories(db, since, until) -> dict:
    """{skill id: replay category} of the skills induced in the window, from the pass records (nervous/consolidate.py
    writes them as `decision` events: {"nervous": {"induced": [[skill id, category], ...]}})."""
    out = {}
    for (text,) in db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
                              "created_at>=? AND created_at<? AND json_extract(detail,'$.nervous.induced') IS NOT NULL",
                              (since, until)):
        try:
            for skill_id, category in json.loads(text)["nervous"]["induced"]:
                if category in REPLAY_KEYS:
                    out[skill_id] = category
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _reinduced_share(db, since, until):
    """Share of the lineages retired for want of use (`decayed`, or by the review idle time opened) in the window shifted
    back by RETIRED_FOLLOW_DAYS (so each had its 30 days) that gained a newer version within 30 days of the retirement."""
    shift = RETIRED_FOLLOW_DAYS * DAY
    again, n = _one(db, "SELECT coalesce(sum(EXISTS (SELECT 1 FROM nervous_skills o WHERE o.lineage = s.lineage AND "
                        "o.version > s.version AND o.created_at >= s.state_at AND o.created_at < s.state_at + ?)),0), "
                        "count(*) FROM nervous_skills s WHERE s.state='retired' AND (s.reason='decayed'" + (
                            " OR s.id IN (SELECT skill_id FROM nervous_reviews WHERE trigger_word='inactive' AND "
                            "decision='retire')" if record.present(db, "nervous_reviews") else "") + ") AND "
                        "s.state_at>=? AND s.state_at<?", (shift, since - shift, until - shift))
    return (again / n if n else None), n


def _unexplored(db, since, until):
    """The entities with affordances, in the percept summaries used in the window, one of whose (env_class, verb)
    pairs no route has observed (n = 0)."""
    seen = {(c, v) for c, v in db.execute("SELECT env_class, verb FROM nervous_routes WHERE env_class<>'*' AND n>0")}
    count = 0
    for env_class, text in db.execute("SELECT env_class, summary FROM nervous_percepts WHERE used_at>=? AND used_at<?",
                                      (since, until)):
        try:
            affordances = json.loads(text).get("affordances") or ()
        except ValueError:
            continue
        count += sum(1 for a in affordances if any((env_class, v) not in seen for v in a.get("verbs") or ()))
    return count, count


class Rule:
    """One row of SPEC 13's table: the field, its guard, the signal's minimum count, the signal, and the move."""

    def __init__(self, field, guard, minimum, signal, up, down, step, how="add"):
        self.field, self.guard, self.minimum, self.signal = field, guard, minimum, signal
        self.up, self.down, self.step, self.how = up, down, step, how

    def direction(self, figure) -> int:
        if figure is None:
            return 0
        return 1 if figure > self.up else -1 if figure < self.down else 0


RULES = (
    Rule("exploration_share", "routing_regret", 20, _under_observed, 0.5, 0.1, 0.02),
    Rule("skill_k", "skill_live_failure_rate", 10, _demoted_share, 0.20, 0.05, 1),
    Rule("promotion_floor", "skill_live_failure_rate", 30, _live_failures, 0.10, 0.02, 0.05),
    Rule("replay_weights", "reinduction_rate", 10, _became_eligible, None, None, 0.1, how="weights"),
    Rule("retention_half_life_days", "reinduction_rate", 5, _reinduced_share, 0.20, 0.02, 0.25, how="scale"),
    Rule("night_operations", "verified_step_rate", 20, _unexplored, 50, 5, 10),
)
RULE_OF = MappingProxyType({r.field: r for r in RULES})
if tuple(RULE_OF) != vocab.REGULATED_FIELDS or tuple(GUARDS) != vocab.GUARD_METRICS \
        or set(HARD_BOUNDS) != set(vocab.REGULATED_FIELDS) or any(r.guard not in GUARDS for r in RULES):
    raise RuntimeError("regulation moves exactly vocab.REGULATED_FIELDS, guarded by vocab.GUARD_METRICS")


# ---- the moves -------------------------------------------------------------------------------------------------------

def damping(db, field: str, now: float) -> float:
    """DAMPING to the power of the reverts of `field` settled in the last DAMP_DAYS days."""
    reverts = db.execute("SELECT count(*) FROM nervous_policies WHERE field=? AND state='reverted' AND settled_at>=?",
                         (field, now - DAMP_DAYS * DAY)).fetchone()[0]
    return DAMPING ** reverts


def bounds(field: str, cfg) -> tuple:
    """The interval regulation keeps `field` in: HARD_BOUNDS within the settings' bounds (and night_operations within
    the owner's cap)."""
    least, most = HARD_BOUNDS[field]
    own = config.INTS.get(field) or config.FLOATS.get(field)
    if own is not None:
        least, most = max(least, own[0]), min(most, own[1])
    if field == "night_operations":
        most = min(most, cfg.night_operations_cap)
    return least, most


def owner_floor(db, cfg) -> float:
    """The promotion floor the owner set (regulation never lowers the floor below it): the owner's value carried in
    the signal of the newest regulation policy that explains the current value (one in force or kept whose `after`
    it is, or one reverted whose `before` it is); else the current value is the owner's own."""
    current = float(cfg.promotion_floor)
    for row in record.policies(db, field="promotion_floor"):
        if row["by"] != "regulation" or "owner_value" not in (row["signal"] or {}):
            continue
        if (row["state"] in ("in_force", "kept") and float(row["after"]) == current) or \
                (row["state"] == "reverted" and float(row["before"]) == current):
            return float(row["signal"]["owner_value"])
        break
    return current


def _weights(current: dict, counts: dict, step: float):
    """The replay weights after moving `step` to the category with the most eligible skills and from the one with the
    fewest (ties: REPLAY_KEYS order), each kept within WEIGHT_RANGE and the whole renormalised to 1; None when every
    category brought as many."""
    order = sorted(REPLAY_KEYS, key=lambda k: (-counts[k], REPLAY_KEYS.index(k)))
    best, worst = order[0], order[-1]
    if counts[best] == counts[worst]:
        return None
    w = {k: float(current[k]) for k in REPLAY_KEYS}
    w[best] += step
    w[worst] -= step
    least, most = WEIGHT_RANGE
    for _ in range(20):
        w = {k: min(most, max(least, v)) for k, v in w.items()}
        total = sum(w.values())
        w = {k: v / total for k, v in w.items()}
        if all(least - 1e-12 <= v <= most + 1e-12 for v in w.values()):
            break
    w = {k: round(v, 4) for k, v in w.items()}
    w[best] = round(1.0 - sum(v for k, v in w.items() if k != best), 4)
    if abs(sum(w.values()) - 1.0) > 1e-9 or not all(least - 1e-9 <= v <= most + 1e-9 for v in w.values()):
        return None
    return w


def proposed(db, rule: Rule, cfg, figure, now: float):
    """(after, figures) for `rule` given its signal's figure, or (None, reason word) when it does not move."""
    before = getattr(cfg, rule.field)
    damp = damping(db, rule.field, now)
    figures = {"damping": damp}
    if rule.how == "weights":
        after = _weights(dict(before), figure, rule.step * damp)
        if after is None:
            return None, "no_rule_fired"
        figures |= {k: figure[k] for k in REPLAY_KEYS}
        return after, figures
    direction = rule.direction(figure)
    if direction == 0:
        return None, "no_rule_fired"
    least, most = bounds(rule.field, cfg)
    if rule.field == "promotion_floor":
        floor = owner_floor(db, cfg)
        least = max(least, floor)          # only up from the owner's value; back down at most to it
        figures["owner_value"] = floor
    if rule.how == "scale":
        factor = 1 + rule.step * damp if direction > 0 else 1 - 0.2 * damp     # SPEC 13: x1.25 up, x0.8 down
        after = before * factor
    else:
        step = rule.step * damp
        if isinstance(before, int):
            step = math.floor(step)
        after = before + direction * step
    after = min(most, max(least, after))
    after = int(round(after)) if isinstance(before, int) else round(after, FLOOR_PLACES)
    figures |= {"value": float(figure), "direction": direction}
    if after == before:
        return None, "bound"
    return after, figures


def _replays_pass(db) -> bool:
    """SPEC 13's regression suite: every active skill replays on its newest source episode (records nothing)."""
    from . import trials
    for row in record.skills(db, state="active"):
        if row["body"] is None:
            continue
        newest = next((e for e in row["body"]["sources"] if record.episode(db, e) is not None), None)
        if newest is not None and not trials.replay(db, row["body"], newest)[0]:
            return False
    return True


# ---- the turn --------------------------------------------------------------------------------------------------------

def sentinel(db, now: float, cfg) -> str | None:
    """The first freeze reason of SPEC 13 that holds now, or None: halted, demotion (a skill demoted in the last 24 h),
    step_rate (the latest SENTINEL_STEPS checked steps more than SENTINEL_DROP below the 30-day mean)."""
    if cfg.halted:
        return "halted"
    if db.execute("SELECT 1 FROM nervous_skills WHERE state='rolled_back' AND reason='live_failure' AND state_at>=? "
                  "LIMIT 1", (now - SENTINEL_HOURS * 3600.0,)).fetchone():
        return "demotion"
    passed, n = db.execute(
        "SELECT coalesce(sum(verdict='pass'),0), count(*) FROM (SELECT verdict FROM nervous_steps WHERE "
        "decision='allowed' AND verdict IN ('pass','fail') AND at<=? ORDER BY at DESC, rowid DESC LIMIT ?)",
        (now, SENTINEL_STEPS)).fetchone()
    mean, checked = verified_step_rate(db, now - SENTINEL_MEAN_DAYS * DAY, now + 1e-6)
    if n >= SENTINEL_STEPS and mean is not None and checked > n and passed / n < mean - SENTINEL_DROP:
        return "step_rate"
    return None


def _restore(db, row: dict, now: float, measured_after) -> str:
    """Revert one policy in force: restore `before` through write_regulated when the field still holds `after`, else
    (the owner changed or pinned it) leave the setting and mark the policy superseded. Returns the state written."""
    loaded = config.load(db)
    current = getattr(loaded.config, row["field"])
    current = dict(current) if row["field"] == "replay_weights" else current
    if loaded.problem is None and current == row["after"] and row["field"] not in loaded.config.pinned:
        try:
            config.write_regulated(db, row["field"], row["before"], now, policy_id=row["id"])
        except (Conflict, ValidationError):
            record.settle_policy(db, row["id"], "superseded", now, measured_after=measured_after)
            return "superseded"
        record.settle_policy(db, row["id"], "reverted", now, measured_after=measured_after)
        return "reverted"
    record.settle_policy(db, row["id"], "superseded", now, measured_after=measured_after)
    return "superseded"


def settle_due(db, now: float) -> list[dict]:
    """Settle every regulation policy in force for its window (step 3 of the module docstring)."""
    out = []
    for row in record.policies(db, state="in_force"):
        if row["by"] != "regulation" or row["created_at"] + row["window_days"] * DAY > now:
            continue
        after = measure(db, row["guard"], row["created_at"], row["created_at"] + row["window_days"] * DAY)
        with record.transaction(db):
            if worsened(row["guard"], row["measured_before"], after):
                state = _restore(db, row, now, after)
            else:
                record.settle_policy(db, row["id"], "kept", now, measured_after=after)
                state = "kept"
        out.append({"policy": row["id"], "field": row["field"], "state": state, "measured_after": after})
    return out


def revert_all(db, now: float) -> list[dict]:
    """The sentinel's revert: every regulation policy in force goes back at once (no measurement after)."""
    out = []
    for row in record.policies(db, state="in_force"):
        if row["by"] == "regulation":
            with record.transaction(db):
                out.append({"policy": row["id"], "field": row["field"], "state": _restore(db, row, now, None)})
    return out


def step(db, now: float) -> dict:
    """One regulation turn (the module docstring). Returns {"word": WORDS, "settled": [...], "reverted": [...],
    "change": {...} | None, "considered": {field: reason word}}."""
    out = {"word": None, "settled": [], "reverted": [], "change": None, "considered": {}}
    loaded = config.load(db)
    if loaded.problem is not None:
        return out | {"word": "settings_unreadable"}
    cfg = loaded.config
    if cfg.regulation_frozen:
        return out | {"word": "frozen"}
    fired = sentinel(db, now, cfg)
    if fired is not None:
        return out | {"word": "sentinel", "sentinel": fired, "reverted": revert_all(db, now)}
    out["settled"] = settle_due(db, now)
    day = record.day_of(now)
    for (at,) in db.execute("SELECT created_at FROM nervous_policies WHERE by='regulation' AND created_at>=?",
                            (now - DAY,)):
        if record.day_of(at) == day:
            return out | {"word": "day_cap"}
    since = now - WINDOW_DAYS * DAY
    episodes = db.execute("SELECT count(*) FROM nervous_episodes WHERE outcome IS NOT NULL AND finished_at>=? AND "
                          "finished_at<?", (since, now + 1e-6)).fetchone()[0]
    if episodes < MIN_EPISODES:
        return out | {"word": "not_enough_evidence", "episodes": episodes}
    cfg = config.load(db).config            # the settlements above may have restored a field
    for rule in RULES:
        why = _consider(db, rule, cfg, since, now)
        if isinstance(why, str):
            out["considered"][rule.field] = why
            continue
        out["change"] = why
        return out | {"word": "changed"}
    return out | {"word": "no_rule_fired"}


def _consider(db, rule: Rule, cfg, since: float, now: float):
    """The change `rule` makes now (written), or the word saying why it makes none."""
    if rule.field in cfg.pinned:
        return "pinned"
    if db.execute("SELECT 1 FROM nervous_policies WHERE field=? AND (state='in_force' OR created_at>=?) LIMIT 1",
                  (rule.field, now - COOL_DAYS * DAY)).fetchone():
        return "cooling"
    figure, count = rule.signal(db, since, now + 1e-6)
    if figure is None or count < rule.minimum:
        return "not_enough_evidence"
    after, figures = proposed(db, rule, cfg, figure, now)
    if after is None:
        return figures
    before_guard = measure(db, rule.guard, since, now + 1e-6)
    if before_guard is None:
        return "guard_unmeasured"
    if rule.field in ("skill_k", "promotion_floor") and not _replays_pass(db):
        return "regression_failed"
    before = getattr(cfg, rule.field)
    before = dict(before) if rule.field == "replay_weights" else before
    signal = {"count": count} | {k: v for k, v in figures.items() if isinstance(v, (int, float))}
    # Day 1 package 8: the gate. A move goes at most to LIMITS["drift"] of the range from the anchor (the last value
    # inside it); at the limit it stops there. It is then made and judged after its window, as always. Never asked.
    from ..instance import learning_gate as gate
    gate.ensure(db, now)                   # the anchors are recorded before the first change is weighed
    after = gate.limit_of(db, rule.field, before, after)
    if after == before:
        return "at_limit"
    decision = gate.tier(db, gate.tuning_change(db, rule.field, before, after, owner_floor=figures.get("owner_value"),
                                                episodes=count), now=now)
    if decision.tier != "automatic":
        return "at_limit" if decision.reason == "at_limit" else "not_learnable"
    with record.transaction(db):
        policy_id = record.add_policy(db, field=rule.field, before=before, after=after, signal=signal,
                                      guard=rule.guard, measured_before=before_guard, window_days=WINDOW_DAYS,
                                      by="regulation", now=now)
        config.write_regulated(db, rule.field, after, now, policy_id=policy_id)
    return {"policy": policy_id, "field": rule.field, "before": before, "after": after, "guard": rule.guard,
            "measured_before": before_guard, "signal": signal}


# ---- Day 1 package 8: the person's undo --------------------------------------------------------------------------

def revert(db, policy_id: str, now: float) -> str:
    """The person's undo of one regulation change: in force, it is reverted at once (no measurement after); kept, the
    field's value before it is put back when the field still holds the change. Returns "reverted", "restored",
    "superseded" or "unchanged". Inside the caller's transaction, or one of its own."""
    row = next((r for r in record.policies(db, limit=100_000) if r["id"] == policy_id and r["by"] == "regulation"), None)
    if row is None:
        from ..instance.errors import NotFound
        raise NotFound("no change of its own with that id")
    with record.transaction(db):
        if row["state"] == "in_force":
            return _restore(db, row, now, None)
        loaded = config.load(db)
        if loaded.problem is not None or row["field"] in loaded.config.pinned:
            return "unchanged"
        current = getattr(loaded.config, row["field"])
        current = dict(current) if row["field"] == "replay_weights" else current
        if row["state"] != "kept" or current != row["after"]:
            return "unchanged"
        config.write_regulated(db, row["field"], row["before"], now, policy_id=row["id"])
        return "restored"


def last_change(db) -> dict | None:
    """The plain facts of the newest policy change (for `nsf nervous status`'s line "changed FIELD from A to B on DATE
    because SIGNAL WORDS; kept/reverted after N days"), or None: field, before, after, by, at, state, settled_at,
    window_days, guard, measured_before, measured_after, signal. Never a claim that anything improved."""
    if not record.present(db, "nervous_policies"):
        return None
    rows = record.policies(db, limit=1)
    if not rows:
        return None
    row = rows[0]
    return {"field": row["field"], "before": row["before"], "after": row["after"], "by": row["by"],
            "at": row["created_at"], "state": row["state"], "settled_at": row["settled_at"],
            "window_days": row["window_days"], "guard": row["guard"], "measured_before": row["measured_before"],
            "measured_after": row["measured_after"], "signal": row["signal"]}


__all__ = ["COOL_DAYS", "DAMPING", "revert", "GUARD_MIN", "GUARDS", "HARD_BOUNDS", "MIN_EPISODES", "RULES", "TOLERANCE",
           "WINDOW_DAYS", "WORDS", "bounds", "last_change", "measure", "owner_floor", "revert_all", "sentinel",
           "settle_due", "step", "worsened"]
