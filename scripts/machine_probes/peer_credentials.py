"""Probe (DESTRUCTIVE: refuses off a GitHub-hosted macOS runner): what an AF_UNIX server learns about who connected.
Is socket.LOCAL_PEERCRED defined; what do getsockopt(SOL_LOCAL, LOCAL_PEERCRED) (struct xucred) and getpeereid()
(through ctypes) say for three peers: this process, a client root runs (`sudo -n`), a client the second account
runs? Each answer is compared with the uid the peer really has. Worst case 241 s: the account 176, three accepts of
at most 15, two stops of at most 10."""
from _common import OTHER_PYTHON, SECOND_ACCOUNT, emit, require_hosted_runner, second_account, spawn, stop

NAME = "peer_credentials"
CLIENT = ("import socket, sys, time\nc = socket.socket(socket.AF_UNIX)\nc.connect(sys.argv[1])\ntime.sleep(20)\n")


def main():
    require_hosted_runner(NAME)
    import ctypes
    import errno
    import os
    import shutil
    import socket
    import struct
    import tempfile

    peercred = getattr(socket, "LOCAL_PEERCRED", 1)     # sys/un.h: LOCAL_PEERCRED 0x001, at level SOL_LOCAL 0
    sol_local = getattr(socket, "SOL_LOCAL", 0)
    libc = ctypes.CDLL(None, use_errno=True)

    def credentials(conn, expected):
        out = {}
        try:
            raw = conn.getsockopt(sol_local, peercred, 256)
            version, uid = struct.unpack_from("<II", raw)       # struct xucred {u_int cr_version; uid_t cr_uid; ...}
            out["LOCAL_PEERCRED"] = {"cr_version": version, "uid_matches": uid == expected}
        except OSError as e:
            out["LOCAL_PEERCRED"] = {"error": errno.errorcode.get(e.errno, str(e.errno))}
        uid, gid = ctypes.c_uint32(), ctypes.c_uint32()
        if libc.getpeereid(conn.fileno(), ctypes.byref(uid), ctypes.byref(gid)) == 0:
            out["getpeereid"] = {"uid_matches": uid.value == expected}
        else:
            out["getpeereid"] = {"error": errno.errorcode.get(ctypes.get_errno(), "?")}
        return out

    facts = {"LOCAL_PEERCRED_defined": hasattr(socket, "LOCAL_PEERCRED"),
             "SOL_LOCAL_defined": hasattr(socket, "SOL_LOCAL"), "peers": {}}
    folder = tempfile.mkdtemp(prefix="pc", dir="/tmp")
    os.chmod(folder, 0o755)                              # root and the second account reach the socket
    path = os.path.join(folder, "s")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    os.chmod(path, 0o777)
    server.listen(4)
    server.settimeout(15)

    def peer(who, argv, expected):
        process = None
        if argv is None:
            client = socket.socket(socket.AF_UNIX)
            client.connect(path)
        else:
            process = spawn(argv)
        try:
            conn, _ = server.accept()
        except OSError as e:
            facts["peers"][who] = {"connected": False, "error": type(e).__name__}
        else:
            with conn:
                facts["peers"][who] = {"connected": True, **credentials(conn, expected)}
        finally:
            if argv is None:
                client.close()
            stop(process)

    try:
        peer("own", None, os.getuid())
        peer("root", ["sudo", "-n", OTHER_PYTHON, "-c", CLIENT, path], 0)
        with second_account() as account:
            if account["created"]:
                peer("second_account", ["sudo", "-n", "-u", SECOND_ACCOUNT, OTHER_PYTHON, "-c", CLIENT, path],
                     account["uid"])
        facts["second_account"] = {key: account.get(key) for key in ("created", "deletion_confirmed", "error", "steps")}
    finally:
        server.close()
        shutil.rmtree(folder, ignore_errors=True)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
