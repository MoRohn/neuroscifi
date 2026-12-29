"""Whether a single skill learned in one project carries a name of that project into another (the second security review of
the continual learning work, its last section): it does not. `skills._Slots.text` may keep what all lessons share, but what
a step writes, names or makes is a parameter of the request (or a reference to one), and a typed goal says only what its
request says. The lessons run through the real loop with a scripted model, the skills through the real Sleep steps."""
import json

import pytest

from nervous_typedkit import Person, absent, exists, move, plan_rename, read, write
from neuroscifi.instance import store
from neuroscifi.nervous import record, skills
from neuroscifi.webcortex import projects

NAME = "Falcon"


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def named(name):
    return lambda n: (f"Rename {n}-list.txt to {name}.txt", [f"{n}-list.txt"],
                      [absent(f"{n}-list.txt"), exists(f"{name}.txt")], [move(f"{n}-list.txt", f"{name}.txt")])


def moved(name):
    return lambda n: (f"Rename {n}-list.txt to {name}/{n}-list.txt", [f"{n}-list.txt"],
                      [absent(f"{n}-list.txt"), exists(f"{name}/{n}-list.txt")],
                      [move(f"{n}-list.txt", f"{name}/{n}-list.txt")])


def valued(name):
    """The fixed name is what is written: a value set in a file."""
    return lambda n: (f"Set owner in the [plan] section of {n}.ini to {name}", {f"{n}.ini": "[plan]\nowner = nobody\n"},
                      [{"p": "ini_value", "path": f"{n}.ini", "section": "plan", "key": "owner", "value": name}],
                      [read(f"{n}.ini"), write(f"{n}.ini", f"[plan]\nowner = {name}\n")])


def counted(name):
    return lambda n: (f"Count the lines that contain {name} in {n}.txt and write the number into {n}-count.txt",
                      {f"{n}.txt": f"{name}\nfig\n"},
                      [{"p": "counted", "path": f"{n}-count.txt", "source": f"{n}.txt", "word": name}],
                      [read(f"{n}.txt"), write(f"{n}-count.txt", "1\n")])


def ask(me, task, project, *, alone=False):
    """One typed request (`alone`: the model makes no call, so that only a skill can do it), its task in `project`."""
    said, files, goal, calls = task
    out = me.ask(said, files, goal, [] if alone else calls)
    with store.write(me.db):
        projects.tag(me.db, "task", out.task, project)
    return out


def traces(me, out):
    """Everything the task left: the folder's names and texts, its steps, its plan and what was said of it."""
    files = {str(p.relative_to(me.ws)): p.read_text() if p.is_file() else "" for p in me.ws.rglob("*")}
    return json.dumps([files, out.steps, out.plan, out.events], default=str).casefold()


@pytest.mark.parametrize("task", [named, moved, valued, counted])
def test_a_skill_does_not_carry_a_fixed_name_of_its_lessons_into_another_project(me, task):
    for n in ("a", "b", "c"):
        assert ask(me, task(NAME)(n), "atlas").outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    assert NAME.casefold() not in json.dumps(row["body"]).casefold()
    out = ask(me, task("Berg")("z"), "borealis", alone=True)
    assert (out.outcome, out.fired) == ("verified", True)                  # the skill did it, with this request's name
    assert NAME.casefold() not in traces(me, out) and "berg" in traces(me, out)


def test_nor_does_one_learned_through_the_plan_interface(me):
    for n in ("a", "b", "c"):
        said, files, plan, turns = plan_rename(f"{n}-list.txt", f"{NAME}-{n}.txt")
        assert me.ask_plan(said, files, plan, turns).outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    assert NAME.casefold() not in json.dumps(row["body"]).casefold()
    said, files, plan, _turns = plan_rename("z-list.txt", "Berg-z.txt")
    out = me.ask_plan(said, files, plan)
    assert (out.outcome, out.fired) == ("verified", True) and NAME.casefold() not in traces(me, out)


@pytest.mark.parametrize("said, extra", [
    ("Rename {0}-list.txt to {0}-done.txt", [("make_folder", {"path": NAME})]),              # a fixed step nobody asked for
    ("Rename {0}-list.txt to {0}-done.txt", [read(f"{NAME}.txt")]),
    ("Move {0}-list.txt into Falcon as {0}-done.txt", [])])                                   # a fixed word of the request
def test_lessons_with_a_fixed_name_no_parameter_holds_teach_nothing_another_project_can_run(me, said, extra):
    for n in ("a", "b", "c"):
        to = f"{n}-done.txt" if extra else f"{NAME}/{n}-done.txt"
        ask(me, (said.format(n), {f"{n}-list.txt": "x\n", f"{NAME}.txt": "x\n"}, [absent(f"{n}-list.txt"), exists(to)],
                 [*extra, move(f"{n}-list.txt", to)]), "atlas")
    me.sleep()
    for row in record.skills(me.db):
        assert NAME.casefold() not in json.dumps(row["body"]).casefold()
    asked = said.format("z").replace(NAME, "Berg")
    to = "z-done.txt" if extra else "Berg/z-done.txt"
    out = ask(me, (asked, ["z-list.txt"], [absent("z-list.txt"), exists(to)], []), "borealis")
    assert not out.fired and NAME.casefold() not in traces(me, out)


def test_text_and_what_a_place_showed_are_never_kept_as_a_literal():
    """The rule itself: a field that is written or sent (skills.CONTENT, a derived value's words) is a parameter or stops the
    induction, also when every lesson has the same."""
    lessons = [{"params": {(0, "path"): f"{n}.txt"}} for n in "ab"]
    slots = skills._Slots(lessons)
    for value in ({"source": "text", "ref": NAME}, {"source": "entity", "ref": NAME}, {"source": "derived", "ref": f"counted:{NAME}"}):
        with pytest.raises(skills.NoSkill):
            skills._value_template([value, value], slots)
    for field in skills.CONTENT:
        with pytest.raises(skills.NoSkill):
            slots.text([NAME, NAME], field)
