"""The ablation parts of foresight's mode row (PREDICTIVE lane action 10): only config.py writes them; absent means
every part; a damaged list reads off; the evaluator's arms."""
import pytest

from neuroscifi.foresight import config
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import ValidationError

T0 = 1_800_000_000.0


@pytest.fixture
def db(tmp_path):
    handle = instance_store.create(tmp_path / "i.sqlite", T0)
    yield handle
    handle.close()


def test_parts_are_all_unless_named_and_a_damaged_list_reads_off(db):
    assert config.settings(db) == ("off", config.PARTS)
    config.set_mode(db, "active")
    assert config.settings(db) == ("active", config.PARTS)
    config.set_mode(db, "shadow", ["ego", "instinct"])
    assert config.settings(db) == ("shadow", ("instinct", "ego")) and config.mode(db) == "shadow"
    assert config.parts(db) == ("instinct", "ego")
    for bad in ('{"mode":"active","parts":["telepathy"]}', '{"mode":"active","parts":["ego","ego"]}',
                '{"mode":"active","parts":"ego"}', '{"mode":"active","parts":[{"a":1}]}',
                '{"mode":"active","other":1}'):
        assert config.parse_mode(bad) == "off" and config.parse_parts(bad) == config.PARTS
    assert config.parse_parts('{"mode":"observe","parts":[]}') == ()
    with pytest.raises(ValidationError):
        config.set_mode(db, "active", ["telepathy"])
    with pytest.raises(ValidationError):
        config.set_mode(db, "active", ["ego", "ego"])


def test_the_arms():
    assert config.ARMS["instincts_fixed"] == ("active", ("instinct",))
    assert config.ARMS["deliberation"] == ("active", ("instinct", "deliberation"))
    assert config.ARMS["intuition"] == ("active", ("instinct", "intuition"))
    assert config.ARMS["full"] == ("active", config.PARTS)
    # every fixed part and nothing learned: full minus fixed_all isolates what the learned state adds
    assert config.ARMS["fixed_all"] == ("active", ("instinct", "reflex", "correction"))


def test_set_arm(db):
    config.set_arm(db, "instincts_fixed")
    assert config.settings(db) == ("active", ("instinct",))
    config.set_arm(db, "full")
    assert config.settings(db) == ("active", config.PARTS)
    config.set_arm(db, "fixed_all")
    assert config.settings(db) == ("active", ("instinct", "reflex", "correction"))
    assert config.parts(db) == ("instinct", "reflex", "correction")
    with pytest.raises(ValidationError):
        config.set_arm(db, "current")
