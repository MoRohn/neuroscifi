"""growth/anticipate.py: what a project's own checked requests say will be asked next, written before anything is prepared
for it, answered once, and what it may not do. The model is scripted."""
from pathlib import Path

import pytest

import chainkit as ck
import growthkit as kit
from growthkit import DAY, T0
from neuroscifi.growth import forecasts, process, queue, steps
from neuroscifi.growth import store as growth
from neuroscifi.instance import checkpoints, forgetting, governance, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.webcortex import orchestrator, projects

A, B, C = "a1" * 8, "b2" * 8, "c3" * 8
HOUR = 3600.0
HOUSE, PLOT = "Harbour House", "Allotment"
OTHER = "Kindly rename {} to {}"


@pytest.fixture
def anticipate():
    assert (Path(steps.__file__).parent / "anticipate.py").exists(), "growth foresees nothing in a project"
    from neuroscifi.growth import anticipate
    return anticipate


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def request(db, n, at, effect=A, project=HOUSE, outcome="verified", skill=None):
    """A request made `at`, done a minute later; `outcome` None: still running."""
    kit.write(db, "INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) VALUES(?, ?, 'act', "
                  "?, 'cli', ?, ?)", (kit.task_id(n), f"put file {n} in its folder", "completed" if outcome else "acting",
                                      at, at))
    done = (outcome, "independent", at + 60) if outcome else (None, None, None)
    kit.write(db, "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
                  "objective_digest, ceiling, initial_digest, started_at, outcome, channel, finished_at, reflex, skill_id) "
                  "VALUES(?, ?, 'task', 'home', 'files', ?, ?, '[\"organize\"]', ?, 'persistent', ?, ?, ?, ?, ?, ?, ?)",
              (kit.episode_id(n), kit.task_id(n), kit.CLASS, effect, "0" * 64, "1" * 64, at + 1, *done, int(bool(skill)),
               skill))
    if project:
        kit.tag(db, project, n)
    return n


def three(db, first=1, project=HOUSE, effect=A, at=T0):
    return [request(db, first + i, at + i * HOUR, effect, project) for i in range(3)]


def foresee(anticipate, db, now, scripted=False):
    anticipate.foresee(db, now, now + DAY, scripted=scripted)


def needs(db, state=None):
    return forecasts.forecasts(db, kind="need", state=state)


def one(found):
    assert len(found) == 1, found
    return found[0]


def abstained(db):
    return [f for f in forecasts.forecasts(db, kind="abstain") if f["subject"] == "need"]


def digest(db, project):
    return growth.project_digest(db, project)


# ---- the rule --------------------------------------------------------------------------------------------------------

def test_what_was_asked_three_times_in_a_project_is_foreseen_there_with_its_figures(db, anticipate):
    three(db)
    foresee(anticipate, db, T0 + DAY)
    need = one(needs(db))
    assert (need["subject"], need["operation"], need["probability"], need["project_digest"], need["demand"]) == \
        (A, A, 0.75, digest(db, HOUSE), "spontaneous")
    assert need["version"] == anticipate.VERSION and need["check_word"] == "request_matched"
    assert need["expires_at"] == T0 + DAY + 7 * DAY and need["committed_at"] == T0 + DAY
    assert need["inputs"] == {"rule": "recurrence", "evidence_for": 1, "evidence_against": 0, "seen": 3,
                              "horizon_s": 604800}
    assert {r for _, _, r in growth.refs(db, "forecast", need["id"], "evidence")} == {kit.episode_id(n) for n in (1, 2, 3)}
    before = growth.refs(db, "forecast", need["id"])
    request(db, 4, T0 + DAY + 30)
    foresee(anticipate, db, T0 + DAY + 60)
    assert needs(db) == [need] and abstained(db) == []               # once while its window is open, and as it was written
    assert growth.refs(db, "forecast", need["id"]) == before


def test_a_request_that_twice_followed_another_is_foreseen_once_that_one_is_asked(db, anticipate):
    for n, (effect, at) in enumerate([(A, 0), (B, HOUR), (A, 3 * DAY), (B, 3 * DAY + HOUR), (A, 6 * DAY)], 1):
        request(db, n, T0 + at, effect)
    foresee(anticipate, db, T0 + 6 * DAY + HOUR)
    found = {f["subject"]: f for f in needs(db)}
    assert found[B]["inputs"]["rule"] == "sequence" and found[B]["probability"] == 0.8333
    assert found[B]["rank"] == 1 and found[A]["rank"] == 2 and found[A]["inputs"]["rule"] == "recurrence"
    assert found[B]["alternatives"] == [{"effect": A, "score": 0.75}]


def test_what_was_asked_in_one_week_of_many_is_not_foreseen(db, anticipate):
    three(db)
    for week in range(1, 5):
        request(db, 10 + week, T0 + week * 7 * DAY, C if week % 2 else B)
    foresee(anticipate, db, T0 + 28 * DAY + 5 * HOUR)
    assert needs(db) == [] and len(abstained(db)) == 1


@pytest.mark.parametrize("outcome", ["unverified", "failed", None])
def test_only_checked_requests_are_evidence(db, anticipate, outcome):
    request(db, 1, T0)
    request(db, 2, T0 + HOUR)
    request(db, 3, T0 + 2 * HOUR, outcome=outcome)
    foresee(anticipate, db, T0 + DAY)
    assert needs(db) == []


def test_too_little_evidence_gives_one_abstention_a_day_a_project(db, anticipate):
    request(db, 1, T0)
    request(db, 2, T0, project=PLOT)
    for hours in (1, 2, 3):
        foresee(anticipate, db, T0 + hours * HOUR)
    assert [(f["subject"], f["probability"], f["project_digest"]) for f in abstained(db)] == \
        [("need", None, digest(db, p)) for p in (PLOT, HOUSE)] and needs(db) == []
    anticipate.foresee(db, T0 + 26 * HOUR, T0 + 26 * HOUR + DAY, scripted=False)
    assert len(abstained(db)) == 4 and growth.opportunities(db) == []


def test_nothing_is_foreseen_or_abstained_from_outside_a_project(db, anticipate):
    three(db, project=None)
    foresee(anticipate, db, T0 + DAY)
    assert kit.rows(db, "growth_forecasts") == []


def test_a_scripted_profile_is_labelled_solicited(db, anticipate):
    three(db)
    foresee(anticipate, db, T0 + DAY, scripted=True)
    assert [f["demand"] for f in needs(db)] == ["solicited"]


# ---- the fence -------------------------------------------------------------------------------------------------------

def test_two_projects_never_share_evidence_or_forecasts(db, anticipate):
    request(db, 1, T0), request(db, 2, T0 + 60)
    request(db, 3, T0 + 120, project=PLOT), request(db, 4, T0 + 180, project=PLOT), request(db, 5, T0, project=None)
    foresee(anticipate, db, T0 + HOUR)
    assert needs(db) == []                                           # five in all, never three in one project
    request(db, 6, T0 + 240)
    foresee(anticipate, db, T0 + 2 * HOUR)
    need = one(needs(db))
    assert need["project_digest"] == digest(db, HOUSE)
    assert {r for _, _, r in growth.refs(db, "forecast", need["id"])} == {kit.episode_id(n) for n in (1, 2, 6)}
    request(db, 7, T0 + 3 * HOUR, project=PLOT)
    request(db, 8, T0 + 3 * HOUR, project=None)
    anticipate.answer(db, T0 + 4 * HOUR)
    assert needs(db, "open") == [need]                               # neither the other project's request nor a loose one


def test_the_same_kind_of_request_foreseen_in_two_projects_is_answered_in_each_by_its_own(db, anticipate):
    three(db), three(db, first=11, project=PLOT)
    foresee(anticipate, db, T0 + DAY)
    request(db, 4, T0 + 2 * DAY)
    anticipate.answer(db, T0 + 3 * DAY)
    assert {f["project_digest"]: f["outcome"] for f in needs(db)} == {digest(db, HOUSE): "hit", digest(db, PLOT): ""}


def test_no_name_and_no_word_of_a_request_is_stored(db, anticipate):
    three(db)
    foresee(anticipate, db, T0 + DAY)
    request(db, 9, T0 + 2 * DAY)
    anticipate.answer(db, T0 + 3 * DAY)
    kept = str([kit.rows(db, t) for t in ("growth_forecasts", "growth_refs", "growth_opportunities")]).casefold()
    assert "harbour" not in kept and "folder" not in kept and "put file" not in kept


# ---- the answer ------------------------------------------------------------------------------------------------------

def foreseen(anticipate, db, effect=A):
    three(db, effect=effect)
    foresee(anticipate, db, T0 + DAY)
    need = one(needs(db))
    return need["id"]


def test_the_next_request_is_a_hit_once_and_a_second_answer_is_refused(db, anticipate):
    fid = foreseen(anticipate, db)
    request(db, 4, T0 + 2 * DAY, outcome="failed"), request(db, 5, T0 + 3 * DAY)
    for _ in range(2):
        anticipate.answer(db, T0 + 4 * DAY)
    held = forecasts.get(db, fid)
    assert (held["outcome"], held["ready"], held["resolved_at"], held["resolved_ref"]) == \
        ("hit", 0, T0 + 2 * DAY, "episode:" + kit.episode_id(4))
    with pytest.raises(Conflict):
        forecasts.resolve(db, fid, "miss", T0 + 9 * DAY)


def test_a_request_from_before_the_forecast_answers_nothing(db, anticipate):
    request(db, 9, T0 + DAY - 60, outcome="failed")
    fid = foreseen(anticipate, db)
    anticipate.answer(db, T0 + 2 * DAY)
    assert forecasts.get(db, fid)["state"] == "open"


def settled(anticipate, db, fid, now=T0 + 9 * DAY):
    for _ in range(2):
        anticipate.answer(db, now)
        process.settle(db, now, observed=lambda f: anticipate.observed(db, f))
    held = forecasts.get(db, fid)
    with pytest.raises(Conflict):
        forecasts.resolve(db, fid, "hit", now + 1)
    return held["outcome"]


def test_a_window_that_passed_without_the_request_is_a_miss(db, anticipate):
    fid = foreseen(anticipate, db)
    request(db, 4, T0 + 2 * DAY, effect=B)
    assert settled(anticipate, db, fid) == "miss"


def test_a_hit_found_only_after_the_window_closed_is_still_a_hit(db, anticipate):
    fid = foreseen(anticipate, db)
    request(db, 4, T0 + 7 * DAY)
    assert settled(anticipate, db, fid) == "hit"


@pytest.mark.parametrize("why", ["running", "forgotten", "evidence"])
def test_a_window_that_was_not_seen_whole_is_unknown(db, anticipate, why):
    fid = foreseen(anticipate, db)
    request(db, 4, T0 + 2 * DAY, outcome=None if why == "running" else "verified")
    for n in {"running": (), "forgotten": (4,), "evidence": (1, 2, 3, 4)}[why]:
        governance.forget_research(db, kit.task_id(n), T0 + 3 * DAY)
    if why == "evidence":
        anticipate.answer(db, T0 + 3 * DAY + 1)                      # at once: it rests on nothing any more
        assert forecasts.get(db, fid)["outcome"] == "unknown"
    assert settled(anticipate, db, fid) == "unknown"


@pytest.mark.parametrize("since, ready", [(T0 + 2 * DAY - 1, 1), (T0 + 2 * DAY, 0), (T0 + 2 * DAY + 30, 0)])
def test_ready_compares_when_the_skill_came_into_use_with_when_the_request_was_made(db, anticipate, since, ready):
    fid = foreseen(anticipate, db, kit.EFFECT)
    kit.skill(db, 1)
    kit.write(db, "UPDATE nervous_skills SET state_at=?, updated_at=? WHERE id=?", (since, since, kit.skill_id(1)))
    request(db, 4, T0 + 2 * DAY, kit.EFFECT)
    anticipate.answer(db, T0 + 3 * DAY)
    assert (forecasts.get(db, fid)["outcome"], forecasts.get(db, fid)["ready"]) == ("hit", ready)


@pytest.mark.parametrize("effect, held", [(A, {}), (kit.EFFECT, {"state": "proposed", "reason": "induced"})])
def test_a_skill_that_waits_or_does_something_else_is_no_readiness(db, anticipate, effect, held):
    fid = foreseen(anticipate, db, effect)
    kit.skill(db, 1, **held)
    request(db, 4, T0 + 2 * DAY, effect)
    anticipate.answer(db, T0 + 3 * DAY)
    assert forecasts.get(db, fid)["ready"] == 0


# ---- what a forecast may not do ----------------------------------------------------------------------------------------

def test_a_forecast_alone_changes_no_skill_no_budget_and_no_file(db, anticipate, tmp_path):
    three(db)
    kit.skill(db, 1, state="proposed", reason="induced")
    tables = [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")]

    def held():
        return {t: kit.rows(db, t) for t in tables if t not in ("growth_forecasts", "growth_refs")}
    before, files = held(), sorted(p.name for p in tmp_path.iterdir())
    foresee(anticipate, db, T0 + DAY)
    assert len(needs(db)) == 1 and held() == before and sorted(p.name for p in tmp_path.iterdir()) == files


# ---- forgotten, restored -----------------------------------------------------------------------------------------------

def test_a_removed_project_takes_what_was_foreseen_in_it(db, anticipate):
    three(db), three(db, first=11, project=PLOT)
    foresee(anticipate, db, T0 + DAY)
    forgetting.forget(db, "project", HOUSE, T0 + DAY + 60)
    left = one(needs(db))
    assert left["project_digest"] == digest(db, PLOT)
    assert {o for (o,) in db.execute("SELECT owner_id FROM growth_refs")} == {left["id"]}


def test_after_a_restore_an_open_forecast_is_unknown_and_a_removed_projects_stays_gone(db, anticipate, tmp_path):
    three(db), three(db, first=11, project=PLOT), request(db, 20, T0, project=None)
    foresee(anticipate, db, T0 + DAY)
    made = checkpoints.create(db, tmp_path / "i.sqlite", tmp_path / "cp", T0 + DAY + 1)
    governance.forget_research(db, kit.task_id(20), T0 + DAY + 30)
    forgetting.forget(db, "project", PLOT, T0 + DAY + 60)
    request(db, 4, T0 + 2 * DAY)                                    # (the copy will not know of it)
    checkpoints.restore(db, made["id"], tmp_path / "copy.sqlite", T0 + 3 * DAY)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        held = one(needs(copy))
        assert (held["project_digest"], held["outcome"]) == (digest(db, HOUSE), "unknown")
    finally:
        copy.close()


# ---- the whole way -----------------------------------------------------------------------------------------------------

class Projects(ck.World):
    """The person asks within a project, and a request exists from when it is made."""

    project = HOUSE

    def __init__(self, tmp_path, monkeypatch, **rest):
        super().__init__(tmp_path, monkeypatch, **rest)
        real = ck.typed.act_task

        def act_task(db, said, **task):
            made = real(db, said, **task)
            with store.write(db):
                db.execute("UPDATE web_tasks SET created_at=? WHERE id=?", (self.clock(), made))
                projects.tag(db, "task", made, projects.name(self.project))
            return made
        monkeypatch.setattr(ck.typed, "act_task", act_task)

    def say(self, src, dst, said="Rename {} to {}"):
        return self.ask(*ck.typed.renaming(src, dst, said))


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = Projects(tmp_path, monkeypatch, enabled=True)
    yield w
    w.db.close()


def test_the_fourth_request_of_a_project_is_foreseen_prepared_for_and_served(world):
    world.three()
    order = []
    world.db.set_trace_callback(lambda sql: order.append(sql.split("(")[0].split()[2]) if sql.lstrip().startswith(
        "INSERT INTO growth_") else None)
    world.rested()
    world.db.set_trace_callback(None)
    assert order[0] == "growth_forecasts"                            # before the opportunity, and before any step
    assert order.index("growth_forecasts") < order.index("growth_opportunities") < order.index("growth_steps")
    skill = ck.in_use_once(world)
    need = one(needs(world.db))
    assert need["state"] == "open" and need["committed_at"] <= world.opportunity["created_at"] <= skill["state_at"]
    assert (world.opportunity["source"], world.opportunity["project_digest"]) == ("forecast", need["project_digest"])
    fourth = world.rename(3)
    assert (fourth.outcome, fourth.fired, fourth.episode["skill_id"]) == ("verified", True, skill["id"])
    ck.advance(world)
    held = forecasts.get(world.db, need["id"])
    assert (held["outcome"], held["ready"], held["resolved_ref"]) == ("hit", 1, "episode:" + fourth.episode["id"])


def test_the_first_projects_skill_is_general_and_serves_another_with_nothing_of_the_first_in_it(world):
    world.three()
    world.rested()
    skill = ck.in_use_once(world)
    assert not [name for pair in ck.RENAMES[:3] for name in pair if name in str(skill["body"])]
    world.project = PLOT
    there = world.rename(3)
    assert (there.outcome, there.fired) == ("verified", True)
    ck.advance(world)
    need = one(needs(world.db))
    assert need["state"] == "open" and need["project_digest"] == digest(world.db, HOUSE)        # not answered from there
    assert [o["project_digest"] for o in growth.opportunities(world.db)] == [need["project_digest"]]
    assert [f["project_digest"] for f in abstained(world.db)] == [digest(world.db, PLOT)]


def test_a_skill_is_drawn_from_the_requests_of_one_project_only(world):
    world.rename(0)
    world.rename(1)
    world.project = PLOT
    world.say("one.txt", "two.txt")
    world.say("three.txt", "four.txt")
    ck.advance(world)
    assert world.skills() == [] and growth.opportunities(world.db) == []       # four in all, two in each
    world.project = HOUSE
    world.rename(2)
    ck.advance(world)
    (skill,) = world.skills()
    drawn = {*skill["body"]["sources"], *skill["body"]["held"]}
    assert len(drawn) == 3 and skill["state"] == "active"
    assert {growth.project_of(world.db, [("episode", e)]) for e in drawn} == {projects.name(HOUSE)}


def test_what_an_earlier_skill_was_drawn_from_in_one_project_teaches_no_other_project(world):
    world.three()
    world.rested()
    first = ck.in_use_once(world)
    world.project = PLOT
    for n in range(3):                                               # another kind of file: the skill stays quiet
        assert world.say(f"a{n}.md", f"b{n}.md").fired is False
    ck.advance(world)
    for skill in world.skills():
        drawn = [("episode", e) for e in (*skill["body"]["sources"], *skill["body"]["held"])]
        assert growth.project_of(world.db, drawn) == projects.name(HOUSE if skill["id"] == first["id"] else PLOT)


def test_what_a_step_is_worth_is_counted_in_its_own_project(world):
    world.three()
    world.project = PLOT
    world.say("one.txt", "two.txt")
    ck.advance(world)
    counted = {f["inputs"]["demand"]["requests"] for f in world.forecasts()}
    assert counted == {3}


def test_a_skill_taken_back_after_it_served_was_ready_all_the_same(world):
    from neuroscifi.nervous import skills

    world.three()
    world.rested()
    skill, need = ck.in_use_once(world), one(needs(world.db))
    assert world.rename(3).fired
    skills.rollback(world.db, skill["id"], world.clock())
    ck.advance(world, left=0.0)
    assert forecasts.get(world.db, need["id"])["ready"] == 1


def test_the_same_request_in_other_words_is_noted_as_a_near_match_and_not_served(world):
    world.three()
    world.rested()
    skill = ck.in_use_once(world)
    need = one(needs(world.db))
    near = world.say("plan.txt", "goal.txt", OTHER)
    assert (near.outcome, near.fired) == ("verified", False) and [q[0] for q in near.quiet] == ["near_match"]
    ck.advance(world, left=0.0)
    held = forecasts.get(world.db, need["id"])
    assert (held["outcome"], held["ready"]) == ("hit", 0)
    assert growth.refs(world.db, "forecast", need["id"], "against") == [("against", "episode", near.episode["id"])]
    ck.advance(world)
    assert [s["id"] for s in world.skills("active")] == [skill["id"]]
    assert world.say("mine.txt", "yours.txt", OTHER).fired is False


def test_a_near_match_in_a_project_with_no_such_need_is_noted_there(world):
    world.three()
    world.rested()
    world.project = PLOT
    near = world.say("plan.txt", "goal.txt", OTHER)
    ck.advance(world, left=0.0)
    noted = one([o for o in growth.opportunities(world.db) if o["project_digest"] == digest(world.db, PLOT)
                 and o["source"] == "near_match"])
    assert growth.refs(world.db, "opportunity", noted["id"], "evidence") == [("evidence", "episode", near.episode["id"])]
    ck.advance(world)
    assert growth.get(world.db, noted["id"])["decision_reason"] == "covered" and len(world.skills("active")) == 1


def test_a_finished_action_task_answers_the_forecast_at_once_and_only_with_rest_on(world, monkeypatch):
    from neuroscifi.nervous import runner

    world.three()
    world.rested()
    need = one(needs(world.db))
    fourth = world.rename(3)
    monkeypatch.setattr(runner, "run", lambda *a, **k: {"id": fourth.task})
    services = type("S", (), {"clock": staticmethod(world.clock)})()
    world.rest(enabled=False)
    assert orchestrator.run(world.db, fourth.task, services) == {"id": fourth.task}
    assert forecasts.get(world.db, need["id"])["state"] == "open"
    world.rest(enabled=True)
    orchestrator.run(world.db, fourth.task, services)
    assert (forecasts.get(world.db, need["id"])["outcome"], forecasts.get(world.db, need["id"])["ready"]) == ("hit", 1)


def test_with_rest_off_nothing_is_foreseen(tmp_path, monkeypatch):
    w = Projects(tmp_path, monkeypatch)
    w.three()
    w.rested()
    assert all(w.count(t) == 0 for t in ("growth_forecasts", "growth_opportunities", "growth_refs", "growth_steps"))
    w.db.close()


def test_the_forecast_waits_for_no_lease_and_begins_nothing_while_the_person_is_there(world):
    world.three()
    steps.advance(world.db, holder=ck.WORKER, left=lambda: 0.0, cap=400, mode="use", tz=ck.timezone.utc,
                  clock=lambda: process.Clock(world.clock(), world.machine.mono, world.machine.boot))
    assert len(needs(world.db)) == 1 and world.skills() == [] and world.charged() == 0
    assert [s["state"] for s in queue.steps(world.db)] == ["queued"]


def test_the_settings_word_for_a_scripted_profile_reaches_the_forecast(tmp_path, monkeypatch):
    w = Projects(tmp_path, monkeypatch, enabled=True, scripted=True)
    w.three()
    w.rested()
    assert one(needs(w.db))["demand"] == "solicited"
    w.db.close()
