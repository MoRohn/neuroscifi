"""Whose process would accept a connection to a loopback port (resources.monitor: listening, accepting, stranger;
resources.idle.listener_refusal). Second-pass review S1 and S7: the first version compared the port alone, on any
address; trusted or refused the unidentifiable uid 65534; applied to every loopback endpoint; and parsed both socket
tables on every request. The tables here have the kernel's own shape (/proc/net/tcp and tcp6)."""
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import sys

import pytest

from neuroscifi.resources import idle, monitor

HEAD4 = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
HEAD6 = ("  sl  local_address                         remote_address                        st tx_queue rx_queue tr "
         "tm->when retrnsmt   uid  timeout inode\n")
ME = os.getuid()
STRANGER = ME + 4242


def kernel(address) -> str:
    """An address as /proc/net/tcp prints it: each 32-bit word of the network-order bytes as this machine's integer."""
    packed = ipaddress.ip_address(address).packed
    return "".join(f"{word:08X}" for word in struct.unpack(f"={len(packed) // 4}I", packed))


def line(n, address, port, uid, state="0A", mapped=False):
    local = kernel(f"::ffff:{address}") if mapped else kernel(address)
    remote = "0" * len(local)
    return (f"{n:4d}: {local}:{port:04X} {remote}:0000 {state} 00000000:00000000 00:00000000 00000000 {uid:5d}"
            f"        0 {1000 + n} 1 0000000000000000 100 0 0 10 0\n")


# A table in the kernel's shape with what the parse must handle: loopback, other addresses, a connection (not a
# listener), malformed rows, IPv6, the IPv6 wildcard, an IPv4-mapped listener; uid 0, this user, other accounts.
SAMPLE_V4 = [line(0, "127.0.0.1", 18441, 0), line(1, "127.0.0.53", 53, 973), line(2, "172.17.0.1", 53, 973),
             line(3, "127.0.0.1", 50000, ME, state="01"), "garbage\n", "   9: nonsense:zz x 0A\n"]
SAMPLE_V6 = [line(0, "::1", 18441, STRANGER), line(1, "::", 8811, ME), line(2, "127.0.0.1", 8812, 7, mapped=True)]


@pytest.fixture
def proc(tmp_path):
    """write(v4 lines, v6 lines) -> the folder; every call is a different folder, so nothing is read from a cache."""
    count = [0]

    def write(v4=(), v6=()):
        count[0] += 1
        folder = tmp_path / f"net{count[0]}"
        folder.mkdir()
        (folder / "tcp").write_text(HEAD4 + "".join(v4))
        (folder / "tcp6").write_text(HEAD6 + "".join(v6))
        return folder
    return write


def table(folder):
    return lambda port: monitor.listeners(port, folder)


def test_the_address_column_is_read_in_the_kernels_byte_order(proc):
    if sys.byteorder == "little":                                # what this host's kernel really prints
        assert monitor._proc_address("0100007F") == "127.0.0.1"
        assert monitor._proc_address("3500007F") == "127.0.0.53"
        assert monitor._proc_address("00000000000000000000000001000000") == "::1"
        assert monitor._proc_address("0000000000000000FFFF00000100007F") == "127.0.0.1"      # IPv4-mapped
    for address in ("127.0.0.1", "127.0.0.53", "172.17.0.1", "0.0.0.0", "::1", "::", "fe80::1", "2001:db8::7"):
        assert monitor._proc_address(kernel(address)) == address
    assert monitor._proc_address(kernel("::ffff:10.1.2.3")) == "10.1.2.3"
    for bad in ("", "0100007", "0100007G", "0" * 31, "0" * 33, "zz" * 16):
        assert monitor._proc_address(bad) is None
    folder = proc(SAMPLE_V4, SAMPLE_V6)
    assert monitor.listening(folder) == {18441: [("127.0.0.1", 0), ("::1", STRANGER)],
                                         53: [("127.0.0.53", 973), ("172.17.0.1", 973)],
                                         8811: [("::", ME)], 8812: [("127.0.0.1", 7)]}
    assert monitor.listeners(53, folder) == [("127.0.0.53", 973), ("172.17.0.1", 973)]
    assert monitor.listeners(50000, folder) == []                # a connection, not a listener
    assert monitor.listener_uids(18441, folder) == {0, STRANGER}  # any address: the older reading, still available
    assert monitor.listeners(53, folder / "nowhere") is None and monitor.listening(folder / "nowhere") is None


def test_only_the_socket_that_would_accept_the_connection_counts(proc):
    """The reviewer's case, as this host shows it: a resolver of another account on 127.0.0.53:53 and 172.17.0.1:53
    does not hold 127.0.0.1:53."""
    folder = proc([line(0, "127.0.0.53", 53, 973), line(1, "127.0.0.54", 53, 973), line(2, "172.17.0.1", 53, 973)])
    assert monitor.stranger(["127.0.0.1"], 53, table=table(folder)) is None
    assert "127.0.0.53:53" in monitor.stranger(["127.0.0.53"], 53, table=table(folder))
    # binding the service's port somewhere else does not turn the service off
    folder = proc([line(0, "127.0.0.1", 8811, 0), line(1, "192.168.1.20", 8811, STRANGER)],
                  [line(0, "::1", 8811, STRANGER)])
    assert monitor.stranger(["127.0.0.1"], 8811, table=table(folder)) is None
    assert "[::1]:8811" in monitor.stranger(["::1"], 8811, table=table(folder))            # there it would answer
    assert "[::1]:8811" in monitor.stranger(["127.0.0.1", "::1"], 8811, table=table(folder))     # localhost: either


def test_exact_address_then_the_familys_wildcard_then_the_dual_stack_wildcard(proc):
    entries = [("127.0.0.1", 1), ("0.0.0.0", 2), ("::", 3), ("::1", 4)]
    assert monitor.accepting(entries, ["127.0.0.1"]) == {"127.0.0.1": {1}}
    assert monitor.accepting(entries[1:], ["127.0.0.1"]) == {"127.0.0.1": {2}}
    assert monitor.accepting(entries[2:], ["127.0.0.1"]) == {"127.0.0.1": {3}}       # a dual-stack socket serves IPv4
    assert monitor.accepting(entries[3:], ["127.0.0.1"]) == {}
    assert monitor.accepting(entries, ["::1"]) == {"::1": {4}}
    assert monitor.accepting(entries[:3], ["::1"]) == {"::1": {3}}
    assert monitor.accepting(entries[:2], ["::1"]) == {}                              # 0.0.0.0 never serves IPv6
    assert monitor.accepting(entries, ["::ffff:127.0.0.1", "[::1]", "not an address"]) == \
        {"127.0.0.1": {1}, "::1": {4}}
    folder = proc([line(0, "0.0.0.0", 8811, STRANGER)])
    assert "127.0.0.1:8811" in monitor.stranger(["127.0.0.1"], 8811, table=table(folder))
    folder = proc([], [line(0, "::", 8811, STRANGER)])
    assert "uid " + str(STRANGER) in monitor.stranger(["127.0.0.1"], 8811, table=table(folder))
    folder = proc([], [line(0, "127.0.0.1", 8811, STRANGER, mapped=True)])                 # ::ffff:127.0.0.1
    assert "127.0.0.1:8811" in monitor.stranger(["127.0.0.1"], 8811, table=table(folder))
    folder = proc([line(0, "127.0.0.1", 8811, 0), line(1, "0.0.0.0", 8811, STRANGER)])     # the proxy answers first
    assert monitor.stranger(["127.0.0.1"], 8811, table=table(folder)) is None


def test_who_is_the_service_and_the_account_that_cannot_be_identified(proc, tmp_path, monkeypatch):
    key = tmp_path / "api_key"
    key.write_text("k")
    for uid in (0, ME):
        assert monitor.stranger(["127.0.0.1"], 8811, table=lambda port, uid=uid: [("127.0.0.1", uid)]) is None
    refusal = monitor.stranger(["127.0.0.1"], 8811, table=lambda port: [("127.0.0.1", STRANGER)], what="the local model")
    assert refusal.startswith(f"127.0.0.1:8811 on this computer is held by a process of another account "
                              f"(uid {STRANGER}), not by the local model") and "NSF_LISTENER_CHECK=0" in refusal
    # the key file's owner is the service
    real = os.stat
    monkeypatch.setattr(os, "stat", lambda path, *a, **k: type("S", (), {"st_uid": STRANGER})() if path == key
                        else real(path, *a, **k))
    assert monitor.stranger(["127.0.0.1"], 8811, key_file=key, table=lambda port: [("127.0.0.1", STRANGER)]) is None
    # uid 65534: not refused, and never trusted through the key file
    monkeypatch.setattr(os, "stat", lambda path, *a, **k: type("S", (), {"st_uid": 65534})() if path == key
                        else real(path, *a, **k))
    assert monitor.stranger(["127.0.0.1"], 8811, key_file=key, table=lambda port: [("127.0.0.1", 65534)]) is None
    assert monitor.stranger(["127.0.0.1"], 8811, table=lambda port: [("127.0.0.1", 65534)]) is None
    both = monitor.stranger(["127.0.0.1"], 8811, key_file=key,
                            table=lambda port: [("127.0.0.1", 65534), ("127.0.0.1", STRANGER)])
    assert f"uid {STRANGER})" in both and "65534" not in both


def test_an_unreadable_table_refuses_a_malformed_one_does_not_and_the_owner_can_switch_it_off(proc):
    held = lambda port: [("127.0.0.1", STRANGER)]                                     # noqa: E731
    assert monitor.stranger(["127.0.0.1"], 8811, table=held) is not None
    for environ in ({"NSF_LISTENER_CHECK": "0"}, {"NSF_LISTENER_CHECK": " 0 "}):
        assert monitor.stranger(["127.0.0.1"], 8811, table=held, environ=environ) is None
    for environ in ({}, {"NSF_LISTENER_CHECK": "1"}, {"NSF_LISTENER_CHECK": ""}, {"NSF_LISTENER_CHECK": "off"}):
        assert monitor.stranger(["127.0.0.1"], 8811, table=held, environ=environ) is not None

    def broken(port):
        raise OSError("no /proc here")
    for unreadable in (broken, lambda port: None):          # who holds the port cannot be known: nothing is sent
        refusal = monitor.stranger(["127.0.0.1"], 8811, table=unreadable)
        assert "cannot be read here" in refusal and "NSF_LISTENER_CHECK=0" in refusal
        assert monitor.stranger(["127.0.0.1"], 8811, table=unreadable, environ={"NSF_LISTENER_CHECK": "0"}) is None
    for surprise in (lambda port: [], lambda port: [("x", 5)], lambda port: [(1,)],    # nothing listens; malformed
                     lambda port: "text", lambda port: [("127.0.0.1", "root")]):
        assert monitor.stranger(["127.0.0.1"], 8811, table=surprise) is None
    assert monitor.stranger([], 8811, table=held) is None and monitor.stranger(["nonsense"], 8811, table=held) is None
    assert monitor.stranger(["127.0.0.1"], "not a port", table=held) is None


def test_only_this_deployments_own_service_ports_are_checked():
    """Review S1 (b): a server the owner runs on its own port and account (Ollama, a unit with User=, rootless
    Docker) was refused although it worked before the check existed."""
    held = lambda port: [("127.0.0.1", STRANGER)]                                     # noqa: E731
    ports = {name: idle.service_port(name) for name in ("vllm", "asr", "embed", "rerank")}
    assert all(isinstance(port, int) for port in ports.values())
    for name, port in ports.items():
        assert idle.managed_service(port) == name
        refusal = idle.listener_refusal(["127.0.0.1"], port, table=held)
        assert refusal and f"127.0.0.1:{port}" in refusal and idle.SERVICES[name].label in refusal
    for port in (11434, 8000, 53, 1, 65535):                    # Ollama's, anyone's
        assert idle.managed_service(port) is None
        assert idle.listener_refusal(["127.0.0.1"], port, table=held) is None
    assert idle.managed_service("x") is None and idle.managed_service(None) is None
    assert idle.listener_refusal(["127.0.0.1"], ports["vllm"], table=held, environ={"NSF_LISTENER_CHECK": "0"}) is None


def test_one_parse_of_the_tables_serves_a_second_of_checks(proc, monkeypatch):
    """Review S7: measured 4.7 ms a call on the reference host, four times per memory lookup."""
    folder = proc([line(0, "127.0.0.1", 18441, 0)])
    clock = [1000.0]
    monkeypatch.setattr(monitor.time, "monotonic", lambda: clock[0])
    assert monitor.listeners(18441, folder) == [("127.0.0.1", 0)]
    (folder / "tcp").write_text(HEAD4 + line(0, "127.0.0.1", 18441, STRANGER))
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda path, *a, **k: opened.append(str(path)) or real_open(path, *a, **k))
    clock[0] += 0.9
    assert monitor.listeners(18441, folder) == [("127.0.0.1", 0)] and monitor.listeners(18442, folder) == []
    assert opened == []                                          # still the same parse, for every port
    assert monitor.listening(folder, fresh=True)[18441] == [("127.0.0.1", STRANGER)]
    clock[0] += monitor.LISTEN_CACHE_SECONDS + 0.01
    opened.clear()
    assert monitor.listeners(18441, folder) == [("127.0.0.1", STRANGER)] and len(opened) == 2
    clock[0] -= 50                                               # a clock that went back does not keep a stale parse
    opened.clear()
    monitor.listeners(18441, folder)
    assert len(opened) == 2


def test_a_real_listening_socket_of_this_process_is_found_with_its_address_and_owner():
    """No fixture: the kernel's own table, for sockets bound just now."""
    def bound(family, address):
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((address, 0))
            sock.listen(1)
        except OSError:
            sock.close()
            return None
        return sock
    cases = [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET, "127.0.0.2"), (socket.AF_INET, "0.0.0.0"),
             (socket.AF_INET6, "::1")]
    for family, address in cases:
        sock = bound(family, address)
        if sock is None:
            continue                                             # no such address on this host (IPv6 off)
        try:
            port = sock.getsockname()[1]
            table = monitor.listening(fresh=True)
            if table is None:
                pytest.skip("/proc/net/tcp is not readable here")
            assert (address, ME) in table.get(port, []), (address, table.get(port))
            assert monitor.stranger([address], port) is None     # this process is the service
            if address == "127.0.0.2":                           # and it does not hold 127.0.0.1's port
                assert monitor.accepting(table[port], ["127.0.0.1"]) == {}
        finally:
            sock.close()


# ---- /proc/net hidden (ProcSubset=pid in the hardened system install): the process's own view, /proc/self/net ------

ROOT = Path(__file__).resolve().parents[1]
RECORDED = ROOT / "tests" / "data" / "listener" / "spark"     # the reference host's tables (SOURCE says how)


@pytest.fixture
def hidden(tmp_path, monkeypatch):
    """/proc/net absent, /proc/self/net the folder returned (empty until a test writes its tables), no cached parse.
    Every read under the real /proc/ is refused meanwhile: code that stopped following these stand-ins would read
    "unreadable" and fail on the test's own data, never print this machine's sockets."""
    real_open = open

    def guarded(path, *a, **k):
        if str(path).startswith("/proc/"):
            raise PermissionError(13, "the real /proc is not read in this test", str(path))
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", guarded)
    monkeypatch.setattr(monitor, "PROC_NET", str(tmp_path / "net"))
    monkeypatch.setattr(monitor, "PROC_SELF_NET", str(tmp_path / "self" / "net"))
    monkeypatch.setattr(monitor, "_LISTEN_CACHE", {})
    folder = tmp_path / "self" / "net"
    folder.mkdir(parents=True)
    return folder


def test_where_proc_net_is_hidden_the_processs_own_net_folder_is_read(hidden):
    (hidden / "tcp").write_text(HEAD4 + line(0, "127.0.0.1", 8811, STRANGER) + line(1, "127.0.0.1", 18441, 0))
    (hidden / "tcp6").write_text(HEAD6 + line(0, "::1", 8811, ME))
    assert monitor.listening() == {8811: [("127.0.0.1", STRANGER), ("::1", ME)], 18441: [("127.0.0.1", 0)]}
    assert monitor.listeners(8811) == [("127.0.0.1", STRANGER), ("::1", ME)]
    assert monitor.listener_uids(18441) == {0}
    assert monitor.listening(hidden.parent.parent / "net") is None          # an explicit folder: that folder only


def test_where_proc_net_is_hidden_a_stranger_in_the_processs_own_table_is_refused(hidden):
    (hidden / "tcp").write_text(HEAD4 + line(0, "127.0.0.1", 8811, STRANGER) + line(1, "127.0.0.1", 18441, 0))
    (hidden / "tcp6").write_text(HEAD6 + line(0, "::1", 8811, ME))
    refusal = monitor.stranger(["127.0.0.1"], 8811, table=None, what="the local model")
    assert refusal.startswith(f"127.0.0.1:8811 on this computer is held by a process of another account "
                              f"(uid {STRANGER}), not by the local model")
    assert monitor.stranger(["::1"], 8811) is None and monitor.stranger(["127.0.0.1"], 18441) is None


def test_when_neither_folder_can_be_read_nothing_is_sent_unless_the_owner_switched_the_check_off(hidden):
    hidden.rmdir()
    assert monitor.listening(fresh=True) is None and monitor.listeners(8811) is None
    assert monitor.stranger(["127.0.0.1"], 8811, what="the local model") == (
        "who holds 127.0.0.1:8811 on this computer cannot be read here (this computer's list of listening sockets "
        "could not be read in full: /proc/net/tcp and tcp6, or the same under /proc/self/net), so nothing was sent "
        "to the local model (NSF_LISTENER_CHECK=0 if the owner accepts sending without this check)")
    assert monitor.stranger(["127.0.0.1"], 8811, environ={"NSF_LISTENER_CHECK": "0"}) is None
    assert "who holds [::1]:8811 " in monitor.stranger(["nonsense", "[::1]", "127.0.0.1"], 8811)   # the first address
    assert monitor.stranger([], 8811) is None and monitor.stranger(["nonsense"], 8811) is None     # nothing to send to


def test_the_recorded_tables_of_the_reference_host_read_as_they_did_before_the_fallback(hidden):
    expected = {int(port): [tuple(entry) for entry in entries]
                for port, entries in json.loads((RECORDED / "expected.json").read_text()).items()}
    assert expected and monitor.listening(RECORDED, fresh=True) == expected
    for name in ("tcp", "tcp6"):                                 # the same files where only /proc/self/net is seen
        shutil.copyfile(RECORDED / name, hidden / name)
    assert monitor.listening(fresh=True) == expected


def test_the_synthetic_tables_read_the_same_through_the_processs_own_net_folder(proc, hidden):
    folder = proc(SAMPLE_V4 + [line(4, "0.0.0.0", 8813, 65534)], SAMPLE_V6)      # and the IPv4 wildcard, uid 65534
    expected = monitor.listening(folder, fresh=True)
    assert expected[8813] == [("0.0.0.0", 65534)] and expected[8811] == [("::", ME)]
    assert expected[8812] == [("127.0.0.1", 7)] and 50000 not in expected
    for name in ("tcp", "tcp6"):
        shutil.copyfile(folder / name, hidden / name)
    assert monitor.listening(fresh=True) == expected


def test_one_readable_table_does_not_stand_for_both(proc, hidden, monkeypatch):
    """Review L1: tcp readable and tcp6 refused would hide a stranger's dual-stack socket on [::]:8811 from a
    connection to 127.0.0.1:8811. Only a missing tcp6 (a kernel without IPv6, so no IPv6 socket) is left out."""
    for name, text in (("tcp", HEAD4 + line(0, "127.0.0.1", 18441, 0)), ("tcp6", HEAD6 + line(0, "::", 8811, STRANGER))):
        (hidden / name).write_text(text)
    folder = proc([line(0, "127.0.0.1", 18441, 0)], [line(0, "::", 8811, STRANGER)])
    real_open = open

    def refuse_tcp6(path, *a, **k):
        if str(path).endswith("/tcp6"):
            raise PermissionError(13, "Permission denied", str(path))
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", refuse_tcp6)
    assert monitor.listening(folder, fresh=True) is None                     # an explicit folder
    assert monitor.listening(fresh=True) is None                             # /proc/self/net
    assert "cannot be read here" in monitor.stranger(["127.0.0.1"], 8811)
    monkeypatch.setattr(monitor, "PROC_NET", str(folder))                    # /proc/net alike, and no fallback
    assert monitor.listening(fresh=True) is None
    assert "cannot be read here" in monitor.stranger(["127.0.0.1"], 8811)
    monkeypatch.setattr("builtins.open", real_open)
    assert monitor.listening(fresh=True) == {18441: [("127.0.0.1", 0)], 8811: [("::", STRANGER)]}
    assert "uid " + str(STRANGER) in monitor.stranger(["127.0.0.1"], 8811)   # both read: the stranger is seen
    (folder / "tcp6").unlink()                                               # no IPv6 in this kernel: as before
    assert monitor.listening(fresh=True) == {18441: [("127.0.0.1", 0)]}
    assert monitor.stranger(["127.0.0.1"], 8811) is None
    (folder / "tcp").unlink()
    (folder / "tcp6").write_text(HEAD6)                                      # tcp6 without tcp: unreadable
    assert monitor.listening(folder, fresh=True) is None


def test_a_table_of_which_not_one_row_parses_is_unreadable(proc, hidden):
    """Review L2: rows in another format (an emulated /proc, a changed kernel) are not "nothing listens"."""
    garbage = ["garbage\n", "   9: nonsense:zz x 0A\n",
               "   1: 0100007F:226B 00000000:0000 0A 00000000:00000000 00:00000000 00000000  root        0 1\n"]
    assert monitor.listening(proc(garbage), fresh=True) is None              # tcp all garbage, tcp6 header only
    assert monitor.listening(proc([], garbage), fresh=True) is None          # and the other way round
    mixed = proc(garbage + [line(5, "127.0.0.1", 8811, STRANGER)])           # one good row among garbage: read
    assert monitor.listening(mixed, fresh=True) == {8811: [("127.0.0.1", STRANGER)]}
    assert monitor.listening(proc(), fresh=True) == {}                       # headers only: nothing listens
    (hidden / "tcp").write_text(HEAD4 + "".join(garbage))
    (hidden / "tcp6").write_text(HEAD6)
    assert "cannot be read here" in monitor.stranger(["127.0.0.1"], 8811)


def test_the_probe_reports_which_tables_the_sandbox_can_read(tmp_path):
    spec = importlib.util.spec_from_file_location("hardening_probe", ROOT / "deploy" / "systemd" / "hardening_probe.py")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    present = tmp_path / "tcp"
    present.write_text(HEAD4)
    assert probe._readable([str(present), str(tmp_path / "absent"), str(tmp_path)]) == {
        str(present): "readable", str(tmp_path / "absent"): "refused (ENOENT)", str(tmp_path): "refused (EISDIR)"}
    assert set(probe.READABLE) == {"/proc/net/tcp", "/proc/net/tcp6", "/proc/self/net/tcp", "/proc/self/net/tcp6",
                                   "/proc/meminfo", "/proc/pressure/memory", "/sys/fs/cgroup/memory.pressure",
                                   "/sys/devices/system/node/node0/meminfo"}
