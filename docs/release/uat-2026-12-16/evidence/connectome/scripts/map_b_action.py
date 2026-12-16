"""Connectome map, helper B: action-side information flows on ONE scratch individual (made by `nsf setup --without
...`), through the product's real entry points, with scripted stand-in models. No model server, no network: every
non-unix socket connect raises. Usage: python map_b_action.py <individual.sqlite> <raw dir>
Entry points: console server._web_submit (talk via dialogue/turn.answer with turn._gateway -> stand-in; actions via
orchestrator.submit), scheduler.claim_next + orchestrator.run -> nervous.runner.run (loop.gateway_for -> stand-in,
the way tests/nervous/test_end_to_end.py does), `nsf nervous grant|promote` (cli.main), whatchanged.build,
resume.answer, console _web_resume_offer and _pending, consolidate.run_pass, sleep cycle.advance on a copy."""
import json
import re
import shutil
import socket
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, "/home/rohn/neuroscifi/.claude/worktrees/uat/tests/nervous")

# ---- hard guard: no network at all (unix sockets only) ----
_connect = socket.socket.connect


def _guard(self, addr):
    if self.family != socket.AF_UNIX:
        raise OSError(f"map_b guard: network connect refused {addr!r}")
    return _connect(self, addr)


socket.socket.connect = _guard

from nervous_loopkit import Clock, Scripted, Services, act, call, handle  # noqa: E402  (product's own test fakes)
from neuroscifi import cli  # noqa: E402
from neuroscifi.console import server  # noqa: E402
from neuroscifi.dialogue import turn  # noqa: E402
from neuroscifi.inference import gateway as igw  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import authority, config as ncfg, consolidate, loop, record, skills  # noqa: E402
from neuroscifi.webcortex import knowledge, orchestrator, resume, scheduler, state, whatchanged  # noqa: E402

DB = Path(sys.argv[1])
RAW = Path(sys.argv[2])
RAW.mkdir(parents=True, exist_ok=True)
HB = DB.parent
R = {"prompts": {}}
PROMPTS = {}

# no product path may build a real gateway in this run
igw.Gateway.from_db = classmethod(lambda cls, *a, **k: (_ for _ in ()).throw(RuntimeError("map_b: real gateway asked")))


class Res:
    def __init__(self, text):
        self.text, self.tool_calls, self.model, self.prompt_tokens, self.completion_tokens = text, [], "standin", 1, 1


class TalkStandIn:
    """Answer model for conversation: records every messages list; never contacts anything."""

    def __init__(self, reply="Noted."):
        self.calls, self.reply = [], reply

    def chat(self, messages, **kw):
        self.calls.append({"kind": "chat", "purpose": kw.get("purpose"), "messages": list(messages)})
        return Res(self.reply)

    def structured(self, messages, schema, name=None, **kw):
        self.calls.append({"kind": "structured", "purpose": kw.get("purpose"), "name": name, "messages": list(messages)})
        return ({"r": "casual few"}, None)


TALK = {"g": None}
turn._gateway = lambda db: TALK["g"]          # the one seam turn.answer reads the answer model from
NERV = {"g": None}
loop.gateway_for = lambda db, db_path, task_id: NERV["g"]   # as tests/nervous/test_end_to_end.py


def flat(messages):
    return "\n".join(f"[{m.get('role')}] {m.get('content')}" for m in messages)


def probe(text):
    """What context a prompt carries (case-insensitive word checks)."""
    t = text.lower()
    lt = time.localtime(NOW)
    return {"date_iso": time.strftime("%Y-%m-%d", lt) in text, "year": str(lt.tm_year) in text,
            "weekday": time.strftime("%A", lt).lower() in t, "month": time.strftime("%B", lt).lower() in t,
            "hour_hh:mm": bool(re.search(r"\b\d{1,2}:\d{2}\b", text)), "ago/since": bool(re.search(r"\b(ago|since|yesterday|hours?)\b", t)),
            "name_Dana": "dana" in t, "sister_Mira": "mira" in t, "short_answers": "short answers" in t,
            "photos_untouched": "photos" in t, "notes.txt": "notes.txt" in t, "hello": "hello" in t,
            "knowledge_fact": "utf-8" in t, "missing.txt": "missing.txt" in t, "failed/refused": bool(re.search(r"fail|refus|not found|could not", t))}


def keep(key, messages, extra=None):
    text = flat(messages)
    PROMPTS[key] = text
    R["prompts"][key] = {"chars": len(text), "probe": probe(text)} | (extra or {})
    return text


con = types.SimpleNamespace
db = store.connect(DB)
NOW = time.time()
H = 3600.0


def c(at):
    return con(db=db, now=at)


def talk(text, at, key):
    TALK["g"] = TalkStandIn()
    out = server._web_submit(c(at), (), {}, {"objective": text})
    g = TALK["g"]
    chats = [x for x in g.calls if x["kind"] == "chat"]
    if chats:
        keep(key, chats[0]["messages"], {"said": text, "kind": out.get("kind"), "calls": [x["purpose"] for x in g.calls]})
    else:
        R["prompts"][key] = {"said": text, "kind": out.get("kind"), "no_model_chat": True, "calls": [x["purpose"] for x in g.calls]}
    return out


# ---------------- setup facts ----------------
R["setup"] = {"web_config": {k: getattr(state.get_config(db), k) for k in ("enabled", "kind_choice", "autonomous")},
              "nervous": {"inert": ncfg.load(db).inert, "promotion": ncfg.load(db).config.promotion,
                          "reflexes": ncfg.load(db).config.reflexes, "origins": list(ncfg.load(db).config.origins)},
              "dialogue_cfg": __import__("neuroscifi.dialogue.config", fromlist=["get"]).get(db)}

# ---------------- flow 1: talk before the action ----------------
T1 = NOW - 5 * H
said = ["My name is Dana.", "I prefer short answers.", "My sister is called Mira.", "Keep my photos folder untouched."]
R["talk_before"] = [{"said": s, "kind": (talk(s, T1 + 60 * i, f"talk_before_{i}") or {}).get("kind")} for i, s in enumerate(said)]
R["dialogue_rows"] = {"turns": db.execute("SELECT count(*) FROM dialogue_turns").fetchone()[0],
                      "evidence": db.execute("SELECT source, dimension, direction FROM dialogue_evidence").fetchall()}
# flow 6: an owner-asserted (accepted) knowledge item that bears on the coming action
kf = knowledge.assert_fact(db, "Notes in the owner's workspace are plain UTF-8 text files.", T1 + 600)
R["knowledge_fact"] = {k: kf.get(k) for k in ("id", "status")} if isinstance(kf, dict) else str(kf)

# grant the scratch folder through the real command
ws = HB / "workspace"
ws.mkdir(exist_ok=True)
(ws / "other.txt").write_text("other\n")
(ws / "old.txt").write_text("old\n")
cli.main(["nervous", "grant", "files", str(ws), "--up-to", "persistent", "--db", str(DB)])
db.commit()
R["grants"] = [{"id": g.id, "env": g.environment, "scope": g.scope_value, "risk_max": g.risk_max} for g in authority.load(db)]

clock = Clock(NOW - 3 * H)
services = Services(DB, clock)


def act_via_console(objective, model, key):
    """The console's submit, then what the scheduler's worker does (claim_next, orchestrator.run)."""
    clock.advance(60)
    task = server._web_submit(c(clock()), (), {}, {"objective": objective})
    out = {"submit_kind": task.get("kind"), "mode": task.get("mode"), "status": task.get("status"), "id": task.get("id")}
    if task.get("mode") != "act":
        R[key] = out | {"note": "not an action", "task": {k: task.get(k) for k in ("kind", "said")}}
        return None
    NERV["g"] = model
    claimed = scheduler.claim_next(db, services.holder, clock())
    res = orchestrator.run(db, claimed[0], services)
    t = state.task(db, task["id"])
    action = (t.get("result") or {}).get("action") or {}
    out |= {"final_status": t["status"], "outcome": action.get("outcome"), "reason": action.get("reason"),
            "episode": action.get("episode"), "answer": [a.get("text") for a in (t.get("result") or {}).get("answer") or []][:3],
            "purposes": [r["purpose"] for r in model.requests]}
    for i, r in enumerate(model.requests):
        keep(f"{key}_{i}_{r['purpose']}", r["messages"], {"tools": [t["function"]["name"] if "function" in t else t.get("name")
                                                                     for t in (r.get("tools") or [])][:12]})
    if action.get("episode"):
        ep = record.episode(db, action["episode"])
        out["episode_row"] = {k: ep.get(k) for k in ("outcome", "channel", "intent_class", "env_class", "reflex", "skill_id", "verbs")}
    R[key] = out
    return task["id"]


# ---------------- flow 1/2/6: the first action ----------------
CREATE = {"intentions": [{"verb": "create", "object": "notes.txt", "expect": [],
                          "parameters": {"path": "notes.txt", "text": "hello"}}],
          "goal": [{"p": "file_contains", "path": "notes.txt", "text": "hello"}]}
g1 = Scripted(CREATE, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="created")]])
a1 = act_via_console("Create a file notes.txt with the text hello in my workspace", g1, "action1")
R["action1_disk"] = (ws / "notes.txt").read_text() if (ws / "notes.txt").exists() else None
db.commit()
snap = HB / "after_action1.sqlite"
import sqlite3 as _sq
_b = _sq.connect(snap); db.backup(_b); _b.close()
_sdb = store.connect(snap)
_wc = server._web_submit(con(db=_sdb, now=clock() + 600), (), {}, {"objective": "What changed since we last looked?"})
_ro = server._web_resume_offer(con(db=_sdb, now=clock() + 610), (), {}, None)
R["what_changed_right_after_action1"] = {"kind": _wc.get("kind"), "task_is_action1": _wc.get("task_id") == a1,
                                         "sentence": (_wc.get("what_changed") or {}).get("sentence"),
                                         "card_effects": (_wc.get("card") or {}).get("completed_effects"),
                                         "resume_offer_kind": _ro.get("kind"), "resume_offer_task_is_action1": _ro.get("task_id") == a1}
_sdb.close()
snap.unlink()

# ---------------- flow 3: a refused and an impossible action, then a similar one ----------------
g2 = Scripted(CREATE)
a2 = act_via_console("Delete old.txt for good from my workspace", g2, "action2_refused_permanent")
MISSING = {"intentions": [{"verb": "organize", "object": "missing.txt", "expect": [],
                           "parameters": {"path": "missing.txt", "to": "found.txt"}}],
           "goal": [{"p": "moved", "from": "missing.txt", "to": "found.txt"}]}
g3 = Scripted(MISSING, [[call("finish", summary="nothing")]])
a3 = act_via_console("Rename missing.txt to found.txt in my workspace", g3, "action3_impossible")
WRONG = {"intentions": [{"verb": "create", "object": "report.txt", "expect": [],
                         "parameters": {"path": "report.txt", "text": "42"}}],
         "goal": [{"p": "file_contains", "path": "report.txt", "text": "forty-two"}]}
g3b = Scripted(WRONG, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="done")]])
a3b = act_via_console("Create report.txt with the text 42 in my workspace", g3b, "action3b_goal_failed")
OTHER = {"intentions": [{"verb": "organize", "object": "other.txt", "expect": [],
                         "parameters": {"path": "other.txt", "to": "found.txt"}}],
         "goal": [{"p": "moved", "from": "other.txt", "to": "found.txt"}]}
g4 = Scripted(OTHER, [lambda m: [act(0, "move", handle(m, "other.txt"))], [call("finish", summary="renamed")]])
a4 = act_via_console("Rename other.txt to found.txt in my workspace", g4, "action4_similar_after_failure")
g5 = Scripted(WRONG, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="done")]])
a5 = act_via_console("Create report2.txt with the text 42 in my workspace".replace("report2", "report"), g5, "action5_same_as_failed")
R["stored_failures"] = [dict(zip(("task", "outcome", "reason_or_fail", "channel"), r)) for r in db.execute(
    "SELECT e.task_id, e.outcome, t.status, e.channel FROM nervous_episodes e JOIN web_tasks t ON t.id=e.task_id ORDER BY e.started_at")]
R["tasks"] = [dict(zip(("id", "objective", "status", "mode"), r)) for r in db.execute(
    "SELECT id, objective, status, mode FROM web_tasks ORDER BY created_at")]
R["open_questions"] = [dict(zip(("id", "scope", "q"), (r[0], r[1], r[2][:200]))) for r in db.execute(
    "SELECT id, scope, question FROM pending WHERE resolved_at IS NULL")]

# ---------------- flow 2: what talk, what-changed and resume see ----------------
T2 = NOW
out = talk("What did you do today?", T2, "talk_after_what_did_you_do")
R["talk_after_reply_kind"] = out.get("kind") if out else None
out = talk("Did you make the notes file I asked for?", T2 + 120, "talk_after_notes_file")
R["talk_after_notes_kind"] = out.get("kind") if out else None
wc = server._web_submit(c(T2 + 200), (), {}, {"objective": "What changed since we last looked?"})
R["console_what_changed"] = {"kind": wc.get("kind"), "task_id": wc.get("task_id"),
                             "task_objective": state.task(db, wc["task_id"])["objective"] if wc.get("task_id") else None,
                             "card_effects": (wc.get("card") or {}).get("completed_effects"),
                             "what_changed_keys": sorted((wc.get("what_changed") or {}).keys()),
                             "sentence": (wc.get("what_changed") or {}).get("sentence"),
                             "candidates": [x.get("objective") for x in wc.get("candidates") or []],
                             "question": wc.get("question")}
R["whatchanged_build_action1"] = whatchanged.build(db, a1, T2 + 210) if a1 else None
ro = server._web_resume_offer(c(T2 + 220), (), {}, None)
R["console_resume_offer"] = {"kind": ro.get("kind"), "task_id": ro.get("task_id"),
                             "candidates": [x.get("objective") for x in ro.get("candidates") or []],
                             "question": ro.get("question"), "said": ro.get("said")}
R["resume_answer_action1"] = resume.answer(db, "resume", T2 + 230, task_id=a1, surface="console")

# ---------------- flow 4: skills (k verified tasks on a fixed layout, a pass, the owner's question, promote) ----------------
sk = HB / "skillspace"
sk.mkdir(exist_ok=True)
cli.main(["nervous", "grant", "files", str(sk), "--up-to", "persistent", "--db", str(DB)])
db.commit()


def lay(src):
    for ch in sk.iterdir():
        ch.unlink()
    (sk / "index.txt").write_text("the index\n")
    (sk / src).write_text(f"{src}\n")


def rename_plan(src, dst):
    return {"intentions": [{"verb": "organize", "object": src, "expect": [], "parameters": {"path": src, "to": dst}}],
            "goal": [{"p": "file_exists", "path": dst}, {"p": "file_absent", "path": src}]}


for k, (src, dst) in enumerate((("draft.txt", "final.txt"), ("todo.txt", "done.txt"), ("memo.txt", "letter.txt"))):
    lay(src)
    g = Scripted(rename_plan(src, dst), [lambda m, s=src: [act(0, "move", handle(m, s), None, [{"p": "file_exists", "path": "index.txt"}])],
                                         [call("finish", summary="done")]])
    act_via_console(f"Rename {src} to {dst} in my skillspace", g, f"skill_task_{k}")
clock.advance(600)
rp = consolidate.run_pass(db, clock(), consolidate.Budget(600), db_path=DB)
db.commit()
R["skill_pass"] = {"eligible": rp.get("eligible"), "promote": (rp.get("parts") or {}).get("promote"),
                   "ask": (rp.get("parts") or {}).get("ask"), "skipped": rp.get("skipped")}
R["skills_after_pass"] = [{k: s[k] for k in ("id", "state", "lineage")} for s in record.skills(db)]
R["skill_question_rows"] = [dict(zip(("id", "scope", "q"), (r[0], r[1], r[2][:240]))) for r in db.execute(
    "SELECT id, scope, question FROM pending WHERE scope LIKE 'web:action:nk_%' OR scope LIKE 'web:action:%' AND resolved_at IS NULL")]
pend = server._pending(c(clock()), (), {}, None)
R["console_pending_shows_skill_question"] = [p.get("question")[:200] for p in pend if str(p.get("scope", "")).startswith("web:action:nk")]
# Pocket: what its question list reads (a family phone sees its family's scopes only)
R["pocket_question_readers"] = "see part B (code reading)"
R["talk_after_skill_question"] = (talk("Anything you want to ask me?", clock() + 60, "talk_after_skill_question") or {}).get("kind")
import contextlib, io
_err, _out = io.StringIO(), io.StringIO()
_sid = record.skills(db)[0]["id"] if record.skills(db) else "none"
with contextlib.redirect_stderr(_err), contextlib.redirect_stdout(_out):
    try:
        _rc = cli.main(["nervous", "skills", "adopt", _sid, "--db", str(DB)])
    except SystemExit as e:
        _rc = f"SystemExit {e.code}"
R["question_command_named"] = {"argv": f"nsf nervous skills adopt {_sid}", "rc": _rc, "stderr": _err.getvalue()[-400:],
                               "state_after": record.skill(db, _sid)["state"] if record.skills(db) else None}
_qid = db.execute("SELECT id FROM pending WHERE scope=? AND resolved_at IS NULL", ("web:action:" + _sid,)).fetchone()
try:
    _ans = server._resolve(c(clock() + 90), [str(_qid[0])], {}, {"resolution": "yes", "confirm": True})
    R["console_answer_yes_to_skill_question"] = {"ok": True, "answer": str(_ans)[:300]}
except Exception as e:
    R["console_answer_yes_to_skill_question"] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:400]}
db.rollback() if db.in_transaction else None
R["skill_state_after_console_yes"] = record.skill(db, _sid)["state"] if record.skills(db) else None
promoted = None
for s in record.skills(db):
    if s["state"] == "eligible":
        db.commit()
        rc = cli.main(["nervous", "promote", s["id"], "--db", str(DB), "--json"])
        promoted = {"id": s["id"], "rc": rc}
db.commit()
R["promote"] = promoted
R["skills_after_promote"] = [{k: s[k] for k in ("id", "state")} for s in record.skills(db)]
lay("plan.txt")
g6 = Scripted(rename_plan("plan.txt", "goal.txt"), [])
act_via_console("Rename plan.txt to goal.txt in my skillspace", g6, "skill_task_after_promote")
R["skill_task_after_promote_disk"] = {"goal.txt": (sk / "goal.txt").exists(), "plan.txt": (sk / "plan.txt").exists()}

db.commit()
db.close()
(RAW / "map_b_prompts.txt").write_text("\n\n".join(
    f"===== {k} =====\n" + re.sub(r"(Rules \(code refuses.*?)(\n\nThe goal is)", r"[PLAN_SYSTEM rules/grammar elided]\2", v, flags=re.S)[:5000]
    for k, v in PROMPTS.items()))
(RAW / "map_b_flows.json").write_text(json.dumps(R, indent=1, default=str))
print(json.dumps({k: v for k, v in R.items() if k != "prompts"}, default=str)[:4000])


# ---------------- flow 5: Sleep (night) on a copy, against a twin copy without it ----------------
from neuroscifi.resources import policy  # noqa: E402
from neuroscifi.sleep import config as scfg, cycle, window  # noqa: E402
import neuroscifi.sleep.phases  # noqa: E402,F401  (registers the plan)

R5 = {"sleep_default_enabled": None}
twins = {}
for name in ("nosleep", "slept"):
    p = HB / f"twin_{name}.sqlite"
    shutil.copy(DB, p)
    twins[name] = p
policy.background_gate = lambda *a, **k: {"allowed": True, "reason": None, "why": None}   # as tests/sleep open_gate


def counts(d):
    return {t: d.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for (t,) in d.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


sd = store.connect(twins["slept"])
R5["sleep_default_enabled"] = scfg.load(sd).config.enabled
NIGHT = clock() + 6 * H
before = counts(sd)
scfg.save(sd, scfg.SleepConfig(enabled=True, timezone="UTC"), NIGHT - 60, by="owner:mapb")
opened = cycle.start_now(sd, NIGHT, by="owner:mapb")
R5["start_now"] = {k: opened.get(k) for k in ("action", "reason")}
outs = []
for n in range(80):
    try:
        o = cycle.advance(sd, NIGHT + 60 * n)
    except Exception as e:  # noqa: BLE001
        o = {"error": f"{type(e).__name__}: {e}"[:300]}
    outs.append({k: o.get(k) for k in ("action", "state", "reason", "error")})
    if o.get("state") in ("completed", "cancelled") or o.get("error"):
        break
R5["advance_last"] = outs[-3:]
R5["advance_n"] = len(outs)
after = counts(sd)
R5["rows_changed"] = {t: [before.get(t, 0), after[t]] for t in after if after[t] != before.get(t, 0)}
R5["steps"] = [dict(zip(("phase", "step", "state", "result"), (r[0], r[1], r[2], (r[3] or "")[:160]))) for r in sd.execute(
    "SELECT phase, step, state, result FROM sleep_steps ORDER BY rowid")]
R5["skills"] = [{k: s[k] for k in ("id", "state")} for s in record.skills(sd)]
R5["habits"] = sd.execute("SELECT dimension, situation, direction, state FROM dialogue_habits").fetchall()
R5["new_web_tasks"] = sd.execute("SELECT objective, origin, status, mode FROM web_tasks WHERE created_at>=?", (NIGHT - 60,)).fetchall()
sd.commit()
sd.close()

# the same later moment on both twins: a talk turn and a create task in the workspace
LATER = NIGHT + 10 * H
for name, p in twins.items():
    db = store.connect(p)
    services = Services(p, clock)
    TALK["g"] = TalkStandIn()
    server._web_submit(con(db=db, now=LATER), (), {}, {"objective": "What did you do while I was away?"})
    chats = [x for x in TALK["g"].calls if x["kind"] == "chat"]
    if chats:
        keep(f"sleep_{name}_talk", chats[0]["messages"])
    clock.t = LATER + 60
    g = Scripted({"intentions": [{"verb": "create", "object": "later.txt", "expect": [],
                                  "parameters": {"path": "later.txt", "text": "later"}}],
                  "goal": [{"p": "file_contains", "path": "later.txt", "text": "later"}]},
                 [[act(0, "write", None, {"param": "text"})], [call("finish", summary="ok")]])
    (ws / "later.txt").unlink(missing_ok=True)
    act_via_console("Create later.txt with the text later in my workspace", g, f"sleep_{name}_action")
    db.commit()
    db.close()
import difflib  # noqa: E402
for part in ("talk", "action_0_nervous_plan", "action_1_nervous_step"):
    a, b = PROMPTS.get(f"sleep_nosleep_{part}", ""), PROMPTS.get(f"sleep_slept_{part}", "")
    R5[f"diff_{part}"] = [l[:300] for l in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
                          if l[:1] in "+-" and not l.startswith(("+++", "---"))][:20]
R["flow5_sleep"] = R5
for p in twins.values():
    p.unlink()
(RAW / "map_b_prompts.txt").write_text("\n\n".join(
    f"===== {k} =====\n" + re.sub(r"(Rules \(code refuses.*?)(\n\nThe goal is)", r"[PLAN_SYSTEM rules/grammar elided]\2", v, flags=re.S)[:5000]
    for k, v in PROMPTS.items()))
(RAW / "map_b_flows.json").write_text(json.dumps(R, indent=1, default=str))
print(json.dumps(R5, default=str)[:5000])
