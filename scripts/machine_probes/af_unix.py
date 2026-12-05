"""Probe: the longest AF_UNIX path `bind` accepts (macOS's sun_path is believed to be 104 bytes, Linux's 108), and how
long $TMPDIR is, since a socket under the default temporary folder has only the rest. Prints lengths, never a path.
Safe: binds in a temporary folder under /tmp."""
import os
import shutil
import socket
import tempfile

from _common import emit

NAME = "af_unix"


def _binds(path: str):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.bind(path)
        return None
    except OSError as e:
        return f"{type(e).__name__}: {e.strerror or e}"
    finally:
        s.close()
        if os.path.lexists(path):
            os.unlink(path)


def main():
    folder = tempfile.mkdtemp(prefix="u", dir="/tmp" if os.path.isdir("/tmp") else None)
    try:
        longest, refused = None, None
        for length in range(len(folder) + 2, 300):
            error = _binds(folder + "/" + "a" * (length - len(folder) - 1))
            if error is None:
                longest = length
            else:
                refused = {"length": length, "error": error}
                break
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    tmpdir = os.environ.get("TMPDIR")
    default = tempfile.gettempdir()
    emit(NAME, "ok", {
        "longest_path_bytes_bind_accepts": longest,
        "first_refused": refused,
        "tmpdir_set": tmpdir is not None,
        "tmpdir_len": len(tmpdir) if tmpdir is not None else None,
        "default_tempdir_len": len(default),
        "room_for_a_name_under_default_tempdir": None if longest is None else longest - len(default) - 1,
    })


if __name__ == "__main__":
    main()
