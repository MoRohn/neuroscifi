"""The night and background work that makes learning run (NERVOUS SPEC 14, AMENDMENTS F1; lane N11): one bounded
pass over real rename episodes carried by the loop through the cli level (a scripted gateway stands in for the
model; nothing contacts anything but this file and its folder).

A whole pass induces a skill from verified home episodes, tries it in the sandbox until the interval rule decides and
puts it in use by itself once eligible, whatever the promotion setting: the owner is never asked. A skill whose place has no sandbox is retired `insufficient` on the third distinct night it could not be
decided (nights counted from the pass records). A pass stops at its budget and the next one resumes from the record;
with no live grant nothing runs and nothing is written."""
import json

import pytest

from nervous_loopkit import T0, act_task, dump, individual
from nervous_skillkit import NAMES, Clock, rename, world
from neuroscifi.instance import store
from neuroscifi.nervous import config, consolidate, grants, record, skills, trials

DAY = 86400.0


def three_renames(tmp_path):
    db, path, ws = world(tmp_path)
    clock = Clock()
    for src, dst in NAMES[:3]:
        rename(db, path, ws, src, dst, clock=clock)
    return db, path, ws, clock


def full(db, now, **kw):
    return consolidate.run_pass(db, now, consolidate.Budget(600), **kw)


def records(db):
    return [json.loads(t)["nervous"] for (t,) in db.execute(
        "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
        "json_extract(detail,'$.nervous') IS NOT NULL ORDER BY id")]


def questions(db):
    """The procedure questions (Day 1 package 8: the learning gate's, scope web:learning:skill:<skill id>)."""
    return db.execute("SELECT scope, question FROM pending WHERE scope LIKE 'web:learning:skill:nk_%'").fetchall()


def owner_settings(db, now, **fields):
    with store.write(db):
        config.write_row(db, config.NervousConfig(**fields), now, by="owner_cli")


def test_a_whole_pass_under_owner_puts_the_induced_skill_in_use_by_itself_and_asks_nothing(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    rec = full(db, clock())
    (skill,) = record.skills(db)
    assert skill["state"] == "active"
    assert (skill["trials_passed"], skill["trials_failed"]) == (16, 0)         # 1 replay + 15 sandbox variants
    assert {r["kind"] for r in record.trials(db, skill["id"])} >= {"replay", "sandbox"}
    assert rec["induced"] == [[skill["id"], "novelty"]] and rec["eligible"] == [skill["id"]]
    assert rec["parts"]["promote"] == {"promoted": 1} and rec["promoted"] == [skill["id"]]
    assert "asked" not in rec and rec["parts"]["trials"]["asked"] == 0
    assert record.skills(db, state="active") == [skill]
    assert db.execute("SELECT decision, decided_by FROM improvement_ledger").fetchall() == [("retain", "gate")]
    assert questions(db) == []
    assert records(db) == [{k: v for k, v in rec.items() if k != "wrote"}]
    # idempotent: a second pass finds the class tried and the skill decided, promotes and asks nothing again
    again = full(db, clock() + 60)
    assert again["parts"]["induce"] == {"classes": 0, "induced": 0} and again["parts"]["trials"]["skills"] == 0
    assert again["parts"]["promote"] == {"promoted": 0} and questions(db) == []     # the active skill is only replayed


def test_under_validated_the_pass_promotes_the_eligible_skill_and_asks_nothing(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    owner_settings(db, clock(), promotion="validated")
    rec = full(db, clock())
    (skill,) = record.skills(db)
    assert skill["state"] == "active" and rec["promoted"] == [skill["id"]]
    assert rec["parts"]["promote"] == {"promoted": 1} and rec["parts"]["trials"]["asked"] == 0
    assert questions(db) == []
    assert db.execute("SELECT decision, decided_by FROM improvement_ledger").fetchall() == [("retain", "gate")]


def test_a_skill_that_cannot_be_decided_is_retired_insufficient_on_the_third_distinct_night(tmp_path, monkeypatch):
    """A place with no sandbox (stood in for by an empty SANDBOX_ENVIRONMENTS: a files place is otherwise copied):
    the held-back replay passes, 1 trial is never enough, and the skill stays proposed until three distinct UTC days'
    pass records found it so. Two passes on one day count once."""
    monkeypatch.setattr(trials, "SANDBOX_ENVIRONMENTS", frozenset())
    db, path, ws, clock = three_renames(tmp_path)
    night = clock()
    rec = full(db, night)
    (skill,) = record.skills(db)
    assert skill["state"] == "proposed" and rec["stalled"] == [skill["id"]]
    assert full(db, night + 3600)["stalled"] == [skill["id"]]                  # the same day: still one night
    assert record.skill(db, skill["id"])["state"] == "proposed"
    assert consolidate.stalled_nights(db, night + 3600)[skill["id"]] == {record.day_of(night)}
    rec = full(db, night + DAY)
    assert record.skill(db, skill["id"])["state"] == "proposed" and rec["parts"]["retire"]["insufficient"] == 0
    rec = full(db, night + 2 * DAY)
    row = record.skill(db, skill["id"])
    assert (row["state"], row["reason"]) == ("retired", "trial_failed")
    assert row["evidence"]["insufficient"] == 1 and row["evidence"]["nights"] == 3
    assert row["evidence"]["replay_only"] == 1
    assert rec["insufficient"] == [skill["id"]] and rec["parts"]["retire"]["insufficient"] == 1


def test_three_passes_within_one_day_never_retire_a_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(trials, "SANDBOX_ENVIRONMENTS", frozenset())
    db, path, ws, clock = three_renames(tmp_path)
    for n in range(4):
        full(db, clock() + n * 600)
    assert record.skills(db)[0]["state"] == "proposed"


def test_the_pass_stops_at_its_operations_and_the_next_resumes_from_the_recorded_trials(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    rec = consolidate.run_pass(db, clock(), consolidate.Budget(600, operations=5))
    (skill,) = record.skills(db)
    assert skill["state"] == "proposed" and skill["trials_passed"] == 6         # 1 replay + 5 sandbox (1 step each)
    assert rec["operations"] == 5 and rec["skipped"]["sandbox"] == "operations_spent"
    assert rec["parts"]["promote"] == {"promoted": 0} and "regulate" in rec["parts"]
    rec = full(db, clock() + 60)
    row = record.skill(db, skill["id"])
    assert row["state"] == "active" and row["trials_passed"] == 16 and rec["operations"] == 10
    variants = sorted(t["detail"]["variant"] for t in record.trials(db, skill["id"]) if t["kind"] == "sandbox")
    assert variants == list(range(15))                                          # none run twice


def test_the_pass_stops_at_its_time_and_skips_the_parts_left(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    ticks = iter(range(10_000))
    budget = consolidate.Budget(4, clock=lambda: next(ticks))      # each look at the clock is one second
    rec = consolidate.run_pass(db, clock(), budget)
    assert budget.why == "budget_spent" and set(rec["skipped"].values()) == {"budget_spent"}
    assert "regulate" in rec["skipped"] and rec["wrote"] is True
    rec = full(db, clock() + 60)
    assert record.skills(db)[0]["state"] == "active"


def test_a_stop_asked_between_parts_ends_the_pass(tmp_path, monkeypatch):
    """An action task queued while the pass induces: the trials, the promotion and the rest do not start."""
    db, path, ws, clock = three_renames(tmp_path)
    real = skills.induce

    def induce_then_task(*args, **kwargs):
        out = real(*args, **kwargs)
        act_task(db, "Rename a.txt to b.txt")
        return out
    monkeypatch.setattr(skills, "induce", induce_then_task)
    budget = consolidate.Budget(600, stop=lambda: consolidate.acting(db))
    rec = consolidate.run_pass(db, clock(), budget)
    assert budget.why == "stopped" and rec["skipped"]["trials"] == "stopped"
    assert record.skills(db)[0]["state"] == "proposed" and record.trials(db, record.skills(db)[0]["id"]) == []


def test_with_no_live_grant_nothing_runs_and_nothing_is_written(tmp_path):
    db, path = individual(tmp_path)
    before = dump(db)
    assert consolidate.present(db, T0) is False
    assert consolidate.background_pass(db, T0 + DAY) == {"ran": False, "skipped": "no_grant"}
    assert consolidate.sleep_step(db, "c" * 32, "nervous.induce", T0 + DAY) == {"skipped": "gate_closed"}
    assert consolidate.sleep_step(db, "c" * 32, "nervous.review", T0 + DAY) == {"skipped": "gate_closed"}
    assert dump(db) == before
    # a grant revoked: inert again
    ws = tmp_path / "ws"
    ws.mkdir()
    grant_id = grants.grant(db, {"environment": "files", "scope_value": str(ws), "risk_max": "persistent"}, T0,
                            by="owner_cli")
    assert consolidate.present(db, T0 + 1)
    grants.revoke(db, grant_id if isinstance(grant_id, str) else grant_id["id"], T0 + 2, by="owner_cli")
    before = dump(db)
    assert consolidate.background_pass(db, T0 + DAY) == {"ran": False, "skipped": "no_grant"}
    assert dump(db) == before


def test_halted_or_damaged_settings_hold_every_pass(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    owner_settings(db, clock(), halted=True)
    before = dump(db)
    assert consolidate.background_pass(db, clock()) == {"ran": False, "skipped": "halted"}
    assert dump(db) == before
    with store.write(db):
        db.execute("UPDATE meta SET value='{' WHERE key=?", (config.META_KEY,))
    before = dump(db)
    assert consolidate.why_not(db, clock()) == "settings_unreadable" and not consolidate.validated(db, clock())
    assert consolidate.background_pass(db, clock()) == {"ran": False, "skipped": "settings_unreadable"}
    assert dump(db) == before and record.skills(db) == []


@pytest.mark.parametrize("status", ["queued", "acting"])
def test_no_background_pass_beside_an_action_task(tmp_path, status):
    db, path, ws, clock = three_renames(tmp_path)
    act_task(db, "Rename x.txt to y.txt", status=status)
    before = dump(db)
    assert consolidate.background_pass(db, clock(), db_path=path) == {"ran": False, "skipped": "act_task"}
    assert dump(db) == before and record.skills(db) == []


def routes(db):
    columns = record.ROUTE_KEY + record.ROUTE_VALUES
    return [dict(zip(columns, r)) for r in db.execute(f"SELECT {', '.join(columns)} FROM nervous_routes")]


def test_the_routes_decay_by_the_half_life_and_a_fresh_row_is_left(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    cfg = config.load(db).config
    rows = routes(db)
    assert rows
    later = clock() + cfg.retention_half_life_days * DAY
    full(db, later)
    for old in rows:
        new = next(r for r in routes(db) if all(r[k] == old[k] for k in record.ROUTE_KEY))
        age = later - old["updated_at"]
        assert new["s"] == pytest.approx(old["s"] * 0.5 ** (age / (cfg.retention_half_life_days * DAY)))
        assert new["n"] == old["n"] and new["updated_at"] == later
    rec = full(db, later + 60)
    assert rec["parts"]["routes"] == {"decayed": 0}


def test_an_active_skill_unused_for_three_half_lives_is_reviewed_and_nothing_moves(tmp_path):
    """CONTINUAL L7: 180 idle days open a review; the skill stays in use (before, it was retired `decayed` with a ledger
    row `revert`: consolidate.INACTIVITY_RETIRES)."""
    db, path, ws, clock = three_renames(tmp_path)
    owner_settings(db, clock(), promotion="validated")
    full(db, clock())
    (skill,) = record.skills(db, state="active")
    cfg = config.load(db).config
    rec = full(db, clock() + (consolidate.DECAY_HALF_LIVES * cfg.retention_half_life_days - 1) * DAY)
    assert record.skill(db, skill["id"]) == skill and rec["parts"]["retire"]["decayed"] == 0
    assert record.reviews(db) == []
    ledger = db.execute("SELECT count(*) FROM improvement_ledger").fetchone()
    rec = full(db, clock() + consolidate.DECAY_HALF_LIVES * cfg.retention_half_life_days * DAY + 60)
    assert [(r["skill_id"], r["trigger_word"], r["state"]) for r in record.reviews(db)] == [
        (skill["id"], "inactive", "due")]
    assert record.skill(db, skill["id"]) == skill and "decayed" not in rec and rec["inactive"] == [skill["id"]]
    assert db.execute("SELECT count(*) FROM improvement_ledger").fetchone() == ledger


def test_an_active_skill_with_a_failed_live_streak_is_demoted_by_the_pass(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    owner_settings(db, clock(), promotion="validated")
    full(db, clock())
    (skill,) = record.skills(db, state="active")
    with store.write(db):
        db.execute("UPDATE nervous_skills SET live_failed=2, live_streak_failed=2 WHERE id=?", (skill["id"],))
    rec = full(db, clock() + 60)
    row = record.skill(db, skill["id"])
    assert (row["state"], row["reason"]) == ("rolled_back", "live_failure") and rec["demoted"] == [skill["id"]]


def test_the_pass_record_holds_figures_words_and_ids_only(tmp_path):
    db, path, ws, clock = three_renames(tmp_path)
    full(db, clock())
    text = json.dumps(records(db))
    for secret in ("notes.txt", "ideas.txt", str(ws), "Rename"):
        assert secret not in text


def test_an_open_question_of_another_skill_does_not_hold_the_promotion_and_the_pass_opens_none(tmp_path):
    """The learning gate's question limit no longer touches skills: there is no skill question to hold back."""
    db, path, ws, clock = three_renames(tmp_path)
    from neuroscifi.webcortex import knowledge
    with store.write(db):
        knowledge.open_question(db, "web:learning:skill:" + "0" * 8, "an open question", clock())
    rec = full(db, clock())
    assert rec["parts"]["trials"]["asked"] == 0 and "ask" not in rec["skipped"]
    assert questions(db) == [] and record.skills(db)[0]["state"] == "active"
