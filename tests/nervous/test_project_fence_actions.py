"""The project fence, actions: the one continuation of an action cut off midway belongs to the project the action was
asked in (webcortex/projects.py), whether its question is confirmed or the task is queued again."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, projects, state
from test_v1_n2_reconcile import LATER, confirm, cut_off_task, world  # noqa: F401 - world is a fixture


@pytest.mark.parametrize("project", ["quillon harbour", None])
@pytest.mark.parametrize("how", ["confirmed", "queued again"])
def test_the_continuation_of_a_projects_action_is_the_projects(world, project, how):  # noqa: F811
    db, path, _, _ = world
    task, question, _ = cut_off_task(db, path, lands=False)
    with store.write(db):
        projects.tag(db, "task", task, project)
    if how == "confirmed":
        confirm(db, question, LATER + 1)
    else:
        orchestrator.requeue(db, task, LATER + 1, decides_action=True)
    child, = db.execute("SELECT id FROM web_tasks WHERE parent_id=?", (task,)).fetchone()
    assert state.task(db, child)["project"] == project
