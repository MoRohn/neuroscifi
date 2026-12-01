"""The code of BEFORE (the commit lane 1-A started from: schema 21, no MCS in the product), read from git into a folder,
and how to run a script with it in a subprocess that reaches no setting of the host."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
BEFORE = "c2c7a78"


def extract(where):
    """BEFORE's src/neuroscifi under `where`; returns the folder to put on PYTHONPATH."""
    packed = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", BEFORE, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    return Path(where) / "src"


def run(src, where, *argv, timeout=600):
    """python *argv with BEFORE's code (`src`) first on the path, HOME and XDG folders inside `where`."""
    where = Path(where)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NSF_", "PYTHON", "XDG_"))}
    env |= {"PYTHONPATH": str(src), "HOME": str(where), "XDG_CONFIG_HOME": str(where / "config"),
            "XDG_DATA_HOME": str(where / "data"), "XDG_STATE_HOME": str(where / "state"),
            "XDG_RUNTIME_DIR": str(where / "run")}
    return subprocess.run([sys.executable, *map(str, argv)], env=env, cwd=where, capture_output=True, text=True,
                          check=True, timeout=timeout)
