"""What was undone stays undone in a restored copy, and every row the copy carries names a row that is there and is its
own: the improvement ledger's rows, regulation's changes, and the two together with a forget. Every archive and restore
is a real one."""
from contextlib import closing, contextmanager
import json

import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.nervous import config, record, skills

FIRST, SECOND, THIRD = (kit.skill_id(n) for n in (1, 2, 3))
FIELD = "exploration_share"
LEDGER = "SELECT capability, change, evidence, decision, decided_by, created_at FROM improvement_ledger"


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "individual.sqlite")
    for n in (1, 2, 3):
        kit.task(db, n)
    yield db
    db.close()


def archive(db, tmp_path, now=T0 + 2):
    return checkpoints.create(db, tmp_path / "individual.sqlite", tmp_path / "cps", now)["id"]


@contextmanager
def restored(db, archived, tmp_path, **kw):
    counts = checkpoints.restore(db, archived, tmp_path / "restored.sqlite", T0 + 100, **kw)
    with closing(store.open_existing(tmp_path / "restored.sqlite")) as copy:
        yield copy, counts


def eligible(db, n):
    kit.skill(db, n, source=n, state="eligible", reason="trials_passed")


def ledger_of(db, table: str, row_id: str):
    """(the row's ledger_id, the ledger row it names without its id, None when there is none)."""
    number = db.execute(f"SELECT ledger_id FROM {table} WHERE id=?", (row_id,)).fetchone()[0]
    return number, db.execute(f"{LEDGER} WHERE id=?", (number,)).fetchone()


def tuned(db, now=T0, before=0.10, after=0.12):
    """One change of regulation in force, as regulation.step writes it."""
    gate.ensure(db, T0)
    with store.write(db):
        policy = record.add_policy(db, field=FIELD, before=before, after=after, signal={"count": 25},
                                   guard="routing_regret", measured_before=0.0, window_days=14, by="regulation", now=now)
        config.write_regulated(db, FIELD, after, now, policy_id=policy)
    return policy


# ---- the improvement ledger ------------------------------------------------------------------------------------------

def test_a_restore_keeps_every_revert_of_a_capability_and_each_skill_names_its_own(db, tmp_path):
    for n in (1, 2):
        eligible(db, n)
    for skill in (FIRST, SECOND):
        skills.promote(db, skill, T0 + 1)
    archived = archive(db, tmp_path)
    for skill in (FIRST, SECOND):
        skills.demote(db, skill, T0 + 3)
    with restored(db, archived, tmp_path) as (copy, counts):
        assert copy.execute("SELECT count(*) FROM improvement_ledger WHERE decision='revert'").fetchone()[0] == 2
        for n, skill in enumerate((FIRST, SECOND), 1):
            number, row = ledger_of(copy, "nervous_skills", skill)
            assert (number, row) == ledger_of(db, "nervous_skills", skill)
            assert row[1].split()[1] == f"{n:016x}" and row[3] == "revert"
        assert copy.execute(f"{LEDGER} ORDER BY id").fetchall() == db.execute(f"{LEDGER} ORDER BY id").fetchall()
        assert counts["settings_carried"]["improvement_ledger:nervous.procedural"] == {"from": "retain", "to": "revert"}


def test_a_restore_brings_the_ledger_row_of_a_decision_the_gate_made(db, tmp_path):
    """A promotion, a live-failure demotion, a review and a change of method after the archive."""
    for n in (1, 2):
        eligible(db, n)
    review = record.add_review(db, SECOND, "overdue", T0)
    base = methods.active(db, "development", "cover", T0)[0]
    better = methods.challenge(db, "development", "cover", "most_used", {}, basis="1" * 32, design={}, now=T0)
    archived = archive(db, tmp_path)
    skills.promote(db, FIRST, T0 + 3)
    skills.promote(db, SECOND, T0 + 4)
    skills.demote(db, SECOND, T0 + 5, reason="live_failure")
    record.decide_review(db, review, "keep", T0 + 6, ledger_id=ledger_of(db, "nervous_skills", FIRST)[0])
    methods.adopt(db, better, kit.WON, T0 + 7)
    kit.skill(db, 3, state="eligible", reason="trials_passed")
    skills.promote(db, THIRD, T0 + 8)                                 # made after the archive: not in the copy
    with restored(db, archived, tmp_path) as (copy, _):
        for table, row_id in (("nervous_skills", FIRST), ("nervous_skills", SECOND), ("nervous_reviews", review),
                              ("growth_methods", better)):
            assert ledger_of(copy, table, row_id) == ledger_of(db, table, row_id), table
            assert ledger_of(copy, table, row_id)[1] is not None
        assert ledger_of(copy, "growth_methods", base) == (None, None)
        assert not copy.execute("SELECT 1 FROM improvement_ledger WHERE change LIKE ?", (f"skill {3:016x} %",)).fetchall()


def forked(db, *statements):
    """Rows of the live ledger replaced, as in a live file that is itself an older restored copy."""
    trigger = db.execute("SELECT sql FROM sqlite_master WHERE name='improvement_ledger_no_delete'").fetchone()[0]
    db.execute("DROP TRIGGER improvement_ledger_no_delete")
    for sql in statements:
        kit.write(db, sql)
    db.execute(trigger)


def test_a_number_the_archive_uses_for_another_row_is_not_taken_for_it(db, tmp_path):
    for n in (1, 2):
        eligible(db, n)
    skills.promote(db, FIRST, T0 + 1)
    skills.promote(db, SECOND, T0 + 1)
    archived = archive(db, tmp_path)
    forked(db, "DELETE FROM improvement_ledger")
    skills.demote(db, SECOND, T0 + 3)                                 # number 1 again, of another row
    skills.demote(db, FIRST, T0 + 4)
    assert [ledger_of(db, "nervous_skills", s)[0] for s in (FIRST, SECOND)] == [2, 1]
    with restored(db, archived, tmp_path) as (copy, _):
        assert [ledger_of(copy, "nervous_skills", s)[0] for s in (FIRST, SECOND)] == [4, 3]
        for skill in (FIRST, SECOND):
            assert ledger_of(copy, "nervous_skills", skill)[1] == ledger_of(db, "nervous_skills", skill)[1]


def test_a_ledger_row_the_live_file_lost_is_named_by_nothing_in_the_copy(db, tmp_path):
    eligible(db, 1)
    archived = archive(db, tmp_path)
    skills.promote(db, FIRST, T0 + 3)
    forked(db, "DELETE FROM improvement_ledger")
    with restored(db, archived, tmp_path) as (copy, _):
        assert ledger_of(copy, "nervous_skills", FIRST) == (None, None)


def test_a_revert_the_archive_holds_under_a_later_adoption_is_in_force_again(db, tmp_path):
    def decided(decision, now):
        kit.write(db, "INSERT INTO improvement_ledger(capability, level, change, evidence, generalisation, regressions, "
                      "cost, reproducibility, decision, decided_by, created_at) VALUES('search.order', 1, 'x', '{}', "
                      "'{}', '{}', '{}', '{}', ?, 'owner', ?)", (decision, now))
    decided("revert", T0)
    decided("retain", T0 + 1)
    archived = archive(db, tmp_path)
    forked(db, "DELETE FROM improvement_ledger WHERE decision='retain'")
    with restored(db, archived, tmp_path) as (copy, _):
        assert [r[0] for r in copy.execute("SELECT decision FROM improvement_ledger ORDER BY id")] == \
            ["revert", "retain", "revert"]


# ---- regulation's changes --------------------------------------------------------------------------------------------

def test_a_tuning_undone_after_the_archive_is_not_in_force_in_the_copys_history(db, tmp_path):
    policy = tuned(db)
    archived = archive(db, tmp_path)
    gate.undo(db, policy, T0 + 3)
    later = tuned(db, T0 + 4, before=0.10, after=0.11)
    with restored(db, archived, tmp_path) as (copy, counts):
        assert record.policy(copy, policy)["state"] == "reverted"
        assert record.policies(copy) == record.policies(db)
        assert [p["id"] for p in record.policies(copy, state="in_force")] == [later]     # its value is carried too
        assert config.load(copy).config.exploration_share == 0.11
        assert counts["nervous_carried"]["nervous_policies_carried"] == 2


def test_a_restore_that_reads_nothing_of_the_live_file_keeps_the_archives_tuning(db, tmp_path):
    policy = tuned(db)
    archived = archive(db, tmp_path)
    gate.undo(db, policy, T0 + 3)
    with restored(db, archived, tmp_path, apply_tombstones=False) as (copy, _):
        assert [(p["id"], p["state"]) for p in record.policies(copy)] == [(policy, "in_force")]


# ---- all of it together ----------------------------------------------------------------------------------------------

def dangling(db) -> list:
    """Every reference of the nervous record, growth and the learning gate that names nothing the file holds."""
    out = [(t, i) for t in ("nervous_skills", "nervous_reviews", "growth_methods") for i, in db.execute(
        f"SELECT id FROM {t} WHERE ledger_id IS NOT NULL AND ledger_id NOT IN (SELECT id FROM improvement_ledger)")]
    named = {**growth._NAMED, "policy": "nervous_policies", "grant": "nervous_grants"}
    for table in ("nervous_refs", "growth_refs"):
        for kind, ref in db.execute(f"SELECT kind, ref FROM {table}"):
            if db.execute(f"SELECT 1 FROM {named[kind]} WHERE id=?", (ref,)).fetchone() is None:
                out.append((table, ref))
    for table, column in (("growth_steps", "opportunity_id"), ("growth_forecasts", "opportunity_id"),
                          ("growth_opportunities", "parent")):
        out += db.execute(f"SELECT '{table}', id FROM {table} WHERE {column} IS NOT NULL AND {column} NOT IN "
                          "(SELECT id FROM growth_opportunities)").fetchall()
    episodes = {i for i, in db.execute("SELECT id FROM nervous_episodes")}
    marks = gate._meta(db, gate.REFUSED, [])
    out += [("refused", t) for t, _ in marks if t.count(".") == 2 and t.startswith("skill.")
            and t.split(".")[2] not in episodes]
    policies = {p["id"] for p in record.policies(db)}
    return out + [("undone", p) for p in gate._meta(db, gate.UNDONE, {}).get("tuning", []) if p not in policies]


def test_two_skills_and_a_tuning_undone_and_a_task_forgotten_after_the_archive_stay_so(db, tmp_path):
    for n in (1, 2, 3):
        eligible(db, n)
        skills.promote(db, kit.skill_id(n), T0 + 1)
    policy = tuned(db)
    resting = kit.opportunity(db, [("episode", kit.episode_id(3))])
    queue.add(db, resting, "plan", 1, {}, T0)
    kit.forecast(db, kind="hypothesis", check_word="delayed_success", opportunity_id=resting)
    archived = archive(db, tmp_path)
    assert {i["kind"] for i in gate.listing(db)["items"]} == {"skill", "tuning"}

    for ident in (FIRST, SECOND, policy):
        gate.undo(db, ident, T0 + 3)
    assert governance.forget_research(db, kit.task_id(3), T0 + 4)["status"] == "forgotten"

    with restored(db, archived, tmp_path) as (copy, _):
        assert gate.listing(copy)["items"] == [] and record.skills(copy, state="active") == []
        assert config.load(copy).config.exploration_share == 0.10
        assert record.policies(copy, state="in_force") == [] and record.policy(copy, policy)["state"] == "reverted"
        for skill in (FIRST, SECOND):
            assert record.skill(copy, skill)["state"] == "rolled_back"
            assert gate.tier(copy, gate.skill_change(copy, record.skill(copy, skill))).reason == "undone"
            assert ledger_of(copy, "nervous_skills", skill) == ledger_of(db, "nervous_skills", skill)
        assert record.skill(copy, THIRD)["body"] is None
        assert copy.execute("SELECT id FROM web_tasks ORDER BY id").fetchall() == [(kit.task_id(1),), (kit.task_id(2),)]
        assert growth.get(copy, resting)["state"] == "withdrawn" and queue.steps(copy) == []
        everything = json.dumps([copy.execute(f"SELECT * FROM {t}").fetchall() for t, in copy.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'nervous_%' OR name LIKE 'growth_%' "
            "OR name='meta')").fetchall()], default=str)
        assert kit.episode_id(3) not in everything and kit.task_id(3) not in everything
        assert dangling(db) == [] and dangling(copy) == []
