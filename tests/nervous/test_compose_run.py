"""How a composite runs in a request (CONTINUAL, spec 6.6): one component after another, each read back before the next; a
failure midway hands the task over with what was verified kept, and is the composite's alone; the first attempt and the
recovery are told apart."""
import pytest

from neuroscifi.instance import learning_gate as gate
from neuroscifi.nervous import compose, loop, record

import composekit as kit
from composekit import KEEP, trip
from nervous_typedkit import make, move
from test_compose_request import part_replaced


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    yield asked
    asked.db.close()


def uses(me, skill_id):
    row = me.row(skill_id)
    return row["live_passed"], row["live_failed"]


def account(out):
    """What the end of a task says of the composite's attempt."""
    return [(d["first_attempt"], d["recovered"]) for k, d in out.events if k == "stage" and "first_attempt" in d]


def second_fails(me, monkeypatch, times=1):
    """The composite's second component does nothing though it says it did, `times` times: the read-back finds out."""
    real, left = loop.Loop.execute, [times]

    def execute(self, pending):
        if self.reflex and pending.op.kind == "move_path" and left[0]:
            left[0] -= 1
            pending.effect = loop.Effect("performed", None, 0)
            return None
        return real(self, pending)
    monkeypatch.setattr(loop.Loop, "execute", execute)


def test_each_component_is_read_back_before_the_next_begins(me, monkeypatch):
    whole, seen = me.in_use(), []
    execute, check = loop.Loop.execute, loop.Loop.check_goal
    monkeypatch.setattr(loop.Loop, "execute", lambda self, p: (seen.append(p.op.kind), execute(self, p))[1])
    monkeypatch.setattr(loop.Loop, "check_goal", lambda self, extra=(), **kw: (
        check(self, extra, **kw), seen.append(([q["p"] for q in extra], self.post)) if extra else None)[0])
    out = me.ask(*trip()[:3], [])
    assert out.fired and out.episode["skill_id"] == whole["id"]
    assert seen == ["make_dir", (["folder_exists"], "pass"), "move_path",
                    (["folder_exists", "file_exists", "file_absent"], "pass")]


def test_a_component_whose_result_is_not_there_stops_the_whole_before_the_next(me, monkeypatch):
    whole, check = me.in_use(), loop.Loop.check_goal

    def gone(self, extra=(), **kw):
        if kw.get("midway"):
            (me.ws / "trips").rmdir()                       # something else took the folder away
        return check(self, extra, **kw)
    monkeypatch.setattr(loop.Loop, "check_goal", gone)
    out = me.ask(*trip())
    assert [(d["stopped"], d["step"]) for _k, d in out.events if "stopped" in d and d.get("phase") == "reflex"] == [
        ("post", 1)]
    assert [s["op"] for s in out.steps] == ["make_dir", "make_dir", "move_path"]        # the rename was the model's
    assert (out.outcome, account(out), uses(me, whole["id"])) == ("verified", [("fail", True)], (0, 1))


def test_a_verified_whole_credits_the_composite_once_and_no_component(me):
    whole = me.in_use()
    before = {name: uses(me, name) for name in me.named}
    out = me.ask(*trip()[:3], [])
    assert uses(me, whole["id"]) == (1, 0) and {name: uses(me, name) for name in me.named} == before
    assert account(out) == [("pass", False)]


def test_a_failure_midway_hands_over_without_redoing_what_was_verified(me, monkeypatch):
    whole = me.in_use()
    second_fails(me, monkeypatch)
    said, files, goal, calls = trip()
    out = me.ask(said, files, goal, calls[1:])              # the model makes the rename only
    assert (out.outcome, out.fired, out.episode["skill_id"]) == ("verified", True, whole["id"]), out.events
    assert [(s["op"], s["verdict"]) for s in out.steps] == [("make_dir", "pass"), ("move_path", "fail"), ("move_path", "pass")]
    told = out.gateway.text()
    assert "done_before" in told and "make_dir" in told                             # it is told what is done
    assert account(out) == [("fail", True)]


def test_a_failure_not_recovered_says_so(me, monkeypatch):
    me.in_use()
    second_fails(me, monkeypatch)
    out = me.ask(*trip()[:3], [])
    assert out.outcome != "verified" and account(out) == [("fail", False)]


def test_failures_count_against_the_composite_and_open_its_review_alone(me, monkeypatch):
    whole = me.in_use()
    parts = {name: (uses(me, name), me.row(name)["state"]) for name in me.named}
    second_fails(me, monkeypatch, times=2)
    for n in (1, 2):
        me.ask(*trip()[:3], trip()[3][1:])
        assert uses(me, whole["id"]) == (0, n)
    assert me.row(whole["id"])["state"] != "active"
    assert [(r["skill_id"], r["trigger_word"]) for r in record.reviews(me.db, state="due")] == [
        (whole["id"], "live_failure")]
    assert {name: (uses(me, name), me.row(name)["state"]) for name in me.named} == parts
    assert not me.ask(*trip()).fired


def test_a_component_taken_back_while_it_runs_ends_it_and_counts_nothing(me, monkeypatch):
    whole, execute = me.in_use(), loop.Loop.execute

    def then_undone(self, pending):
        execute(self, pending)
        if self.reflex and pending.op.kind == "make_dir":
            gate.undo(me.db, me.named["rename"], me.clock())
    monkeypatch.setattr(loop.Loop, "execute", then_undone)
    out = me.ask(*trip()[:3], trip()[3][1:])
    assert [(s["op"], s["verdict"]) for s in out.steps] == [("make_dir", "pass"), ("move_path", "pass")]
    assert out.outcome == "verified" and uses(me, whole["id"]) == (0, 0)
    assert account(out) == [("withdrawn", True)] and not [d for _k, d in out.events if "stopped" in d]


def test_a_task_stopped_midway_counts_neither_way(me, monkeypatch):
    whole, check = me.in_use(), loop.Loop.check

    def halt(self):
        if self.reflex and self.performed:
            raise loop.Stop("cancelled")
        return check(self)
    monkeypatch.setattr(loop.Loop, "check", halt)
    out = me.ask(*trip()[:3], [])
    assert (out.outcome, uses(me, whole["id"])) == ("cancelled", (0, 0)) and not (me.ws / "b.txt").exists()
    assert account(out) == [("cancelled", False)]


def test_a_task_resumed_after_a_failure_starts_no_composite_again(me, monkeypatch):
    whole = me.in_use()
    second_fails(me, monkeypatch)
    said, files, goal, calls = trip()
    out = me.ask(said, files, goal, calls[1:], dies_after=0)
    assert out.outcome == "verified" and [s["op"] for s in out.steps] == ["make_dir", "move_path", "move_path"]
    assert uses(me, whole["id"]) == (0, 1) and account(out) == [("fail", True)]


def test_a_single_skill_leaves_no_account(me):
    out = me.ask("Create a folder named trips", KEEP, trip()[2][:1], [])
    assert out.fired and account(out) == []


@pytest.mark.parametrize("lost", ["the composite is taken back", "a component is replaced"])
def test_what_is_asked_before_each_component(me, lost):
    whole = me.in_use()
    assert compose.still(me.db, whole)
    if lost == "a component is replaced":
        part_replaced(me, whole)
    else:
        gate.undo(me.db, whole["id"], me.clock())
    assert not compose.still(me.db, whole)


def test_the_grant_decides_every_step_of_a_composite(me):
    """A grant for less than a rename needs: the composite does no more than the model could."""
    from neuroscifi.nervous import grants
    from nervous_loopkit import grant
    me.in_use()
    grants.revoke(me.db, me.grant, me.clock(), by="owner_cli")
    grant(me.db, now=me.clock(), environment="files", scope_value=str(me.ws), risk_max="observe")
    out = me.ask(*trip()[:3], [make("trips"), move("a.txt", "b.txt")])
    assert out.outcome != "verified" and not (me.ws / "trips").exists() and (me.ws / "a.txt").exists()
