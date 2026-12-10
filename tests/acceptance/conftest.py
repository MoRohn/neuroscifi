"""The MCS look tool's tests (tests/acceptance/test_mcs_*.py) run with none of the variables the tool refuses in its
own shell (pinned.TOOL_VARIABLES, pinned.TOOL_PREFIXES; pass 10b): a developer's OMP_NUM_THREADS, or a PYTHONPATH that
points at an exported tree, is not a fault of the code under test. A test of the refusal sets the variable itself,
after this fixture has run."""
import os

import pytest


@pytest.fixture(autouse=True)
def no_read_only_copy_left(request):
    """The learning driver's source copies are read-only (driver.source_copy): give them write permission back and
    remove them before the temporary folder is torn down, whatever the test did."""
    if not request.node.path.name.startswith("test_learning_") or "tmp_path" not in request.fixturenames:
        yield
        return
    folder = request.getfixturevalue("tmp_path")
    yield
    from neuroscifi.acceptance.learning import driver
    for manifest in folder.rglob("source/MANIFEST.json"):
        driver.release_copy(manifest.parent.parent)


@pytest.fixture(autouse=True)
def no_variable_the_look_tool_refuses(request, monkeypatch):
    if not request.node.path.name.startswith("test_mcs_"):
        yield
        return
    from neuroscifi.acceptance.mcs import pinned
    for name in [k for k in os.environ if k in pinned.TOOL_VARIABLES or k.startswith(pinned.TOOL_PREFIXES)]:
        monkeypatch.delenv(name)
    yield
