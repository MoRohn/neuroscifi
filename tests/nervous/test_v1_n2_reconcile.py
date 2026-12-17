"""v1 lane N2, spec-v1 K10 (findings C6, N5): reconcile, then continue.

An action cut off between "performing" and its acknowledgement ends its task with one question that names the
operation and its place. Nothing starts again by itself (AMENDMENTS D3). Confirming the question makes ONE
continuation (a new action task, parent_id the cut-off task) that first reads the place back under a full authority
check at that moment, says what it found (already done / not done / partly done), and does only what is missing. A
second delivery of the confirmation, a cancel and a grant withdrawn before the confirmation are each tested, and a
new request for the same thing is told of the earlier uncertain step and reads it back first.

The worlds are real folders through the real command level; the model is scripted. "No duplicate effect" is counted
on the step rows: across the cut-off task and its continuation, the change happens once."""
import pytest

from nervous_loopkit import Clock, Scripted, act, act_task, call, grant, handle, individual, run
from neuroscifi.instance import executive, store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import authority, grants, policy, record, runner
from neuroscifi.nervous.levels import cli
from neuroscifi.webcortex import orchestrator, state

OBJECTIVE = "Rename notes.txt to ideas.txt"
PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                        "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
        "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
LATER = Clock()() + runner.LEASE_SECONDS + 1


class Crash(BaseException):
    """The worker process dying in the middle of an operation."""


def crashing_cli(*, lands: bool):
    """The command level, dying during its perform: after the move landed on disk (`lands`) or before it ran."""
    class CrashingCli(cli.CliProvider):
        def perform(self, op, env, *, stop):
            if lands:
                super().perform(op, env, stop=stop)
            raise Crash()
    return CrashingCli


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "notes.txt").write_text("hello")
    (ws / "other.txt").write_text("other")
    gid = grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
    try:
        yield db, path, ws, gid
    finally:
        db.close()


def cut_off_task(db, path, *, lands: bool, objective=OBJECTIVE):
    """A task cut off midway (the crash), then claimed again after its lease expired: failed, its one question."""
    task_id = act_task(db, objective)
    with pytest.raises(Crash):
        run(db, path, task_id, Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))]]),
            factories=[crashing_cli(lands=lands)], policy=policy.ORIGINAL)
    out = run(db, path, task_id, Scripted(PLAN), clock=Clock(LATER), resume=True, policy=policy.ORIGINAL)
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "interrupted_action"
    (qid, text), = db.execute("SELECT id, question FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchall()
    return task_id, qid, text


def changes(db, task_id):
    """The change operations a task's episodes performed or began (performing), in order."""
    out = []
    for ep in record.episodes(db, task_id=task_id, limit=100):
        out += [(s["op"], s["result"]) for s in record.steps(db, ep["id"])
                if s["decision"] == "allowed" and s["op"] == "move_path"]
    return out


def confirm(db, qid, at=LATER):
    return executive.resolve(db, qid, "yes, read it back and continue", at, confirm=True)


def child_of(db, task_id):
    return [r[0] for r in db.execute("SELECT id FROM web_tasks WHERE parent_id=? AND mode='act'", (task_id,))]


def test_k10_the_question_names_the_operation_and_its_place(world):
    db, path, ws, _ = world
    _task, _qid, text = cut_off_task(db, path, lands=False)
    assert "moved notes.txt to ideas.txt" in text and "(in ws;" in text and OBJECTIVE in text
    assert "nothing starts again until then" in text


@pytest.mark.parametrize("lands", [True, False])
def test_k10_confirming_reads_the_place_back_first_and_never_repeats_the_effect(world, lands):
    db, path, ws, _ = world
    task_id, qid, _ = cut_off_task(db, path, lands=lands)
    assert changes(db, task_id) == [("move_path", "performing")]                 # the uncertain step, once
    out = confirm(db, qid)
    (child,) = child_of(db, task_id)
    assert out["web"]["continuation"] == child and out["web"]["created"] is True
    model = Scripted({}, [lambda m: [act(0, "move", handle(m, "notes.txt"))], [call("finish", summary="done")]])
    done = run(db, path, child, model, clock=Clock(LATER + 5))
    action = done["result"]["action"]
    assert (ws / "ideas.txt").read_text() == "hello" and not (ws / "notes.txt").exists()
    assert (ws / "other.txt").read_text() == "other"
    assert action["reconciled"]["task"] == task_id and action["reconciled"]["operation"] == \
        "moved notes.txt to ideas.txt"
    assert not [r for r in model.requests if r["purpose"] == "nervous_plan"]          # the earlier plan, no new one
    if lands:
        assert action["reconciled"]["found"] == "already_done"
        assert changes(db, child) == [] and model.requests == []              # nothing done again, no model call
        assert done["status"] == "completed" and action["outcome"] == "verified"
        assert done["result"]["answer"][0]["text"].startswith("Your Neuro agent read the place back first: what "
                                                              "was asked was already done")
    else:
        assert action["reconciled"]["found"] == "not_done"
        assert changes(db, child) == [("move_path", "performed")]                # only what was missing, once
        assert done["status"] == "completed" and action["outcome"] == "verified"
    said = " ".join(done["result"]["limitations"])
    assert f"the earlier request ({task_id}) was cut off while it moved notes.txt to ideas.txt" in said


def test_k10_a_second_delivery_of_the_confirmation_finds_the_same_continuation(world):
    db, path, ws, _ = world
    task_id, qid, _ = cut_off_task(db, path, lands=True)
    first = confirm(db, qid)
    again = confirm(db, qid, LATER + 1)                     # the same answer delivered twice
    assert again["resolution"] == first["resolution"]
    with store.write(db):
        direct = orchestrator.continue_interrupted(db, {"id": qid, "scope": f"web:action:{task_id}"}, True, LATER + 2)
    assert direct["continuation"] == first["web"]["continuation"] and direct["created"] is False
    assert len(child_of(db, task_id)) == 1


def test_k10_queueing_the_cut_off_task_again_is_the_same_one_continuation(world):
    """The task list's "queue again" on the cut-off task (orchestrator.requeue): the same continuation as confirming
    the question, which it answers; asked again, the same one. A failed action that was not cut off stays refused."""
    db, path, ws, _ = world
    task_id, qid, _ = cut_off_task(db, path, lands=False)
    first = orchestrator.requeue(db, task_id, LATER + 1, decides_action=True)
    assert first["requeued"] == "child" and first["resumed_from"] == task_id and first["status"] == "queued"
    assert child_of(db, task_id) == [first["id"]]
    resolved, = db.execute("SELECT resolved_at FROM pending WHERE id=?", (qid,)).fetchone()
    assert resolved == LATER + 1
    assert orchestrator.requeue(db, task_id, LATER + 2, decides_action=True)["id"] == first["id"]
    with pytest.raises(Conflict):                      # the question was answered by the queueing; no second child
        confirm(db, qid, LATER + 3)
    assert child_of(db, task_id) == [first["id"]]
    done = run(db, path, first["id"], Scripted({}, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                                    [call("finish", summary="done")]]), clock=Clock(LATER + 5))
    assert done["status"] == "completed" and changes(db, first["id"]) == [("move_path", "performed")]
    plain = act_task(db, "Rename other.txt to more.txt", status="failed")
    with pytest.raises(Conflict):
        orchestrator.requeue(db, plain, LATER + 6, decides_action=True)


def test_k10_a_cancelled_continuation_does_nothing_and_stays_the_one(world):
    db, path, ws, _ = world
    task_id, qid, _ = cut_off_task(db, path, lands=False)
    (child,) = [confirm(db, qid)["web"]["continuation"]]
    orchestrator.cancel(db, child, LATER + 1)
    model = Scripted({}, [lambda m: [act(0, "move", handle(m, "notes.txt"))]])
    out = run(db, path, child, model, clock=Clock(LATER + 5))
    assert out["status"] == "cancelled" and changes(db, child) == [] and model.requests == []
    assert (ws / "notes.txt").read_text() == "hello" and not (ws / "ideas.txt").exists()
    assert state.task(db, task_id)["status"] == "failed"                  # the cut-off task is as it was
    assert confirm(db, qid, LATER + 6)["resolved_at"] is not None and child_of(db, task_id) == [child]


def test_k10_a_grant_withdrawn_before_the_confirmation_refuses_and_explains_the_partial_effect(world):
    db, path, ws, gid = world
    task_id, qid, _ = cut_off_task(db, path, lands=True)
    grants.revoke(db, gid, LATER, by="owner_cli")
    child = confirm(db, qid)["web"]["continuation"]
    model = Scripted({}, [lambda m: [act(0, "move", handle(m, "ideas.txt"))]])
    out = run(db, path, child, model, clock=Clock(LATER + 5))
    action = out["result"]["action"]
    assert out["status"] == "failed" and action["outcome"] == "refused" and changes(db, child) == []
    assert model.requests == [] and (ws / "ideas.txt").read_text() == "hello"
    assert action["reconciled"] == {"task": task_id, "operation": "moved notes.txt to ideas.txt", "found": "not_read"}
    said = " ".join(out["result"]["limitations"])
    assert "was cut off while it moved notes.txt to ideas.txt" in said
    assert "the place could not be read back, so whether it happened is not known" in said


def test_k10_asking_again_for_the_same_thing_reads_the_earlier_step_back_first(world):
    db, path, ws, _ = world
    task_id, _qid, _ = cut_off_task(db, path, lands=True)
    again = act_task(db, "Rename  notes.txt to ideas.txt")                  # the same request, asked again
    model = Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))]])
    out = run(db, path, again, model, clock=Clock(LATER + 5))
    action = out["result"]["action"]
    assert action["reconciled"]["task"] == task_id and action["reconciled"]["found"] == "already_done"
    assert changes(db, again) == [] and model.requests == []
    assert (ws / "ideas.txt").read_text() == "hello" and not (ws / "notes.txt").exists()


def test_k10_control_other_questions_and_other_requests_are_untouched(world):
    db, path, ws, _ = world
    cut_off_task(db, path, lands=True)
    other = act_task(db, "Rename other.txt to more.txt")                    # another request: no read-back first
    plan = {"intentions": [{"verb": "organize", "object": "other.txt", "expect": [],
                            "parameters": {"path": "other.txt", "to": "more.txt"}}],
            "goal": [{"p": "file_exists", "path": "more.txt"}]}
    out = run(db, path, other, Scripted(plan, [lambda m: [act(0, "move", handle(m, "other.txt"))],
                                               [call("finish", summary="done")]]), clock=Clock(LATER + 5))
    assert "reconciled" not in out["result"]["action"] and out["status"] == "completed"
    # a question about a grant (no step cut off) stays informational: confirming it is refused as before
    refused = act_task(db, "Rename a.txt in /elsewhere to b.txt")
    with store.write(db):
        qid = runner.loop.question(db, refused, "x", runner.loop.QUESTION, LATER, reason="no_grant")
    with pytest.raises(ValidationError):
        executive.resolve(db, qid, "yes", LATER + 6, confirm=True)
    assert all(g.revoked_at is None for g in authority.load(db))
