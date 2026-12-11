"""Host-only: the AT-SPI reader against a throwaway GTK application on a private accessibility bus (NERVOUS SPEC
section 18.4). Runs only with NSF_NERVOUS_HOST=1; otherwise, or when a piece is missing on this machine, it skips
with the reason.

The probe runs under `dbus-run-session` with a private bus configuration that activates nothing, a scratch HOME and
XDG_RUNTIME_DIR, and an environment built from scratch (only PATH, LANG and the scratch paths), so it cannot reach
your session's bus, display or accessibility bus. Its display server is GTK's broadway bound to 127.0.0.1."""

from __future__ import annotations

import glob
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

HERE = Path(__file__).parent
SRC = HERE.parents[2] / "src"
PROBE = HERE / "atspi_probe.py"
SYSTEM_PYTHON = "/usr/bin/python3"
BUS_CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir={dir}</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""


def _missing() -> str | None:
    if os.environ.get("NSF_NERVOUS_HOST") != "1":
        return "host-only probe: set NSF_NERVOUS_HOST=1 to run it"
    if not shutil.which("dbus-run-session"):
        return "dbus-run-session is not installed"
    launchers = [p for pattern in ("/usr/lib*/at-spi2-core/at-spi-bus-launcher", "/usr/libexec/at-spi-bus-launcher",
                                   "/usr/lib*/at-spi-bus-launcher") for p in glob.glob(pattern)]
    if not launchers:
        return "at-spi-bus-launcher is not installed (looked under /usr/lib*/at-spi2-core/, /usr/libexec, /usr/lib*)"
    if not shutil.which("broadwayd"):
        return "GTK 3's broadwayd is not installed (the probe needs a display that shows no window)"
    if not os.path.exists(SYSTEM_PYTHON):
        return f"{SYSTEM_PYTHON} is not installed"
    check = subprocess.run([SYSTEM_PYTHON, "-s", "-c", "import gi; gi.require_version('Atspi', '2.0'); "
                            "gi.require_version('Gtk', '3.0')"], capture_output=True, timeout=30, env={"PATH": "/usr/bin"})
    if check.returncode != 0:
        return f"{SYSTEM_PYTHON} cannot import gi with Atspi 2.0 and Gtk 3.0"
    return None


MISSING = _missing()


@pytest.mark.skipif(MISSING is not None, reason=MISSING or "")
def test_atspi_live(tmp_path):
    home, runtime = tmp_path / "h", tmp_path / "r"
    home.mkdir()
    runtime.mkdir(mode=0o700)
    config = tmp_path / "bus.conf"
    config.write_text(BUS_CONFIG.format(dir=runtime), encoding="utf-8")
    out, recorded = tmp_path / "result.json", tmp_path / "recorded.json"
    env = {"PATH": "/usr/bin:/bin", "LANG": os.environ.get("LANG", "C.UTF-8"), "HOME": str(home),
           "XDG_RUNTIME_DIR": str(runtime), "XDG_CONFIG_HOME": str(home / "c"), "XDG_CACHE_HOME": str(home / "k"),
           "XDG_DATA_HOME": str(home / "d"), "GSETTINGS_BACKEND": "memory", "PYTHONPATH": str(SRC)}
    argv = ["dbus-run-session", f"--config-file={config}", "--", SYSTEM_PYTHON, "-s", str(PROBE), "probe",
            "--out", str(out), "--record", str(recorded)]
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, timeout=120)
    assert out.exists(), done.stderr.decode(errors="replace")[-2000:]
    result = json.loads(out.read_text(encoding="utf-8"))
    print(json.dumps(result, indent=1))
    if "skip" in result:
        pytest.skip(result["skip"])
    assert "error" not in result, result
    steps = {s["step"]: s for s in result["steps"]}
    assert steps["available"]["reason"] is None, steps["available"]
    assert result["ok"], result
    secret = steps["secret"]
    assert secret["found"] >= 1 and secret["value"] == [None] * secret["found"] and not secret["leaked"]
    assert steps["activate Save"]["result"] == "performed"
    before = {(e["role"], e["name"]): e for e in steps["perceive"]["entities"]}
    after = {(e["role"], e["name"]): e for e in steps["after"]["entities"]}
    assert before[("text", "Title")]["value"] == "Groceries", before
    assert any(e["name"] == "Saved" for e in after.values()), after               # the Save action ran
    assert after[("text", "Title")]["value"] == "Shopping"                         # set_text reached the entry
    assert "checked" in after[("check_box", "Wrap lines")]["states"]               # the toggle flipped it
    assert steps["toggle Wrap lines"]["result"] == "performed"
    assert "probe-passphrase-5521" not in recorded.read_text(encoding="utf-8")
