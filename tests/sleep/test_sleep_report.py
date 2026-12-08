"""The wake report (sleep/report.py, S1-C), its read functions, `nsf sleep report` and `nsf sleep agenda`, and the
`sleep` section of self_description, present only while sleep is on."""

import json
import shutil
import time

import pytest

from neuroscifi import cli, self_description
from neuroscifi.instance import store
from neuroscifi.sleep import agenda, cli as sleep_cli, cycle, refs, report
from sleep_testkit import T0, create, finish, research_on, run_cycle, sleep_on, tasks


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "i.sqlite"
    db = create(path)
    sleep_on(db)
    monkeypatch.setattr(sleep_cli, "_now", lambda: T0 + 7200)
    yield db, path
    db.close()


def nsf(path, *args, json_=False):
    return cli.main(["sleep", *args, "--db", str(path)] + (["--json"] if json_ else []))


def _slept(db, monkeypatch):
    research_on(db, monkeypatch)
    run_cycle(
        db,
        T0 + 60,
        until=lambda n: (
            n == 1
            and [
                finish(db, t, consolidation={"provisional": [3]}, sources=("page",))
                for t, *_ in tasks(db)
            ]
        ),
    )
    return cycle.history(db)[0]


def test_the_report_is_stored_with_the_cycle_and_read_by_id_or_as_the_last(
    individual, monkeypatch
):
    db, _ = individual
    assert report.last(db) is None
    row = _slept(db, monkeypatch)
    found = report.last(db)
    assert (
        found == report.of(db, row["id"]) and report.of(db, "slc_" + "0" * 32) is None
    )
    assert set(found) == {
        "cycle",
        "state",
        "trigger",
        "opened_at",
        "closed_at",
        "close_reason",
        "spent",
        "wake",
    }
    wake = found["wake"]
    assert set(wake) == {
        "version",
        "cycle",
        "trigger",
        "close_reason",
        "phases",
        "lines",
    }
    assert wake["cycle"] == row["id"] and wake["close_reason"] == "work_done"
    assert set(wake["phases"]) == {
        "reflect",
        "consolidate",
        "discover",
        "synthesise",
        "improve",
        "close",
    }
    assert (
        wake["phases"]["discover"]["failed"] == 0
        and wake["phases"]["discover"]["done"] >= 1
    )
    assert row["report"]["opened_by"] if "opened_by" in row["report"] else True
    assert {"seen", "closing", "wake"} <= set(
        row["report"]
    )  # merged with the lifecycle's keys
    refs.checked(row["report"], strict=True)


def test_a_cancelled_cycle_has_no_wake_report(individual, monkeypatch):
    db, _ = individual
    research_on(db, monkeypatch)
    out = cycle.advance(db, T0 + 60)
    cycle.request(db, T0 + 120, "cancel", by="owner:test")
    found = report.of(db, out["cycle"])
    assert found["state"] == "cancelled" and found["wake"] is None
    assert {i["status"] for i in agenda.listing(db)} == {"deferred"}


def test_nsf_sleep_report_says_each_line_in_plain_words(
    individual, monkeypatch, capsys
):
    db, path = individual
    assert nsf(path, "report") == 0
    assert capsys.readouterr().out.strip() == "No cycle has closed yet."
    row = _slept(db, monkeypatch)
    assert nsf(path, "report") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"Cycle {row['id']} (schedule)") and out[0].endswith(
        "nothing was left to do."
    )
    assert "improve: no candidate policy is supported yet 0" in out
    assert any(
        line.startswith("discover: research tasks queued 1 (check a claim); task:")
        for line in out
    )
    assert any(
        line.startswith("discover: sources read 1; web pages 1; task:") for line in out
    )
    assert nsf(path, "report", "--cycle", row["id"], json_=True) == 0
    data = json.loads(capsys.readouterr().out)
    assert (
        data["report"] == report.of(db, row["id"])
        and data["policies"] == report.policies()
    )
    assert nsf(path, "report", "--cycle", "slc_" + "0" * 32) == 2
    assert "No cycle has the id" in capsys.readouterr().err


def test_nsf_sleep_agenda_lists_items_with_their_outcomes(
    individual, monkeypatch, capsys
):
    db, path = individual
    assert nsf(path, "agenda") == 0
    assert capsys.readouterr().out.strip() == "The agenda is empty."
    _slept(db, monkeypatch)
    assert nsf(path, "agenda") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "Agenda: kept (provisional) 2"
    assert (
        all(
            " question on knowledge:" in line
            and ": kept (provisional), tried 1, task:" in line
            for line in out[1:]
        )
        and len(out) == 3
    )
    assert nsf(path, "agenda", "--status", "deferred", json_=True) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["items"] == [] and data["counts"] == agenda.counts(db)
    assert nsf(path, "agenda", "--status", "lost") == 2


def test_every_word_the_report_can_hold_has_its_plain_words():
    assert set(sleep_cli.LINE_WORDS) == set(refs.LINES) | set(refs.REFLECTION_SECTIONS)
    assert set(refs.SKIPS) | set(refs.LINE_VALUES) - {"submit", "unreadable"} <= set(
        sleep_cli.SKIP_WORDS
    )
    assert set(sleep_cli.AGENDA_WORDS) == set(agenda.STATUSES)
    assert sleep_cli.WHY_WORDS["waiting"]


# ---- self_description -----------------------------------------------------------------------------------------------


def _described(db, now=T0 + 7200):
    return self_description.build(
        db, store.database_path(db), now, scope="owner", development=False
    )


def test_with_sleep_off_self_description_is_byte_for_byte_what_it_was_without_sleep(
    tmp_path, monkeypatch
):
    """S1C_REVIEW, test adequacy: the twin is byte equality. One individual, copied before sleep's setting is written,
    so its paths and instance id are the same; the wall clock held; the setting's write bumps the state version once,
    so the twin has one bare bump in its place."""
    folder, pristine = tmp_path / "ind", tmp_path / "pristine"
    folder.mkdir()
    create(folder / "i.sqlite").close()
    shutil.copytree(folder, pristine)
    monkeypatch.setattr(time, "time", lambda: T0 + 7200)

    def described(change):
        shutil.rmtree(folder)
        shutil.copytree(pristine, folder)
        db = store.open_existing(folder / "i.sqlite")
        change(db)
        out = json.dumps(_described(db), sort_keys=True).encode()
        db.close()
        return out

    def bump(db):
        with store.write(db):
            store.bump_state_version(db)

    without = described(bump)
    switched_off = described(lambda db: sleep_on(db, enabled=False))
    assert b'"sleep"' not in without and switched_off == without


def test_self_description_has_a_sleep_section_only_while_sleep_is_on(
    tmp_path, monkeypatch
):
    none = create(tmp_path / "none.sqlite")
    off = create(tmp_path / "off.sqlite")
    sleep_on(off, enabled=False)
    plain, switched_off = _described(none), _described(off)
    assert "sleep" not in plain and "sleep" not in switched_off
    assert set(plain) == set(switched_off) and plain["knows"] == switched_off["knows"]
    on = create(tmp_path / "on.sqlite")
    sleep_on(on)
    research_on(on, monkeypatch)
    run_cycle(
        on, T0 + 60, until=lambda n: n == 1 and [finish(on, t) for t, *_ in tasks(on)]
    )
    section = _described(on)["sleep"]
    assert (
        section["source"].startswith("sleep.cycle") and section["value"]["open"] is None
    )
    last = cycle.history(on)[0]
    assert section["value"]["last_closed"] == {
        "cycle": last["id"],
        "closed_at": last["closed_at"],
        "close_reason": "work_done",
    }
    assert (
        section["value"]["agenda"] == agenda.counts(on)
        and section["value"]["intensity"] == "standard"
    )
    assert section["value"]["next_window"]["start"] > T0
    for scope in ("agent",):
        assert "sleep" not in self_description.build(
            on, store.database_path(on), T0 + 7200, scope=scope
        )
    for conn in (none, off, on):
        conn.close()
