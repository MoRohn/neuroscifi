"""Probe: is fcntl.F_FULLFSYNC present, and accepted on a temporary file? (Accepted only: whether the disk really
flushes is beyond a probe.) Safe: a temporary file."""
import errno
import fcntl
import os
import tempfile

from _common import emit

NAME = "fullfsync"


def main():
    if not hasattr(fcntl, "F_FULLFSYNC"):
        emit(NAME, "unsupported", {"F_FULLFSYNC_present": False})
        return
    facts = {"F_FULLFSYNC_present": True}
    with tempfile.NamedTemporaryFile(prefix="nsf-fsync-") as handle:
        handle.write(b"x" * 4096)
        handle.flush()
        try:
            fcntl.fcntl(handle.fileno(), fcntl.F_FULLFSYNC)
            facts["accepted"] = True
        except OSError as e:
            facts.update(accepted=False, error=errno.errorcode.get(e.errno, str(e.errno)))
        os.fsync(handle.fileno())
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
