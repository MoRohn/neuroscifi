"""After the owner retires a skill (spec v1 N-f, N9): the episodes its reflex carried no longer serve as worked
examples, as narratives or as routing figures. Two individuals live the same counting tasks with the scripted model
(tests/nervous/nervous_loopkit.Scripted, no model server). One never adopts a skill; the other adopts the skill its
first three tasks induce, lets it carry a fourth task by reflex, then retires it. The next task's planning calls and
step calls, the worked examples and narratives the model was sent on them, and the steps performed are the same in
both (repaired: skills.retired_carried, read by experience.examples and reflection.narratives). The routing figures
are not: the reflex's steps stay in nervous_routes (the step that moves a route is in nervous/loop.py, outside this
lane; the patch is described in the lane's report), and the test states that difference as measured."""
import json

import pytest

from neuroscifi.nervous import experience, record, skills

from neuroscifi.webcortex import state

from nervous_loopkit import Clock, Scripted, act, act_task, call, handle, run
from nervous_skillkit import LAYOUT, VARIANT, lay_out, model_steps, tried_and_settled, world

CROWDED = {**LAYOUT, "a.txt": "a\n", "b.txt": "b\n", "c.txt": "c\n"}   # five files: the files bucket 5+, not 2-4
from test_n22_skills_cycle import TASKS, active, checker, count, count_plan, induced, place, source_text  # noqa: F401, F811


def _examples(gateway) -> list:
    """The worked examples and narratives each step call carried (a narrative without its episode id)."""
    found = []
    for request in gateway.requests:
        for message in request["messages"]:
            text = message.get("content") if isinstance(message.get("content"), str) else ""
            if '"examples"' in text:
                body = json.loads(text)
                body = body.get("data", body) if isinstance(body, dict) else body
                told = [{k: v for k, v in n.items() if k != "episode"} for n in body.get("narratives") or ()]
                found.append((body.get("examples"), told))          # an episode's id is each individual's own
    return found


def _steps(db, action) -> list:
    return [(s["op"], s["level"], s["decision"], s["verdict"]) for s in record.steps(db, action["episode"])]


def _routes(db) -> list:
    """The routing figures: operations counted per route (the decayed sums depend on the instants)."""
    return db.execute("SELECT env_class, environment, verb, level, device, n FROM nervous_routes ORDER BY 1, 2, 3, 4, 5"
                      ).fetchall()


@pytest.fixture
def twins(tmp_path):
    (tmp_path / "never").mkdir()
    (tmp_path / "retired").mkdir()
    out = []
    for name in ("never", "retired"):
        db, path, ws = world(tmp_path / name)
        out.append((db, path, ws, Clock()))
    yield out
    for db, *_ in out:
        db.close()


def test_reflex_after_retirement_the_next_task_is_carried_as_if_no_skill_had_been_adopted(twins):
    (db_a, path_a, ws_a, clock_a), (db_b, path_b, ws_b, clock_b) = twins
    for t in TASKS[:3]:
        count(db_a, path_a, ws_a, *t, clock=clock_a)
        _t, last, _g = count(db_b, path_b, ws_b, *t, clock=clock_b)
    ep = record.episode(db_b, last["episode"])
    made = skills.induce(db_b, ep["intent_class"], ep["env_class"], clock_b())
    assert made["word"] == "induced", made
    assert tried_and_settled(db_b, path_b, made["skill"], clock_b)["state"] == "eligible"
    skills.promote(db_b, made["skill"], clock_b())
    src, out, word = TASKS[3]
    _t, carried, gateway = count(db_b, path_b, ws_b, src, out, word, clock=clock_b, turns=[])
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"] and carried["reflex"] is True
    assert checker(ws_b, src, out, word)
    reflexed = record.episode(db_b, carried["episode"])
    # control: while the skill is active, the episode it carried is the first worked example of its class
    def first_example():
        return experience.examples(db_b, None, reflexed["env_class"], environment="files",
                                   verbs=reflexed["verbs"])[0]["steps"][0]["name"]
    assert reflexed["skill_id"] == made["skill"] and first_example() == src
    assert skills.retired_carried(db_b, reflexed) is False
    clock_a.advance(clock_b() - clock_a())                       # the same instant for the next task in both
    skills.retire(db_b, made["skill"], clock_b())
    assert record.skill(db_b, made["skill"])["state"] == "retired"
    assert skills.retired_carried(db_b, reflexed) is True and first_example() != src

    src, out, word = TASKS[4]
    _ta, never, gw_a = count(db_a, path_a, ws_a, src, out, word, clock=clock_a)
    _tb, after, gw_b = count(db_b, path_b, ws_b, src, out, word, clock=clock_b)
    assert never["outcome"] == after["outcome"] == "verified" and after["reflex"] is False
    assert [r["purpose"] for r in gw_b.requests] == [r["purpose"] for r in gw_a.requests]
    assert _examples(gw_b) == _examples(gw_a), (len(_examples(gw_a)), len(_examples(gw_b)))
    assert _steps(db_b, after) == _steps(db_a, never)
    # NOT repaired (measured): each route still counts the reflex's steps, one per verb it performed
    extra = {}
    for s in record.steps(db_b, carried["episode"]):
        verb = json.loads(s["intention"])["verb"] if isinstance(s["intention"], str) else s["intention"]["verb"]
        extra[verb] = extra.get(verb, 0) + 1
    assert extra == {"discover": 1, "create": 1}
    assert _routes(db_b) == [(*row[:5], row[5] + extra[row[2]]) for row in _routes(db_a)]


# ---- where an adopted skill stops being reused (spec v1 N-f b) ------------------------------------------------------
#
# The structural guard (skills.matching) keys on: the place (environment) and its percept's environment class (the
# kinds and roles of what the first look shows, not the file names); the plan's verbs in order and, with the roles
# of the skill's steps, the intent class; every parameter bound from the plan with its type; every precondition
# passing on the first look; and every relation the plan's goal asks for stated by the skill's post (lane N22).


def _task(db, path, ws, clock, objective, plan, turns, *, layout):
    lay_out(ws, layout, plan["intentions"][0]["parameters"]["path"])
    src = plan["intentions"][0]["parameters"]["path"]
    word = plan["intentions"][1]["parameters"].get("word", "fig")
    (ws / src).write_text(source_text(word))
    clock.advance(60)
    task_id = act_task(db, objective)
    gateway = Scripted(plan, turns)
    run(db, path, task_id, gateway, clock=clock)
    action = state.task(db, task_id)["result"]["action"]
    return action, gateway, record.episode(db, action["episode"])


def _turns(src, word):
    return [lambda m: [act(0, "read", handle(m, src))],
            lambda m: [act(1, "write", handle(m, src), {"derived": f"counted:{word}"})],
            [call("finish", summary="done")]]


def test_reflex_boundary_a_changed_layout_is_another_environment_class_and_the_model_carries_it(active):  # noqa: F811
    """Three more files in the place: the class's file bucket moves from 2-4 to 5+, so the skill does not apply."""
    (db, path, ws, clock), skill_id = active
    src, out, word = TASKS[3]
    action, gateway, ep = _task(db, path, ws, clock, f"Count the lines that contain {word} in {src} and write the "
                                f"number into {out}", count_plan(src, out, word), _turns(src, word), layout=CROWDED)
    assert ep["env_class"] != record.skill(db, skill_id)["env_class"]
    assert (ep["reflex"], action["reflex"], action["skill"]) == (0, False, None) and len(model_steps(gateway)) == 3
    assert action["outcome"] == "verified" and checker(ws, src, out, word)


def test_reflex_boundary_a_renamed_file_of_the_place_is_the_same_class_and_the_skill_still_counts_right(
        active):  # noqa: F811
    """The guard does not key on names: the place's own file renamed (VARIANT) leaves the class as it was, the skill
    carries the task (it never touches that file), and the count is right by this test's own count."""
    (db, path, ws, clock), skill_id = active
    src, out, word = TASKS[3]
    action, gateway, ep = _task(db, path, ws, clock, f"Count the lines that contain {word} in {src} and write the "
                                f"number into {out}", count_plan(src, out, word), [], layout=VARIANT)
    assert ep["env_class"] == record.skill(db, skill_id)["env_class"]
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"] and action["skill"] == skill_id
    assert action["outcome"] == "verified" and checker(ws, src, out, word)


def test_reflex_boundary_an_unseen_input_value_is_bound_from_the_plan_and_counted_right(active):  # noqa: F811
    """A word and file names no source episode held, and a source whose count (5) no source episode had: the skill
    binds them from the plan, code counts, and this test's own count agrees."""
    (db, path, ws, clock), skill_id = active
    src, out, word = "berries.txt", "tally.txt", "plum"
    lay_out(ws, LAYOUT, src)
    (ws / src).write_text("".join(f"{word} {i}\n" for i in range(5)) + "nothing here\n")
    clock.advance(60)
    task_id = act_task(db, f"Count the lines that contain {word} in {src} and write the number into {out}")
    gateway = Scripted(count_plan(src, out, word), [])
    run(db, path, task_id, gateway, clock=clock)
    action = state.task(db, task_id)["result"]["action"]
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"] and action["skill"] == skill_id
    assert action["outcome"] == "verified" and (ws / out).read_text() == "5\n" and checker(ws, src, out, word)


def test_reflex_boundary_a_superficially_similar_task_whose_goal_asks_no_count_is_not_carried(active):  # noqa: F811
    """Worded like the counting tasks, the same verbs and roles (read the source, write the result) and every
    parameter bound, but the goal asks only that the file exist: the skill's post (a count) is not asked for, so the
    skill must not fire and write a count the owner did not ask for. Repaired in skills.matching (before: the reflex
    ran, as the goal asked no relation for the post to be checked against). The control is
    test_reflex_boundary_an_unseen_input_value_is_bound_from_the_plan_and_counted_right: a goal that asks the count
    is still carried."""
    (db, path, ws, clock), _skill_id = active
    src, out, word = TASKS[3]
    plan = count_plan(src, out, word)
    plan["goal"] = [{"p": "file_exists", "path": out}]
    turns = [lambda m: [act(0, "read", handle(m, src))],
             lambda m: [act(1, "write", None, {"text": "fig one\n"})], [call("finish", summary="done")]]
    action, gateway, ep = _task(db, path, ws, clock, f"Copy the first line that contains {word} in {src} into {out}",
                                plan, turns, layout=LAYOUT)
    assert (ep["reflex"], action["reflex"], action["skill"]) == (0, False, None)
    assert len(model_steps(gateway)) == 3 and (ws / out).read_text() == "fig one\n"
