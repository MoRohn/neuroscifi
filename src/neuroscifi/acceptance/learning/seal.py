"""RECURSIVE-1's seal (Part 1, 1.10; spec 15.13, 17.2; ADR-124 item 9): the confirmation and replication sets are
drawn at look time from a public drand round that is named in the ledger before it exists, bound to the freeze commit,
one look per set. Measurement only. The pattern is acceptance/mcs/seal.py, whose round arithmetic, canonical lines and
strict JSON reader are used unchanged; this module has its own ledger and its own seed domain, so no MCS look, seal or
ledger is read or written by it.

  open      refuses a split that is not sealed, a split already opened (one look per set), a tree with changes or a
            HEAD that is not the freeze commit, a Part 1 still marked DRAFT, and a thresholds file that is not frozen
            (metrics.require_frozen). Then it names the first round published at least MARGIN seconds from now (it
            does not exist yet) and writes the open line, with the freeze commit and the SHA-256 of the registration and
            of the thresholds file, BEFORE anything is drawn.
  complete  refuses a split with no open line, a second completion, a time before the round's, a registration or
            thresholds file that differs from the open line's, a tree with changes or a HEAD that is not the open
            line's freeze commit (freeze_state again; the ledger itself apart), and an answer for another round. The round is fetched
            by `fetch` (a function of the round: mcs.seal.agreed_round by default, which asks two relays; the tests
            replace it, so no test touches the network). It writes the complete line, then returns the seed:
            SHA-256 over DOMAIN and the length-prefixed freeze commit, registration digest, split and randomness.
  draw      the sealed split's lives from that seed (splits.Domain.sealed refuses a public or MCS seed).

The label of a look is "locally sealed" when no remote-tracking branch of this clone holds the freeze commit (nobody
outside this machine can check the order of events) and "pushed" otherwise; it is read from local refs only. Each line
carries the SHA-256 of the canonical line before it, so a line taken out or changed is seen by `rows`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import time

from ..mcs import seal as mcs_seal
from . import metrics, splits, worlds

REPO = Path(__file__).resolve().parents[4]
LEDGER_NAME = "docs/quality/evidence/learning_seal.jsonl"
PREREGISTRATION_NAME = "docs/learning/PREREGISTRATION.md"
THRESHOLDS_NAME = "docs/quality/evidence/learning_thresholds.json"
DRAFT = "DRAFT, not frozen"
MARGIN = mcs_seal.MARGIN
DOMAIN = b"neuroscifi/learning/seal/v1"
LABELS = ("locally sealed", "pushed")


class Refused(ValueError):
    """A look the seal does not allow (the message says why)."""


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if out.returncode:
        raise Refused(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows(ledger: Path) -> list[dict]:
    """The ledger's lines, each checked against the digest of the line before it."""
    ledger = Path(ledger)
    if not ledger.exists():
        return []
    out, before = [], None
    for n, text in enumerate(ledger.read_text().splitlines(), 1):
        row = mcs_seal.strict_json(text)
        if row.get("previous") != before:
            raise Refused(f"line {n} of the seal ledger does not follow the line before it: the ledger was changed")
        out.append(row)
        before = _sha(mcs_seal.canonical(row))
    return out


def _append(ledger: Path, entry: dict) -> dict:
    before = rows(ledger)
    entry = dict(entry, previous=_sha(mcs_seal.canonical(before[-1])) if before else None)
    ledger = Path(ledger)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("ab") as f:
        f.write(mcs_seal.canonical(entry) + b"\n")
        f.flush()
    return entry


def label(repo: Path, commit: str) -> str:
    """"pushed" when a remote-tracking branch of this clone holds the commit, "locally sealed" otherwise."""
    held = _git(Path(repo), "branch", "-r", "--contains", commit)
    return LABELS[1] if held else LABELS[0]


def freeze_state(repo: Path = REPO, ledger: Path | None = None) -> dict:
    """The freeze a look is bound to: HEAD of a clean tree whose Part 1 is not DRAFT and whose thresholds are frozen
    (Refused otherwise). The seal's own ledger, when it lies in the tree, is the one change allowed: its open line is
    committed with its complete line, after the look."""
    repo = Path(repo)
    spec = ["--", "."]
    if ledger is not None and Path(ledger).resolve().is_relative_to(repo.resolve()):
        spec.append(f":(exclude){Path(ledger).resolve().relative_to(repo.resolve())}")
    if _git(repo, "status", "--porcelain", *spec):
        raise Refused("the tree has changes that are not committed: a look is bound to a commit, so commit first")
    commit = _git(repo, "rev-parse", "HEAD")
    registration = (repo / PREREGISTRATION_NAME).read_bytes()
    if DRAFT.encode() in registration:
        raise Refused("Part 1 is still marked DRAFT: nothing sealed is drawn before the freeze")
    raw = (repo / THRESHOLDS_NAME).read_bytes()
    try:
        metrics.require_frozen(mcs_seal.strict_json(raw))
    except ValueError as exc:
        raise Refused(f"the thresholds file is not frozen: {exc}") from exc
    return {"freeze_commit": commit, "registration_sha256": _sha(registration), "thresholds_sha256": _sha(raw),
            "label": label(repo, commit)}


def open_look(*, split: str, note: str, repo: Path = REPO, ledger: Path | None = None, clock=time.time) -> dict:
    """The open line of a sealed split's one look (module docstring), written before any draw."""
    if split not in splits.SEALED_SPLITS:
        raise Refused(f"{split!r} is not a sealed split ({', '.join(splits.SEALED_SPLITS)})")
    if not isinstance(note, str) or not note.strip():
        raise Refused("a look carries a note saying who runs it and why")
    ledger = Path(ledger) if ledger is not None else Path(repo) / LEDGER_NAME
    if any(r["split"] == split for r in rows(ledger)):
        raise Refused(f"the {split} set has been opened already: one look per set")
    state = freeze_state(repo, ledger)
    now = float(clock())
    r = mcs_seal.earliest_round(now, MARGIN)
    return _append(ledger, {"kind": "open", "split": split, "note": note.strip(), **state, "round": r,
                            "round_time": mcs_seal.round_time(r), "opened_at": now, "chain": mcs_seal.CHAIN_HASH})


def seed_of(freeze_commit: str, registration_sha256: str, split: str, randomness: str) -> bytes:
    """SHA-256 over DOMAIN and each field length-prefixed (8 bytes, big-endian), so no two field lists collide."""
    h = hashlib.sha256(DOMAIN)
    for field in (freeze_commit, registration_sha256, split, randomness):
        data = field.encode("ascii")
        h.update(len(data).to_bytes(8, "big") + data)
    return h.digest()


def complete_look(*, split: str, repo: Path = REPO, ledger: Path | None = None, fetch=None, clock=time.time) -> bytes:
    """The seed of a sealed split's look, after the complete line is written (module docstring)."""
    ledger = Path(ledger) if ledger is not None else Path(repo) / LEDGER_NAME
    mine = [r for r in rows(ledger) if r["split"] == split]
    opened = [r for r in mine if r["kind"] == "open"]
    if not opened:
        raise Refused(f"the {split} set has no open line: open the look first")
    if any(r["kind"] == "complete" for r in mine):
        raise Refused(f"the {split} set has been looked at already: a second look is refused")
    line = opened[0]
    if float(clock()) < line["round_time"]:
        raise Refused(f"round {line['round']} is published at unix time {line['round_time']}; it is not yet that time")
    repo = Path(repo)
    if _sha((repo / PREREGISTRATION_NAME).read_bytes()) != line["registration_sha256"] or \
            _sha((repo / THRESHOLDS_NAME).read_bytes()) != line["thresholds_sha256"]:
        raise Refused("the registration or the thresholds file differs from the one the open line was bound to")
    state = freeze_state(repo, ledger)
    if state["freeze_commit"] != line["freeze_commit"]:
        raise Refused(f"HEAD is {state['freeze_commit']}, not the freeze commit {line['freeze_commit']} the open line "
                      "was bound to: nothing may be committed between the open and the complete")
    fetch = fetch or mcs_seal.agreed_round
    answer = fetch(line["round"])
    if not isinstance(answer, dict) or answer.get("round") != line["round"] or not isinstance(
            answer.get("randomness"), str):
        raise Refused(f"the beacon's answer is not round {line['round']}")
    seed = seed_of(line["freeze_commit"], line["registration_sha256"], split, answer["randomness"])
    _append(ledger, {"kind": "complete", "split": split, "open": _sha(mcs_seal.canonical(line)),
                     "round": line["round"], "randomness": answer["randomness"], "seed_sha256": _sha(seed),
                     "label": line["label"]})
    return seed


def draw(split: str, seed: bytes, n: int) -> list[dict]:
    """The first n lives of a sealed split from its look's seed."""
    domain = splits.Domain.sealed(split, seed)
    return [worlds.life(domain, i) for i in range(n)]


__all__ = ["DOMAIN", "DRAFT", "LABELS", "LEDGER_NAME", "MARGIN", "Refused", "complete_look", "draw", "freeze_state",
           "label", "open_look", "rows", "seed_of"]
