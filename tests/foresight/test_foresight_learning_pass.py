"""The evaluator's foresight arms in the encounter runner (PREDICTIVE lane action): between blocks foresight's
learning pass makes a version the simulated owner adopts, and before `adaptation` the owner's corrections are stored
as the owner's answer is; an arm that is not foresight's is refused."""
import pytest

from neuroscifi.acceptance.foresight import encounters
from neuroscifi.foresight import config as fconfig
from neuroscifi.foresight import relations
from neuroscifi.foresight import store as fstore
from neuroscifi.instance import store as istore


@pytest.fixture
def db(tmp_path):
    handle = istore.create(tmp_path / "i.sqlite", 1_800_000_000.0)
    yield handle
    handle.close()


def _resolved(db, scope, k):
    d = fstore.commit(db, domain="action", scope=scope, point="after_write", cues=relations.cues("acknowledged_only"),
                      allowed=("defer", "fresh_read"), chosen="fresh_read", existing="fresh_read", now=1000.0 + k,
                      mode="active")
    fstore.resolve(db, d, resolution="supported", source="independent_check", now=1001.0 + k)


def test_the_pass_adopts_its_version_and_the_owner_answers_before_adaptation(db):
    scope = fconfig.scope_key(db, "service", "records-contacts")
    for k in range(3):
        _resolved(db, scope, k)
    out = encounters.learning_pass(db, 0, "practice", "calibration")
    assert out["version"] is not None and fstore.current(db, "adopted") == out["adopted"] == out["version"]
    assert out["corrections"] == []
    assert fstore.decisions(db, pending=True) == []
    again = encounters.learning_pass(db, 0, "changed", "adaptation")
    assert again["version"] is None and "adopted" not in again
    given = encounters.corrections(0)
    assert len(again["corrections"]) == len(given) == 2
    for c in given:
        (stored,) = fstore.corrections(db, fconfig.scope_key(db, "service", c["workspace"]))
        assert (stored["rule"], stored["value"]) == (c["rule"], c["value"])


def test_only_foresights_arms_are_taken(tmp_path):
    with pytest.raises(encounters.EncounterError):
        encounters.run(tmp_path / "r", ["learning_off"], [0], foresight="current")
