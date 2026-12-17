"""The model weights of the stack services: a pinned catalog (catalog.json) and a downloader.

The catalog names, per model folder under ~/.local/share/neuroscifi/models/, the Hugging Face repo, the full
revision, the licence and every file the servers read, with its size and sha256 (built from the reference host's
folders and cross-checked against the Hugging Face tree API of each revision). `missing()` tells, by size alone and
without reading a file, what a folder still lacks: fast enough for `nsf services`.

`download()` fetches what is missing with the standard library only: HTTPS to huggingface.co, a redirect followed
only to HTTPS on huggingface.co or hf.co (Hugging Face serves large files from its own content hosts), an honest
User-Agent (neuroscifi/<version>), no token, no telemetry. Each file is written under a temporary name (`.part`
beside it), resumed with a Range request when a partial one is there, checked against the catalog's size and sha256
and only then renamed into place. A file that does not match is deleted and the download fails; one interrupted is
kept and resumed by the next run. The folders written into must be this account's and closed to others; no link is
followed to a partial file or the lock.

An entry with "converted" (the Mac's 8-bit model file, MS-23) is made on the computer by a pinned converter from another
entry's files, never downloaded: `converted()` gives its recipe, `conversion_argv()` the converter's command, and
`check_converted()` hashes the file made and judges it against the catalog's pin (the reference conversion's size and
sha256), or, while the catalog pins none (owner decision D3's default: no reference conversion has run yet), against
the first conversion this computer recorded.

`verify()` checks the sha256 of files that are in place (weights setup did not fetch itself) and remembers each one
that matched by path, size, mtime, inode, device and ctime in a stamp under ${XDG_STATE_HOME:-~/.local/state}/
neuroscifi/ (0600, never in the models folder; read only when it is still so), so it is read once; `download()` stamps
what it fetched and checked. A file in a folder others may write to is never remembered. Every folder setup creates
here is made closed to others' writes, whatever the umask.
"""
from __future__ import annotations

from contextlib import contextmanager
import errno
import fcntl
import hashlib
import http.client
from importlib import resources
import json
import os
import shlex
from pathlib import Path
import re
import stat
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from .. import __version__

HOST = "huggingface.co"
ALLOWED_HOSTS = ("huggingface.co", "hf.co")        # and their subdomains: where a redirect may lead
USER_AGENT = f"neuroscifi/{__version__}"
CHUNK = 1 << 20
PROGRESS_EVERY = 64 << 20     # bytes between two progress events
TIMEOUT = 60.0
PART = ".part"
STAMP = "weights-verified.json"


class WeightsError(Exception):
    """A download that could not be completed; the message says why in plain words."""


def catalog() -> dict:
    """{folder: {"service", "repo", "revision", "licence", "files": [{"path", "size", "sha256"}]}}."""
    text = resources.files("neuroscifi.stack").joinpath("catalog.json").read_text(encoding="utf-8")
    return json.loads(text)["models"]


def models_root() -> Path:
    """Where deploy/vllm, deploy/memory and deploy/voice look for the weights (their env files' default)."""
    return Path.home() / ".local" / "share" / "neuroscifi" / "models"


def folders(service, only=None) -> list[str]:
    """The model folders a stack service reads (none for `search`). An entry marked "only" (a platform: "macos") is
    read by that platform's own provider alone: `only` names it, and without it the entry is left out."""
    return [folder for folder, entry in catalog().items()
            if entry["service"] == service and entry.get("only") == only]


def total_bytes(folder) -> int:
    return sum(f["size"] for f in catalog()[folder]["files"])


def missing(folder, root=None, *, base=None) -> list[dict]:
    """The catalog's files of `folder` that are not in place at their size, each with "have": the bytes a partial
    download already holds. Reads no file. `base` is the folder itself when the deploy settings put it elsewhere
    than <root>/<folder>."""
    base = Path(base) if base else Path(root or models_root()) / folder
    recipe = converted(folder)
    if recipe is not None and not files_of(folder):     # made here, and not yet: its size is the converter's to say
        return [{"path": recipe["file"], "size": recipe["expected_bytes"], "sha256": None, "have": 0}]
    out = []
    for item in files_of(folder):
        target = base / item["path"]
        try:
            if target.stat().st_size == item["size"]:
                continue
        except OSError:
            pass
        try:
            have = min((base / (item["path"] + PART)).stat().st_size, item["size"])
        except OSError:
            have = 0
        out.append({**item, "have": have})
    return out


def still_to_fetch(folder, root=None, *, base=None) -> int:
    """Bytes a download of `folder` would still fetch."""
    return sum(item["size"] - item["have"] for item in missing(folder, root, base=base))


def _allowed(url) -> bool:
    parts = urlsplit(url)
    if "@" in parts.netloc or "\\" in parts.netloc:      # a user part, or a backslash some parsers read as "/"
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


class _Redirects(HTTPRedirectHandler):
    """Follows a redirect only to HTTPS on Hugging Face's own hosts; anything else ends the download."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):
            raise WeightsError(f"the download was sent to {urlsplit(newurl).scheme}://{urlsplit(newurl).hostname}, "
                               "which is not Hugging Face over HTTPS; nothing was fetched from there")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(request, timeout):
    """The one place this package reaches the network (tests replace it)."""
    return build_opener(HTTPSHandler(), _Redirects()).open(request, timeout=timeout)


def url(entry, path) -> str:
    return f"https://{HOST}/{entry['repo']}/resolve/{entry['revision']}/{quote(path)}"


def _closed(info) -> bool:
    """Whether a folder (its stat) is this account's and closed to others' writes."""
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not stat.S_IMODE(info.st_mode) & 0o022


def _ours(folder) -> None:
    """Refuse a folder to write weights into that is not this account's or that others may write to (another account
    could swap a partial file for a link, or replace a checked file)."""
    if not _closed(os.stat(folder)):
        raise WeightsError(f"{folder} must be a folder of this account that others cannot write to; nothing was "
                           f"downloaded into it (if it is yours, close it: chmod g-w,o-w {shlex.quote(str(folder))})")


def _make_folders(folder, mode) -> None:
    """Create `folder` and every level above it that is missing, each with `mode`: a umask only takes bits away, so
    a folder made so is closed to others' writes under any umask (Path.mkdir(parents=True) makes the levels above
    with the umask's mode, 0775 under the usual 002, which `_ours` then refuses). A folder already there is left as
    it is, and checked by the caller."""
    folder = Path(folder)
    todo = []
    while not os.path.lexists(folder) and folder != folder.parent:
        todo.append(folder)
        folder = folder.parent
    for level in reversed(todo):
        try:
            os.mkdir(level, mode)
        except FileExistsError:
            pass


class Busy(WeightsError):
    """Another run holds the folder's lock (only when asked not to wait)."""


@contextmanager
def _locked(root, folder, *, wait=True):
    """One download (or conversion) of a folder at a time (two setups started at once would write the same files).
    `wait` False: Busy at once when another run holds it."""
    _make_folders(root, 0o755)
    _ours(root)
    fd = os.open(root / f".{folder}.download.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise Busy(f"another run holds the lock of {folder}") from None
        yield
    finally:
        os.close(fd)


def _hash_of(path, digest) -> None:
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)


def _range_start(response) -> int | None:
    """The first byte a 206 answer holds (its Content-Range), None when it does not say."""
    ranged = (getattr(response, "headers", None) or {}).get("Content-Range") or ""
    match = re.match(r"^\s*bytes\s+(\d+)-", ranged)
    return int(match.group(1)) if match else None


def _declared_size(response) -> int | None:
    """The whole file's size as the response states it (Content-Range of a 206, else Content-Length)."""
    headers = getattr(response, "headers", None) or {}
    ranged = headers.get("Content-Range") or ""
    if getattr(response, "status", 200) == 206 and "/" in ranged:
        total = ranged.rsplit("/", 1)[1].strip()
        return int(total) if total.isdigit() else None
    length = (headers.get("Content-Length") or "").strip()
    return int(length) if length.isdigit() else None


def _fetch(entry, item, base, *, opener, progress, done_before, total):
    target = base / item["path"]
    part = base / (item["path"] + PART)
    _make_folders(target.parent, 0o755)
    folder = target.parent
    while True:                    # every folder from the model folder down to the file's
        _ours(folder)
        if folder == base or folder == folder.parent:
            break
        folder = folder.parent
    try:
        info = os.lstat(part)
    except FileNotFoundError:
        info = None
    if info is not None and not stat.S_ISREG(info.st_mode):
        part.unlink()              # a link or anything but a plain file: removed (not followed), fetched anew
        info = None
    have = info.st_size if info is not None else 0
    if have > item["size"]:
        part.unlink()
        have = 0
    digest = hashlib.sha256()
    if have:
        _hash_of(part, digest)
    if have < item["size"]:
        request = Request(url(entry, item["path"]), headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
        if have:
            request.add_header("Range", f"bytes={have}-")
        try:
            response = opener(request, TIMEOUT)
        except HTTPError as error:
            if error.code == 416 and have:          # nothing after what we hold: it is checked below as it is
                response = None
            else:
                raise WeightsError(f"Hugging Face answered {error.code} for {item['path']} of {entry['repo']}") \
                    from None
        except (URLError, OSError, http.client.HTTPException) as error:
            raise WeightsError(f"could not reach Hugging Face for {item['path']}: "
                               f"{getattr(error, 'reason', error)}") from None
        if response is not None:
            with response:
                if have and getattr(response, "status", 200) != 206:   # the whole file again: start over
                    have, digest = 0, hashlib.sha256()
                elif have and _range_start(response) != have:
                    part.unlink(missing_ok=True)
                    raise WeightsError(f"Hugging Face answered {item['path']} from byte {_range_start(response)}, "
                                       f"not from byte {have} as asked; the partial file was deleted, run it again "
                                       "to fetch it from the start")
                flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | (os.O_APPEND if have else os.O_TRUNC)
                told = have
                declared = _declared_size(response)
                if declared is not None and declared != item["size"]:
                    part.unlink(missing_ok=True)
                    raise WeightsError(f"{item['path']} of {entry['repo']} is {declared} bytes on Hugging Face, not "
                                       f"the {item['size']} the catalog pins; nothing was kept")
                try:
                    with os.fdopen(os.open(part, flags, 0o600), "wb") as out:
                        while True:
                            chunk = response.read(CHUNK)
                            if not chunk:
                                break
                            have += len(chunk)
                            if have > item["size"]:
                                break
                            out.write(chunk)
                            digest.update(chunk)
                            if progress is not None and (have - told >= PROGRESS_EVERY or have == item["size"]):
                                told = have
                                progress({"stage": "download", "file": item["path"], "done_bytes": done_before + have,
                                          "total_bytes": total})
                        out.flush()
                        os.fsync(out.fileno())
                except OSError as error:
                    if error.errno == errno.ENOSPC:
                        raise WeightsError(f"the disk is full: {item['path']} could not be written; free some space "
                                           "and run it again to continue where it stopped") from None
                    raise WeightsError(f"the download of {item['path']} stopped ({type(error).__name__}); run it "
                                       "again to continue where it stopped") from None
                except (ValueError, http.client.HTTPException) as error:   # lost: the partial file is kept
                    raise WeightsError(f"the download of {item['path']} stopped ({type(error).__name__}); run it "
                                       "again to continue where it stopped") from None
        if have < item["size"] and response is not None:     # ended early without saying so: kept, resumed later
            raise WeightsError(f"the download of {item['path']} stopped after {have} of {item['size']} bytes; run it "
                               "again to continue where it stopped")
    if have != item["size"]:
        part.unlink(missing_ok=True)
        raise WeightsError(f"{item['path']} of {entry['repo']} is {have} bytes, not the {item['size']} the catalog "
                           "pins; deleted, nothing was kept")
    if digest.hexdigest() != item["sha256"]:
        part.unlink(missing_ok=True)
        raise WeightsError(f"{item['path']} of {entry['repo']} does not match the pinned sha256; deleted, nothing "
                           "was kept")
    os.replace(part, target)
    _remember(target, item["sha256"])


def download(folder, root=None, *, progress=None, opener=None, base=None) -> dict:
    """Fetch every missing file of `folder` (resuming partial ones), verified against the catalog, into <root>/<folder>
    or into `base` when the deploy settings name the folder.
    `progress(event)` is called with {"stage": "download", "file", "done_bytes", "total_bytes"}.
    Returns {"folder", "fetched_bytes", "files"}; raises WeightsError."""
    entry = catalog()[folder]
    if entry.get("converted"):
        raise WeightsError(f"{folder} is made on this computer by a conversion (converted()), never downloaded")
    base = Path(base) if base else Path(root or models_root()) / folder
    opener = opener or _open
    with _locked(base.parent, folder):
        todo = missing(folder, base=base)
        total = sum(item["size"] for item in todo)
        before = sum(item["have"] for item in todo)
        done = 0
        for item in todo:
            _fetch(entry, item, base, opener=opener, progress=progress, done_before=done, total=total)
            done += item["size"]
    return {"folder": folder, "fetched_bytes": total - before, "files": [item["path"] for item in todo]}


# ---- a copy put elsewhere before: moved into place (adopt) ---------------------------------------------------------

def _same_disk(a, b) -> bool:
    return os.stat(a).st_dev == os.stat(b).st_dev


def adopt(folder, old, *, base, progress=None) -> dict:
    """Move a complete copy of `folder` found at `old` (where it was put before setup could install it) to `base`,
    where the server reads it. On one disk, with nothing at `base` yet: one rename of the whole folder. Otherwise file
    by file, the files already in place at `base` kept: on one disk each is renamed; across disks each is copied beside
    its place (`.part`, 0600), checked against the catalog's sha256 while it is copied, and only then put in place and
    remembered as checked; the old copies are removed once every file is in place. The caller checks the moved files
    (verify) and the free disk of a copy. Returns {"folder", "moved_bytes", "copied"}; raises WeightsError, OSError."""
    old, base = Path(old), Path(base)
    entry = catalog()[folder]
    with _locked(base.parent, folder):
        todo = missing(folder, base=base)
        total = sum(item["size"] for item in todo)
        if not todo:
            return {"folder": folder, "moved_bytes": 0, "copied": False}
        same = _same_disk(old, base.parent)
        if same and not os.path.lexists(base):
            os.rename(old, base)               # what `mv` does on one disk: the folder itself, nothing copied
            return {"folder": folder, "moved_bytes": total, "copied": False}
        done = 0
        for item in todo:
            source, target = old / item["path"], base / item["path"]
            part = base / (item["path"] + PART)
            _make_folders(target.parent, 0o755)
            _ours(target.parent)
            if same:
                os.replace(source, target)
            else:
                digest = hashlib.sha256()
                with open(source, "rb") as src, \
                        os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600),
                                  "wb") as out:
                    for chunk in iter(lambda: src.read(CHUNK), b""):
                        out.write(chunk)
                        digest.update(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                if digest.hexdigest() != item["sha256"]:
                    part.unlink(missing_ok=True)
                    raise WeightsError(f"{item['path']} of {entry['repo']} in the old folder does not match the pinned "
                                       "sha256; it was not copied, and the old folder was left as it is")
                os.replace(part, target)
                _remember(target, item["sha256"])
            part.unlink(missing_ok=True)       # a partial download of it is no longer needed
            done += item["size"]
            if progress is not None:
                progress({"stage": "move", "file": item["path"], "done_bytes": done, "total_bytes": total})
        if not same:
            for item in todo:
                (old / item["path"]).unlink(missing_ok=True)
    for folder_now, _, _ in sorted(os.walk(old), key=lambda w: -len(w[0])):     # the folders left empty, deepest first
        try:
            os.rmdir(folder_now)
        except OSError:
            pass
    return {"folder": folder, "moved_bytes": total, "copied": not same}


# ---- the files in place: checked once (verify) ---------------------------------------------------------------------

def stamp_path() -> Path:
    """Where the files checked against the catalog are remembered: never in the models folder (whoever may write
    there could write the stamp too)."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return state / "neuroscifi" / STAMP


def _read_stamp() -> dict:
    """The stamp, read only as it is written: a regular file of this account that others can neither read nor write
    (opened without following a link), in a folder of this account that others cannot write. Anything else is no
    stamp: every file is checked again."""
    path = stamp_path()
    try:
        if not _closed(os.lstat(path.parent)):
            return {}
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return {}
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            info = os.fstat(fh.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                return {}
            data = json.loads(fh.read())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_stamp(data) -> None:
    folder = stamp_path().parent
    _make_folders(folder, 0o700)
    if not _closed(os.lstat(folder)):
        return                     # not ours, or open to others: nothing is remembered there (files are checked again)
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".weights.", suffix=".tmp")      # 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1, sort_keys=True)
        os.replace(temp, stamp_path())
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def _seen(info, sha256) -> dict:
    """What the stamp keeps of a file that matched: a file replaced since (another inode or device, or a change of
    its inode, ctime, that no one can set back) does not match it, even with its size and mtime restored."""
    return {"size": info.st_size, "mtime_ns": info.st_mtime_ns, "ino": info.st_ino, "dev": info.st_dev,
            "ctime_ns": info.st_ctime_ns, "sha256": sha256}


def _trusted(target, base) -> bool:
    """Whether every folder from the file's own up to `base` is this account's and closed to others' writes: in
    any other, a file checked once could be replaced by someone else, so it counts as never checked."""
    folder = Path(target).parent
    while True:
        try:
            if not _closed(os.stat(folder)):
                return False
        except OSError:
            return False
        if folder == base or folder == folder.parent:
            return True
        folder = folder.parent


def _remember(path, sha256, info=None) -> None:
    """Record that `path` (as it is now, or as `info` found it) matched `sha256`."""
    try:
        info = info or os.stat(path)
        data = _read_stamp()
        data[str(Path(path).absolute())] = _seen(info, sha256)
        _write_stamp(data)
    except OSError:
        pass                       # not remembered: the file is checked again next time


def _forget(path) -> None:
    data = _read_stamp()
    if data.pop(str(Path(path).absolute()), None) is not None:
        try:
            _write_stamp(data)
        except OSError:
            pass


def _unchecked(folder, base, known) -> list:
    """[(item, path, stat, trusted)]: the files of `folder` in place at their catalog size that the stamp `known`
    does not hold as they are now. A file in a folder others may write to (not `trusted`) is never held so."""
    out = []
    for item in files_of(folder):
        target = base / item["path"]
        try:
            info = os.stat(target)
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_size != item["size"]:
            continue
        trusted = _trusted(target, base)
        if trusted and known.get(str(target.absolute())) == _seen(info, item["sha256"]):
            continue
        out.append((item, target, info, trusted))
    return out


def unverified(folder, root=None, *, base=None) -> int:
    """Bytes `verify` would read now (stat only, nothing is read): the plan screen says when that check is due."""
    base = Path(base) if base else Path(root or models_root()) / folder
    return sum(item["size"] for item, _, _, _ in _unchecked(folder, base, _read_stamp()))


def verify(folder, root=None, *, base=None, progress=None, force=False) -> dict:
    """Check the sha256 of every file of `folder` that is in place at its catalog size (a missing or partial one is
    the downloader's). A file the stamp remembers as it is now (path, size, mtime, inode, device and ctime) is not
    read again unless `force`; one in a folder that is not this account's or that others may write to is read every
    time and never remembered. `progress(event)` hears {"stage": "verify", "file", "done_bytes", "total_bytes"}.
    Returns {"folder", "checked_bytes", "bad": [paths that do not match]}."""
    base = Path(base) if base else Path(root or models_root()) / folder
    todo = _unchecked(folder, base, {} if force else _read_stamp())
    total = sum(item["size"] for item, _, _, _ in todo)
    done, told, bad = 0, 0, []
    for item, target, info, trusted in todo:
        digest = hashlib.sha256()
        with open(target, "rb") as fh:
            for chunk in iter(lambda: fh.read(CHUNK), b""):
                digest.update(chunk)
                done += len(chunk)
                if progress is not None and done - told >= PROGRESS_EVERY:
                    told = done
                    progress({"stage": "verify", "file": item["path"], "done_bytes": done, "total_bytes": total})
        if digest.hexdigest() == item["sha256"]:
            if trusted:
                _remember(target, item["sha256"], info)
        else:
            bad.append(str(target))
            _forget(target)
    if progress is not None and todo:
        progress({"stage": "verify", "file": None, "done_bytes": total, "total_bytes": total})
    return {"folder": folder, "checked_bytes": total, "bad": bad}


# ---- a file made here by a conversion (the Mac's 8-bit model, MS-23) -------------------------------------------------

def converted(folder) -> dict | None:
    """The recipe of an entry made by a conversion ({"from", "file", "tool", "version", "source_sha256",
    "environment", "environment_sha256", "python", "outtype", "model_name", "expected_bytes", "kv_bytes_per_token",
    "reference", "reference_note", and "args": the converter's further options, such as the vision model's
    --mmproj), else None."""
    return catalog()[folder].get("converted")


def reference(folder) -> dict | None:
    """The catalog's pin of a converted file ({"path", "size", "sha256"}: what the reference conversion produced),
    or None while no reference conversion has been recorded (D3's default)."""
    files = catalog()[folder]["files"]
    return dict(files[0]) if converted(folder) and len(files) == 1 else None


def record_path(folder) -> Path:
    """Where this computer keeps the size and sha256 of its first conversion of `folder` while the catalog pins no
    reference (a settings file: an uninstall keeps it unless everything is removed)."""
    return Path.home() / ".config" / "neuroscifi" / "inference" / f"{folder}.conversion.json"


PINS = ("converter", "source_sha256", "environment_sha256")     # what a record is made with (L5)


def _pins_of(recipe) -> dict:
    return {"converter": recipe["version"], "source_sha256": recipe["source_sha256"],
            "environment_sha256": recipe["environment_sha256"]}


def _read_record(folder) -> dict | None:
    """The record as written, read as the stamp is: a regular file of this account that others can neither read nor
    write (opened without following a link), in a folder of this account that others cannot write, holding the
    entry's file name, a size and a sha256. Anything else is no record."""
    path = record_path(folder)
    try:
        if not _closed(os.lstat(path.parent)):
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            info = os.fstat(fh.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                return None
            data = json.loads(fh.read())
    except (OSError, ValueError, RecursionError):
        return None
    recipe = converted(folder)
    ok = isinstance(data, dict) and recipe is not None and data.get("path") == recipe["file"] and \
        isinstance(data.get("size"), int) and isinstance(data.get("sha256"), str) and \
        re.fullmatch(r"[0-9a-f]{64}", data["sha256"]) is not None
    return data if ok else None


def recorded(folder) -> dict | None:
    """This computer's record of its first conversion of `folder` ({"path", "size", "sha256", ...}), or None: none
    is there, it is not as written, or it is stale (made with another converter, source or environment)."""
    data = _read_record(folder)
    return data if data is not None and not stale_record(folder, data) else None


def stale_record(folder, data=None) -> bool:
    """Whether this computer's record was made with a converter, source or conversion environment other than the
    catalog's now (a later conversion replaces it, and is not judged by it)."""
    data = _read_record(folder) if data is None else data
    return data is not None and {k: data.get(k) for k in PINS} != _pins_of(converted(folder))


def record(folder, checked) -> None:
    """Keep `checked` (check_converted's answer for the first conversion with these pins) as this computer's record:
    0600, in a folder of this account closed to others (made 0700), written to a fresh temporary file that follows
    no link, then moved into place."""
    recipe = converted(folder)
    path = record_path(folder)
    _make_folders(path.parent, 0o700)
    if not _closed(os.lstat(path.parent)):
        raise WeightsError(f"{path.parent} must be a folder of this account that others cannot write to; the "
                           "conversion's record was not written")
    data = {"path": recipe["file"], "size": checked["size"], "sha256": checked["sha256"], **_pins_of(recipe),
            "note": "the first conversion on this computer with this converter, source and environment; the "
                    "catalog pins no reference conversion yet (owner decision D3)"}
    tmp = path.with_name(path.name + ".tmp")
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def files_of(folder) -> list[dict]:
    """The files of `folder` with the size and sha256 they must have: the catalog's; for a converted entry the
    catalog pins no reference of yet, this computer's record of its first conversion (none before it)."""
    entry = catalog()[folder]
    if entry.get("converted") and not entry["files"]:
        found = recorded(folder)
        return [{k: found[k] for k in ("path", "size", "sha256")}] if found else []
    return entry["files"]


def conversion_argv(folder, *, python, converter, source, out) -> list[str]:
    """The converter's command for `folder`: the conversion environment's `python` (-E -s: nothing of the caller's
    environment or user site; not -I, which would hide the converter's own `conversion` package beside it) runs
    `converter` (the pinned source tree's convert_hf_to_gguf.py) on the source folder, whose name must be the source
    entry's own (the converter derives metadata from the folder's name), into `out`, with the recipe's further
    options last ("args": --mmproj makes the vision model's image part, --no-mtp leaves out a head it has not)."""
    recipe = converted(folder)
    if recipe is None:
        raise ValueError(f"{folder} is not made by a conversion")
    if Path(source).name != recipe["from"]:
        raise ValueError(f"the source folder must be named {recipe['from']} (the converter reads its name)")
    return [str(python), "-E", "-s", str(converter), str(source), "--outfile", str(out), "--outtype",
            recipe["outtype"], "--model-name", recipe["model_name"], *recipe.get("args", ())]


def file_sha256(path, *, progress=None) -> tuple[int, str]:
    """(size, sha256) of a file, read once; `progress(event)` hears {"stage": "verify", "done_bytes", "total_bytes"}."""
    digest = hashlib.sha256()
    total = os.stat(path).st_size
    done = told = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)
            done += len(chunk)
            if progress is not None and done - told >= PROGRESS_EVERY:
                told = done
                progress({"stage": "verify", "file": Path(path).name, "done_bytes": done, "total_bytes": total})
    return done, digest.hexdigest()


def check_converted(folder, path, *, first=None, progress=None) -> dict:
    """Hash the converted file at `path` and judge it. {"ok", "size", "sha256", "pinned", "detail"}:
      the catalog pins a reference: ok only when size and sha256 are the pin's;
      it pins none yet (D3's default): ok when `first` (this computer's first conversion, {"size", "sha256"}) is
      None or equal; "pinned" False says the file is checked against no independent conversion."""
    size, sha256 = file_sha256(path, progress=progress)
    pin = reference(folder)
    out = {"size": size, "sha256": sha256, "pinned": pin is not None}
    if pin is not None:
        same = (size, sha256) == (pin["size"], pin["sha256"])
        return {**out, "ok": same, "detail": "the converted file is the reference conversion's (size and sha256)"
                if same else "the converted file is not the reference conversion's: its size or sha256 differs from "
                             "the catalog's pin, so it is not used"}
    if first is None:
        return {**out, "ok": True, "detail": "the catalog pins no reference conversion yet: this is the first "
                                             "conversion on this computer, and its size and sha256 become its record"}
    same = (size, sha256) == (first.get("size"), first.get("sha256"))
    return {**out, "ok": same, "detail": "the converted file is the one this computer's first conversion made"
            if same else "the converted file differs from the one this computer's first conversion made with the "
                         "same converter, source and environment (its size or sha256): it is not used"}
