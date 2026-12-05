"""tests/conftest.py no_real_service_ports: a test that connects to a port a service of this host's deployment listens
on fails, with a sentence naming the port, before anything is sent, whatever the spelling of this computer's address;
a server the test starts itself is used as always; a test marked `live_services` runs without the guard. Every
connection the guard should stop goes to a recorder here (the guard's `connect`), never to a real service."""
import socket

import pytest


@pytest.fixture
def recorder(no_real_service_ports):
    """What a connection the guard lets through would reach: recorded instead of made."""
    calls = []
    no_real_service_ports.connect = lambda sock, address: calls.append(address)
    no_real_service_ports.connect_ex = lambda sock, address: calls.append(address) or 0
    return calls


def test_a_connection_to_the_answer_models_port_fails_naming_it(no_real_service_ports, recorder):
    with pytest.raises(pytest.fail.Exception, match=r"127\.0\.0\.1:8811, the port of the answer model \(vLLM\)"):
        socket.create_connection(("127.0.0.1", 8811), timeout=0.5)
    assert len(no_real_service_ports.hits) == 1 and recorder == []
    no_real_service_ports.hits.clear()   # the refusal was this test's point: it does not fail the test at its end


@pytest.mark.parametrize("port", [18441, 18431, 8766, 8888])
def test_every_guarded_port_is_refused(no_real_service_ports, recorder, port):
    with socket.socket() as sock, pytest.raises(pytest.fail.Exception, match=f":{port}, the port of"):
        sock.connect_ex(("localhost", port))
    assert recorder == []
    no_real_service_ports.hits.clear()


@pytest.mark.parametrize("family, host", [
    (socket.AF_INET, "LocalHost"), (socket.AF_INET, "0"), (socket.AF_INET, "127.1"), (socket.AF_INET, "0.0.0.0"),
    (socket.AF_INET, "127.0.0.2"), pytest.param(socket.AF_INET, socket.gethostname().upper(), id="this-hosts-own-name"), (socket.AF_INET, ""),
    (socket.AF_INET6, "::ffff:7f00:1"), (socket.AF_INET6, "0:0:0:0:0:0:0:1"), (socket.AF_INET6, "ip6-localhost"),
    (socket.AF_INET6, "ip6-loopback"), (socket.AF_INET6, "::"), (socket.AF_INET6, "::ffff:127.0.0.1"),
    (socket.AF_INET6, "::1%lo")])
def test_this_computer_in_any_spelling_is_refused(no_real_service_ports, recorder, family, host):
    """The guard decides by address, not by text."""
    with socket.socket(family) as sock, pytest.raises(pytest.fail.Exception, match=":8811, the port of"):
        sock.connect((host, 8811) if family == socket.AF_INET else (host, 8811, 0, 0))
    assert recorder == []
    no_real_service_ports.hits.clear()


@pytest.mark.parametrize("host", ["192.0.2.10", "spark.example", "10.0.0.5"])
def test_another_computer_is_not_the_guards_business(no_real_service_ports, recorder, host):
    with socket.socket() as sock:
        sock.connect((host, 8811))
    assert recorder == [(host, 8811)] and no_real_service_ports.hits == []


def test_the_open_websearch_daemons_default_address_is_refused_as_absent(no_real_service_ports, recorder):
    with pytest.raises(ConnectionRefusedError, match=r"127\.0\.0\.1:3210, the port of the open-webSearch daemon"):
        socket.create_connection(("127.0.0.1", 3210), timeout=0.5)
    assert no_real_service_ports.hits == [] and recorder == []


def test_a_listener_the_test_started_on_an_ephemeral_port_is_used(no_real_service_ports):
    with socket.create_server(("127.0.0.1", 0)) as server:
        with socket.create_connection(server.getsockname(), timeout=2):
            pass
    assert no_real_service_ports.hits == []


def _declared_port(guard):
    """A port this test declares guarded, on which nothing listens: taken free from the system, closed, and forgotten
    by the guard's memory of what the test bound (never a real service port)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    guard.bound.clear()
    guard.ports[port] = "a port this test declares guarded"
    return port


def test_a_listener_bound_at_one_address_does_not_open_another(no_real_service_ports, recorder):
    """Binding [::1]:port opens [::1]:port, not 127.0.0.1:port; binding 127.0.0.1 does not open 127.0.0.2."""
    port = _declared_port(no_real_service_ports)
    with socket.socket(socket.AF_INET6) as six:
        six.bind(("::1", port))
        with socket.socket() as sock, pytest.raises(pytest.fail.Exception, match=f"127.0.0.1:{port}"):
            sock.connect(("127.0.0.1", port))
        with socket.socket(socket.AF_INET6) as sock:
            sock.connect(("::1", port, 0, 0))
    assert recorder == [("::1", port, 0, 0)]
    no_real_service_ports.hits.clear()


def test_an_ipv4_listener_of_the_test_is_reached_in_its_ipv4_mapped_spelling(no_real_service_ports, recorder):
    port = _declared_port(no_real_service_ports)
    with socket.socket() as four:
        four.bind(("127.0.0.1", port))
        with socket.socket(socket.AF_INET6) as sock:
            sock.connect(("::ffff:127.0.0.1", port, 0, 0))
    assert recorder == [("::ffff:127.0.0.1", port, 0, 0)] and no_real_service_ports.hits == []


def test_without_the_marker_a_declared_port_fails_the_test(no_real_service_ports):
    port = _declared_port(no_real_service_ports)
    with socket.socket() as sock, pytest.raises(pytest.fail.Exception, match=f":{port}, the port of a port this test"):
        sock.connect_ex(("127.0.0.1", port))
    no_real_service_ports.hits.clear()


@pytest.mark.live_services
def test_with_the_marker_the_guard_is_off(no_real_service_ports):
    """The same connection in a test that deliberately uses the deployment's services: made, and refused by the
    system because nothing listens there."""
    port = _declared_port(no_real_service_ports)
    with socket.socket() as sock:
        assert sock.connect_ex(("127.0.0.1", port)) != 0
    assert no_real_service_ports.hits == []
