"""The day's snapshot (sleep_snapshots, S1-C): one dated row a day while sleep is on, written at closing; a copy of
numbers other builders returned, each field equal to what the builder it names returned (spec 16)."""

import json

import pytest

from neuroscifi import self_description
from neuroscifi.instance import store
from neuroscifi.mcs import competence
from neuroscifi.sleep import agenda, cycle, refs, snapshot
from sleep_testkit import (
    DAY,
    T0,
    create,
    finish,
    research_on,
    rows,
    run_cycle,
    sleep_on,
    tasks,
)


@pytest.fixture
def db(tmp_path):
    conn = create(tmp_path / "i.sqlite")
    sleep_on(conn)
    yield conn
    conn.close()


def _numbers_only(value):
    """Every leaf is a number or a boolean (no text, no list)."""
    if isinstance(value, dict):
        return all(
            refs.allowed(k, key=True) and _numbers_only(v) for k, v in value.items()
        )
    return isinstance(value, (int, float))


def _every_number(value):
    """Every number (and true/false) of a builder's value, nested objects kept, a record id left out: what the
    snapshot must hold of it, so a dropped key is seen (S1C_REVIEW, test adequacy)."""
    out = {}
    for key, item in value.items():
        if refs.BARE_ID_KEYS.fullmatch(key):
            continue
        if isinstance(item, (int, float)):
            out[key] = item
        elif isinstance(item, dict) and _every_number(item):
            out[key] = _every_number(item)
    return out


@pytest.mark.parametrize(
    "observe", [False, True], ids=["mcs_observe_off", "mcs_observe_on"]
)
def test_every_snapshot_field_equals_what_the_builder_it_names_returned(
    db, monkeypatch, observe
):
    research_on(db, monkeypatch)
    store.set_config(db, {"mcs_observe": observe}, T0)
    cycle.advance(db, T0 + 60)
    row = cycle.current(db)
    now = T0 + 90
    record = snapshot.build(db, row, now)
    built = self_description.build(
        db, store.database_path(db), now, scope="owner", development=False
    )
    for (
        section,
        name,
    ) in (
        snapshot.FIELDS
    ):  # every number the builder returned, under its own key, and nothing else
        value = built[section][name]["value"]
        copied = record["self_description"][f"{section}.{name}"]
        assert copied and copied == _every_number(value), (section, name)
    assert record["cycle"]["spent"] == {
        k: v for k, v in cycle.spent_now(db, row).items()
    }
    size = record["cycle"]["size"]
    assert size == snapshot.size(db)
    assert (
        size["file_bytes"]
        == db.execute("PRAGMA page_count").fetchone()[0]
        * db.execute("PRAGMA page_size").fetchone()[0]
    )
    assert size["rows"] == {
        t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in snapshot.SIZE_TABLES
    }
    assert record["cycle"]["agenda"] == agenda.counts(db)
    assert record["cycle"]["linked"] == {"queued": 2}
    assert record["mcs_observe"] is observe
    if observe:
        reg = competence.registry(db, as_of=now)
        assert record["competence"]["families"] == {
            f["family"]: f["n"] for f in reg["families"]
        }
        assert record["competence"]["strata"] == len(reg["strata"])
        assert record["competence"]["measured"] == sum(
            1 for s in reg["strata"] if "score" in s
        )
        assert record["competence"]["not_enough"] == sum(
            1 for s in reg["strata"] if "status" in s
        )
        assert set(record["competence"]) == {
            "families",
            "strata",
            "measured",
            "not_enough",
            "settled_by_the_system_itself",
        }
        assert (
            record["competence"]["settled_by_the_system_itself"]
            == reg["settled_by_the_system_itself"]
        )
    else:
        assert "competence" not in record
    assert _numbers_only(record)
    refs.checked(record, strict=True)


def test_one_row_a_day_written_at_closing_and_refreshed_by_a_second_cycle_that_day(
    db, monkeypatch
):
    research_on(db, monkeypatch)
    run_cycle(
        db, T0 + 60, until=lambda n: n == 1 and [finish(db, t) for t, *_ in tasks(db)]
    )
    (day,) = [s["day"] for s in snapshot.listing(db)]
    assert day == "2027-01-15" and rows(db, "sleep_snapshots") == 1
    first = cycle.history(db)[0]
    stored = snapshot.get(db, day)
    step = json.loads(
        db.execute(
            "SELECT result FROM sleep_steps WHERE cycle_id=? AND step='snapshot.read'",
            (first["id"],),
        ).fetchone()[0]
    )
    assert stored["record"] == step["record"] and stored["cycle"] == first["id"]
    assert stored["record"]["cycle"]["linked"] == {"completed": 2}
    opened = cycle.start_now(
        db, T0 + 3 * 3600, by="owner:test"
    )  # a second cycle, the same day
    run_cycle(db, T0 + 3 * 3600)
    assert (
        rows(db, "sleep_snapshots") == 1
        and snapshot.get(db, day)["cycle"] == opened["cycle"]
    )
    run_cycle(
        db,
        T0 + DAY + 60,
        until=lambda n: [finish(db, t) for t, s, *_ in tasks(db) if s == "queued"],
    )
    assert [s["day"] for s in snapshot.listing(db)] == ["2027-01-16", "2027-01-15"]
    assert snapshot.previous(db, "2027-01-16")["day"] == "2027-01-15"


def test_the_day_is_the_local_date_of_the_windows_start(db):
    sleep_on(db, timezone="America/Los_Angeles")
    row = {"window_start": T0}  # 08:00 UTC = 00:00 PST
    assert snapshot.day_of(db, row) == "2027-01-15"
    assert snapshot.day_of(db, {"window_start": T0 - 60}) == "2027-01-14"


def test_rows_are_kept_by_count(db, monkeypatch):
    monkeypatch.setattr(snapshot, "KEEP", 3)
    with store.write(db):
        for n in range(5):
            snapshot.write(
                db, "slc_" + "a" * 32, f"2027-01-1{n}", {"cycle": {"rows": n}}, T0 + n
            )
    assert [s["day"] for s in snapshot.listing(db)] == [
        "2027-01-14",
        "2027-01-13",
        "2027-01-12",
    ]


def test_numbers_keeps_registered_numbers_only():
    value = {
        "knowledge": 3,
        "goals": ["the owner's goal"],
        "statement": "a statement",
        "nested": {"tasks": 2},
        "accepted_knowledge": 1,
        "task_id": 7,
        "flag": True,
    }
    assert snapshot.numbers(value) == {"knowledge": 3, "accepted_knowledge": 1}


def test_no_snapshot_while_sleep_is_off(tmp_path, monkeypatch):
    db = create(tmp_path / "off.sqlite")
    sleep_on(db, enabled=False)
    research_on(db, monkeypatch)
    assert cycle.advance(db, T0 + 60) == {"action": "off"}
    assert rows(db, "sleep_snapshots") == 0
    db.close()
