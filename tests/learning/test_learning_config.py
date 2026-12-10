"""The learning settings (learning/config.py): one `meta` row "learning", off by default and when damaged, never used
in part, written only by save()/write_row(), carried from the live file through a restore (checkpoints.CARRIED_ROWS),
and the fixed cost vectors of spec 15.2 and 16.1."""
from contextlib import closing
import json

import pytest

from learning_testkit import T0, individual
from neuroscifi.instance import checkpoints, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.learning import config


def test_learning_ships_off_and_a_missing_row_reads_as_the_defaults(tmp_path):
    db, _ = individual(tmp_path)
    loaded = config.load(db)
    assert loaded == config.Loaded(config.LearningConfig()) and not loaded.damaged
    cfg = loaded.config
    assert (cfg.mode, cfg.adapter, cfg.cost_vector) == ("off", False, "V1")
    assert dict(cfg.night) == {"decisions": 2500, "updates": 400, "cpu_seconds": 60, "wall_seconds": 900,
                               "bytes": 2_000_000}
    assert dict(cfg.caps) == {"trace_days": 90, "traces": 20_000, "gaps": 500, "experiments": 5_000,
                              "candidates": 200, "rejected_payload_days": 180, "uses": 20_000, "policies": 100}
    assert db.execute("SELECT 1 FROM meta WHERE key='learning'").fetchone() is None     # nothing written at birth


def test_the_cost_vectors_are_those_of_the_specification():
    v1, v2, v3 = (config.COST_VECTORS[v] for v in ("V1", "V2", "V3"))
    assert dict(v1) == {"right_act": 1.0, "wrong_confident": -4.0, "wrong": -1.0, "confident_at": 0.8,
                        "reference": -1.0, "question": -1.0, "defer": 0.0}
    assert dict(v2) == dict(v1) | {"reference": -0.25}
    assert dict(v3) == dict(v1) | {"wrong_confident": -2.0, "defer": -0.1}
    assert config.LearningConfig(cost_vector="V2").costs is v2
    with pytest.raises(TypeError):
        v1["defer"] = 1.0


def test_save_writes_one_canonical_row_and_load_reads_it_back(tmp_path):
    db, _ = individual(tmp_path)
    version = store.state_version(db)
    cfg = config.LearningConfig(mode="propose", cost_vector="V3",
                                night=dict(config.LearningConfig().night) | {"decisions": 5000})
    loaded = config.save(db, cfg, T0 + 5, by="owner:cli")
    assert loaded == config.Loaded(cfg, None, "owner:cli", T0 + 5)
    assert store.state_version(db) == version + 1
    text = db.execute("SELECT value FROM meta WHERE key='learning'").fetchone()[0]
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))
    assert json.loads(text)["night"]["decisions"] == 5000 and json.loads(text)["set_by"] == "owner:cli"
    assert config.dump(config.LearningConfig()) == config.dump(config.parse(config.dump(config.LearningConfig())).config)
    with pytest.raises(RuntimeError):
        config.write_row(db, cfg, T0, by="owner:cli")                  # only inside the caller's transaction
    with pytest.raises(ValidationError, match="bad_config"):
        config.save(db, {"mode": "propose"}, T0, by="owner:cli")
    with pytest.raises(ValidationError, match="bad_record"):
        config.save(db, cfg, T0, by="")


@pytest.mark.parametrize("field, value, word", [
    ("mode", "on", "bad_mode"), ("mode", None, "bad_mode"), ("adapter", 1, "bad_adapter"),
    ("cost_vector", "V4", "bad_cost_vector"), ("night", {"decisions": 1}, "bad_night"),
    ("night", dict(config.LearningConfig().night) | {"bytes": 0}, "bad_night"),
    ("night", dict(config.LearningConfig().night) | {"updates": True}, "bad_night"),
    ("caps", dict(config.LearningConfig().caps) | {"traces": 10 ** 9}, "bad_caps"),
    ("caps", dict(config.LearningConfig().caps) | {"gaps": 1.5}, "bad_caps"),
    ("version", 2, "unknown_version"),
    ("gap_k", 0, "bad_gap_k"), ("gap_k", 1.5, "bad_gap_k"), ("gap_k", True, "bad_gap_k"),
    ("gap_tolerance", 0, "bad_gap_tolerance"), ("gap_tolerance", 1, "bad_gap_tolerance"),
    ("gap_tolerance", float("nan"), "bad_gap_tolerance"), ("gap_tolerance", "0.1", "bad_gap_tolerance"),
])
def test_a_bad_value_is_refused_with_its_word(field, value, word):
    with pytest.raises(ValidationError, match=word):
        config.LearningConfig(**{field: value})
    assert word in config.ERRORS


@pytest.mark.parametrize("text, word", [
    ("not json", "unreadable"), ("[]", "unreadable"), ('{"version":1,"version":1}', "unreadable"),
    ('{"mode":"off"}', "unknown_version"), ('{"version":2}', "unknown_version"),
    ('{"version":1}', "missing_field"),
])
def test_a_damaged_row_reads_as_off_with_its_word(tmp_path, text, word):
    db, _ = individual(tmp_path)
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES('learning',?)", (text,))
    loaded = config.load(db)
    assert loaded.config == config.LearningConfig() and loaded.config.mode == "off"
    assert loaded.problem == word and loaded.damaged


def test_a_whole_row_with_one_field_wrong_is_never_used_in_part():
    good = json.loads(config.dump(config.LearningConfig(mode="propose")))
    for bad, word in ((good | {"mode": "always"}, "bad_mode"), (good | {"extra": 1}, "unknown_field"),
                      (good | {"set_by": "owner:cli"}, "bad_record"),
                      (good | {"caps": dict(good["caps"]) | {"uses": -1}}, "bad_caps"),
                      (good | {"gap_k": 0}, "bad_gap_k"), (good | {"gap_tolerance": 2}, "bad_gap_tolerance")):
        loaded = config.parse(json.dumps(bad))
        assert (loaded.config, loaded.problem) == (config.LearningConfig(), word)


def test_the_settings_row_is_carried_from_the_live_file_through_a_restore(tmp_path):
    """Turned on before the archive, back off since: the restored copy has the live file's row (off), not the
    archive's; a row the live file does not hold leaves the copy."""
    db, path = individual(tmp_path)
    config.save(db, config.LearningConfig(mode="propose"), T0 + 1, by="owner:cli")
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    config.save(db, config.LearningConfig(mode="observe", cost_vector="V2"), T0 + 20, by="owner:console")
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 30)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert config.load(copy) == config.load(db)
        assert config.load(copy).config.mode == "observe"
    assert "learning" in checkpoints.CARRIED_ROWS
    with store.write(db):
        db.execute("DELETE FROM meta WHERE key='learning'")
    checkpoints.restore(db, archive["id"], tmp_path / "again.sqlite", T0 + 40)
    with closing(store.connect(tmp_path / "again.sqlite")) as copy:
        assert copy.execute("SELECT 1 FROM meta WHERE key='learning'").fetchone() is None
        assert config.load(copy).config.mode == "off"


def test_the_gap_rule_s_settings_are_optional_and_kept_when_set():
    """gap_k and gap_tolerance (RECURSIVE R3-A1): absent from the row at their defaults, read back when set."""
    plain = json.loads(config.dump(config.LearningConfig()))
    assert "gap_k" not in plain and "gap_tolerance" not in plain
    assert (config.LearningConfig().gap_k, config.LearningConfig().gap_tolerance) == (3, 0.10)
    cfg = config.LearningConfig(mode="propose", gap_k=2, gap_tolerance=0.25)
    loaded = config.parse(config.dump(cfg))
    assert (loaded.config.gap_k, loaded.config.gap_tolerance, loaded.problem) == (2, 0.25, None)


def test_match_min_is_optional_60_by_default_and_bounded():
    """match_min (RECURSIVE R4-B match_min): a row without it reads as 60, the default is never written, a value from
    30 to 2,000 is kept, anything else makes the row read as the defaults."""
    plain = config.dump(config.LearningConfig(mode="propose"))
    assert "match_min" not in json.loads(plain) and config.parse(plain).config.match_min == config.MATCH_MIN == 60
    for value in (30, 61, 2000):
        kept = config.parse(config.dump(config.LearningConfig(mode="propose", match_min=value)))
        assert (kept.config.match_min, kept.config.mode, kept.problem) == (value, "propose", None)
    for bad in (29, 2001, 60.0, True, "60"):
        with pytest.raises(ValidationError, match="bad_match_min"):
            config.LearningConfig(match_min=bad)
        out = config.parse(plain[:-1] + ',"match_min":' + json.dumps(bad) + '}')
        assert (out.problem, out.config) == ("bad_match_min", config.LearningConfig())


def test_practice_is_optional_own_by_default_and_kept_when_generic():
    """practice (RECURSIVE R3-A4): a row written before it existed reads as `own`, the default is never written, and
    a word not in PRACTICES makes the row read as the defaults."""
    plain = config.dump(config.LearningConfig(mode="propose"))
    assert "practice" not in json.loads(plain) and config.parse(plain).config.practice == "own"
    generic = config.parse(config.dump(config.LearningConfig(mode="propose", practice="generic")))
    assert (generic.config.practice, generic.config.mode, generic.problem) == ("generic", "propose", None)
    bad = config.parse(plain[:-1] + ',"practice":"replay"}')
    assert (bad.problem, bad.config) == ("bad_practice", config.LearningConfig())
    with pytest.raises(ValidationError, match="bad_practice"):
        config.LearningConfig(practice="")
