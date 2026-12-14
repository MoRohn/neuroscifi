"""Owner edits kept, stale previews refused (spec-v1 section 5, N-g; brief section 7B): writing what the production
pipeline made (artifacts/produce.py, a `made` artifact) into a file of the owner's folder, and revising it later.

Where each thing lives. Generated material: the made artifact (origin `made`, never evidence: ADR-071) in the
artifact store (`<stem>.artifacts.sqlite`), and its placement there (`placements`: the path, the artifact, the
digest written). Source evidence: the owner's input files in the folder, and the `given` artifacts the production
kept from them (the made artifact's `derived_from` links). A placement is the generated base of the next revision: it
is never read as evidence and never written into the folder beside the file.

- `preview(db, artifact_id, destination, inputs=())`: what writing the artifact at `destination` would do, without
  writing: a new file; nothing (the same bytes are there); a revision of a file written here before, as a three-way
  merge (by line, and by markup tag in made HTML or SVG) of (the generated base kept at the earlier write, the file as it is now, the new generation): the owner's
  edits that do not overlap the generation's changes are kept; an overlap is a conflict, shown with both versions,
  and nothing may be written. A file not written here before is never overwritten (owner edits could not be told from
  it). The preview carries the SHA-256 of each input file and of the destination as they are now, whether each input
  is one the artifact was made from, and a unified diff; it is kept (one per artifact) for `write`.
- `write(db, artifact_id, destination, inputs=())`: the preview's result, only when a live grant of the owner lets
  files be written in the destination's folder (a `files` grant of this machine whose folder holds the destination,
  up to a persistent write or more: brief 7B; the check is here, in code) and every input and the destination still
  have the preview's digests; otherwise refused in plain words (no grant), or with what changed and a new preview.
  The bytes go to a temporary file in the same folder (one name per destination, so a file left by a write cut off
  is removed by the next write; one write at a time per folder, _folder, so never a live one), are synced, then
  replace the destination at once (os.replace): no other file of the folder changes. The folder is opened once and
  never through a link, and every step goes through that one descriptor (v1 F3). Then the file is read back by a separate open of the path (never the bytes in memory): its
  digest must be the result's, and every owner edit kept must be in it. A write interrupted after the replace (the
  placement not recorded) is found on the next `write`: the destination then holds exactly the preview's result, so
  it is read back and recorded, never written twice.

Text is UTF-8; a file that is not is revised only when one side did not change (the owner's file is the base, or
the new generation is the base). No model is called; nothing here reads the network.
"""
from __future__ import annotations

from contextlib import contextmanager
import difflib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from . import store
from .types import Refused

PARTIAL = ".nsf-partial-"
DIFF_LINES = 400


class WriteRefused(Refused):
    """A write that was not made; `rule` names why (no_grant, changed_since_preview, overlap, no_base, no_preview,
    stale_input, not_a_file, read_back) and `detail` carries what the owner is shown."""

    def __init__(self, message, *, rule, detail=None):
        super().__init__(message, rule=rule)
        self.detail = detail or {}


def _granted(db, path: Path, now: float) -> bool:
    """Whether a live `files` grant of this machine covers `path` up to a persistent write (module doc)."""
    from ..nervous import authority, record
    if not record.present(db, "nervous_grants"):
        return False
    return any(g.live(now) and g.scope_kind == "path_prefix" and g.risk_max in authority.RANK
               and authority.rank(g.risk_max) >= authority.rank("persistent")
               and authority.path_within(str(path), g.scope_value)
               for g in authority.load(db, environment="files", device="home"))


def _destination(destination) -> Path:
    """The destination with its folder resolved once (links followed), its last name kept: the one path the grant is
    checked on, the preview kept for and the write made to (v1 F1). A last name that is a link is refused where it is
    read (_read: never through a link)."""
    given = Path(os.path.abspath(destination))
    return Path(os.path.realpath(given.parent)) / given.name


def _partial(path: Path) -> Path:
    """The temporary file of a write to `path`: one name per destination (module doc)."""
    return path.with_name(PARTIAL + hashlib.sha256(path.name.encode("utf-8", "surrogateescape")).hexdigest()[:16])


@contextmanager
def _folder(folder: Path):
    """The folder opened once, one component at a time from the root and never through a link (O_NOFOLLOW at every
    step, v1 F3), with an exclusive advisory lock on it (flock of the directory: no file is added). The write's create,
    mode, replace and read-back all go through this descriptor (dir_fd), so a folder higher up swapped for a link after
    the grant check cannot send them elsewhere; a component that is a link refuses the write. The lock is held by a
    write from removing a temporary file left by a cut-off write to its replace, so two writes at once, from two
    processes or two threads, never remove each other's temporary file; the second then finds the first's result.
    Released when the write ends, also when its process dies."""
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in folder.parts[1:]:
            try:
                inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            except OSError as error:
                raise WriteRefused(f"{folder} cannot be opened without following a link ({type(error).__name__}): it "
                                   "changed since it was checked, so nothing was written", rule="not_a_file") from None
            os.close(fd)
            fd = inner
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def _sha(data: bytes | None) -> str | None:
    return None if data is None else hashlib.sha256(data).hexdigest()


def _read(path: Path, folder: int | None = None) -> bytes | None:
    """The bytes of a regular file at `path` (never through a link), or None when there is none; with `folder` (a
    descriptor of _folder) the file of that name in that folder."""
    try:
        fd = os.open(path.name if folder is not None else path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=folder)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise WriteRefused(f"{path} cannot be read as a file ({type(error).__name__})", rule="not_a_file") from None
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise WriteRefused(f"{path} is not a regular file", rule="not_a_file")
        return handle.read()


# ---- the three-way merge ---------------------------------------------------------------------------------------------

def _changes(a: list, b: list) -> list:
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(i1, i2, b[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def _apply(base: list, start: int, end: int, changes) -> list:
    out, pos = [], start
    for s, e, lines in changes:
        out += base[pos:s] + list(lines)
        pos = e
    return out + base[pos:end]


def units(text: str) -> list:
    """The pieces a merge compares: each ends after a line break or after a markup tag's `>`, so that two edits on one
    long line of made HTML or SVG (a table caption and a cell) are told apart; plain text is cut into its lines."""
    return [u for u in re.split(r"(?<=[\n>])", text) if u]


def merge3(base: str, owner: str, generated: str) -> tuple[str | None, list, list]:
    """(the merged text, [], the owner's kept edits) or (None, the conflicts, []). An edit is a change of a run of the
    base's pieces (`units`); the owner's and the generation's changes that overlap or touch the same pieces conflict
    unless they are the same (each conflict: the base's piece range, the base's text, the owner's and the
    generation's)."""
    b, o, g = (units(x) for x in (base, owner, generated))
    events = sorted([(s, e, lines, "owner") for s, e, lines in _changes(b, o)]
                    + [(s, e, lines, "generated") for s, e, lines in _changes(b, g)], key=lambda x: (x[0], x[1]))
    out, conflicts, kept, pos, k = [], [], [], 0, 0
    while k < len(events):
        start, end = events[k][0], events[k][1]
        group = [events[k]]
        k += 1
        while k < len(events) and events[k][0] <= end:
            end = max(end, events[k][1])
            group.append(events[k])
            k += 1
        out += b[pos:start]
        mine = [x[:3] for x in group if x[3] == "owner"]
        theirs = [x[:3] for x in group if x[3] == "generated"]
        ours, new = _apply(b, start, end, mine), _apply(b, start, end, theirs)
        if mine and theirs and ours != new:
            conflicts.append({"lines": [start + 1, end], "base": "".join(b[start:end]), "owner": "".join(ours),
                              "generated": "".join(new)})
        if mine and ours != b[start:end]:
            kept += ["".join(lines) for _s, _e, lines in mine if lines]
        out += ours if mine else new
        pos = end
    out += b[pos:]
    return (None, conflicts, []) if conflicts else ("".join(out), [], kept)


# ---- placements and previews (the artifact store's sidecar) ----------------------------------------------------------

def _side(db):
    return store._sidecar(db)


def placed(db, path: Path) -> dict | None:
    """The placement of `path` ({"artifact_id", "sha256"}), or None when nothing was written there by `write`."""
    with _side(db) as side:
        row = side.call(lambda c: c.execute("SELECT artifact_id, sha256 FROM placements WHERE path=?",
                                            (str(path),)).fetchone())
    return {"artifact_id": row[0], "sha256": row[1]} if row else None


def _place(db, path: Path, artifact_id: str, sha: str, now: float) -> None:
    with _side(db) as side:
        side.call(lambda c: c.execute("INSERT OR REPLACE INTO placements(path, artifact_id, sha256, placed_at) "
                                      "VALUES(?,?,?,?)", (str(path), artifact_id, sha, now)))
        side.call(lambda c: c.execute("DELETE FROM previews WHERE artifact_id=?", (artifact_id,)))


def _keep_preview(db, artifact_id: str, body: dict, now: float) -> None:
    with _side(db) as side:
        side.call(lambda c: c.execute("INSERT OR REPLACE INTO previews(artifact_id, body, made_at) VALUES(?,?,?)",
                                      (artifact_id, json.dumps(body, sort_keys=True), now)))


def _kept_preview(db, artifact_id: str) -> dict | None:
    with _side(db) as side:
        row = side.call(lambda c: c.execute("SELECT body FROM previews WHERE artifact_id=?",
                                            (artifact_id,)).fetchone())
    return json.loads(row[0]) if row else None


def kept(db, artifact_id: str) -> dict | None:
    """The kept preview of the artifact (None when there is none), read without writing, with `changed`: the inputs
    and the destination whose bytes are no longer the preview's (write would refuse them), so a page says the preview
    is stale (V1 P-d)."""
    shown = _kept_preview(db, artifact_id)
    if shown is None:
        return None
    changed = sorted(p for p, sha in shown["inputs"].items() if _sha(_read(Path(p))) != sha)
    if _sha(_read(Path(shown["path"]))) != shown["destination"]:
        changed.append(shown["path"])
    return shown | {"changed": changed}


def _sources(db, artifact_id: str) -> set:
    """The SHA-256 of every artifact the made one was made from (its `derived_from` links)."""
    return {s for (s,) in db.execute("SELECT a.sha256 FROM artifact_links l JOIN artifacts a ON a.id = l.dst_id WHERE "
                                     "l.src=? AND l.relation='derived_from'", (artifact_id,))}


# ---- preview and write -----------------------------------------------------------------------------------------------

def preview(db, artifact_id: str, destination, inputs=(), *, now=None) -> dict:
    """What writing the made artifact at `destination` would do (module doc); kept for `write`."""
    now = store._now(now)
    record = store.get(db, artifact_id)
    if record.origin != "made":
        raise WriteRefused("only something the system made is written this way", rule="not_made")
    path = _destination(destination)
    if not path.parent.is_dir():
        raise WriteRefused("the destination's folder does not exist", rule="not_a_file")
    new = store.read_bytes(db, artifact_id, now=now)
    current = _read(path)
    made_from = _sources(db, artifact_id)
    digests = {str(Path(os.path.abspath(p))): _sha(_read(Path(os.path.abspath(p)))) for p in inputs}
    stale = sorted(p for p, sha in digests.items() if made_from and sha not in made_from)
    base_row = placed(db, path)
    out = {"artifact_id": artifact_id, "path": str(path), "inputs": digests, "destination": _sha(current),
           "base": base_row["artifact_id"] if base_row else None, "stale_inputs": stale, "conflicts": [],
           "kept": [], "result": None, "action": None, "diff": ""}
    result = None
    if current is None:
        out["action"], result = "new", new
    elif current == new:
        out["action"], result = "same", new
    elif base_row is None:
        out["action"] = "no_base"
    else:
        base = store.read_bytes(db, base_row["artifact_id"], now=now)
        if current == base:
            out["action"], result = "replace", new
        elif new == base:
            out["action"], result = "keep", current
        else:
            try:
                merged, conflicts, kept = merge3(base.decode("utf-8"), current.decode("utf-8"), new.decode("utf-8"))
            except UnicodeDecodeError:
                merged, conflicts, kept = None, [{"lines": None, "base": None, "owner": None,
                                                  "generated": None}], []
            out["conflicts"], out["kept"] = conflicts, kept
            out["action"] = "merge" if merged is not None else "overlap"
            result = merged.encode("utf-8") if merged is not None else None
    out["result"] = _sha(result)
    if result is not None:
        try:
            before = (current or b"").decode("utf-8").splitlines(keepends=True)
            after = result.decode("utf-8").splitlines(keepends=True)
            out["diff"] = "".join(list(difflib.unified_diff(before, after, path.name + " (now)",
                                                            path.name + " (after)"))[:DIFF_LINES])
        except UnicodeDecodeError:
            out["diff"] = f"binary: {len(current or b'')} bytes become {len(result)} bytes"
    out["writable"] = result is not None and not stale and out["action"] != "same"
    _keep_preview(db, artifact_id, out, now)
    return out


def write(db, artifact_id: str, destination, inputs=(), *, now=None) -> dict:
    """Write the kept preview's result (module doc). Returns {"status": "written", "path", "sha256", "action",
    "kept", "already"}; WriteRefused otherwise (a changed input or destination carries a new preview)."""
    now = store._now(now)
    path = _destination(destination)
    shown = _kept_preview(db, artifact_id)
    if shown is None or shown["path"] != str(path):
        raise WriteRefused("there is no preview of this write: preview it first", rule="no_preview")
    if not _granted(db, path, now):
        raise WriteRefused(f"no live grant lets your Neuro agent write files in {path.parent}, so nothing was "
                           f"written; to allow it: nsf nervous grant files {path.parent} --up-to persistent",
                           rule="no_grant", detail={"folder": str(path.parent)})
    with _folder(path.parent) as folder:      # one write at a time per folder: never another's temporary file
        temp = _partial(path).name
        _unlink(temp, folder)               # left by a write cut off before it replaced the destination
        digests = {str(Path(os.path.abspath(p))): _sha(_read(Path(os.path.abspath(p)))) for p in inputs}
        current = _read(path, folder)
        if shown["result"] is not None and _sha(current) == shown["result"] and _sha(current) != shown["destination"]:
            return _confirmed(db, artifact_id, path, shown, now, already=True, folder=folder)   # it had landed
        changed = sorted(p for p in set(digests) | set(shown["inputs"]) if digests.get(p) != shown["inputs"].get(p))
        if _sha(current) != shown["destination"]:
            changed.append(str(path))
        if changed:
            raise WriteRefused("changed since the preview, so nothing was written: " + ", ".join(changed),
                               rule="changed_since_preview",
                               detail={"changed": changed, "preview": preview(db, artifact_id, path, inputs, now=now)})
        if shown["action"] == "overlap":
            raise WriteRefused("your edits and the new version change the same lines, so nothing was written",
                               rule="overlap", detail={"conflicts": shown["conflicts"]})
        if shown["action"] == "no_base":
            raise WriteRefused("this file was not written here before, so your edits cannot be told from it; nothing "
                               "was written", rule="no_base")
        if shown["stale_inputs"]:
            raise WriteRefused("an input is not the one this was made from; make it again first",
                               rule="stale_input", detail={"inputs": shown["stale_inputs"]})
        if shown["action"] == "same":
            return _confirmed(db, artifact_id, path, shown, now, already=True, folder=folder)
        data = _result_bytes(db, artifact_id, shown, current, now)
        mode = os.stat(path.name, dir_fd=folder, follow_symlinks=False).st_mode & 0o777 if current is not None \
            else 0o600
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode,
                         dir_fd=folder)
            with os.fdopen(fd, "wb") as out:
                out.write(data)
                out.flush()
                os.fchmod(out.fileno(), mode)       # the file just made, by its descriptor: never through a link
                os.fsync(out.fileno())
            os.replace(temp, path.name, src_dir_fd=folder, dst_dir_fd=folder)
        finally:
            _unlink(temp, folder)
        return _confirmed(db, artifact_id, path, shown, now, already=False, folder=folder)


def _unlink(name: str, folder: int) -> None:
    try:
        os.unlink(name, dir_fd=folder)
    except FileNotFoundError:
        pass


def _result_bytes(db, artifact_id: str, shown: dict, current: bytes | None, now) -> bytes:
    """The bytes the preview's result names, made again from the same three inputs (their digests unchanged)."""
    new = store.read_bytes(db, artifact_id, now=now)
    if shown["action"] in ("new", "replace"):
        data = new
    elif shown["action"] == "keep":
        data = current
    else:
        base = store.read_bytes(db, shown["base"], now=now)
        data = merge3(base.decode("utf-8"), current.decode("utf-8"), new.decode("utf-8"))[0].encode("utf-8")
    if _sha(data) != shown["result"]:
        raise WriteRefused("the result is not the one previewed; nothing was written", rule="changed_since_preview")
    return data


def _confirmed(db, artifact_id: str, path: Path, shown: dict, now: float, *, already: bool, folder: int) -> dict:
    """The independent read-back (a separate open of the file, in the folder written to), then the placement
    recorded."""
    back = _read(path, folder)
    text = back.decode("utf-8", errors="replace") if back is not None else ""
    if _sha(back) != shown["result"] or any(edit not in text for edit in shown["kept"]):
        raise WriteRefused("the file read back is not what was written", rule="read_back")
    _place(db, path, artifact_id, shown["result"], now)
    from ..instance import store as instance_store
    with instance_store.write(db):
        store._event(db, artifact_id, "exported", now, sha=shown["result"], size=len(back),
                     kind="revise:" + shown["action"])     # what kind of write: What changed? reads it (v1 F3)
    return {"status": "written", "path": str(path), "sha256": shown["result"], "action": shown["action"],
            "kept": len(shown["kept"]), "already": already}


__all__ = ["PARTIAL", "WriteRefused", "merge3", "placed", "preview", "write"]
