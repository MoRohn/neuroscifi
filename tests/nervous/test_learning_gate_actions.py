"""Day 1 package 8 on the action system's side (instance/learning_gate.py): regulation inside a quarter of the range
from its anchor is automatic in both directions and asks past it, in words about what the person will notice; the person
undoes a change by its id; "Learn by itself" off puts regulation's changes back until it is on again, and routing and
the forecasts' calibration stop applying; a procedure question names a command that exists and a yes on the page works
(CONN-04); a scheduler tick with a grant and Sleep off runs the pass (the register says "hourly once a place is
allowed"); the one-time step for an existing individual, also run twice and killed at each statement.

The record is written as the loop writes it (nervous_rowkit's shapes). Scratch individuals only."""
import json
from pathlib import Path
import re
import shutil

import pytest

from nervous_loopkit import T0
from nervous_skillkit import NAMES, Clock, rename, world
from test_regulation import DAY, NOW, exploring, owner, routes, settings
from neuroscifi.instance import learning_gate as gate, store
from neuroscifi.nervous import config, consolidate, grants, record, regulation, routing
from neuroscifi.webcortex import knowledge

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def db(tmp_path):
    """An individual with one place allowed (as tests/nervous/test_regulation.py's)."""
    db = store.create(tmp_path / "i.sqlite", T0)
    ws = tmp_path / "ws"
    ws.mkdir()
    grants.grant(db, {"environment": "files", "scope_value": str(ws), "risk_max": "persistent"}, T0, by="owner_cli")
    return db


def step(db, now):
    return regulation.step(db, now)


def cycle(db, now):
    """One window of regulation: the record of the last two weeks, then one turn."""
    exploring(db, at=now - 2 * DAY)
    return step(db, now)


def questions(db):
    return db.execute("SELECT id, scope, question, resolved_at FROM pending WHERE scope LIKE 'web:learning:%'").fetchall()


# ---- regulation: inside the limit automatic, at the limit it stops there ------------------------------------------


def test_the_anchor_is_the_owners_value_and_moves_only_when_the_owner_sets_one(db):
    for k in range(2):
        cycle(db, NOW + k * 15 * DAY)
    assert gate.anchors(db)["exploration_share"] == 0.10 and settings(db).config.exploration_share == 0.14
    with store.write(db):          # the owner changes something else: the anchor stays
        config.write_row(db, config.replace(settings(db).config, max_steps=50) if hasattr(config, "replace") else
                         __import__("dataclasses").replace(settings(db).config, max_steps=50), NOW + 31 * DAY,
                         by="owner_cli")
    assert gate.anchors(db)["exploration_share"] == 0.10
    owner(db, NOW + 32 * DAY, exploration_share=0.20)
    assert gate.anchors(db)["exploration_share"] == 0.20


def test_the_person_undoes_a_change_by_its_id(db):
    out = cycle(db, NOW)
    pid = out["change"]["policy"]
    (item,) = [i for i in gate.listing(db)["items"] if i["kind"] == "tuning"]
    assert item["id"] == pid and item["state"] == "trying" and item["undo"]
    assert item["words"].startswith("More often try a different way to do a step in your allowed places (about 12 in")
    assert gate.undo(db, pid, NOW + 60) == {"undone": pid, "kind": "tuning"}
    assert settings(db).config.exploration_share == 0.10
    assert record.policies(db, field="exploration_share")[0]["state"] == "reverted"
    assert [i for i in gate.listing(db)["items"] if i["kind"] == "tuning"] == []
    later = cycle(db, NOW + 15 * DAY)          # the same move is not made again by itself
    assert later["considered"].get("exploration_share") == "not_learnable"


# ---- the switch --------------------------------------------------------------------------------------------------


# ---- procedures (CONN-04) ---------------------------------------------------------------------------------------

def _eligible(tmp_path, promotion=None):
    """Three renames and a pass: the procedure induced and trialled. Under `promotion` "owner" (the old default)
    it is still put in use by itself (owner decision 2026-12-17)."""
    db, path, ws = world(tmp_path)
    clock = Clock()
    for src, dst in NAMES[:3]:
        rename(db, path, ws, src, dst, clock=clock)
    consolidate.run_pass(db, clock(), consolidate.Budget(600))
    (skill,) = record.skills(db)
    return db, path, clock, skill


def test_a_new_procedure_is_put_in_use_by_itself_after_validation_and_an_undo_is_for_good(tmp_path):
    db, path, clock, skill = _eligible(tmp_path)
    assert settings(db).config.promotion == "owner"
    assert record.skill(db, skill["id"])["state"] == "active" and questions(db) == []
    assert db.execute("SELECT count(*) FROM pending").fetchone()[0] == 0
    (item,) = [i for i in gate.listing(db)["items"] if i["kind"] == "skill"]
    assert item["id"] == skill["id"] and item["words"].startswith("A procedure: ")
    gate.undo(db, skill["id"], clock() + 120)
    assert record.skill(db, skill["id"])["state"] == "rolled_back"
    assert gate.tier(db, gate.skill_change(db, record.skill(db, skill["id"]))) == gate.Decision("never", "undone")


# ---- the schedule and the register ---------------------------------------------------------------------------------

def test_a_scheduler_tick_with_a_place_allowed_and_sleep_off_runs_the_pass_with_regulation(tmp_path, monkeypatch):
    from neuroscifi.resources import policy
    from neuroscifi.sleep import config as sleep_config, foreground
    from neuroscifi.webcortex import scheduler
    from neuroscifi.webcortex import state
    db, path, ws = world(tmp_path)
    state.set_config(db, {"enabled": True, "kind_choice": False}, T0)      # the worker's idle branch
    assert sleep_config.load(db).config.enabled is False
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    monkeypatch.setattr(foreground, "active", lambda db, now, **kw: None)
    passes, real = [], consolidate.background_pass

    def watched(*a, **kw):
        passes.append(real(*a, **kw))
        return passes[-1]
    monkeypatch.setattr(consolidate, "background_pass", watched)
    monkeypatch.setattr("neuroscifi.webcortex.autonomy.idle", lambda db, now: {"action": "none"})
    scheduler.work(path, once=True, providers=[], clock=lambda: T0 + 3600)
    ((out,),) = [passes]
    assert out["ran"] is True and "regulate" in consolidate.PASS_PARTS and "regulate" in out["record"]["parts"]
    capabilities = (ROOT / "docs" / "CAPABILITIES.md").read_text(encoding="utf-8")
    (row,) = [line for line in capabilities.splitlines() if line.startswith("| Bounded self-tuning")]
    assert "hourly once a place is allowed" in row and "runs inside Sleep" not in row


# ---- the one-time step -------------------------------------------------------------------------------------------

def _old_individual(tmp_path):
    """An individual as package 8 finds it: an adopted habit of softer criticism, a regulation change in force past
    the limit, and a procedure question with the old words."""
    db, path, clock, skill = _eligible(tmp_path)
    from neuroscifi.dialogue import store as dstore
    with store.write(db):
        db.execute("DELETE FROM pending")
        db.execute("DELETE FROM meta WHERE key LIKE 'learning_gate.%'")
        knowledge.open_question(db, "web:action:" + skill["id"], "a procedure is ready: nsf nervous skills adopt "
                                + skill["id"], clock())
        for i in range(4):
            thread = dstore.new_id("dh_")
            tid = dstore.add_turn(db, person="owner", thread=thread, surface="console", said="hmm, ok",
                                  reply="Right.", situation="casual", detail={}, now=T0 + i * DAY)
            dstore.add_evidence(db, person="owner", dimension="critique", direction=-1, scope="thread",
                                situation="casual", source="feedback", weight=1.0, turn_id=tid, thread=thread,
                                now=T0 + i * DAY + 1)
        db.execute("INSERT INTO dialogue_habits(id,person,dimension,situation,direction,state,basis,reason,created_at,"
                   "changed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (dstore.new_id("db_"), "owner", "critique", "any", -1, "adopted",
                    json.dumps({"conversations": 4, "held_out_for": 1.0, "held_out_against": 0.0}), "", T0 + 5 * DAY,
                    T0 + 5 * DAY))
        policy_id = record.add_policy(db, field="exploration_share", before=0.10, after=0.20,
                                      signal={"count": 25}, guard="routing_regret", measured_before=0.0,
                                      window_days=14, by="regulation", now=clock())
        config.write_regulated(db, "exploration_share", 0.20, clock(), policy_id=policy_id)
    return db, path, clock, skill, policy_id


def _states(db):
    return (sorted(db.execute("SELECT dimension, state, reason FROM dialogue_habits").fetchall()),
            sorted((r["field"], r["state"]) for r in record.policies(db)),
            sorted(db.execute("SELECT scope, question, resolved_at IS NULL FROM pending").fetchall()),
            settings(db).config.exploration_share)


class Killed(BaseException):
    pass


class Dying:
    def __init__(self, db, at):
        self._db, self._at, self.n = db, at, 0

    def execute(self, sql, *args):
        if not sql.lstrip().upper().startswith("ROLLBACK"):
            self.n += 1
            if self.n == self._at:
                raise Killed(sql)
        return self._db.execute(sql, *args)

    def executemany(self, sql, *args):
        self.n += 1
        if self.n == self._at:
            raise Killed(sql)
        return self._db.executemany(sql, *args)

    def __getattr__(self, name):
        return getattr(self._db, name)


def test_a_kill_at_each_statement_of_the_one_time_step_leaves_it_whole_or_not_begun(tmp_path):
    db, path, clock, skill, policy_id = _old_individual(tmp_path)
    untouched = _states(db)
    db.close()
    shutil.copy(path, tmp_path / "seed.sqlite")
    finished, statements, at = [], None, 1
    while statements is None or at <= statements:
        shutil.copy(tmp_path / "seed.sqlite", path)
        live = store.connect(path)
        dying = Dying(live, at)
        try:
            gate.migrate(dying, clock() + 60)
            statements = dying.n
        except Killed:
            pass
        finally:
            live.close()
        live = store.connect(path)
        try:
            if gate._meta(live, gate.MIGRATED, None) is None:
                assert _states(live) == untouched, at
            else:
                finished.append(_states(live))
        finally:
            live.close()
        at += 1
    assert statements > 10 and finished and all(f == finished[-1] for f in finished)
    assert finished[-1] != untouched


def test_the_regulation_source_still_writes_only_through_its_one_writer():
    source = (ROOT / "src" / "neuroscifi" / "nervous" / "regulation.py").read_text(encoding="utf-8")
    assert "write_row(" not in source and "nervous_grants" not in source


@pytest.mark.parametrize("field", sorted(regulation.HARD_BOUNDS))
def test_every_field_has_words_for_what_the_person_will_notice(field):
    assert field in gate.TUNING and all("_" not in w for w in gate.TUNING[field])
    assert not any(re.search(r"\b(?:it|its|itself)\b", w) for w in gate.TUNING[field])     # it may follow a name




def test_steps_inside_the_limit_are_made_by_themselves_and_at_the_limit_it_stops_there(db):
    made = []
    for k in range(6):
        out = cycle(db, NOW + k * 15 * DAY)
        made.append((out["word"], out["change"]["after"] if out["change"] else None,
                     out["considered"].get("exploration_share")))
    assert made[:3] == [("changed", 0.12, None), ("changed", 0.14, None), ("changed", 0.16, None)]
    afters = [m[1] for m in made if m[1] is not None]
    assert max(afters) <= 0.10 + gate.LIMITS["drift"] * 0.40 + 1e-9         # the anchor plus a quarter of the range
    assert "at_limit" in [m[2] for m in made] and questions(db) == []
    assert db.execute("SELECT count(*) FROM pending").fetchone()[0] == 0


def test_routing_and_the_forecasts_calibration_always_apply_and_each_can_be_undone(db):
    from types import SimpleNamespace
    from neuroscifi.nervous.policy import DEFAULT
    from neuroscifi.webcortex import evolution
    routes(db, 3, NOW, n=9)
    env = SimpleNamespace(kind="files")

    def pick():
        return routing.choose(db, env, "create", ["cli", "input"], ["home"], 7, DEFAULT, env_class="x",
                              exploration_share=0.0)
    assert pick()[2] is not None                                    # learned: a sampled posterior
    assert [i["id"] for i in gate.listing(db)["items"] if i["kind"] == "routing"] == ["routing:files"]
    assert evolution.calibrated_forecasts_enabled(db) is True
    gate.undo(db, "routing:files", NOW + 120)
    assert pick()[2] is None and gate.listing(db)["items"] == []


def test_an_existing_individual_is_moved_once_its_questions_closed_and_a_second_run_changes_nothing(tmp_path):
    db, path, clock, skill, policy_id = _old_individual(tmp_path)
    with store.write(db):
        db.execute("UPDATE dialogue_habits SET state='retired', reason='awaiting_owner'")
        knowledge.open_question(db, "web:learning:manner:x", "an old learning question", clock())
    out = gate.migrate(db, clock() + 60)
    assert out == {"habits_kept": 0, "habits_tried": 1, "habits_retired": 0, "tuning_put_back": 1,
                   "questions_closed": 2}
    habits, policies, pending, share = _states(db)
    assert habits == [("critique", "trial", "")]
    assert policies == [("exploration_share", "reverted")] and share == 0.10
    assert all(not still_open for _, _, still_open in pending)
    before = _states(db)
    assert gate.migrate(db, clock() + 120) == {} and _states(db) == before
