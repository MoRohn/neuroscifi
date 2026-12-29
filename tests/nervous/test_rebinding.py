"""A composite used elsewhere brings nothing of where its parts were learned (CONTINUAL R4.07, R5.36): no path, file name,
folder, word or project name of the lessons reaches the task, what the model is sent, or a record."""
import json

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import compose, loop, record, skills, typed
from neuroscifi.webcortex import projects

import composekit as kit
from composekit import KEEP, column_of, rows_as_json, trip
from nervous_loopkit import events
from nervous_typedkit import absent, exists

SECRET = "Harbour survey"


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    yield asked
    asked.db.close()


def lessons_of(me, whole):
    """The tasks of the composite's lessons, put in a project, and every name and value they hold."""
    tasks = {record.episode(me.db, e)["task_id"] for e in whole["body"]["sources"]}
    names = {SECRET, "taught"}
    for task_id in tasks:
        with store.write(me.db):
            projects.tag(me.db, "task", task_id, projects.name(SECRET))
        held = json.loads(me.db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (task_id,)).fetchone()[0])["plan_body"]
        names |= {v for it in held["intentions"] for v in it["parameters"].values() if isinstance(v, str)}
    # (the example every goal prompt shows is a rename, too: its two names are no lesson's)
    return tasks, {n for n in names if n not in json.dumps(typed.GOAL_SAMPLES)}


def written_for(me, task_id):
    """Every row the task left, as text."""
    db, out = me.db, [json.dumps(events(me.db, task_id))]
    episodes = [r[0] for r in db.execute("SELECT id FROM nervous_episodes WHERE task_id=?", (task_id,))]
    for table, column, ids in [("web_tasks", "id", [task_id]), ("nervous_episodes", "id", episodes),
                               ("nervous_steps", "episode_id", episodes)]:
        for i in ids:
            out += [json.dumps(r, default=str) for r in db.execute(f"SELECT * FROM {table} WHERE {column}=?", (i,))]
    return "\n".join(out)


@pytest.mark.parametrize("pair, ask", [
    ("make a folder and rename a file", trip("Create a folder named orchard and rename pear.txt to plum.txt", "orchard",
                                             "pear.txt", "plum.txt")),
    ("the rows as json and a column of one table",
     ("Write the rows of trees.csv as JSON into trees.json and extract the height column of trees.csv into tall.txt",
      {"trees.csv": "kind,height\nelm,30\n", **KEEP},
      [rows_as_json("trees.csv", "trees.json"), column_of("trees.csv", "tall.txt", "height")], []))])
def test_nothing_of_the_lessons_reaches_another_project(me, pair, ask):
    whole = me.in_use(me.body(pair))
    _tasks, names = lessons_of(me, whole)
    assert len(names) > 7
    out = me.ask(*ask[:3], [])
    assert out.fired and out.outcome == "verified", out.events
    sent, kept = out.gateway.text(), written_for(me, out.task)
    assert {n for n in names if n in sent or n in kept} == set()
    assert ask[0] in sent and ask[2][-1]["path"] in kept                # (the scan reads what it should)


def test_nothing_of_the_lessons_reaches_the_model_after_a_failure(me, monkeypatch):
    whole = me.in_use()
    _tasks, names = lessons_of(me, whole)
    real = loop.Loop.execute

    def execute(self, pending):
        if self.reflex and pending.op.kind == "move_path":
            pending.effect = loop.Effect("performed", None, 0)
            return None
        return real(self, pending)
    monkeypatch.setattr(loop.Loop, "execute", execute)
    ask = trip("Create a folder named orchard and rename pear.txt to plum.txt", "orchard", "pear.txt", "plum.txt")
    out = me.ask(*ask[:3], ask[3][1:])
    assert out.outcome == "verified" and "done_before" in out.gateway.text()
    assert {n for n in names if n in out.gateway.text() or n in written_for(me, out.task)} == set()


def test_what_a_component_would_bring_along_is_found():
    body = {"pre": [{"p": "exists", "target": {"role": "file", "name": "{p1}"}}], "post": [{"p": "file_exists", "path": "{p2}"}],
            "steps": [{"target": {"role": "file", "name": "{p1}"}, "expect": []}]}
    plan = {"intentions": [{"parameters": {"path": "a.txt", "to": "b.txt"}}]}
    bound = {"p1": "a.txt", "p2": "b.txt"}
    assert compose._fixed(body, plan, bound) == set()
    plan["intentions"][0]["parameters"]["note"] = "harbour"
    body["post"].append({"p": "file_absent", "path": "harbour/{p1}"})
    body["steps"][0]["expect"].append({"p": "file_exists", "path": "survey.md"})
    assert compose._fixed(body, plan, bound) == {"harbour", "survey.md"}


def test_a_component_with_a_name_of_its_own_is_not_used_where_the_request_does_not_say_it(me, monkeypatch):
    whole = me.in_use()
    monkeypatch.setattr(compose, "_fixed", lambda *a: {"harbour"})
    out = me.ask(*trip())
    assert not out.fired and out.quiet == [("near_match", whole["id"], "unbound")]


def test_every_value_of_a_step_is_the_requests_own(me):
    whole = me.in_use()
    out = me.ask(*trip("Create a folder named orchard and rename pear.txt to plum.txt", "orchard", "pear.txt",
                       "plum.txt")[:3], [])
    assert out.fired
    values = {v for s in out.steps for k, v in (s["args"] or {}).items() if k in ("path", "to")}
    assert values == {"orchard", "pear.txt", "plum.txt"}
    assert skills.goal_bindings(whole["body"], out.plan["goal"]) == [
        dict(zip([p["name"] for p in whole["body"]["params"]], ("orchard", "pear.txt", "plum.txt")))]
    assert absent("pear.txt") in out.plan["goal"] and exists("plum.txt") in out.plan["goal"]
