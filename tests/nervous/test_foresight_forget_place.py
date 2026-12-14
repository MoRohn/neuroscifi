"""The owner forgets a place (PREDICTIVE H2): `nsf nervous foresight forget-place PLACE` deletes that place's foresight
corrections, decision records and local associations in every version, the product's caller of
foresight.store.forget_scope (through store.forget_place); another place keeps its own. A revoke does not forget a
place (the evaluator's harness revokes after every task, and a place granted again keeps what was learned). A file
without foresight tables is untouched."""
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


def test_forget_place_deletes_decisions_corrections_and_associations_of_that_place_only(individual, capsys):
    db, path = individual
    _, a = _place(db, "example.org")
    _, b = _place(db, "other.example")
    _consolidated(db)
    assert _held(db, a)[:2] == (10, 1) and _held(db, a)[2] > 0 and _held(db, b)[:2] == (10, 1)
    keep = _held(db, b)
    code = nsf.main(["nervous", "foresight", "forget-place", "example.org", "--db", str(path), "--json"])
    assert code == 0 and json.loads(capsys.readouterr().out) == {"forgotten": "example.org"}
    assert _held(db, a) == (0, 0, 0)                      # decisions, corrections and associations of the place
    assert _held(db, b) == keep                           # another place keeps its own


def test_revoking_a_grant_does_not_forget_its_place(individual):
    db, _ = individual
    gid, a = _place(db, "example.org")
    grants.revoke(db, gid, NOW, by="owner_cli")
    assert _held(db, a)[:2] == (10, 1)
    assert grants.revoke_all(db, NOW + 1, by="owner_cli") == 0


def test_a_file_without_foresight_tables_is_revoked_as_before(individual):
    db, _ = individual
    gid = grants.grant(db, SPEC | {"scope_value": "example.org"}, T0, by="owner_cli")
    for table in ("foresight_refs", "foresight_decisions", "foresight_assoc", "foresight_corrections",
                  "foresight_versions"):
        db.execute(f"DROP TABLE IF EXISTS {table}")
    assert not store.present(db)
    grants.revoke(db, gid, NOW, by="owner_cli")
    assert store.forget_place(db, "web", "example.org") is None


def test_forget_place_takes_a_place_a_revoked_grant_named_and_refuses_one_no_grant_named(individual, capsys):
    db, path = individual
    gid, a = _place(db, "example.org")
    grants.revoke(db, gid, NOW, by="owner_cli")
    code = nsf.main(["nervous", "foresight", "forget-place", "example.org", "--db", str(path)])
    assert code == 0 and "Everything foresight held for example.org was forgotten." in capsys.readouterr().out
    assert _held(db, a) == (0, 0, 0)
    code = nsf.main(["nervous", "foresight", "forget-place", "nowhere.example", "--db", str(path)])
    assert code == 2 and "no grant names that place" in capsys.readouterr().err
    assert store.forget_place(db, "web", "example.org") == {"corrections": 0, "decisions": 0, "associations": 0}
