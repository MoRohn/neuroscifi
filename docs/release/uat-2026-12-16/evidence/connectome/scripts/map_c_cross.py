"""Connectome map, helper C: cross-cutting mechanisms on ONE scratch individual made by `nsf setup` (scratch HOME).
No model, no network: a scripted stand-in records every messages list it receives.
Usage: python map_c_cross.py <individual.sqlite> <out json> <prompts txt>
Steps: switches as set up; talk turns (interests said); owner assertion (accepted knowledge) and a project tag; owner
monitor as a positive control; curiosity.rank / autonomy.goals / candidates / idle; internal_state + background gate
under a critical sample; self_description's executive_now; time words in the talk prompts."""
import json, re, shutil, sys, time
from pathlib import Path
from types import SimpleNamespace

from neuroscifi.instance import store

src, out_path, prompts_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
p = src.parent / "map_c.sqlite"
shutil.copy(src, p)
db = store.open(p) if hasattr(store, "open") else store.connect(p)
now = time.time()
R = {}


class StandIn:
    """Scripted stand-in model: records every messages list; never contacts anything."""
    def __init__(self): self.seen = []
    def chat(self, messages, **kw):
        self.seen.append(("chat", messages)); return SimpleNamespace(text="That sounds lovely. What got you into it?")
    def structured(self, messages, schema, name=None, **kw):
        self.seen.append(("structured", messages)); return ({"r": "casual few"}, [])


# ---- switches as setup left them
from neuroscifi.foresight import config as fcfg
from neuroscifi.learning import config as lcfg
from neuroscifi.sleep import config as scfg
from neuroscifi.webcortex import state as wstate, curiosity, autonomy, knowledge, projects, scheduler
from neuroscifi import internal_state
cfg = store.config(db)
R["switches"] = {"foresight_mode": fcfg.mode(db), "learning_mode": lcfg.load(db).config.mode,
                 "sleep_enabled": scfg.load(db).config.enabled, "mcs_observe": cfg.mcs_observe,
                 "mcs_plasticity": cfg.mcs_plasticity, "executive_rule": cfg.executive_rule,
                 "predictive_regulation": cfg.predictive_regulation,
                 "internal_state_history": cfg.internal_state_history, "autonomy_enabled": autonomy.enabled(db),
                 "learning_progress_on": curiosity.learning_progress_on(db),
                 "epochs": db.execute("SELECT count(*) FROM epochs").fetchone()[0]}

# ---- (4) what the person said they care about
from neuroscifi.dialogue import turn
g = StandIn()
talk = []
for k, said in enumerate(["I love sourdough baking, I bake every weekend.", "I care a lot about Rust async."]):
    talk.append(turn.answer(db, said, now - 3 * 86400 + k * 60, gateway=g))
g2 = StandIn()      # a later turn, three days on: does the prompt know the date, hour or the gap since last talk?
talk.append(turn.answer(db, "Back again. Anything new on my interests?", now, gateway=g2))
R["talk"] = [{k: (t or {}).get(k) for k in ("kind", "situation", "look_up", "thread")} for t in talk]
R["dialogue_turns_rows"] = db.execute("SELECT count(*) FROM dialogue_turns").fetchone()[0]
fact = knowledge.assert_fact(db, "Tokio is the most used Rust async runtime", now, project=None)
fact2 = knowledge.assert_fact(db, "A sourdough starter needs feeding every 12 hours at room temperature", now,
                              project="bread")
with store.write(db):
    projects.remember(db, "console", now, project="bread")
R["asserted"] = [{k: f.get(k) for k in ("id", "status", "provenance", "key")} if isinstance(f, dict) else str(f)
                 for f in (fact, fact2)]
R["web_projects"] = db.execute("SELECT kind, ref, project FROM web_projects").fetchall()


def topics(now_):
    rank = curiosity.rank(db, now_, limit=10)
    cands = autonomy.candidates(db, now_)
    return {"goals": autonomy.goals(db, now_),
            "curiosity_rank": [{"kind": c["kind"], "target": c["target"].get("statement") or c["target"].get("key"),
                                "excluded": c.get("excluded"), "reason": c["reason"][:120]} for c in rank],
            "chosen": [{"kind": c["kind"], "objective": c["objective"], "owner": c["owner"],
                        "goal_signal": c["signals"].get("goal"), "priority": c["priority"]} for c in cands["chosen"]],
            "refused": [{"kind": c["kind"], "statement": c["statement"][:80], "reason": c["reason"][:120]}
                        for c in cands["refused"]]}


R["topics_after_talk_and_assertions"] = topics(now)
# positive control: an owner monitor (explicit), to show goals() reads only monitors and owner research
try:
    scheduler.monitor_add(db, "sourdough hydration ratios", now, interval=86400, authorized_by="owner")
    R["monitor_added"] = True
except Exception as e:     # noqa: BLE001
    R["monitor_added"] = f"{type(e).__name__}: {e}"[:200]
R["topics_with_owner_monitor"] = topics(now + 1)
try:
    idle = autonomy.idle(db, now + 2, worker="map_c")
    R["autonomy_idle"] = {k: idle.get(k) for k in ("action", "reason", "objective", "task_id", "key")}
    row = db.execute("SELECT objective, origin, status FROM web_tasks WHERE origin='curiosity' ORDER BY rowid DESC "
                     "LIMIT 1").fetchone()
    R["autonomy_idle_task"] = row
except Exception as e:      # noqa: BLE001
    R["autonomy_idle"] = f"{type(e).__name__}: {e}"[:300]

# ---- (6) internal state, resource pressure
from neuroscifi.resources import policy as rpolicy
snap = internal_state.snapshot(db, str(p), now, staleness=False)
R["internal_state_fields"] = sorted(snap.get("fields", snap).keys()) if isinstance(snap, dict) else str(type(snap))
R["internal_state_history_enabled"] = internal_state.enabled(db)
R["gate_normal"] = {k: v for k, v in rpolicy.background_gate(str(p), sample={"level": "normal", "reasons": []},
                                                              audio=False, record=False).items() if k != "audio"}
R["gate_critical"] = {k: v for k, v in rpolicy.background_gate(
    str(p), sample={"level": "critical", "reasons": ["MemAvailable 2%"]}, audio=False, record=False).items()
    if k != "audio"}
R["predictive_on"] = rpolicy.predictive_on(str(p))

# ---- (2) the executive as a person's surface reaches it: the self-description (voice/Pocket owner "what are you doing")
from neuroscifi import self_description
rec = self_description.build(db, str(p), now, scope="owner")
R["self_description_executive_now"] = (rec.get("decisions") or {}).get("executive_now")
R["self_description_short"] = self_description.short(rec)[:8]

# ---- (7) prompts: save trimmed, scan for time words
lines = []
for tag_, gw in (("turns 1-2 (day 0)", g), ("turn 3 (3 days later)", g2)):
    for kind, msgs in gw.seen:
        lines.append(f"===== {tag_} {kind}")
        for m in msgs:
            lines.append(f"--- {m.get('role')}: {str(m.get('content'))[:1500]}")
text = "\n".join(lines)
prompts_path.write_text(text[:60000])
last_chat = [m for k, m in g2.seen if k == "chat"]
joined = "\n".join(str(m.get("content")) for m in (last_chat[-1] if last_chat else []))
R["turn3_prompt_scan"] = {
    "year": str(time.gmtime(now).tm_year) in joined, "weekday_or_month": bool(re.search(
        r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|December)\b", joined)),
    "clock_time": bool(re.search(r"\b\d{1,2}:\d{2}\b", joined)), "days_ago": re.findall(r"\b\d+ days ago|yesterday|earlier today", joined),
    "sourdough": "sourdough" in joined.lower(), "rust": "rust" in joined.lower(), "tokio": "tokio" in joined.lower()}
# turn 4: words overlap an earlier turn and an accepted item: does recall (and its "N days ago") reach the prompt?
g3 = StandIn()
R["turn4"] = (turn.answer(db, "My sourdough came out flat again, and Tokio keeps confusing me.", now + 5, gateway=g3)
              or {}).get("kind")
c4 = [m for k, m in g3.seen if k == "chat"]
j4 = "\n".join(str(m.get("content")) for m in (c4[-1] if c4 else []))
R["turn4_prompt_lines"] = [l[:200] for l in j4.splitlines() if "they said" in l or "you hold" in l or "Things" in l]
db.close()
out_path.write_text(json.dumps(R, indent=1, default=str))
print(json.dumps(R, default=str)[:5000])
