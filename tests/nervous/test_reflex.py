"""nervous/reflex.py and its call site in the loop (NERVOUS SPEC 8.7, 11.5, 12.1; lane N9), on real rename tasks through
the cli level: an eligible skill does not act until promoted; a promoted one carries the task with no model call for
its steps and ends `verified`, its steps written as the deliberate loop writes them and the routes moved; the authority
refuses a skill step the task's plan or grant does not allow, and the task falls back; an interface change stops the
reflex at its first failed check, the task falls back, and a later induction makes a version that supersedes the old
one; the skill tools are capped at eight and offer eligible skills only on trial in use."""
from types import SimpleNamespace

import pytest

from neuroscifi.inference.tools import Tool
from neuroscifi.nervous import channels, config, intent, record, reflex, skills
from neuroscifi.nervous.levels import cli as cli_level
from neuroscifi.nervous.policy import DEFAULT, Policy

from nervous_loopkit import call, events
from nervous_skillkit import (Clock, NAMES, VARIANT, episodes_then_induce, model_steps, plan, rename,
                              tried_and_settled, world)


@pytest.fixture
def place(tmp_path):
    db, path, ws = world(tmp_path)
    yield db, path, ws, Clock()
    db.close()


@pytest.fixture
def eligible(place):
    db, path, ws, clock = place
    out, actions = episodes_then_induce(db, path, ws, clock)
    assert tried_and_settled(db, path, out["skill"], clock)["state"] == "eligible"
    return place, out["skill"], actions


def test_an_eligible_skill_does_not_act_until_promoted(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    _task, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock)
    assert action["outcome"] == "verified" and len(model_steps(gateway)) == 2
    ep = record.episode(db, action["episode"])
    assert (ep["reflex"], ep["skill_id"]) == (0, None)
    assert record.skill(db, skill_id)["live_passed"] == 0


def test_reflex_makes_no_model_call(eligible):
    (db, path, ws, clock), skill_id, actions = eligible
    skills.promote(db, skill_id, clock())
    before = record.route(db, ("*", "files", "organize", "cli", "home"))["n"]
    task_id, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, turns=[])
    assert [r["purpose"] for r in gateway.requests] == ["nervous_plan"]              # the plan only: no step round
    assert action["outcome"] == "verified" and action["channel"] == "independent"
    assert (ws / "letter.txt").exists() and not (ws / "memo.txt").exists()
    ep = record.episode(db, action["episode"])
    assert (ep["reflex"], ep["skill_id"], ep["model_calls"], ep["outcome"]) == (1, skill_id, 1, "verified")
    (step,) = record.steps(db, ep["id"])
    assert (step["decision"], step["result"], step["verdict"], step["op"]) == \
        ("allowed", "performed", "pass", "move_path")
    assert record.route(db, ("*", "files", "organize", "cli", "home"))["n"] == before + 1   # routing learns from it
    row = record.skill(db, skill_id)
    assert (row["live_passed"], row["live_failed"], row["live_streak_failed"]) == (1, 0, 0)
    (measured,) = [d for k, d in events(db, task_id) if k == "stage" and d.get("phase") == "reflex"]
    assert measured["skill"] == skill_id and measured["model_calls"] == 1 and measured["sources"] == 2
    sources = record.skill(db, skill_id)["body"]["sources"]
    assert measured["source_model_calls"] == sum(record.episode(db, e)["model_calls"] for e in sources) / 2
    assert ep["intent_class"] == row["intent_class"]


def test_reflex_event_names_a_skill_whose_id_holds_a_card_like_digit_run(place, monkeypatch):
    # fixed id: its hex holds the Luhn-valid run 1000000000009, which a random id has about once in a few hundred
    fixed = "nk_ee" + "1000000000009" + "d6e96052642f6fe15"
    made = record.new_id
    monkeypatch.setattr(record, "new_id", lambda kind: fixed if kind == "skill" else made(kind))
    db, path, ws, clock = place
    out, _actions = episodes_then_induce(db, path, ws, clock)
    assert out["skill"] == fixed
    assert tried_and_settled(db, path, fixed, clock)["state"] == "eligible"
    skills.promote(db, fixed, clock())
    task_id, action, _gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, turns=[])
    assert action["outcome"] == "verified"
    (measured,) = [d for k, d in events(db, task_id) if k == "stage" and d.get("phase") == "reflex"]
    assert measured["skill"] == fixed


def test_no_reflex_when_the_policy_or_settings_say_no(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    _t, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, policy=Policy(skills=False))
    assert len(model_steps(gateway)) == 2 and record.episode(db, action["episode"])["reflex"] == 0
    with record.transaction(db):
        config.write_row(db, config.NervousConfig(reflexes=False), clock(), by="owner_cli")
    _t, action, gateway = rename(db, path, ws, "plan.txt", "goal.txt", clock=clock)
    assert len(model_steps(gateway)) == 2 and record.episode(db, action["episode"])["reflex"] == 0


def test_a_skill_step_is_refused_when_the_plan_does_not_allow_it(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    from nervous_loopkit import Scripted, act_task, run
    from nervous_skillkit import lay_out
    lay_out(ws, {"index.txt": "the index\n"}, "memo.txt")
    task_id = act_task(db, "Rename memo.txt to letter.txt", ceiling="reversible")      # a move is a lasting change
    gateway = Scripted(plan("memo.txt", "letter.txt"), [[call("finish", summary="cannot")]])
    run(db, path, task_id, gateway, clock=clock)
    ep = record.episodes(db, task_id=task_id)[0]
    (step,) = record.steps(db, ep["id"])
    assert (step["decision"], step["refusal"], step["result"]) == ("refused", "risk_above_objective", "not_performed")
    assert (ws / "memo.txt").exists() and not (ws / "letter.txt").exists()           # nothing was done
    assert len(model_steps(gateway)) >= 1 and ep["reflex"] == 1                       # it fell back to the loop
    assert record.skill(db, skill_id)["live_failed"] == 1


def test_first_failed_predicate_escalates_with_trace(eligible):
    """An interface change: the place's own file is renamed (`index.txt` -> `contents.txt`). The skill still applies
    (its precondition holds), moves the file, and its check of the place fails: the reflex stops there, the failure is
    counted, and the deliberate loop takes the task from where it is, with the step in its history."""
    (db, path, ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    seen = []

    def finish(messages):
        seen.append(messages)
        return [call("finish", summary="moved")]
    task_id, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, layout=VARIANT,
                                      turns=[finish])
    ep = record.episode(db, action["episode"])
    (step,) = record.steps(db, ep["id"])
    assert (step["result"], step["verdict"], step["failed"]) == ("performed", "fail", [2])
    assert step["predicates"][2] == {"p": "file_exists", "path": "index.txt"}
    assert step["recovery"] is None                                                  # no ladder inside a reflex
    assert model_steps(gateway) and seen                                          # the model took the task over
    (stopped,) = [d for k, d in events(db, task_id) if k == "stage" and d.get("phase") == "reflex"]
    assert (stopped["stopped"], stopped["step"]) == ("fail", 1)
    row = record.skill(db, skill_id)
    assert (row["state"], row["live_failed"], row["live_streak_failed"]) == ("active", 1, 1)
    assert ep["reflex"] == 1 and ep["skill_id"] == skill_id


def test_an_interface_change_is_reinduced_as_a_superseding_version(eligible):
    (db, path, ws, clock), first, _ = eligible
    skills.promote(db, first, clock())
    rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, layout=VARIANT,
           turns=[[call("finish", summary="moved")]])                                 # the reflex fails here
    # the place as it is now: three tasks the deliberate loop carries (run without skills, as the evaluator's
    # no_skills arm runs them, so the old version meets one failure only); the scripted model checks contents.txt
    for src, dst in NAMES[3:6]:
        _t, action, gateway = rename(db, path, ws, src, dst, clock=clock, layout=VARIANT, check="contents.txt",
                                     policy=Policy(skills=False))
        assert action["outcome"] == "verified" and len(model_steps(gateway)) == 2
    old = record.skill(db, first)
    out = skills.induce(db, old["intent_class"], old["env_class"], clock(), config.NervousConfig())
    assert out["word"] == "induced" and out["version"] == 2
    newer = record.skill(db, out["skill"])
    assert newer["lineage"] == old["lineage"]
    assert {"p": "file_exists", "path": "index.txt"} not in newer["body"]["steps"][0]["expect"]
    assert tried_and_settled(db, path, newer["id"], clock)["state"] == "eligible"
    assert skills.promote(db, newer["id"], clock()) == {"active": newer["id"], "superseded": first}
    assert (record.skill(db, first)["state"], record.skill(db, first)["reason"]) == \
        ("superseded", "superseded_by_version")
    _t, action, gateway = rename(db, path, ws, "x.txt", "y.txt", clock=clock, layout=VARIANT, turns=[])
    assert action["outcome"] == "verified" and model_steps(gateway) == []
    assert record.episode(db, action["episode"])["skill_id"] == newer["id"]


def _active(db, row, roles, clock):
    """An active skill of its own lineage whose steps have `roles` (a test of the tool cap)."""
    body = dict(row["body"])
    step = body["steps"][0]
    body["steps"] = [dict(step, target={"role": r, "name": "{p1}"} if r == "file" else None) for r in roles]
    body["pre"] = [{"p": "exists", "target": {"role": "file", "name": "{p1}"}}]
    body["intent_class"] = intent.intent_class("files", body["verbs"], roles)
    skill_id = skills.propose(db, body, clock())
    record.move_skill(db, skill_id, "proposed", "eligible", "trials_passed", clock())
    return skill_id


def test_skill_tools_cap_at_eight_and_offer_eligible_only_on_trial(eligible, tmp_path):
    (db, path, ws, clock), first, _ = eligible
    row = record.skill(db, first)
    shapes = [["file"] * n + ["none"] * m for n in (1, 2, 3) for m in (1, 2, 3, 4)][:10]
    made = [_active(db, row, roles, clock) for roles in shapes]
    for skill_id in made[:9]:
        skills.promote(db, skill_id, clock())
    from nervous_skillkit import lay_out
    from neuroscifi.nervous.environments import Environment
    lay_out(ws, {"index.txt": "the index\n"}, "memo.txt")
    env = Environment("files", "files:x", "home", "x", root=str(ws))
    percept = cli_level.CliProvider({}).perceive(env)
    stand_in = SimpleNamespace(db=db, env=env, percept=percept, plan=plan("memo.txt", "letter.txt"), tried=set(),
                               objective="Rename memo.txt to letter.txt",
                               s=SimpleNamespace(policy=DEFAULT, trial_in_use=False), veto=lambda: None)
    offered = reflex.tools(stand_in)
    assert len(offered) == channels.MAX_SKILLS and all(isinstance(t, Tool) for t in offered)
    assert all(t.name.startswith("skill_") and t.permission == channels.PERMISSION for t in offered)
    assert all("verified uses" in t.description for t in offered)
    channels.registry(stand_in, hooks=None, skills=offered)                          # the registry takes them
    eligible_one = made[9]
    assert record.skill(db, eligible_one)["state"] == "eligible"
    assert eligible_one not in {f[0]["id"] for f in skills.matching(db, "files", percept, stand_in.plan)}
    stand_in.s.trial_in_use = True
    assert eligible_one in {f[0]["id"] for f in skills.matching(db, "files", percept, stand_in.plan,
                                                                  states=("active", "eligible"))}
    assert len(reflex.tools(stand_in)) == channels.MAX_SKILLS
    stand_in.s.policy = Policy(skills=False)
    assert reflex.tools(stand_in) == []


def test_the_model_may_call_a_skill_tool_when_reflexes_are_off(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    with record.transaction(db):
        config.write_row(db, config.NervousConfig(reflexes=False), clock(), by="owner_cli")
    lineage = record.skill(db, skill_id)["lineage"]
    task_id, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock,
                                      turns=[[call(f"skill_{lineage}")], [call("finish", summary="done")]])
    offered = [t["function"]["name"] for t in model_steps(gateway)[0]["tools"]]
    assert f"skill_{lineage}" in offered
    # the skill's steps and its check of the goal end the task inside that one round: the finish turn is never asked
    assert action["outcome"] == "verified" and len(model_steps(gateway)) == 1
    assert (ws / "letter.txt").exists() and not (ws / "memo.txt").exists()
    ep = record.episode(db, action["episode"])
    assert (ep["reflex"], ep["skill_id"]) == (1, skill_id)
    assert record.skill(db, skill_id)["live_passed"] == 1
