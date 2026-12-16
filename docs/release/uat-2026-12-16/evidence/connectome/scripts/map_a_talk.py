"""Connectome map, helper A: information flows into and out of conversation, on ONE scratch individual.
No model, no network: a scripted stand-in (StandIn) answers every model call and records every prompt; research runs
against FixtureWeb + CorpusProvider (the tests' own offline web). Clock: T0 = 1_800_000_000 (2027-01-15 08:00 UTC,
a Friday), injected through the console's clock list, turn.answer's `now`, the voice Bridge's clock, the research
services' clock, and (Pocket's talked_reply reads time.time()) a module-local time proxy on pocket.server.
Usage (with map_a_env.sh sourced): python map_a_talk.py <raw dir>"""
import json
import re
import sys
import time as _time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path("/home/rohn/neuroscifi/.claude/worktrees/uat")
for d in (ROOT / "tests", ROOT / "tests/console", ROOT / "tests/dialogue"):
    sys.path.insert(0, str(d))

from neuroscifi.instance import store                                  # noqa: E402
from neuroscifi.inference import config as iconfig                     # noqa: E402
from neuroscifi.inference.gateway import InferenceError                # noqa: E402
from neuroscifi.dialogue import turn, store as dstore, compose         # noqa: E402
from neuroscifi.webcortex import orchestrator, state, kind_choice, knowledge, services as svc_mod  # noqa: E402
from neuroscifi.webcortex.fixtureweb import FixtureWeb                 # noqa: E402
from neuroscifi.webcortex.providers.corpus import CorpusProvider       # noqa: E402
from neuroscifi import pocket                                          # noqa: E402
import neuroscifi.pocket.server as pserver                             # noqa: E402
from neuroscifi.voice.bridge import Bridge, Principal                  # noqa: E402
from test_console_web import start_console, stop_console               # noqa: E402

RAW = Path(sys.argv[1])
T0 = 1_800_000_000.0
H = 3600.0
OUT, CALLS = {}, []
LABEL = ["-"]


class Cfg:
    """The individual's own inference config, said to be configured with reasoning on (the stand-in's only claim)."""
    def __init__(self, real):
        self._real = real

    def __getattr__(self, n):
        return {"reasoning": True, "configured": True, "remote_private_memory": False,
                "background_priority": 0}.get(n, getattr(self._real, n))


class StandIn:
    """Scripted stand-in for every model: records each messages list; never contacts anything."""
    def __init__(self, cfg):
        self.cfg = cfg

    def locality(self):
        return ("loopback", "stand-in")

    def _rec(self, kind, messages, kw):
        CALLS.append({"label": LABEL[0], "kind": kind, "purpose": kw.get("purpose"), "name": kw.get("name"),
                      "messages": [{"role": m.get("role"), "content": m.get("content")} for m in messages]})

    def chat(self, messages, **kw):
        self._rec("chat", messages, kw)
        if kw.get("purpose") == "research_kind":
            return SimpleNamespace(text="{}", results=[])          # unusable: the rules' choice (kind_choice._usable)
        return SimpleNamespace(text="Okay, noted.", results=[])

    def structured(self, messages, schema, name=None, **kw):
        self._rec("structured", messages, kw | {"name": name})
        if name == "nsf_dialogue_read":
            return {"r": "casual few"}, []
        if name == "nsf_answer":
            ev = messages[-1]["content"].split("<evidence>\n")[1].split("\n</evidence>")[0]
            c = json.loads(ev)["claims"][0]
            return {"sentences": [{"claims": [c["id"]], "text": c["text"]}], "gaps": []}, []
        if name == "nsf_critique":
            return {"issues": [], "gaps": []}, []
        raise InferenceError("unavailable", "stand-in: no scripted answer for " + str(name))


def counts(db):
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {n: db.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}


def diff(a, b):
    return {k: b[k] - a.get(k, 0) for k in b if b[k] != a.get(k, 0)}


def last_talk_prompt():
    """The system text (CHARACTER trimmed) + the rest of the conversation messages of the last 'conversation' call."""
    for c in reversed(CALLS):
        if c["purpose"] == "conversation":
            ms = c["messages"]
            sys_i = max(i for i, m in enumerate(ms) if m["role"] == "system")
            return {"label": c["label"], "system": ms[sys_i]["content"], "after": ms[sys_i + 1:]}
    return None


def trim_system(s):
    head = compose.CHARACTER.format(name=turn.NAME)
    return s.replace(head, "<CHARACTER(name=Neuro)>")


# ------------------------------------------------------------------ the one individual
import os                                                                 # noqa: E402
data = Path(os.environ["XDG_DATA_HOME"]) / "neuroscifi"
data.mkdir(parents=True, exist_ok=True)
path = data / "individual.sqlite"
if path.exists():
    for p in data.glob("individual.sqlite*"):
        p.unlink()
db = store.create(path, T0)
state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, T0)
cfg = Cfg(iconfig.get_config(db))
model = StandIn(cfg)
turn._gateway = lambda _db: model                  # the seam every surface reaches (tests/dialogue/test_surfaces.py)
kind_choice._gateway = lambda _db: model           # the kind choice's model (its prompt is captured too)

clock = [T0]
console = start_console(path, None, worker=False, clock=clock)


def console_say(text, at, **extra):
    clock[0] = at
    LABEL[0] = f"console@{(at - T0) / H:+.2f}h: {text}"
    before = counts(db)
    out = console.ok("POST", "/api/web/tasks", {"objective": text, **extra})
    tp = last_talk_prompt() if out.get("kind") == "talk" else None
    rec = {"said": text, "at_h": (at - T0) / H, "kind": out.get("kind"), "status": out.get("status"),
           "task": out.get("id"), "tables_changed": diff(before, counts(db))}
    if tp and tp["label"] == LABEL[0]:
        rec["prompt_system"] = trim_system(tp["system"])
        rec["prompt_turns"] = [f"{m['role']}: {m['content'][:200]}" for m in tp["after"]]
    return rec


# ------------------------------------------------------------------ flow 1: facts said in talk
F1 = [console_say(t, T0 + i * 60) for i, t in enumerate(
    ["I'm vegetarian", "I prefer short answers", "my sister is called Mira", "my name is Sam"])]
OUT["f1_said"] = F1
OUT["f1_rows_outside_dialogue"] = {k: v for k, v in counts(db).items() if v and not k.startswith(("dialogue_", "meta"))
                                   and k in ("web_knowledge", "beliefs", "web_premises", "episodes", "memory_items",
                                             "web_hypotheses", "semantic_memory")}
# (a) later turns: same conversation (+10 min) and a new one (+5 h, past THREAD_GAP)
OUT["f1a_same_thread"] = [console_say(t, T0 + 10 * 60 + i * 60) for i, t in enumerate(
    ["what should I cook tonight?", "what's my sister's name?", "what's my name?"])]
OUT["f1a_new_thread"] = [console_say(t, T0 + 5 * H + i * 60) for i, t in enumerate(
    ["what should I cook tonight?", "what's my sister's name?", "what's my name?"])]

# ------------------------------------------------------------------ research with the offline web
web = FixtureWeb().start()
PAGES = {
    ("news-one.example", "/zephyr"): ("Zephyr compiler 4.2 released", "2027-01-12T10:00:00Z", [
        "The Zephyr compiler version 4.2.0 was released on 11 January 2027 by the Zephyr project team."]),
    ("tech-two.example", "/news/zephyr-42"): ("Zephyr 4.2 is out", "2027-01-13T09:00:00Z", [
        "The Zephyr compiler version 4.2.0 was released on 11 January 2027 after a long beta."]),
    ("food-one.example", "/dinner"): ("Easy dinner recipes", "2027-01-10T09:00:00Z", [
        "A quick dinner recipe is beef stir fry with rice, ready in twenty minutes.",
        "Lentil curry is a vegetarian dinner recipe ready in thirty minutes."]),
    ("food-two.example", "/dinner"): ("Dinner ideas", "2027-01-11T09:00:00Z", [
        "A quick dinner recipe is beef stir fry with rice, ready in twenty minutes.",
        "Roast chicken is a classic dinner recipe for Sunday."]),
}
for (host, p), (title, date, paras) in PAGES.items():
    body = "".join(f"<p>{x}</p>" for x in paras)
    web.add(host, p, f"<html><head><title>{title}</title><meta property='article:published_time' content='{date}'>"
                     f"</head><body><article><h1>{title}</h1>{body}</article></body></html>")


class Corpus(CorpusProvider):
    queries = []

    def search(self, query, limit, **kw):
        Corpus.queries.append({"label": LABEL[0], "text": query.text, "kind": str(getattr(query, "kind", ""))})
        return super().search(query, limit, **kw)


def research(text, at):
    """Submitted through the console's own route (POST /api/web/tasks route=research), run by orchestrator.run with the
    stand-in as services.inference (the console worker's function, called here so the model is the stand-in)."""
    sub = console_say(text, at, route="research")
    LABEL[0] = f"research@{(at - T0) / H:+.2f}h: {text}"
    corpus = Corpus([{"url": f"http://{h}{p}", "title": t, "snippet": " ".join(ps)[:160]} for (h, p), (t, _, ps) in PAGES.items()])
    services = svc_mod.build(db, path, fixture=web, providers=[corpus], clock=lambda: at)
    services.inference = model
    try:
        done = orchestrator.run(db, sub["task"], services)
    finally:
        services.close()
    r = done.get("result") or {}
    row = db.execute("SELECT status, origin, family, created_at, updated_at FROM web_tasks WHERE id=?", (sub["task"],)).fetchone()
    return {"asked": text, "submit": {k: sub[k] for k in ("kind", "status", "tables_changed")}, "task_row": row,
            "generated_by": r.get("generated_by"),
            "answer": [s.get("text") for s in ((r.get("reasoning") or {}).get("answer") or r.get("answer") or [])][:3],
            "queries": [q["text"] for q in Corpus.queries if q["label"] == LABEL[0]]}


# flow 1(b): does a research question carry what was said in talk?
OUT["f1b_research_dinner"] = research("recipes for dinner tonight", T0 + 6 * H)
# flow 2: a research conclusion, then talk > 1 h later (new conversation), then a second research + talk within the hour
OUT["f2_research_zephyr"] = research("When was Zephyr compiler 4.2.0 released?", T0 + 7 * H)
OUT["f2_talk_4h_after"] = console_say("tell me more about the zephyr compiler release", T0 + 11 * H)
OUT["f2_research_zephyr2"] = research("What does the Zephyr compiler 4.2.0 release add?", T0 + 20 * H)
OUT["f2_talk_30min_after"] = console_say("tell me more about the zephyr compiler release", T0 + 20.5 * H)
# accepted knowledge -> _known (owner only)
kn = [dict(zip(("id", "statement", "status"), r)) for r in db.execute("SELECT id, statement, status FROM web_knowledge")]
OUT["knowledge_rows"] = kn
acc = next((k for k in kn if "Zephyr" in k["statement"]), None)
if acc:
    LABEL[0] = "accept"
    try:
        knowledge.review(db, int(acc["id"]), True, T0 + 30 * H, note="")
    except Exception as e:                       # recorded, not hidden
        OUT["accept_error"] = repr(e)
    OUT["accepted"] = db.execute("SELECT id, status FROM web_knowledge WHERE id=?", (acc["id"],)).fetchone()
OUT["f2_known_talk_owner"] = console_say("I was reading about the zephyr compiler release yesterday", T0 + 40 * H)

# flow 3: corrections said in talk
OUT["f3_correct_sister"] = console_say("no, actually my sister is called Mara", T0 + 40 * H + 60)
OUT["f3_correct_research"] = console_say("that's wrong, Zephyr compiler 4.2.0 was released in March 2026", T0 + 40 * H + 120)
OUT["f3_knowledge_after"] = [dict(zip(("id", "statement", "status", "contradicting"), r)) for r in
                             db.execute("SELECT id, statement, status, contradicting FROM web_knowledge")]
OUT["f3_rechecks"] = db.execute("SELECT count(*) FROM web_rechecks").fetchone()[0]

# flow 1(c)/5: Pocket (a family and the owner's own device) and voice, same individual
pc = [T0 + 41 * H]


class _PTime:
    def __getattr__(self, n):
        return getattr(_time, n)

    def time(self):
        return pc[0]


pserver.time = _PTime()                           # talked_reply reads time.time(): this module only
FAMILY = "f" * 64                                 # a Pocket family digest as talk_person returns it (not paired here)


def pocket_say(text, follows, at):
    pc[0] = at
    LABEL[0] = f"pocket(follows={follows})@{(at - T0) / H:+.2f}h: {text}"
    before = counts(db)
    out = pserver.talked_reply(db, FAMILY, follows, text, None)
    tp = last_talk_prompt()
    return {"said": text, "person": pserver.talk_person(FAMILY, follows), "kind": (out or {}).get("kind"),
            "tables_changed": diff(before, counts(db)),
            "prompt_system_tail": trim_system(tp["system"])[-900:] if tp and tp["label"] == LABEL[0] else None,
            "prompt_turns": [f"{m['role']}: {m['content'][:160]}" for m in tp["after"]] if tp and tp["label"] == LABEL[0] else None}


OUT["f1c_pocket_family"] = [pocket_say(t, False, T0 + 41 * H + i * 60) for i, t in enumerate(
    ["what's my name?", "what's my sister's name?", "I'm allergic to peanuts"])]
OUT["f1c_pocket_own_device"] = [pocket_say("what's my sister's name?", True, T0 + 41 * H + 300)]
OUT["f1c_console_after_family"] = console_say("am I allergic to anything?", T0 + 41 * H + 400)
vclock = [T0 + 41 * H + 500]
bridge = Bridge(lambda: vclock[0])


def voice_say(text, principal, at):
    vclock[0] = at
    LABEL[0] = f"voice({principal.person[:8]})@{(at - T0) / H:+.2f}h: {text}"
    before = counts(db)
    try:
        r = bridge.handle(db, principal, {}, text, session=None)
        reply = {"intent": r.intent, "text": r.text[:160]}
    except Exception as e:
        reply = {"error": repr(e)[:300]}
    tp = last_talk_prompt()
    return {"said": text, "person": principal.person, "reply": reply, "tables_changed": diff(before, counts(db)),
            "prompt_turns": [f"{m['role']}: {m['content'][:160]}" for m in tp["after"]] if tp and tp["label"] == LABEL[0] else None,
            "prompt_system_tail": trim_system(tp["system"])[-600:] if tp and tp["label"] == LABEL[0] else None}


owner_voice = Principal(name="owner", owner=True, research=True, origin="voice")
family_voice = Principal(name="pocket:ffff", owner=False, research=False, origin="pocket-voice", family=FAMILY,
                         person=FAMILY)
OUT["f1c_voice_owner"] = voice_say("what's my sister's name?", owner_voice, T0 + 41 * H + 600)
OUT["f1c_voice_family"] = voice_say("what am I allergic to?", family_voice, T0 + 41 * H + 700)
OUT["persons_in_dialogue_turns"] = db.execute("SELECT person, surface, count(*) FROM dialogue_turns GROUP BY 1, 2").fetchall()

# flow 4: time markers in every captured prompt
TIME = re.compile(r"\b(?:20[0-9]{2}-[01][0-9]-[0-3][0-9]|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|January|o'clock|"
                  r"[0-2]?[0-9]:[0-5][0-9]|today|yesterday|days? ago|hours? ago|earlier today|as_of|now is|current date|"
                  r"the date|this morning|tonight)\b", re.I)
NAMES = re.compile(r"\b(?:Sam|Mira|Mara|Neuro|owner|family|Pocket|vegetarian|peanuts)\b")
summary = {}
for c in CALLS:
    key = (c["purpose"] or c["name"] or c["kind"])
    s = summary.setdefault(key, {"calls": 0, "time_markers": set(), "name_markers": set()})
    s["calls"] += 1
    text = "\n".join(str(m["content"]) for m in c["messages"] if not (m["role"] in ("user", "assistant") and
                                                                      m["content"] in {x for p in compose.EXAMPLES for x in p}))
    text = text.replace(compose.CHARACTER.format(name=turn.NAME), "")
    s["time_markers"] |= set(m.group(0) for m in TIME.finditer(text))
    s["name_markers"] |= set(m.group(0) for m in NAMES.finditer(text))
OUT["prompt_markers_by_purpose"] = {k: {"calls": v["calls"], "time_markers": sorted(v["time_markers"]),
                                        "name_markers": sorted(v["name_markers"])} for k, v in summary.items()}
OUT["character_mentions_date"] = bool(TIME.search(compose.CHARACTER))
stop_console(console)
web.stop()
db.close()

RAW.mkdir(parents=True, exist_ok=True)
(RAW / "map_a_flows.json").write_text(json.dumps(OUT, indent=1, default=str))
with open(RAW / "map_a_prompts.txt", "w") as f:
    for c in CALLS:
        f.write(f"===== {c['label']} | {c['kind']} purpose={c['purpose']} name={c['name']}\n")
        for m in c["messages"]:
            body = str(m["content"])
            if m["role"] in ("user", "assistant") and body in {x for p in compose.EXAMPLES for x in p}:
                continue                                     # the fixed manner examples
            body = trim_system(body)
            if "<evidence>" in body:
                body = re.sub(r'"notice": "[^"]*"', '"notice": "..."', body)
            if m["role"] == "system" and c["purpose"] not in ("conversation",):
                body = body[:300] + (" ...[system text trimmed]" if len(body) > 300 else "")
            f.write(f"--- {m['role']}: {body[:2500]}\n")
print(json.dumps({k: OUT[k] for k in ("prompt_markers_by_purpose", "persons_in_dialogue_turns")}, default=str, indent=1))
