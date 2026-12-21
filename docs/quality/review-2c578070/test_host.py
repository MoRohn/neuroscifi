"""Paired development probe of the stack's own stub, with its expected catalog pinned."""

import sys

sys.path.insert(0, "tests")
from test_service_contract import contract, statuses, run, world  # noqa: F401


def test_host_voice(world):  # noqa: F811
    expected = contract.load_rows()["entries"]
    print("Detected", contract._provided_entries(), "fixture", expected["asr"])
    for entries in (None, expected):
        issues = {
            k: v
            for k, v in statuses(run(world, expected=entries)).items()
            if v not in ("pass", "not_applicable")
        }
        print("Auto" if entries is None else "Pinned", issues)
        if entries:
            assert not issues
