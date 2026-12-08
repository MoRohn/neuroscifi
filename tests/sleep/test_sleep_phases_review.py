"""The S1-C review's findings (S1C_REVIEW.md: H1, M1 to M4, L1 to L8, the test-adequacy list), each reproduced on a
scratch individual with the real phases: the cycle's caps bound tasks submitted together, a re-check never adopts a
task sleep did not create, the owner's allowance division, no salted digest in a step result, an allowance held by
running tasks, the read-only ledger URI, the follow-up counts, the window ending during harvest, the plain words of a
missing wake report, a step on a large individual, the count keys, refused subjects in admission's top places and the
superseded outcome."""

import json

import pytest

from neuroscifi import cli
from neuroscifi.inference import ledger
from neuroscifi.instance import governance, store
from neuroscifi.sleep import agenda, cli as sleep_cli, cycle, phases, refs, report
from neuroscifi.webcortex import autonomy, orchestrator, recheck, state
from sleep_testkit import T0, create, finish, research_on, run_cycle, sleep_on, sleep_strings, tasks
from test_sleep_race import Crash

MB = 1_000_000


@pytest.fixture
def db(tmp_path):
    conn = create(tmp_path / "i.sqlite")
    sleep_on(conn)
    yield conn
    conn.close()


def wake_lines(db, phase=None, line=None):
    row = cycle.current(db) or cycle.history(db)[0]
    found = (report.of(db, row["id"]) or {}).get("wake") or report.build(db, row)
    return [x for x in found["lines"] if (phase is None or x["phase"] == phase) and (line is None or x["line"] == line)]


def budgets(db):
    return [json.loads(b) for (b,) in db.execute("SELECT budget FROM web_tasks ORDER BY created_at, rowid")]


def decision(db, task_id):
    row = db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='decision'", (task_id,)).fetchone()
    return json.loads(row[0])


# ---- H1: the cycle's caps bound tasks submitted together --------------------------------------------------------------


def test_tasks_submitted_together_never_hold_more_than_the_cycles_caps(db, monkeypatch):
    """The reviewer's probe: intensity light (4 tasks, 200 requests, 20 MB), four admitted subjects, one pass."""
    research_on(db, monkeypatch, kids=(3, 4, 5, 6))
    sleep_on(db, intensity="light")
    out = cycle.advance(db, T0 + 60)
    cap = cycle.get(db, out["cycle"])["budget"]
    held = budgets(db)
    assert held and sum(b["max_bytes"] for b in held) <= cap["bytes"] == 20 * MB
    assert sum(b["max_requests"] for b in held) <= cap["requests"] == 200
    assert "cycle_budget_spent" in {x.get("word") for x in wake_lines(db, "discover", "submitted")}
    assert cycle.left_now(db, cycle.get(db, out["cycle"]))["bytes"] == 0


def test_rechecks_fit_only_what_the_cycles_other_tasks_left(db, monkeypatch):
    """The re-check's whole-budget fit reads what queued tasks hold, with the real recheck.select and submit."""
    research_on(db, monkeypatch, kids=(3, 4, 7))
    sleep_on(db, intensity="light")
    state.set_config(db, {"idle_recheck": True}, T0)
    cycle.advance(db, T0 + 60)
    origins = [o for _, _, o, _ in tasks(db)]
    assert origins and all(o.startswith("refresh:") for o in origins[:1])
    assert sum(b["max_bytes"] for b in budgets(db)) <= 20 * MB
    assert sum(b["max_requests"] for b in budgets(db)) <= 200


def test_what_is_left_counts_a_finished_tasks_use_and_an_unfinished_tasks_budget(db, monkeypatch):
    research_on(db, monkeypatch)
    out = cycle.advance(db, T0 + 60)
    row = cycle.get(db, out["cycle"])
    (t3, *_), (t4, *_) = tasks(db)
    # each task holds its share of the standard cycle's caps (40 MB / 8 tasks: VAL_CODE 3); research is free (money 0)
    assert cycle.committed(db, row) == {"tasks": 2, "requests": 80, "bytes": 10 * MB, "money": 0.0}
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', usage=? WHERE id=?",
                   (json.dumps({"requests": 3, "bytes": 1000}), t3))
    assert cycle.committed(db, row) == {"tasks": 2, "requests": 43, "bytes": 5 * MB + 1000, "money": 0.0}
    with store.write(db):
        db.execute("UPDATE web_tasks SET usage='[1]' WHERE id=?", (t4,))      # unreadable: it holds the whole cap
    assert cycle.left_now(db, row)["bytes"] == 0 and cycle.left_now(db, row)["requests"] == 0


# ---- M1: a re-check never adopts a task sleep did not create -----------------------------------------------------------


def test_a_recheck_never_adopts_the_timers_own_refresh_task(db, monkeypatch):
    """The reviewer's sequence: sleep writes the re-check intent, the process dies before recheck.submit, the timer's
    own re-check queues refresh:<id>, and the next pass, from another holder, must not link it."""
    research_on(db, monkeypatch, kids=(3, 4, 7))
    state.set_config(db, {"idle_recheck": True}, T0)
    real = recheck.submit
    monkeypatch.setattr(recheck, "submit", lambda *a, **k: (_ for _ in ()).throw(Crash()))
    monkeypatch.setattr(cycle, "_holder", lambda: "first-process")
    with pytest.raises(Crash):
        cycle.advance(db, T0 + 60)
    (intent,) = [i for i in agenda.listing(db) if i["status"] == "intent"]
    kid = int(intent["ref"].split(":")[1])
    monkeypatch.setattr(recheck, "submit", real)
    chosen = recheck.select(db, T0 + 90, limit=3)
    pick = next(p for p in chosen["picks"] if p["knowledge_id"] == kid)
    timer = real(db, pick, chosen["admitted"], T0 + 90)          # the timer's own re-check: no request tag
    monkeypatch.setattr(cycle, "_holder", lambda: "second-process")
    out = cycle.advance(db, T0 + 60 + cycle.LEASE_SECONDS + 1)
    assert db.execute("SELECT count(*) FROM sleep_agenda WHERE task_id=?", (timer["id"],)).fetchone()[0] == 0
    assert timer["id"] not in {t for t, *_ in cycle.linked_tasks(db, out["cycle"])}
    monkeypatch.setattr(cycle, "_holder", cycle._holder)


def test_sleeps_recheck_carries_its_step_tag_and_its_probe_finds_it_by_that_tag(db, monkeypatch):
    research_on(db, monkeypatch, kids=(3, 4, 7))
    state.set_config(db, {"idle_recheck": True}, T0)
    out = cycle.advance(db, T0 + 60)
    first = next(t for t, _, o, _ in tasks(db) if o.startswith("refresh:"))
    assert orchestrator.by_request(db, None, f"{out['cycle']}:recheck.1") == first
    item = next(i for i in agenda.listing(db) if i["task"] == refs.ref("task", first))
    assert item["kind"] == "recheck" and item["status"] == "submitted"


def test_recheck_submit_keeps_its_old_signature_for_the_timer(db, monkeypatch):
    research_on(db, monkeypatch, kids=(7,))
    state.set_config(db, {"idle_recheck": True}, T0)
    chosen = recheck.select(db, T0 + 60)
    task = recheck.submit(db, chosen["picks"][0], chosen["admitted"], T0 + 60)
    assert orchestrator.by_request(db, None, None) is None
    detail = json.loads(db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='submitted'",
                                   (task["id"],)).fetchone()[0])
    assert "request" not in detail


def test_a_recheck_refused_for_budget_settles_its_intent_as_dropped(db, monkeypatch):
    research_on(db, monkeypatch, kids=(3, 4, 7))
    state.set_config(db, {"idle_recheck": True}, T0)

    def refused(*args, **kwargs):
        raise autonomy.BudgetRefused("the daily budget has nothing left")

    monkeypatch.setattr(recheck, "submit", refused)
    cycle.advance(db, T0 + 60)
    rechecks = [i for i in agenda.listing(db) if i["kind"] == "recheck"]
    assert rechecks and {i["status"] for i in rechecks} == {"dropped"}
    assert agenda.pending_intent(db, (cycle.current(db) or cycle.history(db)[0])["id"], "recheck") is None


# ---- M2: the owner's allowance division ------------------------------------------------------------------------------


@pytest.mark.parametrize("rule", ["reserve", "yield"])
def test_sleep_takes_no_place_held_for_reaching(db, monkeypatch, rule):
    """Under reserve or yield (share 0.5 of 4 places: 2 held while a reaching candidate is admitted, here one sleep
    cannot queue, so the places stay held), sleep queues no refreshing subject the idle path could not: at most cap -
    held of them, and then only the reaching subject is left, which has no record to stand on."""
    ranked = research_on(db, monkeypatch, kids=(3, 4, 5))
    sleep_on(db, intensity="deep")
    ranked.append({"excluded": False, "kind": "gap", "mode": "quick_lookup", "reason": "gap", "info_gain": 0.9,
                   "target": {"key": "ostra reach 9", "statement": "The Ostra reach 9 drains the eastern lowland."}})
    state.set_config(db, {"daily_autonomous": {"tasks": 4, "requests": 400, "bytes": 80 * MB},
                          "allowance_division": rule, "reach_share": 0.5}, T0)
    split = autonomy.division(db, T0 + 60)
    assert split["held"] == 2
    cycle.advance(db, T0 + 60)
    refreshing = [t for t, *_ in tasks(db) if not autonomy.reaching(decision(db, t)["autonomy"])]
    assert len(refreshing) == 4 - split["held"] == len(tasks(db))
    assert autonomy.division(db, T0 + 60)["held"] == 2                  # the places stayed held, untaken
    assert "nothing_admitted" in {x.get("word") for x in wake_lines(db, "discover", "submitted")}


def test_with_no_room_left_for_refreshing_sleep_queues_only_reaching_subjects(db, monkeypatch):
    """As autonomy.idle: when the room left is all held for reaching, refreshing candidates are filtered out, and the
    reaching subject is queued (the held places are kept from refreshing only: VAL_CODE 4), its decision event saying
    which path the place went to, so the division counts it as reached."""
    ranked = research_on(db, monkeypatch, kids=(3, 4))
    ranked.append({"excluded": False, "kind": "gap", "mode": "quick_lookup", "reason": "gap", "info_gain": 0.9,
                   "target": {"key": "ostra reach 9", "statement": "The Ostra reach 9 drains the eastern lowland."}})
    with store.write(db):       # a record the reaching subject stands on
        db.execute("INSERT INTO web_feedback(key, effect, created_at) VALUES('ostra reach 9', 'new', ?)", (T0,))
    state.set_config(db, {"allowance_division": "reserve", "reach_share": 0.5}, T0)
    cap = state.get_config(db).daily_autonomous["tasks"]
    monkeypatch.setattr(autonomy, "division", lambda db, now, cfg=None: {"rule": "reserve", "held": cap})
    cycle.advance(db, T0 + 60)
    ((task, *_),) = tasks(db)
    made = decision(db, task)["autonomy"]
    assert made["key"] == "ostra reach 9" and autonomy.reaching(made)
    assert made["division"] == {"rule": "reserve", "held": cap, "refresh_room": 0, "path": "reach"}
    assert autonomy._reach_tasks(db, T0 + 60) == 1
    assert "held_for_reaching" in {x.get("word") for x in wake_lines(db, "discover", "submitted")}


# ---- M3: no salted digest in a step result ---------------------------------------------------------------------------


def test_no_digest_of_a_forgotten_subject_remains_in_any_sleep_table(db, monkeypatch):
    """The reviewer's probe: hypotheses `secret subject 1/2` on a sleep task, the cycle completed, then the task is
    forgotten."""
    research_on(db, monkeypatch)
    out = cycle.advance(db, T0 + 60)
    t3 = tasks(db)[0][0]
    with store.write(db):
        for hid in (1, 2):
            db.execute("INSERT INTO web_hypotheses(id, key, statement, origin, status, task_id, created_at, updated_at) "
                       "VALUES(?, ?, 'a staged hypothesis', 'gap', 'open', ?, ?, ?)",
                       (hid, f"secret subject {hid}", t3, T0, T0))
    for t, *_ in tasks(db):
        finish(db, t)
    assert cycle.advance(db, T0 + 120)["state"] == "completed"
    digests = [agenda.digest(db, f"secret subject {n}") for n in (1, 2)]
    read = json.loads(db.execute("SELECT result FROM sleep_steps WHERE cycle_id=? AND phase='synthesise' AND step='read'",
                                 (out["cycle"],)).fetchone()[0])
    assert read["items"] and all(set(i) == {"kind", "ref", "parent"} for i in read["items"])
    governance.forget_research(db, t3, T0 + 200)
    held = sleep_strings(db)
    assert not [d for d in digests if d in held]


# ---- M4: an allowance held by running tasks ---------------------------------------------------------------------------


def test_an_allowance_held_by_running_tasks_is_allowance_spent_and_drops_nothing(db, monkeypatch):
    """The reviewer's probe: daily requests 20, one started curiosity task holding them."""
    research_on(db, monkeypatch)
    state.set_config(db, {"daily_autonomous": {"tasks": 12, "requests": 20, "bytes": 80 * MB}}, T0)
    running = orchestrator.submit(db, "an earlier look at the lowland", T0, mode="quick_lookup", origin="curiosity")
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='reading', started_at=? WHERE id=?", (T0, running["id"]))
    out = cycle.advance(db, T0 + 60)
    assert out["state"] == "completed" and len(tasks(db)) == 1
    assert agenda.listing(db) == []                                      # no item placed, nothing dropped
    words = {x.get("word") for x in wake_lines(db, "discover", "submitted")}
    assert "allowance_spent" in words and "refused_at_submit" not in words


def test_only_a_privacy_refusal_is_refused_at_submit_and_dropped(db, monkeypatch):
    private = "The Zarkovian clinic covers the Ostra basin lowland survey."
    research_on(db, monkeypatch, kids=(3, 4), texts={3: private})
    state.set_config(db, {"private_terms": ["Zarkovian"]}, T0)
    cycle.advance(db, T0 + 60)
    statuses = {i["ref"]: i["status"] for i in agenda.listing(db)}
    assert statuses == {"knowledge:3": "dropped", "knowledge:4": "submitted"}
    assert "refused_at_submit" in {x.get("word") for x in wake_lines(db, "discover", "submitted")}


# ---- L1: the ledger is opened read only through a proper URI ----------------------------------------------------------


def test_the_ledger_is_read_through_a_file_uri_whatever_its_path_holds(tmp_path, monkeypatch):
    folder = tmp_path / "a#b?c"
    folder.mkdir()
    conn = create(folder / "i.sqlite")
    sleep_on(conn)
    led = ledger.Ledger(ledger.ledger_path(folder / "i.sqlite"))
    for n in range(2):
        led.record({"at": T0 - 100 + n, "purpose": "chat", "status": "ok", "latency_ms": 40.0})
    line = phases._model_calls(conn, (T0 - 3600, T0))
    assert line["n"] == 2 and line["counts"] == {"calls": 2, "avg_latency_ms": 40.0}
    assert not (tmp_path / "a").exists()
    conn.close()


# ---- L2: the guarded count -------------------------------------------------------------------------------------------


def test_guarded_counts_only_what_the_guard_refused(db, monkeypatch):
    research_on(db, monkeypatch)
    cycle.advance(db, T0 + 60)
    t3 = tasks(db)[0][0]
    keys = ("h one", "h two", "h three", "ostra basin 4")      # the last is a subject the agenda already holds
    with store.write(db):
        for hid, key in enumerate(keys, 1):
            db.execute("INSERT INTO web_hypotheses(id, key, statement, origin, status, task_id, created_at, updated_at) "
                       "VALUES(?, ?, 'a staged hypothesis', 'gap', 'open', ?, ?, ?)", (hid, key, t3, T0, T0))
    for t, *_ in tasks(db):
        finish(db, t)
    cycle.advance(db, T0 + 120)
    assert wake_lines(db, "synthesise", "follow_ups")[0]["n"] == 2
    assert wake_lines(db, "synthesise", "guarded")[0]["n"] == 1
    assert wake_lines(db, "synthesise", "known")[0]["n"] == 1
    assert "limit of 2" in sleep_cli.LINE_WORDS["guarded"] and sleep_cli.LINE_WORDS["known"]


# ---- L3: the window ends during harvest ------------------------------------------------------------------------------


def test_a_window_that_ends_during_harvest_says_which_phases_did_not_run(db, monkeypatch):
    research_on(db, monkeypatch)
    out = cycle.advance(db, T0 + 60)
    end = cycle.ends(cycle.get(db, out["cycle"]))
    cycle.advance(db, end - 60)
    reason = cycle.advance(db, end + 1)["reason"]
    assert reason in ("window_end", "duration_cap")
    not_run = {x["phase"]: x for x in wake_lines(db, line="not_run")}
    assert set(not_run) == {"synthesise", "improve"} and {x["word"] for x in not_run.values()} == {reason}
    assert wake_lines(db, "improve", "policies")[0]["n"] == len(report.policies()["policies"])
    assert wake_lines(db, "improve", "no_candidate_supported")
    assert sleep_cli.LINE_WORDS["not_run"]


def test_a_whole_cycle_has_no_not_run_line_and_one_policy_line(db, monkeypatch):
    research_on(db, monkeypatch)
    run_cycle(db, T0 + 60, until=lambda n: n == 1 and [finish(db, t) for t, *_ in tasks(db)])
    assert wake_lines(db, line="not_run") == []
    assert len(wake_lines(db, "improve", "policies")) == 1 and len(wake_lines(db, "improve", "no_candidate_supported")) == 1


# ---- L4: a missing wake report in plain words, by the cycle's state ---------------------------------------------------


def _said(path, capsys, *args):
    assert cli.main(["sleep", "report", *args, "--db", str(path)]) == 0
    return capsys.readouterr().out.splitlines()


def test_a_missing_wake_report_is_worded_by_the_cycles_state(tmp_path, monkeypatch, capsys):
    path = tmp_path / "w.sqlite"
    conn = create(path)
    sleep_on(conn)
    research_on(conn, monkeypatch)
    monkeypatch.setattr(sleep_cli, "_now", lambda: T0 + 7200)
    open_ = cycle.advance(conn, T0 + 60)["cycle"]
    assert _said(path, capsys, "--cycle", open_)[-1] == sleep_cli.NO_WAKE_WORDS["open"]
    cycle.request(conn, T0 + 120, "cancel", by="owner:test")
    cycle.advance(conn, T0 + 130)
    assert _said(path, capsys, "--cycle", open_)[-1] == sleep_cli.NO_WAKE_WORDS["cancelled"]
    monkeypatch.setattr(report, "write", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad_report")))
    done = cycle.start_now(conn, T0 + 300, by="owner:test")["cycle"]
    run_cycle(conn, T0 + 300, until=lambda n: [finish(conn, t) for t, s, *_ in tasks(conn) if s == "queued"])
    assert cycle.get(conn, done)["state"] == "completed"
    assert _said(path, capsys, "--cycle", done)[-1] == sleep_cli.NO_WAKE_WORDS["completed"]
    assert len({sleep_cli.NO_WAKE_WORDS[s] for s in ("open", "cancelled", "completed")}) == 3
    conn.close()


# ---- L5: a large individual never fails a step ------------------------------------------------------------------------


def test_a_slow_measurement_read_never_fails_its_step(db, monkeypatch):
    """The measurement core's reads grow with the evidence (10 s at a million rows, S1-C fix round): the steps that
    call them have no local deadline, so a large individual never ends a cycle `step_failed`."""
    from neuroscifi.mcs import competence

    research_on(db, monkeypatch)
    store.set_config(db, {"mcs_observe": True}, T0)
    clock = [0.0]
    monkeypatch.setattr(cycle, "_monotonic", lambda: clock[0])
    real = competence.registry

    def slow(*args, **kwargs):
        clock[0] += 3 * cycle.STEP_DEADLINE
        return real(*args, **kwargs)

    monkeypatch.setattr(competence, "registry", slow)
    run_cycle(db, T0 + 60, until=lambda n: [finish(db, t) for t, s, *_ in tasks(db) if s == "queued"])
    row = cycle.history(db)[0]
    assert row["state"] == "completed" and row["report"]["closing"] != "step_failed"
    assert {s.step for s in cycle.plan() + list(cycle.CLOSING) if s.local and s.step in
            ("competence", "validate.mcs", "snapshot.read")} == set()


# ---- L6, L8: the count keys and the superseded outcome ---------------------------------------------------------------


def test_other_is_a_count_key_for_words_another_module_owns():
    assert refs.allowed("other", key=True)
    refs.checked({"counts": {refs.word("a_state_of_tomorrow"): 1}}, strict=True)


def test_a_superseded_consolidation_is_kept_provisional():
    assert phases._outcome("completed", json.dumps({"consolidation": {"superseded": [4]}})) == "kept_provisional"
    assert phases._outcome("partial", json.dumps({"consolidation": {"superseded": [4]}})) == "kept_provisional"


# ---- L7: refused subjects do not hide the rest of admission's order ---------------------------------------------------


def test_subjects_already_queued_do_not_keep_admissions_top_places(db, monkeypatch):
    kids = (11, 12, 13, 14, 15, 16)
    research_on(db, monkeypatch, kids=kids)
    sleep_on(db, intensity="deep")
    state.set_config(db, {"daily_autonomous": {"tasks": 20, "requests": 400, "bytes": 80 * MB}}, T0)
    top = autonomy.admission(db, T0 + 30, path="sleep")["chosen"]
    assert len(top) == 5
    for pick in top:                                            # each already in flight: sleep will not link it
        orchestrator.submit(db, pick["objective"], T0 + 30, mode=pick["mode"], origin="curiosity")
    cycle.advance(db, T0 + 60)
    mine = {decision(db, t)["autonomy"]["knowledge_id"] for t, *_ in tasks(db)[5:]}
    assert mine == set(kids) - {p["knowledge_id"] for p in top}


# ---- test adequacy: a whole cycle with mcs_observe on ------------------------------------------------------------------


def test_a_whole_cycle_with_measurement_on(db, monkeypatch):
    research_on(db, monkeypatch)
    store.set_config(db, {"mcs_observe": True}, T0)
    run_cycle(db, T0 + 60, until=lambda n: n == 1 and [finish(db, t) for t, *_ in tasks(db)])
    row = cycle.history(db)[0]
    assert row["state"] == "completed" and row["report"]["closing"] == "work_done"
    competence = wake_lines(db, "reflect", "competence")[0]
    assert competence.get("word") != "not_observed"
    assert len(wake_lines(db, "reflect", "calibration")) == len(refs.MCS_EXTERNAL)
    assert wake_lines(db, "validate", "sentinel")[0].get("word") != "not_observed"
    assert db.execute(
        "SELECT count(*) FROM sleep_snapshots WHERE json_extract(record,'$.competence') IS NOT NULL").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM sleep_steps WHERE cycle_id=? AND state!='done'",
                      (row["id"],)).fetchone()[0] == 0


# ---- the word tables the console serves -------------------------------------------------------------------------------


def test_the_cli_word_tables_cover_every_word_the_console_shows():
    assert set(sleep_cli.KIND_WORDS) == set(agenda.KINDS)
    assert set(sleep_cli.VERDICT_WORDS) == set(refs.VERDICTS)
    assert set(sleep_cli.POLICY_NAME_WORDS) == {p["policy"] for p in report.policies()["policies"]}
    assert set(sleep_cli.CATEGORY_WORDS) >= {p["category"] for p in report.policies()["policies"]}
    assert set(sleep_cli.TRIGGER_WORDS) == {"schedule", "manual"}           # sleep_cycles.trigger's CHECK
    assert set(sleep_cli.POLICY_NAME_WORDS) | set(sleep_cli.CATEGORY_WORDS) == set(refs.POLICY_WORDS)
    assert set(sleep_cli.NO_WAKE_WORDS) == {"open", "cancelled", "completed", "missed"}
    assert set(refs.COUNT_KEYS) == set(sleep_cli.COUNT_WORDS)                # every count key, and only those
    assert all(sleep_cli._said_word(word) != word or "_" not in word for word in refs.LINE_WORD_VALUES)
    tables = (sleep_cli.LINE_WORDS, sleep_cli.SKIP_WORDS, sleep_cli.AGENDA_WORDS, sleep_cli.KIND_WORDS,
              sleep_cli.VERDICT_WORDS, sleep_cli.POLICY_NAME_WORDS, sleep_cli.CATEGORY_WORDS, sleep_cli.TRIGGER_WORDS,
              sleep_cli.NO_WAKE_WORDS, sleep_cli.COUNT_WORDS, sleep_cli.VALUE_WORDS, sleep_cli.CLOSE_WORDS)
    said = [text for table in tables for text in table.values()]
    assert all(text and "individual" not in text and "'" not in text and "_" not in text for text in said)
    assert sleep_cli.LINE_WORDS["snapshot"] == "day’s snapshot"


def test_the_reworded_sentences_the_console_review_asked_for():
    assert sleep_cli.LINE_WORDS["growth"] == "size of what is stored, growth in bytes since the last snapshot"
    assert sleep_cli.LINE_WORDS["competence"] == "how past research turned out, by kind"
    assert sleep_cli.LINE_WORDS["m1"] == "self-adjustment"
    assert sleep_cli.LINE_WORDS["retention"] == "comparison with the last snapshot"
    assert sleep_cli.LINE_WORDS["own_output"] == "its own earlier answers recognised"
    assert sleep_cli.SKIP_WORDS["growth_bound"] == "what is stored grew past its limit since the last snapshot"
    assert (sleep_cli.SKIP_WORDS["within_bound"], sleep_cli.SKIP_WORDS["over_bound"]) == (
        "within its limit", "over its limit")


def test_a_count_under_a_key_nobody_registered_is_shown_as_other():
    assert report.line("consolidate", "swept", 3, counts={"expired": 1, "new_kind_of_row": 2})["counts"] == {
        "expired": 1, "other": 2}


def test_every_word_and_count_key_a_whole_cycle_writes_has_plain_words(db, monkeypatch):
    research_on(db, monkeypatch)
    store.set_config(db, {"mcs_observe": True}, T0)
    run_cycle(db, T0 + 60, until=lambda n: n == 1 and [finish(db, t, sources=("page", "pdf")) for t, *_ in tasks(db)])
    lines = wake_lines(db)
    assert lines and all(x["line"] in sleep_cli.LINE_WORDS for x in lines)
    assert all(k in sleep_cli.COUNT_WORDS for x in lines for k in x.get("counts", {}))
    assert all(sleep_cli._said_word(x["word"]) != x["word"] or "_" not in x["word"] for x in lines if "word" in x)
