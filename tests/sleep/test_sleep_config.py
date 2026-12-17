"""Sleep settings (sleep/config.py): the one `meta` row "sleep" through a real scratch individual, every damaged shape
of it reading as off with the defaults and a fixed word, the strict values, and the fixed budget table pinned by its
digest."""

import json
import math

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.sleep import config, window

T0 = 1_800_000_000.0
# The digest of config.BUDGETS (canonical JSON). A change of the table must change this line too, on purpose.
BUDGET_DIGEST = "5b29fccd4fec26225e5c4cbddb2b782107cd305bae2f7a09ea8de03558fbb64a"


@pytest.fixture
def db(tmp_path):
    """A fresh scratch individual."""
    conn = store.create(tmp_path / "individual.sqlite", T0)
    try:
        yield conn
    finally:
        conn.close()


def put(db, text):
    with store.write(db):
        db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (config.META_KEY, text),
        )


def good_row(**changes) -> dict:
    row = json.loads(config.dump(config.SleepConfig(enabled=True)))
    row.update(changes)
    return row


# ---- defaults -------------------------------------------------------------------------------------------------------


def test_sleep_fallback_is_off_with_the_default_window_zone_intensity_and_caps():
    cfg = config.SleepConfig()
    assert cfg.enabled is False
    assert (
        cfg.schedule
        == window.DEFAULT_SCHEDULE
        == window.Schedule.daily(23 * 60, 6 * 60)
    )
    assert cfg.timezone == window.SYSTEM == "system"
    assert cfg.intensity == "standard"
    assert cfg.duration_minutes is None  # follows the intensity
    assert config.cap_minutes(cfg) == config.BUDGETS["standard"]["minutes"] == 90
    assert cfg.money_cap == 0.0 and cfg.version == config.VERSION == 1


@pytest.mark.parametrize(
    "intensity,minutes", [("light", 30), ("standard", 90), ("deep", 240)]
)
def test_the_duration_cap_follows_the_intensity_unless_the_owner_set_one(
    intensity, minutes
):
    assert config.cap_minutes(config.SleepConfig(intensity=intensity)) == minutes
    assert (
        config.cap_minutes(config.SleepConfig(intensity=intensity, duration_minutes=45))
        == 45
    )
    # the stored row keeps null for "follows the intensity"
    row = json.loads(config.dump(config.SleepConfig(intensity=intensity)))
    assert row["duration_minutes"] is None
    assert config.parse(json.dumps(row)).config == config.SleepConfig(
        intensity=intensity
    )


def test_a_new_individual_has_no_row_and_reads_as_off_without_a_problem(db):
    assert db.execute("SELECT 1 FROM meta WHERE key='sleep'").fetchone() is None
    loaded = config.load(db)
    assert loaded == config.Loaded(config.SleepConfig()) and not loaded.damaged


def test_the_settings_have_no_field_for_interests_priorities_or_adaptive_start():
    assert config.FIELDS == (
        "version",
        "enabled",
        "schedule",
        "timezone",
        "intensity",
        "duration_minutes",
        "money_cap",
    )
    assert {f for f in config.SleepConfig.__dataclass_fields__} == set(config.FIELDS)


# ---- round trip -----------------------------------------------------------------------------------------------------


def test_settings_round_trip_through_the_row_of_a_real_individual(db):
    weekly = window.Schedule(
        (window.Span(23 * 60, 6 * 60),) * 4
        + (None, window.Span(30, 8 * 60), window.Span(22 * 60, 5 * 60))
    )
    cfg = config.SleepConfig(
        enabled=True,
        schedule=weekly,
        timezone="Europe/Paris",
        intensity="deep",
        duration_minutes=240,
        money_cap=1.25,
    )
    before = store.state_version(db)
    loaded = config.save(db, cfg, T0 + 5, by="owner:cli")
    assert loaded == config.Loaded(cfg, None, "owner:cli", T0 + 5)
    assert config.load(db) == loaded
    assert store.state_version(db) == before + 1
    text = db.execute("SELECT value FROM meta WHERE key='sleep'").fetchone()[0]
    assert text == config.dump(cfg, by="owner:cli", at=T0 + 5)
    raw = json.loads(text)
    assert raw["schedule"] == {
        "mon": ["23:00", "06:00"],
        "tue": ["23:00", "06:00"],
        "wed": ["23:00", "06:00"],
        "thu": ["23:00", "06:00"],
        "fri": None,
        "sat": ["00:30", "08:00"],
        "sun": ["22:00", "05:00"],
    }
    assert text == json.dumps(raw, sort_keys=True, separators=(",", ":"))  # canonical
    # a second save replaces the row
    config.save(db, config.SleepConfig(), T0 + 9, by="owner:console")
    assert config.load(db) == config.Loaded(
        config.SleepConfig(), None, "owner:console", T0 + 9
    )
    assert db.execute("SELECT count(*) FROM meta WHERE key='sleep'").fetchone()[0] == 1


def test_a_dumped_default_parses_back_to_the_default_without_a_record():
    assert config.parse(config.dump(config.SleepConfig())) == config.Loaded(
        config.SleepConfig()
    )
    assert "set_by" not in json.loads(config.dump(config.SleepConfig()))


@pytest.mark.parametrize(
    "args,kwargs,word",
    [
        (("not a config",), {"by": "owner:cli"}, "bad_config"),
        ((config.SleepConfig(),), {"by": None}, "bad_record"),
        ((config.SleepConfig(),), {"by": ""}, "bad_record"),
        ((config.SleepConfig(),), {"by": "x" * 65}, "bad_record"),
        ((config.SleepConfig(),), {"by": "owner\n"}, "bad_record"),
        ((config.SleepConfig(),), {"by": 5}, "bad_record"),
    ],
)
def test_save_refuses_a_bad_argument_and_writes_nothing(db, args, kwargs, word):
    before = store.state_version(db)
    with pytest.raises(ValidationError, match=f"^{word}$"):
        config.save(db, *args, T0, **kwargs)
    assert db.execute("SELECT 1 FROM meta WHERE key='sleep'").fetchone() is None
    assert store.state_version(db) == before


def test_save_refuses_a_time_that_is_not_a_sane_number(db):
    for now in (float("nan"), float("inf"), "now", None, -1.0, 2.0**40 + 1, 1e308):
        with pytest.raises(ValidationError, match="^bad_record$"):
            config.save(db, config.SleepConfig(), now, by="owner:cli")


def test_write_row_writes_inside_the_callers_transaction_with_what_goes_with_it(db):
    """S1-B changes the setting and requests an open cycle's cancel in one transaction: write_row joins the
    caller's; when the caller's transaction fails, nothing of it is written."""
    before = store.state_version(db)
    with store.write(db):
        config.write_row(db, config.SleepConfig(enabled=True), T0, by="owner:cli")
        db.execute("INSERT INTO meta(key,value) VALUES('sleep_probe','1')")
    assert config.load(db) == config.Loaded(
        config.SleepConfig(enabled=True), None, "owner:cli", T0
    )
    assert store.state_version(db) == before + 1
    with pytest.raises(RuntimeError, match="later step failed"):
        with store.write(db):
            config.write_row(db, config.SleepConfig(), T0 + 1, by="owner:cli")
            raise RuntimeError("later step failed")
    assert config.load(db).config.enabled is True  # rolled back with the caller's
    assert store.state_version(db) == before + 1


def test_write_row_refuses_to_run_without_a_transaction(db):
    with pytest.raises(RuntimeError, match="write transaction"):
        config.write_row(db, config.SleepConfig(), T0, by="owner:cli")
    assert db.execute("SELECT 1 FROM meta WHERE key='sleep'").fetchone() is None


def test_write_row_refuses_a_bad_argument_before_writing(db):
    with store.write(db):
        with pytest.raises(ValidationError, match="^bad_config$"):
            config.write_row(db, "not a config", T0, by="owner:cli")
        with pytest.raises(ValidationError, match="^bad_record$"):
            config.write_row(db, config.SleepConfig(), T0, by="")
    assert db.execute("SELECT 1 FROM meta WHERE key='sleep'").fetchone() is None


# ---- strict values --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,value,word",
    [
        ("enabled", 1, "bad_enabled"),
        ("enabled", "yes", "bad_enabled"),
        ("schedule", ((23 * 60, 6 * 60),) * 7, "bad_schedule"),
        ("timezone", "", "bad_timezone"),
        ("timezone", "../etc/passwd", "bad_timezone"),
        ("timezone", "Europe/" + "x" * 60, "bad_timezone"),
        ("timezone", 5, "bad_timezone"),
        ("intensity", "max", "bad_intensity"),
        ("intensity", ["deep"], "bad_intensity"),
        ("duration_minutes", 0, "bad_duration"),
        ("duration_minutes", 1441, "bad_duration"),
        ("duration_minutes", 90.0, "bad_duration"),
        ("duration_minutes", True, "bad_duration"),
        ("money_cap", -0.01, "bad_money"),
        ("money_cap", 0.001, "bad_money"),
        ("money_cap", 1000.01, "bad_money"),
        ("money_cap", float("nan"), "bad_money"),
        ("money_cap", True, "bad_money"),
        ("money_cap", "1.00", "bad_money"),
        ("version", 2, "unknown_version"),
        ("version", True, "unknown_version"),
        ("version", 1.0, "unknown_version"),
    ],
)
def test_every_value_is_checked_with_a_fixed_word(field, value, word):
    assert word in config.ERRORS
    with pytest.raises(ValidationError, match=f"^{word}$"):
        config.SleepConfig(**{field: value})


def test_the_accepted_edges():
    assert config.SleepConfig(duration_minutes=1).duration_minutes == 1
    assert config.SleepConfig(duration_minutes=1440).duration_minutes == 1440
    assert config.SleepConfig(money_cap=0.29).money_cap == 0.29
    assert config.SleepConfig(money_cap=1000).money_cap == 1000.0
    assert isinstance(config.SleepConfig(money_cap=3).money_cap, float)
    assert config.SleepConfig(duration_minutes=None).duration_minutes is None
    for name in ("UTC", "Etc/GMT+5", "America/Argentina/Buenos_Aires", "Mars/Olympus"):
        assert (
            config.SleepConfig(timezone=name).timezone == name
        )  # whether the zone exists is window.zone's to say


def test_a_negative_zero_money_cap_is_zero_and_has_one_text():
    cfg = config.SleepConfig(intensity="deep", money_cap=-0.0)
    assert math.copysign(1.0, cfg.money_cap) == 1.0
    assert cfg == config.SleepConfig(intensity="deep")
    assert config.dump(cfg) == config.dump(config.SleepConfig(intensity="deep"))
    assert math.copysign(1.0, config.budget(cfg)["money"]) == 1.0
    # a saved -0.0 reads as 0.0
    text = config.dump(config.SleepConfig()).replace(
        '"money_cap":0.0', '"money_cap":-0.0'
    )
    assert "-0.0" in text
    assert math.copysign(1.0, config.parse(text).config.money_cap) == 1.0


# ---- damaged rows ---------------------------------------------------------------------------------------------------

GOOD_TEXT = json.dumps(good_row(), separators=(",", ":"))
DAMAGED = [
    ("not json", "unreadable"),
    # a repeated key anywhere: the canonical text never holds one
    (
        GOOD_TEXT.replace('"enabled":true', '"enabled":false,"enabled":true'),
        "unreadable",
    ),
    (GOOD_TEXT.replace('"version":1', '"version":1,"version":1'), "unreadable"),
    (
        GOOD_TEXT.replace(
            '"mon":["23:00","06:00"]', '"mon":["23:00","06:00"],"mon":null'
        ),
        "unreadable",
    ),
    ("", "unreadable"),
    ("[]", "unreadable"),
    ("null", "unreadable"),
    ('"enabled"', "unreadable"),
    ("[" * 100_000, "unreadable"),
    ("{}", "unknown_version"),
    (good_row(version=2), "unknown_version"),
    (good_row(version="1"), "unknown_version"),
    (good_row(version=True), "unknown_version"),
    (good_row(version=1.0), "unknown_version"),
    (good_row(interests=["physics"]), "unknown_field"),
    (good_row(adaptive_start=True), "unknown_field"),
    ({k: v for k, v in good_row().items() if k != "timezone"}, "missing_field"),
    ({k: v for k, v in good_row().items() if k != "enabled"}, "missing_field"),
    (good_row(enabled="true"), "bad_enabled"),
    (good_row(enabled=1), "bad_enabled"),
    (good_row(schedule=None), "bad_schedule"),
    (good_row(schedule=[]), "bad_schedule"),
    (good_row(schedule={"mon": ["23:00", "06:00"]}), "bad_schedule"),
    (good_row(schedule=dict(good_row()["schedule"], holiday=None)), "bad_schedule"),
    (good_row(schedule=dict(good_row()["schedule"], mon=["23:00"])), "bad_schedule"),
    (
        good_row(schedule=dict(good_row()["schedule"], mon="23:00-06:00")),
        "bad_schedule",
    ),
    (
        good_row(schedule=dict(good_row()["schedule"], mon=["24:00", "06:00"])),
        "bad_time",
    ),
    (
        good_row(schedule=dict(good_row()["schedule"], mon=["7:00", "08:00"])),
        "bad_time",
    ),
    (good_row(schedule=dict(good_row()["schedule"], mon=[1380, 360])), "bad_time"),
    (
        good_row(schedule=dict(good_row()["schedule"], mon=["06:00", "06:00"])),
        "empty_window",
    ),
    (
        good_row(schedule=dict(good_row()["schedule"], tue=["05:00", "08:00"])),
        "schedule_overlap",
    ),
    (
        good_row(schedule=dict(good_row()["schedule"], mon=["03:00", "08:00"])),
        "schedule_overlap",
    ),
    (good_row(timezone=""), "bad_timezone"),
    (good_row(timezone=None), "bad_timezone"),
    (good_row(intensity="ultra"), "bad_intensity"),
    (good_row(duration_minutes=0), "bad_duration"),
    (good_row(duration_minutes=10**400), "bad_duration"),
    (good_row(duration_minutes="90"), "bad_duration"),
    (good_row(money_cap=-1), "bad_money"),
    (good_row(money_cap=10**400), "bad_money"),
    (
        json.dumps(good_row(), separators=(",", ":")).replace(
            '"money_cap":0.0', '"money_cap":NaN'
        ),
        "bad_money",
    ),
    (
        json.dumps(good_row(), separators=(",", ":")).replace(
            '"money_cap":0.0', '"money_cap":1e400'
        ),
        "bad_money",
    ),
    (good_row(set_by="owner:cli"), "bad_record"),
    (good_row(set_at=T0), "bad_record"),
    (good_row(set_by="", set_at=T0), "bad_record"),
    (good_row(set_by="owner:cli", set_at="now"), "bad_record"),
    (good_row(set_by=None, set_at=None), "bad_record"),
    (good_row(set_by="owner:cli", set_at=-1.0), "bad_record"),
    (good_row(set_by="owner:cli", set_at=1e308), "bad_record"),
    (good_row(set_by="owner:cli", set_at=10**30), "bad_record"),
    (good_row(set_by="owner:cli", set_at=2**40 + 1), "bad_record"),
]


@pytest.mark.parametrize(
    "row,word", DAMAGED, ids=[f"{n}-{word}" for n, (_, word) in enumerate(DAMAGED)]
)
def test_every_damaged_shape_of_the_row_reads_as_off_with_the_defaults_and_names_why(
    db, row, word
):
    text = row if isinstance(row, str) else json.dumps(row, separators=(",", ":"))
    put(db, text)
    loaded = config.load(db)
    assert word in config.ERRORS
    assert loaded == config.Loaded(config.SleepConfig(), word)
    assert loaded.damaged and loaded.config.enabled is False
    assert config.parse(text) == loaded


def test_the_damaged_shapes_hold_the_switch_on_where_they_can():
    """So a row that is used in part would show: each dict shape with a switch has it on (the bad_enabled ones
    excepted), and still reads as off."""
    shapes = [
        row
        for row, word in DAMAGED
        if isinstance(row, dict) and "enabled" in row and word != "bad_enabled"
    ]
    assert shapes and all(row["enabled"] is True for row in shapes)


def test_the_repeated_key_cases_differ_from_a_sound_row_only_by_the_repeat():
    assert config.parse(GOOD_TEXT).config == config.SleepConfig(enabled=True)
    repeated = [row for row, _ in DAMAGED[1:4]]
    assert all(len(row) > len(GOOD_TEXT) and row.startswith("{") for row in repeated)


def test_a_blob_reads_as_unreadable(db):
    put(db, b"\xff\xfe")
    assert config.load(db) == config.Loaded(config.SleepConfig(), "unreadable")


def test_a_damaged_row_is_repaired_by_the_next_save(db):
    put(db, "not json")
    assert config.load(db).damaged
    config.save(db, config.SleepConfig(enabled=True), T0, by="owner:cli")
    loaded = config.load(db)
    assert not loaded.damaged and loaded.config.enabled is True


# ---- budgets --------------------------------------------------------------------------------------------------------


def test_the_budget_table_is_the_fixed_one():
    assert config.BUDGETS == {
        "light": {
            "minutes": 30,
            "tasks": 4,
            "requests": 200,
            "bytes": 20_000_000,
            "model_calls": 0,
            "money": 0.0,
        },
        "standard": {
            "minutes": 90,
            "tasks": 8,
            "requests": 400,
            "bytes": 40_000_000,
            "model_calls": 0,
            "money": 0.0,
        },
        "deep": {
            "minutes": 240,
            "tasks": 12,
            "requests": 400,
            "bytes": 80_000_000,
            "model_calls": 0,
            "money": "owner",
        },
    }
    assert set(config.BUDGETS) == set(config.INTENSITIES)


def test_the_budget_table_is_read_only():
    with pytest.raises(TypeError):
        config.BUDGETS["light"] = {}
    with pytest.raises(TypeError):
        config.BUDGETS["deep"]["tasks"] = 99
    with pytest.raises(TypeError):
        config.BUDGETS["standard"]["minutes"] += 1
    assert config.budget_digest() == BUDGET_DIGEST


def test_the_budget_table_digest_is_pinned():
    assert config.budget_digest() == BUDGET_DIGEST


def test_the_budget_of_a_config_is_its_intensitys_row_and_only_deep_spends_the_owners_money():
    assert config.budget(config.SleepConfig()) == dict(config.BUDGETS["standard"])
    assert (
        config.budget(config.SleepConfig(intensity="light", money_cap=5.0))["money"]
        == 0.0
    )
    assert (
        config.budget(config.SleepConfig(intensity="standard", money_cap=5.0))["money"]
        == 0.0
    )
    deep = config.budget(config.SleepConfig(intensity="deep", money_cap=2.5))
    assert deep == dict(config.BUDGETS["deep"], money=2.5)
    assert config.budget(config.SleepConfig(intensity="deep"))["money"] == 0.0
    deep["tasks"] = 99  # a copy: the table is untouched
    assert (
        config.BUDGETS["deep"]["tasks"] == 12
        and config.budget_digest() == BUDGET_DIGEST
    )
