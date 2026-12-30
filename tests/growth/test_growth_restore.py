"""A restore of growth, Rest and the nervous side tables: what was forgotten, undone or spent after the archive was
written does not come back, and nothing in the copy is held by a worker."""
import ast
from contextlib import closing
from pathlib import Path

import pytest

import growthkit as kit
import processkit as pk
from growthkit import BOOT, DAY, OWNER, T0
from neuroscifi.growth import budgets, discovery, forecasts, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, forget_rules, forgetting, governance, schema, store
from neuroscifi.nervous import record
from neuroscifi.rest import config as rest_config, observe, period

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
TODAY = "2027-01-15"
ONE, TWO = "1" * 32, "2" * 32
SLOT = ("development", "cover")


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    for n in range(1, 5):
        kit.task(db, n)
    yield db
    db.close()


def archive(db, tmp_path, now=T0 + 100):
    return checkpoints.create(db, tmp_path / "i.sqlite", tmp_path / "cp", now)


def restored(db, made, tmp_path, now=T0 + 1000):
    out = checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", now)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert copy.execute("PRAGMA foreign_key_check").fetchall() == []
    return closing(copy), out


def named(*episodes):
    return [("episode", kit.episode_id(n)) for n in episodes]


def a_period(db, now=T0):
    return period.open(db, OWNER, entry="fixed", gap_seconds=1800, horizon_seconds=600, forecast_id=kit.forecast(db),
                       now=now, mono=10.0, boot=BOOT)


def test_nothing_forgotten_undone_or_spent_comes_back(db, tmp_path):
    kit.skill(db, 1, source=1)
    kit.skill(db, 2, source=2)
    kit.tag(db, "Harbour House", 2)
    kit.tag(db, "Allotment", 4)
    withdrawn = kit.opportunity(db, named(1))
    undecided = kit.opportunity(db, named(3), effect_class="d" * 16)
    removed = kit.opportunity(db, named(2), effect_class="d" * 16, project="Harbour House")
    queue.add(db, removed, "trial", 1, {}, T0)
    turned_down = kit.opportunity(db, named(3), effect_class="e" * 16)
    in_use = kit.opportunity(db, named(3), effect_class="f" * 16)
    kit.walk(db, in_use, *kit.TO_GATED, "active")
    leased, forecast = queue.add(db, undecided, "trial", 1, {}, T0), kit.forecast(db, project="Harbour House")
    kit.lease(db, leased)
    base = methods.active(db, *SLOT, T0)[0]
    better = methods.challenge(db, *SLOT, "most_used", {}, basis=ONE, design={}, now=T0)
    methods.adopt(db, better, kit.WON, T0)
    lost, kept = kit.source(db, 1, kit.task_id(1)), kit.source(db, 2, kit.task_id(2))
    budgets.charge_research(db, TODAY, ONE, 6)
    record.charge_trial_day(db, TODAY, 10, 400)
    review, other = record.add_review(db, kit.skill_id(2), "overdue", T0), record.add_review(db, kit.skill_id(1), "restore", T0)
    a_period(db)
    made = archive(db, tmp_path)

    # what the owner and the product do afterwards
    governance.forget_research(db, kit.task_id(1), T0 + 200)
    forgetting.forget(db, "project", "Harbour House", T0 + 201)
    growth.advance(db, turned_down, "noted", "rejected", T0 + 202)
    growth.advance(db, in_use, "active", "lapsed", T0 + 203)
    methods.revert(db, better, {}, T0 + 204)
    budgets.charge_research(db, TODAY, TWO, 6)
    record.charge_trial_day(db, TODAY, 25, 400, method=True)
    record.decide_review(db, review, "keep", T0 + 205)
    later = kit.opportunity(db, named(4), effect_class="1" * 16)
    refused = kit.opportunity(db, named(4), effect_class="2" * 16, project="Allotment")
    growth.advance(db, refused, "noted", "rejected", T0 + 206)

    opened, out = restored(db, made, tmp_path)
    with opened as copy:
        states = {o["id"]: o["state"] for o in growth.opportunities(copy)}
        assert states == {withdrawn: "withdrawn", undecided: "noted", turned_down: "rejected", in_use: "lapsed",
                          refused: "rejected"} and later not in states
        assert growth.get(copy, removed) is None
        stripped = growth.get(copy, refused)                                 # its digests and what it rested on
        assert stripped["shape"] == {} and stripped["project_digest"] == growth.project_digest(copy, "Allotment")
        assert growth.refs(copy, "opportunity", refused) == [("evidence", *named(4)[0])]
        assert stripped["digest"] == growth.get(db, refused)["digest"]
        assert growth.note(copy, kind="atomic", source="retry", environment="files", env_class=kit.CLASS,
                           effect_class="2" * 16, shape={}, evidence=named(4), now=T0 + 2000) == (refused, False)
        (step,) = queue.steps(copy)
        assert (step["id"], step["state"], step["why"], step["holder"], step["owner_ref"], step["tries"]) == \
            (leased, "queued", "restored", "", None, 1)
        assert forecasts.get(copy, forecast) is None
        assert methods.active(copy, *SLOT, T0)[0] == base and methods.get(copy, better)["state"] == "reverted"
        assert [s["id"] for s in discovery.sources(copy)] == [kept] != [lost]
        assert budgets.day(copy, TODAY) == (2, [ONE, TWO])
        assert record.trial_day(copy, TODAY) == (35, 25)
        assert [(r["id"], r["decision"]) for r in record.reviews(copy)] == [(review, "keep")] and other != review
        assert period.current(copy) is None and period.periods(copy)[0]["close_reason"] == "restored"
        assert not any(kit.task_id(1) in str(kit.rows(copy, t)) or kit.episode_id(1) in str(kit.rows(copy, t))
                       for t in schema.GROWTH_TABLES + schema.NERVOUS_GROWTH_TABLES)
    assert out["growth_carried"] == {"growth_opportunities_carried": 4, "growth_opportunities_closed": 1}
    assert out["rest_carried"] == {"rest_periods_carried": 1}


def test_the_nights_item_for_a_look_goes_with_its_opportunity_live_and_restored(db, tmp_path):
    from neuroscifi.sleep import agenda
    gone, kept = (kit.opportunity(db, named(n), kind="research", effect_class=e * 16)
                  for n, e in ((1, "d"), (2, "e")))
    with store.write(db):
        for n, oid in enumerate((gone, kept)):
            assert agenda.place(db, "slc_" + "1" * 32, "question", f"opportunity:{oid}", f"{n:016x}", T0)
    made = archive(db, tmp_path)
    db.execute("DELETE FROM growth_opportunities WHERE id=?", (gone,))
    governance.purge_sleep(db, T0 + 200)
    assert [i["ref"] for i in agenda.listing(db)] == [f"opportunity:{kept}"]
    opened, _ = restored(db, made, tmp_path)
    with opened as copy:
        held = {f"opportunity:{o['id']}" for o in growth.opportunities(copy)}
        assert {i["ref"] for i in agenda.listing(copy)} <= held


def test_each_piece_of_evidence_of_a_need_turned_down_since_stays_turned_down(db, tmp_path):
    """The evidence that joined it while it was open, too; what is new to the copy still starts one."""
    made = archive(db, tmp_path)
    oid = pk.notice(db, 1).id
    assert pk.notice(db, 2, now=T0 + 1) == (oid, "merged")
    assert pk.notice(db, 3, now=T0 + 1) == (oid, "merged")
    governance.forget_research(db, kit.task_id(3), T0 + 200)
    growth.advance(db, oid, "noted", "rejected", T0 + 201)
    opened, _ = restored(db, made, tmp_path)
    with opened as copy:
        for again in ((1,), (2,), (2, 1)):
            assert pk.notice(copy, *again, now=T0 + 2000) == (oid, "suppressed"), again
        assert growth.refs(copy, "opportunity", oid) == [("evidence", *e) for e in named(1, 2)]
        assert pk.notice(copy, 4, now=T0 + 2000).how == "new"


def test_the_copy_rests_on_no_skill_it_does_not_hold(db, tmp_path):
    """A skill made after the archive is not in the copy: what it decided there is withdrawn, and a closed row brought
    from the live file does not name it."""
    oid = kit.opportunity(db, named(1))
    made = archive(db, tmp_path)
    kit.skill(db, 9)
    turned_down = kit.opportunity(db, named(2), effect_class="d" * 16)
    for each in (oid, turned_down):
        kit.walk(db, each, *kit.TO_GATED)
        growth.decide(db, each, "promote", "validated", T0 + 200, by="skill:" + kit.skill_id(9))
    growth.advance(db, oid, "gated", "active", T0 + 201)
    growth.advance(db, turned_down, "gated", "rejected", T0 + 201)
    opened, out = restored(db, made, tmp_path)
    with opened as copy:
        assert growth.get(copy, oid)["state"] == "withdrawn" and growth.get(db, oid)["state"] == "active"
        held = growth.get(copy, turned_down)
        assert (held["state"], held["decision"], held["decided_by"]) == ("rejected", "promote", "")
    assert out["growth_carried"]["growth_withdrawn"] == 1


def test_what_the_archive_spent_stands_when_the_live_file_counted_less(db, tmp_path):
    """(a live file that is itself an older restored copy)"""
    budgets.charge_research(db, TODAY, ONE, 6)
    record.charge_trial_day(db, TODAY, 40, 400, method=True)
    made = archive(db, tmp_path)
    for table in ("growth_days", "nervous_trial_days"):
        kit.write(db, f"DELETE FROM {table}")
    record.charge_trial_day(db, TODAY, 5, 400)
    opened, _ = restored(db, made, tmp_path)
    with opened as copy:
        assert budgets.day(copy, TODAY) == (1, [ONE]) and record.trial_day(copy, TODAY) == (40, 40)


def test_a_restore_that_reads_no_live_forgets_still_opens_with_no_lease(db, tmp_path):
    oid = kit.opportunity(db, named(1))
    kit.lease(db, queue.add(db, oid, "trial", 1, {}, T0))
    a_period(db)
    observe.mark(db, "owner", "typed", T0, 5.0, BOOT)
    observe.open_gap(db, "owner", T0, "typed", "brief")
    made = archive(db, tmp_path)
    checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", T0 + 1000, apply_tombstones=False)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        assert [s["state"] for s in queue.steps(copy)] == ["queued"] and period.current(copy) is None
        assert observe.marks(copy) == [] and [g["ended"] for g in observe.gaps(copy)] == ["censored_restore"]
        assert growth.get(copy, oid)["state"] == "noted"


def test_an_archive_from_before_schema_42_gets_the_live_files_days_and_closed_rows(db, tmp_path, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:41])
        for module in (schema, store):
            m.setattr(module, "SCHEMA_VERSION", 41)
        m.setattr(store, "SAFETY_COPY_LAST", 41)
        old = store.create(tmp_path / "old.sqlite", T0)
        made = checkpoints.create(old, tmp_path / "old.sqlite", tmp_path / "cp", T0 + 1)
        old.close()
    live = store.open_existing(tmp_path / "old.sqlite")
    kit.task(live, 1)
    budgets.charge_research(live, TODAY, ONE, 6)
    record.charge_trial_day(live, TODAY, 7, 400)
    oid = kit.opportunity(live, named(1))
    growth.advance(live, oid, "noted", "rejected", T0 + 2)
    opened, _ = restored(live, made, tmp_path)
    with opened as copy:
        assert budgets.day(copy, TODAY) == (1, [ONE]) and record.trial_day(copy, TODAY) == (7, 0)
        assert [o["state"] for o in growth.opportunities(copy)] == ["rejected"]
    live.close()


def test_a_rewritten_archive_loses_what_was_forgotten(db, tmp_path):
    kit.source(db, 1, kit.task_id(1))
    oid = kit.opportunity(db, named(1))
    made = archive(db, tmp_path)
    governance.forget_research(db, kit.task_id(1), T0 + 200)
    assert checkpoints.rewrite_stale(db, T0 + 300)["not_rewritten"] == []
    checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", T0 + 1000, apply_tombstones=False)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        assert discovery.sources(copy) == [] and kit.refs(copy) == set()
        assert growth.get(copy, oid)["state"] == "withdrawn"


def test_the_rest_settings_are_carried_as_the_live_file_has_them(db, tmp_path):
    with store.write(db):
        rest_config.write_row(db, rest_config.RestConfig(enabled=True), T0, by="owner:cli")
    made = archive(db, tmp_path)
    with store.write(db):
        rest_config.write_row(db, rest_config.RestConfig(enabled=False), T0 + 5, by="owner:cli")
    opened, _ = restored(db, made, tmp_path)
    with opened as copy:
        held = rest_config.load(copy)
        assert not held.config.enabled and held.set_at == T0 + 5 and held.problem is None


@pytest.mark.parametrize("damaged", ['{"v": 1, "enabled": true}', '{"enabled": tr', "[1]", None])
def test_a_damaged_or_missing_live_row_never_turns_rest_on_in_the_copy(db, tmp_path, damaged):
    with store.write(db):
        rest_config.write_row(db, rest_config.RestConfig(enabled=True), T0, by="owner:cli")
    made = archive(db, tmp_path)
    if damaged is None:
        kit.write(db, "DELETE FROM meta WHERE key='rest'")
    else:
        kit.write(db, "UPDATE meta SET value=? WHERE key='rest'", (damaged,))
    opened, _ = restored(db, made, tmp_path)
    with opened as copy:
        assert not rest_config.load(copy).config.enabled


# ---- no table and no settings row of schema 42 without restore code -------------------------------------------------

def handled(sources) -> set:
    """The names a restore's code (every `held` and `carry` function, and what they name) reads or writes."""
    out = set()
    for source in sources:
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef) and node.name.lstrip("_") in ("held", "carry", "carry_side", "clear"):
                out |= {w for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                        for w in n.value.replace("(", " ").replace(",", " ").split()}
    return out


def restore_sources():
    return [(SRC / p).read_text() for p in (
        *(f"growth/{m}.py" for m in ("store", "queue", "forecasts", "methods", "discovery", "budgets")),
        "rest/observe.py", "rest/period.py", "nervous/record.py")]


def unhandled(sources, carried=checkpoints.CARRIED_ROWS):
    names = handled(sources)
    tables = {t for t in schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES if t not in names}
    return tables | ({rest_config.META_KEY} - set(carried))


def test_every_new_table_and_the_settings_row_have_restore_code():
    assert unhandled(restore_sources()) == set()
    assert forget_rules.SETTINGS["rest"][0] == "carried"
    for table in schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES:
        assert table in forget_rules.RULES["individual"], table


@pytest.mark.parametrize("module, lost", [
    ("growth/discovery.py", "growth_sources"), ("growth/budgets.py", "growth_days"), ("rest/period.py", "rest_periods"),
    ("rest/observe.py", "rest_watch")])
def test_the_scan_finds_a_table_whose_restore_code_was_taken_out(module, lost):
    text = (SRC / module).read_text()
    others = [s.replace(lost, "other") if s != text else text.replace(lost, "other") for s in restore_sources()]
    assert unhandled(others) == {lost}
    assert unhandled(restore_sources(), carried=("sleep",)) == {"rest"}


def test_a_table_added_later_is_not_covered_by_accident(monkeypatch):
    monkeypatch.setattr(schema, "GROWTH_TABLES", (*schema.GROWTH_TABLES, "growth_dreams"))
    assert unhandled(restore_sources()) == {"growth_dreams"}


def test_a_day_long_window_that_closed_before_the_restore_is_unknown(db, tmp_path):
    fid = kit.forecast(db)
    made = archive(db, tmp_path)
    opened, _ = restored(db, made, tmp_path, now=T0 + 2 * DAY)
    with opened as copy:
        assert forecasts.get(copy, fid)["outcome"] == "unknown"
    assert forecasts.get(db, fid)["state"] == "open"
