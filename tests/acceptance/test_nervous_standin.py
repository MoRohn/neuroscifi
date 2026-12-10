"""The evaluator's stand-in answer model (lane N12): it plans from the objective, the environment's kind and class and
what the loop shows, never from world truth, a checker or a scripted plan; it is deterministic for its seed; its
plans pass the product's own plan check."""
import ast
import json
from pathlib import Path

import pytest

from neuroscifi.acceptance.nervous import standin, tasks
from neuroscifi.acceptance.nervous.checkers import files as files_checker
from neuroscifi.nervous import intent

SOURCE = Path(standin.__file__)


def test_the_stand_in_imports_nothing_of_the_evaluator():
    """Import scan: the standard library and the product's ChatResult only (no world, checker, task or split)."""
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add("." * node.level + (node.module or ""))
    assert imported - {"__future__", "contextlib", "copy", "csv", "hashlib", "io", "json", "random", "re", "sys"} \
        == {"...inference.gateway"}
    text = SOURCE.read_text(encoding="utf-8")
    for word in ("worlds", "checkers", "splits", "oracle", "reference"):
        assert f"import {word}" not in text and f"from .{word}" not in text


def test_the_runtime_guard_trips_on_world_truth_and_checkers():
    from neuroscifi.acceptance.nervous.worlds.files import FileTreeWorld
    assert files_checker is not None                         # the checker module is loaded, so it is guarded
    real = FileTreeWorld.state
    with standin.guard():
        with pytest.raises(standin.StandinBoundary):
            FileTreeWorld.state(object())
        for name in ("plan_of", "run_plan"):
            if hasattr(tasks, name):
                with pytest.raises(standin.StandinBoundary):
                    getattr(tasks, name)()
    assert FileTreeWorld.state is real                       # restored after the answer


def _plan_prompt(objective, kind="files"):
    return [{"role": "system", "content": "plan"},
            {"role": "user", "content": json.dumps({"objective": objective,
                                                    "environment": {"kind": kind, "class": "c0"},
                                                    "controls_by_role": {}})}]


def test_every_understood_development_objective_gives_a_plan_the_product_accepts():
    understood = 0
    for family, kind in (("B", "files"), ("C", "service")):
        for task in tasks.generate("development", family):
            for objective in task.objectives:
                name, fields = standin.understand(objective, kind)
                if name is None:
                    continue
                understood += 1
                assert intent.check_plan(standin._plan(name, fields, objective), objective) is None, objective
    assert understood >= 170                                # 178 of 258: the rest are shapes it does not know


def test_the_same_seed_gives_the_same_answers_and_errors_are_counted():
    objective = "Rename notes.txt to ideas.txt"
    a = standin.StandinGateway(7, {"wrong_object": 1.0})
    b = standin.StandinGateway(7, {"wrong_object": 1.0})
    plan_a, _ = a.structured(_plan_prompt(objective), {}, name="plan", purpose="nervous_plan")
    plan_b, _ = b.structured(_plan_prompt(objective), {}, name="plan", purpose="nervous_plan")
    assert plan_a == plan_b and a.stats["injected"]["wrong_object"] == 1
    clean, _ = standin.StandinGateway(7).structured(_plan_prompt(objective), {}, name="plan", purpose="nervous_plan")
    assert clean["intentions"][0]["parameters"] == {"path": "notes.txt", "to": "ideas.txt"}


def test_it_refuses_anything_but_a_seed_and_rates():
    with pytest.raises(TypeError):
        standin.StandinGateway("world")
    with pytest.raises(ValueError):
        standin.StandinGateway(1, {"read_the_oracle": 1.0})
    with pytest.raises(ValueError):
        standin.StandinGateway(1, {"wrong_target": 2.0})


def test_an_unparsed_objective_is_counted_not_guessed():
    g = standin.StandinGateway(1)
    plan, _ = g.structured(_plan_prompt("Make the shell scripts in the scripts folder executable."), {}, name="plan",
                           purpose="nervous_plan")
    assert g.stats["unparsed"] == 1 and plan["goal"] == [] and len(plan["intentions"]) == 1


def test_the_label_says_what_its_figures_measure():
    assert "not the agent's intelligence" in standin.STANDIN_LABEL and "not evidence" in standin.STANDIN_LABEL
    assert "STAND-IN" in (standin.__doc__ or "").upper()
