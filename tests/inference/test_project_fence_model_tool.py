"""The project fence for the model's own tools (`nsf llm ask --allow-research`): the model can read what a project
keeps, so the research it queues never repeats a project's words nor names one. Through the real command, with a
scripted model."""
import json

import pytest

from neuroscifi.cli import main
from neuroscifi.inference import tools
from neuroscifi.instance import store
from neuroscifi.webcortex import claims, orchestrator, projects, services as svc_mod, state
from neuroscifi.webcortex.types import Query, QueryPlan

T0 = 1_795_200_000.0
WORDS = "The Ostra basin covers 9,400 square kilometres of lowland."
PROJECT = "quillon harbour"


@pytest.fixture
def path(tmp_path, fake, key_file, capsys):
    path = tmp_path / "i.sqlite"
    store.create(path, T0).close()
    assert main(["llm", "config", "--db", str(path), "--url", fake.url, "--key-file", str(key_file), "--tools"]) == 0
    capsys.readouterr()
    db = store.open_existing(path)
    state.set_config(db, {"enabled": True}, T0)
    db.close()
    return path


def keep(path, project):
    db = store.open_existing(path)
    try:
        with store.write(db):
            kid = db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,"
                             "freshness_class,first_verified_at,last_verified_at,created_at,updated_at) "
                             "VALUES(?,1,?,'accepted',0.9,0.1,'stable',?,?,?,?)",
                             (claims.claim_key(WORDS), WORDS, T0, T0, T0, T0)).lastrowid
            projects.tag(db, "knowledge", kid, project)
    finally:
        db.close()


def ask(path, fake, capsys, objective):
    """The model looks the subject up, then asks for research of `objective`: (its two decisions, the tasks queued)."""
    fake.replies += [{"tool_calls": [{"name": "knowledge_query", "arguments": '{"topic": "Ostra basin"}'}]},
                     {"tool_calls": [{"name": "web_research", "arguments": json.dumps({"objective": objective})}]},
                     {"content": "Done."}]
    assert main(["llm", "ask", "--db", str(path), "--allow-research", "What do I know about lowlands?"]) == 0
    decisions = json.loads(capsys.readouterr().out)["tool_decisions"]
    db = store.open_existing(path)
    try:
        return decisions, [o for (o,) in db.execute("SELECT objective FROM web_tasks")]
    finally:
        db.close()


@pytest.mark.parametrize("objective", [WORDS, "How large is the Ostra basin lowland?"])
def test_the_model_cannot_queue_what_it_read_in_a_project(path, fake, capsys, objective):
    keep(path, PROJECT)
    (read, asked), queued = ask(path, fake, capsys, objective)
    assert read["status"] == "executed" and WORDS in json.dumps(fake.requests[1]["messages"])
    assert queued == [] and asked["status"] == "error" and projects.ITEM in asked["error"]


def test_the_model_may_queue_the_same_words_without_a_project(path, fake, capsys):
    keep(path, None)
    (_, asked), queued = ask(path, fake, capsys, WORDS)
    assert asked["status"] == "executed" and queued == [WORDS]


def test_the_model_cannot_name_a_project(path, fake, capsys):
    keep(path, PROJECT)
    (_, asked), queued = ask(path, fake, capsys, "When was the Quillon Harbour bridge opened?")
    assert queued == [] and asked["status"] == "error"
    assert "private data" in asked["error"] and PROJECT not in asked["error"].casefold()


@pytest.mark.parametrize("by_model", [True, False])
def test_a_planned_query_naming_a_project_is_dropped_from_the_models_task_only(path, by_model):
    db = store.open_existing(path)
    services = None
    try:
        subject = "What is the latest version of the Zephyr compiler?"
        if by_model:
            task = tools._web_research({"objective": subject}, tools.Context(db, T0))["id"]
        else:
            task = orchestrator.submit(db, subject, T0)["id"]
        with store.write(db):
            projects.remember(db, "console", T0, project=PROJECT)
        services = svc_mod.build(db, path, providers=[], clock=lambda: T0)
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        plan = run.screened(QueryPlan(queries=(Query("Quillon Harbour compiler"), Query("Zephyr compiler"))))
        assert [q.text for q in plan.queries] == ([] if by_model else ["Quillon Harbour compiler"]) + ["Zephyr compiler"]
    finally:
        if services is not None:
            services.close()
        db.close()
