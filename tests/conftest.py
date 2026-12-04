"""Suite-wide fixtures. The host's real memory pressure must not decide test outcomes: resources.monitor reads a
fixed, unpressured memory sample unless a test replaces it (tests/test_resources.py). The owner's search API keys
(~/.config/neuroscifi/search) must not either: NSF_SEARCH_KEY_DIR points at an empty location for every test but
the live ones, so no test builds a keyed provider or spends a paid query unless it stores a key of its own. Pocket
bridges started by tests put their `nsf pocket invite` control sockets under a per-session XDG_RUNTIME_DIR, never
the owner's."""
import os
from pathlib import Path

import pytest

GIB = 1024 ** 3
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
