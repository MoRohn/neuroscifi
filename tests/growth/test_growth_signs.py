"""growth/signs.py: the needs that show in requests that failed, were asked again, were given up, took long, or whose skill
the owner took back. Each from a fixed count on, once a class and project, in fixed words only; what is noted waits for
checked requests and takes the same steps and the same gate. The model is scripted."""
import json

import pytest

import chainkit as ck
import growthkit as kit
from growthkit import DAY, T0
from neuroscifi.growth import outside, process, signs, view
from neuroscifi.growth import store as growth
from neuroscifi.nervous import skills

A, B = "a1" * 8, "b2" * 8
HOUR = 3600.0


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def request(db, n, *, at=None, effect=A, verbs=("organize",), outcome="verified", reason=None, asked=None, steps=3,
            seconds=60.0, worked=None, project=None, device="home", origin="task"):
    """The n-th request, an hour after the one before, each asked in words of its own. `seconds` from its start to its end;
    `worked`: the working time its record says, the same when None."""
    at = T0 + n * HOUR if at is None else at
    kit.write(db, "INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) VALUES(?, ?, 'act', "
                  "'completed', 'cli', ?, ?)", (kit.task_id(n), f"put wages-{n}.txt in Harbour", at, at))
    kit.write(db, "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
                  "objective_digest, ceiling, initial_digest, started_at, outcome, channel, finished_at, reason, steps, seconds) "
                  "VALUES(?, ?, ?, ?, 'files', ?, ?, ?, ?, 'persistent', ?, ?, ?, ?, ?, ?, ?, ?)",
              (kit.episode_id(n), kit.task_id(n), origin, device, kit.CLASS, effect, json.dumps(list(verbs)),
               f"{asked or n:064x}", "1" * 64, at, outcome, "independent" if outcome == "verified" else "none", at + seconds,
               reason, steps, seconds if worked is None else worked))
    if project:
        kit.tag(db, project, n)
    return kit.episode_id(n)


def found(db, now=T0 + 2 * DAY):
    return [(n.source, n.effect, n.project, n.requests) for n in signs.found(db, now)]


def noted(db):
    return growth.opportunities(db)


def rests_on(db, held):
    return {r for role, _k, r in growth.refs(db, "opportunity", held["id"]) if role == "evidence"}


# ---- each source -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("outcome", ["failed", "exhausted"])
def test_two_requests_that_failed_show_a_need_and_one_does_not(db, outcome):
    first = request(db, 1, outcome=outcome)
    assert found(db) == []
    second = request(db, 2, outcome=outcome)
    assert found(db) == [("failure", A, None, [first, second])]


@pytest.mark.parametrize("outcome, reason", [("refused", "no_grant"), ("unverified", None), ("cancelled", "halted"),
                                             ("verified", None)])
def test_what_was_refused_or_not_checked_or_stopped_with_everything_is_no_failure(db, outcome, reason):
    for n in range(1, 5):
        request(db, n, outcome=outcome, reason=reason)
    assert found(db) == []


def test_two_requests_the_person_gave_up_show_a_need(db):
    first = request(db, 1, outcome="cancelled", reason="cancelled")
    assert found(db) == []
    assert found(db) == [] and request(db, 2, outcome="cancelled", reason="cancelled") and found(db) == [
        ("abandoned", A, None, [first, kit.episode_id(2)])]


def test_a_request_made_again_within_a_day_of_one_that_was_not_done_is_a_retry(db):
    """What counts is the second time, whatever became of it; twice the same words after it was done is no retry."""
    request(db, 1, outcome="unverified", asked=70)
    again = request(db, 2, asked=70)
    request(db, 3, asked=70)
    assert found(db) == []
    request(db, 4, outcome="unverified", asked=71)
    late = request(db, 5, at=T0 + 4 * HOUR + 60 + DAY + 1, asked=71)
    assert found(db, T0 + 3 * DAY) == []
    request(db, 6, at=T0 + 40 * HOUR, outcome="unverified", asked=72)
    other = request(db, 7, at=T0 + 41 * HOUR, asked=72)
    assert found(db, T0 + 3 * DAY) == [("retry", A, None, [again, other])] and late not in found(db, T0 + 3 * DAY)[0][3]


@pytest.mark.parametrize("usual, slow, is_slow", [
    ({"steps": 3}, {"steps": 6}, True), ({"steps": 3}, {"steps": 5}, False), ({"steps": 1}, {"steps": 2}, False),
    ({"seconds": 60.0}, {"seconds": 120.0}, True), ({"seconds": 60.0}, {"seconds": 119.0}, False),
    ({"seconds": 10.0}, {"seconds": 39.0}, False)])
def test_a_slow_path_took_twice_the_usual_of_its_own_class(db, usual, slow, is_slow):
    for n in range(1, 6):
        request(db, n, **usual)
    first = request(db, 6, **slow)
    assert found(db) == []
    second = request(db, 7, **slow)
    assert found(db) == ([("slow_path", A, None, [first, second])] if is_slow else [])


def test_a_request_paused_and_taken_up_again_later_is_not_slow(db):
    """What counts is the working time over all its runs, not how long ago it was begun."""
    for n in range(1, 6):
        request(db, n)
    for n in (6, 7):
        request(db, n, seconds=3000.0, worked=61.0)
    assert found(db) == []
    slow = [request(db, n, seconds=3000.0, worked=121.0) for n in (8, 9)]
    assert found(db) == [("slow_path", A, None, slow)]


@pytest.mark.parametrize("unknown", ["the usual", "the slow"])
def test_a_request_whose_working_time_was_not_recorded_says_nothing_of_how_long_it_took(db, unknown):
    for n in range(1, 6):
        request(db, n, worked=0.0 if unknown == "the usual" and n > 1 else None)
    for n in (6, 7):
        request(db, n, seconds=3000.0, worked=0.0 if unknown == "the slow" else None)
    assert found(db) == []


def test_nothing_is_slow_before_the_class_has_five_checked_requests_or_against_another_class(db):
    for n in range(1, 5):
        request(db, n)
    for n in range(5, 7):
        request(db, n, effect=B)
    for n in range(7, 9):
        request(db, n, effect=B, steps=30)
    request(db, 9, steps=30)
    assert found(db) == []


def test_a_skill_the_owner_took_back_is_a_correction_once(tmp_path, monkeypatch):
    w = ck.World(tmp_path, monkeypatch, enabled=True)
    w.three()
    ck.advance(w)
    (skill,) = w.skills("active")
    w.clock.advance(HOUR)
    skills.take_back(w.db, skill["id"], w.clock())
    (need,) = signs.found(w.db, w.clock())
    assert need.source == "correction" and need.effect == skill["intent_class"] and len(need.requests) >= signs.FEWEST
    w.clock.advance(HOUR)
    before = w.count("growth_opportunities")
    for _ in range(3):
        ck.advance(w)
    (held,) = [o for o in noted(w.db) if o["source"] == "correction"]
    assert (held["state"], held["hold"], held["kind"]) == ("noted", "evidence", "atomic")
    assert w.count("growth_opportunities") == before + 1 and not w.skills("active")     # (the lessons stay refused)
    assert signs.found(w.db, w.clock()) == []


# ---- what a need is ----------------------------------------------------------------------------------------------------

def test_a_failure_belongs_to_the_class_its_verbs_have_when_the_request_is_done(db):
    request(db, 1, effect=A, verbs=("create",))
    request(db, 2, effect=B, verbs=("create",), outcome="failed")
    request(db, 3, effect="c3" * 8, verbs=("create",), outcome="failed")
    assert found(db) == [("failure", A, None, [kit.episode_id(2), kit.episode_id(3)])]
    request(db, 4, effect="d4" * 8, verbs=("create",))                  # two classes now: which one is not known
    assert found(db) == []


def test_requests_of_two_projects_or_of_one_and_none_are_never_counted_together(db):
    request(db, 1, outcome="failed", project="Harbour House")
    request(db, 2, outcome="failed", project="Allotment")
    request(db, 3, outcome="failed")
    signs.note(db, T0 + DAY)
    assert found(db) == [] and noted(db) == []
    request(db, 4, outcome="failed", project="Allotment")
    signs.note(db, T0 + DAY)
    (held,) = noted(db)
    assert held["project_digest"] == growth.project_digest(db, "Allotment")
    assert rests_on(db, held) == {kit.episode_id(2), kit.episode_id(4)}


def test_only_the_persons_own_requests_at_home_of_the_last_thirty_days_count(db):
    for n in (1, 2):
        request(db, n, outcome="failed", device="d" * 16)
    for n in (3, 4):
        request(db, n, outcome="failed", origin="delegated")
    assert found(db) == []
    request(db, 5, outcome="failed")
    request(db, 6, outcome="failed")
    assert len(found(db)) == 1 and found(db, T0 + signs.WINDOW + 6 * HOUR) == []


def test_many_odd_events_are_one_opportunity_a_class_and_one_event_a_class_is_none(db):
    for n in range(1, 21):
        request(db, n, outcome="failed", effect=f"{n:016x}", verbs=("create",) if n % 2 else ("organize",))
    signs.note(db, T0 + DAY)
    assert noted(db) == []                                              # (twenty classes, one event each)
    for n in range(21, 41):
        request(db, n, outcome=("failed", "cancelled")[n % 2], reason="cancelled" if n % 2 else None)
        signs.note(db, T0 + 2 * DAY)
    (held,) = noted(db)
    # given up twice before it had failed twice; from then on each failure is evidence of the same need
    assert held["source"] == "abandoned" and len(rests_on(db, held)) == 12


def test_nothing_textual_is_stored(db):
    for n in (1, 2):
        request(db, n, outcome="failed", project="Harbour House")
    signs.note(db, T0 + DAY)
    (held,) = noted(db)
    assert held["shape"] == {"verbs": ["organize"], "requests": 2}
    kept = "\n".join(str(row) for table in ("growth_opportunities", "growth_refs", "growth_steps", "growth_forecasts")
                     for row in db.execute(f"SELECT * FROM {table}")).casefold()
    assert "wages" not in kept and "harbour" not in kept and "put " not in kept and f"{1:064x}" not in kept


@pytest.mark.parametrize("source, words", [("failure", "this went wrong before"), ("correction", "you corrected it"),
                                           ("retry", "you had to ask again"), ("slow_path", "doing this took long"),
                                           ("abandoned", "a task was given up")])
def test_each_source_has_its_words(source, words):
    assert source in signs.SOURCES and view.NEEDS[source] == words


# ---- in the one queue ----------------------------------------------------------------------------------------------------

def spoiled(w, n, like):
    """One more request with these verbs, asked now, that failed."""
    w.clock.advance(60)
    done = request(w.db, n, at=w.clock() - 5, effect=f"{n:016x}", verbs=tuple(like["verbs"]), outcome="failed", seconds=1.0)
    with ck.store.write(w.db):
        w.db.execute("UPDATE nervous_episodes SET env_class=? WHERE id=?", (like["env_class"], done))
    return done


def test_a_need_that_shows_in_failures_waits_for_lessons_and_then_passes_the_same_gate(tmp_path, monkeypatch):
    w = ck.World(tmp_path, monkeypatch, enabled=True)
    one = w.rename(0).episode
    bad = {spoiled(w, n, one) for n in (901, 902)}
    out = ck.advance(w)
    held = w.opportunity
    assert (held["source"], held["state"], held["hold"], w.steps) == ("failure", "noted", "evidence", [])
    assert held["effect_class"] == one["intent_class"] and rests_on(w.db, held) == bad
    assert out["operations"] == 0 and not w.skills() and w.charged() == 0
    w.rename(1), w.rename(2)
    ck.advance(w)
    assert w.opportunity["id"] == held["id"] and w.opportunity["source"] == "failure"
    ck.in_use_once(w)                                                   # (every trial of the gate, as for any need)


def test_failures_do_not_bring_back_what_was_turned_down_without_new_lessons(tmp_path, monkeypatch):
    import lookkit
    w = ck.World(tmp_path, monkeypatch, enabled=True)
    lookkit.failed(w, monkeypatch)
    trials, like = len(w.trials()), w.db.execute("SELECT verbs, env_class FROM nervous_episodes LIMIT 1").fetchone()
    like = {"verbs": json.loads(like[0]), "env_class": like[1]}
    for n in (901, 902):
        spoiled(w, n, like)
    for _ in range(2):
        ck.advance(w)
    (waiting,) = [o for o in noted(w.db) if o["source"] == "failure"]
    assert waiting["state"] == "noted" and len(w.trials()) == trials
    w.clock.advance(signs.WINDOW + 1)
    ck.advance(w)
    assert growth.get(w.db, waiting["id"])["state"] == "expired"
    spoiled(w, 903, like)                                               # one more: the two before were counted
    ck.advance(w)
    assert len([o for o in noted(w.db) if o["source"] == "failure"]) == 1


def crowd(db, like, n=210):
    """`n` newer opportunities in the state of `like`, each of a class of its own."""
    row = dict(zip(growth.COLUMNS, db.execute(f"SELECT {', '.join(growth.COLUMNS)} FROM growth_opportunities WHERE id=?",
                                              (like["id"],)).fetchone()))
    for i in range(1, n + 1):
        new = row | {"id": f"go_{i:032x}", "digest": f"{i:032x}", "effect_class": f"{i:016x}", "created_at": row["created_at"] + i}
        kit.write(db, f"INSERT INTO growth_opportunities({', '.join(new)}) VALUES({', '.join('?' * len(new))})",
                  tuple(new.values()))


def test_what_was_turned_down_stays_so_however_many_other_needs_wait(db):
    done = [request(db, n) for n in (1, 2, 3)]
    need = {"owner": None, "intent_class": A, "env_class": kit.CLASS, "episodes": done}
    turned = process.notice(db, kind="atomic", source="repeat_success", environment="files", env_class=kit.CLASS,
                            effect_class=A, shape={"verbs": ["organize"]}, evidence=[("episode", e) for e in done], now=T0 + DAY)
    process.close(db, turned.id, "rejected", "trial_failed", T0 + DAY)
    for n in (4, 5):
        request(db, n, outcome="failed")
    signs.note(db, T0 + DAY)
    (waiting,) = growth.opportunities(db, states=("noted",))
    assert signs.waits(waiting) and signs.holds_back(db, need)
    crowd(db, waiting)
    assert signs.holds_back(db, need)


def test_a_need_that_was_begun_gains_nothing_however_many_others_were_begun_since(db):
    done = [request(db, n) for n in (1, 2, 3)]
    begun = process.notice(db, kind="atomic", source="repeat_success", environment="files", env_class=kit.CLASS,
                           effect_class=A, shape={"verbs": ["organize"]}, evidence=[("episode", e) for e in done], now=T0 + DAY)
    growth.advance(db, begun.id, "noted", "screened", T0 + DAY)
    held = growth.get(db, begun.id)
    crowd(db, held)
    for n in (4, 5):
        request(db, n, outcome="failed")
    signs.note(db, T0 + DAY)
    assert rests_on(db, held) == set(done)


def test_a_failed_request_among_the_evidence_does_not_hide_what_the_others_did(tmp_path, monkeypatch):
    """A look outside asks by what the requests did (growth/outside.py); one that failed did nothing that says it."""
    w = ck.World(tmp_path, monkeypatch, enabled=True)
    one = w.rename(0).episode
    bad = [spoiled(w, n, one) for n in (901, 902)]
    ck.advance(w)
    assert outside.effect_of(w.db, w.opportunity) is None               # (nothing that was done to say)
    w.rename(1), w.rename(2)
    ck.advance(w)
    assert set(bad) < rests_on(w.db, w.opportunity) and outside.effect_of(w.db, w.opportunity) == "move_path"


def test_a_request_cancelled_in_the_real_loop_reads_as_given_up(tmp_path, monkeypatch):
    w = ck.World(tmp_path, monkeypatch, enabled=True)

    def stop(messages):
        with ck.store.write(w.db):
            w.db.execute("UPDATE web_tasks SET cancel_requested=1 WHERE status='acting'")
        return [ck.typed.call("read_file", path=f"{name}.txt")]
    for name in ("one", "two"):
        w.clock.advance(60)
        ck.typed.lay_out(w.ws, {f"{name}.txt": "x\n"}, "index.txt")
        task = ck.typed.act_task(w.db, f"Rename {name}.txt to {name}-new.txt")
        goal = [ck.typed.exists(f"{name}-new.txt"), ck.typed.absent(f"{name}.txt")]
        ck.typed.run(w.db, w.path, task, ck.typed.Scripted({"goal": goal}, [stop, [ck.typed.call("read_file", path="x")]]),
                     clock=w.clock, policy=ck.typed.TYPED)
        assert w.seen(task).outcome == "cancelled"
    assert [n.source for n in signs.found(w.db, w.clock())] == ["abandoned"]
