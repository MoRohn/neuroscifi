"""The console's sleep routes (S3-A; docs/sleep spec section 11) over real HTTP, on a scratch individual with an injected
clock: GET /api/sleep (sleep/view.py record, field by field), POST /api/sleep/now, /wake, /pause, /resume, /cancel and
/config, their refusals and fixed words, the token and origin rules, and the owner's sequence off -> on -> now -> wake.
The background gate and the scheduler check are fixed (monkeypatched): the tests never read the machine's audio,
memory, timer or processes. The record's last report, agenda and candidate policies (S3-A round 2) are checked against
the rows of a full cycle run with the sleep test kit (tests/sleep/sleep_testkit.py)."""
import json
from pathlib import Path
import sys
import threading

import pytest

from neuroscifi.console import server
from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import agenda, cli, config, cycle, refs, report, view, window

from test_console_api import TOKEN, Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as kit  # noqa: E402

DAY0 = 1_799_971_200.0  # 2027-01-15 00:00 UTC, a Friday
T0 = DAY0 + 12 * 3600.0  # noon UTC: outside the window below
UTC_NIGHT = {day: ["23:00", "06:00"] for day in window.DAYS}
ROUTES = ("now", "wake", "pause", "resume", "cancel", "config")
# the terminal's further tables the record serves once sleep/cli.py has them: (record key, cli name)
TERMINAL_TABLES = (("counts", "COUNT_WORDS"), ("values", "VALUE_WORDS"), ("kinds", "KIND_WORDS"),
                   ("verdicts", "VERDICT_WORDS"), ("policies", "POLICY_NAME_WORDS"), ("categories", "CATEGORY_WORDS"),
                   ("triggers", "TRIGGER_WORDS"), ("no_wake", "NO_WAKE_WORDS"),
                   ("groups", "GROUP_WORDS"))   # the wake report's four headings (V1 L4), as nsf sleep report prints
KEYS = {"enabled", "state", "cycle", "window", "settings", "budget", "budgets", "spent", "scheduler", "refusal",
        "autonomy_on", "history", "report", "agenda", "policies", "words", "offsets"}


@pytest.fixture
def fixed(monkeypatch):
    """The background gate open (recording which `record` each call asked for) and no scheduler on the machine."""
    calls = []

    def gate(*args, **kwargs):
        calls.append(kwargs.get("record"))
        return {"allowed": True, "reason": None, "why": None}
    monkeypatch.setattr(policy, "background_gate", gate)
    monkeypatch.setattr(cli, "scheduler_running", lambda: False)
    return calls


@pytest.fixture
def sleepy(tmp_path, fixed):
    path = tmp_path / "s.sqlite"
    store.create(path, DAY0 - 86400.0).close()
    clock = [T0]
    srv = server.ConsoleServer(path, 0, token=TOKEN, clock=lambda: clock[0])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    client = Client(srv, path)
    client.clock, client.gate = clock, fixed
    yield client
    srv.shutdown()
    srv.server_close()


def dump(db):
    """Every row of every table, for comparing an individual before and after."""
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                       "'sqlite_%' ORDER BY name")]
    return {t: sorted(json.dumps(list(r), default=repr) for r in db.execute(f"SELECT * FROM {t}")) for t in tables}


def strings(value, path=""):
    """(path, string) of every string in a record."""
    if isinstance(value, str):
        return [(path, value)]
    if isinstance(value, dict):
        return [x for k, v in value.items() for x in [(f"{path}.{k}", k)] + strings(v, f"{path}.{k}")]
    if isinstance(value, list):
        return [x for i, v in enumerate(value) for x in strings(v, f"{path}[{i}]")]
    return []


def words_only(rec):
    """Every string is a fixed word, an instant's digits, an id or a whole reference (refs.WORD); the owner's zone name
    is one exception, and it holds only what config allows in a zone; "words" is the other, and it is exactly the
    CLI's fixed tables."""
    for where, text in strings({k: v for k, v in rec.items() if k != "words"}):
        if where == ".settings.timezone":
            continue
        assert refs.WORD.fullmatch(text), (where, text)
    served = {"states": cli.STATE_WORDS, "why": cli.WHY_WORDS, "close": cli.CLOSE_WORDS, "lines": cli.LINE_WORDS,
              "skips": cli.SKIP_WORDS, "agenda": cli.AGENDA_WORDS,
              "skipped": [w for w in refs.SKIPS if w not in view.NOT_MEASURED],
              "unmeasured": ["not_observed", "not_recorded", "not_measured"]}
    served |= {key: vars(cli)[name] for key, name in TERMINAL_TABLES}
    assert rec["words"] == served
    assert all(isinstance(k, str) and isinstance(v, str) for table in rec["words"].values()
               if isinstance(table, dict) for k, v in table.items())


# ---- the record ---------------------------------------------------------------------------------------------------

def test_the_record_of_a_new_individual_field_by_field(tmp_path, fixed):
    path = tmp_path / "v.sqlite"
    db = store.create(path, DAY0 - 86400.0)
    try:
        before = dump(db)
        rec = view.record(db, T0)
        assert dump(db) == before          # reading only: not one row written
    finally:
        db.close()
    assert set(rec) == KEYS
    cfg = config.SleepConfig()
    assert rec["enabled"] is False and rec["state"] == "off" and rec["cycle"] is None and rec["spent"] is None
    assert rec["settings"] == {"schedule": config.schedule_to_json(cfg.schedule), "timezone": "system",
                               "zone_warning": window.zone("system")[1], "intensity": "standard",
                               "duration_minutes": None, "cap_minutes": 90, "money_cap": 0.0, "problem": None,
                               "set_by": None, "set_at": None}
    assert rec["settings"]["schedule"] == UTC_NIGHT          # the default: every night, 23:00 to 06:00
    assert rec["budget"] == config.budget(cfg) | {"duration_minutes": 90}
    assert rec["budget"]["model_calls"] == 0 and rec["budget"]["money"] == 0.0
    assert set(rec["budgets"]) == set(config.INTENSITIES)
    assert [rec["budgets"][k]["minutes"] for k in ("light", "standard", "deep")] == [30, 90, 240]
    assert rec["scheduler"] is False
    assert rec["refusal"] == "sleep_off"
    assert rec["autonomy_on"] is False
    assert rec["history"] == []
    assert rec["report"] is None and rec["agenda"] is None       # no cycle closed, no agenda item
    assert rec["policies"] == report.policies() and rec["policies"]["evidence"] == "none"
    assert [(p["policy"], p["verdict"]) for p in rec["policies"]["policies"]] == [
        ("recheck_order", "not_run"), ("breadth_floor", "not_run"), ("stop_rule", "not_run"),
        ("agenda_continuity", "not_run")]
    assert rec["policies"]["supported"] == [] and rec["policies"]["model_weights"] == []
    assert set(rec["window"]) == {"open", "next"} and rec["window"]["next"] is not None
    assert fixed == []       # sleep off refuses before the gate is asked
    words_only(rec)


def test_the_record_with_a_cycle_open_field_by_field(tmp_path, fixed):
    path = tmp_path / "v.sqlite"
    db = store.create(path, DAY0 - 86400.0)
    try:
        config.save(db, config.SleepConfig(enabled=True, timezone="UTC",
                                           schedule=config.schedule_from_json(UTC_NIGHT)), T0 - 60, by="owner:test")
        idle = view.record(db, T0)
        assert idle["state"] == "idle" and idle["refusal"] is None and idle["cycle"] is None
        assert fixed == [False]   # the display asks the gate without recording
        assert idle["window"] == {"open": None, "next": {"start": DAY0 + 23 * 3600.0, "end": DAY0 + 30 * 3600.0}}
        assert idle["settings"]["set_by"] == "owner:test" and idle["settings"]["set_at"] == T0 - 60
        assert idle["settings"]["zone_warning"] is None
        opened = cycle.start_now(db, T0, by="owner:test")
        rec = view.record(db, T0 + 30)
    finally:
        db.close()
    c = rec["cycle"]
    assert rec["state"] == "running" and rec["refusal"] == "cycle_open"
    assert c == {"id": opened["cycle"], "state": "running", "phase": None, "step": None, "trigger": "manual",
                 "opened_at": T0, "window_start": T0, "window_end": T0 + 90 * 60.0, "ends_at": T0 + 90 * 60.0,
                 "request": None, "request_by": None, "request_at": None, "why": None, "intensity": "standard",
                 "budget": rec["budget"]}
    assert rec["spent"] == {"seconds": 0.0, "tasks": 0, "requests": 0, "bytes": 0, "model_calls": 0, "money": 0.0}
    assert [h["id"] for h in rec["history"]] == [c["id"]]
    assert rec["history"][0] == {"id": c["id"], "trigger": "manual", "state": "running", "opened_at": T0,
                                      "window_start": T0, "window_end": T0 + 5400.0, "closed_at": None,
                                      "close_reason": None, "spent": rec["history"][0]["spent"]}
    words_only(rec)


def test_a_damaged_setting_reads_as_off_with_its_word(tmp_path, fixed):
    path = tmp_path / "v.sqlite"
    db = store.create(path, DAY0 - 86400.0)
    try:
        with store.write(db):
            db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('sleep', '{nope')")
        rec = view.record(db, T0)
    finally:
        db.close()
    assert rec["enabled"] is False and rec["state"] == "off" and rec["settings"]["problem"] in config.ERRORS
    words_only(rec)


# ---- the last report, the agenda and the candidate policies, against the rows of a full cycle ----------------------

@pytest.fixture
def slept(tmp_path, monkeypatch, fixed):
    """One full scheduled cycle with the sleep test kit: two research tasks, the first ends with two sources (a page and
    a pdf) and kept knowledge, the second with no source recorded."""
    db = kit.create(tmp_path / "k.sqlite")
    kit.sleep_on(db)
    kit.research_on(db, monkeypatch)

    def end(n):
        if n == 1:
            for i, (task, *_) in enumerate(kit.tasks(db)):
                kit.finish(db, task, consolidation={"provisional": [3]} if i == 0 else None,
                           sources=("page", "pdf") if i == 0 else ())
    kit.run_cycle(db, kit.T0 + 60, until=end)
    yield db
    db.close()


def test_the_record_holds_the_last_report_the_agenda_and_the_policies_of_the_rows(slept):
    db = slept
    before = dump(db)
    rec = view.record(db, kit.T0 + 3 * 3600)
    assert dump(db) == before
    [row] = cycle.history(db)
    r = rec["report"]
    assert r == report.last(db) | {"steps": r["steps"]}
    assert r["cycle"] == row["id"] and r["state"] == "completed" and r["close_reason"] == "work_done"
    assert r["closed_at"] == row["closed_at"] and r["spent"] == row["spent"]
    assert r["wake"] == row["report"]["wake"]
    steps = db.execute("SELECT phase, step, state, reason, result, tries FROM sleep_steps WHERE cycle_id=? "
                       "ORDER BY started_at, phase, step", (row["id"],)).fetchall()
    assert r["steps"] == [{"phase": p, "step": s, "state": st, "reason": why or None,
                           "skipped": json.loads(result).get("skipped"), "tries": tries}
                          for p, s, st, why, result, tries in steps]
    assert {"phase": "discover", "step": "recheck.1", "state": "done", "reason": None, "skipped": "recheck_off",
            "tries": 1} in r["steps"]
    lines = r["wake"]["lines"]
    assert {line["phase"] for line in lines} == {"reflect", "consolidate", "discover", "synthesise", "improve",
                                                 "validate", "close"}
    assert {"phase": "improve", "line": "no_candidate_supported", "n": 0, "refs": []} in lines   # the neutral outcome
    assert {"phase": "reflect", "line": "competence", "n": 0, "refs": [], "word": "not_observed"} in lines
    [no_source] = [x for x in lines if x["line"] == "sources" and x.get("word") == "not_recorded"]
    [counted] = [x for x in lines if x["line"] == "sources" and "counts" in x]
    assert counted["counts"] == {"page": 1, "pdf": 1} and counted["n"] == 2
    items = db.execute("SELECT id, kind, ref, status, attempts, task_id FROM sleep_agenda ORDER BY updated_at DESC, "
                       "id").fetchall()
    assert rec["agenda"]["counts"] == agenda.counts(db)
    assert sum(rec["agenda"]["counts"].values()) == len(items) == 2
    assert [(x["id"], x["kind"], x["ref"], x["status"], x["attempts"], x["task"]) for x in rec["agenda"]["items"]] == [
        (i, k, ref, st, a, f"task:{t}") for i, k, ref, st, a, t in items]
    assert {x["status"] for x in rec["agenda"]["items"]} == {"kept_provisional", "unresolved"}
    assert no_source["refs"][0] in {x["task"] for x in rec["agenda"]["items"]}
    assert rec["policies"] == report.policies() and rec["policies"]["supported"] == []
    words_only(rec)


def test_the_agenda_is_bounded_and_newest_first(slept, monkeypatch):
    monkeypatch.setattr(view, "AGENDA_SHOWN", 1)
    rec = view.record(slept, kit.T0 + 3 * 3600)
    assert len(rec["agenda"]["items"]) == 1 and sum(rec["agenda"]["counts"].values()) == 2
    assert rec["agenda"]["items"] == agenda.listing(slept, limit=1)


def test_a_cancelled_cycle_is_the_last_report_with_no_wake_part(tmp_path, fixed):
    db = kit.create(tmp_path / "c.sqlite")
    try:
        kit.sleep_on(db)
        opened = cycle.start_now(db, kit.T0 - 600, by="owner:test")
        cycle.request(db, kit.T0 - 590, "cancel", by="owner:test")
        rec = view.record(db, kit.T0 - 500)
    finally:
        db.close()
    r = rec["report"]
    assert r["cycle"] == opened["cycle"] and r["state"] == "cancelled" and r["close_reason"] == "cancelled"
    assert r["wake"] is None and r["steps"] == []
    assert rec["agenda"] is None
    words_only(rec)


def test_a_cycle_that_admitted_nothing_has_a_report_and_no_agenda(tmp_path, monkeypatch, fixed):
    db = kit.create(tmp_path / "n.sqlite")
    try:
        kit.sleep_on(db)
        kit.research_on(db, monkeypatch, kids=())
        kit.run_cycle(db, kit.T0 + 60)
        rec = view.record(db, kit.T0 + 3 * 3600)
    finally:
        db.close()
    r = rec["report"]
    assert r["state"] == "completed" and r["close_reason"] == "work_done" and rec["agenda"] is None
    assert {"phase": "discover", "line": "submitted", "n": 0, "refs": [], "word": "nothing_admitted"} in r["wake"]["lines"]
    assert "nothing_admitted" in rec["words"]["skipped"] and "not_observed" not in rec["words"]["skipped"]
    words_only(rec)


def test_policies_that_cannot_be_read_say_so_and_are_never_null(tmp_path, fixed, monkeypatch):
    monkeypatch.setattr(report, "POLICY_FILE", ("data", "no_such_file.json"))
    db = store.create(tmp_path / "p.sqlite", DAY0 - 86400.0)
    try:
        rec = view.record(db, T0)
    finally:
        db.close()
    assert rec["policies"] == {"version": report.VERSION, "evidence": "unreadable", "policies": [], "model_weights": [],
                               "supported": []}


def test_the_route_serves_the_same_report(slept, monkeypatch):
    srv = server.ConsoleServer(store.database_path(slept), 0, token=TOKEN, clock=lambda: kit.T0 + 3 * 3600)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        got = Client(srv, store.database_path(slept)).ok("GET", "/api/sleep")
    finally:
        srv.shutdown()
        srv.server_close()
    assert got == json.loads(json.dumps(view.record(slept, kit.T0 + 3 * 3600)))


# ---- the routes ---------------------------------------------------------------------------------------------------

def test_get_returns_the_record_and_takes_no_query(sleepy):
    rec = sleepy.ok("GET", "/api/sleep")
    assert set(rec) == KEYS and rec["state"] == "off"
    assert sleepy.get("/api/sleep?x=1")[0] == 400


def test_every_route_needs_the_token_the_host_and_the_origin(sleepy):
    port = sleepy.port
    assert sleepy.get("/api/sleep", token=None)[0] == 403
    assert sleepy.get("/api/sleep", token="wrong")[0] == 403
    assert sleepy.call("GET", "/api/sleep", headers={"Host": f"evil.example:{port}"})[0] == 403
    for word in ROUTES:
        route = f"/api/sleep/{word}"
        body = {"enabled": True} if word == "config" else {}
        assert sleepy.post(route, body, token=None)[0] == 403
        assert sleepy.call("POST", route, body, headers={"Origin": "http://evil.example"})[0] == 403
        assert sleepy.call("POST", route, body, headers={"Host": f"127.0.0.1:{port + 1}"})[0] == 403
        assert sleepy.get(route)[0] in (404, 405)       # a command is never a GET
    assert sleepy.ok("GET", "/api/sleep")["enabled"] is False     # nothing above changed anything


def test_the_commands_take_an_empty_body_only(sleepy):
    for word in ROUTES[:-1]:
        status, data = sleepy.post(f"/api/sleep/{word}", {"x": 1})
        assert status == 400 and "x" in data["error"]


def test_refusals_say_their_fixed_word_with_409(sleepy):
    assert sleepy.post("/api/sleep/now") == (409, {"error": "sleep_off"})
    for word in ("wake", "pause", "resume", "cancel"):
        assert sleepy.post(f"/api/sleep/{word}") == (409, {"error": "no_cycle"})
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    assert sleepy.post("/api/sleep/now")[0] == 200
    assert sleepy.post("/api/sleep/now") == (409, {"error": "cycle_open"})
    rec = sleepy.ok("GET", "/api/sleep")
    assert rec["refusal"] == "cycle_open" and len(rec["history"]) == 1


def test_a_refused_admission_is_its_word(sleepy, monkeypatch):
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": False, "reason": "x", "why": "audio"})
    assert sleepy.ok("GET", "/api/sleep")["refusal"] == "audio"
    assert sleepy.post("/api/sleep/now") == (409, {"error": "audio"})
    assert sleepy.ok("GET", "/api/sleep")["cycle"] is None


def test_a_request_a_pass_holds_is_recorded_and_a_second_cancel_is_refused(sleepy, monkeypatch):
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    opened = sleepy.ok("POST", "/api/sleep/now", {})["result"]["cycle"]
    held = {"cycle": opened, "applied": False, "state": "running", "reason": "slice_running"}
    monkeypatch.setattr(cycle, "apply_now", lambda db, now: dict(held))
    out = sleepy.ok("POST", "/api/sleep/cancel", {})
    assert out["result"] == held
    assert out["sleep"]["cycle"]["request"] == "cancel" and out["sleep"]["cycle"]["request_by"] == "owner:console"
    assert sleepy.ok("POST", "/api/sleep/cancel", {})["result"] == held      # a cancel again is a cancel
    for word in ("wake", "pause", "resume"):                                  # nothing replaces a cancel
        assert sleepy.post(f"/api/sleep/{word}") == (409, {"error": "cancel_pending"})
    assert sleepy.ok("GET", "/api/sleep")["cycle"]["request"] == "cancel"


def test_the_owners_sequence_off_on_now_wake(sleepy):
    """Off, then on (recorded with the time and "owner:console"), then Sleep now, then Wake; the scheduler's pass
    (cycle.advance, as `nsf start` or the tick timer runs it) then closes the cycle, and history shows it."""
    c = sleepy
    rec = c.ok("GET", "/api/sleep")
    assert rec["state"] == "off" and rec["refusal"] == "sleep_off"
    c.clock[0] = T0 + 10
    on = c.ok("POST", "/api/sleep/config", {"enabled": True})
    assert on["result"] == {"cancel": None}
    assert on["sleep"]["enabled"] is True and on["sleep"]["state"] == "idle" and on["sleep"]["refusal"] is None
    assert on["sleep"]["settings"]["set_by"] == "owner:console" and on["sleep"]["settings"]["set_at"] == T0 + 10
    c.clock[0] = T0 + 20
    now = c.ok("POST", "/api/sleep/now", {})
    assert now["result"]["action"] == "opened"
    assert now["sleep"]["state"] == "running" and now["sleep"]["cycle"]["trigger"] == "manual"
    assert now["sleep"]["cycle"]["opened_at"] == T0 + 20 and now["sleep"]["cycle"]["ends_at"] == T0 + 20 + 5400.0
    c.clock[0] = T0 + 30
    woke = c.ok("POST", "/api/sleep/wake", {})
    assert woke["result"] == {"cycle": now["result"]["cycle"], "applied": True, "state": "closing", "reason": None}
    assert woke["sleep"]["state"] == "closing" and woke["sleep"]["cycle"]["request"] is None
    db = store.open_existing(c.path)
    try:
        cycle.advance(db, T0 + 40)
    finally:
        db.close()
    after = c.ok("GET", "/api/sleep")
    assert after["state"] == "idle" and after["cycle"] is None and after["spent"] is None
    [past] = after["history"]
    assert past["id"] == now["result"]["cycle"] and past["state"] == "completed" and past["close_reason"] == "wake"
    words_only(after)


def test_pause_resume_and_cancel(sleepy):
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    sleepy.ok("POST", "/api/sleep/now", {})
    assert sleepy.ok("POST", "/api/sleep/pause", {})["sleep"]["state"] == "paused"
    assert sleepy.ok("POST", "/api/sleep/resume", {})["sleep"]["state"] == "running"
    out = sleepy.ok("POST", "/api/sleep/cancel", {})
    assert out["result"]["state"] == "cancelled" and out["sleep"]["state"] == "idle"
    assert out["sleep"]["history"][0]["close_reason"] == "cancelled"


def test_a_resume_that_waited_says_why_only_while_it_is_pending(sleepy, monkeypatch):
    """VAL_CODE 5: pause, a resume refused (quiet), the resume applied, pause again: the cycle's "why" is the waiting
    reason only while its request is resume, never the old reason the report still keeps."""
    from neuroscifi.sleep import admit
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    sleepy.ok("POST", "/api/sleep/now", {})
    sleepy.ok("POST", "/api/sleep/pause", {})
    with monkeypatch.context() as m:
        m.setattr(admit, "admit", lambda *a, **k: "quiet")
        waits = sleepy.ok("POST", "/api/sleep/resume", {})["sleep"]["cycle"]
    assert (waits["state"], waits["request"], waits["why"]) == ("paused", "resume", "quiet")
    assert sleepy.ok("POST", "/api/sleep/resume", {})["sleep"]["state"] == "running"
    again = sleepy.ok("POST", "/api/sleep/pause", {})["sleep"]["cycle"]
    assert (again["state"], again["request"], again["why"]) == ("paused", None, None)


def test_turning_sleep_off_cancels_the_open_cycle(sleepy):
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    opened = sleepy.ok("POST", "/api/sleep/now", {})["result"]["cycle"]
    off = sleepy.ok("POST", "/api/sleep/config", {"enabled": False})
    assert off["result"]["cancel"]["cycle"] == opened and off["result"]["cancel"]["state"] == "cancelled"
    assert off["sleep"]["state"] == "off" and off["sleep"]["cycle"] is None


# ---- the settings -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, word", [
    ({"enabled": "yes"}, "bad_enabled"),
    ({"enabled": 1}, "bad_enabled"),
    ({"schedule": {"mon": ["23:00", "06:00"]}}, "bad_schedule"),
    ({"schedule": "nightly"}, "bad_schedule"),
    ({"schedule": UTC_NIGHT | {"mon": ["23:00"]}}, "bad_schedule"),
    ({"schedule": UTC_NIGHT | {"mon": ["24:00", "06:00"]}}, "bad_time"),
    ({"schedule": UTC_NIGHT | {"mon": ["7:00", "08:00"]}}, "bad_time"),
    ({"schedule": UTC_NIGHT | {"mon": ["08:00", "08:00"]}}, "empty_window"),
    ({"schedule": UTC_NIGHT | {"tue": ["01:00", "08:00"]}}, "schedule_overlap"),
    ({"timezone": ""}, "bad_timezone"),
    ({"timezone": "../etc"}, "bad_timezone"),
    ({"timezone": "Nowhere/Atlantis"}, "zone_unknown"),
    ({"intensity": "huge"}, "bad_intensity"),
    ({"duration_minutes": 0}, "bad_duration"),
    ({"duration_minutes": 1441}, "bad_duration"),
    ({"duration_minutes": 1.5}, "bad_duration"),
    ({"duration_minutes": "60"}, "bad_duration"),
    ({"duration_minutes": True}, "bad_duration"),
    ({"money_cap": -1}, "bad_money"),
    ({"money_cap": 0.001}, "bad_money"),
    ({}, "no_change"),
])
def test_a_refused_setting_says_its_word_and_saves_nothing(sleepy, body, word):
    before = sleepy.ok("GET", "/api/sleep")
    assert sleepy.post("/api/sleep/config", body) == (400, {"error": word})
    assert sleepy.ok("GET", "/api/sleep") == before
    assert word in config.ERRORS or word in window.WARNINGS or word == "no_change"


def test_an_unknown_setting_is_refused(sleepy):
    status, data = sleepy.post("/api/sleep/config", {"enabled": True, "colour": "grey"})
    assert status == 400 and "colour" in data["error"]
    assert sleepy.ok("GET", "/api/sleep")["enabled"] is False


def test_settings_merge_onto_the_saved_ones(sleepy):
    week = UTC_NIGHT | {"sat": None, "sun": ["22:30", "05:00"]}
    out = sleepy.ok("POST", "/api/sleep/config", {"schedule": week, "timezone": "UTC", "intensity": "deep",
                                                    "duration_minutes": 120})
    st = out["sleep"]["settings"]
    assert st["schedule"] == week and st["timezone"] == "UTC" and st["intensity"] == "deep"
    assert st["duration_minutes"] == 120 and st["cap_minutes"] == 120 and out["sleep"]["enabled"] is False
    assert out["sleep"]["budget"] == config.budget(config.SleepConfig(intensity="deep")) | {"duration_minutes": 120}
    on = sleepy.ok("POST", "/api/sleep/config", {"enabled": True})["sleep"]
    assert on["settings"]["schedule"] == week and on["settings"]["intensity"] == "deep" and on["enabled"] is True
    back = sleepy.ok("POST", "/api/sleep/config", {"duration_minutes": None, "timezone": "system"})["sleep"]
    assert back["settings"]["duration_minutes"] is None and back["settings"]["cap_minutes"] == 240
    assert back["settings"]["timezone"] == "system"
    assert sleepy.ok("POST", "/api/sleep/config", {"money_cap": 2.5})["sleep"]["settings"]["money_cap"] == 2.5


def test_a_window_open_now_is_in_the_record(sleepy):
    sleepy.ok("POST", "/api/sleep/config", {"enabled": True, "timezone": "UTC", "schedule": UTC_NIGHT})
    sleepy.clock[0] = DAY0 + 23.5 * 3600.0
    rec = sleepy.ok("GET", "/api/sleep")
    assert rec["window"]["open"] == {"start": DAY0 + 23 * 3600.0, "end": DAY0 + 30 * 3600.0}
    assert rec["window"]["next"]["start"] >= rec["window"]["open"]["end"]


def test_the_asset_is_served(sleepy):
    status, headers, body = sleepy.call("GET", "/sleep.mjs", token=None)
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert b"export async function show" in body


# ---- the review's fixes (S3A_REVIEW): the scheduler's answer, the zone of the instants, GET's authority ----------

def test_the_scheduler_answer_is_kept_a_minute_per_console(sleepy, monkeypatch):
    asked = []
    monkeypatch.setattr(cli, "scheduler_running", lambda: asked.append(1) or True)
    assert sleepy.ok("GET", "/api/sleep")["scheduler"] is True
    assert sleepy.ok("GET", "/api/sleep")["scheduler"] is True
    assert sleepy.post("/api/sleep/config", {"enabled": True})[1]["sleep"]["scheduler"] is True
    assert asked == [1]                         # one check for the poll, the next poll and a command's reply
    monkeypatch.setattr(server, "SLEEP_SCHEDULER_SECONDS", 0.0)
    monkeypatch.setattr(cli, "scheduler_running", lambda: asked.append(2) or False)
    assert sleepy.ok("GET", "/api/sleep")["scheduler"] is False
    assert asked == [1, 2]                      # once the minute is over, it is asked again


@pytest.mark.parametrize("error", [RuntimeError, ValueError, KeyError, PermissionError])
def test_a_scheduler_check_that_fails_reads_as_unknown_never_an_error(sleepy, monkeypatch, error):
    def broken():
        raise error("systemd said something odd")
    monkeypatch.setattr(cli, "scheduler_running", broken)
    status, rec = sleepy.get("/api/sleep")
    assert status == 200 and rec["scheduler"] is None
    assert view.scheduler() is None


def test_a_get_with_a_foreign_origin_is_refused(sleepy):
    assert sleepy.call("GET", "/api/sleep", headers={"Origin": "http://evil.example"})[0] == 403
    assert sleepy.call("GET", "/api/sleep", headers={"Origin": f"http://127.0.0.1:{sleepy.port}"})[0] == 200


def test_a_get_against_the_real_gate_in_shadow_mode_writes_nothing(tmp_path, monkeypatch):
    """The real background gate (only its machine readings fixed), with predictive regulation in shadow mode: the
    record asks it without recording, so not one row changes and the shadow recorder is never called."""
    from neuroscifi.resources import monitor, shadow
    monkeypatch.setattr(cli, "scheduler_running", lambda: False)
    monkeypatch.setattr(monitor, "sample", lambda *a, **k: {"level": "ok", "reasons": []})
    monkeypatch.setattr(policy, "audio_active", lambda *a, **k: False)
    monkeypatch.setattr(policy, "predictive_mode", lambda db_path: "shadow")
    observed = []
    monkeypatch.setattr(shadow, "observe", lambda *a, **k: observed.append(a))
    path = tmp_path / "g.sqlite"
    db = store.create(path, DAY0 - 86400.0)
    try:
        config.save(db, config.SleepConfig(enabled=True, timezone="UTC"), T0 - 60, by="owner:test")
        assert policy.predictive_shadow(path)
        before = dump(db)
        recs = [view.record(db, T0 + i) for i in range(3)]
        assert dump(db) == before
    finally:
        db.close()
    assert observed == [] and all(r["refusal"] is None for r in recs)   # the gate was asked, and allowed
    policy.background_gate(path, record=True)
    assert len(observed) == 1                    # the same gate, asked to record, does record: the probe can fail


def test_every_instant_shown_carries_the_offset_of_the_windows_zone(tmp_path, fixed, monkeypatch):
    """With "system", the machine's own zone (here New York, whatever the browser's): the offset at each instant."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    monkeypatch.setenv("TZ", "America/New_York")
    path = tmp_path / "z.sqlite"
    db = store.create(path, DAY0 - 86400.0)
    try:
        config.save(db, config.SleepConfig(enabled=True, timezone="system"), T0 - 60, by="owner:test")
        cycle.start_now(db, T0, by="owner:test")
        rec = view.record(db, T0 + 30)
    finally:
        db.close()
    shown = [rec["window"]["next"]["start"], rec["window"]["next"]["end"], rec["cycle"]["opened_at"],
             rec["cycle"]["ends_at"], rec["history"][0]["window_start"], rec["history"][0]["window_end"]]
    york = ZoneInfo("America/New_York")
    for t in shown:
        assert rec["offsets"][str(int(t))] == datetime.fromtimestamp(t, york).utcoffset().total_seconds() // 60 == -300
    assert set(rec["offsets"]) == {str(int(t)) for t in shown}
    words_only(rec)


def test_turning_sleep_off_while_a_pass_works_cancels_at_its_next_step(sleepy, monkeypatch):
    assert sleepy.post("/api/sleep/config", {"enabled": True})[0] == 200
    opened = sleepy.ok("POST", "/api/sleep/now", {})["result"]["cycle"]
    held = {"cycle": opened, "applied": False, "state": "running", "reason": "slice_running"}
    monkeypatch.setattr(cycle, "apply_now", lambda db, now: dict(held))
    off = sleepy.ok("POST", "/api/sleep/config", {"enabled": False})
    assert off["result"]["cancel"] == held                  # not cancelled yet: the card says "at its next step"
    assert off["sleep"]["enabled"] is False and off["sleep"]["cycle"]["request"] == "cancel"
