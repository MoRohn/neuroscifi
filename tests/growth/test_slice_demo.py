"""scripts/continual/slice_demo.py: the slice as a person plays it, on a scratch profile and never on their own."""
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "continual" / "slice_demo.py"
REAL = Path(pwd.getpwuid(os.getuid()).pw_dir)


def demo(tmp_path, *argv, **env):
    home = tmp_path / "h"
    home.mkdir(exist_ok=True)
    (home / "keep").touch()
    clean = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp_path), "LANG": "C.UTF-8",
             "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, str(SCRIPT), *argv], env=clean | env, cwd=tmp_path, capture_output=True,
                          text=True, timeout=300)


def test_the_slice_from_three_requests_through_a_rest_period_to_the_fourth(tmp_path):
    out = tmp_path / "rows.json"
    ran = demo(tmp_path, "--profile", str(tmp_path / "p"), "--out", str(out))
    assert ran.returncode == 0, ran.stdout + ran.stderr
    rows = json.loads(out.read_text())
    asked = rows["requests"]
    assert [r["outcome"] for r in asked] == ["verified"] * 4 and all(r["seen_on_disk"] for r in asked)
    assert [r["by_a_skill"] for r in asked] == [False] * 3 + [True]
    assert [r["model_calls"] for r in asked] == [3, 3, 3, 1]
    assert rows["before_the_gap_was_long_enough"] == {"minutes": 29, "periods": 0, "why": "gap_short"}
    (rested,) = rows["periods"]
    assert rested["close_reason"] == "no_work" and rested["steps"] == ["plan", "induce", "trial", "gate"]
    assert rested["model_calls"] == 0 and 1800 <= rested["gap_seconds"] < 1900
    assert rows["trial_operations"]["used"] == rested["operations"] == rows["skill"]["sandbox_trials"] > 0
    assert rows["trial_operations"]["limit"] == 400
    assert rows["skill"]["state"] == "active"
    # one need links the three requests, the period's steps, the skill and its first use
    link = rows["link"]
    assert link["evidence"] == [r["episode"] for r in asked[:3]] and link["decided_by"] == f"skill:{rows['skill']['id']}"
    assert asked[3]["skill"] == rows["skill"]["id"]
    assert rows["passed"] is True and "model calls" in ran.stdout and "Scripted model" in ran.stdout


@pytest.mark.parametrize("argv, env", [
    ((), {"HOME": str(REAL)}),
    ((), {"XDG_DATA_HOME": str(REAL / ".local/share")}),
    ((), {"XDG_CONFIG_HOME": str(REAL / ".config")}),
    ((), {"NSF_DB": str(REAL / ".local/share/neuroscifi/neuroscifi.sqlite")}),
    (("--profile", str(REAL / ".local/share/neuroscifi")), {}),
    (("--profile", str(REAL)), {}),
])
def test_it_refuses_the_real_account(tmp_path, argv, env):
    """Nothing is made: it ends before it imports the product. (The paths are only compared, never opened.)"""
    ran = demo(tmp_path, *(argv or ("--profile", str(tmp_path / "p"))), **env)
    assert ran.returncode == 2 and ran.stdout == "" and "Traceback" not in ran.stderr
    assert ran.stderr.startswith("slice_demo: ") and "Nothing was started" in ran.stderr
    assert not (tmp_path / "p").exists()


def test_it_refuses_a_link_to_the_real_account_and_a_folder_in_use(tmp_path):
    (tmp_path / "link").symlink_to(REAL)
    assert demo(tmp_path, "--profile", str(tmp_path / "p"), HOME=str(tmp_path / "link")).returncode == 2
    (tmp_path / "used").mkdir()
    (tmp_path / "used" / "mine.txt").write_text("mine")
    ran = demo(tmp_path, "--profile", str(tmp_path / "used"))
    assert ran.returncode == 2 and "is not empty" in ran.stderr
    assert [p.name for p in (tmp_path / "used").iterdir()] == ["mine.txt"]
