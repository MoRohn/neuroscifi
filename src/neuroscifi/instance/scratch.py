"""Whether a profile is one made for a study, and never the account's own, however its path is spelled."""
from __future__ import annotations

import os
from pathlib import Path
import pwd

from .errors import ValidationError
from .store import database_path


def _own() -> list[str]:
    """The folders of somebody's own profile: of the account's home, of the one HOME names, and of XDG_DATA_HOME."""
    data = [os.path.join(home, ".local", "share") for home in (pwd.getpwuid(os.getuid()).pw_dir, str(Path.home()))]
    data += [os.environ["XDG_DATA_HOME"]] if os.environ.get("XDG_DATA_HOME") else []
    return [os.path.realpath(os.path.join(d, "neuroscifi")).casefold() for d in data]


def only(db, *paths, what: str) -> None:
    """ValidationError, starting with `what`, for a profile that is not a scratch file: one in memory (its file cannot be
    told), one with a second name, or the account's own. `paths`: other names the caller has for the profile's file."""
    for path in (database_path(db), *(p for p in paths if p is not None)):
        if not path:
            raise ValidationError(f"{what} a profile whose file is not known")
        real = os.path.realpath(os.path.expanduser(os.fspath(path)))
        if any((real.casefold() + "/").startswith(own + "/") for own in _own()):
            raise ValidationError(f"{what} this account's own profile")
        if not os.path.isfile(real) or os.stat(real).st_nlink > 1:
            raise ValidationError(f"{what} a profile that is no file of its own")


__all__ = ["only"]
