"""An adapter file bound to the individual's database by its sha256 and its base model's (spec section 9; ADR-121 item 4).

An adapter is a file of low-rank matrices (safetensors) for one base model. The individual's database names the
version in force: a candidate of destination `adapter` whose payload is {"sha256": the adapter file's, "base_sha256":
the base model's}, written through learning/record.py like every candidate, and made active only by a harness world's
simulated owner (record.activate refuses the owner's adoption of an adapter). select() is the one reader:

  - the setting `adapter` off (learning/config.py, the default), or no active candidate, or an active candidate of
    another destination: None, the base model alone;
  - otherwise a Selected: the BYTES of the file in the adapters' folder whose sha256 is the payload's, read once,
    hashed, checked, and handed on as they are, so that what is loaded (lora.load takes these bytes) is exactly what
    was hashed: no file is opened again between the check and the load. Refused (a plain sentence) when no file has
    the sha256, when the base model on disk has another sha256, or when the file's own record of its base (the
    safetensors header's metadata, read without torch) names another.

An adapter file is hashed from its bytes every time it is read; no cache is trusted for it, so a file edited in place
with its modification time put back is refused like any other file with another sha256.

Rolling back is record.rollback: no candidate is then active and select() gives None. Nothing here loads a weight.

The base model's sha256 is computed over its weight files (every *.safetensors at the top of its folder): the sha256
of the lines "<file name> <file sha256>\\n", sorted by name. The base model is the one file kept in a cache (by path,
size and modification time; BaseHashes): it is mounted read-only and is 1.2 GB. The cache is held in memory only
(one hash per process, measured 0.6 s on the reference host); it is never written to, or read from, a file, so
nothing in the writable scratch folder the container sees can make an altered base model pass.

Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

from ...instance.errors import Conflict
from .. import config, record

SUFFIX = ".safetensors"
_CHUNK = 1 << 22
_HEADER_MAX = 100_000_000


class Refused(Conflict):
    """The active adapter cannot be used: its file, its base model or its own record of its base does not match."""


@dataclass(frozen=True)
class Selected:
    """The adapter in force: its file's name, the sha256 of `data`, and `data`, the bytes to load."""

    name: str
    sha256: str
    data: bytes


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


class BaseHashes:
    """sha256 of the base model's weight files, kept in memory by (path, size, modification time)."""

    def __init__(self):
        self.rows = {}
        self.computed = 0               # how many files were read (not found in the cache)

    def sha256(self, file: Path) -> str:
        file = Path(file)
        st = file.stat()
        key = (str(file.resolve()), st.st_size, st.st_mtime_ns)
        if key not in self.rows:
            self.rows[key] = file_sha256(file)
            self.computed += 1
        return self.rows[key]


def base_sha256(model_dir: Path, cache: BaseHashes) -> str:
    """The base model's sha256 over its weight files (module docstring)."""
    files = sorted(p for p in Path(model_dir).glob(f"*{SUFFIX}") if p.is_file())
    if not files:
        raise Refused(f"no weight file ({SUFFIX}) in the base model's folder")
    lines = "".join(f"{p.name} {cache.sha256(p)}\n" for p in files)
    return hashlib.sha256(lines.encode()).hexdigest()


def parse_header(data: bytes, name: str = "the adapter") -> dict:
    """A safetensors file's header (its tensors' names, shapes and the `__metadata__` strings), from its bytes."""
    if len(data) < 8:
        raise Refused(f"{name} is not a safetensors file")
    (n,) = struct.unpack("<Q", data[:8])
    if n > _HEADER_MAX or 8 + n > len(data):
        raise Refused(f"{name} is not a safetensors file")
    try:
        out = json.loads(data[8:8 + n])
    except ValueError:
        raise Refused(f"{name} is not a safetensors file") from None
    if not isinstance(out, dict):
        raise Refused(f"{name} is not a safetensors file")
    return out


def header(path: Path) -> dict:
    """The header of the safetensors file at `path`."""
    return parse_header(Path(path).read_bytes(), Path(path).name)


def payload(adapter: Path, model_dir: Path, cache: BaseHashes) -> dict:
    """The candidate payload that binds `adapter` to its base model."""
    return {"sha256": file_sha256(adapter), "base_sha256": base_sha256(model_dir, cache)}


def bind(db, gap_id: str, adapter: Path, model_dir: Path, cache: BaseHashes, now: float, *, parent_id=None) -> str:
    """Propose `adapter` as a candidate of destination `adapter` for `gap_id`; returns the candidate's id."""
    return record.propose(db, gap_id, destination="adapter", payload=payload(adapter, model_dir, cache), now=now,
                          parent_id=parent_id)


def select(db, adapters: Path, model_dir: Path, cache: BaseHashes) -> Selected | None:
    """The adapter the individual's database puts in force, as the bytes to load, or None for the base model alone
    (module docstring). Refused when the active adapter's binding does not hold."""
    if not config.load(db).config.adapter:
        return None
    active = record.active(db)
    if active is None:
        return None
    destination, text = db.execute("SELECT destination, payload FROM learning_candidates WHERE id=?",
                                    (active,)).fetchone()
    if destination != "adapter":
        return None
    want = json.loads(text) if text else {}
    if not isinstance(want, dict) or not {"sha256", "base_sha256"} <= set(want):
        raise Refused("the active adapter names no file and no base model")
    found = None
    for path in sorted(Path(adapters).glob(f"*{SUFFIX}")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == want["sha256"]:
            found = Selected(path.name, want["sha256"], data)
            break
    if found is None:
        raise Refused("no adapter file here has the sha256 the active candidate names")
    if base_sha256(model_dir, cache) != want["base_sha256"]:
        raise Refused("the base model on disk is not the one the active adapter was trained on")
    if parse_header(found.data, found.name).get("__metadata__", {}).get("base_sha256") != want["base_sha256"]:
        raise Refused("the adapter file records another base model than the active candidate names")
    return found
