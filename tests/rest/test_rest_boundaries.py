"""The boundaries of the rest package: rest -> growth -> nervous, and nothing that observes or calls it. The scans are
tests/growth/growth_scans.py's."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import growth_scans as scans  # noqa: E402

SEAMS = ("growth", *scans.SEAMS)                        # growth too is reached inside a function only
# Who may import rest/config's writer: nothing yet; the owner's surfaces join this list with their package.
SETTINGS_WRITERS = {"rest/config.py"}


def test_rest_reaches_growth_and_nervous_inside_functions_and_nothing_else_of_the_mind():
    found = scans.sources("rest")
    assert len(found) >= 4
    assert {rel: bad for rel, source in found.items() if (bad := scans.problems(source, rel, seams=SEAMS))} == {}


@pytest.mark.parametrize("source", [
    "from ..growth import queue\n", "from ..nervous import record\n", "def f():\n    from ..learning import cycle\n",
    "def f():\n    from ..sleep import cycle\n", "def f():\n    from ..mcs import status\n",
    "from importlib import import_module\n\nimport_module('neuroscifi.learning')\n",
])
def test_the_scan_catches_a_planted_violation(source):
    assert scans.problems(source, "rest/planted.py", seams=SEAMS)


def test_the_scan_lets_a_lazy_import_through():
    assert not scans.problems("def f():\n    from ..growth import queue\n", "rest/planted.py", seams=SEAMS)


def names_the_writer(source, rel):
    return any(module in ("neuroscifi.rest.config.write_row", "neuroscifi.rest.config", "neuroscifi.rest.config.META_KEY")
               for module, _ in scans.imported(source, rel)) and "write_row" in source


def test_only_the_settings_module_writes_the_settings_row():
    found = {rel for rel, source in scans.sources().items()
             if names_the_writer(source, rel) or (rel.startswith("rest/") and any(t == "meta" for t, _ in
                                                                                scans.written(source)))}
    assert found == SETTINGS_WRITERS
    assert names_the_writer("def f(db):\n    from ..rest import config\n    config.write_row(db, 1, 2, by='x')\n",
                            "webcortex/planted.py")
