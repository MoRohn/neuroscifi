"""What the skill tests share (lane N9): a files workspace granted to an individual, and rename tasks carried by the
real loop through the cli level (a scripted gateway stands in for the model; no model server is called). Each task
starts from a fixed layout of the workspace (`LAYOUT` plus the file to rename), so its episodes share one environment
class."""
import json
import shutil

from nervous_loopkit import Clock, Scripted, act, act_task, call, grant, handle, individual, run
from neuroscifi.nervous import config, record, skills, trials
from neuroscifi.webcortex import state

LAYOUT = {"index.txt": "the index\n"}            # the place's own file, there before every task
VARIANT = {"contents.txt": "the index\n"}        # the same place after an interface change: the index renamed


def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    return db, path, ws


def lay_out(ws, layout, src):
    for child in ws.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for name, text in layout.items():
        (ws / name).parent.mkdir(parents=True, exist_ok=True)
        (ws / name).write_text(text)
    (ws / src).parent.mkdir(parents=True, exist_ok=True)              # a file to rename inside a folder (N18)
    (ws / src).write_text(f"{src}\n")


def plan(src, dst):
    return {"intentions": [{"verb": "organize", "object": src, "expect": [],
                            "parameters": {"path": src, "to": dst}}],
            "goal": [{"p": "file_exists", "path": dst}, {"p": "file_absent", "path": src}]}


def rename(db, path, ws, src, dst, *, clock, layout=LAYOUT, check="index.txt", turns=None, policy=None):
    """One rename task carried by the loop. The scripted model moves the file, expecting `check` still there (the
    place's own file), then finishes. Returns (task id, the task's action result, the gateway)."""
    lay_out(ws, layout, src)
    clock.advance(60)
    task_id = act_task(db, f"Rename {src} to {dst}")
    expect = [{"p": "file_exists", "path": check}] if check else None
    if turns is None:
        turns = [lambda m: [act(0, "move", handle(m, src), None, expect)], [call("finish", summary="done")]]
    gateway = Scripted(plan(src, dst), turns)
    run(db, path, task_id, gateway, clock=clock, policy=policy)
    return task_id, state.task(db, task_id)["result"]["action"], gateway


NAMES = (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt"),
         ("old.txt", "new.txt"), ("memo.txt", "letter.txt"), ("plan.txt", "goal.txt"))


def episodes_then_induce(db, path, ws, clock, *, count=3, layout=LAYOUT, check="index.txt", names=NAMES):
    """`count` verified rename episodes, then one induction of their class. Returns (induction, [action results])."""
    actions = [rename(db, path, ws, src, dst, clock=clock, layout=layout, check=check)[1]
               for src, dst in names[:count]]
    ep = record.episode(db, actions[-1]["episode"])
    return skills.induce(db, ep["intent_class"], ep["env_class"], clock(), config.NervousConfig()), actions


def model_steps(gateway):
    """The step rounds the model was asked for (its plan call is not one)."""
    return [r for r in gateway.requests if r["purpose"] == "nervous_step"]


def tried_and_settled(db, path, skill_id, clock):
    return trials.evaluate(db, skill_id, clock(), cfg=config.NervousConfig(), db_path=path)


def body_text(db, skill_id):
    return json.dumps(record.skill(db, skill_id)["body"], sort_keys=True)


__all__ = ["Clock", "LAYOUT", "NAMES", "VARIANT", "body_text", "episodes_then_induce", "lay_out", "model_steps",
           "plan", "rename", "tried_and_settled", "world"]
