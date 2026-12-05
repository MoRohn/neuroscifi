"""Probe: flock on a directory file descriptor, as instance/checkpoints.py's folder lock takes it (os.open with
O_RDONLY | O_DIRECTORY, then LOCK_EX; AUDIT.md FS-05). Accepted? Does a second open of the same folder then get
BlockingIOError with LOCK_NB? Does it get the lock once the first descriptor is closed? Safe: a temporary folder."""
import errno
import fcntl
import os
import tempfile

from _common import emit

NAME = "flock_dirfd"


def _try_lock(fd: int):
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False
    except OSError as e:
        return f"{type(e).__name__} ({errno.errorcode.get(e.errno, e.errno)})"


def main():
    with tempfile.TemporaryDirectory(prefix="nsf-flock-") as folder:
        first = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        second = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            facts = {"first_lock": _try_lock(first)}
            if facts["first_lock"] is True:
                facts["second_open_blocked_while_held"] = _try_lock(second) is False
                os.close(first)
                first = None
                facts["second_open_locks_after_first_closed"] = _try_lock(second) is True
        finally:
            for fd in (first, second):
                if fd is not None:
                    os.close(fd)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
