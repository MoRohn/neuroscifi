"""The settings row `nervous` (NERVOUS SPEC 5): defaults, bounds, the canonical row, every way a row can be damaged
and what a damaged row means (everything inert), the two writers, and `nsf nervous config`."""
import json

import pytest

from neuroscifi import cli
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import config, vocab
from neuroscifi.nervous import cli as nervous_cli

from nervous_testkit import T0, Env, Op, decide, grant, individual, path

POLICY = "np_" + "1" * 32


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _row(**change):
    row = json.loads(config.dump(config.NervousConfig(), by="owner_cli", at=T0))
    row.update(change)
    return json.dumps(row)


def test_no_row_reads_as_the_defaults_with_no_problem(db):
    loaded = config.load(db)
    assert loaded == config.Loaded(config.NervousConfig()) and not loaded.inert
    assert loaded.config.origins == vocab.GRANT_ORIGINS and loaded.config.halted is False
    assert loaded.config.promotion == "owner" and loaded.config.night_operations_cap == 0
    assert set(loaded.config.as_row()) == set(config.FIELDS)


def test_the_row_is_canonical_and_reads_back(db):
    cfg = config.NervousConfig(max_steps=12, origins=("owner", "cli"), pinned=("skill_k",),
                               replay_weights={"failure": 0.2, "novelty": 0.3, "recency": 0.5})
    with store.write(db):
        config.write_row(db, cfg, T0, by="owner_cli")
    text = db.execute("SELECT value FROM meta WHERE key='nervous'").fetchone()[0]
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    loaded = config.load(db)
    assert loaded.config == cfg and loaded.config.origins == ("cli", "owner")          # vocabulary order
    assert (loaded.set_by, loaded.set_at, loaded.problem) == ("owner_cli", T0, None)


@pytest.mark.parametrize("text, problem", [
    ("{not json", "unreadable"),
    ("[]", "unreadable"),
    ('{"version": 1, "version": 1}', "unreadable"),                           # a repeated key
    (_row(version=2), "unknown_version"),
    (_row(version=True), "unknown_version"),
    (_row(extra=1), "unknown_field"),
    (json.dumps({k: v for k, v in json.loads(_row()).items() if k != "halted"}), "missing_field"),
    (_row(halted="yes"), "bad_halted"),
    (_row(origins=["mcp"]), "bad_origins"),
    (_row(origins=["cli", "cli"]), "bad_origins"),
    (_row(promotion="always"), "bad_promotion"),
    (_row(max_steps=0), "bad_max_steps"),
    (_row(max_steps=201), "bad_max_steps"),
    (_row(max_tokens=1.5), "bad_max_tokens"),
    (_row(exploration_share=0.5), "bad_exploration_share"),
    (_row(promotion_floor=0.5), "bad_promotion_floor"),
    (_row(replay_weights={"failure": 1.0}), "bad_replay_weights"),
    (_row(night_operations=1), "bad_night_operations"),
    (_row(pinned=["max_steps"]), "bad_pinned"),
    (_row(mesh_address="example.org:80"), "bad_mesh_address"),
    (_row(set_by="model"), "bad_record"),
    (json.dumps({k: v for k, v in json.loads(_row()).items() if k != "set_at"}), "bad_record"),
])
def test_a_damaged_row_has_its_word(db, text, problem):
    assert problem in config.ERRORS
    loaded = config.parse(text)
    assert (loaded.problem, loaded.config) == (problem, config.NervousConfig()) and loaded.inert


def test_unreadable_row_is_inert(db, tmp_path):
    """SPEC 5.3: while the row cannot be read, authority refuses every operation `settings_unreadable` (here with a
    grant that would allow it), and the owner's `config show` says so with the command that ends it."""
    work = tmp_path / "work"
    work.mkdir()
    grant(db, environment="files", scope_value=str(work), risk_max="persistent")
    op = Op(targets=(path(work / "a"),), value_source="text", value_ref="x")
    assert decide(db, op, Env()).allowed
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('nervous', '{\"version\": 1}')")
    assert config.load(db).problem == "missing_field" and config.load(db).inert
    assert decide(db, op, Env()).reason == "settings_unreadable"
    _, lines = nervous_cli._cmd_config(db, _args("show"), T0)
    assert "could not be read (missing_field)" in lines[0] and "nsf nervous config reset" in lines[0]
    with pytest.raises(nervous_cli.Refused):
        nervous_cli._cmd_config(db, _args("set", field="max_steps", value="10"), T0)
    with pytest.raises(nervous_cli.Refused):
        nervous_cli._cmd_resume(db, None, T0)
    nervous_cli._cmd_config(db, _args("reset"), T0)
    assert config.load(db).problem is None and decide(db, op, Env()).allowed


def test_write_row_needs_a_transaction_and_an_owner(db):
    with pytest.raises(RuntimeError):
        config.write_row(db, config.NervousConfig(), T0, by="owner_cli")
    with store.write(db):
        for by in ("regulation:" + POLICY, "model", None):
            with pytest.raises(ValidationError):
                config.write_row(db, config.NervousConfig(), T0, by=by)
        with pytest.raises(ValidationError):
            config.write_row(db, {"halted": True}, T0, by="owner_cli")
    before = store.state_version(db)
    with store.write(db):
        config.write_row(db, config.NervousConfig(), T0, by="owner_setup")
    assert store.state_version(db) == before + 1 and config.load(db).set_by == "owner_setup"


def test_write_regulated_moves_only_unpinned_regulated_fields_within_bounds(db):
    with store.write(db):
        loaded = config.write_regulated(db, "skill_k", 4, T0, policy_id=POLICY)
    assert loaded.config.skill_k == 4 and loaded.set_by == "regulation:" + POLICY
    with store.write(db):
        with pytest.raises(ValidationError):
            config.write_regulated(db, "max_steps", 10, T0, policy_id=POLICY)
        with pytest.raises(ValidationError):
            config.write_regulated(db, "skill_k", 5, T0, policy_id="np_bad")
        with pytest.raises(Conflict, match="bad_skill_k"):
            config.write_regulated(db, "skill_k", 11, T0, policy_id=POLICY)
        config.write_row(db, config.NervousConfig(pinned=("skill_k",)), T0, by="owner_cli")
        with pytest.raises(Conflict, match="pinned"):
            config.write_regulated(db, "skill_k", 5, T0, policy_id=POLICY)
        db.execute("UPDATE meta SET value='{' WHERE key='nervous'")
        with pytest.raises(Conflict, match="unreadable"):
            config.write_regulated(db, "skill_k", 5, T0, policy_id=POLICY)
    with pytest.raises(RuntimeError):
        config.write_regulated(db, "skill_k", 5, T0, policy_id=POLICY)


class _args:
    def __init__(self, action, field=None, value=None):
        self.config_action, self.field, self.value = action, field, value


def test_the_config_command(db):
    out, lines = nervous_cli._cmd_config(db, _args("show"), T0)
    assert lines[-1] == "never written: the defaults" and "max_steps = 30" in lines
    assert out["config"] == config.NervousConfig().as_row()
    nervous_cli._cmd_config(db, _args("set", "max_steps", "12"), T0)
    nervous_cli._cmd_config(db, _args("set", "origins", "owner,cli"), T0)
    nervous_cli._cmd_config(db, _args("set", "replay_weights", '{"failure": 0.6, "novelty": 0.2, "recency": 0.2}'), T0)
    nervous_cli._cmd_config(db, _args("pin", "skill_k"), T0)
    cfg = config.load(db).config
    assert (cfg.max_steps, cfg.origins, cfg.pinned, cfg.replay_weights["failure"]) == (12, ("cli", "owner"),
                                                                                      ("skill_k",), 0.6)
    with pytest.raises(nervous_cli.Refused, match=r"bad_max_steps \(from 1 to 200\)"):
        nervous_cli._cmd_config(db, _args("set", "max_steps", "500"), T0)
    for bad in (_args("set", "version", "2"), _args("set", "colour", "1"), _args("pin", "max_steps")):
        with pytest.raises(nervous_cli.Refused):
            nervous_cli._cmd_config(db, bad, T0)
    nervous_cli._cmd_config(db, _args("unpin", "skill_k"), T0)
    nervous_cli._cmd_config(db, _args("reset", "max_steps"), T0)
    cfg = config.load(db).config
    assert cfg.max_steps == 30 and cfg.origins == ("cli", "owner") and cfg.pinned == ()
    nervous_cli._cmd_config(db, _args("reset"), T0)
    assert config.load(db).config == config.NervousConfig()


def test_the_command_runs_from_nsf(tmp_path, capsys):
    _, where = individual(tmp_path, "c.sqlite")
    assert cli.main(["nervous", "config", "set", "max_steps", "9", "--db", str(where)]) == 0
    assert cli.main(["nervous", "config", "show", "--json", "--db", str(where)]) == 0
    assert json.loads(capsys.readouterr().out.split("\n", 1)[1])["config"]["max_steps"] == 9
    assert cli.main(["nervous", "config", "set", "max_steps", "0", "--db", str(where)]) == 2
    assert "bad_max_steps" in capsys.readouterr().err
