"""The fixed names of mcs/contracts.py that Wave 1 adds (lane 1-A): the mechanism's name in the look files, and the
words and numbers of the tables of migration 22 (their match with the database: tests/mcs/test_schema.py)."""
from neuroscifi.mcs import contracts


def test_the_mechanism_is_named_m1_in_the_look_files_beside_its_capability():
    """Preregistration Correction 40 item 11: "M1" in every look file and ledger line; the product maps it to its
    improvement-ledger capability when it promotes the mechanism."""
    assert contracts.PLASTICITY_MECHANISM == "M1"
    assert contracts.PLASTICITY_CAPABILITY == "mcs.plasticity.reading_error"
    assert contracts.PLASTICITY_MECHANISM != contracts.PLASTICITY_CAPABILITY


def test_the_stored_families_are_the_families_without_a_home():
    """ARCHITECTURE 4: only change.alarm and epoch.match write mcs_predictions; reading.next is recomputed on read
    and every other family is read through an adapter."""
    assert contracts.STORED_FAMILIES == ("change.alarm", "epoch.match")
    assert set(contracts.STORED_FAMILIES) <= set(contracts.FAMILIES)


def test_the_words_of_the_references_and_the_ids():
    assert contracts.TARGET_KINDS == ("question",)
    assert contracts.REF_OWNER_KINDS == ("prediction",)
    assert contracts.REF_KINDS == ("epoch", "question", "reading")
    assert contracts.PREDICTION_ID_PREFIX == "mpr_" != contracts.PROPOSAL_ID_PREFIX
    assert contracts.PREDICTION_ID_HEX == contracts.PROPOSAL_ID_HEX == 32
    assert contracts.DIGEST_HEX == 16
    for words in (contracts.STORED_FAMILIES, contracts.TARGET_KINDS, contracts.REF_OWNER_KINDS, contracts.REF_KINDS):
        assert all(w and not w.strip("abcdefghijklmnopqrstuvwxyz0123456789_.-") for w in words)


def test_the_retention_numbers_of_section_3_3():
    assert (contracts.PREDICTION_SETTLED_DAYS, contracts.PREDICTION_OPEN_GRACE_DAYS, contracts.PREDICTION_MAX_ROWS) == \
        (400, 30, 100_000)
