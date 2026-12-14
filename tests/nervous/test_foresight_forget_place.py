"""A place leaves with its grant (PREDICTIVE H2): revoking the grants of a place, or `nsf nervous foresight
forget-place PLACE`, deletes that place's foresight corrections, decision records and local associations, the callers of
foresight.store.forget_scope in the product (store.forget_place); another place keeps its own, and a place another
grant in force still names is kept. A file without foresight tables, or whose individual never made a scope key, is
untouched (no salt is made by a revoke)."""
from pathlib import Path
import json
import sys

import pytest

from neuroscifi import cli as nsf
from neuroscifi.foresight import config, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.nervous import cli as nervous_cli, grants

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "foresight"))
import synthetic  # noqa: E402
from synthetic import T0  # noqa: E402

ALLOWED = ("fresh_read", "retry", "ask", "finish")
CHEAP = synthetic.Situation(cues("stale"), "fresh_read", effects={"target_changed": 1.0}, allowed=ALLOWED)
NOW = T0 + 10_000
SPEC = {"environment": "web", "risk_max": "observe"}


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "i.sqlite"
    instance_store.create(path, T0).close()
    monkeypatch.setattr(nervous_cli, "_now", lambda: NOW)
    db = instance_store.connect(path)
    yield db, path
    db.close()


def _place(db, host, kind="web"):
    """A grant for `host`, and a place's foresight: ten decisions, a correction and the associations a pass made."""
    gid = grants.grant(db, SPEC | {"scope_value": host}, T0, by="owner_cli")
    scope = config.scope_key(db, kind, host)
    synthetic.write(db, synthetic.stream(5, 10, [CHEAP], scope=scope))
    store.record_correction(db, scope, "authoritative_view", "fresh_view", T0 + 1)
    return gid, scope


def _held(db, scope):
    return len(store.decisions(db, scope=scope)), len(store.corrections(db, scope)), \
        db.execute("SELECT count(*) FROM foresight_assoc WHERE scope=?", (scope,)).fetchone()[0]


def _consolidated(db):
    from neuroscifi.foresight import learn
    config.set_mode(db, "observe")
    learn.consolidation_pass(db, T0 + 5000)


def test_revoking_a_grant_forgets_its_place_and_only_its_place(individual):
    db, _ = individual
    gone, a = _place(db, "example.org")
    _, b = _place(db, "other.example")
    _consolidated(db)
    assert _held(db, a)[:2] == (10, 1) and _held(db, a)[2] > 0 and _held(db, b)[:2] == (10, 1)
    keep = _held(db, b)
    grants.revoke(db, gone, NOW, by="owner_cli")
    assert _held(db, a) == (0, 0, 0)                      # decisions, corrections and associations of the place
    assert _held(db, b) == keep                           # another place keeps its own


def test_revoke_all_forgets_every_place_revoked_and_a_place_another_live_grant_names_stays(individual):
    db, _ = individual
    first, a = _place(db, "example.org")
    _, b = _place(db, "other.example")
    grants.grant(db, SPEC | {"scope_value": "example.org"}, T0 + 1, by="owner_cli")   # a second grant, same place
    grants.revoke(db, first, NOW, by="owner_cli")
    assert _held(db, a)[:2] == (10, 1)                    # a grant in force still names it
    assert grants.revoke_all(db, NOW + 1, by="owner_cli") == 2
    assert _held(db, a) == (0, 0, 0) and _held(db, b) == (0, 0, 0)


def test_a_revoke_makes_no_scope_key_where_foresight_never_ran(individual):
    db, _ = individual
    gid = grants.grant(db, SPEC | {"scope_value": "example.org"}, T0, by="owner_cli")
    grants.revoke(db, gid, NOW, by="owner_cli")
    assert db.execute("SELECT count(*) FROM meta WHERE key LIKE 'foresight.%'").fetchone()[0] == 0


def test_a_file_without_foresight_tables_is_revoked_as_before(individual):
    db, _ = individual
    gid = grants.grant(db, SPEC | {"scope_value": "example.org"}, T0, by="owner_cli")
    for table in ("foresight_refs", "foresight_decisions", "foresight_assoc", "foresight_corrections",
                  "foresight_versions"):
        db.execute(f"DROP TABLE IF EXISTS {table}")
    assert not store.present(db)
    grants.revoke(db, gid, NOW, by="owner_cli")
    assert store.forget_place(db, "web", "example.org") is None


def test_forget_place_command_forgets_a_place_a_grant_names_in_force_or_revoked(individual, capsys):
    db, path = individual
    gid, a = _place(db, "example.org")
    other, b = _place(db, "other.example")
    code = nsf.main(["nervous", "foresight", "forget-place", "example.org", "--db", str(path), "--json"])
    assert code == 0 and json.loads(capsys.readouterr().out) == {"forgotten": "example.org"}
    assert _held(db, a) == (0, 0, 0) and _held(db, b)[:2] == (10, 1)
    assert store.forget_place(db, "web", "other.example")["decisions"] == 10         # the same call the grants make
    code = nsf.main(["nervous", "foresight", "forget-place", "nowhere.example", "--db", str(path)])
    assert code == 2 and "no grant names that place" in capsys.readouterr().err
    assert gid != other
