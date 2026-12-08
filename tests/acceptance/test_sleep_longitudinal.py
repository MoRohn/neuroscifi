"""scripts/sleep_longitudinal.py (package S2-B; PREREGISTRATION section 8): on a scratch individual with 0, 7 and 30
snapshot rows it reports the windows the rows cover and prints "not run" for the others; it opens the file read only
and computes nothing it has no data for."""

import datetime
import importlib.util
import json
from pathlib import Path

import pytest

from neuroscifi.instance import store

ROOT = Path(__file__).resolve().parents[2]
T0 = 1_800_000_000.0
DAY = 86_400.0


def _script():
    spec = importlib.util.spec_from_file_location(
        "sleep_longitudinal", ROOT / "scripts" / "sleep_longitudinal.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


longitudinal = _script()


def _individual(tmp_path, rows: int) -> Path:
    """A scratch individual with `rows` completed cycles, one snapshot a day on consecutive days, and one missed
    window; record i holds {"tasks": {"done": i}, "agenda": {"kept_provisional": 2 * i}, "ids": ["knowledge:1"]}."""
    path = tmp_path / "ind.sqlite"
    db = store.create(path, T0 - 40 * DAY, note="S2-B longitudinal test")
    with store.write(db):
        for i in range(rows):
            cid = "slc_" + f"{i:032x}"
            at = T0 + i * DAY
            db.execute(
                "INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                "closed_at,close_reason) VALUES(?,?,?,?,'manual','completed','standard','{}',?,'work_done')",
                (cid, at, at, at + 3600, at + 60),
            )
            day = datetime.datetime.fromtimestamp(at, datetime.UTC).date().isoformat()
            db.execute(
                "INSERT INTO sleep_snapshots(day,cycle_id,created_at,record) VALUES(?,?,?,?)",
                (
                    day,
                    cid,
                    at + 60,
                    json.dumps(
                        {
                            "tasks": {"done": i},
                            "agenda": {"kept_provisional": 2 * i},
                            "ids": ["knowledge:1"],
                        },
                        separators=(",", ":"),
                    ),
                ),
            )
        if rows:
            at = T0 + (rows - 2) * DAY + 3 * 3600
            db.execute(
                "INSERT INTO sleep_cycles(id,opened_at,window_start,window_end,trigger,state,intensity,budget,"
                "closed_at,close_reason) VALUES(?,?,?,?,'schedule','missed','standard','{}',?,'missed')",
                ("slc_" + "f" * 32, at, at, at + 3600, at),
            )
    db.close()
    return path


def _run(path, capsys):
    before = path.read_bytes()
    assert longitudinal.main([str(path)]) == 0
    assert path.read_bytes() == before  # read only
    return capsys.readouterr().out


def test_no_snapshot_prints_not_run_for_every_window(tmp_path, capsys):
    out = _run(_individual(tmp_path, 0), capsys)
    assert out.splitlines() == [
        "snapshots: 0",
        "7-day window: not run",
        "14-day window: not run",
        "30-day window: not run",
    ]


def test_seven_days_report_the_seven_day_window_only(tmp_path, capsys):
    path = _individual(tmp_path, 7)
    out = _run(path, capsys)
    assert "14-day window: not run" in out and "30-day window: not run" in out
    rep = longitudinal.report(longitudinal.read(path))
    week = rep["windows"]["7-day"]
    assert week["days_with_snapshot"] == 7 and week["cycles_by_state"] == {
        "completed": 7
    }
    assert week["missed_windows_utc"] == 1
    # record i holds tasks.done = i: over days 0..6 first 0, last 6; agenda twice that
    assert week["numbers"]["tasks.done"] == {
        "first": 0,
        "last": 6,
        "change": 6,
        "least": 0,
        "greatest": 6,
        "days": 7,
    }
    assert week["numbers"]["agenda.kept_provisional"]["last"] == 12
    assert "ids.0" not in week["numbers"]  # an id is not a number
    assert len(rep["days"]) == 7 and rep["days"][0]["cycle_state"] == "completed"


def test_thirty_days_report_every_window_over_its_own_days(tmp_path, capsys):
    path = _individual(tmp_path, 30)
    out = _run(path, capsys)
    assert "not run" not in out
    rep = longitudinal.report(longitudinal.read(path))
    for h in (7, 14, 30):
        w = rep["windows"][f"{h}-day"]
        assert w["days_with_snapshot"] == h
        # the window ends on day 29: tasks.done runs from 30 - h to 29
        assert (
            w["numbers"]["tasks.done"]["first"],
            w["numbers"]["tasks.done"]["last"],
        ) == (30 - h, 29)


def test_a_path_with_a_question_mark_or_a_hash_is_opened_read_only_as_itself(
    tmp_path, capsys
):
    """Security N7: the path is made a file: URI (a `?` or `#` in it is quoted), so no other file is opened, and
    none is created."""
    folder = tmp_path / "a?b#c"
    folder.mkdir()
    path = _individual(folder, 7)
    out = _run(path, capsys)
    assert "snapshots: 7" in out
    assert len(longitudinal.read(path)["days"]) == 7
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a?b#c"]


def test_a_missing_file_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        longitudinal.read(tmp_path / "nothing.sqlite")
    assert not (tmp_path / "nothing.sqlite").exists()
