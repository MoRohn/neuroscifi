"""MS-04: a handed-over file is never decoded without a memory bound. Whether the bound holds is decided from a kernel
allow-list (`guarded.MEMORY_BOUND_KERNELS`) before the payload is read, not from `setrlimit` happening to succeed; a
stricter address-space limit already in force, soft or hard, is kept and counts as the bound, and a refusal for memory
names it."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from neuroscifi.artifacts import adapters, guarded
from neuroscifi.artifacts.types import Limits, Refused

from test_guarded import CSV, png

SENTENCE = ("this file was not read: on this computer no memory limit is known to work for the separate process that "
            "reads files safely, and without one a file could use all of its memory; the file is kept, not read")


def refused_unbounded(call):
    with pytest.raises(Refused) as caught:
        call()
    assert caught.value.rule == "guard_unavailable" and str(caught.value) == SENTENCE


def test_on_a_kernel_not_allowed_no_file_is_decoded(monkeypatch, guard_on):
    monkeypatch.setattr(guarded, "MEMORY_BOUND_KERNELS", ())
    called = []
    monkeypatch.setattr(adapters, "decode", lambda *a, **k: called.append(1))
    refused_unbounded(lambda: guarded.check(CSV, name="t.csv"))
    refused_unbounded(lambda: guarded.decode(CSV, name="t.csv"))
    refused_unbounded(lambda: guarded.summarize(CSV, name="t.csv"))
    assert not called


def test_an_empty_entry_of_the_allow_list_matches_no_kernel(monkeypatch, guard_on):
    monkeypatch.setattr(guarded, "MEMORY_BOUND_KERNELS", ("",))
    refused_unbounded(lambda: guarded.check(CSV, name="t.csv"))


def test_with_the_real_allow_list_this_kernel_decodes_and_another_is_refused(tmp_path, monkeypatch, guard_on):
    if any(sys.platform.startswith(k) for k in guarded.MEMORY_BOUND_KERNELS):
        assert guarded.check(CSV, name="t.csv")["status"] == "decoded"
    else:
        refused_unbounded(lambda: guarded.check(CSV, name="t.csv"))
    other = "plan9"
    assert not any(other.startswith(k) for k in guarded.MEMORY_BOUND_KERNELS)
    # the child's interpreter reports another kernel: check() starts this script in place of the interpreter
    script = tmp_path / "python-on-plan9"
    script.write_text(f"#!/bin/sh\nexec '{sys.executable}' -P -c 'import runpy, sys; sys.platform = \"{other}\"; "
                      f"runpy.run_module(\"neuroscifi.artifacts.guarded\", run_name=\"__main__\")'\n")
    script.chmod(0o700)
    monkeypatch.setattr(guarded.sys, "executable", str(script))
    refused_unbounded(lambda: guarded.check(CSV, name="t.csv"))


def test_the_refusal_comes_before_the_payload_is_read(monkeypatch, guard_on):
    # the child itself: a header announcing 8 MiB, of which only 16 bytes follow; it must answer without reading them
    size, limits = 8 << 20, Limits()
    header = json.dumps({"name": "big.bin", "declared": None, "external": [], "size": size, "mode": "check",
                         "address_space": guarded.address_space(limits, size),
                         "limits": {k: getattr(limits, k) for k in limits.__dataclass_fields__},
                         "bound_kernels": []}).encode("utf-8")
    proc = subprocess.run([sys.executable, "-P", "-m", "neuroscifi.artifacts.guarded"],
                          input=guarded._HEADER.pack(len(header)) + header + bytes(16), capture_output=True,
                          env={**os.environ, "PYTHONPATH": guarded._SRC, "OPENBLAS_NUM_THREADS": "1",
                               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"},     # as check() starts it
                          timeout=60, check=False)
    verdict = json.loads(proc.stdout.decode().splitlines()[-1])
    assert verdict["status"] == "no_memory_bound"
    assert "kind" not in verdict and "seconds" not in verdict      # nothing was decoded or timed
    # through the parent: it writes 8 MiB to a child that returns without reading them; subprocess.run must not raise
    monkeypatch.setattr(guarded, "MEMORY_BOUND_KERNELS", ())
    refused_unbounded(lambda: guarded.check(bytes(size), name="big.bin"))


PROG = """
import json, resource
from neuroscifi.artifacts import guarded
from neuroscifi.artifacts.types import Limits
resource.setrlimit(resource.RLIMIT_AS, ({soft}, {hard}))
memory, cpu = guarded._set_limits(Limits(), 896 << 20)
print(json.dumps([memory, list(resource.getrlimit(resource.RLIMIT_AS))]))
"""


def set_limits_in_a_child(soft, hard):
    """(memory, [soft, hard] after) of `_set_limits(Limits(), 896 MiB)` in a child interpreter whose RLIMIT_AS was
    (soft, hard) before: _set_limits lowers the limits of the process that calls it."""
    proc = subprocess.run([sys.executable, "-c", PROG.format(soft=soft, hard=hard)],
                          env={**os.environ, "PYTHONPATH": guarded._SRC}, capture_output=True, timeout=60, check=False)
    return json.loads(proc.stdout.decode().splitlines()[-1])


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_a_stricter_limit_already_in_force_counts_as_the_bound():
    memory, limit = set_limits_in_a_child(768 << 20, 768 << 20)
    assert memory == 768 << 20 and memory is not True
    assert limit == [768 << 20, 768 << 20]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_a_stricter_soft_limit_is_kept_too():
    memory, limit = set_limits_in_a_child(300 << 20, "resource.RLIM_INFINITY")
    assert memory == 300 << 20
    assert limit == [300 << 20, 300 << 20]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_a_refusal_for_memory_names_the_stricter_limit_that_was_reached(monkeypatch, guard_on):
    import resource
    hard = 200_000_000                                # 191 MiB, under the 888 MiB the guard asks for 60 MB
    real = subprocess.run

    def under_a_hard_limit(*a, **k):                  # the child starts with this limit already in force
        return real(*a, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (hard, hard)), **k)
    monkeypatch.setattr(guarded.subprocess, "run", under_a_hard_limit)
    with pytest.raises(Refused) as caught:
        guarded.check(bytes(60_000_000), name="big.bin")
    assert caught.value.rule == "resource_limit"
    assert str(caught.value) == ("reading this file needed more memory or time than is allowed here: 191 MiB / 25 s "
                                 "(it ran out of the memory allowed)")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the verdicts were recorded on Linux")
def test_on_linux_the_verdicts_are_those_of_main(guard_on):
    """The verdicts of honest inputs, minus `seconds`, `peak_kib` and `memory_bytes`, are those `main` gave at
    9621082, recorded in guard_verdicts_main.json by `guarded.check(data, name=..., summary=mode == "summary")` for
    CSV as t.csv and png(4, 3) as t.png in both modes, run with PYTHONPATH on a copy of `main`'s src (MS-04 test 4)."""
    expected = json.loads((Path(__file__).parent / "guard_verdicts_main.json").read_text())
    for key, data, name in (("csv", CSV, "t.csv"), ("png", png(4, 3), "t.png")):
        for mode in ("check", "summary"):
            verdict = guarded.check(data, name=name, summary=mode == "summary")
            assert {k: v for k, v in verdict.items() if k not in ("seconds", "peak_kib", "memory_bytes")} \
                == expected[f"{key}/{mode}"], f"{key}/{mode}"


UNDER = """
import json, resource, sys, time
from neuroscifi.artifacts import guarded
from neuroscifi.artifacts.types import Limits, Refused
started = []
real = guarded.subprocess.run
guarded.subprocess.run = lambda *a, **k: started.append(1) or real(*a, **k)
{setup}
data = open(sys.argv[1], "rb").read()
resource.setrlimit(resource.RLIMIT_AS, ({soft}, resource.RLIM_INFINITY))
t = time.monotonic()
try:
    guarded.check(data, name=sys.argv[2], limits=Limits(max_seconds=1.0))
    out = {{"rule": None}}
except Refused as error:
    out = {{"rule": error.rule, "text": str(error)}}
out |= {{"seconds": time.monotonic() - t, "started": len(started)}}
print(json.dumps(out))
"""


def check_under_a_soft_limit(tmp_path, soft, data, name, setup=""):
    """What `guarded.check` does in a parent process whose soft RLIMIT_AS is `soft` (the child inherits it). A process
    of its own: the pytest process never runs under that limit."""
    path = tmp_path / name
    path.write_bytes(data)
    proc = subprocess.run([sys.executable, "-c", UNDER.format(soft=soft, setup=setup), str(path), name],
                          env={**os.environ, "PYTHONPATH": guarded._SRC, "OPENBLAS_NUM_THREADS": "1",
                               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"},     # as check() starts its child
                          capture_output=True, timeout=120, check=False)
    lines = proc.stdout.decode().splitlines()
    assert lines, proc.stderr.decode()[-2000:]
    return json.loads(lines[-1])


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_a_bound_too_small_for_the_child_refuses_at_once_without_a_child(tmp_path):
    out = check_under_a_soft_limit(tmp_path, 80_000_000, CSV, "t.csv")
    assert out["rule"] == "guard_unavailable"
    assert out["text"] == ("this file was not read: the memory limit in force here (76 MiB) is too small for the "
                           "separate process that reads files safely; the file is kept, not read")
    assert out["seconds"] < 2 and out["started"] == 0


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_a_refusal_before_the_child_answered_names_the_bound_in_force(tmp_path):
    out = check_under_a_soft_limit(tmp_path, 160_000_000, CSV, "t.csv",
                                   setup="guarded.wall_seconds = lambda limits: 0.01")
    assert out["rule"] == "resource_limit"
    assert out["text"] == ("reading this file needed more memory or time than is allowed here: 153 MiB / 0.01 s "
                           "(stopped after the time allowed)")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS is enforced on Linux")
def test_above_the_floor_a_refusal_for_memory_is_still_the_true_one(tmp_path):
    out = check_under_a_soft_limit(tmp_path, 160_000_000, png(4000, 6000), "big.png")    # 72 MB of pixels
    assert out["rule"] == "resource_limit" and out["started"] == 1
    assert out["text"] == ("reading this file needed more memory or time than is allowed here: 153 MiB / 6 s "
                           "(it ran out of the memory allowed)")


def test_off_the_allow_list_a_refusal_before_the_answer_names_no_size(monkeypatch, guard_on):
    monkeypatch.setattr(guarded, "MEMORY_BOUND_KERNELS", ())
    monkeypatch.setattr(guarded, "wall_seconds", lambda limits: 0.01)
    refused_unbounded(lambda: guarded.check(CSV, name="t.csv"))
