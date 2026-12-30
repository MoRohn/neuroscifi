"""The Rest settings row: off without a row, off as a whole when it is damaged, and written with who saved it."""
import json

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.rest import config, observe

T0 = 1_800_000_000.0


@pytest.fixture
def db(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    yield db
    db.close()


def saved(db, cfg, now=T0):
    with store.write(db):
        config.write_row(db, cfg, now, by="owner:cli")


def test_no_row_reads_as_off_with_the_defaults(db):
    held = config.load(db)
    assert held == config.Loaded(config.RestConfig()) and held.problem is None
    assert held.config == config.RestConfig(
        enabled=False, idle=True, mode="adaptive", gap_minutes=30, min_gap_minutes=15, observe=True, scripted=False,
        trial_operations=400, research_tasks=2, method_changes=False)
    assert db.execute("SELECT count(*) FROM meta WHERE key='rest'").fetchone()[0] == 0


def test_a_saved_row_reads_back_and_moves_the_state_version(db):
    before = store.state_version(db)
    cfg = config.RestConfig(enabled=True, mode="fixed", gap_minutes=45, min_gap_minutes=20, scripted=True,
                            trial_operations=0, research_tasks=6, method_changes=True)
    saved(db, cfg, T0 + 3)
    assert config.load(db) == config.Loaded(cfg, None, "owner:cli", T0 + 3)
    assert store.state_version(db) == before + 1


def test_the_writer_needs_the_callers_transaction_and_valid_values(db):
    with pytest.raises(RuntimeError):
        config.write_row(db, config.RestConfig(), T0, by="owner:cli")
    for bad in ({"cfg": {"enabled": True}}, {"by": ""}, {"by": "a\nb"}, {"now": float("nan")}):
        with pytest.raises(ValidationError), store.write(db):
            config.write_row(db, bad.get("cfg", config.RestConfig()), bad.get("now", T0), by=bad.get("by", "owner:cli"))
    assert config.load(db).problem is None and config.load(db).set_by is None


GOOD = json.loads(config.dump(config.RestConfig(enabled=True), by="owner:cli", at=T0))


def but(**changes):
    return json.dumps(GOOD | changes)


@pytest.mark.parametrize("text, why", [
    ("", "unreadable"), ("{", "unreadable"), ("[]", "unreadable"), ("null", "unreadable"), ("[" * 100_000, "unreadable"),
    ('{"v": 1, "v": 1}', "unreadable"), ("{}", "unknown_version"), (but(v=3), "unknown_version"),
    (but(v=True), "unknown_version"), (but(theme="dark"), "unknown_field"),
    (json.dumps({k: v for k, v in GOOD.items() if k != "observe"}), "missing_field"),
    (but(enabled=1), "bad_type"), (but(enabled="yes"), "bad_type"), (but(mode="clever"), "bad_type"),
    (but(mode=["fixed"]), "bad_type"), (but(gap_minutes=30.0), "bad_type"), (but(research_tasks=True), "bad_type"),
    (but(gap_minutes=14), "out_of_range"), (but(gap_minutes=721), "out_of_range"),
    (but(trial_operations=2001), "out_of_range"), (but(research_tasks=7), "out_of_range"),
    (but(min_gap_minutes=40), "min_above_gap"), (but(set_by=None), "bad_record"), (but(set_at="noon"), "bad_record"),
])
def test_a_damaged_row_reads_as_off_with_the_reason(db, text, why):
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('rest', ?)", (text,))
    held = config.load(db)
    assert held.problem == why and why in config.ERRORS and held.config == config.RestConfig()
    assert not held.config.enabled


def test_the_undamaged_row_is_not_refused():
    assert config.parse(but()).config.enabled and config.parse(but()).problem is None


@pytest.mark.parametrize("off", [{"enabled": False}, {"enabled": True, "observe": False}])
def test_turning_rest_or_observing_off_leaves_no_exact_time(db, off):
    saved(db, config.RestConfig(enabled=True))
    observe.mark(db, "owner", "typed", T0, 5.0, "boot-1")
    saved(db, config.RestConfig(enabled=True, gap_minutes=60))
    assert len(observe.marks(db)) == 1
    saved(db, config.RestConfig(**off))
    assert observe.marks(db) == []


# ---- changes to the ways of learning (L28) ---------------------------------------------------------------------------

def put(db, text):
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('rest', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (text,))
    return config.load(db)


def test_a_row_saved_before_the_owner_was_asked_reads_as_no_change_of_method(db):
    """Version 1 wrote `true` for everyone, unasked: only that field of it is not believed."""
    held = put(db, but(v=1, method_changes=True, gap_minutes=45))
    assert held.problem is None and held.config == config.RestConfig(enabled=True, gap_minutes=45)
    assert held.config.method_changes is False
    saved(db, held.config)
    assert config.load(db).config.method_changes is False
    assert put(db, but(method_changes=True)).config.method_changes is True


@pytest.mark.parametrize("text", [
    None, "{", but(method_changes=1), but(method_changes=True, theme="dark"),
    *(json.dumps({k: n for k, n in (GOOD | {"v": v}).items() if k != "method_changes"}) for v in (1, 2))])
def test_a_missing_damaged_or_older_row_lets_no_method_change(db, text):
    held = put(db, text) if text is not None else config.load(db)
    assert held.config.method_changes is False and (text is None or held.problem)
