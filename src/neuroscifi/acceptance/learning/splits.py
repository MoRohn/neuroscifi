"""Seed domains of the RECURSIVE-1 evaluator worlds (spec sections 11, 15.3 and 15.13). Measurement only.

Four splits, two kinds:

  public   development, selection     the 32-byte seed is SHA-256 of the fixed label LABEL.format(split); nobody
                                      chooses a seed by hand, and the label space "neuroscifi/learning/worlds/..."
                                      is disjoint from the MCS generator's ("neuroscifi/mcs/worlds/...", its audit
                                      sets included) and from Sleep's ("neuroscifi/sleep/...")
  sealed   confirmation, replication  the seed is handed in by the caller (the seal is RECURSIVE-1's own, written
                                      by another package: a drand round named in the ledger before it exists);
                                      Domain.sealed refuses to make a sealed domain without one, refuses a seed
                                      equal to any public seed of this programme or of the MCS generator, and the
                                      public constructor refuses a sealed split's name. "Replication" is a second
                                      sealed draw by the same code, run by a second operator.

A Domain records its kind and a tag that prefixes every stream name: "learning:public:<split>" or
"learning:sealed:<split>". So the same seed bytes give different worlds in a public and in a sealed domain, and
no tag of this programme equals an MCS tag ("public:<split>", "sealed:<look>", ...).

Streams. stream(name) is numpy's PCG64 (seal.generator) seeded by SHA-256 of STREAM_DOMAIN, the domain's seed and
tag + "/" + name. STREAM_DOMAIN differs from the MCS generator's (seal.STREAM_DOMAIN), so even a seed that equalled
an MCS seed would give other numbers. The primitive draws (uniform, integer, Poisson, tokens, ...) are the MCS
generator's own (streams.py), which call Generator.random() only and quantise every library float, so a world is
the same on every platform with the pinned numpy.

A domain hands out its seed only as a derived key (key(name)): a life (worlds.life) keeps such a key so that its
epochs can be drawn from the life alone, as pure data.
"""
from __future__ import annotations

import hashlib

import numpy as np

from ..mcs import seal
from ..mcs.worlds import streams as mcs_streams

LABEL = "neuroscifi/learning/worlds/{}"        # the fixed label whose SHA-256 is a public split's seed
STREAM_DOMAIN = b"neuroscifi/learning/stream/v1"
PUBLIC_SPLITS = ("development", "selection")
SEALED_SPLITS = ("confirmation", "replication")
SPLITS = PUBLIC_SPLITS + SEALED_SPLITS
KINDS = ("public", "sealed")
_KEY = object()                                 # only the constructors below hold it


class DomainError(ValueError):
    """A draw that would cross the line between public and sealed worlds, or an unknown split."""


def public_seed(split: str) -> bytes:
    """The 32-byte seed of a public split: SHA-256 of LABEL.format(split)."""
    if split not in PUBLIC_SPLITS:
        raise DomainError(f"{split!r} is not a public split ({', '.join(PUBLIC_SPLITS)}); a sealed split's seed is "
                          "handed in by its seal")
    return hashlib.sha256(LABEL.format(split).encode("utf-8")).digest()


def foreign_seeds() -> set:
    """Every seed a sealed domain may not take: the public seeds of this programme and the MCS generator's split and
    audit seeds."""
    out = {hashlib.sha256(LABEL.format(s).encode("utf-8")).digest() for s in SPLITS}
    out |= {mcs_streams.split_seed(s) for s in mcs_streams.PUBLIC_SPLITS}
    out |= {mcs_streams.audit_seed(k) for k in (*mcs_streams.AUDIT_SETS, *mcs_streams.AUDIT_RECOUNT)}
    return out


def generator(seed: bytes, name: str) -> np.random.Generator:
    """The named sub-stream of a 32-byte seed (module docstring)."""
    if not isinstance(seed, bytes) or len(seed) != 32:
        raise DomainError("a stream's seed is 32 bytes")
    if not isinstance(name, str) or not name:
        raise DomainError("a stream has a non-empty name")
    return seal.generator(hashlib.sha256(STREAM_DOMAIN + b"/" + seed + b"/" + name.encode("utf-8")).digest())


def derive(seed: bytes, name: str) -> bytes:
    """32 bytes derived from a seed and a name (a life's key, an owner's key)."""
    return hashlib.sha256(STREAM_DOMAIN + b"/key/" + seed + b"/" + name.encode("utf-8")).digest()


class Domain:
    """Where a life comes from: a kind, a split, a tag prefixing every stream name, and a seed never handed out.
    Made only by Domain.public(split) and Domain.sealed(split, seed)."""

    __slots__ = ("kind", "split", "tag", "_seed")

    def __init__(self, *args, key=None):
        if key is not _KEY:
            raise DomainError("a Domain is made by Domain.public(split) or Domain.sealed(split, seed) only")
        kind, split, seed = args
        if kind not in KINDS:
            raise DomainError("a domain has a kind of KINDS")
        if kind == "public":            # every check lives here, so no way round the constructors builds a domain
            if split not in PUBLIC_SPLITS:
                raise DomainError(f"{split} is sealed: its domain is made only from the seed its seal hands in "
                                  "(Domain.sealed)" if split in SEALED_SPLITS else f"{split!r} is not a split")
            if seed != public_seed(split):
                raise DomainError("a public domain's seed is its split's fixed label's SHA-256")
        else:
            if split not in SEALED_SPLITS:
                raise DomainError(f"{split!r} is not a sealed split ({', '.join(SEALED_SPLITS)})")
            if seed is None:
                raise DomainError(f"the {split} split is sealed: it is drawn only from the seed its seal hands in, "
                                  "and none was given")
            if not isinstance(seed, bytes) or len(seed) != 32:
                raise DomainError("a sealed seed is 32 bytes")
            if seed in foreign_seeds():
                raise DomainError("a sealed seed may not be a public seed of this programme or of the MCS generator")
        self.kind, self.split, self.tag, self._seed = kind, split, f"learning:{kind}:{split}", seed

    def __repr__(self) -> str:
        return f"Domain({self.tag})"

    @classmethod
    def public(cls, split: str) -> "Domain":
        if split in SEALED_SPLITS:
            raise DomainError(f"{split} is sealed: its domain is made only from the seed its seal hands in "
                              "(Domain.sealed)")
        return cls("public", split, public_seed(split), key=_KEY)

    @classmethod
    def sealed(cls, split: str, seed: bytes | None) -> "Domain":
        """A sealed split's domain from the seed the seal hands in; refused without one (module docstring). The
        checks are Domain.__init__'s."""
        return cls("sealed", split, seed, key=_KEY)

    def stream(self, name: str) -> np.random.Generator:
        return generator(self._seed, f"{self.tag}/{name}")

    def key(self, name: str) -> bytes:
        return derive(self._seed, f"{self.tag}/{name}")


def require_kind(domain: Domain, kind: str) -> Domain:
    """The domain, if it is a Domain of this kind; DomainError otherwise."""
    if not isinstance(domain, Domain):
        raise DomainError("a life is drawn in a Domain made by Domain.public or Domain.sealed")
    if domain.kind != kind:
        raise DomainError(f"a {kind} path was given a {domain.kind} domain ({domain.tag}): public and sealed worlds "
                          "never cross")
    return domain


__all__ = ["Domain", "DomainError", "KINDS", "LABEL", "PUBLIC_SPLITS", "SEALED_SPLITS", "SPLITS", "STREAM_DOMAIN",
           "derive", "foreign_seeds", "generator", "public_seed", "require_kind"]
