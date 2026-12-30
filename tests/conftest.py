"""Suite-wide fixtures. The host's real memory pressure must not decide test outcomes: resources.monitor reads a
fixed, unpressured memory sample unless a test replaces it (tests/test_resources.py). The owner's search API keys
(~/.config/neuroscifi/search) must not either: NSF_SEARCH_KEY_DIR points at an empty location for every test but
the live ones, so no test builds a keyed provider or spends a paid query unless it stores a key of its own. Pocket
bridges started by tests put their `nsf pocket invite` control sockets under a per-session XDG_RUNTIME_DIR, never
the owner's. Nor the owner's setup record and the individual it names: XDG_CONFIG_HOME points at an empty folder."""
import http.server
import os
from pathlib import Path

import pytest

GIB = 1024 ** 3
STDLIB_HTTP_SERVER_BIND = http.server.HTTPServer.server_bind   # read before the session fixture replaces it
STEADY = {"total_bytes": 128 * GIB, "available_bytes": 64 * GIB, "swap_total_bytes": 0, "swap_free_bytes": 0,
          "psi": None}


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """CI runs the suite as jobs side by side: NSF_TEST_SLICE names the part of this run that this job keeps
    (tests/ci_slices.py). The rest is deselected and counted in the summary; a slice that keeps nothing fails."""
    spec = os.environ.get("NSF_TEST_SLICE", "").strip()
    if not spec:
        return
    import ci_slices
    try:
        kept, dropped = ci_slices.split(items, spec, lambda item: str(item.path))
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None
    if dropped:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept


@pytest.fixture(scope="session", autouse=True)
def stub_servers_skip_name_lookup():
    """The tests' own stub servers (a plain HTTPServer or ThreadingHTTPServer) must not wait for a reverse name
    lookup: HTTPServer.server_bind asks socket.getfqdn(host), which took 35 s once per process on GitHub's macOS
    runner (MS-36). For the whole session HTTPServer.server_bind binds as the product's helper does
    (neuroscifi.localserver.NoLookupBind). This hides nothing of the product: its servers carry the helper itself,
    and the tests of that (tests/test_no_name_lookup.py) ask for `real_http_server_bind`, which puts the stdlib's
    original server_bind back for one test, so a product server that lost the helper would look the name up there."""
    from neuroscifi.localserver import NoLookupBind
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(http.server.HTTPServer, "server_bind", NoLookupBind.server_bind)
        yield http.server.HTTPServer.server_bind


@pytest.fixture
def real_http_server_bind(stub_servers_skip_name_lookup, monkeypatch):
    """The stdlib's own HTTPServer.server_bind (with the lookup) for the length of one test."""
    monkeypatch.setattr(http.server.HTTPServer, "server_bind", STDLIB_HTTP_SERVER_BIND)


@pytest.fixture(autouse=True)
def steady_host_memory(monkeypatch):
    from neuroscifi.resources import monitor
    monkeypatch.setattr(monitor, "memory", lambda *a, **k: dict(STEADY))
    monitor.clear_cache()
    yield
    monitor.clear_cache()


@pytest.fixture(autouse=True)
def no_owner_search_keys(request, monkeypatch, tmp_path_factory):
    if "live" not in request.keywords:
        monkeypatch.setenv("NSF_SEARCH_KEY_DIR", str(tmp_path_factory.getbasetemp() / "no-search-keys"))


@pytest.fixture(autouse=True)
def no_host_memory_models(request, monkeypatch, tmp_path_factory):
    """The memory models that may run on this host (deploy/memory) must not decide test outcomes either: `nsf setup`
    looks for their key file under NSF_MEMORY_DIR and contacts nothing without it."""
    if "live" not in request.keywords:
        monkeypatch.setenv("NSF_MEMORY_DIR", str(tmp_path_factory.getbasetemp() / "no-memory-models"))


@pytest.fixture(autouse=True)
def no_real_stack(monkeypatch, tmp_path_factory):
    """The stack package runs docker and the deploy scripts (neuroscifi.stack.services._run) and downloads from
    huggingface.co (neuroscifi.stack.weights._open); the idle policy runs the same commands (resources.idle._run) and
    `nsf start` spawns its timer passes (start_cli._spawn_tick). This is the owner's host, with containers in use: a
    test that reaches any real one fails loudly. A test gives a Host or an Idle its own runner, or replaces `_open`.
    The weights stamp (weights.stamp_path) goes to a folder of the test run, never the real ~/.local/state."""
    from neuroscifi import start_cli
    from neuroscifi.resources import idle
    from neuroscifi.stack import services, weights

    def no_runner(argv, timeout, **kw):
        pytest.fail(f"a test reached the real command runner of neuroscifi.stack: {argv}; give the Host a fake runner")

    def no_idle_runner(argv, timeout):
        pytest.fail(f"a test reached the real command runner of resources.idle: {argv}; give the Idle a runner")

    def no_spawn(argv):
        pytest.fail(f"a test reached the real timer-pass spawn of nsf start: {argv}; give _Ticks a spawn")

    def no_network(request, timeout):
        pytest.fail(f"a test reached the real network of neuroscifi.stack: {getattr(request, 'full_url', request)}; "
                    "pass an opener or replace weights._open")
    no_runner.real = services._run                 # for a test of the runner itself, with a fake Popen
    monkeypatch.setattr(services, "_run", no_runner)
    monkeypatch.setattr(idle, "_run", no_idle_runner)
    monkeypatch.setattr(start_cli, "_spawn_tick", no_spawn)
    monkeypatch.setattr(weights, "_open", no_network)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.getbasetemp() / "state-home"))


@pytest.fixture(autouse=True)
def no_owner_setup_record(request, monkeypatch, tmp_path_factory):
    """The setup record (~/.config/neuroscifi/setup.json) names the owner's individual, which every `nsf` command
    uses when neither --db nor $NSF_DB names one (store.default_db_path), and `nsf start` runs the commands in it.
    Its place follows XDG_CONFIG_HOME (setup_record.setup_record_path), so every test, and every process a test starts
    with this environment, sees an empty folder of the test run instead; a test that writes a record sets its own.
    A live test keeps the owner's search keys, which also follow XDG_CONFIG_HOME, through NSF_SEARCH_KEY_DIR.
    tests/test_default_individual.py fails if the owner's record would be read."""
    if "live" in request.keywords and not os.environ.get("NSF_SEARCH_KEY_DIR"):
        from neuroscifi.webcortex.providers import keys
        monkeypatch.setenv("NSF_SEARCH_KEY_DIR", str(keys.key_dir()))
    none = tmp_path_factory.getbasetemp() / "no-setup-record"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(none))
    from neuroscifi.instance import scratch         # it asks for the account's own record whatever the environment says
    monkeypatch.setattr(scratch, "_account_record", lambda: none / "neuroscifi" / "setup.json")


@pytest.fixture(autouse=True)
def no_drand_beacon(monkeypatch):
    """The MCS seal fetches a public drand round (seal._fetch), asks GitHub for a repository's push activity
    (seal._activity) and asks a remote for a branch's head (seal._ls_remote). No test reaches the network: a test of
    the seal gives it fakes, and _ls_remote may ask only a remote that is a local path."""
    from neuroscifi.acceptance.mcs import seal

    def no_network(url, timeout):
        pytest.fail(f"a test reached the drand beacon: {url}; replace seal._fetch")

    def no_activity(repository, ref):
        pytest.fail(f"a test reached GitHub's activity record of {repository}; replace seal._activity")
    real_ls_remote = seal._ls_remote

    def local_ls_remote(url, branch):
        if not Path(url).is_dir():
            pytest.fail(f"a test asked the remote {url} over the network; replace seal._ls_remote")
        return real_ls_remote(url, branch)
    monkeypatch.setattr(seal, "_fetch", no_network)
    monkeypatch.setattr(seal, "_activity", no_activity)
    monkeypatch.setattr(seal, "_ls_remote", local_ls_remote)


# ---- no test reaches a real service of this host's deployment ----------------------------------------------------------

# The loopback ports the deployment's services listen on (webcortex/cli.py SHARED_RESERVED_PORTS, from deploy/*.env and
# deploy/neuroscifi.env.example; SearXNG's default, providers/searxng.py DEFAULT_PORT). This host runs them: a test that
# connects to one talks to the owner's real model, memory models, voice, Pocket, console or search (a fixture pointed
# the answer model at 8811 and every run of tests/presence made nine connection attempts to it, 2026-12-05).
REAL_PORTS = {8811: "the answer model (vLLM)", 8812: "the TensorRT-LLM comparison window",
              8813: "the TensorRT-LLM comparison window", 8814: "the TensorRT-LLM comparison window",
              18441: "the embedding model", 18442: "the reranker", 18431: "speech recognition",
              18432: "speech synthesis", 8765: "Pocket", 8766: "the console", 3210: "the open-webSearch daemon",
              8888: "SearXNG", 8826: "the vision model"}
# Refused as if nothing listened, without failing the test: the open-webSearch daemon's address is the product's own
# default (WebConfig.openwebsearch_url), and `nsf web status` / `provider status` / the forget and sweep commands probe
# it in 64 tests that expect it absent (128 attempts in tests/webcortex, 2026-12-05). The refusal is that answer on
# every host, so no test reaches a daemon running here.
ABSENT_ONLY = {3210}


def real_port_sentence(host, port, ports=None):
    return (f"a test connected to {host}:{port}, the port of {(ports or REAL_PORTS)[port]} of this host's deployment, "
            "without starting a listener there itself; point it at a server the test starts (an ephemeral port) or at "
            "nothing")


def _this_computer(host, family):
    """The address a connection to `host` reaches when `host` means this computer (a loopback or unspecified address
    in any spelling: "LocalHost", "0", "127.1", "::ffff:7f00:1", "0:0:0:0:0:0:0:1", "ip6-localhost", this host's own
    name), else None. Decided by address, not by text; other names are not resolved."""
    import ipaddress
    import socket
    name = str(host).split("%", 1)[0].strip().lower().rstrip(".")
    if name in ("", "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback", socket.gethostname().lower()):
        return ipaddress.ip_address("::1" if family == socket.AF_INET6 else "127.0.0.1")
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        try:                                   # the short IPv4 forms connect() accepts ("0", "127.1", "0x7f.1")
            ip = ipaddress.IPv4Address(socket.inet_aton(name))
        except OSError:
            return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_unspecified:                      # 0.0.0.0 and :: reach this computer's loopback
        return ipaddress.ip_address("127.0.0.1" if ip.version == 4 else "::1")
    return ip if ip.is_loopback else None


@pytest.fixture(autouse=True)
def no_real_service_ports(monkeypatch, request):
    """Every connection this test process opens to a port of REAL_PORTS on this computer (decided by address, in
    any spelling) fails the test (refused, for ABSENT_ONLY), unless the test bound that address and port itself (then
    the listener is the test's own; binding [::1]:8811 does not open 127.0.0.1:8811). The connection is refused with
    pytest's failure, which no `except Exception` swallows, and recorded, so a refusal caught on another thread still
    fails the test at its end.

    Its limits: it covers this process only, not the processes a test starts; and the default ports only, not a port
    an owner moved a service to (NSF_*_PORT in the environment or deploy/*.env); a host name other than this
    computer's own names is not resolved; it is a fixture of each test, so what a module- or session-wide fixture
    connects to while it is set up, before the test's own fixtures, is not seen. A test marked `live_services` (it
    deliberately uses the deployment's running services) runs without it.

    Yields the guard's state: `hits` (the refusals), `ports` (the guarded ports, a copy of REAL_PORTS), `bound`
    ((address, port) pairs the test bound) and `connect` / `connect_ex` (what an allowed connection calls)."""
    import ipaddress
    import socket
    from types import SimpleNamespace
    guard = SimpleNamespace(hits=[], ports=dict(REAL_PORTS), bound=set(), connect=socket.socket.connect,
                            connect_ex=socket.socket.connect_ex)
    if request.node.get_closest_marker("live_services"):
        yield guard
        return
    real_bind = socket.socket.bind

    def bind(self, address):
        real_bind(self, address)
        try:
            host, port = self.getsockname()[:2]
            ip = ipaddress.ip_address(str(host).split("%", 1)[0])
            if ip.version == 6 and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped
            guard.bound.add((ip, port))
        except (OSError, ValueError, TypeError):
            pass

    def opened_by_the_test(ip, port):
        """The test's own listener answers there: bound at that address, or at the unspecified address of its family
        (an IPv6 one also takes IPv4 connections, unless set IPv6-only)."""
        anywhere = {ipaddress.ip_address("::")} | ({ipaddress.ip_address("0.0.0.0")} if ip.version == 4 else set())
        return any((address, port) in guard.bound for address in anywhere | {ip})

    def check(sock, address):
        if not isinstance(address, tuple) or len(address) < 2 or address[1] not in guard.ports:
            return
        host, port = address[0], address[1]
        ip = _this_computer(host, sock.family)
        if ip is None or opened_by_the_test(ip, port):
            return
        if port in ABSENT_ONLY:
            raise ConnectionRefusedError(111, real_port_sentence(host, port, guard.ports))
        guard.hits.append(real_port_sentence(host, port, guard.ports))
        pytest.fail(guard.hits[-1], pytrace=False)

    def connect(self, address):
        check(self, address)
        return guard.connect(self, address)

    def connect_ex(self, address):
        check(self, address)
        return guard.connect_ex(self, address)
    monkeypatch.setattr(socket.socket, "bind", bind)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    yield guard
    if guard.hits:
        pytest.fail(guard.hits[0], pytrace=False)


@pytest.fixture(autouse=True)
def private_runtime_dir(monkeypatch, tmp_path_factory):
    folder = tmp_path_factory.getbasetemp() / "runtime"
    folder.mkdir(mode=0o700, exist_ok=True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(folder))
    monkeypatch.delenv("NSF_POCKET_CONTROL_DIR", raising=False)


# ---- no thread is left behind (tests/thread_check.py says why) --------------------------------------------------------

@pytest.fixture(autouse=True)
def _thread_births(request):
    import threading
    import thread_check
    before = set(threading.enumerate())
    yield
    thread_check.note_births(before, request.node.nodeid)


@pytest.fixture(scope="session", autouse=True)
def no_thread_is_left_behind():
    import thread_check
    yield
    rows = thread_check.left_behind()
    assert not rows, thread_check.MESSAGE + "\n".join(rows)
