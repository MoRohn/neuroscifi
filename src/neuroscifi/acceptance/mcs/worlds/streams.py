"""Seed domains, named sub-streams and the stable primitive draws of the MCS world generator (EVALUATION_PLAN 4.6,
ARCHITECTURE 16.4).

Domains. Every world is drawn inside a Domain, and a Domain can be made in four ways only:

  Domain.public(split)          split in PUBLIC_SPLITS (development, selection, confirmation); its 32-byte seed is
                                SHA-256 of the fixed label SPLIT_LABEL.format(split) (nobody chooses a seed by hand)
  Domain.rehearsal(freeze_commit, preregistration_sha256, look)
                                the freeze's public rehearsal seed of ARCHITECTURE 16.5: seal.derive_seed with the
                                look's name followed by "-rehearsal" and a randomness of 64 zeros; a public domain
  Domain.audit(k)               k in AUDIT_SETS or AUDIT_RECOUNT (audit-00 to audit-199, PREREGISTRATION 8,
                                Corrections 25 and 31): a clean public set for counting the leak audit's false alarms;
                                its seed is SHA-256 of SPLIT_LABEL.format("audit-NN"), as a split's is of its label
  Domain.sealed(open_digest, repo=...)
                                the ONLY way to a sealed domain: the seed is seal.seed_of(open_digest), i.e. the seed
                                that `seal complete` wrote into the ledger's completing line, recomputed from the open
                                and completing lines (Refused when either is missing or altered). No function of this
                                package takes raw seed bytes for a sealed draw.

The guard (both directions). A Domain records its kind ("public" or "sealed") and a tag that prefixes every stream
name: "public:<split>", "public:rehearsal:<look>" or "sealed:<look>". So the same seed bytes give different worlds
in a public and in a sealed domain, the tags of the four kinds never coincide ("public:<split>",
"public:audit-NN", "public:rehearsal:<look>", "sealed:<look>"), a sealed domain refuses a seed equal to any public
split's or audit set's seed or to its look's rehearsal seed, the public constructors accept a split NAME only (never bytes), and the set functions check the
kind (require_kind): a development or held-out path cannot produce a sealed instance and a sealed path cannot
produce a public one. Domain() itself raises; the constructors pass a private key.

Streams. stream(domain, name) is seal.stream(domain seed, tag + "/" + name): numpy's PCG64 through SeedSequence of
the SHA-256 of the seed and the name (seal.py). A name encodes family, instance, part, entity and cycle, so adding a
draw in one place never shifts another.

Platform stability. Only Generator.random() (PCG64's 53-bit doubles) is ever called on a stream; every other
distribution is computed here from those doubles (uniform, log-uniform, integers by floor, Poisson by inversion, a
truncated normal by NormalDist.inv_cdf, tokens by floor), and every float that passed through a library function
(log, exp, the normal quantile: the platform's libm may differ in the last bit) is quantised to 12 significant digits
(quantise) before it is stored or used again; timestamps use IEEE arithmetic only and are exact everywhere.
Results are pinned by a test vector (tests/acceptance/test_mcs_worlds.py) under the numpy version in
pyproject.toml; a numpy that draws differently is detected by that vector and by the digest a look records.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np

from .. import seal

PUBLIC_SPLITS = ("development", "selection", "confirmation")
SPLIT_LABEL = "neuroscifi/mcs/worlds/{}"       # the fixed label whose SHA-256 is a public split's seed
REHEARSAL_SUFFIX = "-rehearsal"                # ARCHITECTURE 16.5
REHEARSAL_RANDOMNESS = "0" * 64
AUDIT_LABEL = "audit-{:02d}"                   # PREREGISTRATION 8, Corrections 25 and 31: the labels are fixed
AUDIT_SETS = range(0, 100)                     # the count: audit-00 to audit-99
AUDIT_RECOUNT = range(100, 200)                # the one recount: audit-100 to audit-199
KINDS = ("public", "sealed")
_KEY = object()                                # only the constructors below hold it
_ALPHABET = "abcdefghijklmnopqrstuvwxyz"
_HEX = "0123456789abcdef"
_NORMAL = NormalDist()


class DomainError(ValueError):
    """A draw that would cross the line between public and sealed worlds, or an unknown split."""


def audit_seed(k: int) -> bytes:
    """The 32-byte seed of leak-audit set k: SHA-256 of SPLIT_LABEL.format(AUDIT_LABEL.format(k))."""
    if isinstance(k, bool) or not isinstance(k, int) or not (k in AUDIT_SETS or k in AUDIT_RECOUNT):
        raise DomainError(f"an audit set is one of the fixed labels {AUDIT_LABEL.format(0)} to "
                          f"{AUDIT_LABEL.format(AUDIT_RECOUNT[-1])}")
    return hashlib.sha256(SPLIT_LABEL.format(AUDIT_LABEL.format(k)).encode("utf-8")).digest()


def split_seed(split: str) -> bytes:
    """The 32-byte seed of a public split: SHA-256 of SPLIT_LABEL.format(split)."""
    if split not in PUBLIC_SPLITS:
        raise DomainError(f"{split!r} is not a public split ({', '.join(PUBLIC_SPLITS)})")
    return hashlib.sha256(SPLIT_LABEL.format(split).encode("utf-8")).digest()


class Domain:
    """Where a world comes from: a kind ("public" or "sealed"), a tag prefixing every stream name, and a seed that is
    never handed out. Made only by Domain.public, Domain.rehearsal and Domain.sealed."""

    __slots__ = ("kind", "tag", "_seed")

    def __init__(self, *args, key=None, **kwargs):
        if key is not _KEY:
            raise DomainError("a Domain is made by Domain.public(split), Domain.rehearsal(...) or Domain.sealed("
                              "open_digest) only")
        kind, tag, seed = args
        if kind not in KINDS or not isinstance(seed, bytes) or len(seed) != 32:
            raise DomainError("a domain has a kind of KINDS and a 32-byte seed")
        self.kind, self.tag, self._seed = kind, tag, seed

    def __repr__(self) -> str:
        return f"Domain({self.kind}, {self.tag})"

    @classmethod
    def public(cls, split: str) -> "Domain":
        return cls("public", f"public:{split}", split_seed(split), key=_KEY)

    @classmethod
    def rehearsal(cls, freeze_commit: str, preregistration_sha256: str, look: str) -> "Domain":
        seed = seal.derive_seed(freeze_commit, preregistration_sha256, look + REHEARSAL_SUFFIX, REHEARSAL_RANDOMNESS)
        return cls("public", f"public:rehearsal:{look}", seed, key=_KEY)

    @classmethod
    def audit(cls, k: int) -> "Domain":
        """Leak-audit set k's public domain (module docstring)."""
        return cls("public", f"public:{AUDIT_LABEL.format(k)}", audit_seed(k), key=_KEY)

    @classmethod
    def sealed(cls, open_digest: str, *, repo=None) -> "Domain":
        """The sealed domain of a completed look, from the ledger only (seal.seed_of)."""
        repo = Path(seal.REPO if repo is None else repo)
        seed = seal.seed_of(open_digest, repo=repo)
        opens = [row for row in seal.read_ledger(repo / seal.LEDGER_NAME)
                 if row.get("event") == "open" and row.get("digest") == open_digest]
        row = opens[-1]
        if seed in {split_seed(s) for s in PUBLIC_SPLITS} | {audit_seed(k) for k in (*AUDIT_SETS, *AUDIT_RECOUNT)}:
            raise DomainError("a sealed seed may not be a public split's or an audit set's seed")
        rehearsal = seal.derive_seed(row["freeze_commit"], row["preregistration_sha256"],
                                     row["look"] + REHEARSAL_SUFFIX, REHEARSAL_RANDOMNESS)
        if seed == rehearsal:
            raise DomainError("a sealed seed may not be its look's public rehearsal seed")
        return cls("sealed", f"sealed:{row['look']}", seed, key=_KEY)

    def stream(self, name: str) -> np.random.Generator:
        """The named sub-stream of this domain (see the module docstring)."""
        return seal.stream(self._seed, f"{self.tag}/{name}")

    def key(self, name: str) -> bytes:
        """32 bytes derived from the seed and a name (the owner's key, kept in the ground truth)."""
        return hashlib.sha256(seal.STREAM_DOMAIN + b"/key/" + self._seed + f"{self.tag}/{name}".encode()).digest()


def require_kind(domain: Domain, kind: str) -> Domain:
    """The domain, if it is a Domain of this kind; DomainError otherwise (the guard of a public or a sealed path)."""
    if not isinstance(domain, Domain):
        raise DomainError("a draw needs a Domain made by Domain.public, Domain.rehearsal or Domain.sealed")
    if domain.kind != kind:
        raise DomainError(f"a {kind} path was given a {domain.kind} domain ({domain.tag}): public and sealed worlds "
                          "never cross")
    return domain


# ---- stable primitive draws (only Generator.random() is called) ------------------------------------------------------

def quantise(x: float) -> float:
    """x rounded to 12 significant digits: what a world stores, so a last-bit difference of a platform's libm
    cannot reach a digest."""
    return float(f"{float(x):.12g}")


def uniform(rng: np.random.Generator, lo: float, hi: float) -> float:
    return quantise(lo + (hi - lo) * rng.random())


def log_uniform(rng: np.random.Generator, lo: float, hi: float) -> float:
    return quantise(math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * rng.random()))


def integer(rng: np.random.Generator, lo: int, hi: int) -> int:
    """A whole number uniform in [lo, hi] (both included)."""
    return lo + min(hi - lo, int(rng.random() * (hi - lo + 1)))


def chance(rng: np.random.Generator, p: float) -> bool:
    return rng.random() < p


def poisson(rng: np.random.Generator, mean: float) -> int:
    """A Poisson count by inversion of one uniform (mean at most a few hundred)."""
    u, k, p = rng.random(), 0, math.exp(-mean)
    total = p
    while u > total and p > 0.0:
        k += 1
        p *= mean / k
        total += p
    return k


def truncated_normal(rng: np.random.Generator, mean: float, sd: float, lo: float, hi: float) -> float:
    """A normal(mean, sd) draw kept inside [lo, hi] by inverting the truncated distribution (one uniform)."""
    if sd <= 0:
        return min(hi, max(lo, mean))
    a, b = _NORMAL.cdf((lo - mean) / sd), _NORMAL.cdf((hi - mean) / sd)
    u = rng.random()
    if b - a < 1e-12:                               # the mean lies far outside: the nearer bound
        return lo if mean < lo else hi
    p = min(1 - 1e-16, max(1e-16, a + (b - a) * u))
    return min(hi, max(lo, mean + sd * _NORMAL.inv_cdf(p)))


def token(rng: np.random.Generator, length: int, alphabet: str = _ALPHABET) -> str:
    return "".join(alphabet[int(rng.random() * len(alphabet))] for _ in range(length))


def hex_token(rng: np.random.Generator, length: int) -> str:
    return token(rng, length, _HEX)


def permutation(rng: np.random.Generator, n: int) -> list[int]:
    """A uniform permutation of range(n) (Fisher-Yates on random())."""
    out = list(range(n))
    for i in range(n - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


def logit(p: float) -> float:
    return math.log(p / (1 - p))


def expit(x: float) -> float:
    return 1 / (1 + math.exp(-x))


__all__ = ["Domain", "DomainError", "KINDS", "PUBLIC_SPLITS", "REHEARSAL_RANDOMNESS", "REHEARSAL_SUFFIX",
           "SPLIT_LABEL", "chance", "expit", "hex_token", "integer", "log_uniform", "logit",
           "permutation", "poisson", "quantise", "require_kind", "split_seed", "token",
           "truncated_normal", "uniform"]
