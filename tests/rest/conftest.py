from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import restkit  # noqa: E402
from neuroscifi.resources import policy  # noqa: E402
from neuroscifi.rest import run  # noqa: E402


@pytest.fixture
def machine(monkeypatch):
    machine = restkit.Machine()
    monkeypatch.setattr(run, "moment", machine)
    monkeypatch.setattr(run, "_WALL", {})
    return machine


@pytest.fixture
def gate(monkeypatch):
    """The background gate's verdict, open until a test changes it."""
    verdict = {"allowed": True, "reason": None, "why": None}
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: verdict)
    return verdict


@pytest.fixture
def rest(tmp_path, machine, gate):
    rest = restkit.Rest(tmp_path / "i.sqlite", machine)
    yield rest
    rest.db.close()
