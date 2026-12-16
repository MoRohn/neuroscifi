"""MAP lane D: episodic memory over 3 days + expiry, on a SCRATCH individual. No model, no network.
Usage: python map_d_episodic.py <scratch dir> <raw out dir>

CLOCK: the product takes `now` as an argument almost everywhere and calls time.time() inside in a few places (the
research worker's clock default, harness.console, scheduler/foreground, the nervous runner's Services). The driver
(1) passes now=CLOCK explicitly to every entry point that takes it and (2) monkeypatches time.time (the module
attribute, so every `time.time()` call in the product reads the fake clock). time.monotonic is left real (timeouts).
MODEL: a scripted StandIn gateway (.chat / .structured), injected by monkeypatching dialogue.turn._gateway (the one
function answer() and the worker's _dialogue_pass use to get a gateway); every messages list is recorded.
WEB: harness.fixture_web (FixtureWeb, synthetic hosts only) + a recording CorpusProvider (BM25, the tests' provider).
ACTION: journey_c._act (console _web_submit mode act -> nervous.runner.run with acceptance StandinGateway, files grant)."""
import json, shutil, sys, time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT, RAW = Path(sys.argv[1]), Path(sys.argv[2])
REAL_TIME = time.time
CLOCK = [0.0]
time.time = lambda: CLOCK[0]                    # (2) the injected clock for every time.time() inside the product
DAY = 86400.0


def at(s):                                       # "2026-12-07 09:00" UTC -> epoch
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%a %Y-%m-%d %H:%M")


from neuroscifi.acceptance.journeys import harness, journey_c
from neuroscifi.console import server as console
from neuroscifi.dialogue import turn, store as dstore, learn, cues
from neuroscifi.webcortex.providers.corpus import CorpusProvider


class Res:
    def __init__(self, text): self.text = text


class StandIn:
    """Scripted answer model. route_reading: what it answers to the conversation reader (nsf_dialogue_read)."""
    def __init__(self):
        self.calls, self.route_reading, self.reply = [], "casual few", "STANDIN-REPLY"

    def chat(self, messages, **kw):
        self.calls.append({"kind": "chat", "purpose": kw.get("purpose"), "at": CLOCK[0], "messages": messages})
        return Res(self.reply)

    def structured(self, messages, schema, name=None, **kw):
        self.calls.append({"kind": "structured", "name": name, "at": CLOCK[0], "messages": messages})
        if name == "nsf_dialogue_read":
            return ({"r": self.route_reading}, None)
        out = {}
        for k in schema.get("required", []):
            p = schema.get("properties", {}).get(k, {})
            out[k] = (p.get("enum") or [None])[0] if "enum" in p else {"string": "", "number": 0, "integer": 0,
                     "boolean": False, "array": [], "object": {}}.get(p.get("type"), None)
        return (out, None)


G = StandIn()
turn._gateway = lambda db: G                     # the injection seam: answer() and scheduler._dialogue_pass use it


class RecCorpus(CorpusProvider):
    queries = []

    def search(self, query, limit, **kw):
        RecCorpus.queries.append({"at": CLOCK[0], "text": getattr(query, "text", str(query))})
        return super().search(query, limit, **kw)


PAGES = [
    {"host": "runwise.example", "path": "/mileage", "title": "How fast to build half marathon mileage",
     "published": at("2026-10-01 08:00"), "sentences": [
         "The recommended weekly mileage increase for half marathon training is about 10 percent.",
         "Coaches advise a lighter recovery week every fourth week of half marathon training."]},
    {"host": "lisbonrace.example", "path": "/2027", "title": "Lisbon Half Marathon 2027 date",
     "published": at("2026-11-20 08:00"), "sentences": [
         "The Lisbon Half Marathon 2027 takes place on 14 March 2027.",
         "Registration for the Lisbon Half Marathon 2027 opens in December."]},
]
DAYS = {  # three days of use
    "day1": (at("2026-12-07 09:00"), ["Hi, I'm Maya. I'm training for the Lisbon half marathon in March.",
                                      "My left knee hurts after long runs, it's annoying."],
             "What is the recommended weekly mileage increase for half marathon training?"),
    "day2": (at("2026-12-10 19:00"), ["I started a new job at the bakery on Rua Augusta this week.",
                                      "The early shifts start at five, so I run in the evening now."], None),
    "day3": (at("2026-12-14 20:00"), ["I ran 12 km today without knee pain, finally!",
                                      "Next I want to try a long run of 16 km on Saturday."],
             "When is the Lisbon Half Marathon 2027?"),
}
D4 = at("2026-12-15 10:00")
QUESTIONS = ["what did we do yesterday?", "what did we talk about last week?", "what do you know about me?"]
CONTROL = ["How did my knee feel on the 12 km run?"]   # positive control: shares words with a day-3 turn
NEAREST = ["what were we working on?", "anything new since yesterday?"]   # the product's own resume / what-changed words


def ask(db, text, body=None):
    """The console's ask route as the page sends it (auto mode): _web_submit -> door.kept/_talked -> turn.answer, or
    resume / history / clarify / research."""
    n = len(G.calls)
    out = console._web_submit(harness.console(db, CLOCK[0]), (), {}, {"objective": text, **(body or {})})
    return out, G.calls[n:]


def summarise_prompt(calls):
    """What the answer model was shown: the Remembered block, the thread turns, date words, and the route call."""
    out = []
    for c in calls:
        msgs = c["messages"]
        if c["kind"] == "structured":
            out.append({"call": "structured:" + str(c["name"]), "user": msgs[-1]["content"][:400]})
            continue
        system = [m["content"] for m in msgs if m["role"] == "system"][-1]
        remembered = system[system.find("Remembered (data"):][:900] if "Remembered (data" in system else None
        after = msgs[[i for i, m in enumerate(msgs) if m["role"] == "system"][-1] + 1:]
        joined = " ".join(m["content"] for m in msgs)
        out.append({"call": "chat:" + str(c["purpose"]), "n_messages": len(msgs), "remembered": remembered,
                    "thread_after_system": [(m["role"], m["content"][:160]) for m in after],
                    "has_weekday_or_date": any(w in joined for w in ("2026", "Monday", "Tuesday", "December", "Dec ",
                                                                      "12-1", "today is", "Today is")),
                    "mentions": {w: (w in joined) for w in ("Maya", "Lisbon", "bakery", "knee", "mileage", "10 percent",
                                                            "14 March", "count", "Count", "lines")},
                    "count_from_examples": "count" in " ".join(m["content"] for m in msgs[:-1] if m["role"] != "system")})
    return out


def counts(db):
    q = lambda s: db.execute(s).fetchone()[0]
    return {"dialogue_turns": q("SELECT count(*) FROM dialogue_turns"),
            "dialogue_evidence": q("SELECT count(*) FROM dialogue_evidence"),
            "evidence_turn_null": q("SELECT count(*) FROM dialogue_evidence WHERE turn_id IS NULL"),
            "evidence_said_text": q("SELECT count(*) FROM dialogue_evidence WHERE said IS NOT NULL"),
            "dialogue_habits": q("SELECT count(*) FROM dialogue_habits"),
            "dialogue_forgotten": q("SELECT count(*) FROM dialogue_forgotten"),
            "web_tasks": q("SELECT count(*) FROM web_tasks"),
            "web_knowledge": q("SELECT count(*) FROM web_knowledge") if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='web_knowledge'").fetchone() else None,
            "nervous_episodes": q("SELECT count(*) FROM nervous_episodes"),
            "deletion_log": q("SELECT count(*) FROM deletion_log"),
            "turn_days": [iso(r[0])[:14] for r in db.execute("SELECT DISTINCT date(at,'unixepoch') d, min(at) "
                                                             "FROM dialogue_turns GROUP BY d").fetchall()
                          for r in [(r[1],)]]}


R = {"clock": "now passed explicitly + time.time monkeypatched to CLOCK; time.monotonic real",
     "cues": {q: sorted(cues.read(q).cues) for q in QUESTIONS + NEAREST}}
root = ROOT / "ind"
if root.exists():
    shutil.rmtree(root)
CLOCK[0] = DAYS["day1"][0] - 3600
harness.create(root, CLOCK[0])
ws = ROOT / "shop"
ws.mkdir(exist_ok=True)
(ws / "index.txt").write_text("the index\n")
code, granted, err = harness.nsf(["nervous", "grant", "files", str(ws), "--up-to", "persistent", "--tasks", "1000",
                                  "--ops", "100000"], root, as_json=True)
R["grant"] = {"code": code, "id": (granted or {}).get("id"), "err": err[:200]}

log = []
with harness.fixture_web(PAGES) as web:
    for day, (t, talk, research) in DAYS.items():
        with harness.open_db(root) as db:
            for i, text in enumerate(talk):
                CLOCK[0] = t + 60 * i
                out, calls = ask(db, text)
                log.append({"day": day, "at": iso(CLOCK[0]), "said": text, "kind": out.get("kind"),
                            "reply": out.get("said") or out.get("objective")})
            if research:
                CLOCK[0] = t + 600
                out, calls = ask(db, research)
                log.append({"day": day, "at": iso(CLOCK[0]), "said": research, "kind": out.get("kind") or "research",
                            "task": out.get("id"), "status": out.get("status")})
                if out.get("kind") == "talk":       # the stand-in reader said talk: send it the way the page's button does
                    out, _ = ask(db, research, {"route": "research"})
                    log[-1] |= {"resent_route_research": out.get("id")}
                CLOCK[0] = t + 700
                from neuroscifi.webcortex import scheduler
                w = scheduler.work(str(harness.individual_path(root)), once=True, fixture=web, providers=[
                    RecCorpus([{"url": harness.url_of(p), "title": p["title"], "snippet": " ".join(p["sentences"])[:160],
                                "published_at": p["published"]} for p in PAGES])], idle=False, clock=lambda: CLOCK[0])
                row = db.execute("SELECT id,status,objective,updated_at FROM web_tasks ORDER BY created_at DESC LIMIT 1").fetchone()
                res = console._web_task(harness.console(db, CLOCK[0]), (row[0],), {}, {}).get("result") or {}
                log[-1] |= {"worker_done": len(w.get("done") or []), "status_after": row[1],
                            "answer": [a.get("text") for a in (res.get("answer") or [])][:3]}
            if day == "day2":                       # one action through the console (mode act) and the nervous loop
                CLOCK[0] = t + 900
                e = journey_c.plan(7)["learn"][0]
                acted = journey_c._act(db, root, ws, journey_c.objective(e), {e["src"]: e["text"]}, 700)
                log.append({"day": day, "at": iso(CLOCK[0]), "said": journey_c.objective(e), "kind": "act",
                            **{k: acted.get(k) for k in ("task", "status", "outcome", "reason", "calls")}})
    R["days"] = log
    with harness.open_db(root) as db:
        R["counts_after_3_days"] = counts(db)
    shutil.copytree(root, ROOT / "ind_b", dirs_exist_ok=True)      # variant B starts from the same three days

    # ---- day 4, variant A: the stand-in reader says "talk" (as the reader's SYSTEM text puts "what they did" there)
    day4 = []
    with harness.open_db(root) as db:
        for i, q in enumerate(QUESTIONS + CONTROL + NEAREST):
            CLOCK[0] = D4 + 120 * i
            out, calls = ask(db, q)
            day4.append({"q": q, "at": iso(CLOCK[0]), "path": out.get("kind") or ("research" if out.get("id") else "?"),
                         "out_keys": sorted(out)[:14], "said": (out.get("said") or "")[:100],
                         "resume": {k: json.dumps(out.get(k), default=str)[:700] for k in ("card", "what_changed", "task_id")
                                    if k in out},
                         "prompt": summarise_prompt(calls)})
        R["day4_A_reader_says_talk"] = day4
        last = [c for c in G.calls if c["kind"] == "chat"]
        (RAW / "map_d_prompt_day4_q1.json").write_text(json.dumps(
            [{"role": m["role"], "content": m["content"][:1800]} for m in
             next(c for c in G.calls if c["kind"] == "chat" and c["at"] == D4)["messages"]], indent=1))

    # ---- day 4, variant B: the stand-in reader says "research": the questions go to the research entry point
    G.route_reading = "research"
    rootb = ROOT / "ind_b"
    day4b = []
    with harness.open_db(rootb) as db:
        for i, q in enumerate(QUESTIONS):
            CLOCK[0] = D4 + 120 * i
            RecCorpus.queries = []
            out, calls = ask(db, q)
            entry = {"q": q, "path": out.get("kind") or ("research" if out.get("id") else "?"), "task": out.get("id"),
                     "status": out.get("status"), "error": out.get("error")}
            if out.get("id"):
                CLOCK[0] += 60
                from neuroscifi.webcortex import scheduler
                scheduler.work(str(harness.individual_path(rootb)), once=True, fixture=web, providers=[
                    RecCorpus([{"url": harness.url_of(p), "title": p["title"], "snippet": " ".join(p["sentences"])[:160],
                                "published_at": p["published"]} for p in PAGES])], idle=False, clock=lambda: CLOCK[0])
                t = console._web_task(harness.console(db, CLOCK[0]), (out["id"],), {}, {})
                res = t.get("result") or {}
                entry |= {"status_after": t.get("status"), "queries_sent_to_search": [x["text"] for x in RecCorpus.queries][:6],
                          "answer": [a.get("text") for a in (res.get("answer") or [])][:3],
                          "summary": str(res.get("summary") or "")[:300],
                          "sources": [s.get("url") for s in res.get("sources") or []][:4]}
            day4b.append(entry)
        R["day4_B_reader_says_research"] = day4b

# ---- PART 2: expiry, by the default caller (the research worker's idle pass -> _dialogue_pass -> learn.consolidate)
G.route_reading = "casual few"
t0 = DAYS["day1"][0]
exp = {}
from neuroscifi.webcortex import scheduler
from neuroscifi.dialogue import config as dcfg
with harness.open_db(root) as db:
    exp["keep_days"] = dcfg.get(db)["keep_days"]
    exp["habit_rows"] = db.execute("SELECT dimension, state FROM dialogue_habits").fetchall()
    exp["evidence_rows_day1"] = db.execute("SELECT id, turn_id, dimension, source, said FROM dialogue_evidence "
                                           "WHERE at<?", (t0 + DAY,)).fetchall()
    for label, dt in (("t0+179d", 179), ("t0+181d", 181), ("t0+190d", 190)):
        CLOCK[0] = t0 + dt * DAY
        before = counts(db)
        due = learn.due(db, CLOCK[0])
        w = scheduler.work(str(harness.individual_path(root)), once=True, idle=True, clock=lambda: CLOCK[0])
        after = counts(db)
        exp[label] = {"due": due, "before": before, "after": after,
                      "counter": db.execute("SELECT value FROM counters WHERE name=?", (learn.COUNTER,)).fetchone()}
        if label == "t0+181d":      # the day-1 knee turn is gone, the day-3 knee turn (t0+7d) is still there
            CLOCK[0] += 3600
            out, calls = ask(db, "How is my knee doing after the long runs?")
            exp["after_expiry_prompt"] = summarise_prompt(calls)
    ids = [r[0] for r in exp["evidence_rows_day1"]]
    exp["day1_evidence_after"] = [db.execute("SELECT id, turn_id, dimension, said FROM dialogue_evidence WHERE id=?",
                                             (i,)).fetchone() for i in ids]
    # where does day-1 content survive? search every text column of every table for distinctive day-1 words
    hits = {}
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        cols = [c[1] for c in db.execute(f"PRAGMA table_info(\"{t}\")") if (c[2] or "").upper() in ("TEXT", "")]
        for c in cols:
            for w in ("Maya", "knee", "mileage", "10 percent"):
                try:
                    n = db.execute(f"SELECT count(*) FROM \"{t}\" WHERE \"{c}\" LIKE ?", (f"%{w}%",)).fetchone()[0]
                except Exception:
                    continue
                if n:
                    hits.setdefault(w, []).append(f"{t}.{c}={n}")
    exp["day1_words_surviving"] = hits
    exp["deletion_log_rows"] = db.execute("SELECT target_kind, target_id FROM deletion_log").fetchall()
R["expiry"] = exp
R["standin_calls"] = {"chat": sum(c["kind"] == "chat" for c in G.calls),
                      "structured": sorted({str(c.get("name")) for c in G.calls if c["kind"] == "structured"})}
(RAW / "map_d_episodic.json").write_text(json.dumps(R, indent=1, default=str))
print(json.dumps(R, default=str)[:3000])
