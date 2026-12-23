"""The Pocket bridge's control socket (`nsf pocket invite`) survives any failure of one request (MS-03): a request
that raises something other than OSError is refused, logged once per kind of failure by its class name only, and the
next request is answered; so is the next one after a failed accept, and after a log line that could not be written.
Built in-process; every client call has a one-second timeout, so a regression fails in about a second instead of
hanging."""
import errno
import io
import socket
import sqlite3
import sys
import threading
import time
import types

import pytest

from neuroscifi.pocket import server as server_module

LINE = "nsf-pocket: a local `nsf pocket` request failed ("
ACCEPT = "nsf-pocket: the local control channel could not accept a request ("


def open_channel(db):
    """(the control, its thread) of a channel opened in this process for `db`."""
    before = set(threading.enumerate())
    control = server_module.open_control(types.SimpleNamespace(), db)
    assert control is not None
    thread = next(t for t in set(threading.enumerate()) - before
                  if getattr(getattr(t, "_target", None), "__qualname__", "") == "open_control.<locals>.serve")
    return control, thread


@pytest.fixture
def opened(tmp_path):
    """(the database path, the control thread) of a channel opened in this process."""
    db = tmp_path / "p.sqlite"
    control, thread = open_channel(db)
    yield db, thread
    server_module.close_control(control)      # wakes and ends the control thread


@pytest.fixture
def channel(opened):
    return opened[0]


def refused(db):
    """The EPROTO refusal of one request, never a timeout."""
    with pytest.raises(OSError) as caught:
        server_module.request_invitation(db, timeout=1.0)
    assert not isinstance(caught.value, TimeoutError), "the control channel did not answer"
    assert caught.value.errno == errno.EPROTO
    return caught.value


def fake_issue(monkeypatch, outcomes):
    """issue_invitation raises or returns each of `outcomes` in turn."""
    pending = list(outcomes)

    def issue(server, open_setup=True):
        outcome = pending.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome
    monkeypatch.setattr(server_module, "issue_invitation", issue)


def test_a_request_that_raises_does_not_end_the_channel(channel, monkeypatch):
    fake_issue(monkeypatch, [sqlite3.OperationalError("database is locked"), "code-2"])
    monkeypatch.setattr(server_module, "invitation_reply", lambda server, code: {"code": code})
    refused(channel)
    assert server_module.request_invitation(channel, timeout=1.0) == {"code": "code-2"}


def test_without_a_peer_credential_reader_a_request_is_refused_at_once(opened, monkeypatch):
    channel, thread = opened
    monkeypatch.setattr(server_module, "issue_invitation", lambda server, open_setup=True: "code-2")
    monkeypatch.setattr(server_module, "invitation_reply", lambda server, code: {"code": code})
    # Neither the Linux nor the macOS reader can obtain a peer uid.
    saved = socket.socket.getsockopt

    def unavailable(sock, level, option, *args):
        if sock.family == socket.AF_UNIX:
            raise OSError(errno.ENOPROTOOPT, "no peer credential reader")
        return saved(sock, level, option, *args)

    monkeypatch.setattr(socket.socket, "getsockopt", unavailable)
    started = time.monotonic()
    with pytest.raises(OSError) as caught:
        server_module.request_invitation(channel, timeout=1.0)
    # Each is the server closing this one connection without a reply, i.e. the refusal, seen at a different moment:
    # refused after the request was read, a close with no reply (EPROTO in `_control`); refused before the read with
    # the request already arrived, a close with unread bytes that the kernel turns into a reset (ECONNRESET); refused
    # before the client finished sending, a send to a closed socket (EPIPE).
    assert caught.value.errno in {errno.EPROTO, errno.ECONNRESET, errno.EPIPE}
    assert not isinstance(caught.value, TimeoutError) and time.monotonic() - started < 2.0
    thread.join(0.2)                               # a thread that is ending has ended by now
    assert thread.is_alive()
    monkeypatch.setattr(socket.socket, "getsockopt", saved)    # the fault removed
    assert server_module.request_invitation(channel, timeout=1.0) == {"code": "code-2"}


def test_a_failure_is_logged_once_per_kind_by_class_name_only(channel, monkeypatch, capsys):
    fake_issue(monkeypatch, [sqlite3.OperationalError("database is locked"),
                             sqlite3.OperationalError("database is locked"), "code-3"])

    def reply(server, code):
        if code == "code-3":
            raise KeyError("SECRET-123")
        return {"code": code}
    monkeypatch.setattr(server_module, "invitation_reply", reply)
    for _ in range(3):
        refused(channel)
    err = capsys.readouterr().err
    lines = [line for line in err.splitlines() if line.startswith(LINE)]
    assert sorted(lines) == [LINE + "KeyError)", LINE + "OperationalError)"]
    assert "SECRET-123" not in err and "database is locked" not in err


def test_a_stderr_that_cannot_be_written_does_not_end_the_channel(channel, monkeypatch):
    fake_issue(monkeypatch, [sqlite3.OperationalError("database is locked"), "code-2"])
    monkeypatch.setattr(server_module, "invitation_reply", lambda server, code: {"code": code})
    closed = io.StringIO()
    closed.close()
    monkeypatch.setattr(sys, "stderr", closed)     # writing the log line raises ValueError
    refused(channel)
    assert server_module.request_invitation(channel, timeout=1.0) == {"code": "code-2"}


def test_a_failed_accept_does_not_end_the_channel(tmp_path, monkeypatch, capsys):
    real = socket.socket.accept
    failures = [OSError(errno.EMFILE, "Too many open files")] * 2     # a lasting error, then it clears
    found = threading.Event()

    def accept(self):
        if failures:
            found.wait(1.0)                        # once the test holds the thread
            raise failures.pop()
        return real(self)
    monkeypatch.setattr(socket.socket, "accept", accept)
    monkeypatch.setattr(server_module, "issue_invitation", lambda server, open_setup=True: "code-2")
    monkeypatch.setattr(server_module, "invitation_reply", lambda server, code: {"code": code})
    db = tmp_path / "p.sqlite"
    control, thread = open_channel(db)
    found.set()
    try:
        assert server_module.request_invitation(db, timeout=1.0) == {"code": "code-2"}
        assert not failures and thread.is_alive()
    finally:
        server_module.close_control(control)
    assert capsys.readouterr().err.splitlines() == [ACCEPT + "EMFILE)"]


def test_closing_the_socket_ends_the_thread_promptly_and_silently(tmp_path, capsys):
    for n in range(20):
        control, thread = open_channel(tmp_path / f"p{n}.sqlite")
        server_module.close_control(control)
        thread.join(1.0)
        assert not thread.is_alive(), n
    assert capsys.readouterr().err == ""            # a shutdown is not a failure


def test_a_close_slower_than_the_wait_prints_nothing(tmp_path, capsys):
    control, thread = open_channel(tmp_path / "p.sqlite")
    sock, _ = control
    server_module.stop_accepting(sock)            # close_control's first step wakes the thread ...
    time.sleep(0.15)                                # ... and its close comes later than the thread's 0.1 s wait
    server_module.close_control(control)
    thread.join(1.0)
    assert not thread.is_alive()
    assert capsys.readouterr().err == ""


def test_a_shutdown_ends_the_thread_at_once_even_when_the_close_comes_late(tmp_path, capsys):
    control, thread = open_channel(tmp_path / "p.sqlite")
    sock, _ = control
    server_module.stop_accepting(sock)
    thread.join(0.2)
    assert not thread.is_alive()                    # ended before the close: a shut-down listener never accepts
    time.sleep(0.15)                                # the close comes 0.35 s after the shutdown
    server_module.close_control(control)
    assert capsys.readouterr().err == ""


def test_an_accept_that_raises_something_else_does_not_end_the_channel(tmp_path, monkeypatch, capsys):
    real = socket.socket.accept
    failures = [MemoryError()] * 2                  # Python could not build the socket object, twice
    found = threading.Event()

    def accept(self):
        if failures:
            found.wait(1.0)                         # once the test holds the thread
            raise failures.pop()
        return real(self)
    monkeypatch.setattr(socket.socket, "accept", accept)
    monkeypatch.setattr(server_module, "issue_invitation", lambda server, open_setup=True: "code-2")
    monkeypatch.setattr(server_module, "invitation_reply", lambda server, code: {"code": code})
    db = tmp_path / "p.sqlite"
    control, thread = open_channel(db)
    found.set()
    try:
        assert server_module.request_invitation(db, timeout=1.0) == {"code": "code-2"}
        assert not failures and thread.is_alive()
    finally:
        server_module.close_control(control)
    assert capsys.readouterr().err.splitlines() == [ACCEPT + "MemoryError)"]
