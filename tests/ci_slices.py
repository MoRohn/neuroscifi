"""One pytest run as several jobs side by side. On a CI runner the gate's tests do not fit one job's hour
(scripts/ci_shards.py says why), so a job sets NSF_TEST_SLICE and tests/conftest.py keeps its part of what the run
collected:

    "2/3"         every third test FILE, starting at the second: a file's tests stay together and in their order
    "2/3:tests"   every third TEST, starting at the second: for one file that is too long by itself

The n slices of a run are disjoint and together they are the whole run, whatever was collected: a test file added
tomorrow lands in one of them without anybody listing it. Without the variable nothing is sliced."""
import re

FORM = re.compile(r"(\d+)/(\d+)(:tests)?")


def parse(spec: str) -> tuple:
    """(i, n, by_test) of "i/n" or "i/n:tests", with 1 <= i <= n."""
    found = FORM.fullmatch(spec.strip())
    if not found or not 1 <= int(found[1]) <= int(found[2]):
        raise ValueError(f'NSF_TEST_SLICE must look like "2/3" or "2/3:tests" (the part, then how many), not {spec!r}')
    return int(found[1]), int(found[2]), bool(found[3])


def split(items: list, spec: str, file_of) -> tuple:
    """(kept, dropped) of the collected items for this slice, each in collection order."""
    i, n, by_test = parse(spec)
    if by_test:
        mine = [k % n == i - 1 for k in range(len(items))]
    else:
        order = {}
        for item in items:
            order.setdefault(file_of(item), len(order))
        mine = [order[file_of(item)] % n == i - 1 for item in items]
    return [item for item, m in zip(items, mine) if m], [item for item, m in zip(items, mine) if not m]
