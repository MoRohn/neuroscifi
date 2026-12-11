"""Skills from verified episodes whose write is a derived content (lane N22, ruling R-19): k verified episodes induce
ONE skill whose derived value and post relation hold slots for the words; episodes whose content the model composed
induce none; the good skill passes its trials 16 of 16 on variants whose source CONTENT changes (other lines,
duplicates, order; other words), while planted bad content skills (a memorised word, a wrong source, a source picked by
position, one that reads and does nothing) are retired under R-13; an active skill carries the next task with no model
call for its steps and ends `verified` only on the loop's authority-decided read-back; a halt or a revoked grant stops a
reflex between its steps; and the whole cycle end to end: k tasks through the real runner with a scripted gateway, one
consolidation pass, the skill eligible, the owner's promote command, the next task by reflex, its file checked by this
test's own count and verified by the loop."""
import contextlib
import copy
import io
import json

import pytest

from neuroscifi import cli as nsf
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import config, consolidate, record, skills, trials
from neuroscifi.nervous.levels import cli as cli_level
from neuroscifi.webcortex import state

from nervous_loopkit import Scripted, act, act_task, call, events, handle, run
from nervous_skillkit import LAYOUT, Clock, lay_out, model_steps, tried_and_settled, world

TASKS = (("fruit.txt", "count.txt", "apple"), ("notes.txt", "total.txt", "pear"), ("log.txt", "lines.txt", "plum"),
         ("words.txt", "n.txt", "fig"), ("list.txt", "sum.txt", "kiwi"))


def source_text(word: str) -> str:
    return f"{word} one\nsomething else\n{word} two\n{word.upper()} not counted\nlast {word}\n"


def count_plan(src, out, word):
    return {"intentions": [{"verb": "discover", "object": src, "expect": [], "parameters": {"path": src}},
                           {"verb": "create", "object": out, "expect": [], "parameters": {"path": out, "word": word}}],
            "goal": [{"p": "counted", "path": out, "source": src, "word": word}]}


def count(db, path, ws, src, out, word, *, clock, composed=False, turns=None, policy=None):
    """One counting task carried by the loop: the scripted model reads the source, then writes the count as a derived
    content (or, `composed`, as text it wrote itself), then finishes. Returns (task id, action result, gateway)."""
    lay_out(ws, LAYOUT, src)
    (ws / src).write_text(source_text(word))
    clock.advance(60)
    task_id = act_task(db, f"Count the lines that contain {word} in {src} and write the number into {out}")
    value = {"text": "3\n"} if composed else {"derived": f"counted:{word}"}
    if turns is None:
        turns = [lambda m: [act(0, "read", handle(m, src))],
                 lambda m: [act(1, "write", None if composed else handle(m, src), value)],
                 [call("finish", summary="done")]]
    gateway = Scripted(count_plan(src, out, word), turns)
    run(db, path, task_id, gateway, clock=clock, policy=policy)
    return task_id, state.task(db, task_id)["result"]["action"], gateway


def checker(ws, src, out, word) -> bool:
    """This test's own count, independent of the product."""
    want = sum(1 for line in (ws / src).read_text().split("\n") if word in line)
    return (ws / out).exists() and (ws / out).read_text() == f"{want}\n"


def induce_after(db, path, ws, clock, *, composed=False, k=3):
    actions = [count(db, path, ws, *t, clock=clock, composed=composed)[1] for t in TASKS[:k]]
    ep = record.episode(db, actions[-1]["episode"])
    return skills.induce(db, ep["intent_class"], ep["env_class"], clock(), config.NervousConfig()), actions


@pytest.fixture
def place(tmp_path):
    db, path, ws = world(tmp_path)
    yield db, path, ws, Clock()
    db.close()


@pytest.fixture
def induced(place):
    db, path, ws, clock = place
    out, actions = induce_after(db, path, ws, clock)
    assert out["word"] == "induced", out
    return place, record.skill(db, out["skill"]), actions


# ---- induction ------------------------------------------------------------------------------------------------------
def test_k_verified_derived_episodes_induce_one_skill_with_slots(induced):
    (db, _path, _ws, _clock), row, actions = induced
    assert [a["outcome"] for a in actions] == ["verified"] * 3
    assert all(record.episode(db, a["episode"])["channel"] == "independent" for a in actions)
    body = row["body"]
    names = {(p["i"], p["key"]): p["name"] for p in body["params"]}
    src, out, word = names[(0, "path")], names[(1, "path")], names[(1, "word")]
    write = body["steps"][-1]
    assert (write["how"], write["op"], write["value"]) == ("write", "write_file", {"derived": f"counted:{{{word}}}"})
    assert write["target"] == {"role": "file", "name": f"{{{src}}}"}                # the source, by its parameter
    assert {"p": "counted", "path": f"{{{out}}}", "source": f"{{{src}}}", "word": f"{{{word}}}"} in body["post"]
    assert not any(isinstance(s["value"], dict) and "text" in s["value"] for s in body["steps"])
    # every source counted 3 lines: the digest of "3\n" they share is a memorised output, never an expectation
    assert not any(q["p"] in ("file_digest", "file_contains") for q in write["expect"])
    assert len(record.skills(db)) == 1


def test_composed_text_episodes_induce_no_skill(place):
    db, path, ws, clock = place
    out, actions = induce_after(db, path, ws, clock, composed=True)
    assert [a["outcome"] for a in actions] == ["verified"] * 3          # each task did its work and was checked
    assert out == {"word": "value_not_recorded", "skill": None}
    assert record.skills(db) == []


def test_a_body_holding_output_text_is_refused(induced):
    (db, _path, _ws, clock), row, _ = induced
    body = copy.deepcopy(row["body"])
    body["steps"][-1]["value"] = {"text": "3\n"}
    with pytest.raises(ValidationError):
        skills.check_body(body)
    body["steps"][-1]["value"] = {"derived": "counted:{nope}"}
    with pytest.raises(ValidationError):
        skills.check_body(body)


# ---- trials -----------------------------------------------------------------------------------------------------------
def test_a_good_content_skill_is_eligible_at_16_of_16_on_changed_source_content(induced):
    (db, path, _ws, clock), row, _ = induced
    out = tried_and_settled(db, path, row["id"], clock)
    assert out["state"] == "eligible", out
    assert (out["evidence"]["trials"], out["evidence"]["passed"], out["evidence"]["lower"]) == (16, 16, 0.8064)
    sandbox = [t for t in record.trials(db, row["id"]) if t["kind"] == "sandbox"]
    assert len(sandbox) == 15 and all(t["detail"]["collateral"] == 0 for t in sandbox)


def test_the_variants_change_the_source_content_and_the_words():
    body = {"params": [{"name": "p0", "i": 0, "key": "path", "type": "path"},
                       {"name": "p1", "i": 1, "key": "path", "type": "path"},
                       {"name": "p2", "i": 1, "key": "word", "type": "text"}],
            "steps": [{"value": {"derived": "counted:{p2}"}}],
            "post": [{"p": "counted", "path": "{p1}", "source": "{p0}", "word": "{p2}"}], "pre": []}
    base = {"plan": count_plan("fruit.txt", "count.txt", "apple"), "files": {"fruit.txt": "x", "index.txt": "y"},
            "params": {(0, "path"): "fruit.txt", (1, "path"): "count.txt", (1, "word"): "apple"}}
    seen, words = set(), set()
    for v in range(3, 9):
        plan, files = trials.variant(body, "d" * 64, base, v, 3)
        word = plan["intentions"][1]["parameters"]["word"]
        words.add(word)
        texts = trials.contents(body, plan, files, f"d:{v}")
        src = plan["intentions"][0]["parameters"]["path"]
        lines = texts[src].splitlines()
        assert any(word in line for line in lines) and len(lines) != len(set(lines))     # the word; duplicates
        assert lines != sorted(lines)
        seen.add(texts[src])
    assert "apple" not in words and len(words) == 6 and len(seen) == 6


def plant(db, row, change):
    body = copy.deepcopy(row["body"])
    change(body, {(p["i"], p["key"]): p["name"] for p in body["params"]})
    return skills.propose(db, body, row["created_at"] + 1)


CONTENT_PLANTS = {
    # the training word kept as a literal: right only while the request says that word
    "memorised_word": lambda b, n: b["steps"][-1].update(value={"derived": "counted:apple"}),
    # the content computed from the place's own file instead of the source the request names
    "wrong_source": lambda b, n: b["steps"][-1].update(target={"role": "file", "name": "index.txt"}),
    # no precondition, and the first file of the place as the source, whichever it is
    "over_general_source": lambda b, n: (b.update(pre=[]), b["steps"][-1].update(target={"role": "file", "nth": 0})),
    # reads the source and checks only that it is there: its checks pass before it runs
    "do_nothing": lambda b, n: (b["steps"].pop(), b.update(post=[{"p": "file_exists", "path": f"{{{n[(0, 'path')]}}}"}
                                                                 ])),
}


def test_planted_bad_content_skills_are_all_retired(induced):
    (db, path, _ws, clock), row, _ = induced
    decided = {}
    for name, change in CONTENT_PLANTS.items():
        planted = plant(db, row, change)
        assert planted is not None, name
        decided[name] = tried_and_settled(db, path, planted, clock)
        assert record.skill(db, planted)["state"] == "retired", (name, decided[name])
        assert record.skill(db, planted)["reason"] == "trial_failed"
    assert decided["do_nothing"]["word"] == "trivial"
    assert {decided[n]["word"] for n in ("memorised_word", "wrong_source", "over_general_source")} == {"below_floor"}
    assert sum(1 for s in record.skills(db) if s["state"] == "eligible") == 0


# ---- the reflex ------------------------------------------------------------------------------------------------------
@pytest.fixture
def active(induced):
    (db, path, ws, clock), row, _ = induced
    assert tried_and_settled(db, path, row["id"], clock)["state"] == "eligible"
    skills.promote(db, row["id"], clock())
    return (db, path, ws, clock), row["id"]


def test_an_active_content_skill_carries_the_task_with_no_model_call_for_its_steps(active):
    (db, path, ws, clock), skill_id = active
    src, out, word = TASKS[3]
    task_id, action, gateway = count(db, path, ws, src, out, word, clock=clock, turns=[])
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"]            # no step round
    assert action["outcome"] == "verified" and action["channel"] == "independent"
    assert checker(ws, src, out, word)
    ep = record.episode(db, action["episode"])
    assert (ep["reflex"], ep["skill_id"], ep["outcome"]) == (1, skill_id, "verified")
    assert (action["reflex"], action["skill"]) == (True, skill_id)     # the owner's report names the skill
    steps = record.steps(db, ep["id"])
    assert [s["op"] for s in steps] == ["read_file", "write_file"]
    assert steps[-1]["args"]["value"] == {"source": "derived", "ref": f"counted:{word}"}
    # verified only on the loop's own final check: one verify decision whose claim was read back, with the post
    (final,) = [d for k, d in events(db, task_id) if k == "decision" and d.get("phase") == "verify" and "goal" in d]
    assert final["goal"] == "pass" and final["post"] == "pass" and final["evidence"] == ["read_back"]
    assert record.skill(db, skill_id)["live_passed"] == 1


def test_the_reflex_post_is_never_read_outside_authority(active, monkeypatch):
    """Every read-back of the reflex goes through authority: with the read refused, the post is unknown and the task
    is not verified by the skill (it falls back to the model, which here only finishes)."""
    (db, path, ws, clock), skill_id = active
    from neuroscifi.nervous import loop as loop_mod
    real = loop_mod.Loop.read_decided

    def refuse_read_backs(self, op, *, looking=False):
        if op.kind == "read_file" and op.verb == "verify":
            return None
        return real(self, op, looking=looking)
    monkeypatch.setattr(loop_mod.Loop, "read_decided", refuse_read_backs)
    src, out, word = TASKS[3]
    _t, action, gateway = count(db, path, ws, src, out, word, clock=clock,
                                turns=[[call("finish", summary="done")]])
    assert action["outcome"] != "verified"
    assert record.skill(db, skill_id)["live_passed"] == 0


def test_a_skill_never_runs_for_a_goal_its_post_does_not_state(active):
    """Found by the N22 arms run: a skill of one class of verbs and roles (a read, then a write) ran for a task of the
    same class whose goal was another result, and rewrote its file. The counting skill binds every parameter of this
    sorting task, yet its post states no `sorted_unique`: it is not applied, and the model's own steps do the task."""
    (db, path, ws, clock), _skill_id = active
    src, out, word = "fruit.txt", "sorted.txt", "apple"
    lay_out(ws, LAYOUT, src)
    (ws / src).write_text(source_text(word))
    clock.advance(60)
    task_id = act_task(db, f"Write the sorted unique lines of {src}, the {word} list, into {out}")
    plan = count_plan(src, out, word)
    plan["goal"] = [{"p": "sorted_unique", "path": out, "source": src}]
    turns = [lambda m: [act(0, "read", handle(m, src))],
             lambda m: [act(1, "write", handle(m, src), {"derived": "sorted_unique"})],
             [call("finish", summary="done")]]
    gateway = Scripted(plan, turns)
    run(db, path, task_id, gateway, clock=clock)
    action = state.task(db, task_id)["result"]["action"]
    assert record.episode(db, action["episode"])["reflex"] == 0 and len(model_steps(gateway)) == 3
    assert (action["reflex"], action["skill"]) == (False, None)
    assert action["outcome"] == "verified"
    assert (ws / out).read_text() == "".join(sorted(set(source_text(word).splitlines(True))))


@pytest.mark.parametrize("stopper", ["halt", "revoke"])
def test_a_halt_or_a_revoked_grant_stops_a_reflex_between_its_steps(active, monkeypatch, stopper):
    (db, path, ws, clock), skill_id = active
    real = cli_level.CliProvider.perform

    def perform(self, op, env, *, stop):
        effect = real(self, op, env, stop=stop)
        if op.kind == "read_file" and op.verb != "verify":
            with store.write(db):
                if stopper == "halt":
                    config.write_row(db, config.NervousConfig(halted=True), clock(), by="owner_cli")
                else:
                    db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli'", (clock(),))
        return effect
    monkeypatch.setattr(cli_level.CliProvider, "perform", perform)
    src, out, word = TASKS[3]
    _t, action, gateway = count(db, path, ws, src, out, word, clock=clock, turns=[])
    assert not (ws / out).exists()                                     # the write never ran
    assert (action["outcome"], action["reason"]) == \
        {"halt": ("cancelled", "halted"), "revoke": ("failed", "grant_revoked")}[stopper]
    ep = record.episode(db, action["episode"])
    assert ep["reflex"] == 1 and [s["op"] for s in record.steps(db, ep["id"])] == ["read_file"]
    assert model_steps(gateway) == []


# ---- the whole cycle -------------------------------------------------------------------------------------------------
def test_the_whole_cycle_k_tasks_a_pass_the_owners_promote_and_a_reflex_run(place):
    db, path, ws, clock = place
    for t in TASKS[:3]:
        _t, action, _g = count(db, path, ws, *t, clock=clock)
        assert action["outcome"] == "verified" and checker(ws, *t)
    rec = consolidate.run_pass(db, clock(), consolidate.Budget(600), db_path=path)
    (row,) = record.skills(db)
    assert row["state"] == "eligible" and rec["eligible"] == [row["id"]]
    assert rec["parts"]["promote"] == {"promoted": 0}                  # the product default: the owner promotes
    db.commit()
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = nsf.main(["nervous", "promote", row["id"], "--db", str(path), "--json"])
    assert code == 0, stderr.getvalue()
    assert json.loads(stdout.getvalue())
    assert record.skill(db, row["id"])["state"] == "active"
    src, out, word = TASKS[4]
    _t, action, gateway = count(db, path, ws, src, out, word, clock=clock, turns=[])
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"]
    assert checker(ws, src, out, word)                                 # this test's own check
    assert action["outcome"] == "verified"                             # the loop's
    assert record.episode(db, action["episode"])["reflex"] == 1
