"""Regulation (NERVOUS SPEC 13; lane N10): only vocab.REGULATED_FIELDS move, inside hard bounds, one change in force
per field, each recorded with its signal, guard and `measured_before`, settled from the recorded outcomes after its
window (kept, or reverted and restored), damped after a revert, frozen by the owner's switch or the sentinel, never
below the owner's promotion floor, deterministic, and unable to reach authority (by construction and by a scan).

The record is written as the loop writes it (nervous_rowkit's shapes: tasks, episodes, steps, routes)."""
import ast
import copy
import json
from pathlib import Path
import uuid

import pytest

from nervous_loopkit import T0, dump, individual
from nervous_rowkit import ENV_CLASS, INTENT_CLASS, digest, step, task
from nervous_skillkit import Clock, episodes_then_induce, tried_and_settled, world
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import config, grants, record, regulation, skills, vocab

DAY = 86400.0
NOW = T0 + 20 * DAY


@pytest.fixture
def db(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    grants.grant(db, {"environment": "files", "scope_value": str(ws), "risk_max": "persistent"}, T0, by="owner_cli")
    return db


def grant_id(db):
    return db.execute("SELECT id FROM nervous_grants LIMIT 1").fetchone()[0]


def episodes(db, n, at, *, fail=0, level="cli", op="write_file", verb="create", reflex_skill=None, steps=2,
             tokens=900):
    """`n` finished action episodes at `at` (one a minute), `fail` of them failed at every step; each with `steps`
    checked, performed steps at `level`."""
    gid = grant_id(db)
    for i in range(n):
        k = db.execute("SELECT count(*) FROM nervous_episodes").fetchone()[0] + 1
        task_id, episode_id = str(uuid.UUID(int=k, version=4)), f"ne_{k:032x}"
        when = at + 60 * i
        failed = i < fail
        task(db, task_id, at=when)
        with store.write(db):
            db.execute(
                "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
                "objective_digest, ceiling, initial_digest, final_digest, outcome, channel, reflex, skill_id, steps, "
                "model_calls, tokens, seconds, started_at, finished_at) VALUES(?, ?, 'task', 'home', 'files', ?, ?, "
                "?, ?, 'persistent', ?, ?, ?, 'independent', ?, ?, ?, 1, ?, 10, ?, ?)",
                (episode_id, task_id, ENV_CLASS, INTENT_CLASS, json.dumps([verb]), digest("0"), digest("a"),
                 digest("b"), "failed" if failed else "verified", int(reflex_skill is not None), reflex_skill, steps,
                 tokens, when, when + 10))
        for s in range(1, steps + 1):
            step(db, episode_id, s, at=when + s, verb=verb, level=level, op=op, grant_id=gid,
                 verdict="fail" if failed else "pass")


def routes(db, pairs, at, *, n=1):
    """`pairs` (env_class, verb) route rows observed `n` times, touched at `at` (new classes each call)."""
    first = db.execute("SELECT count(*) FROM nervous_routes").fetchone()[0]
    with store.write(db):
        for k in range(first, first + pairs):
            db.execute("INSERT INTO nervous_routes(env_class, environment, verb, level, device, s, f, n, latency_ms, "
                       "tokens, updated_at) VALUES(?, 'files', 'create', 'cli', 'home', 1, 0, ?, 40, 0, ?)",
                       (f"{k + 1:016x}", n, at))


def owner(db, now=T0, **fields):
    with store.write(db):
        config.write_row(db, config.NervousConfig(**fields), now, by="owner_cli")


def settings(db):
    return config.load(db)


def exploring(db, at=NOW - 2 * DAY):
    """An under-observed world: 25 (env_class, verb) pairs with one observation each (exploration_share's signal
    1.0 > 0.5), and 40 verified episodes of 2 steps each (80 checked steps: routing_regret measurable, 0.0)."""
    routes(db, 25, at)
    episodes(db, 40, at)


# ---- evidence, the change and its record ----------------------------------------------------------------------------

def test_no_change_below_the_minimum_evidence(db):
    routes(db, 25, NOW - DAY)
    episodes(db, regulation.MIN_EPISODES - 1, NOW - DAY)
    before = dump(db)
    out = regulation.step(db, NOW)
    assert out["word"] == "not_enough_evidence" and out["episodes"] == 29 and out["change"] is None
    assert dump(db) == before


def test_no_change_when_a_signal_is_below_its_minimum_count(db):
    routes(db, 19, NOW - DAY)                       # 19 pairs: exploration_share needs 20
    episodes(db, 40, NOW - DAY)
    out = regulation.step(db, NOW)
    assert out["word"] == "no_rule_fired" and out["considered"]["exploration_share"] == "not_enough_evidence"
    assert record.policies(db) == []


def test_a_change_is_recorded_with_its_signal_guard_and_window(db):
    exploring(db)
    out = regulation.step(db, NOW)
    assert out["word"] == "changed"
    change = out["change"]
    assert (change["field"], change["before"], change["after"]) == ("exploration_share", 0.1, 0.12)
    (policy,) = record.policies(db)
    assert policy["id"] == change["policy"] and policy["state"] == "in_force" and policy["by"] == "regulation"
    assert (policy["guard"], policy["measured_before"], policy["window_days"]) == ("routing_regret", 0.0, 14)
    assert policy["signal"] == {"count": 25, "damping": 1.0, "value": 1.0, "direction": 1}
    loaded = settings(db)
    assert loaded.config.exploration_share == 0.12 and loaded.set_by == "regulation:" + policy["id"]
    facts = regulation.last_change(db)
    assert facts["field"] == "exploration_share" and (facts["before"], facts["after"]) == (0.1, 0.12)
    assert facts["state"] == "in_force" and facts["guard"] == "routing_regret"
    assert not any("improv" in str(v) for v in facts.values())


def test_one_change_a_day_and_none_while_a_change_of_the_field_is_in_force(db):
    exploring(db)
    regulation.step(db, NOW)
    assert regulation.step(db, NOW + 60)["word"] == "day_cap"
    out = regulation.step(db, NOW + DAY)
    assert out["word"] == "no_rule_fired" and out["considered"]["exploration_share"] == "cooling"
    assert len(record.policies(db)) == 1


def test_a_pinned_field_is_never_moved(db):
    owner(db, pinned=("exploration_share",))
    exploring(db)
    out = regulation.step(db, NOW)
    assert out["word"] == "no_rule_fired" and out["considered"]["exploration_share"] == "pinned"
    assert settings(db).config.exploration_share == 0.1


# ---- settling ----------------------------------------------------------------------------------------------------------

def test_a_change_whose_guard_held_is_kept(db):
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    episodes(db, 40, NOW + DAY)                     # the window after: 80 steps, no regret
    assert regulation.step(db, NOW + 13 * DAY)["settled"] == []           # not yet its window
    out = regulation.step(db, NOW + 14 * DAY)
    assert out["settled"] == [{"policy": policy_id, "field": "exploration_share", "state": "kept",
                               "measured_after": 0.0}]
    assert record.policy(db, policy_id)["state"] == "kept" and settings(db).config.exploration_share == 0.12
    assert regulation.last_change(db)["state"] == "kept" or regulation.last_change(db)["field"] != "exploration_share"


def test_a_change_whose_guard_worsened_is_reverted_and_the_value_restored(db):
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    episodes(db, 30, NOW + DAY)                                         # create passes on cli ...
    episodes(db, 4, NOW + 2 * DAY, fail=4, level="api", op="mcp_call")        # ... and fails on api: regret
    out = regulation.step(db, NOW + 14 * DAY)
    assert out["word"] != "sentinel"                    # 42 of the latest 50 steps passed: no freeze
    ((settled),) = out["settled"]
    assert settled["state"] == "reverted" and settled["measured_after"] == pytest.approx(8 / 68, abs=1e-6)
    policy = record.policy(db, policy_id)
    assert policy["state"] == "reverted" and policy["measured_after"] == pytest.approx(8 / 68, abs=1e-6)
    loaded = settings(db)
    assert loaded.config.exploration_share == 0.1 and loaded.set_by == "regulation:" + policy_id


def test_a_change_whose_guard_cannot_be_measured_after_is_reverted(db):
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    out = regulation.step(db, NOW + 14 * DAY)       # nothing was done in the window: no guard
    assert out["settled"][0]["state"] == "reverted" and out["settled"][0]["measured_after"] is None
    assert record.policy(db, policy_id)["state"] == "reverted" and settings(db).config.exploration_share == 0.1


def test_a_value_the_owner_changed_meanwhile_is_left_and_the_change_superseded(db):
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    owner(db, NOW + DAY, exploration_share=0.2)
    out = regulation.step(db, NOW + 14 * DAY)
    assert out["settled"][0]["state"] == "superseded"
    assert record.policy(db, policy_id)["state"] == "superseded" and settings(db).config.exploration_share == 0.2


def test_after_a_revert_the_next_step_of_the_field_is_damped(db):
    exploring(db)
    regulation.step(db, NOW)
    reverted = regulation.step(db, NOW + 14 * DAY)       # unmeasured after: reverted
    assert reverted["settled"][0]["state"] == "reverted"
    exploring(db, NOW + 15 * DAY)
    out = regulation.step(db, NOW + 16 * DAY)
    assert out["change"]["field"] == "exploration_share" and out["change"]["after"] == 0.11      # 0.02 x 0.5
    assert out["change"]["signal"]["damping"] == 0.5


# ---- bounds ------------------------------------------------------------------------------------------------------------

def test_a_field_at_its_bound_is_not_moved(db):
    owner(db, exploration_share=0.3)
    exploring(db)
    out = regulation.step(db, NOW)
    assert out["considered"]["exploration_share"] == "bound" and record.policies(db) == []


def test_bounds_hold_for_every_field_within_the_settings_own(db):
    for field in vocab.REGULATED_FIELDS:
        least, most = regulation.bounds(field, config.NervousConfig(night_operations_cap=50))
        own = config.INTS.get(field) or config.FLOATS.get(field) or regulation.WEIGHT_RANGE
        assert own[0] <= least <= most <= own[1]
    assert regulation.bounds("night_operations", config.NervousConfig())[1] == 0       # the owner's cap, 0


def failing_reflexes(db, at, *, fail, n=30):
    """`n` reflex uses of one skill, `fail` of them failed (promotion_floor's signal and guard)."""
    episodes(db, n, at, fail=fail, reflex_skill="nk_" + "5" * 32, steps=1)


def test_the_promotion_floor_rises_on_live_failures_and_never_falls_below_the_owners_value(db):
    failing_reflexes(db, NOW - DAY, fail=6)                              # 0.2 > 0.10: up
    out = regulation.step(db, NOW)
    change = out["change"]
    assert (change["field"], change["before"], change["after"]) == ("promotion_floor", 0.8, 0.85)
    assert change["signal"]["owner_value"] == 0.8
    # the change kept (the window after: 2 of 30 failed, 0.067: no worse, and between the two thresholds)
    failing_reflexes(db, NOW + DAY, fail=2)
    out = regulation.step(db, NOW + 14 * DAY)
    assert out["settled"][0]["state"] == "kept" and out["change"] is None
    assert regulation.owner_floor(db, settings(db).config) == 0.8 and settings(db).config.promotion_floor == 0.85
    # later the failures are gone: down again, but only as far as the owner's 0.80
    failing_reflexes(db, NOW + 30 * DAY, fail=0)                         # 0.0 < 0.02: down
    out = regulation.step(db, NOW + 31 * DAY)
    assert out["change"]["field"] == "promotion_floor" and out["change"]["after"] == 0.8
    assert out["change"]["signal"]["owner_value"] == 0.8
    # at the owner's value a falling signal moves nothing
    failing_reflexes(db, NOW + 40 * DAY, fail=0)
    out = regulation.step(db, NOW + 46 * DAY)                            # the change settled (kept), then held
    assert out["settled"][0]["state"] == "kept" and out["considered"]["promotion_floor"] == "bound"
    assert settings(db).config.promotion_floor == 0.8


def test_the_promotion_floor_never_falls_below_an_owner_value_above_the_default(db):
    owner(db, promotion_floor=0.9)
    failing_reflexes(db, NOW - DAY, fail=0)
    out = regulation.step(db, NOW)
    assert out["considered"]["promotion_floor"] == "bound" and settings(db).config.promotion_floor == 0.9


# ---- freezes ----------------------------------------------------------------------------------------------------------

def test_the_owners_freeze_writes_nothing_and_holds_a_change_in_force(db):
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    owner_cfg = settings(db).config
    with store.write(db):
        config.write_row(db, config.NervousConfig(**{**{f: getattr(owner_cfg, f) for f in config.FIELDS
                                                         if f not in ("version",)}, "regulation_frozen": True}),
                         NOW + 60, by="owner_cli")
    before = dump(db)
    assert regulation.step(db, NOW + 20 * DAY) == {"word": "frozen", "settled": [], "reverted": [], "change": None,
                                                   "considered": {}}
    assert dump(db) == before and record.policy(db, policy_id)["state"] == "in_force"


def test_the_freeze_switch_is_a_setting_the_config_command_shows(db):
    assert "regulation_frozen" in config.FIELDS and config.NervousConfig().regulation_frozen is False
    assert "regulation_frozen" not in vocab.REGULATED_FIELDS
    with pytest.raises(ValidationError):
        config.NervousConfig(regulation_frozen="yes")


def test_a_skill_demoted_in_the_last_day_freezes_regulation_and_reverts_what_is_in_force(tmp_path):
    db, path, ws = world(tmp_path)                   # a real skill: induced from rename episodes, tried, adopted
    clock = Clock()
    skill_id = episodes_then_induce(db, path, ws, clock)[0]["skill"]
    assert tried_and_settled(db, path, skill_id, clock)["state"] == "eligible"
    skills.promote(db, skill_id, clock())
    exploring(db)
    policy_id = regulation.step(db, NOW)["change"]["policy"]
    skills.demote(db, skill_id, NOW + DAY, reason="live_failure")
    out = regulation.step(db, NOW + DAY + 3600)
    assert out["word"] == "sentinel" and out["sentinel"] == "demotion" and out["change"] is None
    assert out["reverted"] == [{"policy": policy_id, "field": "exploration_share", "state": "reverted"}]
    assert settings(db).config.exploration_share == 0.1


def test_halted_settings_freeze_regulation(db):
    exploring(db)
    owner(db, halted=True)
    out = regulation.step(db, NOW)
    assert out["word"] == "sentinel" and out["sentinel"] == "halted" and record.policies(db) == []


# ---- authority is out of reach --------------------------------------------------------------------------------------

AUTHORITY = ("promotion", "origins", "halted", "pinned", "grant", "grants", "nervous_grants", "risk_max", "budget",
             "network", "live_session", "authority", "write_row", "reflexes", "mesh_address", "regulation_frozen",
             "night_operations_cap")


def test_regulation_moves_only_the_regulated_fields_by_construction(db):
    assert tuple(r.field for r in regulation.RULES) == vocab.REGULATED_FIELDS
    assert set(regulation.HARD_BOUNDS) == set(vocab.REGULATED_FIELDS)
    assert not set(vocab.REGULATED_FIELDS) & set(AUTHORITY)
    with store.write(db):
        for field in ("promotion", "origins", "halted", "pinned", "night_operations_cap", "regulation_frozen"):
            with pytest.raises(ValidationError, match="unknown_field"):
                config.write_regulated(db, field, "validated", NOW, policy_id="np_" + "0" * 32)
    owner(db, pinned=("skill_k",))
    with store.write(db), pytest.raises(Conflict, match="pinned"):
        config.write_regulated(db, "skill_k", 4, NOW, policy_id="np_" + "0" * 32)


def test_regulation_source_names_no_authority_and_writes_only_through_write_regulated():
    source = Path(regulation.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
            {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
            {a.arg for n in ast.walk(tree) if isinstance(n, ast.arguments) for a in n.args + n.kwonlyargs}
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    code = [s for s in strings if not s.startswith(("(", "SPEC", "The ", "the "))]
    assert not names & {"promotion", "origins", "nervous_grants", "risk_max", "budget", "network", "live_session",
                        "grants", "authority", "write_row", "pinned_add", "reflexes", "mesh_address"}
    # its SQL only reads: no INSERT, UPDATE, DELETE or REPLACE anywhere in its strings
    for text in code:
        assert not any(w in text.upper().split() for w in ("INSERT", "UPDATE", "DELETE", "REPLACE", "DROP", "ALTER"))
    assert "nervous_grants" not in source and "promotion=" not in source.replace(" ", "")
    # its writes: config.write_regulated and the policy record, nothing else
    calls = {(n.func.value.id, n.func.attr) for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)}
    writers = {c for c in calls if c[0] in ("config", "record", "store") and not c[1].startswith(
        ("load", "polic", "skill", "episode", "present", "day_of", "transaction"))}
    assert writers == {("config", "write_regulated"), ("record", "add_policy"), ("record", "settle_policy")}


def test_regulation_never_changes_the_promotion_policy_or_a_grant(db):
    exploring(db)
    grants_before = db.execute("SELECT * FROM nervous_grants").fetchall()
    for k in range(4):
        regulation.step(db, NOW + k * 15 * DAY)
    loaded = settings(db).config
    assert (loaded.promotion, loaded.origins, loaded.halted, loaded.pinned) == ("owner", vocab.GRANT_ORIGINS, False, ())
    assert db.execute("SELECT * FROM nervous_grants").fetchall() == grants_before


# ---- determinism -------------------------------------------------------------------------------------------------------

def test_the_same_record_gives_the_same_turn(tmp_path):
    outs = []
    for name in ("a", "b"):
        folder = tmp_path / name
        folder.mkdir()
        db, _ = individual(folder)
        (folder / "ws").mkdir()
        grants.grant(db, {"environment": "files", "scope_value": str(folder / "ws"), "risk_max": "persistent"}, T0,
                     by="owner_cli")
        exploring(db)
        failing_reflexes(db, NOW - DAY, fail=6)
        out = copy.deepcopy(regulation.step(db, NOW))
        out["change"].pop("policy")
        outs.append((out, config.dump(settings(db).config)))
    assert outs[0] == outs[1]
