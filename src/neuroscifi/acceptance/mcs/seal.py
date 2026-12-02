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
            file at the freeze commit; a blank note; a thresholds file at the freeze that fails a check of
            EVALUATION_PLAN 10.1 (thresholds.check); a confirmation file that fails a check of 10.2 or does not read
            "go" (confirmation.check); and no rehearsal record at the freeze, or a void rehearsal at the freeze for
            anything but an arm failing twice (rehearsal_record: the scratch ledger and output of `final.rehearse`,
            given as --rehearsal-ledger and --rehearsal-output); for a second look, a difference from the first
            look's freeze that the preregistration's repair blocks do not allow, a repair without its review file or
            without a replay of the first rehearsal that reproduces it (final.admit; the replay's output given as
            --replay-output; Correction 42). The
            margin is MARGIN = 3,600 s, a constant with no argument and no override. The line commits to the first round published at or after (its time + MARGIN) and
            records numpy's version, the SHA-256 of every file of the generator package at the freeze commit, the
            thresholds file's SHA-256 (`thresholds_sha256`), the confirmation file's (`confirmation_sha256`) and the
            rehearsal record (`rehearsal`, with its `voids`), and for a second look `repair` (Correction 42).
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
            both relays, the witness, the seed, numpy's version. A refusal for a cause that cannot change the seed (a
            relay or the hosting service not answering, the environment not yet the line's, the round not yet
            published) says that complete may be run again until 7 days after the round; only a missing or late push
            record, or relays that disagree (Abandon), say that the line is to be abandoned (Correction 21).
  abandon   `... abandon --line DIGEST --note TEXT [--output PATH]` closes an open line that will not be completed,
            or a completed look that has no result line (Corrections 14 and 28), recording the SHA-256 of an output
            already computed. The line still counts as a look (stats.next_look_alpha counts every open line).
            Nothing is ever rewritten.
  verify    `... verify` checks every look in the ledger: for each completed one it re-fetches the round from both
            relays, re-asks the hosting service for the witness, recomputes the seed and re-checks the preregistered
            name, the round arithmetic, the preregistration and the generator at the freeze; it recomputes the digest
            of every valid, void and result line; for a look with a valid (or void) line it draws the set again from
            the seed and compares its digest with the line's (final.redraw_problems); for a look with a result line
            (or an abandon line recording an output) it finds the committed output file by its SHA-256 and checks
            the committed rehearsal ledger and output against the open line's `rehearsal`; it compares the
            confirmation file at the freeze with `confirmation_sha256`; it prints "holds" or exactly what does not.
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
import io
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
BOM = b"\xef\xbb\xbf"                # PREREGISTRATION, Correction 42: refused at the start of the look's JSON files
REPO = Path(__file__).resolve().parents[4]
LEDGER_NAME = "docs/quality/evidence/mcs_final_uses.jsonl"
LEDGER = REPO / LEDGER_NAME
EVIDENCE_ROOT = "docs/quality/evidence"       # where a look's output and scratch files are committed
PREREGISTRATION_NAME = "docs/mcs/PREREGISTRATION.md"
GENERATOR_NAME = "src/neuroscifi/acceptance/mcs/worlds"
LOOK_NAMES_HEADING = "### Look names"
REPAIRS_HEADING = "### Second-look repairs"                         # PREREGISTRATION 11, Correction 42
REPAIR_DIFFERENCES_HEADING = "### Second-look repair differences"   # PREREGISTRATION 11, Correction 42
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX40_64 = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_HEX = re.compile(r"(?:[0-9a-f]{2})+")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_GITHUB = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                     r"([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?")


class Refused(ValueError):
    """A step the tool will not take (a dirty tree, an unpushed freeze, an altered line, no witness, ...)."""


class Abandon(Refused):
    """A completion refused for good: the push record is missing or late, or the relays disagree (Correction 21)."""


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
        raise Abandon(f"the relays {', '.join(RELAYS)} do not give the same round {r}: one of them is not drand's "
                      "answer, so nothing is drawn; abandon this look")
    return {**answers[0], "relays": list(RELAYS)}


# ---- the ledger ------------------------------------------------------------------------------------------------------

def canonical(entry: dict) -> bytes:
    """The bytes a line's digest is computed over: JSON, sorted keys, no spaces, ASCII. NaN and infinity are not
    JSON and are refused (ValueError): no line and no output file holds one."""
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def strict_json(raw):
    """JSON as the look's files are read (ValueError otherwise): no UTF-8 byte-order mark (PREREGISTRATION,
    Correction 42: the files are UTF-8 without it, so that every tool reads the same thing), no NaN or Infinity
    token, no number too large to be a finite float (1e999 would be read as infinity), and no key twice in one
    object (a later key would silently win)."""
    if (raw.startswith(BOM) if isinstance(raw, (bytes, bytearray)) else str(raw).startswith(BOM.decode("utf-8"))):
        raise ValueError("it begins with a UTF-8 byte-order mark (PREREGISTRATION, Correction 42)")

    def pairs(items):
        keys = [k for k, _ in items]
        twice = sorted({k for k in keys if keys.count(k) > 1})
        if twice:
            raise ValueError(f"the key {twice[0]!r} appears twice in one object")
        return dict(items)

    def constant(name):
        raise ValueError(f"{name} is not JSON")

    def finite(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(f"the number {text[:20]} is not a finite float")
        return value
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite)


def line_digest(entry: dict) -> str:
    """SHA-256 (hex) of the canonical JSON of the line without its "digest" field."""
    return hashlib.sha256(canonical({k: v for k, v in entry.items() if k != "digest"})).hexdigest()


CLOSERS = ("abandon", "void")   # the lines that close an interrupted write: `seal abandon` in the look ledger, the
                                # rehearsal's own void marker in a scratch ledger (final.rehearse)


def _rows(text: str, where) -> list[dict]:
    """The ledger's lines. A line that is not a JSON object (strict_json) is refused, with two exceptions that the
    tool itself makes: a last line with no newline is a write that was interrupted (reported as such: `seal
    abandon`, or for a scratch ledger the next `final.rehearse`, can still close it); and a line followed by the
    line that closed it as such (an abandon line or a rehearsal's void marker whose `torn` is that line's SHA-256)
    is skipped, whether or not it parses: a whole line written without its newline is still a torn write and never
    comes back as a row (the review's MEDIUM)."""
    parts = text.split("\n")
    torn = parts[-1] if parts[-1].strip() else None
    lines = parts[:-1] + ([torn] if torn is not None else [])
    rows = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        if torn is not None and number == len(lines):
            raise Refused(f"line {number} of {where} is incomplete: a write was interrupted before its end; nothing "
                          "after it is read. `seal abandon --line DIGEST --note TEXT` can still close the look")
        nxt = next((x for x in lines[number:] if x.strip()), "")
        if '"torn"' in nxt:
            try:
                following = strict_json(nxt)
            except ValueError:
                following = None
            if isinstance(following, dict) and following.get("event") in CLOSERS and following.get("torn") == \
                    hashlib.sha256(line.encode("utf-8")).hexdigest():
                continue                         # a torn write, closed by the line that follows it
        try:
            row = strict_json(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            raise Refused(f"line {number} of {where} is not a JSON object: the ledger was edited by hand")
        rows.append(row)
    return rows


def ledger_rows(data: bytes, where) -> list[dict]:
    """The rows of a ledger's bytes: decoded as UTF-8 with universal newlines (as a file opened in text mode reads),
    then _rows. The one reading rule: read_ledger and the verify report (report_lines) both read through it."""
    return _rows(io.TextIOWrapper(io.BytesIO(data), encoding="utf-8").read(), where)


def read_ledger(path) -> list[dict]:
    """Every line of the ledger as a dict ([] when the file does not exist). A line that is not a JSON object is
    refused: the ledger is written only by this tool (_rows, through ledger_rows)."""
    path = Path(path)
    return ledger_rows(path.read_bytes(), path) if path.exists() else []


def torn_tail(path) -> str | None:
    """The fragment of an interrupted write at the end of the ledger (a last line with no newline), or None."""
    path = Path(path)
    if not path.exists():
        return None
    tail = path.read_text(encoding="utf-8").split("\n")[-1]
    return tail if tail.strip() else None


def _append(path: Path, entry: dict, *, after_torn: bool = False) -> None:
    """Append one line durably: refused when the ledger ends in an interrupted write (unless this is the abandon
    line that closes it, after_torn), written in one write, then the file and its directory fsynced before
    returning, so a `valid` line is on disk before any candidate arm starts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(entry, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    if (torn_tail(path) is not None) != after_torn:
        raise Refused(f"{path} ends in an interrupted write: only `seal abandon` may write after it")
    if after_torn:
        data = b"\n" + data
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _words(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Refused(f"{what} is required and may not be blank")
    if any(ch in value for ch in "\r\n\x00"):
        raise Refused(f"{what} must be one line")
    return value.strip()


# Personal data (pass 10e, the review's finding 6): the ledger and the outputs are committed and pushed to a public
# repository, so nothing the tools write there may hold a path under the user's home, the checkout's own path, the
# user name or the host name. The fields are built without them (pinned.system, final's `entry`); the free texts a
# run carries (an arm's error, a fault, a problem, a harness's description, a verify report's problem) go through
# scrub(), which writes "~" for the home directory, "<checkout>" for this checkout, "<user>" for the user name and
# "<host>" for the host name. A user or host name of fewer than three characters is replaced only inside a path
# under the home directory (it is everywhere in plain words). Read afresh on every call: HOME, USER, LOGNAME,
# USERNAME, the password database's entry for this uid, and the host name as the system and Python's socket give it.
def _private() -> list:
    import getpass
    import platform
    import pwd
    import socket
    paths, names = {str(REPO): "<checkout>"}, set()
    try:
        entry = pwd.getpwuid(os.getuid())
        homes, names = {entry.pw_dir}, {entry.pw_name}
    except (KeyError, OSError):
        homes = set()
    homes |= {os.environ.get("HOME") or "", str(Path.home())}
    for home in homes:
        if home and home.rstrip("/"):
            paths.setdefault(home.rstrip("/"), "~")
            paths.setdefault(os.path.realpath(home).rstrip("/"), "~")
    paths.setdefault(os.path.realpath(REPO), "<checkout>")
    try:
        names.add(getpass.getuser())
    except (KeyError, OSError):
        pass
    names |= {os.environ.get(k) or "" for k in ("USER", "LOGNAME", "USERNAME")}
    hosts = {socket.gethostname(), platform.node(), os.uname().nodename}
    hosts |= {h.split(".")[0] for h in hosts}
    rules = [(re.compile(re.escape(p) + r"(?![A-Za-z0-9_.-])"), word)
             for p, word in sorted(paths.items(), key=lambda kv: -len(kv[0])) if p]
    rules += [(re.compile(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", re.IGNORECASE), word)
              for found, word in ((names, "<user>"), (hosts, "<host>")) for w in sorted(found, key=len, reverse=True)
              if w and len(w) >= 3]
    return rules


def scrub(value, _rules=None):
    """`value` (a string, or a JSON value holding strings, keys included) with the personal data of the comment above
    replaced by fixed words; any other value is returned as it is."""
    rules = _private() if _rules is None else _rules
    if isinstance(value, str):
        for pattern, word in rules:
            value = pattern.sub(word, value)
        return value
    if isinstance(value, dict):
        return {scrub(k, rules): scrub(v, rules) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, rules) for v in value]
    return value


def _closed(rows: list[dict]) -> tuple[set, set]:
    """(digests of completed open lines, digests of abandoned open lines)."""
    return ({row.get("opens") for row in rows if row.get("event") == "complete"},
            {row.get("opens") for row in rows if row.get("event") == "abandon"})


def _fenced(text, heading: str, what: str) -> list[str]:
    """The lines of the fenced block (``` ... ```) that follows the one line `heading` of the preregistration,
    stripped (an empty block gives []). Refused when the heading is missing or repeated or the block is not a closed
    fenced block."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    lines = text.splitlines()
    at = [i for i, line in enumerate(lines) if line.rstrip() == heading]
    if len(at) != 1:
        raise Refused(f"the preregistration has {'no' if not at else 'more than one'} heading {heading!r} with "
                      f"{what}")
    rest = [line.strip() for line in lines[at[0] + 1:]]
    while rest and not rest[0]:
        rest.pop(0)
    if not rest or not rest[0].startswith("```"):
        raise Refused(f"under {heading!r} the preregistration must give {what} in a fenced block (```)")
    if "```" not in rest[1:]:
        raise Refused(f"the fenced block under {heading!r} is not closed")
    return rest[1:rest.index("```", 1)]


def look_names(text) -> tuple[str, ...]:
    """The preregistered look names: the fenced block that follows the one line LOOK_NAMES_HEADING of the
    preregistration, one name per line (letters, digits, '.', '_', '-'), at least one, no repeats. Refused when the
    heading is missing or repeated or the block is malformed: no list, no look."""
    names = _fenced(text, LOOK_NAMES_HEADING, "the list of look names: a look can only be opened under a "
                    "preregistered name")
    if not names or len(set(names)) != len(names) or not all(_NAME.fullmatch(n) for n in names):
        raise Refused("the preregistered look names must be at least one, each on its own line, without repeats, of "
                      "letters, digits, '.', '_' and '-'")
    return tuple(names)


def repair_blocks(text) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(paths, differences): the blocks REPAIRS_HEADING and REPAIR_DIFFERENCES_HEADING of the preregistration
    (PREREGISTRATION 11, Correction 42), one entry per line, each block possibly empty, no repeats, no blank or
    spaced entry. Which paths and fields an entry may name is final.admit's check."""
    out = []
    for heading, what in ((REPAIRS_HEADING, "the paths a second look may repair"),
                          (REPAIR_DIFFERENCES_HEADING, "the fields a repair's replay may change")):
        entries = [e for e in _fenced(text, heading, what) if e]
        if len(set(entries)) != len(entries) or any(len(e.split()) != 1 for e in entries):
            raise Refused(f"the block under {heading!r} must hold one entry per line, each once and without spaces")
        out.append(tuple(entries))
    return out[0], out[1]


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


def names(raw: bytes, what: str) -> list[str]:
    """The NUL-separated path names git printed, decoded; Refused for a name that is not valid UTF-8 (the review's
    LOW): such a path may not differ between, or be part of, the freezes the tools compare: refused, not a crash."""
    try:
        return [p for p in raw.decode("utf-8").split("\0") if p]
    except UnicodeDecodeError:
        raise Refused(f"{what}: a path whose name is not valid UTF-8 may not differ between or be part of the "
                      "freezes the tools compare") from None


def _generator_at(repo: Path, commit: str) -> dict:
    """{path: SHA-256} of every file of the generator package at the commit."""
    out = _git(repo, "ls-tree", "-r", "-z", "--name-only", commit, "--", GENERATOR_NAME)
    if out.returncode != 0:
        raise Refused(f"git could not list {GENERATOR_NAME} at {commit[:12]}")
    files = {}
    for rel in names(out.stdout, f"{GENERATOR_NAME} at {commit[:12]}"):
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
    dirty = [line[3:].strip('"') for line in status.stdout.decode("utf-8", errors="replace").splitlines()
             if line.strip() and line[3:].strip('"') != LEDGER_NAME]
    if dirty:
        raise Refused(f"the tree has uncommitted changes ({', '.join(dirty[:3])}{' ...' if len(dirty) > 3 else ''}): "
                      "a look is made from the freeze commit exactly, the ledger excepted")
    diff = _git(repo, "diff", "--no-renames", "--ignore-submodules=none", "--no-ext-diff", "--name-only", "-z", commit,
                "HEAD", "--")
    if diff.returncode != 0:
        raise Refused("git could not compare HEAD with the freeze commit")
    moved = [p for p in names(diff.stdout, "HEAD against the freeze commit") if p != LEDGER_NAME]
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

VOID_CLEARED_HERE = ["rerun"]     # Correction 33: only a void from an arm failing twice may be rehearsed again at F
INTERRUPTED = ["interrupted"]     # Correction 43: a rehearsal at F whose start line has no valid or void line after it
CHEATER_CONTROLS = ("V8-XC1", "V8-XC2", "V8-XC3", "V8-XC4")   # Correction 40: a rehearsal's cheater arms


def rehearsal_voids(rows: list, look: str, commit: str) -> list:
    """The causes of every void rehearsal of `look` at the freeze `commit` in a scratch ledger, in ledger order
    (PREREGISTRATION 11, Corrections 33 and 43): the `failed` of each void line of the look at the freeze; the void
    marker with which final.rehearse closes a torn write, which carries the look and freeze of the last `start` line
    before the tear (one with no `start` line before it carries neither, and counts against every look at every
    freeze); and ["interrupted"] for each `start` line of the look at the freeze that is followed by neither a result
    nor a void line of its run before the next `start` line or the end of the ledger: a run stopped after its valid
    line did not finish either (the coordinator's ruling on Correction 43's two sentences: the stricter reading). A replay's lines (`replay`)
    are left out: an interrupted or torn replay blocks nothing and is run again."""
    out, pending = [], None
    for r in rows:
        if r.get("rehearsal") is not True:
            continue
        mine = r.get("look") == look and r.get("freeze_commit") == commit and not r.get("replay")
        if r.get("event") == "start":
            if pending is not None:
                out.append(INTERRUPTED)
            pending = r if mine else None
        elif r.get("event") in ("void", "result"):           # a run finishes with its result (or void) line
            if mine:
                pending = None
            if r.get("event") == "void" and (mine or (r.get("look") is None and r.get("freeze_commit") is None
                                                      and "torn" in r)):
                out.append(r.get("failed"))
    if pending is not None:
        out.append(INTERRUPTED)
    return out


def rehearsal_record(repo, commit: str, look: str, checked: dict, pins: dict, ledger_path, output_path) -> dict:
    """The open line's `rehearsal` (PREREGISTRATION 11, Corrections 21 and 33), or Refused. The rehearsal set at this
    freeze is drawn again here from its public rehearsal seed (a draw only); a rehearsal line is at this freeze when
    its lines record F as their `freeze_commit` and its set digest is that set's (Correction 40). The scratch ledger
    holds every rehearsal run at F: a void one whose failed controls are anything but VOID_CLEARED_HERE (the tool's
    own count of arms that failed twice) is refused (it can be cleared only by a new freeze), the void marker with
    which final.rehearse closes an interrupted write ("torn") and a run that started and never finished
    ("interrupted") among them (rehearsal_voids, Correction 43); the last valid line at F
    followed by its result line, both marked rehearsal, digests intact, is the record. It counts only if it contains
    what a rehearsal must (Correction 40): the cheater arms' controls CHEATER_CONTROLS in the valid line, the
    placebo-grid condition PG at 0 in the result line, and no fault of the candidate in the output; the result's pins
    are the freeze's (`pins`), its n is the thresholds file's for the look, and the output file hashes to its
    output_sha256. Returns {"digest", "output_sha256", "verdict" of the result
    line, "set_digest", "arm_digests" of the valid line, "voids": the failed controls of every void rehearsal at F}."""
    from . import final                       # imported here: final imports this module
    from .worlds.streams import Domain
    rows = read_ledger(ledger_path) if ledger_path is not None and Path(ledger_path).is_file() else []
    ours = [r for r in rows if r.get("look") == look and r.get("rehearsal") is True and not r.get("replay")]
    pairs, last = [], None
    for r in ours:                            # final.rehearse writes its valid or void line, then its result line
        if r.get("event") in ("valid", "void"):
            last = r
        elif r.get("event") == "result" and last is not None:
            pairs.append((last, r))
            last = None
    if not any(s.get("event") == "valid" for s, _ in pairs):
        raise Refused(f"no rehearsal of {look} that ran to a result at the freeze (a valid line and then a result line "
                      "in the scratch ledger; a void rehearsal does not count): run final.rehearse first")
    prereg = _frozen(Path(repo), commit, PREREGISTRATION_NAME) or b""
    at_f = final.set_digest_of(Domain.rehearsal(commit, hashlib.sha256(prereg).hexdigest(), look), checked["sizes"])
    voids = rehearsal_voids(rows, look, commit)
    blocking = [v for v in voids if v != VOID_CLEARED_HERE]
    if blocking:
        raise Refused(f"a rehearsal at this freeze ended void on {blocking[0]}: only a void from an arm failing twice "
                      "can be rehearsed again at the same freeze; anything else needs a new freeze (Correction 33)")
    valid, result = [(s, r) for s, r in pairs if s.get("event") == "valid"][-1]
    if line_digest(result) != result.get("digest") or line_digest(valid) != valid.get("digest"):
        raise Refused("a line of the rehearsal was altered after it was written")
    if valid.get("freeze_commit") != commit or result.get("freeze_commit") != commit:
        raise Refused("the rehearsal's lines do not record this freeze commit (Correction 40)")
    output = Path(output_path) if output_path is not None else None
    if output is None or not output.is_file() or hashlib.sha256(output.read_bytes()).hexdigest() != result.get(
            "output_sha256"):
        raise Refused("the rehearsal's output file does not hash to its result line's output_sha256")
    try:
        fault = strict_json(output.read_bytes()).get("verdict", {}).get("fault")
    except (ValueError, AttributeError):
        raise Refused("the rehearsal's output file is not the look tool's JSON") from None
    if fault is not None:
        raise Refused(f"the rehearsal's output records a fault of the candidate ({fault}): it does not count")
    missing = [c for c in CHEATER_CONTROLS if c not in (valid.get("controls") or {})]
    if missing:
        raise Refused(f"the rehearsal's valid line lacks the cheater arms' controls {', '.join(missing)}: a rehearsal "
                      "runs them before its valid line (Correction 40)")
    pg = (result.get("conditions") or {}).get("PG")
    if not isinstance(pg, dict) or pg.get("estimate") != 0:
        raise Refused("the rehearsal's result line has no placebo-grid condition PG at 0 (Correction 40, control V6)")
    from . import pinned                      # imported here: it imports this module
    try:
        product = strict_json(output.read_bytes()).get("product_files")
        m1 = [str(r) for r in product["m1"]]
    except (ValueError, AttributeError, TypeError, KeyError):
        raise Refused("the rehearsal's output does not record its product files (Correction 45)") from None
    union = {**pins["product_sha256"], **pinned.hashed(repo, commit, m1)}
    if product.get("loaded") != sorted(pins["product_sha256"]) or product.get("sha256") != dict(sorted(union.items())):
        raise Refused("the rehearsal's product files are not part (a) derived again at the freeze joined with its M1 "
                      "arm's imports (Correction 45)")
    if result.get("pins") != {**pins, "product_sha256": product["sha256"]}:
        raise Refused("the rehearsal's pins are not the hashes at the freeze: it did not run at this commit")
    ran = strict_json(output.read_bytes()).get("runtime")
    if not isinstance(ran, dict) or sorted(ran) != sorted(pinned.RUNTIME) or not all(isinstance(v, str)
                                                                                    for v in ran.values()):
        raise Refused("the rehearsal's output does not record where it ran (Correction 46)")
    machine = strict_json(output.read_bytes()).get("system")
    if not isinstance(machine, dict) or not all(isinstance(machine.get(k), str) for k in pinned.SYSTEM_COMPARED):
        raise Refused("the rehearsal's output does not record the machine it ran on beyond numpy (the interpreter, the "
                      "C library, the installed distributions, the isolation; the critic's ruling Q34): rehearse again")
    if result.get("n") != checked["sizes"]:
        raise Refused("the rehearsal's n is not the thresholds file's n for this look")
    if valid.get("set_digest") != at_f:
        raise Refused("the rehearsal's set is not the freeze's rehearsal set drawn again")
    if _set_of(output.read_bytes()) != valid:                # the valid line is the one the run wrote (pass 6)
        raise Refused("the rehearsal's valid line is not the one its output records under `set`")
    return {"digest": result["digest"], "output_sha256": result["output_sha256"], "verdict": result.get("verdict"),
            "product_files": product["sha256"], "runtime": ran, "system": machine,
            "set_digest": valid.get("set_digest"), "arm_digests": valid.get("arm_digests"), "voids": voids}


def open_look(*, look: str, mechanism: str, note: str, rehearsal_ledger=None, rehearsal_output=None,
              replay_output=None, repo=REPO, freeze: str = "HEAD", branch: str | None = None, remote: str = "origin",
              clock=time.time) -> dict:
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
    from . import final, pinned               # imported here: they import this module
    pinned.known()                            # Correction 47: before anything else is read for the look
    admitted = final.admit(repo, frozen["freeze_commit"], look, mechanism, rows,
                           rehearsal=(rehearsal_ledger, rehearsal_output, replay_output))
    checked, confirmed, record = admitted["thresholds"], admitted["confirmation"], admitted["rehearsal"]
    differ = pinned.runtime_differs(record["runtime"])
    if differ:
        raise Refused(f"this computer is not where the rehearsal ran ({', '.join(differ)} differ): the look runs on "
                      "the rehearsal's platform, Python minor version and numpy, so the open line is written there "
                      "too (Correction 46). Open it on the machine where the rehearsal ran, unchanged since.")
    pinned.system_refusal(record["system"], "Repeat the rehearsal on this machine as it is now, then open the look.")
    t = math.floor(_seconds(clock(), "the clock"))
    r = earliest_round(t, MARGIN)
    entry = {"event": "open", "look": look, "mechanism": mechanism, **frozen, "thresholds_sha256": checked["sha256"],
             "confirmation_sha256": confirmed["sha256"], "rehearsal": record,
             **({"repair": admitted["repair"]} if admitted["repair"] is not None else {}), "numpy": np.__version__,
             "python": pinned.python(), "platform": pinned.machine(),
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
    from . import pinned                      # imported here: it imports this module
    if not isinstance(row.get("python"), str) or pinned.minor(row["python"]) != pinned.minor():
        raise Refused(f"Python is {pinned.python()} here and {row.get('python')!r} in the open line: a look runs at "
                      "the open line's Python minor version (Correction 45)")
    pinned.one_numpy()                        # the critic's ruling of pass 10: the tool's numpy is the arms'
    if row.get("platform") != pinned.machine() or pinned.unreadable(row.get("platform")):
        raise Refused(f"the platform is {pinned.machine()!r} here and {row.get('platform')!r} in the open line: a look "
                      f"runs on the platform its rehearsal ran on (Corrections 46, 47). {pinned.CURE}")
    differ = pinned.runtime_differs((row.get("rehearsal") or {}).get("runtime"))
    if differ:
        raise Refused(f"this computer is not where the rehearsal ran ({', '.join(differ)} differ): a look runs on the "
                      f"rehearsal's platform, Python minor version and numpy (Correction 46). {pinned.CURE}")
    pinned.system_refusal((row.get("rehearsal") or {}).get("system"),
                          "Restore the machine the rehearsal recorded and run this again before the 7-day limit; "
                          "otherwise the open line is abandoned, counts as \"unsupported\", and a new look needs a new "
                          "rehearsal on the machine as it is then.")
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


NO_PUSH_FINAL_AFTER = 900   # PREREGISTRATION 11, Corrections 40 and 42: a record showing no push, or a remote branch
                            # without the line's commit, is final this long after the round's time; seen earlier it
                            # is retried


def push_witness(repo, line: dict, clock=None) -> dict:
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
    final_from = round_time(line.get("round")) + NO_PUSH_FINAL_AFTER
    if line_commit is None:                  # Correction 42: treated as a record showing no push, the same 15 minutes
        words = f"no commit on the remote's {branch} holds this exact open line"
        if clock is not None and clock() < final_from:
            raise Refused(f"{words} yet: it is final from {_iso(final_from)} UTC")
        raise Abandon(f"{words}: the push record is missing; abandon this look")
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
        words = (f"GitHub has no record of a push that brought the open line (commit {line_commit[:12]}) to "
                 f"{branch}")
        if clock is not None and clock() < final_from:
            raise Refused(f"{words} yet: the record can lag a push; it is final from {_iso(final_from)} UTC")
        raise Abandon(f"{words}: without that witness the look cannot be completed; abandon it")
    when, item = min(pushes, key=lambda p: p[0])
    if when > deadline:
        raise Abandon(f"GitHub records the open line reaching {branch} at {_iso(when)} UTC, after {_iso(deadline)} UTC "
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
    from .final import ABANDON_AFTER          # the 7-day limit is a constant of the look tool (PREREGISTRATION 8)
    due = round_time(row["round"])
    if clock() > due + ABANDON_AFTER:
        raise Refused(f"it is more than 7 days after round {row['round']}: the look is abandoned (it counts as "
                      "\"unsupported\"); abandon this look")
    try:
        _environment(repo, row)
        if clock() < due:
            raise Refused(f"round {row['round']} is published at {_iso(due)} UTC; it is {_iso(clock())} UTC here: "
                          "complete after the round's time")
        witness = push_witness(repo, row, clock)
        beacon = agreed_round(row["round"], wait=wait, retry=retry, sleep=sleep, clock=clock)
    except Abandon:
        raise
    except Refused as exc:                    # a cause that cannot change the seed: retry (Correction 21)
        raise Refused(f"{exc}. Nothing was written and this cannot change the seed: complete may be run again until "
                      f"{_iso(due + ABANDON_AFTER)} UTC, 7 days after the round") from None
    row = _open_line(read_ledger(ledger), digest)
    seed = derive_seed(row["freeze_commit"], row["preregistration_sha256"], row["look"], beacon["randomness"])
    entry = {"event": "complete", "look": row["look"], "opens": digest, "round": beacon["round"],
             "round_at": row["round_at"], "randomness": beacon["randomness"], "signature": beacon["signature"],
             "previous_signature": beacon["previous_signature"], "chain_hash": CHAIN_HASH, "relays": beacon["relays"],
             "witness": witness, "seed": seed.hex(), "numpy": np.__version__, "at": _iso(math.floor(clock()))}
    entry["digest"] = line_digest(entry)
    _append(ledger, entry)
    return entry


def abandon_look(digest: str, *, note: str, output=None, repo=REPO, clock=time.time) -> dict:
    """Close an open line that will not be completed, or a completed look that has no result line (Corrections 14
    and 28): append an abandon line (it still counts as a look, and as "unsupported"). `output`: the path of an
    output already computed; its SHA-256 is recorded as `output_sha256`. When the ledger ends in an interrupted write,
    the abandon line follows it and records the fragment's SHA-256 as `torn`, so that readers skip that fragment and
    nothing else."""
    note = _words(note, "a note (why the look is abandoned)")
    ledger = Path(repo).resolve() / LEDGER_NAME
    torn = torn_tail(ledger)
    rows = read_ledger(ledger) if torn is None else _rows(
        ledger.read_text(encoding="utf-8")[:-len(torn)], ledger)
    if not isinstance(digest, str) or not _HEX64.fullmatch(digest):
        raise Refused("the line is named by its digest: 64 lowercase hex characters, as open printed it")
    match = [r for r in rows if r.get("event") == "open" and r.get("digest") == digest]
    if not match or line_digest(match[-1]) != digest:
        raise Refused(f"no open line with digest {digest[:12]}... in the ledger: it is missing or was altered")
    row = match[-1]
    completed, abandoned = _closed(rows)
    if digest in abandoned:
        raise Refused(f"look {row.get('look')!r} was abandoned: it stays a look and cannot be completed")
    if any(r.get("event") == "result" and r.get("opens") == digest for r in rows):
        raise Refused(f"look {row.get('look')!r} already completed with a result line: it is not abandoned")
    entry = {"event": "abandon", "look": row["look"], "opens": digest, "note": note,
             "at": _iso(math.floor(_seconds(clock(), "the clock")))}
    if output is not None:
        path = Path(output)
        if not path.is_file():
            raise Refused(f"the output {output} is not a file")
        entry["output_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    if torn is not None:
        entry["torn"] = hashlib.sha256(torn.encode("utf-8")).hexdigest()
    entry["digest"] = line_digest(entry)
    _append(ledger, entry, after_torn=torn is not None)
    return entry


# ---- verify ----------------------------------------------------------------------------------------------------------

def verify(*, repo=REPO, wait: float = 60, retry: float = RETRY, sleep=time.sleep, clock=time.time) -> list[dict]:
    """Every look of the ledger: {"look", "opens", "status", "problems"}. status is "holds" or "does not hold" for a
    completed look, "abandoned (counts as a look)" or "open, not completed (counts as a look)" otherwise. For a
    completed look: both lines intact; the preregistered name, the preregistration and the generator at the freeze
    commit; the round arithmetic; the witness asked again of GitHub; the round fetched again from both relays and
    equal to the recorded one; the seed recomputed; and, when the look has a valid or void line, the set drawn again
    from the seed with the frozen generator and its digest compared with the line's (PREREGISTRATION 11 item 6;
    final.redraw_problems). Meant for a separate session or the owner, on a fresh clone."""
    repo = Path(repo).resolve()
    rows = read_ledger(repo / LEDGER_NAME)
    cache: dict = {}
    digests = [r.get("digest") for r in rows]
    twice = {d for d in digests if digests.count(d) > 1}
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
        if isinstance(commit, str) and _HEX40_64.fullmatch(commit) and _has(repo, commit):
            from .confirmation import NAME as CONFIRMATION       # imported here: they import this module
            from .thresholds import NAME as THRESHOLDS
            for name, key in ((CONFIRMATION, "confirmation_sha256"), (THRESHOLDS, "thresholds_sha256")):
                held = _frozen(repo, commit, name)
                if held is None or hashlib.sha256(held).hexdigest() != row.get(key):
                    problems.append(f"{name} at the freeze is not the one the open line pinned")
        problems += _second_look_problems(repo, rows, row, _committed(repo, cache), any(
            r.get("event") == "result" and r.get("opens") == digest for r in rows))
        mine = [r for r in rows if r.get("digest") == digest or r.get("opens") == digest]
        if any(r.get("digest") in twice for r in mine):
            problems.append("a line of this look appears more than once in the ledger")
        ends = [r for r in rows if r.get("event") == "complete" and r.get("opens") == digest]
        results = [r for r in rows if r.get("event") == "result" and r.get("opens") == digest]
        if results and not ends:
            problems.append("a result line for a look that was not completed")
        if results and digest in abandoned:
            problems.append("the look was both abandoned and given a result line")
        if digest in abandoned and not ends:
            report.append({"look": row.get("look"), "opens": digest, "status": "abandoned (counts as a look)",
                           "problems": problems})
            continue
        if not ends:
            report.append({"look": row.get("look"), "opens": digest,
                           "status": "open, not completed (counts as a look)", "problems": problems})
            continue
        end = ends[-1]
        try:
            one_completion(rows, digest)
        except Refused as exc:
            problems.append(str(exc))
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
        from . import pinned                  # imported here: it imports this module
        differ = pinned.runtime_differs({k: row.get(k) for k in pinned.RUNTIME})
        if differ:
            problems.append(f"verify runs here on another {', '.join(differ)} than the open line recorded: run verify "
                            f"on the recorded platform ({row.get('platform')!r}, Python {row.get('python')!r}, numpy "
                            f"{row.get('numpy')!r}; Correction 46)")
        if (row.get("rehearsal") or {}).get("runtime") != {k: row.get(k) for k in pinned.RUNTIME}:
            problems.append("the open line's platform, Python and numpy are not where its rehearsal ran (Correction 46)")
        problems += _pinned_problems(repo, row, _committed(repo, cache).get((row.get("rehearsal") or {}).get(
            "output_sha256")))
        seed = None
        try:
            seed = derive_seed(row["freeze_commit"], row["preregistration_sha256"], row["look"], end["randomness"])
            if seed.hex() != end.get("seed"):
                problems.append("the recorded seed is not the one the lines give")
                seed = None
        except (KeyError, ValueError) as exc:
            problems.append(f"the seed cannot be recomputed ({exc})")
        drawn = [r for r in rows if r.get("event") in ("valid", "void") and r.get("opens") == digest]
        if len(drawn) > 1:
            problems.append("the look has more than one valid or void line")
        if drawn:
            from . import final              # imported here: final imports this module
            try:
                problems += final.redraw_problems(drawn[-1], row, repo=repo)
            except (Refused, ValueError) as exc:
                problems.append(f"the set cannot be drawn again: {exc}")
        if len(results) > 1:
            problems.append("the look has more than one result line")
        problems += [f"the result line {r.get('digest', '')[:12]}... was altered after it was written"
                     for r in results if line_digest(r) != r.get("digest")]
        if results:
            problems += _result_problems(repo, rows, row, results[0], _committed(repo, cache), seed)
        outputs = [r.get("output_sha256") for r in results] + [
            r.get("output_sha256") for r in rows if r.get("event") == "abandon" and r.get("opens") == digest
            and "output_sha256" in r]
        if outputs or results:
            files = _committed(repo, cache)
            problems += [f"no committed file under {EVIDENCE_ROOT} has the output's SHA-256 {str(sha)[:12]}..."
                         for sha in outputs if sha not in files]
        if results:
            problems += _rehearsal_problems(repo, row, _committed(repo, cache))
        report.append({"look": row.get("look"), "opens": digest,
                       "status": "does not hold" if problems else "holds", "problems": problems})
    return report


def report_lines(repo, report: list, data: bytes) -> list[str]:
    """The verify report's machine-readable lines (ARCHITECTURE 16.5; the critic's ruling on promotion, pass 10),
    printed after the report's other lines, for a reader that must bind the committed report to a look:
      verify-ledger sha256=<64 hex> lines=<n>        the ledger file as read (its raw bytes): their SHA-256 and their
                                                     count of lines (bytes.splitlines)
      verify-commit <40 or 64 hex>[ dirty] | verify-commit unknown
                                                     the commit HEAD of the checkout the verification ran in; " dirty"
                                                     when the ledger as read is not the ledger committed at HEAD (an
                                                     absent file reads as empty); unknown when there is no HEAD
      verify-look look=<name | ?> opens=<64 hex | ?> result=<64 hex | - | ?> status=<status, to the end of the line>
                                                     one per look, in ledger order: its name, its open line's digest,
                                                     its first result line's digest (- for none) as the tool's reader
                                                     reads the ledger (ledger_rows: a line closed as torn is not a
                                                     result line), and its status; a name that is not a look name
                                                     (_NAME) or a digest that is not 64 hex is printed "?", and such a
                                                     look never reads "holds"
    Deterministic: the same ledger at the same commit gives the same lines. "dirty" compares the working tree's bytes
    with the committed blob, byte for byte: a clone that converts line endings on checkout (core.autocrlf, a
    .gitattributes eol rule) reads dirty although nothing was changed by hand."""
    rows = ledger_rows(data, LEDGER_NAME) if report else []     # verify has read these bytes already
    head = _git(Path(repo), "rev-parse", "--verify", "HEAD^{commit}")
    commit = head.stdout.decode(errors="replace").strip() if head.returncode == 0 else ""
    if _HEX40_64.fullmatch(commit):
        committed = _frozen(Path(repo), commit, LEDGER_NAME)
        commit += "" if (committed or b"") == data else " dirty"
    else:
        commit = "unknown"
    out = [f"verify-ledger sha256={hashlib.sha256(data).hexdigest()} lines={len(data.splitlines())}",
           f"verify-commit {commit}"]
    for item in report:
        results = [r.get("digest") for r in rows if r.get("event") == "result" and r.get("opens") == item["opens"]]
        shown = (_shown(item["look"], _NAME), _shown(item["opens"], _HEX64),
                 _shown(results[0], _HEX64) if results else "-")
        status = "does not hold" if "?" in shown and item["status"] == "holds" else item["status"]
        out.append(f"verify-look look={shown[0]} opens={shown[1]} result={shown[2]} status={status}")
    return out


def _shown(value, pattern: re.Pattern) -> str:
    """`value` when it is a string that `pattern` matches whole, else "?": a hand-edited ledger line cannot put a line
    break or another field into the verify report."""
    return value if isinstance(value, str) and pattern.fullmatch(value) else "?"


def _committed(repo: Path, cache: dict, rev: str = "HEAD") -> dict:
    """{SHA-256: (path, bytes)} of every file committed under EVIDENCE_ROOT at `rev`, read through git (the committed
    blob, not the working tree: the review's HIGH 4). A look's output files and scratch ledger are committed with its
    result and found by their hash, since no line records a path (Correction 40)."""
    if rev not in cache:
        out = _git(repo, "ls-tree", "-r", "-z", "--name-only", rev, "--", EVIDENCE_ROOT)
        cache[rev] = {}
        listed = out.stdout.decode("utf-8", errors="replace") if out.returncode == 0 else ""   # never a crash in
        for rel in filter(None, listed.split("\0")):                  # verify: an unreadable name is not found
            data = _frozen(repo, rev, rel)
            if data is not None:
                cache[rev][hashlib.sha256(data).hexdigest()] = (rel, data)
    return cache[rev]


def _second_look_problems(repo: Path, rows: list, row: dict, files: dict, finished: bool) -> list[str]:
    """For every second look and replication (the review's MEDIUM: whatever its `repair` says), the freeze against
    the earlier look's as `seal open` checks it (PREREGISTRATION 11, Corrections 42 and 43): a replication differs only
    under docs/; a second look passes final.second_look_repair (the rule and generator unchanged, the blocks, the
    moved paths, the review), and its `repair` is what that gives, with, when a path is repaired and the look has a
    result (`finished`), the replay committed under EVIDENCE_ROOT: its result line the pinned one, intact, a replay of
    the first rehearsal at this freeze, with its valid line, this freeze's pins and the first look's n, and its
    output (the file its result line hashes) compared again with the first rehearsal as seal open compared it
    (final.replay_compare: leaf by leaf, the names, the directions)."""
    from . import final, stats, thresholds    # imported here: they import this module
    from .worlds import draws
    before = rows[:next(i for i, r in enumerate(rows) if r is row)]
    look, commit = str(row.get("look")), row.get("freeze_commit")
    mine = [r for r in before if r.get("event") == "open" and r.get("mechanism") == row.get("mechanism")]
    if not isinstance(commit, str) or not _HEX40_64.fullmatch(commit) or not _has(repo, commit):
        return []                             # reported with the open line's other checks
    if stats.REPLICATION.search(look):
        base = [r for r in mine if r.get("look") == stats.REPLICATION.sub("", look)]
        if not base:
            return ["a replication with no open line of the look it repeats before it"]
        try:
            moved = [p for p in final._moved(repo, base[-1]["freeze_commit"], commit)
                     if not p.startswith(final.REPLICATION_MAY_CHANGE)]
        except (Refused, KeyError) as exc:
            return [f"the replication's freeze cannot be compared with its look's ({exc})"]
        return [f"the replication's freeze differs from its look's outside docs/ ({', '.join(moved[:3])})"] if moved \
            else []
    firsts = [r for r in mine if not stats.REPLICATION.search(str(r.get("look")))]
    if not firsts:
        return ["a first look's open line records a repair"] if "repair" in row else []
    first = firsts[0]
    try:
        earlier = thresholds._result(before, first.get("digest"))
        if earlier is None:
            return ["a second look whose first look has no result line"]
        rule = _frozen(repo, commit, final.RULE_NAME) or b""
        want, fields = final.second_look_repair(repo, commit, look, first, earlier,
                                                hashlib.sha256(rule).hexdigest(),
                                                _frozen(repo, commit, PREREGISTRATION_NAME) or b"")
    except (Refused, KeyError, TypeError) as exc:
        return [f"the second look's freeze is not one seal open allows: {exc}"]
    got = row.get("repair")
    have = {k: v for k, v in got.items() if k != "replay"} if isinstance(got, dict) else None
    if have != want or (isinstance(got, dict) and "replay" in got) != bool(want):
        keys = sorted(k for k in set(want) | set(have or {}) if (have or {}).get(k) != want.get(k)) or ["replay"]
        return [f"the open line's repair is not what the freeze gives ({', '.join(keys)})"]
    if not want or not finished:
        return []
    marked = (first.get("rehearsal") or {}).get("digest")
    for rel, data in files.values():
        if not isinstance(got["replay"], str) or got["replay"].encode("ascii") not in data:
            continue
        try:
            lines = _rows(data.decode("utf-8"), rel)
        except (Refused, UnicodeDecodeError):
            continue
        at = [i for i, r in enumerate(lines) if r.get("event") == "result" and r.get("digest") == got["replay"]]
        if not at:
            continue
        result = lines[at[-1]]
        ours = [r for r in lines[:at[-1]] if r.get("event") == "valid" and r.get("replay") == marked
                and r.get("look") == first.get("look") and r.get("freeze_commit") == commit]
        if line_digest(result) != result.get("digest") or result.get("replay") != marked or result.get(
                "freeze_commit") != commit or not ours or line_digest(ours[-1]) != ours[-1].get("digest"):
            return [f"the replay's lines in {rel} are altered or are not a replay of the first rehearsal at this "
                    "freeze"]
        output = files.get(result.get("output_sha256"))     # the output the pinned replay result line hashes
        if output is None:
            return [f"no committed file under {EVIDENCE_ROOT} has the replay output's SHA-256"]
        try:                                       # the review's MEDIUM: the comparison seal open made, made again
            thresholds_sha = hashlib.sha256(_frozen(repo, commit, thresholds.NAME) or b"").hexdigest()
            n = thresholds.read(repo, commit)[0]["n"][first["look"]]
            if not final.covers(result.get("pins"), final.pins_at(repo, commit, thresholds_sha, running=False)) or \
                    result.get("n") != draws.look_sizes(n["B-mixed"], n["B-sparse"]):
                return ["the committed replay did not run at this freeze with the first look's n"]
            final.replay_compare(repo, commit, first, fields, ours[-1], result, output[1])
        except (Refused, KeyError, TypeError, ValueError) as exc:
            return [f"the committed replay does not reproduce the first rehearsal as Correction 43 allows: {exc}"]
        return []
    return [f"no committed file under {EVIDENCE_ROOT} holds the replay's result line"]


def _figures_problems(repo: Path, row: dict, result: dict, set_line: dict, output: dict, seed) -> list[str]:
    """What the look tool computed itself (the gains with `unchanged`, ID and the spreads), computed again from the
    per-instance figures the committed output stores (the review's LOW)."""
    from . import final, stats, thresholds    # imported here: they import this module
    figures = output.get("figures")
    if not isinstance(figures, dict) or set(figures) != {"differences", "applied_revisions", "identity"}:
        return ["the committed output does not store the per-instance figures the gains and ID rest on"]
    if seed is None:
        return ["the gains cannot be computed again without the look's seed"]
    try:
        worlds = dict.fromkeys(set_line.get("instances") or [])
        differences = final._differences(figures["differences"], worlds)
        ident = final._identity({k: figures[k] for k in ("applied_revisions", "identity")}, worlds)
        fixed = thresholds.read(repo, row["freeze_commit"])[0]["fixed"]
        again = final.computed(differences, ident, final._mixed(worlds), result.get("alpha"),
                               stats.bootstrap_seed(seed), fixed)
    except (ValueError, TypeError, KeyError, Refused) as exc:
        return [f"the gains and ID cannot be computed again from the committed output ({exc})"]
    problems = [f"the committed output's {name} is not what its figures give"
                for name, cond in final.encoded(again["conditions"]).items()
                if (output.get("conditions") or {}).get(name) != cond]
    if output.get("spreads") != again["spreads"]:
        problems.append("the committed output's spreads are not what its figures give")
    return problems


def _result_problems(repo: Path, rows: list, row: dict, result: dict, files: dict, seed=None) -> list[str]:
    """A result line against everything it rests on (the review's HIGH 4): exactly one valid or void line, before
    it; the committed output file with its hash, whose look, open line, word, set line and conditions are the lines';
    rule.decide run again on the output's conditions with the set line's controls and admissibility, giving the
    line's verdict (and the replication's word) and decided_by; for a look whose candidate ran without a fault, its
    gains, ID and spreads computed again from the figures the output stores (_figures_problems); and the line's pins
    equal to the hashes at the freeze."""
    from . import final, rule, stats          # imported here: they import this module
    digest, problems = row.get("digest"), []
    at = next(i for i, r in enumerate(rows) if r is result)
    sets = [(i, r) for i, r in enumerate(rows) if r.get("event") in ("valid", "void") and r.get("opens") == digest]
    if len(sets) != 1 or sets[0][0] > at:
        return problems + ["the result line does not follow exactly one valid or void line of its look"]
    set_line = sets[0][1]
    found = files.get(result.get("output_sha256"))
    if found is None:
        return problems                       # reported with the other outputs
    try:
        output = strict_json(found[1])
    except ValueError as exc:
        return problems + [f"the committed output {found[0]} is not JSON ({exc})"]
    for key, want in (("look", result.get("look")), ("opens", digest), ("word", result.get("verdict")),
                      ("set", set_line), ("conditions", result.get("conditions"))):
        if output.get(key) != want:
            problems.append(f"the committed output's {key} is not the ledger's")
    fault = (output.get("verdict") or {}).get("fault")
    if set_line.get("event") == "valid" and fault is None:
        problems += _figures_problems(repo, row, result, set_line, output, seed)

    def candidate():
        if fault is not None:
            raise ValueError(fault)
        return output.get("conditions")
    try:
        again = rule.decide(set_line.get("controls") or {}, candidate, output.get("expected") or {},
                            final.COMPARATORS, comparator_results=set_line.get("admissibility") or {})
        word = again.verdict
        if stats.REPLICATION.search(str(row.get("look"))) and word not in ("supported", "void"):
            word = final.NOT_REPLICATED
        decided = result.get("decided_by")          # in the expected conditions' order, which JSON keys do not keep
        if word != result.get("verdict") or (fault is None and (not isinstance(decided, list) or sorted(
                again.decided_by) != sorted(str(x) for x in decided))):
            problems.append(f"the rule, run again on the committed output, gives {word!r} "
                            f"({', '.join(again.decided_by)}), not the result line's {result.get('verdict')!r}")
    except (ValueError, TypeError) as exc:
        problems.append(f"the rule cannot be run again on the committed output ({exc})")
    try:
        held = _frozen(repo, row["freeze_commit"], final.thresholds.NAME) or b""
        listed = (row.get("rehearsal") or {}).get("product_files")
        if result.get("pins") != final.pins_at(repo, row["freeze_commit"], hashlib.sha256(held).hexdigest(),
                                               running=False, product=listed if isinstance(listed, dict) else {}):
            problems.append("the result line's pins are not the hashes at the freeze")
    except (Refused, KeyError) as exc:
        problems.append(f"the pins cannot be computed at the freeze ({exc})")
    return problems


def _set_of(output: bytes):
    """The valid (or void) line a look tool's output records under `set`, or None."""
    try:
        data = strict_json(output)
    except ValueError:
        return None
    return data.get("set") if isinstance(data, dict) else None


def _pinned_problems(repo: Path, row: dict, output) -> list[str]:
    """The open line's pinned product files against part (a) derived again at the freeze and part (b) as the
    committed rehearsal output records it (PREREGISTRATION 11, Correction 45)."""
    from . import pinned                      # imported here: it imports this module
    listed = (row.get("rehearsal") or {}).get("product_files")
    if not isinstance(listed, dict) or not listed:
        return ["the open line pins no product files (Correction 45)"]
    try:
        loaded = pinned.loaded(repo, row["freeze_commit"])
        # part (b) from the committed rehearsal output; before it is committed (a look without its result), the
        # list's files beyond part (a), each hashed at the freeze (the output's absence is reported with the result)
        m1 = strict_json(output[1])["product_files"]["m1"] if output is not None else sorted(set(listed) - set(loaded))
        want = {**loaded, **pinned.hashed(repo, row["freeze_commit"], m1)}
    except (Refused, ValueError, KeyError, TypeError) as exc:
        return [f"the pinned product files cannot be derived again at the freeze ({exc})"]
    if listed != dict(sorted(want.items())):
        return ["the open line's pinned product files are not part (a) derived again at the freeze joined with the "
                "M1 imports the committed rehearsal output records (Correction 45)"]
    return []


def _rehearsal_problems(repo: Path, row: dict, files: dict) -> list[str]:
    """The committed rehearsal ledger and output against the open line's `rehearsal` (Correction 21)."""
    record = row.get("rehearsal")
    if not isinstance(record, dict) or not isinstance(record.get("digest"), str):
        return ["the open line has no rehearsal record"]
    problems = []
    if record.get("output_sha256") not in files:
        problems.append(f"no committed file under {EVIDENCE_ROOT} has the rehearsal output's SHA-256")
    for rel, data in files.values():
        if record["digest"].encode("ascii") not in data:
            continue
        try:
            lines = _rows(data.decode("utf-8"), rel)
        except (Refused, UnicodeDecodeError):
            continue
        at = [i for i, r in enumerate(lines) if r.get("event") == "result" and r.get("digest") == record["digest"]
              and r.get("rehearsal") is True]
        if not at:
            continue
        result = lines[at[-1]]
        valid = [r for r in lines[:at[-1]] if r.get("event") == "valid" and r.get("look") == result.get("look")
                 and r.get("rehearsal") is True]
        if line_digest(result) != record["digest"]:
            problems.append(f"the rehearsal's result line in {rel} was altered after it was written")
        if not valid or line_digest(valid[-1]) != valid[-1].get("digest"):
            problems.append(f"the rehearsal ledger {rel} has no intact valid line before its result")
        elif (valid[-1].get("set_digest"), valid[-1].get("arm_digests")) != (record.get("set_digest"),
                                                                              record.get("arm_digests")):
            problems.append(f"the rehearsal's valid line in {rel} is not the one the open line pinned")
        elif record.get("output_sha256") in files and _set_of(files[record["output_sha256"]][1]) != valid[-1]:
            problems.append(f"the rehearsal's valid line in {rel} is not the one its pinned output records")
        if (result.get("output_sha256"), result.get("verdict")) != (record.get("output_sha256"), record.get("verdict")):
            problems.append(f"the rehearsal's result in {rel} is not the one the open line pinned")
        voids = rehearsal_voids(lines, result.get("look"), row.get("freeze_commit"))
        if voids != record.get("voids"):
            problems.append(f"the void rehearsals at the freeze in {rel} are not the ones the open line pinned")
        return problems
    return problems + [f"no committed file under {EVIDENCE_ROOT} holds the rehearsal's result line"]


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


def one_completion(rows: list, digest: str) -> tuple[dict, dict]:
    """(the open line, its completing line): exactly one of each for the look, in that order; Refused otherwise (a
    second completing line, or one before its open line, is never read: the review's MEDIUM)."""
    opens = [i for i, row in enumerate(rows) if row.get("event") == "open" and row.get("digest") == digest]
    done = [i for i, row in enumerate(rows) if row.get("event") == "complete" and row.get("opens") == digest]
    if not opens or not done:
        raise Refused(f"no completed look with open line {str(digest)[:12]}... in the ledger")
    if len(opens) != 1 or len(done) != 1 or done[0] < opens[0]:
        raise Refused(f"the look {str(digest)[:12]}... does not have exactly one open line and after it exactly one "
                      "completing line")
    return rows[opens[0]], rows[done[0]]


def seed_of(digest: str, *, repo=REPO) -> bytes:
    """The seed of a completed look, recomputed from its open line and its completing line (Refused when either is
    missing or altered, or the recorded seed is not the recomputed one)."""
    rows = read_ledger(Path(repo) / LEDGER_NAME)
    row, end = one_completion(rows, digest)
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
    o.add_argument("--rehearsal-ledger", required=True, help="the scratch ledger final.rehearse wrote at the freeze")
    o.add_argument("--rehearsal-output", required=True, help="the output file final.rehearse wrote at the freeze")
    o.add_argument("--replay-output", default=None, help="a repaired second look: the output file of the replay "
                   "(final.rehearse replay=True), whose lines are in the scratch ledger (Correction 42)")
    c = sub.add_parser("complete", help="fetch the committed round and write the completing line")
    c.add_argument("--line", required=True, help="the open line's digest, as open printed it")
    c.add_argument("--wait", type=float, default=WAIT, help=f"seconds to keep asking after the round (default {WAIT})")
    a = sub.add_parser("abandon", help="close an open line that will not be completed (it still counts as a look)")
    a.add_argument("--line", required=True, help="the open line's digest")
    a.add_argument("--note", required=True, help="why it is abandoned")
    a.add_argument("--output", default=None, help="an output already computed, whose SHA-256 the line records")
    v = sub.add_parser("verify", help="re-check every look against the relays and GitHub's record")
    for p in (o, c, a, v):
        p.add_argument("--repo", default=str(REPO), help="the repository (default: this checkout)")
    args = parser.parse_args(argv)
    try:
        if args.command == "open":
            line = open_look(look=args.look, mechanism=args.mechanism, note=args.note, repo=args.repo,
                             rehearsal_ledger=args.rehearsal_ledger, rehearsal_output=args.rehearsal_output,
                             replay_output=args.replay_output,
                             freeze=args.freeze, branch=args.branch, remote=args.remote, clock=time.time)
            print(f"Opened look {line['look']} for {line['mechanism']}.\n"
                  f"The line is written in {LEDGER_NAME} (digest {line['digest']}).\n"
                  f"It commits to drand round {line['round']}, published at {line['round_at']} UTC.\n"
                  f"Now commit the ledger alone and push it to {line['branch']} before {line['push_by']} UTC. GitHub's "
                  "record of that push is the witness; without it the look cannot be completed and still counts.\n"
                  f"After {line['round_at']} UTC: python -m neuroscifi.acceptance.mcs.seal complete --line "
                  f"{line['digest']}\n"
                  "Warning: from now until the look's result, do not update this machine's C library or numpy, or "
                  "the look will be refused and, after seven days, lost.")
        elif args.command == "complete":
            line = complete_look(args.line, repo=args.repo, wait=args.wait, sleep=time.sleep, clock=time.time)
            print(f"Completed look {line['look']}: drand round {line['round']} gave randomness {line['randomness']} "
                  f"(the same from {' and '.join(line['relays'])}).\n"
                  f"The open line was pushed at {line['witness']['timestamp']} UTC by GitHub's record.\n"
                  f"The set's seed is {line['seed']}; anyone can regenerate the set from the two ledger lines.\n"
                  "Commit and push the ledger.")
        elif args.command == "abandon":
            line = abandon_look(args.line, note=args.note, output=args.output, repo=args.repo, clock=time.time)
            print(f"Abandoned look {line['look']}. It still counts as a look. Commit and push the ledger.")
        else:
            path = Path(args.repo).resolve() / LEDGER_NAME
            data = path.read_bytes() if path.is_file() else b""
            report = verify(repo=args.repo, sleep=time.sleep, clock=time.time)
            if (path.read_bytes() if path.is_file() else b"") != data:
                raise Refused("the ledger changed while it was verified: run verify again")
            if not report:
                print("The ledger has no look.")
            for item in report:
                print(f"{_shown(item['look'], _NAME)}: {item['status']}")
                for problem in item["problems"]:
                    print(f"  - {scrub(problem)}")          # the report is committed: no personal data (scrub)
            for text in report_lines(args.repo, report, data):
                print(text)
            return 1 if any(item["problems"] for item in report) else 0
    except (Refused, ValueError, ArithmeticError, TypeError) as exc:     # every bad value is a refusal
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0


__all__ = ["Abandon", "CHAIN_HASH", "DOMAIN", "GENERATOR_NAME", "GENESIS", "HOST", "LEDGER", "LEDGER_NAME", "LOOK_NAMES_HEADING",
           "MARGIN", "PERIOD", "PREREGISTRATION_NAME", "PUSH_LEAD", "RELAYS", "Refused", "STREAM_DOMAIN",
           "abandon_look", "agreed_round", "canonical", "complete_look", "derive_seed", "earliest_round",
           "fetch_round", "freeze_check", "generator", "github_repository", "line_digest", "look_names", "open_look",
           "push_witness", "read_ledger", "rehearsal_record", "round_at", "round_time", "round_url", "scrub", "seed_encoding",
           "seed_of", "stream", "verify"]

if __name__ == "__main__":
    raise SystemExit(main())
