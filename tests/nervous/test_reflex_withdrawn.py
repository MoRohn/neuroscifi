"""A skill that leaves use while it runs (CONTINUAL, spec 6.6; L25): its standing is read before every step, so no later step
runs, nothing it does after that moves the routes, and the model does the rest of the request. The skills and their lessons
are real; a scripted model plays the model."""
import pytest

import composekit as kit
from composekit import in_place
from nervous_typedkit import FOLDERS, PAIRS, Person, absent, exists, make, move, renaming, there
from neuroscifi.instance import governance, learning_gate as gate
from neuroscifi.nervous import compose, loop, record, skills


def packing(folder, src, dst):
    """One request of two steps, asked as one."""
    return in_place((f"Create a folder named {folder} and rename {src} to {dst}", [src],
                     [there(folder), exists(dst), absent(src)], [make(folder), move(src, dst)]))


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


@pytest.fixture
def two_steps(me):
    row = me.learn([packing(*a) for a in zip(FOLDERS, *zip(*PAIRS))])
    assert len(row["body"]["steps"]) == 2 and not row["body"]["uses"]
    return row


def moves(me):
    return {r[:2]: r[2] for r in me.db.execute("SELECT env_class, verb, n FROM nervous_routes ORDER BY 1, 2")}


def of(me, verb):
    return {k: n for k, n in moves(me).items() if k[1] == verb}


def leaves(me, row, how):
    if how == "undone":
        gate.undo(me.db, row["id"], me.clock())
    elif how == "retired":
        skills.retire(me.db, row["id"], me.clock())
    elif how == "set aside":
        record.move_skill(me.db, row["id"], "active", "quarantined", "review", me.clock())
        skills._unroute(me.db, row["id"], me.clock(), row["state_at"])
    else:
        governance.forget_research(me.db, record.episode(me.db, row["body"]["sources"][0])["task_id"], me.clock())


def during(monkeypatch, op, what):
    """`what` happens once, while a skill's step `op` is being done."""
    real, left = loop.Loop.execute, [1]

    def execute(self, pending):
        real(self, pending)
        if self.reflex and pending.op.kind == op and left[0]:
            left[0] = 0
            what()
    monkeypatch.setattr(loop.Loop, "execute", execute)


def told(out):
    return [(d.get("withdrawn"), d["step"]) for _k, d in out.events if d.get("phase") == "reflex" and "step" in d]


@pytest.mark.parametrize("how", ["undone", "retired", "set aside", "forgotten"])
def test_an_atomic_skill_that_leaves_use_midway_does_no_later_step(me, two_steps, monkeypatch, how):
    said, files, goal, calls = packing("maps", "z.txt", "y.txt")
    during(monkeypatch, "make_dir", lambda: leaves(me, two_steps, how))
    seen = []
    real = loop.Loop.attempt
    monkeypatch.setattr(loop.Loop, "attempt", lambda self, *a, **kw: (seen.append(self.reflex), real(self, *a, **kw))[1])
    out = me.ask(said, files, goal, calls[1:])
    assert seen == [two_steps["id"], None] and told(out) == [(True, 2)]                    # the move was the model's
    assert [(s["op"], s["verdict"]) for s in out.steps] == [("make_dir", "pass"), ("move_path", "pass")]
    assert out.outcome == "verified" and me.uses(two_steps) == (0, 0)
    assert not [d for _k, d in out.events if "stopped" in d]


@pytest.mark.parametrize("how", ["undone", "retired", "set aside", "forgotten"])
def test_the_step_a_skill_left_use_in_adds_nothing_to_the_routes(me, monkeypatch, how):
    row = me.learn([renaming(f"a{n}.txt", f"b{n}.txt") for n in range(3)])
    learned = moves(me)
    during(monkeypatch, "move_path", lambda: leaves(me, row, how))
    out = me.ask(*renaming("z.txt", "y.txt")[:3], [])
    assert out.outcome == "verified" and [s["result"] for s in out.steps] == ["performed"]
    assert moves(me) == learned


def test_a_skill_that_stays_in_use_does_every_step_and_moves_the_routes(me, two_steps):
    learned = moves(me)
    out = me.ask(*packing("maps", "z.txt", "y.txt")[:3], [])
    assert out.outcome == "verified" and out.fired and me.uses(two_steps) == (1, 0) and moves(me) != learned


@pytest.fixture(scope="module")
def learned_parts(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


def test_a_composite_is_asked_again_before_each_step_of_one_component_too(learned_parts, tmp_path, monkeypatch):
    me = kit.Asked(learned_parts, tmp_path)
    whole = me.in_use()
    monkeypatch.setattr(compose, "parts", lambda _body, post: [(1, 2, post)])              # (one component of both steps)
    during(monkeypatch, "make_dir", lambda: gate.undo(me.db, whole["id"], me.clock()))
    out = me.ask(*kit.trip()[:3], kit.trip()[3][1:])
    assert out.outcome == "verified" and told(out) == [(True, 2)]
    me.db.close()


def test_a_skill_on_trial_in_use_goes_on_while_it_waits(me):
    row = me.learn([renaming(f"a{n}.txt", f"b{n}.txt") for n in range(3)])
    made = skills.propose(me.db, dict(row["body"], pre=[]), me.clock())
    record.move_skill(me.db, made, "proposed", "eligible", "trials_passed", me.clock())
    waits = record.skill(me.db, made)
    assert compose.still(me.db, waits)
    skills.retire(me.db, made, me.clock())
    assert not compose.still(me.db, waits)
