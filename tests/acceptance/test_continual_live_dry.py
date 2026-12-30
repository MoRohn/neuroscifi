"""The five-night tools played on a scratch profile and an injected clock, with the product's own Sleep cycles. All of it
is labelled `simulated`: it shows that the rules hold, and is no evidence of a night (docs/continual/FIVE_NIGHTS.md)."""
import json
from pathlib import Path

import continual_livekit as kit
from continual_livekit import DAY, HOUR, SEALED_AT, window
import pytest

import chainkit
import lookkit
from test_growth_sleep_look import asleep

from neuroscifi.acceptance.continual import live
from neuroscifi.growth import outside, process, queue
from neuroscifi.sleep import config as sleep_config
from neuroscifi.sleep import window as sleep_window
from neuroscifi.webcortex.fixtureweb import FixtureWeb


@pytest.fixture(autouse=True)
def scratch_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(live, "homes", lambda: [str(home)])


@pytest.fixture
def run(tmp_path, monkeypatch):
    run = kit.Run(tmp_path, monkeypatch)
    run.grant()
    yield run
    run.db.close()


def learns(run, *, rest=True, research=True, **kw):
    """The two capabilities of the plan: one in the Rest before night 2, one in Sleep of night 2."""
    return {"before": lambda n: n == 2 and rest and run.acquire(1, window(1)[1] + 3 * HOUR, mode="rest", **kw),
            "within": lambda n, at: n == 2 and research and run.acquire(2, at, mode="sleep")}


def whys(record) -> list:
    return [v["why"] for v in record["interventions"]]


def checks(run) -> dict:
    return live.verdict(run.seal, run.records)["checks"]


# --- five nights, and fewer -----------------------------------------------------------------------------------------

def test_five_simulated_cycles_give_simulated_rows_and_no_live_verdict(run):
    run.sealed()
    learned = learns(run)

    def before(n):
        learned["before"](n)
        if n == 2:
            for text, at in zip(kit.ASKED, (window(1)[0] + 6 * HOUR, window(2)[0] + 6 * HOUR)):
                at < window(2)[0] and run.ask(text, at)
    run.live_through(5, before, learned["within"])
    assert [r["label"] for r in run.records] == ["simulated"] * 5 and [whys(r) for r in run.records] == [[]] * 5
    assert [r["cycle"]["trigger"] for r in run.records] == ["schedule"] * 5
    assert len({r["cycle"]["id"] for r in run.records}) == 5
    assert {r["cycle"]["close_reason"] for r in run.records} == {"work_done"}
    assert all(r["model_calls"] == {"budget": 0, "sleep": 0, "without_a_task": 0, "by_purpose": {}} for r in run.records)
    out = live.verdict(run.seal, run.records)
    assert out["verdict"] == {"scope": "live", "word": "incomplete", "reasons": ["evidence_label_too_weak"]}
    assert out["label"] == "simulated" and out["rehearsal"]["scope"] == "simulated" and not out["void"]
    assert not any(c["word"] in ("pass", "failure") for c in out["claims"].values())
    for name in ("five_consecutive_cycles", "no_intervention", "sleep_calls_no_model", "two_new_capabilities",
                 "capability_in_rest", "capability_from_research", "retention", "one_planned_restart"):
        assert out["checks"][name] == "met", name
    # what only the evaluator's own requests can show is still owed, so even the rehearsal is no pass
    assert out["rehearsal"]["word"] == "incomplete" and set(live.OBSERVED) <= set(out["remaining"])
    seen = [{"run": run.seal["sha256"], "check": c, "status": "met", "label": "simulated", "model": "m",
             "evidence": "0" * 64} for c in live.OBSERVED]
    assert live.verdict(run.seal, run.records, seen)["verdict"]["word"] == "incomplete"


def test_four_valid_cycles_are_incomplete(run):
    run.sealed().live_through(4, **learns(run))
    out = live.verdict(run.seal, run.records)
    assert out["rehearsal"]["word"] == out["verdict"]["word"] == "incomplete" and not out["void"]
    assert out["checks"]["five_consecutive_cycles"] == "missing" and "five_consecutive_cycles" in out["remaining"]
    assert out["last_verified_checkpoint"] == "cycle 4"


def test_a_run_that_never_started_is_incomplete():
    out = live.verdict(None)
    assert out["verdict"]["word"] == "incomplete" and out["last_verified_checkpoint"] == "not started"
    assert out["claims"]["adaptive_scheduling"]["word"] == "inconclusive" and out["rehearsal"] is None
    with pytest.raises(live.Refused):
        live.verdict(None, [{"night": 1}])


# --- the end of cycle 3 ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("missing, failed", [
    ({"research": False}, {"capability_from_research", "two_new_capabilities"}),
    ({"rest": False}, {"capability_in_rest", "two_new_capabilities"}),
    ({"split": True}, {"capability_in_rest", "two_new_capabilities"}),              # over two Rest periods
    ({"uses": 0}, {"capability_in_rest", "two_new_capabilities"}),                  # never used in ordinary routing
    ({"effect": kit.EFFECTS["sleep"]}, {"two_new_capabilities"})])                  # the same operation twice
def test_a_capability_missing_at_the_end_of_cycle_3_is_a_failure(run, missing, failed):
    run.sealed().live_through(2, **learns(run, **missing))
    names = ("capability_in_rest", "capability_from_research", "two_new_capabilities")
    assert {checks(run)[n] for n in names} == {"missing"}                           # not yet due
    run.live_through(3)
    assert {n for n in names if checks(run)[n] == "failed"} == failed
    out = live.verdict(run.seal, run.records)
    assert out["rehearsal"]["word"] == "failure" and set(out["rehearsal"]["reasons"]) == failed     # beats what is owed
    assert out["verdict"]["word"] == "incomplete"


@pytest.mark.parametrize("how, met", [
    ({}, True),
    ({"searched": "rest", "sent": window(1)[1] + 5 * HOUR}, False),     # sent in Rest at midday, read and put in use in Sleep
    ({"searched": "sleep", "sent": window(1)[1] + 5 * HOUR}, False),    # in Sleep's name, but in no cycle
    ({"searched": None}, False),                                        # by something else than the learning process
    ({"read": "rest"}, False),                                          # sent in Sleep, its page read in Rest
    ({"decided": "rest"}, False),                                       # put in use in Rest
    ({"role": "evidence"}, False), ({"role": "result"}, False),         # not the reference that a recorded trial leaves
    ({"evidence": "simulated"}, False), ({"evidence": "cached"}, False)])
def test_research_during_sleep_is_sent_read_and_put_in_use_by_sleep_over_a_live_source(run, how, met):
    run.sealed().live_through(3, before=learns(run)["before"],
                              within=lambda n, at: n == 2 and run.acquire(2, at, mode="sleep", **how))
    capability = next(c for c in run.records[2]["learning"]["capabilities"] if c["effect"] == kit.EFFECTS["sleep"])
    assert capability["from_research"] is met and capability["verified_uses"] == 1
    sent = how.get("searched", "sleep")
    assert [(s["evidence"], s["sent"], s["read"]) for s in capability["sources"]] == (
        [] if "role" in how else [(how.get("evidence", "live"), [sent] if sent else [], [how.get("read", "sleep")] if sent else [])])
    got = checks(run)
    assert (got["capability_from_research"], got["two_new_capabilities"]) == (("met",) * 2 if met else ("failed",) * 2)


@pytest.mark.parametrize("word, met", [("simulated", False), ("live", True)])
def test_the_products_own_chain_meets_the_check_in_all_but_a_live_source(tmp_path, monkeypatch, word, met):
    """No row here is planted: a night of the product asks, waits, reads and learns (tests/sleep/test_growth_sleep_look.py),
    over pages that this machine serves. The product says of them that they are simulated, and so they meet nothing live.
    `live`: the same night with that one word put in its mouth, which shows that the check can be met by its rows."""
    if word == "live":
        monkeypatch.setattr(outside, "evidence", lambda *a: "live")
    schedule = []

    def until(world, at, real=chainkit.until):                          # (the profile is sealed before the window opens)
        now = world.clock()
        windows = live.planned_windows(json.loads(live.settings(world.path)["sleep"]), now, "UTC")
        assert now < windows[0][0] < at < windows[0][1]
        planned = kit.planned((kit.ASKED[0], windows[4][1]), restart=windows[2][1] + 5 * HOUR)
        schedule.append(live.seal(taken(world), [], {"windows": windows, "host": {}, "model": {}, "modes": {}}, kit.SAID,
                                  kit.BUILD, planned, live.injected_clock(now)))
        real(world, at)

    def taken(world):
        Path(f"{world.path}.worker").write_text(json.dumps({"holder": "h:1:1:100", "at": world.clock() - 5}))
        folder = tmp_path / f"take-{len([*tmp_path.glob('take-*')])}"
        folder.mkdir()
        return live.take(world.path, folder)
    monkeypatch.setattr(chainkit, "until", until)
    (tmp_path / "profile").mkdir()
    world = asleep(tmp_path / "profile", monkeypatch, again=True)
    web = FixtureWeb().start()
    try:
        chainkit.night(world, passes=1)
        lookkit.research(world, web, {lookkit.MANUAL: lookkit.SAYS})
        assert chainkit.night(world)["state"] == "completed"
    finally:
        web.stop()
    (seal,) = schedule
    assert world.rename(3).fired
    world.machine.awake(seal["windows"][0][1] + 60 - world.clock())

    record = live.night(taken(world), seal, 1, None, live.injected_clock(world.clock()), build=kit.BUILD)
    (made,) = record["learning"]["capabilities"]
    (source,) = made["sources"]
    assert (source["type"], source["evidence"], source["sent"], source["read"]) == ("tool", word, ["sleep"], ["sleep"])
    assert (made["from_research"], made["in_one_rest"], made["verified_uses"]) == (met, False, 1)
    assert record["learning"]["source_types"] == (["tool"] if met else []) and record["label"] == "simulated"
    world.db.close()


def test_a_capability_lost_after_cycle_3_fails_retention(run):
    run.sealed().live_through(4, **learns(run))
    assert checks(run)["retention"] == "missing"
    run.write("UPDATE nervous_skills SET state='rolled_back', reason='live_failure' WHERE id=?", kit.growthkit.skill_id(1))
    run.live_through(5)
    assert checks(run)["retention"] == "failed" and whys(run.records[4]) == []


# --- what voids a run -----------------------------------------------------------------------------------------------

def test_a_stitched_pair_of_nights_voids(run, tmp_path, monkeypatch):
    run.sealed().live_through(2)
    other = kit.Run(tmp_path / "other", monkeypatch)
    other.grant()
    other.sealed().live_through(2)
    out = live.verdict(run.seal, [run.records[0], other.records[1]])
    assert out["void"] and out["checks"]["five_consecutive_cycles"] == "failed" and out["rehearsal"]["word"] == "failure"
    assert live.verdict(run.seal, run.records[1:])["void"]                          # a night left out
    assert live.verdict(run.seal, [run.records[0]] * 2)["void"]                     # a night given twice
    assert not live.verdict(run.seal, run.records)["void"]                          # negative control
    with pytest.raises(live.Refused, match="same run"):
        run.read(3, now=window(3)[1] + 60, previous=other.records[1])
    other.db.close()


def test_a_missed_window_voids(run):
    run.sealed().live_through(1)
    run.records.append(run.read(2))                                                 # nobody slept
    assert whys(run.records[1]) == ["missed_window"] and run.records[1]["cycle"] is None
    out = live.verdict(run.seal, run.records)
    assert out["void"] and out["checks"]["five_consecutive_cycles"] == "failed"
    assert out["last_verified_checkpoint"] == "cycle 1"


def _settings(run, at):
    sleep_config.save(run.db, sleep_config.SleepConfig(
        enabled=True, timezone="UTC", schedule=sleep_window.Schedule.daily(480, 600), intensity="light"), at,
        by="owner:cli")


ACTS = {
    "unscheduled_request": lambda run, at: run.ask("Tidy the folder", at),
    "task_cancelled": lambda run, at: run.write("UPDATE web_tasks SET cancel_requested=1 WHERE id=?",
                                                run.ask(kit.ASKED[0], window(1)[0] + 6 * HOUR)),
    "voice_session": lambda run, at: run.write(
        "INSERT INTO voice_sessions(id, principal, device, mode, status, context, started_at, updated_at) "
        "SELECT 'v1', 'owner', 'console', 'voice_text', 'ended', '{}', ?, ?", at, at),
    "conversation": lambda run, at: run.write(
        "INSERT INTO dialogue_turns(id, person, thread, surface, said, reply, situation, detail, at) "
        "VALUES('dt_' || ?1, 'owner', 'dh_' || ?1, 'console', 'hello', 'hi', 'casual', '{}', ?2)", "0" * 32, at),
    "settings_changed": _settings,
    "grants_changed": lambda run, at: run.write("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", at),
    "approval": lambda run, at: run.write(
        "INSERT INTO approval_choices(type, skip, by, surface, at) VALUES('forget', 1, 'owner', 'cli', ?)", at),
    "learning_overruled": lambda run, at: run.write(
        "INSERT INTO meta(key, value) VALUES('learning_gate.undone', '{\"skill\": [\"x\"]}')"),
    "planted_skill": lambda run, at: kit.growthkit.skill(run.db, 77, reason="validated"),
}


@pytest.mark.parametrize("why", ACTS)
def test_a_person_who_steps_in_voids(run, why):
    run.sealed().live_through(1)
    ACTS[why](run, window(1)[1] + 4 * HOUR)
    run.sleep(2)
    run.records.append(run.read(2))
    assert whys(run.records[1]) == [why]
    out = live.verdict(run.seal, run.records)
    assert out["void"] and out["checks"]["no_intervention"] == "failed" and out["rehearsal"]["word"] == "failure"


def test_an_unscheduled_command_voids_and_a_planned_request_does_not(run):
    run.sealed().live_through(1)
    at = window(1)[0] + 6 * HOUR
    run.ask(kit.ASKED[0], at + 20)
    run.sleep(2)
    assert whys(run.read(2)) == []
    run.ask(kit.ASKED[0], at + 90, n=9)                                             # the same again: an operator's retry
    assert whys(run.read(2)) == ["unscheduled_request"]
    run.write("DELETE FROM web_tasks WHERE id=?", kit.growthkit.task_id(9))
    run.ask("look for news", at + 90, origin="curiosity", n=10)                     # the product's own work
    assert whys(run.read(2)) == []
    run.ask(kit.ASKED[1], at, n=11)                                                 # the right words a day early
    assert whys(run.read(2)) == ["unscheduled_request"]


def test_sleep_started_or_ended_by_hand_voids(run):
    from neuroscifi.sleep import cycle
    run.sealed().live_through(1)
    assert cycle.start_now(run.db, window(1)[1] + 5 * HOUR, by="owner:cli")["action"] == "opened"
    for later in range(1, 5):
        cycle.advance(run.db, window(1)[1] + 5 * HOUR + 60 * later)
    run.sleep(2)
    assert whys(run.read(2)) == ["manual_sleep"]


def test_a_setting_the_software_regulates_itself_is_no_intervention(run):
    run.write("INSERT INTO meta(key, value) VALUES('nervous', '{\"max_steps\": 9, \"set_by\": \"owner_cli\"}')")
    run.sealed()
    run.sleep(1)
    change = "UPDATE meta SET value='{\"max_steps\": 10, \"set_by\": \"%s\"}' WHERE key='nervous'"
    run.write(change % ("regulation:np_" + "1" * 32))
    assert whys(run.read(1)) == []
    run.write(change % "owner_cli")
    assert whys(run.read(1)) == ["settings_changed"]


@pytest.mark.parametrize("manager, why, notes", [(None, ["unscheduled_restart"], []), (0, ["unscheduled_restart"], []),
                                                 (1, [], ["recovered_by_the_service_manager"])])
def test_a_restart_outside_the_plan_voids_unless_the_service_manager_made_it(run, manager, why, notes):
    run.sealed().live_through(1)
    run.holder = "h:12:1:150"
    run.sleep(2)
    record = run.read(2, manager_restarts=manager)
    assert (whys(record), record["notes"]) == (why, notes)


def test_the_planned_restart_has_to_happen(run):
    run.sealed().live_through(3)
    run.holder = "h:11:1:100"                                                       # the same process as before
    run.live_through(4)
    assert whys(run.records[3]) == [] and checks(run)["one_planned_restart"] == "failed"


def test_a_moved_clock_a_reboot_and_another_build_void(run):
    run.sealed().live_through(1)
    run.sleep(2)
    now = window(2)[1] + 60
    for clock, why in ((live.Clock(now, now - HOUR, "injected", True), "clock_moved"),
                       (live.Clock(now, 60.0, "another-boot", True), "machine_restarted")):
        assert whys(run.read(2, now=now, clock=clock)) == [why]
    changed = run.read(2, build=kit.BUILD | {"installed": "b" * 64, "commit": "d" * 40})
    assert whys(changed) == ["build_changed", "build_changed"]


def test_a_model_call_of_sleep_itself_is_a_failure(run):
    run.sealed()
    run.sleep(1, lambda at: [run.call(at, "sleep_reflection"), run.call(at, "memory_query"), run.call(at, "memory_query"),
                             run.call(at, "act", task="t")])
    run.records.append(run.read(1))
    assert run.records[0]["model_calls"]["without_a_task"] == 1
    assert checks(run)["sleep_calls_no_model"] == "failed"


def test_a_step_in_sleeps_name_outside_a_cycle_is_a_failure(run):
    run.sealed().live_through(1)
    run.acquire(2, window(1)[1] + 3 * HOUR, mode="sleep")                           # at midday
    run.live_through(2)
    assert checks(run)["rest_never_poses_as_sleep"] == "failed"


def test_a_step_in_sleeps_name_does_not_count_as_learned_in_rest(run):
    run.sealed().live_through(1)
    at = window(1)[1] + 3 * HOUR
    held = run.period(at - 10, closed=False)                                        # open round all of it
    run.acquire(2, at, mode="sleep")
    run.end(held, at + 120)
    run.live_through(2)
    (made,) = run.records[1]["learning"]["capabilities"]
    assert (made["in_one_rest"], made["from_research"]) == (False, False)


# --- what one record says -------------------------------------------------------------------------------------------

def test_a_record_says_what_learning_advanced(run):
    run.sealed().live_through(1)
    run.period(window(1)[1] + HOUR, reason="user_returned", handoff="to_sleep")
    run.period(window(1)[1] + 2 * HOUR, handoff="from_sleep")
    run.live_through(2, **learns(run))
    learned = run.records[1]["learning"]
    assert [(s["mode"], s["kind"]) for s in learned["steps"]] == [
        ("rest", "plan"), ("rest", "induce"), ("rest", "trial"), ("rest", "gate"), ("sleep", "research"),
        ("sleep", "harvest"),
        ("sleep", "plan"), ("sleep", "induce"), ("sleep", "trial"), ("sleep", "gate")]
    assert [(c["in_one_rest"], c["from_research"], c["verified_uses"]) for c in learned["capabilities"]] == [
        (True, False, 1), (False, True, 1)]
    assert len(learned["rest_periods"]) == 3 and learned["needs"] == {"active": 2, "noted": 1}
    got = checks(run)
    for name in ("two_rest_periods", "interrupted_and_resumed", "handoff_rest_to_sleep", "handoff_sleep_to_rest"):
        assert got[name] == "met", name
    assert got["reviews_in_rest"] == "missing"                                      # not seen is not a failure
    run.live_through(3)
    assert run.records[2]["learning"]["steps"] == []                                # each night's own


def test_gaps_forecasts_and_reviews_are_read_from_the_profile(run):
    run.sealed().live_through(1)
    noon = window(1)[1] + 2 * HOUR
    subject = kit.EFFECTS["rest"]
    process.foresee_need(run.db, subject, noon - 60, probability=0.5, inputs={"seen": 3}, version="v",
                         expires_at=noon + 9 * DAY)
    names = ("forecast_before_request", "short_gap_without_rest", "reviews_in_rest")
    run.live_through(2, **learns(run))
    assert {checks(run)[n] for n in names} == {"missing"}
    at = window(2)[1] + 6 * HOUR
    process.request_seen(run.db, subject, at, ready=True)
    run.write("INSERT INTO rest_gaps(person, start_bucket, end_bucket, ended, modality, prev_session, scripted, waited) "
              "VALUES('owner', ?, ?, 'returned', 'typed', 'short', 1, 0)", int(at // 300), int(at // 300) + 2)
    (need,) = run.db.execute("SELECT id FROM growth_opportunities ORDER BY created_at LIMIT 1").fetchone()
    held = run.period(at + HOUR, closed=False)
    step = process.queue_step(run.db, need, "review", at + HOUR)
    clock = process.Clock(at + HOUR, at + HOUR, "injected")
    assert process.take(run.db, step, kit.growthkit.OWNER, clock, mode="rest", owner_ref=f"period:{held}")
    queue.intend(run.db, step, kit.growthkit.OWNER, {"attempt": 1})
    queue.finish(run.db, step, kit.growthkit.OWNER, "done", effect={"decision": "keep"}, now=at + HOUR + 5)
    run.end(held, at + HOUR + 9)
    run.live_through(4)
    assert {n: checks(run)[n] for n in names} == dict.fromkeys(names, "met")
    assert checks(run)["capability_in_rest"] == "met"                               # a later review takes nothing away
    assert checks(run)["reviews_in_sleep"] == "missing"


def test_the_rules_can_be_met_and_a_rehearsal_that_meets_them_is_still_no_live_pass(run):
    run.sealed().live_through(5, **learns(run))
    last = {k: v for k, v in run.records[4].items() if k != "sha256"}
    learning = last["learning"] | {"rest_periods_apart": 2, "short_gap_without_rest": True, "interrupted_and_resumed": True,
                                   "handoffs": ["from_sleep", "to_sleep"], "reviews": ["rest", "sleep"],
                                   "foreseen": [kit.EFFECTS["rest"]]}
    records = [*run.records[:4], live._signed(last | {"learning": learning})]
    seen = [{"run": run.seal["sha256"], "check": c, "status": "met", "label": "simulated", "model": "m",
             "evidence": "0" * 64} for c in live.OBSERVED]
    out = live.verdict(run.seal, records, seen)
    assert out["rehearsal"] == {"scope": "simulated", "word": "pass", "reasons": []} and out["remaining"] == []
    assert out["verdict"] == {"scope": "live", "word": "incomplete", "reasons": ["evidence_label_too_weak"]}
    assert {c["word"] for c in out["claims"].values()} == {"incomplete", "inconclusive"}


def test_reading_leaves_the_profile_as_it_was(run):
    run.sealed()
    run.sleep(1)
    run.beat(window(1)[1])
    before = {p.name: p.read_bytes() for p in run.path.parent.iterdir() if not p.name.endswith(("-shm", ".worker"))}
    run.read(1)
    assert {p.name: p.read_bytes() for p in run.path.parent.iterdir()
            if not p.name.endswith(("-shm", ".worker"))} == before


@pytest.mark.parametrize("n, now, why", [(1, window(1)[1] - 60, "not ended"), (1, window(2)[0] + 60, "next window"),
                                         (6, window(5)[1] + 60, "cycles 1 to 5")])
def test_a_night_is_read_after_its_window_and_before_the_next(run, n, now, why):
    run.sealed()
    run.sleep(1)
    with pytest.raises(live.Refused, match=why):
        run.read(n, now=now, previous=run.seal if n > 1 else None)


def test_an_edited_record_is_refused(run):
    run.sealed().live_through(1)
    edited = run.records[0] | {"interventions": [], "label": "live"}
    with pytest.raises(live.Refused, match="changed after"):
        live.verdict(run.seal, [edited])
    with pytest.raises(live.Refused, match="changed after"):
        live.verdict(run.seal | {"label": "live"}, [])


# --- labels ---------------------------------------------------------------------------------------------------------

def test_an_injected_clock_or_a_simulated_seal_never_gives_a_live_label(run):
    run.sealed()
    run.sleep(1)
    now = window(1)[1] + 60
    real = live.Clock(now, now, "injected", False)
    assert run.seal["label"] == "simulated" and run.read(1, now=now, clock=real)["label"] == "simulated"


def test_an_observation_is_bound_to_its_run_and_its_failure_counts(run):
    run.sealed().live_through(1)
    seen = {"run": run.seal["sha256"], "check": "near_matches", "status": "failed", "label": "simulated", "model": "m",
            "evidence": "0" * 64}
    out = live.verdict(run.seal, run.records, [seen, seen | {"status": "met"}])
    assert out["rehearsal"] == {"scope": "simulated", "word": "failure", "reasons": ["near_matches"]}
    for wrong in ({"run": "0" * 64}, {"check": "no_such"}, {"status": "missing"}, {"evidence": "a log line"}):
        with pytest.raises(live.Refused):
            live.verdict(run.seal, run.records, [seen | wrong])


# --- the schedule and the seal --------------------------------------------------------------------------------------

def test_the_five_windows_are_the_products_own(run):
    row = json.loads(sleep_config.dump(sleep_config.SleepConfig(enabled=True, timezone="Europe/Rome")))
    tz, _ = sleep_window.zone("Europe/Rome")
    # over the end of summer time, 2027-10-31
    now = 1_824_681_600.0
    ours, at = live.planned_windows(row, now, None), now
    for start, end in ours:
        w = sleep_window.open_at(sleep_window.DEFAULT_SCHEDULE, tz, start)
        assert (w.start, w.end) == (start, end) and start > at
        at = end
    assert {round((e - s) / HOUR) for s, e in ours} == {7, 8}
    row["schedule"]["wed"] = None
    days = [s for s, _ in live.planned_windows(row, now, None)]
    assert all(DAY - HOUR <= b - a <= DAY + HOUR for a, b in zip(days, days[1:]))   # five in a row, after the gap
    row["schedule"]["sat"] = None
    with pytest.raises(live.Refused, match="5 days in a row"):
        live.planned_windows(row, now, None)


@pytest.mark.parametrize("change", [
    lambda e: e[0].update(text="Rename a.txt to b.txt"), lambda e: e[0].pop("sha256"), lambda e: e.pop(),
    lambda e: e.append(e[-1] | {"id": "again"}), lambda e: e[-1].update(at=window(4)[1]),
    lambda e: e[0].update(at=SEALED_AT - 1), lambda e: e[1].update(id="ask-0"), lambda e: e[0].update(kind="hint")])
def test_a_schedule_with_words_a_second_restart_or_a_past_time_is_refused(run, change):
    entries = json.loads(kit.planned())
    windows = [list(window(n)) for n in range(1, 6)]
    assert live.schedule(json.dumps(entries).encode(), windows, SEALED_AT) == entries
    change(entries)
    with pytest.raises(live.Refused):
        live.schedule(json.dumps(entries).encode(), windows, SEALED_AT)


def test_a_real_seal_needs_every_prerequisite_and_the_registered_set(run):
    taken, clock = run.take(SEALED_AT), live.Clock(SEALED_AT, 1.0, "b", False)
    captured = {"windows": [list(window(n)) for n in range(1, 6)]}

    def seal(lines=(), said=kit.SAID):
        return live.seal(taken, lines, captured, said, kit.BUILD, kit.planned(), clock)
    with pytest.raises(live.Refused, match="absent: sandbox"):
        seal([live.Line("sandbox", "absent", ""), live.Line("owner_decision", "absent", "")])
    with pytest.raises(live.Refused, match="whose hash"):
        seal()
    with pytest.raises(live.Refused, match="whose hash"):
        seal(said=kit.SAID | {"sealed_set": "0" * 64})
    text = json.dumps(live.seal(taken, [], captured, kit.SAID, kit.BUILD, kit.planned(), live.injected_clock(SEALED_AT)))
    assert not any(words in text for words in (*kit.ASKED, str(Path.home() / ".local")))
