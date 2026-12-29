"""The machine layer's selection (DESIGN §3.1, package MS-06): one place reads the kernel and picks the adapter set
(linux, darwin, anything else unsupported), once per process; tests swap the whole machine with machine.use(fake);
Sealed() makes a test that reaches the real machine fail loudly; every seam of the unsupported set refuses with a
plain sentence; the facts readers parse what each system prints (fakes, no command runs)."""
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from neuroscifi import cli, machine
from neuroscifi.artifacts import guarded
from neuroscifi.machine import NotOnThisMachine, Unreadable, facts, select
from neuroscifi.machine import cli as machine_cli
from neuroscifi.machine.linux import facts as linux_facts
from neuroscifi.machine.unsupported import refusers

SRC = os.path.join(os.path.dirname(__file__), "..", "..", "src")


def uname(machine_name, sysname="Linux", release="6.0"):
    return SimpleNamespace(sysname=sysname, nodename="n", release=release, version="v", machine=machine_name)


def runner(answers):
    calls = []

    def run(argv, timeout):
        calls.append(list(argv))
        for prefix, out in answers.items():
            if " ".join(argv).startswith(prefix):
                return subprocess.CompletedProcess(argv, 0 if out is not None else 1, out or "", "")
        return subprocess.CompletedProcess(argv, 127, "", "not found")
    run.calls = calls
    return run


@pytest.mark.parametrize("kernel,expected", [("linux", "linux"), ("darwin", "darwin"), ("win32", "unsupported"),
                                             ("cygwin", "unsupported"), ("freebsd14", "unsupported"),
                                             ("sunos5", "unsupported"), ("", "unsupported"),
                                             ("darwin2", "unsupported")])
def test_the_adapter_set_is_chosen_by_the_kernel_alone(kernel, expected):
    assert select.adapter_set(kernel) == expected
    built = select.build(kernel)
    assert built.adapters == expected and built.kernel == kernel


def test_this_process_gets_its_own_kernels_set_once():
    here = select.adapter_set(sys.platform)
    assert machine.current().adapters == here
    assert machine.current() is machine.current() is select.machine()        # level 1 is built once


def test_use_replaces_the_machine_and_puts_it_back():
    real = machine.current()
    darwin = select.build("darwin")
    with machine.use(darwin) as fake:
        assert fake is darwin and machine.current() is darwin
        with machine.use(machine.Sealed()):
            assert machine.current().adapters == "sealed"
        assert machine.current() is darwin
    assert machine.current() is real


def test_a_sealed_machine_fails_every_read_loudly():
    sealed = machine.Sealed()
    for seam in ("facts", "isolation", "supervision", "providers"):
        with pytest.raises(AssertionError, match="a test reached the real machine"):
            getattr(getattr(sealed, seam), "anything")()


def test_the_plain_attributes_of_an_unsupported_machine_are_values():
    m = select.build("sunos5")
    assert m.supervision.kind == "unsupported" and m.providers.priority_by_probe is True
    assert not callable(m.supervision.kind) and not callable(m.providers.priority_by_probe)


def test_every_seam_of_an_unsupported_machine_refuses_in_plain_words():
    seams = refusers("sunos5")
    assert set(seams) == set(machine.SEAMS)
    for seam, adapter in seams.items():
        method = "decode_bounds" if seam != "facts" else "memory"
        with pytest.raises(NotOnThisMachine) as refused:
            getattr(adapter, method)()
        text = str(refused.value)
        assert text.startswith("on this computer (sunos5), ") and "is not supported yet" in text, text
    described = seams["facts"].describe(uname=uname("riscv64", "SunOS", "5.11"), which=lambda n: None)
    assert described.os == "sunos" and described.arch_normalised == "riscv64"
    assert isinstance(described.chip, Unreadable) and described.accelerators == ()


def test_the_unsupported_set_names_every_seam_as_not_built():
    built = select.build("win32")
    assert built.outside() == {} and set(built.seams) == set(machine.SEAMS)
    linux = select.build("linux")
    assert linux.outside() == {seam: package for seam, package in machine.SEAMS.items() if seam not in linux.seams}


def test_linux_facts_parse_the_spark_and_name_what_cannot_be_read():
    files = {"/proc/cpuinfo": "processor\t: 0\nCPU part\t: 0xd87\n",
             str(linux_facts.DMI / "sys_vendor"): "NVIDIA\n",
             str(linux_facts.DMI / "product_name"): "NVIDIA_DGX_Spark\n"}
    run = runner({"nvidia-smi": "NVIDIA GB10, [N/A]\n"})
    got = linux_facts.Facts().describe(run=run, which=lambda n: f"/usr/bin/{n}" if n == "docker" else None,
                                       read=lambda p: files.get(str(p)), uname=uname("aarch64"))
    assert got.os == "linux" and got.arch == "aarch64" and got.arch_normalised == "arm64"
    assert got.chip == Unreadable("/proc/cpuinfo names no processor model")
    assert got.system == "NVIDIA_DGX_Spark"
    assert got.accelerators == ({"kind": "cuda", "name": "NVIDIA GB10", "memory_bytes": None,
                                 "memory_semantics": "not reported", "source": "nvidia-smi"},)
    assert got.runtimes["docker"] == "/usr/bin/docker" and got.runtimes["launchctl"] is None
    x86 = linux_facts.Facts().describe(run=runner({"nvidia-smi": "NVIDIA RTX 6000 Ada Generation, 49140\n"}),
                                       which=lambda n: None, uname=uname("x86_64"),
                                       read=lambda p: "model name\t: AMD Ryzen 9 7950X\n" if p == "/proc/cpuinfo"
                                       else None)
    assert x86.chip == "AMD Ryzen 9 7950X" and isinstance(x86.system, Unreadable)
    assert x86.accelerators[0]["memory_bytes"] == 49140 * 1024 * 1024
    assert x86.accelerators[0]["memory_semantics"] == "dedicated"
    none = linux_facts.Facts().describe(run=runner({}), which=lambda n: None, read=lambda p: None,
                                        uname=uname("aarch64"))
    assert none.accelerators == ()


def test_darwin_facts_parse_what_the_macos_runner_printed():
    """sysctl as GitHub's macOS runner answered (docs/platform/evidence/macos-ci: hw.memsize 7516192768)."""
    run = runner({"sysctl -n machdep.cpu.brand_string": "Apple M1 (Virtual)\n", "sysctl -n hw.model": "VirtualMac2,1\n",
                  "sysctl -n hw.memsize": "7516192768\n"})
    got = select.build("darwin").facts.describe(run=run, which=lambda n: None, uname=uname("arm64", "Darwin", "25.2"))
    assert got.os == "macos" and got.arch == "arm64" and got.arch_normalised == "arm64"
    assert got.chip == "Apple M1 (Virtual)" and got.system == "VirtualMac2,1"
    assert got.memory_total_bytes == 7516192768
    assert got.accelerators == ({"kind": "metal", "name": "Apple M1 (Virtual)", "memory_bytes": 7516192768,
                                 "memory_semantics": "unified",
                                 "source": "Apple silicon (its GPU shares the machine's memory; not opened here)"},)
    broken = select.build("darwin").facts.describe(run=runner({}), which=lambda n: None, uname=uname("x86_64"))
    assert isinstance(broken.memory_total_bytes, Unreadable) and broken.accelerators == ()


def test_only_linux_names_the_boot_it_is_in_and_the_others_say_why_not():
    asked = []
    linux = linux_facts.Facts()
    assert linux.boot(read=lambda p: asked.append(str(p)) or "9c1f-b00t\n") == "9c1f-b00t"
    assert asked == ["/proc/sys/kernel/random/boot_id"]
    for nothing in (None, "", "\n"):
        assert isinstance(linux.boot(read=lambda p, said=nothing: said), Unreadable)
    for kernel in ("darwin", "sunos5"):
        assert isinstance(select.build(kernel).facts.boot(), Unreadable)


def test_aarch64_and_arm64_are_one_architecture():
    assert facts.normalise_arch("aarch64") == facts.normalise_arch("arm64") == "arm64"
    assert facts.normalise_arch("AMD64") == facts.normalise_arch("x86_64") == "x86_64"


def test_the_decode_bound_moved_into_the_layer_unchanged_in_value():
    assert machine.MEMORY_BOUND_KERNELS == ("linux",)
    assert guarded.MEMORY_BOUND_KERNELS is machine.MEMORY_BOUND_KERNELS
    assert select.build("linux").isolation.decode_bounds()["memory"] == "rlimit"
    darwin = select.build("darwin").isolation.decode_bounds()
    assert darwin["memory"] is None and "kept unread" in darwin["reason"]


def fake_machine(adapters="darwin"):
    described = facts.MachineFacts(os="macos", os_version="26.1", arch="arm64", arch_normalised="arm64",
                                   chip="Apple M4 Max", system="Mac16,9", cpus=16, memory_total_bytes=128 * 10 ** 9,
                                   accelerators=({"kind": "metal", "name": "Apple M4 Max", "memory_bytes": None,
                                                  "memory_semantics": "unified", "source": "Apple silicon"},),
                                   runtimes={"brew": "/opt/homebrew/bin/brew", "docker": None})
    real = select.build(adapters)
    return machine.Machine(kernel=real.kernel, adapters=adapters,
                           facts=SimpleNamespace(describe=lambda **k: described), isolation=real.isolation,
                           supervision=real.supervision, providers=real.providers, seams=real.seams)


def test_nsf_machine_facts_prints_the_facts_and_what_is_not_built(capsys):
    with machine.use(fake_machine()):
        assert cli.main(["machine", "facts"]) == 0
        out = capsys.readouterr().out
        assert cli.main(["machine", "facts", "--json"]) == 0
        data = json.loads(capsys.readouterr().out)
    assert out.splitlines()[0] == "Your machine: macos 26.1, arm64 (arm64)"
    assert "  Memory: 128 GB" in out and "  Accelerator: Apple M4 Max (metal, memory unified; from Apple silicon)" in out
    assert "  Runtimes found: brew" in out and "  NeuroSciFi's adapters: macOS" in out
    assert "Parts not built for a Mac yet: " in out and "listeners" in out
    assert data["adapters"] == "darwin" and data["facts"]["chip"] == "Apple M4 Max"
    assert data["outside"]["listeners"] == "MS-10"


def test_unreadable_facts_say_why_in_the_listing():
    rows = machine_cli.lines({"adapters": "unsupported", "kernel": "sunos5", "outside": {}, "facts": {
        "os": "sunos", "os_version": None, "arch": "riscv64", "arch_normalised": "riscv64",
        "chip": {"unreadable": "no adapter"}, "system": {"unreadable": "no adapter"}, "cpus": None,
        "memory_total_bytes": {"unreadable": "no adapter"}, "accelerators": [], "runtimes": {}}})
    assert rows[2] == "  Processor: cannot be read (no adapter), an unknown number of processors"
    assert "  Accelerator: none found" in rows and "  NeuroSciFi's adapters: not supported (sunos5)" in rows


def test_the_layer_imports_no_feature_module_and_runs_nothing_at_import():
    code = ("import sys, subprocess\n"
            "real = subprocess.Popen.__init__\n"
            "def no(*a, **k): raise SystemExit('a command ran at import')\n"
            "subprocess.Popen.__init__ = no\n"
            "import neuroscifi.machine, neuroscifi.machine.select, neuroscifi.machine.cli\n"
            "import neuroscifi.machine.linux, neuroscifi.machine.darwin, neuroscifi.machine.unsupported\n"
            "neuroscifi.machine.current()\n"
            "print(sorted(m for m in sys.modules if m.startswith('neuroscifi')))\n")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "PYTHONPATH": SRC})
    assert done.returncode == 0, done.stderr
    loaded = json.loads(done.stdout.replace("'", '"'))
    assert [m for m in loaded if m != "neuroscifi" and not m.startswith("neuroscifi.machine")] == []
