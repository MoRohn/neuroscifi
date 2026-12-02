"""The checks a look ledger must pass before the owner's `nsf mcs promote` may switch M1 on (docs/mcs/ARCHITECTURE.md
12.4 and 16; PREREGISTRATION 9, 11 and 12; Correction 48). It never raises on any file content and writes nothing to
the ledger, the report, the package or a database. It runs one child process (step 7) with a temporary directory for
that child's bytecode cache and home, removed on every path out, a timeout and an interruption included.

verify(ledger_path, result, *, report=None, package=None) -> {"ok", "refused", "look", "result_line",
"replication_line", "pinned_files", "report" (the report's path once known)}: `refused` is a key of REFUSED (None
when ok); line numbers count from 1 in the file. In order:

  1. The file: a regular file (a symlink to one is followed: the file's place proves nothing, its content is what is
     checked), at most MAX_BYTES, read once.
  2. The whole ledger is read as the look tool reads it (seal.read_ledger) or refused: no byte-order mark, UTF-8, each
     line one JSON object with no NaN, no infinity, no number too large to be finite and no key twice, no last line
     cut off; a line followed by the abandon (or void) line that names it as torn is skipped, exactly as the tool
     skips it. Beyond the tool's reader, and never less strict: every other line is byte for byte what the tool
     writes (json.dumps with sorted keys), no blank line, no carriage return, nothing after the last newline; every
     line's digest is the SHA-256 of its other fields; and the lines come in an order the tools can write (`_order`).
  3. The result line named by its digest: one, M1's, mode propose, verdict supported, not a rehearsal, not itself a
     replication; its look's open, complete and valid lines before it (by the order of step 2: the only result line of
     its look, and its look never abandoned).
  4. Its replication: the look named after it with the replication suffix (-R1, ...), opened after the result line,
     with its own complete, valid and result lines, M1, mode propose, verdict supported, and `replicates` naming the
     original's open line. Exactly one replication, and it must read supported: a void, not replicated, abandoned or
     unfinished replication refuses, and no later one makes up for it (PREREGISTRATION 9, Corrections 11, 22, 48).
  5. No result line for M1 anywhere in the ledger reads "harmful".
  6. The look tool's verify report (PREREGISTRATION 11, Correction 40: `seal verify`'s printed report, committed
     beside the ledger as mcs_look_<look>_verify.txt; ARCHITECTURE 16.5), by default the replication look's in the
     ledger's directory, or the file `report` names: a regular file of at most REPORT_BYTES, exactly in the form and
     order the tool prints (the "<look>: <status>" lines with their problems, then REPORT_LEDGER, REPORT_COMMIT and one
     REPORT_LOOK line per look; a report without them is an old one and refused). A report whose commit line reads
     " dirty" (the ledger it checked was not the one committed) is refused, and so is one that reads "unknown" (made
     outside a repository: it does not name the commit of the clone it was made in, so it does not tie the
     report to the committed ledger). A look line with a "?" never holds. The ledger is append-only, so the
     report binds a prefix of it: its first n lines hash as the report says and hold both result lines; the report
     lists exactly the looks opened in them, each with its open and result lines' digests; no problem under any look;
     the look and its replication read "holds". This binds promotion to the check having been run on this ledger; it
     does not authenticate the ledger: a report is a text file anyone can write.
  7. The pins: the original's `pins.product_sha256` names product files in the form the look tool writes them
     ("src/neuroscifi/<path>.py", no empty, "." or ".." part, outside acceptance/ compared case-folded), each a
     regular file inside the installed package reached through no symlink, with exactly that name (a name that differs
     only by case is refused, for case-insensitive file systems), hashing as recorded; the replication pins the same
     files with the same hashes; and the set holds every file of the package that importing ROOT loads, the
     acceptance package left out (`required`, computed at verify time in an isolated child interpreter, so a module
     added to the mechanism is required without any list to update).

What promotion trusts: the file the owner names. Every digest here is a plain SHA-256 that anyone can recompute, so
these checks find a damaged or hand-edited line, not a forged ledger written whole. Whether the ledger is the
repository's, its looks sealed by a beacon round that was public in time, its sets drawn from the committed
generator, is what `python -m neuroscifi.acceptance.mcs.seal verify` checks, run by the owner on a fresh clone before
promoting (TRUST); step 6 requires its report. The product does not import neuroscifi.acceptance (ARCHITECTURE 2);
this module re-implements the reading, and tests/mcs/test_promotion.py compares it with the look tool's reader."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import site
import stat
import subprocess
import sys
import tempfile

from . import contracts

MAX_BYTES = 16 * 1024 * 1024        # a look ledger holds a few looks of a few kilobytes each
MECHANISM = contracts.PLASTICITY_MECHANISM
CAPABILITY = contracts.PLASTICITY_CAPABILITY
MODE = "propose"                    # PREREGISTRATION 1: the claim covers mode propose only (final.MODE)
SUPPORTED, HARMFUL, VOID = "supported", "harmful", "void"
ROOT = "neuroscifi.mcs.session"     # the one pass the CLI and the arms call: the root of the mechanism's files
PACKAGE = Path(__file__).resolve().parents[1]       # the installed neuroscifi package
PREFIX = "src/neuroscifi/"          # how a pinned path names a file of the package (pinned.py)
ROOT_FILE = PREFIX + "/".join(ROOT.split(".")[1:]) + ".py"
EXCLUDED = "acceptance"             # the measurement package, never pinned
# The words a result line may read (acceptance/mcs/rule.py VERDICTS; a replication's, final.py and Correction 11)
VERDICTS = ("void", "supported", "harmful", "unsupported", "inconclusive", "not_exercised")
REPLICATION_VERDICTS = ("supported", "void", "not_replicated")
CLOSERS = ("abandon", "void")       # the lines that close a torn write (seal.CLOSERS)
# The verify report (PREREGISTRATION 11, Correction 40; ARCHITECTURE 16.5): `seal verify`'s printed output, committed
# beside the ledger as REPORT_NAME of the look; its statuses are seal.verify's ("does not hold" exactly when the look
# has a problem, "holds" exactly when a completed look has none).
REPORT_NAME = "mcs_look_{look}_verify.txt"
REPORT_BYTES = 1024 * 1024
STATUSES = ("holds", "does not hold", "abandoned (counts as a look)", "open, not completed (counts as a look)")
# The machine-readable lines the look tool prints after the others (seal.report_lines), all required, in this order:
# the ledger as read (its SHA-256 and its count of lines), the commit verified (" dirty" when the ledger read was not
# the one committed at that commit; "unknown" with no repository, read but refused), and per look, in ledger order,
# its name, its open line's digest, its first result line's digest ("-" for none) and its status; a name or digest
# the tool cannot print is "?", and that look's line then reads "does not hold" where its first line may read "holds"
# (seal._shown).
REPORT_LEDGER = re.compile(r"verify-ledger sha256=(?P<sha256>[0-9a-f]{64}) lines=(?P<lines>0|[1-9][0-9]{0,9})")
REPORT_COMMIT = re.compile(r"verify-commit (?:(?:[0-9a-f]{40}|[0-9a-f]{64})(?P<dirty> dirty)?|(?P<unknown>unknown))")
REPORT_LOOK = re.compile(r"verify-look look=(?P<look>[A-Za-z0-9][A-Za-z0-9._-]*|\?) opens=(?P<open>[0-9a-f]{64}|\?) "
                         r"result=(?P<result>[0-9a-f]{64}|-|\?) status=(?P<status>.+)")
# The child of `required` took 0.7 s here idle and at most 1.0 s with all 20 cores busy (2026-12-01): a minute leaves
# a wide margin on a slow or loaded computer. On a timeout the owner reads REFUSED["pins_unknown"].
CHILD_TIMEOUT = 60
_HEX64 = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")                 # a look name (seal._NAME)
_PATH = re.compile(r"src/neuroscifi/(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*\.py")
_BOM = "﻿"

TRUST = ("Promotion trusts the look ledger file you name. First run the look tool's check, `seal verify`, in a fresh "
         "copy of the repository and commit its report beside the ledger; promote only when it says the look and its "
         "repeat hold.")
_AGAIN = "Run `seal verify` in a fresh copy of the repository, commit its report beside the ledger, then promote."

REFUSED = {
    "capability": "Only the tuning of reading errors (mcs.plasticity.reading_error) can be promoted.",
    "file": "The look ledger could not be opened at the path you gave. Check the path: it is the file "
            "mcs_final_uses.jsonl in a fresh copy of the repository.",
    "not_regular": "The path you gave is not an ordinary file (it is a folder, a device or a pipe). Give the path of "
                   "the look ledger file itself.",
    "too_large": "The file you gave is larger than 16 MB, far larger than any look ledger, so it was not read. Check "
                 "that you gave the look ledger.",
    "damaged": "The look ledger is not exactly as the look tool writes it: a line is not one complete record, or holds "
               "a mark, a number, a repeated name or a spacing the tool never writes. Nothing is promoted from it. "
               "Use the ledger from a fresh copy of the repository, after `seal verify` passes there.",
    "interrupted": "The last line of the look ledger was cut off while it was being written. Nothing is promoted from "
                   "a ledger in that state: whoever runs the looks closes it with `seal abandon`, which records the "
                   "cut-off line, then runs `seal verify` and commits the ledger and its report.",
    "altered": "A line of the look ledger was changed after the look tool wrote it. Nothing is promoted from it. Use "
               "the ledger from a fresh copy of the repository, after `seal verify` passes there.",
    "order": "The look ledger holds lines in an order, or of a kind, that the look tools never write (for example a "
             "result before its look was started, a line written twice, or a look continued after it was closed). "
             "Nothing is promoted from it. Use the ledger from a fresh copy of the repository, after `seal verify` "
             "passes there; if it still holds such lines, ask whoever runs the looks.",
    "result": "The look ledger has no result line with the code you gave. Copy the code exactly from the look's "
              "result.",
    "rehearsal": "That result is from a rehearsal, a practice run, which never promotes.",
    "verdict": "That result does not read \"supported\" for the tuning (M1) in the mode it was tested in (propose), "
               "so it cannot promote.",
    "not_original": "That result is from the repeat of a look, not from the look itself. Give the code of the "
                    "original look's result; its repeat is found in the ledger.",
    "replication": "The look ledger has no repeat of that look started after its result. Promotion needs the look "
                   "and a later repeat that both read \"supported\".",
    "replications": "The look ledger holds more than one repeat of that look, and only one is allowed. Nothing is "
                    "promoted; ask whoever runs the looks.",
    "replication_failed": "The repeat of that look did not confirm it: it reads \"not replicated\" or \"void\". There "
                          "is only one repeat, so the tuning stays off.",
    "replication_abandoned": "The repeat of that look was abandoned, which counts as not confirmed. There is only one "
                             "repeat, so the tuning stays off.",
    "replication_pending": "The repeat of that look has not finished. Try again once its result is in the look "
                           "ledger.",
    "harmful": "A result for the tuning (M1) in the look ledger reads \"harmful\", so it cannot be promoted.",
    "report": "There is no report of the look tool's check (`seal verify`) beside the ledger for the repeat of that "
              "look. " + _AGAIN + " Promotion needs the report: it shows the check was run on this ledger, though "
              "the report alone does not prove the ledger genuine.",
    "report_given": "The report you named could not be opened. Check its path, or leave it out to use the report "
                    "beside the ledger.",
    "report_not_regular": "The report of the look tool's check is not an ordinary file (it is a folder, a device or a "
                          "pipe). " + _AGAIN,
    "report_too_large": "The report of the look tool's check is larger than 1 MB, far larger than any such report, "
                        "so it was not read. " + _AGAIN,
    "report_damaged": "The report of the look tool's check is not exactly as the look tool prints it. " + _AGAIN,
    "report_fails": "The report of the look tool's check does not say that this ledger's look and its repeat hold: "
                    "it lists a problem, misses one of them, or was made on a ledger whose lines differ from this "
                    "one. Nothing is promoted until `seal verify`, run in a fresh copy of the repository, says they "
                    "hold and its report is committed beside the ledger.",
    "report_old": "The report of the look tool's check was made by an older version of the look tool and does not "
                  "say which ledger it checked. " + _AGAIN,
    "report_dirty": "The report of the look tool's check was made on a look ledger that had not been committed, so it "
                    "does not show that the committed ledger was checked. Commit the ledger, run `seal verify` again "
                    "in a fresh copy of the repository, commit its report beside the ledger, then promote.",
    "report_no_commit": "The report of the look tool's check was made outside a copy of the repository (or where git "
                        "could not tell which version it checked), so it cannot show which version of the look ledger "
                        "was checked. Run `seal verify` again in a fresh copy of the repository, commit its report "
                        "beside the ledger, then promote.",
    "pins": "The files the look measured are not the files installed here (one is missing, changed, outside the "
            "program, or not an ordinary file). The result is about other code: a new look is needed before "
            "promotion.",
    "pins_incomplete": "The look did not record every file of the tuning installed here, so it does not show that it "
                       "measured this code. A new look is needed before promotion.",
    "pins_replication": "The repeat measured other files than the look did, so it does not confirm the same code. "
                        "Nothing is promoted.",
    "pins_unknown": "The files of the tuning installed here could not be listed on this computer (loading them failed, "
                    "or took more than a minute), so the check could not be made. Check that the program is "
                    "installed completely, then try again.",
}

# The child of `required`. The package's parent directory is never on its path: the package alone is imported from
# there, by an explicit spec whose submodule search location is the package's directory, so its submodules are found
# only in it, and every other module (the standard library, numpy) only on the standard path and the site directories.
# A directory or file planted beside the package (numpy/, json.py) is never loaded. It reports the neuroscifi modules,
# and every other module whose file is, or resolves to one, in that directory (none can be: a second guard).
CHILD = r"""
import importlib, importlib.util, json, os, sys
args = json.loads(sys.argv[1])
sys.path.extend(args["site"])
package = os.path.join(args["parent"], "neuroscifi")
spec = importlib.util.spec_from_file_location("neuroscifi", os.path.join(package, "__init__.py"),
                                              submodule_search_locations=[package])
module = importlib.util.module_from_spec(spec)
sys.modules["neuroscifi"] = module
spec.loader.exec_module(module)
importlib.import_module(args["root"])
parent = os.path.realpath(args["parent"]) + os.sep
mods, shadow = [], []
for n, m in sorted(sys.modules.items()):
    f = getattr(m, "__file__", None)
    if n == "neuroscifi" or n.startswith("neuroscifi."):
        mods.append([n, f])
    elif isinstance(f, str) and (os.path.abspath(f).startswith(parent) or os.path.realpath(f).startswith(parent)):
        shadow.append([n, f])
print(json.dumps({"modules": mods, "shadow": shadow}))
"""


# ---- the file and its lines -------------------------------------------------------------------------------------------

def _strict(text: str):
    """One JSON value as the look tool reads it (seal.strict_json), or ValueError / RecursionError."""
    if text.startswith(_BOM):
        raise ValueError("a byte-order mark")

    def pairs(items):
        keys = [k for k, _ in items]
        if len(set(keys)) != len(keys):
            raise ValueError("a key twice")
        return dict(items)

    def constant(name):
        raise ValueError(f"{name} is not JSON")

    def finite(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("not a finite number")
        return value
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite)


def _digest(row: dict) -> str:
    """SHA-256 of the canonical JSON of the line without its digest (seal.line_digest)."""
    rest = {k: v for k, v in row.items() if k != "digest"}
    return hashlib.sha256(json.dumps(rest, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                                     allow_nan=False).encode("ascii")).hexdigest()


def _closes(line: str, following: str) -> bool:
    """Whether `following` is the line that closed `line` as a torn write (seal._rows)."""
    if '"torn"' not in following:
        return False
    try:
        closer = _strict(following)
    except (ValueError, RecursionError):
        return False
    return isinstance(closer, dict) and closer.get("event") in CLOSERS and \
        closer.get("torn") == hashlib.sha256(line.encode("utf-8")).hexdigest()


def _lines(raw: bytes):
    """([(line number, row)], None) or (None, key): the ledger read as step 2 of the module docstring says."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "damaged"
    if text.startswith(_BOM) or "\r" in text:
        return None, "damaged"
    parts = text.split("\n")
    if parts[-1]:                            # a cut-off line (`seal abandon` closes it); blanks only: not the tool's
        return None, "interrupted" if parts[-1].strip() else "damaged"
    lines, rows = parts[:-1], []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            return None, "damaged"
        if number < len(lines) and _closes(line, lines[number]):
            continue                         # a torn write, closed by the line that follows it
        try:
            row = _strict(line)
            if not isinstance(row, dict) or json.dumps(row, sort_keys=True, allow_nan=False) != line:
                return None, "damaged"
            digest = row.get("digest")
            if not isinstance(digest, str) or not _HEX64.fullmatch(digest) or _digest(row) != digest:
                return None, "altered"
        except (ValueError, TypeError, RecursionError):
            return None, "damaged"
        rows.append((number, row))
    return rows, None


def _bytes(path, cap: int):
    """(the file's bytes, None) or (None, "file" | "not_regular" | "too_large"): opened once, checked as a regular
    file of at most `cap` bytes (by its size and again while read), read once."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError, TypeError):
        return None, "file"
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None, "not_regular"
        if info.st_size > cap:
            return None, "too_large"
        chunks, size = [], 0
        while True:
            chunk = os.read(fd, min(1 << 20, cap + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > cap:
                return None, "too_large"
    except OSError:
        return None, "file"
    finally:
        os.close(fd)
    return b"".join(chunks), None


def _read(path):
    """([(line number, row)], None) or (None, key): the ledger file (_bytes, MAX_BYTES), then its lines (_lines)."""
    data, refused = _bytes(path, MAX_BYTES)
    return (None, refused) if refused is not None else _lines(data)


def _report(data: bytes):
    """The look tool's verify report, exactly as `seal verify` prints it: "old" when it has none of the machine lines,
    None when it is not in the tool's form or contradicts itself, else {"looks": [{"look", "status", "problems",
    "open", "result"}], "ledger": (SHA-256, line count), "dirty": whether the commit line says " dirty",
    "unknown": whether it reads "unknown"}. In this
    order and nothing else: one line "<look>: <status>" per look in ledger order, each problem under it as
    "  - <problem>" ("does not hold" exactly when it has one, "holds" only with none); then one verify-ledger line, one
    verify-commit line and one verify-look line per look, the same looks in the same order with the same statuses,
    but that a look line with a "?" never reads "holds" (it reads "does not hold" where the first line reads "holds",
    and that is the look's status)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if text.startswith(_BOM) or "\r" in text or not text.endswith("\n"):
        return None
    lines = text[:-1].split("\n")
    cut = next((i for i, line in enumerate(lines) if line.startswith("verify-")), len(lines))
    looks = []
    for line in lines[:cut]:
        if looks and line.startswith("  - "):
            looks[-1]["problems"].append(line[4:])
            continue
        look, sep, status = line.partition(": ")
        if not sep or not (_NAME.fullmatch(look) or look == "?") or status not in STATUSES:
            return None
        looks.append({"look": look, "status": status, "problems": [], "open": None, "result": None})
    named = [item["look"] for item in looks if item["look"] != "?"]
    if not looks or len(set(named)) != len(named) or any(
            (item["status"] == "does not hold") != bool(item["problems"]) for item in looks):
        return None
    machine = lines[cut:]
    if not machine:
        return "old"
    ledger = REPORT_LEDGER.fullmatch(machine[0])
    commit = REPORT_COMMIT.fullmatch(machine[1]) if len(machine) > 1 else None
    if ledger is None or len(machine) != 2 + len(looks) or commit is None:
        return None
    for item, line in zip(looks, machine[2:]):
        m = REPORT_LOOK.fullmatch(line)
        if m is None or m["look"] != item["look"]:
            return None
        unshown = "?" in (m["look"], m["open"], m["result"])
        if m["status"] != item["status"] and not (unshown and (item["status"], m["status"]) == ("holds",
                                                                                              "does not hold")):
            return None
        if unshown and m["status"] == "holds":
            return None
        item["open"], item["result"], item["status"] = m["open"], m["result"], m["status"]
    return {"looks": looks, "ledger": (ledger["sha256"], int(ledger["lines"])), "dirty": commit["dirty"] is not None,
            "unknown": commit["unknown"] is not None}


def _prefix(data: bytes, n: int):
    """The first n lines of the ledger's bytes, each with its line end, as the look tool counts lines
    (bytes.splitlines: a last line without a newline counts); None when the file has fewer."""
    lines = data.splitlines(keepends=True)
    return b"".join(lines[:n]) if n <= len(lines) else None


def _report_holds(report: dict, rows: list, looks: dict, original: dict, repeat: dict, data: bytes) -> bool:
    """Whether the report binds to this ledger and says the look and its replication hold. The ledger is
    append-only, so the report names a prefix of it: its first n lines (n at most the file's) hash as the report
    says, and both result lines lie in them; the report lists exactly the looks opened in those lines, in order, each
    with its open line's digest and the digest of its result line in them ("-" for none); no look has a problem; the
    look and its replication read "holds". The lines after n are read by the other checks like every line."""
    sha, n = report["ledger"]
    head = _prefix(data, n)
    if head is None or hashlib.sha256(head).hexdigest() != sha:
        return False
    if any(rows[look["result"][0]][0] > n for look in (original, repeat)):
        return False
    within = [look for look in looks.values() if rows[look["at"]][0] <= n]
    if [item["look"] for item in report["looks"]] != [look["open"]["look"] for look in within]:
        return False
    for item, look in zip(report["looks"], within):
        result = look["result"][1]["digest"] if look["result"] and rows[look["result"][0]][0] <= n else "-"
        if item["problems"] or (item["open"], item["result"]) != (look["open"]["digest"], result):
            return False
    named = {item["look"]: item["status"] for item in report["looks"]}
    return named.get(original["open"]["look"]) == named.get(repeat["open"]["look"]) == "holds"


# ---- the order the tools write -----------------------------------------------------------------------------------------

def _base(look: str):
    """The name of the look a replication repeats, or None when `look` is not a replication's name."""
    m = re.fullmatch(r"(.+)-R[0-9]+", look)
    return m.group(1) if m else None


def _order(rows: list):
    """{open digest: the look} when the lines come in an order `seal open`, `complete`, `abandon` and the look tool can
    write, else None. A look is {"at": index of its open line, "open", "set", "result", "abandon": the lines (or
    None), "state"}: opened -> completed -> set (valid or void) -> result, or abandoned from any state but result.
    Each look name once; no look opened while another is neither completed nor abandoned; a replication's open line
    after its base's, of the same mechanism, and its result names that open line as `replicates` (no other line
    carries `replicates`); every line of a look names its look as the open line does; every result line in mode
    propose (final.MODE), and "void" after a void line (the tool reads no candidate after one); no rehearsal line.

    Which lines carry `rehearsal` and `replay` (seal.py, final.py): an open line carries `rehearsal`, the record of the
    rehearsal at its freeze (a dict, seal.rehearsal_record), and a second look's open line `repair`, whose `replay` is
    nested in it; a rehearsal's own lines carry `"rehearsal": true`, `freeze_commit` and, for a replay, a top-level
    `replay` (final._conduct writes them into a scratch ledger only). So in the look ledger `rehearsal` is a dict on an
    open line and absent elsewhere, and no line carries a top-level `replay`."""
    looks, names, digests, still = {}, {}, set(), None
    for at, (_, row) in enumerate(rows):
        if row["digest"] in digests or "replay" in row or ("rehearsal" in row and (
                row.get("event") != "open" or not isinstance(row["rehearsal"], dict))):
            return None
        digests.add(row["digest"])
        event, look = row.get("event"), row.get("look")
        if event == "open":
            mechanism = row.get("mechanism")
            if not isinstance(look, str) or not _NAME.fullmatch(look) or look in names or still is not None or \
                    not isinstance(mechanism, str) or not mechanism:
                return None
            base = _base(look)
            if base is not None and (base not in names or looks[names[base]]["open"].get("mechanism") != mechanism):
                return None
            names[look] = still = row["digest"]
            looks[still] = {"at": at, "open": row, "set": None, "result": None, "abandon": None, "state": "opened"}
            continue
        mine = looks.get(row.get("opens")) if isinstance(row.get("opens"), str) else None
        if mine is None or look != mine["open"]["look"]:
            return None
        state = mine["state"]
        if event == "complete" and state == "opened":
            mine["state"], still = "completed", None
        elif event in ("valid", "void") and state == "completed":
            mine["state"], mine["set"] = "set", (at, row)
        elif event == "result" and state == "set":
            base = _base(look)
            verdicts = VERDICTS if base is None else REPLICATION_VERDICTS
            if row.get("mechanism") != mine["open"]["mechanism"] or row.get("verdict") not in verdicts or \
                    row.get("mode") != MODE or (mine["set"][1].get("event") == "void" and row.get("verdict") != VOID) or (
                    row.get("replicates", None) != (None if base is None else names[base])) or (
                    base is None and "replicates" in row):
                return None
            mine["state"], mine["result"] = "result", (at, row)
        elif event == "abandon" and state in ("opened", "completed", "set"):
            mine["state"], mine["abandon"] = "abandoned", (at, row)
            if still == row["opens"]:
                still = None
        else:
            return None
    return looks


# ---- the pins ---------------------------------------------------------------------------------------------------------

def _pinned(line: dict):
    """The line's {path: SHA-256} of product files when every path is in the canonical form (module docstring, 6) and
    no two differ only by case, else None."""
    pins = line.get("pins")
    files = pins.get("product_sha256") if isinstance(pins, dict) else None
    if not isinstance(files, dict) or not files:
        return None
    folded = set()
    for rel, sha in files.items():
        if not isinstance(rel, str) or not _PATH.fullmatch(rel) or not isinstance(sha, str) or \
                not _HEX64.fullmatch(sha):
            return None
        if rel[len(PREFIX):].split("/")[0].casefold() == EXCLUDED or rel.casefold() in folded:
            return None
        folded.add(rel.casefold())
    return files


def _installed(root: Path, rel: str):
    """SHA-256 of the installed file `rel` names, or None: each part a directory entry of exactly that name, no
    symlink on the way, the last a regular file (opened without following a link, the same file as was looked at)."""
    here = str(root)
    parts = rel[len(PREFIX):].split("/")
    try:
        for i, part in enumerate(parts):
            if part not in os.listdir(here):
                return None
            here = os.path.join(here, part)
            mode = os.lstat(here).st_mode
            if not (stat.S_ISREG(mode) if i == len(parts) - 1 else stat.S_ISDIR(mode)):
                return None
        before = os.lstat(here)
        fd = os.open(here, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino):
                return None
            digest = hashlib.sha256()
            while chunk := os.read(fd, 1 << 20):
                digest.update(chunk)
            return digest.hexdigest()
        finally:
            os.close(fd)
    except OSError:
        return None


def required(package=None):
    """The set of pinned paths ("src/neuroscifi/...py") of every file of the package that importing ROOT loads, the
    acceptance package left out; None when it cannot be known. Computed in a child interpreter started isolated
    (-I -B -S, its bytecode cache in a fresh directory, so no cached file stands in for a source and nothing is
    written in the package), the package imported by its own spec from its directory (CHILD: the parent directory is
    never on the path, so nothing beside the package can stand in for numpy or a standard module), the interpreter's
    site directories after the standard library (for numpy), in an environment of a few fixed variables, at most
    CHILD_TIMEOUT seconds. The set is unknown when: the child fails or times out; a neuroscifi module was loaded with
    no .py file (a namespace package, a bytecode-only module) or from outside the package (its path or the file it
    resolves to); another package's module was loaded from the package's parent directory; or ROOT's own file is not
    in the set. The temporary directory is removed on every path out (TemporaryDirectory)."""
    try:
        root = Path(os.fsdecode(package)).resolve() if package is not None else PACKAGE
    except (TypeError, ValueError, OSError):
        return None
    with tempfile.TemporaryDirectory(prefix="mcs-promotion-") as fresh:
        args = json.dumps({"parent": str(root.parent), "root": ROOT,
                           "site": [p for p in site.getsitepackages() if os.path.isdir(p)]})
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": fresh,
               "TMPDIR": fresh}
        try:
            run = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", f"pycache_prefix={fresh}/pycache", "-c",
                                  CHILD, args], env=env, cwd=fresh, capture_output=True, timeout=CHILD_TIMEOUT)
            found = json.loads(run.stdout) if run.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
    if not isinstance(found, dict) or found.get("shadow") != [] or not isinstance(found.get("modules"), list):
        return None
    modules = found["modules"]
    inside = str(root) + os.sep
    out = set()
    for item in modules:
        file = item[1] if isinstance(item, list) and len(item) == 2 else None
        if not isinstance(file, str) or not file.endswith(".py") or not os.path.abspath(file).startswith(inside) or \
                not os.path.realpath(file).startswith(inside):
            return None
        rel = Path(os.path.abspath(file)).relative_to(root).as_posix()
        if rel.split("/")[0].casefold() != EXCLUDED:
            out.add(PREFIX + rel)
    return out if ROOT_FILE in out else None


# ---- verify -----------------------------------------------------------------------------------------------------------

def verify(ledger_path, result, *, report=None, package=None) -> dict:
    """The checks of the module docstring on the look ledger at `ledger_path` for the result line whose digest is
    `result`, with the look tool's verify report at `report` (default: REPORT_NAME of the replication look, in the
    ledger's directory), against the package at `package` (default: the installed one). Never raises."""
    out = {"ok": False, "refused": None, "look": None, "result_line": None, "replication_line": None,
           "pinned_files": None, "report": None}
    ledger, refused = _bytes(ledger_path, MAX_BYTES)
    rows, refused = (None, refused) if refused is not None else _lines(ledger)
    if refused is not None:
        return out | {"refused": refused}
    named = [k for k, (_, row) in enumerate(rows) if row.get("event") == "result" and row.get("digest") == result]
    if not isinstance(result, str) or not named:
        return out | {"refused": "result"}
    if len(named) > 1:
        return out | {"refused": "order"}
    number, line = rows[named[0]]
    out["result_line"] = number
    if line.get("rehearsal") is True or line.get("opens") is None:
        return out | {"refused": "rehearsal"}
    if line.get("mechanism") != MECHANISM or line.get("mode") != MODE or line.get("verdict") != SUPPORTED:
        return out | {"refused": "verdict"}
    if "replicates" in line or not isinstance(line.get("look"), str) or _base(line["look"]) is not None:
        return out | {"refused": "not_original"}
    looks = _order(rows)
    if looks is None:
        return out | {"refused": "order"}
    original = looks[line["opens"]]
    if original["set"] is None or original["set"][1].get("event") != "valid":
        return out | {"refused": "order"}
    out["look"] = original["open"]["look"]
    if any(row.get("event") == "result" and row.get("verdict") == HARMFUL and row.get("mechanism") in
           (MECHANISM, CAPABILITY) for _, row in rows):
        return out | {"refused": "harmful"}
    repeats = [look for look in looks.values() if _base(look["open"]["look"]) == out["look"]]
    if not repeats:
        return out | {"refused": "replication"}
    if len(repeats) > 1:
        return out | {"refused": "replications"}
    repeat = repeats[0]
    if repeat["at"] < named[0]:
        return out | {"refused": "replication"}
    if repeat["state"] == "abandoned":
        return out | {"refused": "replication_abandoned"}
    if repeat["result"] is None:
        return out | {"refused": "replication_pending"}
    at, confirming = repeat["result"]
    if confirming.get("verdict") != SUPPORTED or confirming.get("mechanism") != MECHANISM or \
            confirming.get("replicates") != line["opens"]:
        return out | {"refused": "replication_failed"}
    out["replication_line"] = rows[at][0]
    try:
        where = Path(os.fsdecode(report)) if report is not None else \
            Path(os.fsdecode(ledger_path)).parent / REPORT_NAME.format(look=repeat["open"]["look"])
    except (TypeError, ValueError):
        return out | {"refused": "report_given" if report is not None else "file"}
    out["report"] = str(where)
    data, refused = _bytes(where, REPORT_BYTES)
    if refused is not None:
        return out | {"refused": {"not_regular": "report_not_regular", "too_large": "report_too_large"}.get(
            refused, "report_given" if report is not None else "report")}
    checked = _report(data)
    if checked is None or checked == "old":
        return out | {"refused": "report_damaged" if checked is None else "report_old"}
    if checked["dirty"]:
        return out | {"refused": "report_dirty"}
    if checked["unknown"]:
        return out | {"refused": "report_no_commit"}
    if not _report_holds(checked, rows, looks, original, repeat, ledger):
        return out | {"refused": "report_fails"}
    files = _pinned(line)
    if files is None:
        return out | {"refused": "pins"}
    if _pinned(confirming) != files:
        return out | {"refused": "pins_replication"}
    try:
        root = Path(os.fsdecode(package)).resolve() if package is not None else PACKAGE
    except (TypeError, ValueError, OSError):
        return out | {"refused": "pins_unknown"}
    if any(_installed(root, rel) != sha for rel, sha in files.items()):
        return out | {"refused": "pins"}
    needed = required(root)
    if needed is None:
        return out | {"refused": "pins_unknown"}
    if needed - set(files):
        return out | {"refused": "pins_incomplete"}
    return out | {"ok": True, "pinned_files": len(files)}


__all__ = ["MAX_BYTES", "REFUSED", "ROOT", "TRUST", "required", "verify"]
