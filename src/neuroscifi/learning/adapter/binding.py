"""An adapter file bound to the individual's database by its sha256 and its base model's (spec section 9; ADR-121 item 4).

An adapter is a file of low-rank matrices (safetensors) for one base model. The individual's database names the
version in force: a candidate of destination `adapter` whose payload is {"sha256": the adapter file's, "base_sha256":
the base model's}, written through learning/record.py like every candidate, and made active only by a harness world's
simulated owner (record.activate refuses the owner's adoption of an adapter). select() is the one reader:

  - the setting `adapter` off (learning/config.py, the default), or no active candidate, or an active candidate of
    another destination: None, the base model alone;
  - otherwise the file in the adapters' folder whose sha256 is the payload's; refused (Refused, a plain sentence)
    when no file has it, when the base model on disk has another sha256, or when the file's own record of its base
    (the safetensors header's metadata, read without torch) names another.

Rolling back is record.rollback: no candidate is then active and select() gives None. Nothing here loads a weight.

The base model's sha256 is computed over its weight files (every *.safetensors at the top of its folder): the sha256
of the lines "<file name> <file sha256>\\n", sorted by name. A file's sha256 is kept in a small JSON cache by path,
size and modification time, so the 1.2 GB model is read once; the cache lives in a writable folder of the caller's
(never the model's folder, which is mounted read-only and is also the memory service's).

Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
from pathlib import Path

from ...instance.errors import Conflict
from .. import config, record

SUFFIX = ".safetensors"
_CHUNK = 1 << 22


class Refused(Conflict):
    """The active adapter cannot be used: its file, its base model or its own record of its base does not match."""


class HashCache:
    """sha256 of files, kept by (path, size, modification time) in a JSON file; `path` None keeps it in memory."""

    def __init__(self, path: Path | None = None):
        self.path = None if path is None else Path(path)
        self.rows = {}
        if self.path is not None and self.path.exists():
            try:
                loaded = json.loads(self.path.read_text())
                self.rows = loaded if isinstance(loaded, dict) else {}
            except ValueError:
                self.rows = {}
        self.computed = 0               # how many files were read (not found in the cache)

    def sha256(self, file: Path) -> str:
        file = Path(file)
        st = file.stat()
        key = str(file.resolve())
        row = self.rows.get(key)
        if isinstance(row, dict) and row.get("size") == st.st_size and row.get("mtime_ns") == st.st_mtime_ns:
            return row["sha256"]
        digest = hashlib.sha256()
        with file.open("rb") as f:
            while chunk := f.read(_CHUNK):
                digest.update(chunk)
        self.rows[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": digest.hexdigest()}
        self.computed += 1
        if self.path is not None:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.rows, sort_keys=True))
            os.replace(tmp, self.path)
        return self.rows[key]["sha256"]


def base_sha256(model_dir: Path, cache: HashCache) -> str:
    """The base model's sha256 over its weight files (module docstring)."""
    files = sorted(p for p in Path(model_dir).glob(f"*{SUFFIX}") if p.is_file())
    if not files:
        raise Refused(f"no weight file ({SUFFIX}) in the base model's folder")
    lines = "".join(f"{p.name} {cache.sha256(p)}\n" for p in files)
    return hashlib.sha256(lines.encode()).hexdigest()


def header(path: Path) -> dict:
    """A safetensors file's header (its tensors' names, shapes and the `__metadata__` strings), read without torch."""
    with Path(path).open("rb") as f:
        size = f.read(8)
        if len(size) != 8:
            raise Refused(f"{Path(path).name} is not a safetensors file")
        (n,) = struct.unpack("<Q", size)
        if n > 100_000_000:
            raise Refused(f"{Path(path).name} is not a safetensors file")
        try:
            out = json.loads(f.read(n))
        except ValueError:
            raise Refused(f"{Path(path).name} is not a safetensors file") from None
    if not isinstance(out, dict):
        raise Refused(f"{Path(path).name} is not a safetensors file")
    return out


def payload(adapter: Path, model_dir: Path, cache: HashCache) -> dict:
    """The candidate payload that binds `adapter` to its base model."""
    return {"sha256": cache.sha256(adapter), "base_sha256": base_sha256(model_dir, cache)}


def bind(db, gap_id: str, adapter: Path, model_dir: Path, cache: HashCache, now: float, *, parent_id=None) -> str:
    """Propose `adapter` as a candidate of destination `adapter` for `gap_id`; returns the candidate's id."""
    return record.propose(db, gap_id, destination="adapter", payload=payload(adapter, model_dir, cache), now=now,
                          parent_id=parent_id)


def select(db, adapters: Path, model_dir: Path, cache: HashCache) -> Path | None:
    """The adapter file the individual's database puts in force, or None for the base model alone (module
    docstring). Refused when the active adapter's binding does not hold."""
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
    files = {cache.sha256(p): p for p in sorted(Path(adapters).glob(f"*{SUFFIX}")) if p.is_file()}
    path = files.get(want["sha256"])
    if path is None:
        raise Refused("no adapter file here has the sha256 the active candidate names")
    if base_sha256(model_dir, cache) != want["base_sha256"]:
        raise Refused("the base model on disk is not the one the active adapter was trained on")
    if header(path).get("__metadata__", {}).get("base_sha256") != want["base_sha256"]:
        raise Refused("the adapter file records another base model than the active candidate names")
    return path
