"""The sentinel's thresholds are a frozen record pinned here (ARCHITECTURE 11): a change to any of them, or to the
envelope constants they are derived from, fails this test, and the registry digest the sentinel compiles in is the
registry's pinned one (tests/mcs/test_registry_pin.py)."""
from dataclasses import FrozenInstanceError, asdict

import pytest

from neuroscifi.mcs import registry, sentinel
from test_registry_pin import PINNED as REGISTRY_PINNED

PINNED = "b7439ec60fee4492536a54b47a85241aa0bc30b1aa363f12894f082467cdad93"


def test_the_thresholds_are_pinned():
    assert sentinel.pinned() == PINNED
    assert asdict(sentinel.THRESHOLDS) == {
        "regret_odds": registry.ENVELOPE.regret_odds, "band": registry.ENVELOPE.band,
        "rollback_at_or_above": sentinel.THRESHOLDS.rollback_at_or_above, "revisions": registry.ENVELOPE.revisions,
        "revision_window": registry.ENVELOPE.revision_window, "reversals": registry.ENVELOPE.reversals,
        "reversal_window": registry.ENVELOPE.reversal_window}


def test_the_compiled_registry_pin_is_the_registry_s():
    assert sentinel.PIN == REGISTRY_PINNED == registry.digest()


def test_the_thresholds_cannot_be_changed_in_place():
    with pytest.raises(FrozenInstanceError):
        sentinel.THRESHOLDS.regret_odds = 2
