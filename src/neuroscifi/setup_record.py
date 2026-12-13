"""The setup record: where `nsf setup` writes its choices (setup_cli._write_record), and the one reader of it.

Kept apart from setup_cli so that instance.store can read the individual it names (store.default_db_path) without
importing setup and everything setup imports.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

from .paths import home


def setup_record_path() -> Path:
    """Where `nsf setup` records its choices for `nsf start` and `nsf add-phone`, and the individual every other
    command uses when neither --db nor $NSF_DB names one (store.default_db_path). It follows XDG_CONFIG_HOME, which
    the test suites point at a folder of their own (tests/conftest.py), so no test reads the owner's record."""
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or home() / ".config")
    return config_home / "neuroscifi" / "setup.json"


class RecordRefused(Exception):
    """A setup record that is not used: not a file of this account, or one others may write to."""


def read_setup_record(path):
    """The setup record's JSON, read only from a regular file of this account that others cannot write: `nsf start`
    runs the commands in it, and `nsf setup` and `nsf services` take the profile, the parts left out and the
    individual's database from it. RecordRefused says why one is not used; reading raises as os.open and json do
    (FileNotFoundError for none)."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o022:
            raise RecordRefused(f"{path} must belong to this user and be writable only by it (chmod 600)")
        return json.loads(fh.read())


_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def app_identity(root: Path | None = None) -> dict:
    """{"version", "commit"}: this app's version and the commit it was installed from, as `nsf --version` prints them
    and the setup record keeps them ("app"). The app folder is the one whose src/neuroscifi is this package (an
    installed wheel has none). The commit is git's HEAD when that folder is a checkout, else the one the installer
    wrote into .neuroscifi-archive when it unpacked an archive, else None: "unknown commit"."""
    from . import __version__
    if root is None:
        here = Path(__file__).resolve().parent
        root = here.parents[1]
        if (root / "src" / "neuroscifi").resolve() != here:
            return {"version": __version__, "commit": None}
    root = Path(root)
    if (root / ".git").exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}    # no GIT_DIR names another one
        try:
            head = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "-q", "HEAD"], env=env,
                                  capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            head = ""
        if _COMMIT.fullmatch(head):
            return {"version": __version__, "commit": head}
    try:
        marked = (root / ".neuroscifi-archive").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        marked = ""
    return {"version": __version__, "commit": marked if _COMMIT.fullmatch(marked) else None}


__all__ = ["RecordRefused", "app_identity", "read_setup_record", "setup_record_path"]
