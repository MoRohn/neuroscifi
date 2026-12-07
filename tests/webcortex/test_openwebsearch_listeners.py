"""openwebsearch._listen_inodes: the listening socket inodes of the daemon's port, read from /proc/net/tcp{,6}, or from
/proc/self/net/tcp{,6} where /proc/net is hidden (ProcSubset=pid in the hardened system install)."""
from pathlib import Path

import pytest

from neuroscifi.webcortex.providers import openwebsearch as ows

HEAD = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


@pytest.fixture(autouse=True)
def no_real_proc(monkeypatch):
    """Every look at the real /proc/ is refused in these tests: code that stopped following the stand-in tables
    fails on the test's own data, never prints this machine's sockets."""
    real_read, real_exists = Path.read_text, Path.exists

    def refuse(path):
        if str(path).startswith("/proc/"):
            raise PermissionError(13, "the real /proc is not read in this test", str(path))
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: refuse(self) or real_read(self, *a, **k))
    monkeypatch.setattr(Path, "exists", lambda self, *a, **k: refuse(self) or real_exists(self, *a, **k))


def row(port, inode, state="0A"):
    return (f"   0: 0100007F:{port:04X} 00000000:0000 {state} 00000000:00000000 00:00000000 00000000  1000        0 "
            f"{inode} 1 0000000000000000 100 0 0 10 0\n")


def test_the_processs_own_net_folder_is_read_where_proc_net_is_hidden(tmp_path, monkeypatch):
    own = tmp_path / "self" / "net"
    own.mkdir(parents=True)
    (own / "tcp").write_text(HEAD + row(8766, 4242) + row(8766, 5151, state="01") + row(8767, 6161))
    monkeypatch.setattr(ows, "_NET_TABLES", (tmp_path / "net" / "tcp", tmp_path / "net" / "tcp6"))
    monkeypatch.setattr(ows, "_SELF_NET_TABLES", (own / "tcp", own / "tcp6"))
    assert ows._listen_inodes(8766) == {"socket:[4242]"}
    assert ows._listen_inodes(9999) == set()


def test_no_table_in_either_folder_reads_as_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(ows, "_NET_TABLES", (tmp_path / "net" / "tcp", tmp_path / "net" / "tcp6"))
    monkeypatch.setattr(ows, "_SELF_NET_TABLES", (tmp_path / "self" / "tcp", tmp_path / "self" / "tcp6"))
    assert ows._listen_inodes(8766) is None
