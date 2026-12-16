"""E1 mechanisms by execution on SCRATCH copies of the freshly set-up individual. No model, no network.
Usage: python e1_mech_exec.py <scratch dir holding individual.sqlite> <out json>
(a) nervous regulation: defaults, inert without a grant, then (grant + staged record) the background pass with Sleep off
    writes LIVE settings (no shadow). (b) dialogue: the no-model gate, then a stand-in gateway: the system prompt with and
    without a habit adopted by consolidate(gateway=None). (c)/(d) curiosity/autonomy/strategies/calibration on the copy."""
import json, shutil, sys, time, uuid
from pathlib import Path

sys.path.insert(0, "/home/rohn/neuroscifi/.claude/worktrees/uat/tests/nervous")
from neuroscifi.instance import store

src_dir, out_path = Path(sys.argv[1]), Path(sys.argv[2])
DAY = 86400.0
R = {}


def copy(name):
    p = src_dir / f"{name}.sqlite"
    shutil.copy(src_dir / "individual.sqlite", p)
    return store.connect(p) if hasattr(store, "connect") else store.open_db(p), p


def opendb(name):
    p = src_dir / f"{name}.sqlite"
    shutil.copy(src_dir / "individual.sqlite", p)
    import sqlite3
    for fn in ("open", "connect", "open_db"):
        if hasattr(store, fn):
            try:
                return getattr(store, fn)(p), p
            except TypeError:
                pass
    raise SystemExit("no opener")


# ---------------- (a) nervous regulation ----------------
from neuroscifi.nervous import config as ncfg, consolidate, grants, regulation, record
from neuroscifi.sleep import config as scfg
db, p = opendb("a_reg")
now = time.time()
L = ncfg.load(db)
a = {"stored_nervous_row": db.execute("SELECT count(*) FROM meta WHERE key LIKE 'nervous%'").fetchone()[0],
     "regulation_frozen": L.config.regulation_frozen, "set_by": L.set_by, "promotion": L.config.promotion,
     "reflexes": L.config.reflexes, "exploration_share": L.config.exploration_share,
     "sleep_enabled": scfg.load(db).config.enabled, "grants": db.execute("SELECT count(*) FROM nervous_grants").fetchone()[0],
     "why_not": consolidate.why_not(db, now),
     "background_pass_fresh": consolidate.background_pass(db, now),
     "regulation_step_fresh": regulation.step(db, now)["word"]}
# stage: one files grant, 25 under-observed route pairs, 40 verified episodes (the test kit's own shapes)
import nervous_rowkit as rk
ws = src_dir / "ws"; ws.mkdir(exist_ok=True)
grants.grant(db, {"environment": "files", "scope_value": str(ws), "risk_max": "persistent"}, now - 3 * DAY, by="owner_cli")
gid = db.execute("SELECT id FROM nervous_grants LIMIT 1").fetchone()[0]
at = now - 2 * DAY
with store.write(db):
    for k in range(25):
        db.execute("INSERT INTO nervous_routes(env_class, environment, verb, level, device, s, f, n, latency_ms, tokens, "
                   "updated_at) VALUES(?, 'files', 'create', 'cli', 'home', 1, 0, 1, 40, 0, ?)", (f"{k + 1:016x}", at))
for i in range(40):
    tid, eid, when = str(uuid.uuid4()), f"ne_{i + 1:032x}", at + 60 * i
    rk.task(db, tid, at=when)
    with store.write(db):
        db.execute("INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
                   "objective_digest, ceiling, initial_digest, final_digest, outcome, channel, reflex, skill_id, steps, "
                   "model_calls, tokens, seconds, started_at, finished_at) VALUES(?, ?, 'task', 'home', 'files', ?, ?, ?, ?, "
                   "'persistent', ?, ?, 'verified', 'independent', 0, NULL, 2, 1, 900, 10, ?, ?)",
                   (eid, tid, rk.ENV_CLASS, rk.INTENT_CLASS, json.dumps(["create"]), rk.digest("0"), rk.digest("a"),
                    rk.digest("b"), when, when + 10))
    for s in (1, 2):
        rk.step(db, eid, s, at=when + s, grant_id=gid)
before = ncfg.load(db)
bp = consolidate.background_pass(db, now, db_path=p)
after = ncfg.load(db)
a["staged"] = {"why_not": consolidate.why_not(db, now), "sleep_enabled": scfg.load(db).config.enabled,
               "exploration_share_before": before.config.exploration_share, "set_by_before": before.set_by,
               "background_pass_ran": bp.get("ran"), "pass_regulation_word": (bp.get("record") or {}).get("regulation"),
               "pass_parts": sorted(((bp.get("record") or {}).get("parts") or {}).keys()),
               "exploration_share_after": after.config.exploration_share, "set_by_after": after.set_by,
               "policies": [{k: r[k] for k in ("field", "before", "after", "state", "by", "guard")} for r in record.policies(db)]}
R["a_regulation"] = a
db.close()

# ---------------- (b) dialogue style learning ----------------
from neuroscifi.dialogue import config as dcfg, learn, store as dstore, turn, compose
from neuroscifi.inference import config as icfg
db, p = opendb("b_dialogue")
now = time.time()
ic = icfg.get_config(db)
b = {"dialogue_config": dcfg.get(db), "model_configured": bool(ic.configured), "model_reasoning": bool(ic.reasoning),
     "available": turn.available(db), "answer_without_model": turn.answer(db, "I had a long day at work today.", now)}


class Res:
    def __init__(self, text): self.text = text


class StandIn:
    """Scripted stand-in for the answer model: records the messages; never contacts anything."""
    def __init__(self): self.systems = []
    def chat(self, messages, **kw):
        self.systems.append("\n".join(m["content"] for m in messages if m.get("role") == "system"))
        return Res("That sounds tiring. What made it long?")
    def structured(self, messages, schema, name=None, **kw):
        return ({"r": "casual few"}, None)


def reply(text, t):
    g = StandIn()
    out = turn.answer(db, text, t, gateway=g)
    return g.systems[0] if g.systems else None, out


sys0, out0 = reply("I had a long day at work today, honestly.", now)
b["turn1_evidence_rows"] = db.execute("SELECT source, dimension, direction FROM dialogue_evidence").fetchall()
# what consolidation adopts from 'feedback' evidence over 6 separate conversations (no model: no replay)
with store.write(db):
    for k in range(6):
        th = "dh_" + uuid.uuid4().hex
        dstore.add_evidence(db, person=dstore.OWNER, dimension="length", direction=-1, scope="thread", situation="casual",
                            source="feedback", weight=1.0, now=now - (6 - k) * 2 * DAY, thread=th)
c = learn.consolidate(db, now + 1, gateway=None)
b["consolidate_no_model"] = c
b["habits"] = db.execute("SELECT dimension, situation, direction, state FROM dialogue_habits").fetchall()
sys1, out1 = reply("Another long day at work, honestly.", now + 7 * DAY)
import difflib
b["system_prompt_diff"] = [l for l in difflib.unified_diff((sys0 or "").splitlines(), (sys1 or "").splitlines(), lineterm="", n=0)
                           if l[:1] in "+-" and not l.startswith(("+++", "---"))]
b["habit_line_in_prompt"] = bool(sys1 and "Length: shorter" in sys1) and not (sys0 and "Length: shorter" in sys0)
b["reply_style_detail"] = (out1 or {}).get("detail", {}).get("style") if isinstance(out1, dict) else None
b["reply_keys"] = sorted(out1) if isinstance(out1, dict) else out1
R["b_dialogue"] = b
db.close()

# ---------------- (c)/(d) curiosity, autonomy, strategies, calibration ----------------
from neuroscifi.webcortex import state as wstate, curiosity, autonomy, strategies, evolution
db, p = opendb("c_web")
now = time.time()
cfg = wstate.get_config(db)
c = {k: getattr(cfg, k) for k in ("autonomous", "curiosity_learning_progress", "kind_choice", "strategy_selection",
                                  "calibrated_forecasts", "enabled")}
c["autonomy_record"] = db.execute("SELECT value FROM meta WHERE key='webcortex.autonomy'").fetchone()[0]
c["learning_progress_on"] = curiosity.learning_progress_on(db)
c["curiosity_rank_fresh"] = curiosity.rank(db, now, limit=10)
try:
    cands = autonomy.candidates(db, now)
    c["autonomy_candidates_fresh"] = {k: (len(v) if isinstance(v, list) else v) for k, v in cands.items()}
except Exception as e:
    c["autonomy_candidates_fresh"] = f"error {type(e).__name__}: {e}"
c["strategies_active"] = strategies.active(db)
c["improvement_ledger_rows"] = db.execute("SELECT count(*) FROM improvement_ledger").fetchone()[0]
rc = evolution.recalibrations(db)
c["recalibrations"] = {k: {kk: v.get(kk) for kk in ("n", "used", "minimum", "applied")} for k, v in rc.items()}
c["research_policy"] = evolution.research_policy(db)
c["futility_no_feedback"] = curiosity._futility(db, "k:test")
with store.write(db):
    for i in range(3):
        db.execute("INSERT INTO web_feedback(task_id, knowledge_id, key, effect, info_gain, detail, created_at) "
                   "VALUES(NULL, NULL, 'k:test', 'unchanged', 0.0, '{}', ?)", (now - 100 + i,))
c["futility_after_3_unchanged"] = curiosity._futility(db, "k:test")
R["c_d_web"] = c
db.close()

out_path.write_text(json.dumps(R, indent=1, default=str))
print(json.dumps(R, default=str)[:6000])
