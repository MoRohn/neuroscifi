"""Make the `huge` individual: copy the shapes of its own seeded rows (real remarks and research made through the
product on the stand-ins) and insert N rows each into evidence, web_tasks and dialogue_turns with sqlite3 directly.
The individual must be stopped. usage: fill_huge.py DB N"""
import json, random, secrets, sqlite3, sys, time

path, N = sys.argv[1], int(sys.argv[2])
db = sqlite3.connect(path)
rng = random.Random(7)
now = time.time()
DAY = 86400.0
WORDS = ("okapi solar battery rust compiler kernel garden tomato python sqlite ledger river mountain violin protein "
         "enzyme quasar comet vaccine bridge harbor glacier lichen orchid fusion lattice tensor graph vector").split()


def phrase(k):
    return " ".join(rng.choice(WORDS) for _ in range(k))


# --- evidence (the calibration journal): two epochs, readings spread over 60 days ---------------------------------
ttl = 10 ** 9
for name in ("uat-huge-a", "uat-huge-b"):
    db.execute("INSERT OR IGNORE INTO epochs(name, created_at, note) VALUES(?,?,?)", (name, now - 61 * DAY, "uat huge fill"))
rows = []
for i in range(N):
    at = now - 60 * DAY + i * (60 * DAY / N)
    rows.append((f"uat-ev-{i:07d}", "uat-huge-a" if i % 3 else "uat-huge-b", rng.choice(("camera", "word", "reference")),
                 rng.randint(0, 1), rng.randint(0, 1), f"root-{rng.randint(0, 40)}", f"s-{i // 50}", "owner", "learn",
                 "observed", at, at, "standard", at + ttl))
db.executemany("INSERT INTO evidence(id,epoch,channel,action,bit,root,sample_id,actor,consent,provenance,acquired_at,"
               "recorded_at,retention,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
db.commit()
print("evidence", db.execute("SELECT count(*) FROM evidence").fetchone()[0], flush=True)

# --- web_tasks: the seeded completed rows as templates; mostly terminal; checkpoint kept on 10 % -------------------
tmpl = db.execute("SELECT mode,origin,budget,usage,checkpoint,result,executed_on FROM web_tasks WHERE status='completed'").fetchall()
statuses = ["completed"] * 80 + ["partial"] * 8 + ["failed"] * 6 + ["cancelled"] * 6
B = 5000
for start in range(0, N, B):
    batch = []
    for i in range(start, min(N, start + B)):
        mode, origin, budget, usage, cp, result, ex = rng.choice(tmpl)
        st = rng.choice(statuses)
        created = now - 90 * DAY + i * (90 * DAY / N)
        batch.append((f"wt_uat{i:07d}{secrets.token_hex(4)}", f"What is {phrase(3)} number {i}?", mode,
                      st, None, rng.choice((origin, origin, "pocket", "autonomy")), budget, usage,
                      cp if i % 10 == 0 else None, result if st in ("completed", "partial") else None,
                      "the stand-in fill: failed" if st == "failed" else None, ex,
                      created, created + 30, created + 1, created + 30))
    db.executemany("INSERT INTO web_tasks(id,objective,mode,status,stage,origin,budget,usage,checkpoint,result,error,"
                   "executed_on,created_at,updated_at,started_at,finished_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
    db.commit()
print("web_tasks", db.execute("SELECT count(*) FROM web_tasks").fetchone()[0], flush=True)

# --- dialogue_turns: the seeded rows as templates; a new thread every ~12 turns, 90 days --------------------------
tmpl = db.execute("SELECT person,surface,reply,situation,detail FROM dialogue_turns").fetchall()
thread = None
for start in range(0, N, B):
    batch = []
    for i in range(start, min(N, start + B)):
        if i % 12 == 0:
            thread = "dh_" + secrets.token_hex(16)
        person, surface, reply, situation, detail = rng.choice(tmpl)
        at = now - 90 * DAY + i * (90 * DAY / N)
        batch.append(("dt_" + secrets.token_hex(16), person, thread, rng.choice((surface, "pocket")),
                      f"I was thinking about {phrase(4)} today ({i}).", reply, situation, detail, 1, at))
    db.executemany("INSERT INTO dialogue_turns(id,person,thread,surface,said,reply,situation,detail,examined,at) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)", batch)
    db.commit()
print("dialogue_turns", db.execute("SELECT count(*) FROM dialogue_turns").fetchone()[0], flush=True)
db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
db.close()
