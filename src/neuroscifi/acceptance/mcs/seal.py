"""Sealed sets by construction (Rulings v3, "SEALED SETS"): no secret file. A sealed set does not exist until its
look. The committed generator draws it at look time from a seed derived from the freeze commit, the
preregistration's SHA-256, the look's name and the randomness of a public drand beacon round that the ledger line
named, and that was PUBLIC (pushed, witnessed by the hosting service), before that round was published. Afterwards
every agent and person may read everything, and anyone can regenerate the set from the two ledger lines.

Threat model: an agent with full read and write access to the checkout, able to run any local command, who wants a
favourable draw. Every step below is a refusal, not a label; `verify`, run afterwards by a separate session or the
owner from a fresh clone, re-checks every completed look against sources the agent does not control (the two
relays and the hosting service's record), so a line written by an altered copy of this tool is found there.

The steps (the ledger is always LEDGER_NAME and the preregistration PREREGISTRATION_NAME inside the repository):

  open      `python -m neuroscifi.acceptance.mcs.seal open --look NAME --mechanism NAME --note TEXT` refuses:
            a look name that is not in the preregistered list (look_names: the fenced block under the heading
            LOOK_NAMES_HEADING in the preregistration; no list, no look); a name already in the ledger; a look
            opened while another is still open (neither completed nor abandoned); a dirty tree (the ledger
            excepted) or a HEAD that differs from the freeze commit outside the ledger; a remote that is not on
            GitHub (no witness could be had); a freeze commit not reachable from the remote branch's head as
            `git ls-remote` reports it from the remote itself (a local or remote-tracking ref proves nothing); a
            preregistration whose bytes are not the freeze commit's; a generator package (GENERATOR_NAME) with no
            file at the freeze commit; a blank note. The margin is MARGIN = 3,600 s, a constant with no argument
            and no override. The line commits to the first round published at or after (its time + MARGIN) and
            records numpy's version and the SHA-256 of every file of the generator package at the freeze commit.
            Then: commit the line alone and push it by `push_by` (PUSH_LEAD seconds before the round).
  complete  `... complete --line DIGEST` refuses: a line that is missing, altered, abandoned, already completed or
            not the last open one, or whose margin or round is not the rule's; another numpy version than the
            line's; a working tree that is not exactly the freeze commit (the ledger excepted); a generator file
            on disk that is not the line's; a local time before the round's time; no push witness (push_witness:
            GitHub's own record that a push brought a commit containing that exact line to the branch no later
            than PUSH_LEAD seconds before the round's time, the line commit still on the remote branch); and a
            round that the two pinned relays (RELAYS, run by different organisations) do not both return with the
            same round, randomness, signature and previous signature, or whose randomness is not the SHA-256 of
            its signature. Then it appends the completing line: round, randomness, signature, previous signature,
            both relays, the witness, the seed, numpy's version.
  abandon   `... abandon --line DIGEST --note TEXT` closes an open line that will not be completed. The line still
            counts as a look (stats.next_look_alpha counts every open line). Nothing is ever rewritten.
  verify    `... verify` checks every look in the ledger: for each completed one it re-fetches the round from both
            relays, re-asks the hosting service for the witness, recomputes the seed and re-checks the preregistered
            name, the round arithmetic, the preregistration and the generator at the freeze; it prints "holds" or
            exactly what does not.
  draw      derive_seed / seed_of give the 32-byte seed; generator(seed) is the look's numpy Generator and
            stream(seed, name) a named sub-stream, so adding a draw in one family never shifts another.

The ledger is JSON lines, append-only; each line carries "digest", the SHA-256 of its other fields in canonical
JSON (sorted keys, no spaces, ASCII).

Seed (derive_seed): SHA-256 over five length-prefixed fields, each as an 8-byte big-endian length followed by the
bytes: DOMAIN (b"neuroscifi/mcs/seal/v1"), the freeze commit (lowercase hex, ASCII), the preregistration's SHA-256
(lowercase hex, ASCII), the look's name (UTF-8), the round's randomness (lowercase hex, ASCII). A sub-stream's seed
is SHA-256 over the same encoding of (STREAM_DOMAIN, the look's 32-byte seed, the stream's name in UTF-8). A seed
becomes numpy's PCG64 through SeedSequence(int.from_bytes(seed, "big")); both lines record numpy's version, because
numpy may change how a distribution is drawn from the same bits, and complete refuses another version.

The BLS signature is NOT verified here: the install has no pairing library (standard library and numpy only), and
a hand-written pairing check would be new, unreviewed cryptography. Two relays of different organisations must
agree instead, and the completing line records the round, the signature and the previous signature (this chain is
chained: the signed message is SHA-256(previous signature || round)) and both hosts, so anyone can verify the
signature against the chain's public key with any drand client. What this does not protect against: overfitting to
the committed generator family and its meta-ranges (every agent can read and draw from the generator); the drand
network itself (a threshold of its operators); and the hosting service's word (its activity record is the witness).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

import numpy as np

GENESIS = 1595431050          # drand default chain ("League of Entropy" mainnet, pedersen-bls-chained)
PERIOD = 30                   # seconds between rounds
CHAIN_HASH = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"
RELAYS = ("api.drand.sh", "drand.cloudflare.com")   # the drand project's relay and Cloudflare's (docs.drand.love)
HOST = RELAYS[0]
MARGIN = 3600                 # seconds between the open line and the round it commits to (PREREGISTRATION 7, 11)
PUSH_LEAD = 60                # the open line must be witnessed on the remote this long before its round's time
WAIT = 600                    # complete: keep asking for this long after the round's time
RETRY = 5                     # seconds between two attempts
DOMAIN = b"neuroscifi/mcs/seal/v1"
STREAM_DOMAIN = b"neuroscifi/mcs/stream/v1"
REPO = Path(__file__).resolve().parents[4]
LEDGER_NAME = "docs/quality/evidence/mcs_final_uses.jsonl"
LEDGER = REPO / LEDGER_NAME
PREREGISTRATION_NAME = "docs/mcs/PREREGISTRATION.md"
GENERATOR_NAME = "src/neuroscifi/acceptance/mcs/worlds"
LOOK_NAMES_HEADING = "### Look names"
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX40_64 = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_HEX = re.compile(r"(?:[0-9a-f]{2})+")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_GITHUB = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                     r"([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?")


class Refused(ValueError):
    """A step the tool will not take (a dirty tree, an unpushed freeze, an altered line, no witness, ...)."""


# ---- drand rounds ----------------------------------------------------------------------------------------------------

def _seconds(t, name: str = "t") -> float:
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
        raise ValueError(f"{name} must be a finite number of seconds")
    return float(t)


def round_at(t: float) -> int:
    """The latest round published at unix time t (0 before genesis): floor((t - GENESIS) / PERIOD) + 1."""
    t = _seconds(t)
    return 0 if t < GENESIS else int((t - GENESIS) // PERIOD) + 1


def round_time(r: int) -> int:
    """The unix time at which round r is published: GENESIS + (r - 1) * PERIOD."""
    if isinstance(r, bool) or not isinstance(r, int) or r < 1:
        raise ValueError("a round is a whole number from 1")
    return GENESIS + (r - 1) * PERIOD


def earliest_round(t: float, margin: float = MARGIN) -> int:
    """The first round published at or after unix time t + margin (margin > 0): ceil((t + margin - GENESIS) /
    PERIOD) + 1. It does not exist yet at t. A look always uses margin = MARGIN."""
    t, margin = _seconds(t), _seconds(margin, "margin")
    if margin <= 0:
        raise ValueError("the margin must be positive: the round must not exist when the line is written")
    return max(1, math.ceil((t + margin - GENESIS) / PERIOD) + 1)


def round_url(r: int, host: str = HOST, chain: str = CHAIN_HASH) -> str:
    round_time(r)
    if host not in RELAYS:
        raise ValueError(f"{host!r} is not one of the pinned relays ({', '.join(RELAYS)})")
    if not isinstance(chain, str) or not _HEX64.fullmatch(chain):
        raise ValueError("the chain hash is 64 lowercase hex characters")
    return f"https://{host}/{chain}/public/{r}"


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(text) -> float:
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        raise Refused(f"the time {text!r} is not a UTC time of the form 2026-11-30T12:00:00Z") from None


# ---- the network: small functions (tests replace them; tests/conftest.py makes reaching them fail) --------------------

def _fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "neuroscifi-mcs-seal"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(1 << 16)


def _ls_remote(url: str, branch: str) -> str | None:
    """The commit the remote's branch points at, asked of the remote itself (`git ls-remote`), or None when the
    branch is not there. Run outside the checkout with no global or system git configuration, so no local
    `insteadOf` rewrite can send the question elsewhere."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    ref = f"refs/heads/{branch}"
    out = _git(Path(tempfile.gettempdir()), "ls-remote", "--refs", "--", url, ref, env=env)
    if out.returncode != 0:
        raise Refused(f"the remote {url} could not be asked for {branch} ({out.stderr.decode(errors='replace')[:200]})")
    for line in out.stdout.decode().splitlines():
        sha, _, name = line.partition("\t")
        if name == ref and _HEX40.fullmatch(sha):
            return sha
    return None


def _activity(repository: str, ref: str) -> list[dict]:
    """GitHub's record of the ref's updates: `gh api --method GET --paginate --slurp repos/OWNER/REPO/activity
    -f ref=REF -f per_page=100` (read only). Each item has id, activity_type (push, force_push, branch_creation,
    branch_deletion, pr_merge, merge_queue_merge), ref, before, after and timestamp (the service's clock)."""
    try:
        out = subprocess.run(["gh", "api", "--method", "GET", "--paginate", "--slurp", f"repos/{repository}/activity",
                              "-f", f"ref={ref}", "-f", "per_page=100"], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"GitHub's activity record could not be read ({type(exc).__name__}: {exc})") from None
    if out.returncode != 0:
        raise Refused(f"GitHub's activity record could not be read ({out.stderr.decode(errors='replace')[:200]})")
    try:
        pages = json.loads(out.stdout)
    except ValueError:
        raise Refused("GitHub's activity record was not JSON") from None
    if not isinstance(pages, list):
        raise Refused("GitHub's activity record was not a list")
    return [item for page in pages for item in (page if isinstance(page, list) else [page])]


def fetch_round(r: int, *, host: str = HOST, chain: str = CHAIN_HASH, wait: float = WAIT, retry: float = RETRY,
                sleep=time.sleep, clock=time.time) -> dict:
    """{"round", "randomness", "signature", "previous_signature"} of round r from one relay. Refused before the
    round's time (it cannot exist yet). After it, asks until an answer comes or `wait` seconds after that time have
    passed (then Refused: run again later). An answer for another round, a malformed one, or one whose randomness is
    not SHA-256(signature) is refused at once (it is wrong, not late)."""
    url = round_url(r, host, chain)
    due = round_time(r)
    if clock() < due:
        raise Refused(f"round {r} is published at {_iso(due)} UTC and this computer's clock says {_iso(clock())}: "
                      "nothing is fetched before the round's time")
    last = "no attempt"
    while True:
        try:
            body = json.loads(_fetch(url, timeout=10))
        except (OSError, ValueError, http.client.HTTPException) as exc:   # not yet published (425), unreachable,
            # cut short or not JSON: ask again
            last = f"{type(exc).__name__}: {exc}"
        else:
            if not isinstance(body, dict) or body.get("round") != r:
                got = body.get("round") if isinstance(body, dict) else body
                raise Refused(f"{host} answered round {got!r} when asked for round {r}")
            fields = {k: body.get(k) for k in ("randomness", "signature", "previous_signature")}
            if not (isinstance(fields["randomness"], str) and _HEX64.fullmatch(fields["randomness"])
                    and all(isinstance(fields[k], str) and _HEX.fullmatch(fields[k])
                            for k in ("signature", "previous_signature"))):
                raise Refused(f"{host}'s answer for round {r} has no well-formed randomness, signature and previous "
                              "signature")
            if hashlib.sha256(bytes.fromhex(fields["signature"])).hexdigest() != fields["randomness"]:
                raise Refused(f"round {r}'s randomness from {host} is not the SHA-256 of its signature: the answer is "
                              "not drand's")
            return {"round": r, **fields}
        if clock() >= due + wait:
            raise Refused(f"round {r} could not be fetched from {host} by {_iso(due + wait)} UTC ({last}); nothing "
                          "was written: run again later")
        sleep(retry)


def agreed_round(r: int, **kw) -> dict:
    """Round r from every pinned relay; Refused unless all return the same round, randomness, signature and previous
    signature. Returns that answer with "relays": the hosts asked."""
    answers = [fetch_round(r, host=host, **kw) for host in RELAYS]
    if any(a != answers[0] for a in answers[1:]):
        raise Refused(f"the relays {', '.join(RELAYS)} do not give the same round {r}: one of them is not drand's "
                      "answer, so nothing is drawn")
    return {**answers[0], "relays": list(RELAYS)}


# ---- the ledger ------------------------------------------------------------------------------------------------------

def canonical(entry: dict) -> bytes:
    """The bytes a line's digest is computed over: JSON, sorted keys, no spaces, ASCII."""
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def line_digest(entry: dict) -> str:
    """SHA-256 (hex) of the canonical JSON of the line without its "digest" field."""
    return hashlib.sha256(canonical({k: v for k, v in entry.items() if k != "digest"})).hexdigest()


def _rows(text: str, where) -> list[dict]:
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            raise Refused(f"line {number} of {where} is not a JSON object: the ledger was edited by hand")
        rows.append(row)
    return rows


def read_ledger(path) -> list[dict]:
    """Every line of the ledger as a dict ([] when the file does not exist). A line that is not a JSON object is
    refused: the ledger is written only by this tool."""
    path = Path(path)
    return _rows(path.read_text(encoding="utf-8"), path) if path.exists() else []


def _append(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
        fh.flush()


def _words(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Refused(f"{what} is required and may not be blank")
    if any(ch in value for ch in "\r\n\x00"):
        raise Refused(f"{what} must be one line")
    return value.strip()


def _closed(rows: list[dict]) -> tuple[set, set]:
    """(digests of completed open lines, digests of abandoned open lines)."""
    return ({row.get("opens") for row in rows if row.get("event") == "complete"},
            {row.get("opens") for row in rows if row.get("event") == "abandon"})


def look_names(text) -> tuple[str, ...]:
    """The preregistered look names: the fenced block (``` ... ```) that follows the one line LOOK_NAMES_HEADING of
    the preregistration, one name per line (letters, digits, '.', '_', '-'), at least one, no repeats. Refused when
    the heading is missing or repeated or the block is malformed: no list, no look."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    lines = text.splitlines()
    at = [i for i, line in enumerate(lines) if line.rstrip() == LOOK_NAMES_HEADING]
    if len(at) != 1:
        raise Refused(f"the preregistration has {'no' if not at else 'more than one'} heading {LOOK_NAMES_HEADING!r} "
                      "with the list of look names: a look can only be opened under a preregistered name")
    rest = [line.strip() for line in lines[at[0] + 1:]]
    while rest and not rest[0]:
        rest.pop(0)
    if not rest or not rest[0].startswith("```"):
        raise Refused(f"under {LOOK_NAMES_HEADING!r} the preregistration must give the names in a fenced block (```)")
    if "```" not in rest[1:]:
        raise Refused(f"the fenced block of look names under {LOOK_NAMES_HEADING!r} is not closed")
    names = rest[1:rest.index("```", 1)]
    if not names or len(set(names)) != len(names) or not all(_NAME.fullmatch(n) for n in names):
        raise Refused("the preregistered look names must be at least one, each on its own line, without repeats, of "
                      "letters, digits, '.', '_' and '-'")
    return tuple(names)


# ---- git -------------------------------------------------------------------------------------------------------------

def _git(cwd: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"git could not be run ({type(exc).__name__}: {exc})") from None


def _commit(repo: Path, rev: str) -> str:
    out = _git(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if out.returncode != 0:
        raise Refused(f"{rev!r} is not a commit of {repo}")
    return out.stdout.decode().strip()


def _has(repo: Path, sha: str) -> bool:
    return _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def _ancestor(repo: Path, older: str, newer: str) -> bool:
    out = _git(repo, "merge-base", "--is-ancestor", older, newer)
    if out.returncode not in (0, 1):
        raise Refused(f"git could not tell whether {older[:12]} is in the history of {newer[:12]}")
    return out.returncode == 0


def _frozen(repo: Path, commit: str, rel: str) -> bytes | None:
    out = _git(repo, "show", f"{commit}:{rel}")
    return out.stdout if out.returncode == 0 else None


def _generator_at(repo: Path, commit: str) -> dict:
    """{path: SHA-256} of every file of the generator package at the commit."""
    out = _git(repo, "ls-tree", "-r", "-z", "--name-only", commit, "--", GENERATOR_NAME)
    if out.returncode != 0:
        raise Refused(f"git could not list {GENERATOR_NAME} at {commit[:12]}")
    files = {}
    for rel in filter(None, out.stdout.decode().split("\0")):
        data = _frozen(repo, commit, rel)
        if data is None:
            raise Refused(f"{rel} could not be read at {commit[:12]}")
        files[rel] = hashlib.sha256(data).hexdigest()
    return files


def _clean_and_frozen(repo: Path, commit: str) -> None:
    """Refused unless the working tree is exactly the freeze commit, the ledger excepted: a clean status and no
    difference between the freeze commit and HEAD outside the ledger."""
    status = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        raise Refused("git status failed, so the tree cannot be shown clean")
    dirty = [line[3:].strip('"') for line in status.stdout.decode().splitlines()
             if line.strip() and line[3:].strip('"') != LEDGER_NAME]
    if dirty:
        raise Refused(f"the tree has uncommitted changes ({', '.join(dirty[:3])}{' ...' if len(dirty) > 3 else ''}): "
                      "a look is made from the freeze commit exactly, the ledger excepted")
    diff = _git(repo, "diff", "--name-only", "-z", commit, "HEAD", "--")
    if diff.returncode != 0:
        raise Refused("git could not compare HEAD with the freeze commit")
    moved = [p for p in diff.stdout.decode().split("\0") if p and p != LEDGER_NAME]
    if moved:
        raise Refused(f"HEAD differs from the freeze commit {commit[:12]} outside the ledger ({', '.join(moved[:3])}"
                      f"{' ...' if len(moved) > 3 else ''}): nothing changes between the freeze and the look")


def github_repository(url: str) -> str:
    """"OWNER/REPO" of a GitHub remote URL (https://github.com/..., git@github.com:..., ssh://git@github.com/...).
    Refused for any other host: the push witness is GitHub's activity record, the only one this tool can read."""
    m = _GITHUB.fullmatch(url.strip()) if isinstance(url, str) else None
    if not m:
        raise Refused(f"the remote {url!r} is not on GitHub: a look needs a witness of when its open line was "
                      "pushed, and this tool can read that record only from GitHub")
    return f"{m.group(1)}/{m.group(2)}"


def freeze_check(repo, *, freeze: str = "HEAD", branch: str | None = None, remote: str = "origin") -> dict:
    """The checks before an open line (Refused on any; see the module docstring). Returns the open line's fields
    about the freeze: freeze_commit, repository, remote_url, branch, remote_head, preregistration,
    preregistration_sha256, generator, and (not recorded) look_names."""
    repo = Path(repo).resolve()
    commit = _commit(repo, freeze)
    _clean_and_frozen(repo, commit)
    url = _git(repo, "remote", "get-url", remote)
    if url.returncode != 0:
        raise Refused(f"this checkout has no remote named {remote!r}")
    remote_url = url.stdout.decode().strip()
    repository = github_repository(remote_url)
    if branch is None:
        out = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
        if out.returncode != 0:
            raise Refused("HEAD is not on a branch: name the branch the freeze was pushed to with --branch")
        branch = out.stdout.decode().strip()
    head = _ls_remote(remote_url, branch)
    if head is None:
        raise Refused(f"the remote has no branch {branch!r}: push the freeze first")
    if not _has(repo, head):
        raise Refused(f"the remote's {branch} is at {head[:12]}, which this checkout does not have: git fetch first")
    if not _ancestor(repo, commit, head):
        raise Refused(f"the freeze commit {commit[:12]} is not on the remote's {branch} (asked of the remote itself): "
                      "push it first; the freeze must be public before the round exists")
    data = (repo / PREREGISTRATION_NAME).read_bytes() if (repo / PREREGISTRATION_NAME).is_file() else None
    if data is None or _frozen(repo, commit, PREREGISTRATION_NAME) != data:
        raise Refused(f"{PREREGISTRATION_NAME} on disk is not the one committed in the freeze commit {commit[:12]}")
    generator = _generator_at(repo, commit)
    if not generator:
        raise Refused(f"the generator package {GENERATOR_NAME} has no file in the freeze commit {commit[:12]}: the "
                      "freeze holds the generator")
    return {"freeze_commit": commit, "repository": repository, "remote_url": remote_url, "branch": branch,
            "remote_head": head, "preregistration": PREREGISTRATION_NAME,
            "preregistration_sha256": hashlib.sha256(data).hexdigest(), "generator": generator,
            "look_names": look_names(data)}


# ---- open, complete, abandon -----------------------------------------------------------------------------------------

def open_look(*, look: str, mechanism: str, note: str, repo=REPO, freeze: str = "HEAD", branch: str | None = None,
              remote: str = "origin", clock=time.time) -> dict:
    """Check everything (module docstring), then append the open line to the ledger and return it."""
    look, mechanism = _words(look, "the look's name"), _words(mechanism, "the mechanism")
    note = _words(note, "a note (it is the ledger line's reason)")
    repo = Path(repo).resolve()
    ledger = repo / LEDGER_NAME
    rows = read_ledger(ledger)
    if any(row.get("look") == look for row in rows):
        raise Refused(f"the ledger already has a look named {look!r}: each look has its own name, once")
    completed, abandoned = _closed(rows)
    still = [row for row in rows if row.get("event") == "open" and row.get("digest") not in completed | abandoned]
    if still:
        raise Refused(f"look {still[-1].get('look')!r} is still open: complete it or abandon it before opening "
                      "another (both count as looks)")
    frozen = freeze_check(repo, freeze=freeze, branch=branch, remote=remote)
    names = frozen.pop("look_names")
    if look not in names:
        raise Refused(f"{look!r} is not a preregistered look name ({', '.join(names)})")
    t = math.floor(_seconds(clock(), "the clock"))
    r = earliest_round(t, MARGIN)
    entry = {"event": "open", "look": look, "mechanism": mechanism, **frozen, "numpy": np.__version__,
             "chain_hash": CHAIN_HASH, "round": r, "round_at": _iso(round_time(r)), "at": _iso(t),
             "margin_seconds": MARGIN, "push_by": _iso(round_time(r) - PUSH_LEAD), "note": note}
    entry["digest"] = line_digest(entry)
    _append(ledger, entry)
    return entry


def _rule_problems(row: dict) -> list[str]:
    """What is wrong with an open line's chain, margin and round, by the rule (no git, no network)."""
    problems = []
    if row.get("chain_hash") != CHAIN_HASH:
        problems.append("the line commits to another drand chain than the one pinned here")
    if row.get("margin_seconds") != MARGIN:
        problems.append(f"the line's margin is {row.get('margin_seconds')!r} s, not the fixed {MARGIN} s")
    try:
        want = earliest_round(_parse_iso(row.get("at")), MARGIN)
    except Refused as exc:
        problems.append(str(exc))
    else:
        if row.get("round") != want:
            problems.append(f"the line's round {row.get('round')!r} is not the first round at or after its time plus "
                            f"{MARGIN} s ({want})")
    return problems


def _find_open(rows: list[dict], digest: str) -> dict:
    if not isinstance(digest, str) or not _HEX64.fullmatch(digest):
        raise Refused("the line is named by its digest: 64 lowercase hex characters, as open printed it")
    match = [row for row in rows if row.get("event") == "open" and row.get("digest") == digest]
    if not match:
        raise Refused(f"no open line with digest {digest[:12]}... in the ledger: it is missing or was altered")
    row = match[-1]
    if line_digest(row) != digest:
        raise Refused(f"the open line {digest[:12]}... was altered after it was written (its digest no longer "
                      "matches its content)")
    completed, abandoned = _closed(rows)
    if digest in completed:
        raise Refused(f"look {row.get('look')!r} was already completed: one look per line")
    if digest in abandoned:
        raise Refused(f"look {row.get('look')!r} was abandoned: it stays a look and cannot be completed")
    return row


def _open_line(rows: list[dict], digest: str) -> dict:
    """The open line `digest` names, if it may be completed (Refused otherwise)."""
    row = _find_open(rows, digest)
    completed, abandoned = _closed(rows)
    still_open = [r for r in rows if r.get("event") == "open" and r.get("digest") not in completed | abandoned]
    if still_open[-1].get("digest") != digest:
        raise Refused(f"the last open line is look {still_open[-1].get('look')!r}, not {row.get('look')!r}: only the "
                      "last open look can be completed")
    problems = _rule_problems(row)
    if problems:
        raise Refused(problems[0])
    return row


def _environment(repo: Path, row: dict) -> None:
    """complete's refusals about this computer: numpy, the tree, the generator, the preregistration, the name."""
    if row.get("numpy") != np.__version__:
        raise Refused(f"numpy is {np.__version__} here and {row.get('numpy')!r} in the open line: the draw depends on "
                      "numpy's version, so the look runs with the line's")
    commit = row.get("freeze_commit")
    if not isinstance(commit, str) or not _HEX40_64.fullmatch(commit) or not _has(repo, commit):
        raise Refused("the open line's freeze commit is not in this checkout")
    _clean_and_frozen(repo, commit)
    recorded = row.get("generator")
    if not isinstance(recorded, dict) or not recorded or _generator_at(repo, commit) != recorded:
        raise Refused("the generator files of the open line are not the freeze commit's")
    on_disk = {p.relative_to(repo).as_posix() for p in (repo / GENERATOR_NAME).rglob("*.py")}
    extra = sorted(on_disk - set(recorded))
    changed = sorted(rel for rel, sha in recorded.items()
                     if not (repo / rel).is_file() or hashlib.sha256((repo / rel).read_bytes()).hexdigest() != sha)
    if extra or changed:
        raise Refused(f"the generator on disk is not the open line's ({', '.join((changed + extra)[:3])}): the set is "
                      "drawn by the frozen generator only")
    frozen = _frozen(repo, commit, PREREGISTRATION_NAME)
    disk = (repo / PREREGISTRATION_NAME).read_bytes() if (repo / PREREGISTRATION_NAME).is_file() else None
    if frozen is None or disk != frozen or hashlib.sha256(frozen).hexdigest() != row.get("preregistration_sha256"):
        raise Refused("the preregistration is not the one the open line names")
    if row.get("look") not in look_names(frozen):
        raise Refused(f"{row.get('look')!r} is not a preregistered look name")


def push_witness(repo, line: dict) -> dict:
    """The hosting service's record that the open line was public in time, or Refused. Asks the remote itself
    (`git ls-remote`) for the branch's head; finds the first commit in its history whose ledger holds exactly this
    line; asks GitHub (_activity) for the branch's updates; and takes the earliest update whose new head contains
    that commit. Its timestamp (GitHub's clock, never this computer's) must be at most round time - PUSH_LEAD.
    Returns {"service", "repository", "ref", "line_commit", "activity_id", "activity_type", "before", "after",
    "timestamp"}. Replaceable: a host other than GitHub needs its own witness."""
    repo = Path(repo).resolve()
    repository = github_repository(line.get("remote_url"))
    if repository != line.get("repository"):
        raise Refused("the open line's remote URL is not its repository")
    branch, digest = line.get("branch"), line.get("digest")
    ref = f"refs/heads/{branch}"
    head = _ls_remote(line["remote_url"], branch)
    if head is None:
        raise Refused(f"the remote has no branch {branch!r}")
    if not _has(repo, head):
        raise Refused(f"the remote's {branch} is at {head[:12]}, which this checkout does not have: git fetch first")
    out = _git(repo, "log", "--reverse", "--format=%H", f"-S{digest}", head, "--", LEDGER_NAME)
    line_commit = None
    for sha in out.stdout.decode().split() if out.returncode == 0 else []:
        data = _frozen(repo, sha, LEDGER_NAME)
        if data is not None and line in _rows(data.decode("utf-8", errors="replace"), f"{LEDGER_NAME} at {sha[:12]}"):
            line_commit = sha
            break
    if line_commit is None:
        raise Refused(f"no commit on the remote's {branch} holds this exact open line: commit it and push it")
    deadline = round_time(line.get("round")) - PUSH_LEAD
    pushes = []
    for item in _activity(repository, ref):
        if not isinstance(item, dict):
            continue
        after = item.get("after")
        if (item.get("ref") != ref or item.get("activity_type") == "branch_deletion" or not isinstance(after, str)
                or not _HEX40.fullmatch(after) or not _has(repo, after) or not _ancestor(repo, line_commit, after)):
            continue
        try:
            when = datetime.fromisoformat(str(item.get("timestamp")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is not None:
            pushes.append((when.timestamp(), item))
    if not pushes:
        raise Refused(f"GitHub has no record of a push that brought the open line (commit {line_commit[:12]}) to "
                      f"{branch}: without that witness the look cannot be completed; abandon it")
    when, item = min(pushes, key=lambda p: p[0])
    if when > deadline:
        raise Refused(f"GitHub records the open line reaching {branch} at {_iso(when)} UTC, after {_iso(deadline)} UTC "
                      f"({PUSH_LEAD} s before round {line['round']}): its randomness could have been known; abandon "
                      "this look")
    return {"service": "github", "repository": repository, "ref": ref, "line_commit": line_commit,
            "activity_id": item.get("id"), "activity_type": item.get("activity_type"), "before": item.get("before"),
            "after": item.get("after"), "timestamp": _iso(when)}


def complete_look(digest: str, *, repo=REPO, wait: float = WAIT, retry: float = RETRY, sleep=time.sleep,
                  clock=time.time) -> dict:
    """Check everything (module docstring), fetch the committed round from both relays and append the completing
    line; returns it. The ledger is checked before the fetch and again just before the line is written."""
    repo = Path(repo).resolve()
    ledger = repo / LEDGER_NAME
    row = _open_line(read_ledger(ledger), digest)
    _environment(repo, row)
    due = round_time(row["round"])
    if clock() < due:
        raise Refused(f"round {row['round']} is published at {_iso(due)} UTC; it is {_iso(clock())} UTC here: "
                      "complete after the round's time")
    witness = push_witness(repo, row)
    beacon = agreed_round(row["round"], wait=wait, retry=retry, sleep=sleep, clock=clock)
    row = _open_line(read_ledger(ledger), digest)
    seed = derive_seed(row["freeze_commit"], row["preregistration_sha256"], row["look"], beacon["randomness"])
    entry = {"event": "complete", "look": row["look"], "opens": digest, "round": beacon["round"],
             "round_at": row["round_at"], "randomness": beacon["randomness"], "signature": beacon["signature"],
             "previous_signature": beacon["previous_signature"], "chain_hash": CHAIN_HASH, "relays": beacon["relays"],
             "witness": witness, "seed": seed.hex(), "numpy": np.__version__, "at": _iso(math.floor(clock()))}
    entry["digest"] = line_digest(entry)
    _append(ledger, entry)
    return entry


def abandon_look(digest: str, *, note: str, repo=REPO, clock=time.time) -> dict:
    """Close an open line that will not be completed: append an abandon line (it still counts as a look)."""
    note = _words(note, "a note (why the look is abandoned)")
    ledger = Path(repo).resolve() / LEDGER_NAME
    row = _find_open(read_ledger(ledger), digest)
    entry = {"event": "abandon", "look": row["look"], "opens": digest, "note": note,
             "at": _iso(math.floor(_seconds(clock(), "the clock")))}
    entry["digest"] = line_digest(entry)
    _append(ledger, entry)
    return entry


# ---- verify ----------------------------------------------------------------------------------------------------------

def verify(*, repo=REPO, wait: float = 60, retry: float = RETRY, sleep=time.sleep, clock=time.time) -> list[dict]:
    """Every look of the ledger: {"look", "opens", "status", "problems"}. status is "holds" or "does not hold" for a
    completed look, "abandoned (counts as a look)" or "open, not completed (counts as a look)" otherwise. For a
    completed look: both lines intact; the preregistered name, the preregistration and the generator at the freeze
    commit; the round arithmetic; the witness asked again of GitHub; the round fetched again from both relays and
    equal to the recorded one; the seed recomputed. Meant for a separate session or the owner, on a fresh clone."""
    repo = Path(repo).resolve()
    rows = read_ledger(repo / LEDGER_NAME)
    origin = _git(repo, "remote", "get-url", "origin")
    report, overlap, still = [], {}, {}
    completed, abandoned = _closed(rows)
    for row in rows:                         # in ledger order: which look was still open when each was opened
        if row.get("event") == "open":
            if still:
                overlap[row.get("digest")] = next(iter(still.values()))
            still[row.get("digest")] = row.get("look")
        elif row.get("event") in ("complete", "abandon"):
            still.pop(row.get("opens"), None)
    for row in rows:
        if row.get("event") != "open":
            continue
        digest, problems = row.get("digest"), []
        if digest in overlap:
            problems.append(f"opened while look {overlap[digest]!r} was still open")
        if line_digest(row) != digest:
            problems.append("the open line was altered after it was written")
        problems += _rule_problems(row)
        commit = row.get("freeze_commit")
        if isinstance(commit, str) and _HEX40_64.fullmatch(commit) and _has(repo, commit):
            frozen = _frozen(repo, commit, PREREGISTRATION_NAME)
            if frozen is None or hashlib.sha256(frozen).hexdigest() != row.get("preregistration_sha256"):
                problems.append("the preregistration's SHA-256 is not the freeze commit's")
            else:
                try:
                    if row.get("look") not in look_names(frozen):
                        problems.append(f"{row.get('look')!r} is not a preregistered look name at the freeze")
                except Refused as exc:
                    problems.append(str(exc))
            if _generator_at(repo, commit) != row.get("generator") or not row.get("generator"):
                problems.append("the generator files recorded are not the freeze commit's")
        else:
            problems.append("the freeze commit is not in this clone (git fetch)")
        if origin.returncode == 0:
            try:
                if github_repository(origin.stdout.decode()) != row.get("repository"):
                    problems.append(f"the line names the repository {row.get('repository')!r}, not this clone's origin")
            except Refused as exc:
                problems.append(str(exc))
        ends = [r for r in rows if r.get("event") == "complete" and r.get("opens") == digest]
        if digest in abandoned and not ends:
            report.append({"look": row.get("look"), "opens": digest, "status": "abandoned (counts as a look)",
                           "problems": problems})
            continue
        if not ends:
            report.append({"look": row.get("look"), "opens": digest,
                           "status": "open, not completed (counts as a look)", "problems": problems})
            continue
        end = ends[-1]
        if len(ends) > 1 or digest in abandoned:
            problems.append("the line was completed more than once or also abandoned")
        if line_digest(end) != end.get("digest"):
            problems.append("the completing line was altered after it was written")
        try:
            witness = push_witness(repo, row)
            if witness != end.get("witness"):
                problems.append("GitHub's record now differs from the witness recorded at completion")
        except (Refused, ValueError) as exc:
            problems.append(f"witness: {exc}")
        try:
            beacon = agreed_round(row.get("round"), wait=wait, retry=retry, sleep=sleep, clock=clock)
            for k in ("round", "randomness", "signature", "previous_signature"):
                if beacon[k] != end.get(k):
                    problems.append(f"the relays' {k.replace('_', ' ')} is not the one recorded")
        except (Refused, ValueError) as exc:
            problems.append(f"relays: {exc}")
        try:
            seed = derive_seed(row["freeze_commit"], row["preregistration_sha256"], row["look"], end["randomness"])
            if seed.hex() != end.get("seed"):
                problems.append("the recorded seed is not the one the lines give")
        except (KeyError, ValueError) as exc:
            problems.append(f"the seed cannot be recomputed ({exc})")
        report.append({"look": row.get("look"), "opens": digest,
                       "status": "does not hold" if problems else "holds", "problems": problems})
    return report


# ---- the seed --------------------------------------------------------------------------------------------------------

def _prefixed(*fields: bytes) -> bytes:
    return b"".join(len(f).to_bytes(8, "big") + f for f in fields)


def seed_encoding(freeze_commit: str, preregistration_sha256: str, look: str, randomness: str) -> bytes:
    """The bytes the seed is the SHA-256 of (see the module docstring)."""
    if not isinstance(freeze_commit, str) or not _HEX40_64.fullmatch(freeze_commit):
        raise ValueError("the freeze commit is 40 (or 64) lowercase hex characters")
    if not isinstance(preregistration_sha256, str) or not _HEX64.fullmatch(preregistration_sha256):
        raise ValueError("the preregistration's SHA-256 is 64 lowercase hex characters")
    if not isinstance(look, str) or not look.strip():
        raise ValueError("the look's name may not be blank")
    if not isinstance(randomness, str) or not _HEX64.fullmatch(randomness):
        raise ValueError("the randomness is 64 lowercase hex characters")
    return _prefixed(DOMAIN, freeze_commit.encode("ascii"), preregistration_sha256.encode("ascii"),
                     look.encode("utf-8"), randomness.encode("ascii"))


def derive_seed(freeze_commit: str, preregistration_sha256: str, look: str, randomness: str) -> bytes:
    """The look's 32-byte seed: SHA-256(seed_encoding(...))."""
    return hashlib.sha256(seed_encoding(freeze_commit, preregistration_sha256, look, randomness)).digest()


def _seed(seed) -> bytes:
    if not isinstance(seed, bytes) or len(seed) != 32:
        raise ValueError("a seed is 32 bytes")
    return seed


def generator(seed: bytes) -> np.random.Generator:
    """numpy's PCG64 Generator for a 32-byte seed (SeedSequence of the seed as a big-endian integer)."""
    return np.random.Generator(np.random.PCG64(int.from_bytes(_seed(seed), "big")))


def stream(seed: bytes, name: str) -> np.random.Generator:
    """A named sub-stream of the look's seed: its own Generator, independent of every other name's draws."""
    if not isinstance(name, str) or not name:
        raise ValueError("a stream has a non-empty name")
    return generator(hashlib.sha256(_prefixed(STREAM_DOMAIN, _seed(seed), name.encode("utf-8"))).digest())


def seed_of(digest: str, *, repo=REPO) -> bytes:
    """The seed of a completed look, recomputed from its open line and its completing line (Refused when either is
    missing or altered, or the recorded seed is not the recomputed one)."""
    rows = read_ledger(Path(repo) / LEDGER_NAME)
    opens = [row for row in rows if row.get("event") == "open" and row.get("digest") == digest]
    done = [row for row in rows if row.get("event") == "complete" and row.get("opens") == digest]
    if not opens or not done:
        raise Refused(f"no completed look with open line {str(digest)[:12]}... in the ledger")
    row, end = opens[-1], done[-1]
    if line_digest(row) != digest or line_digest(end) != end.get("digest"):
        raise Refused("a line of this look was altered after it was written")
    if end.get("round") != row.get("round"):
        raise Refused("the completing line's round is not the round the open line committed to")
    seed = derive_seed(row["freeze_commit"], row["preregistration_sha256"], row["look"], end["randomness"])
    if seed.hex() != end.get("seed"):
        raise Refused("the recorded seed is not the one the lines give")
    return seed


# ---- command line ----------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.mcs.seal",
                                     description="Seal an MCS look: commit to a future drand round, then complete it.")
    sub = parser.add_subparsers(dest="command", required=True)
    o = sub.add_parser("open", help="write the ledger line that commits to a future round")
    o.add_argument("--look", required=True, help="a preregistered look name, new in the ledger")
    o.add_argument("--mechanism", required=True)
    o.add_argument("--note", required=True, help="why this look (may not be blank)")
    o.add_argument("--freeze", default="HEAD", help="the freeze commit (default HEAD); it must be pushed")
    o.add_argument("--branch", default=None, help="the remote branch the freeze is on (default: this branch)")
    o.add_argument("--remote", default="origin", help="the remote's name (default origin)")
    c = sub.add_parser("complete", help="fetch the committed round and write the completing line")
    c.add_argument("--line", required=True, help="the open line's digest, as open printed it")
    c.add_argument("--wait", type=float, default=WAIT, help=f"seconds to keep asking after the round (default {WAIT})")
    a = sub.add_parser("abandon", help="close an open line that will not be completed (it still counts as a look)")
    a.add_argument("--line", required=True, help="the open line's digest")
    a.add_argument("--note", required=True, help="why it is abandoned")
    v = sub.add_parser("verify", help="re-check every look against the relays and GitHub's record")
    for p in (o, c, a, v):
        p.add_argument("--repo", default=str(REPO), help="the repository (default: this checkout)")
    args = parser.parse_args(argv)
    try:
        if args.command == "open":
            line = open_look(look=args.look, mechanism=args.mechanism, note=args.note, repo=args.repo,
                             freeze=args.freeze, branch=args.branch, remote=args.remote, clock=time.time)
            print(f"Opened look {line['look']} for {line['mechanism']}.\n"
                  f"The line is written in {LEDGER_NAME} (digest {line['digest']}).\n"
                  f"It commits to drand round {line['round']}, published at {line['round_at']} UTC.\n"
                  f"Now commit the ledger alone and push it to {line['branch']} before {line['push_by']} UTC. GitHub's "
                  "record of that push is the witness; without it the look cannot be completed and still counts.\n"
                  f"After {line['round_at']} UTC: python -m neuroscifi.acceptance.mcs.seal complete --line "
                  f"{line['digest']}")
        elif args.command == "complete":
            line = complete_look(args.line, repo=args.repo, wait=args.wait, sleep=time.sleep, clock=time.time)
            print(f"Completed look {line['look']}: drand round {line['round']} gave randomness {line['randomness']} "
                  f"(the same from {' and '.join(line['relays'])}).\n"
                  f"The open line was pushed at {line['witness']['timestamp']} UTC by GitHub's record.\n"
                  f"The set's seed is {line['seed']}; anyone can regenerate the set from the two ledger lines.\n"
                  "Commit and push the ledger.")
        elif args.command == "abandon":
            line = abandon_look(args.line, note=args.note, repo=args.repo, clock=time.time)
            print(f"Abandoned look {line['look']}. It still counts as a look. Commit and push the ledger.")
        else:
            report = verify(repo=args.repo, sleep=time.sleep, clock=time.time)
            if not report:
                print("The ledger has no look.")
            for item in report:
                print(f"{item['look']}: {item['status']}")
                for problem in item["problems"]:
                    print(f"  - {problem}")
            return 1 if any(item["problems"] for item in report) else 0
    except (Refused, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0


__all__ = ["CHAIN_HASH", "DOMAIN", "GENERATOR_NAME", "GENESIS", "HOST", "LEDGER", "LEDGER_NAME", "LOOK_NAMES_HEADING",
           "MARGIN", "PERIOD", "PREREGISTRATION_NAME", "PUSH_LEAD", "RELAYS", "Refused", "STREAM_DOMAIN",
           "abandon_look", "agreed_round", "canonical", "complete_look", "derive_seed", "earliest_round",
           "fetch_round", "freeze_check", "generator", "github_repository", "line_digest", "look_names", "open_look",
           "push_witness", "read_ledger", "round_at", "round_time", "round_url", "seed_encoding", "seed_of", "stream",
           "verify"]

if __name__ == "__main__":
    raise SystemExit(main())
