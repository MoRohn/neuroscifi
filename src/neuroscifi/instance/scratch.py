"""Whether a profile is one made for a study, and never the account's own, however its path is spelled."""
from __future__ import annotations

import os
from pathlib import Path
import pwd

from .errors import ValidationError
from .store import DEFAULT_DB_ENV, database_path, setup_record_db


def _account_record() -> Path:
    """Where the account's own setup record is, whatever HOME and XDG_CONFIG_HOME say (a study changes them)."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / ".config" / "neuroscifi" / "setup.json"


def _own() -> list[str]:
    """The folders of somebody's own profile: of the account's home, of the one HOME names, and of XDG_DATA_HOME."""
    data = [os.path.join(home, ".local", "share") for home in (pwd.getpwuid(os.getuid()).pw_dir, str(Path.home()))]
    data += [os.environ["XDG_DATA_HOME"]] if os.environ.get("XDG_DATA_HOME") else []
    return [os.path.realpath(os.path.join(d, "neuroscifi")).casefold() for d in data]


def _in_use() -> list[str]:
    """The profiles somebody uses wherever they are: the one $NSF_DB names, and those the setup records of the account
    and of this environment name (store.default_db_path)."""
    named = (os.environ.get(DEFAULT_DB_ENV), setup_record_db(_account_record()), setup_record_db())
    return [os.path.realpath(os.path.expanduser(os.fspath(p))) for p in named if p]


def _same(real, live) -> bool:
    """Whether two paths are one file: by name, or by device and inode (another link to it)."""
    try:
        return real.casefold() == live.casefold() or os.path.samefile(real, live)
    except OSError:
        return False


def only(db, *paths, what: str) -> None:
    """ValidationError, starting with `what`, for a profile that is not a scratch file: one in memory (its file cannot be
    told), one with a second name, or the account's own, in its usual folder or in use elsewhere (`_in_use`). `paths`: other names the caller has for the profile's file."""
    in_use = _in_use()
    for path in (database_path(db), *(p for p in paths if p is not None)):
        if not path:
            raise ValidationError(f"{what} a profile whose file is not known")
        real = os.path.realpath(os.path.expanduser(os.fspath(path)))
        if any((real.casefold() + "/").startswith(own + "/") for own in _own()) \
                or any(_same(real, live) for live in in_use):
            raise ValidationError(f"{what} this account's own profile")
        if not os.path.isfile(real) or os.stat(real).st_nlink > 1:
            raise ValidationError(f"{what} a profile that is no file of its own")


__all__ = ["only"]
