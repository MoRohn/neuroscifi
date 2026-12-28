"""The boundaries of the growth package, by AST scans over src/, each proved on planted source."""
import pytest

import growth_scans as scans
from neuroscifi.instance import schema


def test_growth_imports_neither_rest_nor_what_observes_or_calls_it():
    found = scans.sources("growth")
    assert len(found) >= 8
    assert {rel: bad for rel, source in found.items() if (bad := scans.problems(source, rel, never=("rest",)))} == {}


@pytest.mark.parametrize("source", [
    "from ..learning import cycle\n", "def f():\n    from ..learning.cycle import once\n", "from .. import mcs\n",
    "def f():\n    import neuroscifi.foresight.config\n", "def f():\n    from ..rest import observe\n",
    "from ..nervous import record\n", "from ..webcortex import projects\n", "from ..sleep import cycle\n",
    "import importlib\n\ndef f():\n    return importlib.import_module('neuroscifi.learning.cycle')\n",
    "def f():\n    return __import__('neuroscifi.mcs')\n",
])
def test_the_import_scan_catches_a_planted_violation(source):
    assert scans.problems(source, "growth/planted.py", never=("rest",))


@pytest.mark.parametrize("source", ["def f():\n    from ..nervous import record\n", "from ..instance import store\n",
                                    "from . import vocab\n", "import json\n"])
def test_the_import_scan_lets_the_seams_through(source):
    assert not scans.problems(source, "growth/planted.py", never=("rest",))


def test_every_table_of_schema_42_has_one_writer():
    assert set(scans.WRITERS) == set(schema.GROWTH_TABLES + schema.REST_TABLES + schema.NERVOUS_GROWTH_TABLES)
    everything = scans.sources()
    assert scans.foreign_writes(everything) == set()
    # each table is written where the list says, or by the insert of a restore only in a module that also deletes it
    for table, rel in scans.WRITERS.items():
        assert table in {t for t, _ in scans.written(everything[rel])}, table


@pytest.mark.parametrize("rel, source", [
    ("webcortex/planted.py", "def f(db):\n    db.execute('DELETE FROM growth_steps')\n"),
    ("growth/store.py", "def f(db):\n    db.execute('UPDATE growth_days SET research=0')\n"),
    ("rest/observe.py", "X = 'INSERT OR IGNORE INTO rest_periods(id) VALUES(1)'\n"),
    ("growth/planted.py", "def f(db, table):\n    db.execute(f'UPDATE {table} SET state=1')\n"),
    ("sleep/planted.py", "def f(db, sets):\n    db.execute(f'UPDATE nervous_reviews SET {sets}')\n"),
])
def test_the_writer_scan_catches_a_planted_violation(rel, source):
    assert {r for r, _ in scans.foreign_writes({rel: source})} == {rel}
