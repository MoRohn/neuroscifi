"""growth/discovery.py, the storage part: where research found something, and never the text."""
import sqlite3

import pytest

import growthkit as kit
from neuroscifi.growth import discovery, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance.errors import Conflict, ValidationError


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def test_a_source_is_written_once_per_version_with_every_task_that_retrieved_it(db):
    a, b = kit.task(db, 1), kit.task(db, 2)
    first = kit.source(db, 1, a, license="MIT", hints=[["edge_case", 3], ["workflow", 0, 5]])
    assert kit.source(db, 1, b, license="unknown") == first
    (held,) = discovery.sources(db)
    assert (held["license"], held["status"], held["hints"]) == ("MIT", "provisional", [["edge_case", 3], ["workflow", 0, 5]])
    assert {r for _, _, r in growth.refs(db, "source", first)} == {a, b}
    newer = kit.source(db, 1, a, version="1.3.0", content_digest="f" * 64)
    assert newer != first and len(discovery.sources(db, status="provisional")) == 2


def test_the_same_text_elsewhere_is_written_as_unchanged(db):
    task = kit.task(db, 1)
    kit.source(db, 1, task)
    kit.source(db, 2, task, content_digest=f"{1:064x}")
    assert [s["status"] for s in discovery.sources(db)] == ["provisional", "unchanged"]


def test_the_moves_of_a_source(db):
    task, n = kit.task(db, 1), 0
    for old in vocab.SOURCE_STATES:
        for new in vocab.SOURCE_STATES:
            if old == new:
                continue
            n += 1
            sid = kit.source(db, n, task, status=old)
            if (old, new) in vocab.SOURCE_TRANSITIONS:
                discovery.set_status(db, sid, old, new)
                with pytest.raises(Conflict):
                    discovery.set_status(db, sid, old, new)
            else:
                with pytest.raises(ValidationError):
                    discovery.set_status(db, sid, old, new)
                with pytest.raises(sqlite3.IntegrityError):
                    kit.write(db, "UPDATE growth_sources SET status=? WHERE id=?", (new, sid))


@pytest.mark.parametrize("change", [
    {"type": "blog"}, {"evidence": "hearsay"}, {"license": "Do what you like"}, {"status": "liked"},
    {"hints": [["edge_case", 99]]}, {"hints": [["edge_case"]]}, {"hints": [["edge_case", True]]},
    {"hints": [["idea", 1]]}, {"url": "file:///etc/passwd"}, {"url": "https://example.org/a b"},
    {"version": "1.0 (see notes)"}, {"upstream": "example"}, {"content_digest": "short"},
])
def test_no_text_of_a_page_is_stored(db, change):
    task = kit.task(db, 1)
    with pytest.raises((ValidationError, sqlite3.IntegrityError)):
        kit.source(db, 1, task, **change)
    assert discovery.sources(db) == [] and kit.refs(db) == set()
