"""The seams lane N5b closed between lanes that were each built against fakes of the others (the integration lane's
brief, items B1-B9): one source for the providers' shared context keys, one table of plain-word reasons, the busy
check, the O5 re-decision, the parameters authority sees, an episode for a refusal at the first look, the vision
fallback, the phone through the loop, the probe's honest availability and the model's research tool that never
starts an action. The end-to-end runs through the product's entry points are tests/nervous/test_end_to_end.py."""
import json

import pytest

from nervous_loopkit import (T0, Clock, Scripted, World, act, act_task, call, events, fake_web, grant, handle,
                             individual, run)
from neuroscifi.instance import store
from neuroscifi.nervous import (authority, config, environments, explain, loop, record, report, vocab, words)
from neuroscifi.webcortex import state

NAME = {"intentions": [{"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}}],
        "goal": [{"p": "value_equals", "target": {"role": "textbox"}, "value": "Ada"}]}


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    try:
        yield db, path, tmp_path
    finally:
        db.close()


def web(db, w, **spec):
    return grant(db, environment="web", scope_value=w.domain, loopback=True, risk_max="persistent", **spec)


def fill(m):
    return [act(0, "enter_text", handle(m, "Your name"), {"param": "name"})]


def refusals(db, task_id):
    return [d["refused"] for k, d in events(db, task_id) if k == "decision" and "refused" in d]


# ---- B1: one builder of the shared context keys -----------------------------------------------------------------
def test_b1_the_loops_context_builds_on_the_one_helper(tmp_path):
    path = tmp_path / "i.sqlite"
    shared = environments.provider_context(path)
    context = loop.provider_context(path, "t1", {"TOKEN": "v"}, Clock(), lambda: False)
    assert {k: context[k] for k in shared} == shared                       # db_path, sidecar_root, root, hide
    assert context["task"] == context["task_id"] == "t1" and context["secret"]("TOKEN") == "v"
    assert "decided" not in context                                         # the runner sets it after its checks


def test_b1_the_runner_gives_providers_the_shared_keys_and_decided(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    shared = environments.provider_context(path)
    assert w.contexts and all({k: c[k] for k in shared} == shared and c["decided"] is True for c in w.contexts)


# ---- B4: one table of plain-word reasons ------------------------------------------------------------------------
def test_b4_one_table_says_every_reason_word():
    assert report.REASON_WORDS is words.REASON_WORDS and explain.REASON_WORDS is words.REASON_WORDS
    assert words.missing() == set()
    every = set(vocab.GIVE_UP_REASONS) | set(vocab.REFUSALS) | set(vocab.OTHER_REASONS)
    for word in ("secret_not_typed", "not started", "place_busy", "interrupted_action", "refused_repeatedly",
                 "no_plan", "grant_revoked"):
        assert word in every and words.reason_words(word) != words.REASON_WORDS[None], word
    assert len(set(words.REASON_WORDS.values())) == len(words.REASON_WORDS)       # no two words share a phrase


def test_b4_a_new_vocabulary_word_without_a_sentence_fails(monkeypatch):
    monkeypatch.setattr(vocab, "GIVE_UP_REASONS", vocab.GIVE_UP_REASONS + ("a_new_reason",))
    assert words.missing() == {"a_new_reason"}


def test_b4_the_words_no_episode_stores_are_outside_the_schemas_lists():
    """place_busy, secret_not_typed and `not started` never reach an episode row (the schema pins its `reason` to
    GIVE_UP_REASONS and REFUSALS), so they live in OTHER_REASONS, not in those tuples."""
    from neuroscifi.instance import schema
    assert not set(vocab.OTHER_REASONS) & set(schema.NERVOUS_EPISODE_REASONS)
    assert {"refused_repeatedly", "no_plan", "grant_revoked", "interrupted_action"} <= set(vocab.GIVE_UP_REASONS)


# ---- B8: lane N5's stated limits -----------------------------------------------------------------------------------
def test_b8a_an_acting_task_whose_lease_expired_still_holds_its_place(world):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    first = act_task(db, "Fill in your name with Ada")
    with store.write(db):
        state.update_task(db, first, T0, status="acting", lease_holder="other:1:1", lease_expires_at=T0 + 1,
                          checkpoint={"grant": gid, "root": None})
    second = act_task(db, "Fill in your name with Ada")
    later = Clock(T0 + 3600)                                     # the first task's lease expired long ago
    out = run(db, path, second, Scripted(NAME, [fill]), clock=later, factories=fake_web(w))
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "place_busy" and w.calls == []
    with store.write(db):                                        # the scheduler resolved it: the place is free
        state.update_task(db, first, T0 + 3600, status="failed", lease_holder=None, lease_expires_at=None)
    third = act_task(db, "Fill in your name with Ada")
    out = run(db, path, third, Scripted(NAME, [fill, [call("finish", summary="ok")]]), clock=later,
              factories=fake_web(w))
    assert out["status"] == "completed", out["result"]


def test_b8b_o5_a_target_absent_from_the_current_percept_is_refused(world):
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    absent = [act(0, "enter_text", "0123456789ab", {"param": "name"})]
    run(db, path, task_id, Scripted(NAME, [absent, absent, absent]), factories=fake_web(w))
    assert w.performs == [] and refusals(db, task_id) == ["out_of_scope"] * 3
    assert state.task(db, task_id)["result"]["action"]["reason"] == "refused_repeatedly"


@pytest.mark.parametrize("stopper, word", [("revoke", "grant_revoked"), ("stop", "halted")])
def test_b8b_o5_the_decision_made_again_before_perform_refuses(world, monkeypatch, stopper, word):
    db, path, _tmp = world
    w = World()
    gid = web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    real, answers = loop.Loop.execute, []

    def stop_then_execute(self, pending):     # the owner acts between the decision and the perform
        with store.write(db):
            if stopper == "revoke":
                db.execute("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?", (T0 + 1, gid))
            else:
                config.write_row(db, config.NervousConfig(halted=True), T0 + 1, by="owner_cli")
        answers.append(self.recheck(pending))
        return real(self, pending)
    monkeypatch.setattr(loop.Loop, "execute", stop_then_execute)
    run(db, path, task_id, Scripted(NAME, [fill, fill]), factories=fake_web(w))
    assert answers[0] == (None, word) and w.performs == []
    step = record.steps(db, state.task(db, task_id)["result"]["action"]["episode"])[0]
    assert (step["decision"], step["result"]) == ("allowed", "not_performed")


def test_b8c_authority_sees_the_bound_parameter_values(world, monkeypatch):
    """TaskContext.params maps each intention to {name: bound value} (the loop's context), so a parameter bound to
    `secret:NAME` is a secret the operation uses (authority.secrets_named) and decide refuses it when it is not
    stored (the loop never types it either: O4)."""
    db, path, _tmp = world
    w = World()
    web(db, w)
    task_id = act_task(db, "Fill in your name with Ada")
    seen = []
    real = authority.decide

    def spy(db_, ctx, op, env, now, **kw):
        seen.append(ctx)
        return real(db_, ctx, op, env, now, **kw)
    monkeypatch.setattr(authority, "decide", spy)
    run(db, path, task_id, Scripted(NAME, [fill, [call("finish", summary="ok")]]), factories=fake_web(w))
    assert {0: {"name": "Ada"}} in [c.params for c in seen]
    from neuroscifi.nervous.levels import Operation, Target
    op = Operation("fill", "structure", "edit", "enter_text", 0, (Target("url", w.url),), {}, "param", "name")
    ctx = seen[-1]
    bound = authority.TaskContext(ctx.task_id, ctx.origin, ctx.family, ctx.objective_digest, "persistent",
                                  {0: "edit"}, {0: {"name": "secret:TOKEN"}}, ctx.entities, ctx.budget, ctx.usage)
    assert authority.secrets_named(op, bound) == {"TOKEN"}
    env = next(e for e in w.envs)
    decision = real(db, bound, op, env, T0 + 20, level_reason=lambda o, e: None, sandbox_reason=lambda: None)
    assert (decision.allowed, decision.reason) == (False, "secret_unknown")


def test_b8d_a_refusal_at_the_first_look_leaves_an_episode_explain_shows(world):
    db, path, tmp = world
    ws = tmp / "ws"
    ws.mkdir()
    grant(db, environment="files", scope_value=str(ws), risk_max="persistent", origins=["console"])
    task_id = act_task(db, "Rename ws/a.txt to b.txt")                    # origin cli: not this grant's
    out = run(db, path, task_id, Scripted({}))
    action = out["result"]["action"]
    assert action["outcome"] == "refused" and action["reason"] == "origin_not_granted" and action["episode"]
    episode = record.episode(db, action["episode"])
    assert episode["outcome"] == "refused" and episode["reason"] == "origin_not_granted" and episode["steps"] == 0
    assert len(episode["initial_digest"]) == 64
    _, lines = explain.explain(db, task_id, T0 + 20)
    text = "\n".join(lines)
    assert f"Episode {action['episode']}" in text and words.reason_words("origin_not_granted") in text
    question = db.execute("SELECT id FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchone()
    refs = db.execute("SELECT kind, ref FROM nervous_refs WHERE owner_id=?", (action["episode"],)).fetchall()
    assert question is not None and ("pending", str(question[0])) in refs and ("task", task_id) in refs
    assert json.loads(db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (task_id,)).fetchone()[0])[
        "episode"] == action["episode"]
