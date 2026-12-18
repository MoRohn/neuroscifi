"""Service providers as data (DESIGN §6.2-6.4, package MS-18a): on Linux, today's container records, unchanged; on a
Mac, deploy/macos/providers.json, whose Metal providers are not built yet and say so; selection re-read at every
call (critique M8); the "send priority?" answer stays the configured endpoint's, plus the contract's L7 row on a Mac.

What only a Mac can show: nothing here runs a Mac provider (none is built); the memory read of a real Mac (D6) and
the L7 row against a real vllm-metal server are the packages MS-23/MS-24a's."""
import json
from pathlib import Path

import pytest

from neuroscifi import machine, setup_cli
from neuroscifi.machine import Unreadable, providers, select
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.stack import cli as stack_cli
from neuroscifi.stack import services
from stack_fakes import FakeDocker
from test_stack_services import make_host

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "deploy" / "macos" / "providers.json"
GIB_ = 1024 ** 3
LINUX = select.build("linux")


def mac(memory=lambda: 128 * GIB_, path=None):
    """The macOS adapter set with the Mac's memory given (the real one reads sysctl hw.memsize)."""
    real = select.build("darwin")
    return machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(path, memory=memory), seams=real.seams)


DARWIN = mac()


def mac_data():
    return json.loads(DATA.read_text())


# ---- Linux: today's records ----------------------------------------------------------------------------------------

def test_linux_serves_every_service_from_todays_containers_with_nothing_to_add():
    for name in services.STACK:
        found = LINUX.providers.for_service(name)
        assert len(found) == 1 and found[0].containers and found[0].built
        assert not found[0].prerequisites and not found[0].limitations
        out = LINUX.providers.availability(name, label=services.STACK[name].label)
        assert out.ok and out.code == "ok"
    assert LINUX.providers.priority_by_probe is False


def test_the_gpu_check_is_hosts_moved_verbatim(tmp_path):
    cdi = [{"Source": "cdi", "ID": "nvidia.com/gpu=all"}]
    assert LINUX.providers.gpu({"DiscoveredDevices": cdi})["ok"] is True
    assert LINUX.providers.gpu({"DiscoveredDevices": []})["ok"] is False
    folder = tmp_path / "cdi"
    folder.mkdir()
    assert LINUX.providers.gpu({"CDISpecDirs": [str(folder)]})["ok"] is False
    (folder / "nvidia.yaml").write_text('kind: nvidia.com/gpu\ndevices:\n- name: all\n')
    found = LINUX.providers.gpu({"CDISpecDirs": [str(folder)]})
    assert found["ok"] is True and found["how"] == f"CDI spec {folder / 'nvidia.yaml'}"


def test_a_docker_that_comes_up_later_is_seen_at_the_next_check(tmp_path):
    """Nothing about what can run is cached by the machine layer: each command's Host asks again."""
    with machine.use(LINUX):
        down = services.preflight("search", make_host(tmp_path, FakeDocker({}, set(), info="Cannot connect")))
        up = services.preflight("search", make_host(tmp_path, FakeDocker({}, set())))
    assert down["code"] == "docker_down" and up["code"] in ("ok", "low_disk")


# ---- a Mac: the data, honest --------------------------------------------------------------------------------------

def test_every_mac_provider_not_built_says_so_and_names_its_package():
    every = providers.from_data(mac_data())
    assert set(every) == {"search", "model", "memory", "voice", "vision"}
    built = [(service, p.id) for service, found in every.items() for p in found if p.built]
    assert sorted(built) == [("memory", "memory-server-mps"), ("model", "llama-cpp"), ("model", "vllm-metal"),
                             ("search", "searxng-vm"), ("vision", "llama-cpp-vision"), ("voice", "kokoro-tts-cpu-mps"),
                             ("voice", "whisper-cpp-asr")]   # search (MS-19), memory (MS-20), speech (MS-21, MS-22),
    for service, found in every.items():          # the local model (MS-24b, MS-24a), the vision model (mac-vision)
        for p in found:
            assert p.licence and p.runtime and (p.built or p.package.startswith("MS-"))
            assert not p.containers                      # no Mac provider runs in a Docker on the PATH
            if not p.built:
                assert p.limitations, f"{service}/{p.id} names what it cannot promise"


def test_a_mac_never_says_available_for_what_is_not_built():
    for name in services.STACK:
        out = mac(lambda: 192 * GIB_).providers.availability(name, label=services.STACK[name].label)
        if name == "search":                    # built (MS-19): D1's control is the service's own (native_search)
            assert out.ok and "small Linux virtual machine" in out.detail
            continue
        if name == "memory":                                   # built by MS-20: available, and says what serves it
            assert out.ok and "NeuroSciFi's own memory server" in out.detail
            continue
        if name == "voice":                                    # speech recognition built by MS-21: and only that
            assert out.ok and "speech recognition only" in out.detail
            continue
        if name == "model":                                    # llama.cpp built by MS-24b, on a Mac of 96 GiB or more
            assert out.ok and "llama.cpp's llama-server" in out.detail and out.others == 1
            continue
        if name == "vision":                                   # llama.cpp built by mac-vision, 36 GiB or more (MV1)
            assert out.ok and "llama.cpp's llama-server" in out.detail and out.others == 0
            continue
        assert not out.ok and out.status in (providers.NOT_BUILT, providers.NONE)
        assert "available" not in out.detail and "not built for a Mac yet" in out.detail


def test_no_mac_provider_claims_to_equal_the_spark():
    """Owner decision D10 is unanswered: nothing is claimed equal; the model is the same model as an 8-bit file."""
    data = mac_data()
    assert "nothing here claims equality with the dgx spark" in data.pop("about").lower()
    text = json.dumps(data).lower()
    for word in ("equal", "identical", "same quality", "as good as", "matches the spark"):
        assert word not in text
    model = providers.from_data(mac_data())["model"]
    assert all("8-bit" in p.limitations[0] and "not measured" in p.limitations[0] for p in model)


def test_the_owner_decisions_are_in_the_data():
    every = providers.from_data(mac_data())
    # DESIGN §6.2 put vllm-metal first; llama.cpp (MS-24b) was built first and stays the default now that vllm-metal is
    # built too (MS-24a): setup never moves to the next candidate on its own (D23), and vllm-metal serves only when the
    # person chooses it at setup (nsf setup --model-provider vllm-metal)
    assert [p.id for p in every["model"]] == ["llama-cpp", "vllm-metal"]
    assert every["model"][0].built and every["model"][1].built and every["model"][1].package == "MS-24a"
    assert all(p.min_memory_gb == 96 and p.memory_decision == "D6" for p in every["model"])
    memory = every["memory"][0]                    # D5 changed by the owner: built by MS-20, under its sandbox
    assert memory.package == "MS-20" and memory.built and memory.off is None and "sandbox" in memory.runtime
    search = every["search"]                  # D1: one provider, blocked by its own control until M7 passes (MS-19)
    assert [p.id for p in search] == ["searxng-vm"] and search[0].blocked is None and search[0].package == "MS-19"
    assert any("control M7" in text and "(decision D1)" in text for text in search[0].limitations)
    assert "Docker Desktop" in search[0].licence and "paid for larger ones" in search[0].licence
    for found in every.values():              # D2: Homebrew waits for the owner; nothing is installed with it
        for p in found:
            for pre in p.prerequisites:
                assert "Homebrew" not in pre.what.replace("no Homebrew", ""), pre.what
    vision = every["vision"]                  # mac-vision: one provider; MV1 (36 GiB) waits for the owner
    assert [p.id for p in vision] == ["llama-cpp-vision"] and vision[0].built and vision[0].package == "mac-vision"
    assert vision[0].min_memory_gb == 36 and vision[0].memory_decision == "MV1"


@pytest.mark.parametrize("gib,said", [(64, True), (36, True), (95.5, True), (96, False), (128, False)])
def test_a_mac_below_96_gib_is_told_the_local_model_stays_off(gib, said):
    out = mac(lambda: int(gib * GIB_)).providers.availability("model", label="the local model")
    assert out.status == (providers.OFF if said else providers.AVAILABLE)
    assert ("needs at least 96 GiB (decision D6)" in out.detail) is said
    assert (providers.OFF in out.reasons) is said
    if said and gib == 64:
        assert "this Mac has 64 GiB of memory" in out.detail


@pytest.mark.parametrize("found", [None, Unreadable("sysctl gave no answer")])
def test_a_mac_whose_memory_cannot_be_read_is_refused_a_provider_with_a_minimum(found):
    out = mac(lambda: found).providers.availability("model", label="the local model")
    assert providers.OFF in out.reasons and not out.ok
    assert "how much memory this Mac has cannot be read" in out.detail and "96 GiB (decision D6)" in out.detail


def test_once_built_the_minimum_alone_decides(tmp_path):
    data = mac_data()
    data["services"]["model"][0]["built"] = True
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(data))
    assert mac(lambda: 128 * GIB_, path).providers.availability("model", label="the local model").ok
    refused = mac(lambda: Unreadable("no answer"), path).providers.availability("model", label="the local model")
    assert refused.status == providers.OFF and "cannot be read (no answer)" in refused.detail
    asked = []
    mac(lambda: asked.append(1), path).providers.availability("voice", label="voice")
    assert asked == []                                            # memory is read only for a minimum


def test_the_macs_memory_comes_from_sysctl():
    from neuroscifi.machine.darwin import facts as dfacts
    from types import SimpleNamespace as NS
    assert dfacts.memory(lambda argv, timeout: NS(returncode=0, stdout="68719476736\n", stderr="")) == 64 * GIB_
    for answer in (NS(returncode=0, stdout="0\n", stderr=""), NS(returncode=1, stdout="", stderr="unknown oid")):
        assert isinstance(dfacts.memory(lambda argv, timeout, a=answer: a), Unreadable)
    assert FromData().memory is dfacts.memory


def test_the_mac_list_is_read_at_every_call(tmp_path):
    path = tmp_path / "providers.json"
    data = mac_data()
    path.write_text(json.dumps(data))
    adapter = FromData(path)
    data["services"]["voice"][0].update(built=False)
    path.write_text(json.dumps(data))
    assert adapter.availability("voice", label="voice").status == providers.NOT_BUILT
    data["services"]["voice"][0].update(built=True)
    path.write_text(json.dumps(data))
    assert adapter.availability("voice", label="voice").ok                   # an edit is seen, no restart
    path.write_text("{")
    broken = adapter.availability("voice", label="voice")
    assert broken.status == providers.NONE and "cannot be used" in broken.detail


@pytest.mark.parametrize("change,words", [
    (lambda d: d.update(version=2), "version 1"),
    (lambda d: d["services"].update(printer=[]), "not a stack service"),
    (lambda d: d["services"]["model"][1].update(built=False, package=""), "names the package"),
    (lambda d: d["services"]["model"][0].update(built="no"), "true or false"),
    (lambda d: d["services"]["model"][0].update(min_memory_gb=96.5), "whole GB"),
    (lambda d: d["services"]["search"][0].update(blocked={"decision": "D1", "until": "AM-6.11"}), "its decision"),
    (lambda d: d["services"]["voice"][0]["prerequisites"][0].pop("admin"), "pinned and admin"),
    (lambda d: d["services"]["voice"][0].update(colour="red"), "unknown keys"),
])
def test_a_broken_list_is_refused_with_the_entry(change, words):
    data = mac_data()
    change(data)
    with pytest.raises(ValueError, match=words):
        providers.from_data(data)


# ---- the services ask the providers --------------------------------------------------------------------------------

def test_on_a_mac_a_service_not_built_is_refused_before_docker_is_asked(tmp_path):
    fake = FakeDocker({}, set())
    host = make_host(tmp_path, fake, memory=lambda: pytest.fail("a Mac's memory is the adapter's (sysctl)"))
    data = mac_data()
    data["services"]["model"] = [dict(data["services"]["model"][1], built=False)]   # one not built (as vllm-metal was)
    data["services"]["vision"] = []                       # a Mac with no provider for it (before mac-vision)
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(data))
    with machine.use(mac(lambda: 64 * GIB_, path)):
        check = services.preflight("model", host)
        now = services.status("model", host)
        later = services.on_demand_preflight("vision", host)
    assert check["code"] == "not_built" and "package MS-24a builds it" in check["detail"] and "D6" in check["detail"]
    assert check["fix"] == "nsf setup --without model" and check["checks"][0]["check"] == "provider"
    assert now["state"] == "cannot_run" and now["reason"] == "not_built" and "not built for a Mac yet" in now["plain"]
    assert later["code"] == "no_provider"
    assert fake.calls == []                                                # Docker was never asked


def test_on_a_mac_that_cannot_run_a_virtual_machine_the_search_engine_says_so_and_docker_is_never_asked(tmp_path, monkeypatch):
    """MS-19: a Mac whose virtualization support cannot be read (here: no sysctl answer) refuses, never "ready"."""
    from neuroscifi.machine.darwin import container_runtime
    monkeypatch.setattr(container_runtime, "DESKTOP_APPS", ())
    fake = FakeDocker({}, set())
    with machine.use(DARWIN):
        host = make_host(tmp_path, fake)
        check = services.preflight("search", host)
        now = services.status("search", host)
    assert check["code"] == "no_provider" and "cannot start on this computer" in check["detail"]
    assert now["state"] == "cannot_run" and "cannot start on this computer" in now["detail"]
    assert {tuple(c) for c in fake.calls} == {("sysctl", "-n", "kern.hv_support")}


def test_on_linux_the_checks_are_as_before(tmp_path):
    fake = FakeDocker({}, set(), info={"ServerVersion": "29.9.1", "DiscoveredDevices": []})
    with machine.use(LINUX):
        check = services.preflight("model", make_host(tmp_path, fake))
    assert check["code"] == "no_gpu" and [c["check"] for c in check["checks"]] == ["docker", "gpu"]


def test_an_unsupported_computer_has_no_provider_and_says_why(tmp_path):
    with machine.use(select.build("sunos5")):
        check = services.preflight("search", make_host(tmp_path, FakeDocker({}, set())))
    assert check["code"] == "no_provider" and "no adapter for its operating system" in check["detail"]


# ---- priority: the endpoint's answer, plus L7 on a Mac -----------------------------------------------------------

class Cfg:
    def __init__(self, url):
        self.base_url = url


def report(status):
    return {"services": [{"service": "model", "results": [{"row": "L9", "status": "pass"},
                                                          {"row": "L7", "status": status}]}]}


def test_priority_needs_the_l7_row_only_where_the_machine_asks_for_it():
    with machine.use(LINUX):
        assert setup_cli._priority_by_probe() is False
    with machine.use(DARWIN):
        assert setup_cli._priority_by_probe() is True
    with machine.use(select.build("sunos5")):
        assert setup_cli._priority_by_probe() is True


@pytest.mark.parametrize("status,sent", [("pass", True), ("fail", False), ("not_run", False), ("skipped", False)])
def test_l7_is_asked_of_the_configured_endpoint_alone(monkeypatch, status, sent):
    from neuroscifi.inference import config as iconfig
    from neuroscifi.stack import contract
    asked = []

    def probe(names, **kwargs):
        asked.append((names, kwargs))
        return report(status)
    monkeypatch.setattr(contract, "probe", probe)
    monkeypatch.setattr(iconfig, "read_key", lambda cfg: "k")
    assert setup_cli._reads_priority(Cfg("http://localhost:8811/v1")) is sent
    assert asked == [(["model"], {"endpoints": {"model": ("127.0.0.1", 8811)}, "only": ["L7"],
                                  "keys": {"model": "k"}})]


def test_l7_unaskable_means_no_priority(monkeypatch):
    from neuroscifi.stack import contract
    monkeypatch.setattr(contract, "probe", lambda *a, **k: pytest.fail("a host name is not probed"))
    assert setup_cli._reads_priority(Cfg("http://model.example:8811/v1")) is False
    monkeypatch.setattr(contract, "probe", lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
    assert setup_cli._reads_priority(Cfg("http://127.0.0.1:8811/v1")) is False


# ---- the setup record ---------------------------------------------------------------------------------------------

def test_old_records_read_with_no_provider_and_new_ones_keep_theirs(tmp_path):
    path = tmp_path / "setup.json"
    path.write_text(json.dumps({"version": 2, "profile": "full", "stack": ["search"], "without": []}))
    path.chmod(0o600)
    assert stack_cli.read_record(path)["providers"] == {}
    path.write_text(json.dumps({"version": 2, "profile": "full", "stack": ["model"], "without": [],
                                "providers": {"model": "vllm-metal", "printer": "x", "voice": 3}}))
    assert stack_cli.read_record(path)["providers"] == {"model": "vllm-metal"}


def test_setup_records_a_provider_only_when_it_is_not_todays_containers(tmp_path):
    with machine.use(LINUX):
        assert setup_cli._chosen_providers(list(services.STACK)) == {}
    with machine.use(DARWIN):
        assert setup_cli._chosen_providers(list(services.STACK)) == {
            "search": "searxng-vm", "memory": "memory-server-mps", "voice": "whisper-cpp-asr",   # MS-19, MS-20, MS-21
            "model": "llama-cpp", "vision": "llama-cpp-vision"}                                  # MS-24b, mac-vision
    data = mac_data()
    data["services"]["model"][0].update(built=True, min_memory_gb=None, memory_decision=None)
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(data))
    built = machine.Machine(kernel="darwin", adapters="darwin", facts=DARWIN.facts, isolation=DARWIN.isolation,
                            supervision=DARWIN.supervision, providers=FromData(path), seams=DARWIN.seams)
    with machine.use(built):
        assert setup_cli._chosen_providers(["search", "model"]) == {"search": "searxng-vm", "model": "llama-cpp"}

