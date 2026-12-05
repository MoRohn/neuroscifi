"""Probe (DESTRUCTIVE: refuses off a GitHub-hosted macOS runner): who does macOS say owns a TCP listener on 127.0.0.1,
seen as an unprivileged user? Three listeners: this process's own, one root runs (`sudo -n`), one the second account
runs. For each: does `lsof -a -iTCP -sTCP:LISTEN -u <own uid>` list it, does `lsof -iTCP:<port> -sTCP:LISTEN` list it
and with which uid, and does libproc, walked over the own uid's pids, find it? libproc's struct offsets are checked
on the own listener first (`libproc.self_check`); if that fails, every libproc answer is None and `libproc.answers`
says NOT VALID. Worst case 266 s: the account 176, two listeners 15 each, four lsof 10 each, two stops 10 each."""
from _common import (OTHER_PYTHON, SECOND_ACCOUNT, emit, require_hosted_runner, run, scrub, second_account, spawn,
                     stop)

NAME = "listener_owner"
LISTEN = ("import socket, time\ns = socket.socket()\ns.bind(('127.0.0.1', 0))\ns.listen()\n"
          "print(s.getsockname()[1], flush=True)\ntime.sleep(120)\n")
# sys/proc_info.h: proc_listpids(PROC_UID_ONLY), proc_pidinfo(PROC_PIDLISTFDS) -> struct proc_fdinfo {int32 fd;
# uint32 type}, proc_pidfdinfo(PROC_PIDFDSOCKETINFO) -> struct socket_fdinfo = proc_fileinfo (24 bytes) + socket_info
# (vinfo_stat 136 bytes, then soi_so, soi_pcb, soi_type, soi_protocol, soi_family at 160, ..., soi_kind at 232,
# soi_proto at 240, whose in_sockinfo has insi_lport at +4, in network byte order)
PROC_UID_ONLY, PROC_PIDLISTFDS, PROX_FDTYPE_SOCKET, PROC_PIDFDSOCKETINFO = 4, 1, 2, 3
SOI_FAMILY, SOI_KIND, INSI_LPORT = 24 + 160, 24 + 232, 24 + 240 + 4
SOCKINFO_IN, SOCKINFO_TCP = 1, 2


def main():
    require_hosted_runner(NAME)
    import ctypes
    import os
    import re
    import select
    import socket
    import struct

    def first_line(process, seconds):
        if process is None or not select.select([process.stdout], [], [], seconds)[0]:
            return None
        line = process.stdout.readline().strip()
        return int(line) if line.isdigit() else None

    def lsof_ports(argv):
        done = run(argv, timeout=10)
        owners, uid = {}, None
        for line in done["stdout"].splitlines():
            if line.startswith("u") and line[1:].isdigit():
                uid = int(line[1:])
            found = re.search(r":(\d+)$", line) if line.startswith("n") else None
            if found:
                owners[int(found.group(1))] = uid
        return owners, done["returncode"]

    def libproc_ports(uid):
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        count = lib.proc_listpids(PROC_UID_ONLY, uid, None, 0)
        pids = (ctypes.c_int * (max(count, 0) // 4 + 64))()
        count = lib.proc_listpids(PROC_UID_ONLY, uid, pids, ctypes.sizeof(pids))
        ports, info = set(), ctypes.create_string_buffer(2048)
        for pid in pids[: max(count, 0) // 4]:
            if pid <= 0:
                continue
            size = lib.proc_pidinfo(pid, PROC_PIDLISTFDS, 0, None, 0)
            if size <= 0:
                continue
            fds = (ctypes.c_int32 * (size // 4 + 64))()
            size = lib.proc_pidinfo(pid, PROC_PIDLISTFDS, 0, fds, ctypes.sizeof(fds))
            for k in range(max(size, 0) // 8):
                if fds[2 * k + 1] != PROX_FDTYPE_SOCKET:
                    continue
                if lib.proc_pidfdinfo(pid, fds[2 * k], PROC_PIDFDSOCKETINFO, info, len(info)) < INSI_LPORT + 4:
                    continue
                family, = struct.unpack_from("<i", info.raw, SOI_FAMILY)
                kind, = struct.unpack_from("<i", info.raw, SOI_KIND)
                if family == socket.AF_INET and kind in (SOCKINFO_IN, SOCKINFO_TCP):
                    port, = struct.unpack_from("<i", info.raw, INSI_LPORT)
                    ports.add(socket.ntohs(port & 0xFFFF))
        return ports

    uid = os.getuid()
    own = socket.socket()
    own.bind(("127.0.0.1", 0))
    own.listen()
    ports = {"own": own.getsockname()[1]}
    expected_uid = {"own": uid, "root": 0}
    processes = []
    facts = {}
    try:
        with second_account() as account:
            starters = [("root", ["sudo", "-n"])]
            if account["created"]:
                starters.append(("second_account", ["sudo", "-n", "-u", SECOND_ACCOUNT]))
                expected_uid["second_account"] = account["uid"]
            try:
                for who, prefix in starters:
                    process = spawn([*prefix, OTHER_PYTHON, "-c", LISTEN])
                    processes.append(process)
                    ports[who] = first_line(process, 15)
                mine, mine_rc = lsof_ports(["lsof", "-nP", "-a", "-iTCP", "-sTCP:LISTEN", "-u", str(uid), "-F", "pun"])
                try:
                    found = libproc_ports(uid)
                    libproc = {"self_check": ports["own"] in found}
                except (OSError, AttributeError) as e:
                    found, libproc = set(), {"self_check": None, "error": scrub(f"{type(e).__name__}: {e}")[:120]}
                # the offsets are trusted only when they found this process's own listener; otherwise every libproc
                # answer is None, never a "not found" that reads like a fact
                trusted = libproc["self_check"] is True
                libproc["answers"] = ("valid: the self-check found this process's own listener" if trusted else
                                      "NOT VALID: the self-check failed, so every libproc_own_pids_find_it is None")
                listeners = {}
                for who, port in ports.items():
                    if port is None:
                        listeners[who] = {"started": False}
                        continue
                    seen, seen_rc = lsof_ports(["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:LISTEN", "-F", "pun"])
                    listeners[who] = {
                        "started": True,
                        "lsof_own_uid_lists_it": port in mine,
                        "lsof_by_port_lists_it": port in seen,
                        "lsof_by_port_exit_status": seen_rc,
                        "lsof_by_port_uid_is_owner": seen.get(port) == expected_uid.get(who),
                        "libproc_own_pids_find_it": (port in found) if trusted else None,
                    }
                facts.update(lsof_own_uid_exit_status=mine_rc, libproc=libproc, listeners=listeners)
            finally:
                for process in processes:
                    stop(process)               # before the second account is deleted
        facts["second_account"] = {key: account.get(key) for key in ("created", "deletion_confirmed", "error", "steps")}
    finally:
        own.close()
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
