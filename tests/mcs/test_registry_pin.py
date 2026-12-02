"""The registry pin (ARCHITECTURE 6.4): the sha256 of the canonical JSON of PARAMETERS, ENVELOPE, EXCLUDED and the
registered variants equals the value pinned here. Any change of any constant, grid, bound, step, variant or excluded
item fails this test, so changing one is a visible act in review."""
import dataclasses
import hashlib
import json

from neuroscifi.mcs import registry

PINNED = "c73661ebab7739e43155c5359b1512911bae22f5d1637bd745917e429abf5de9"


def test_the_registry_matches_its_pin():
    assert registry.digest() == PINNED


def test_the_digest_is_the_canonical_json_written_out():
    content = {"parameters": [dataclasses.asdict(p) for p in registry.PARAMETERS.values()],
               "envelope": dataclasses.asdict(registry.ENVELOPE),
               "variants": [dataclasses.asdict(v) for v in registry.VARIANTS.values()],
               "default_variant": registry.DEFAULT_VARIANT,
               "excluded": [dataclasses.asdict(e) for e in registry.EXCLUDED]}
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)
    assert hashlib.sha256(text.encode("ascii")).hexdigest() == PINNED


def test_any_change_moves_the_digest(monkeypatch):
    seen = {registry.digest()}
    changes = [("ENVELOPE", dataclasses.replace(registry.ENVELOPE, open_odds=3)),
               ("ENVELOPE", dataclasses.replace(registry.ENVELOPE, dwell=7)),
               ("ENVELOPE", dataclasses.replace(registry.ENVELOPE, band=1e-8)),
               ("DEFAULT_VARIANT", "V2"),
               ("EXCLUDED", registry.EXCLUDED[:-1]),
               ("PARAMETERS", {**registry.PARAMETERS, registry.READING_ERROR: dataclasses.replace(
                   registry.PARAMETERS[registry.READING_ERROR], step=3)}),
               ("PARAMETERS", {**registry.PARAMETERS, registry.READING_ERROR: dataclasses.replace(
                   registry.PARAMETERS[registry.READING_ERROR], grid=(0.05, 0.10, 0.15, 0.20, 0.31))}),
               ("VARIANTS", {**registry.VARIANTS, "V3": dataclasses.replace(registry.VARIANTS["V3"],
                                                                            pool_strength=31)})]
    for name, value in changes:
        with monkeypatch.context() as m:
            m.setattr(registry, name, value)
            seen.add(registry.digest())
    assert len(seen) == len(changes) + 1
