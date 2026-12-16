"""D4 probe (D for the product's code, S where the stand-in model or stand-in ASR answers). Tells distinctive invented
words through each route, takes a checkpoint (`nsf checkpoint create`) BEFORE any forget, forgets each the way the
console/Pocket UI offers (the HTTP route the UI's JS calls), and records after every step which tables of the
individual still hold each word (row level, case-insensitive). Usage: probe.py KNOWLEDGE_RESEARCH_WORD"""
import http.client, json, os, sqlite3, ssl, subprocess, sys, time, uuid

S, PY = os.environ["S"], os.environ["PY"]
DB, PDB = f"{S}/ind/neuro.sqlite", f"{S}/ind/neuro.pocket.sqlite"
TAG = open(f"{S}/run/tag").read().strip()
W = {"voice_asr": f"Plumtrexvoiceasr{TAG}", "voice_typed": f"Plumtrexvoicetyped{TAG}",
     "know_research": sys.argv[1], "know_assert": f"Plumtrexknowassert{TAG}",
     "proj_console": f"Plumtrexprojcon{TAG}", "proj_pocket": f"Plumtrexprojpoc{TAG}"}
OUT = {"words": W, "steps": []}


def nsf(*a):
    r = subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True)
    with open(f"{S}/tools/cmds.txt", "a") as f:        # the command lines (they hold the words): not scanned
        f.write(f"$ nsf {' '.join(a)}\n")
    with open(f"{S}/plogs/cli.out", "a") as f:          # what the product printed: scanned
        f.write(r.stdout + "\n")
    with open(f"{S}/plogs/cli.err", "a") as f:
        f.write(r.stderr + "\n")
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, (r.stdout.strip()[-300:] or r.stderr.strip()[-300:])


class Console:
    def __init__(self):
        url = open(f"{S}/run/console.url").read().strip()
        self.port, self.token = int(url.split(":")[2].split("/")[0]), url.split("token=")[1]

    def req(self, method, path, body=None, raw=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=90)
        h = {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, raw if raw is not None else (None if body is None else json.dumps(body)), h)
        r = c.getresponse(); d = r.read(); c.close()
        try:
            return r.status, json.loads(d)
        except ValueError:
            return r.status, d[:200].decode(errors="replace")


class Pocket:
    def __init__(self):
        self.ctx, self.token = ssl.create_default_context(cafile=f"{S}/tls/ca.pem"), ""

    def req(self, route, data=None):
        c = http.client.HTTPSConnection("127.0.0.1", 19113, context=self.ctx, timeout=90)
        h = {"Content-Type": "application/json", "X-NSF-Nonce": "n" + uuid.uuid4().hex}
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        c.request("POST", "/api/" + route, json.dumps({} if data is None else data), h)
        r = c.getresponse(); d = r.read(); c.close()
        try:
            return r.status, json.loads(d)
        except ValueError:
            return r.status, d[:200].decode(errors="replace")


def rows_holding():
    """{word: {table: rows}} over every text/blob column of the individual and the Pocket DB, case-insensitive."""
    out = {}
    for label, path in (("ind", DB), ("pocket", PDB)):
        if not os.path.exists(path):
            continue
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for t in tables:
            try:
                cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
            except sqlite3.DatabaseError:
                continue
            for k, w in W.items():
                cond = " OR ".join(f'instr(lower(CAST("{c}" AS TEXT)), ?)>0' for c in cols)
                if not cond:
                    continue
                try:
                    n = con.execute(f'SELECT count(*) FROM "{t}" WHERE {cond}', [w.lower()] * len(cols)).fetchone()[0]
                except sqlite3.DatabaseError:
                    continue
                if n:
                    out.setdefault(k, {})[f"{label}:{t}"] = n
        con.close()
    return out


def step(name, **data):
    OUT["steps"].append({"step": name, **data, "rows_holding": rows_holding()})
    print(f"## {name}: " + json.dumps(data, default=str)[:600], flush=True)


def checkpoints():
    rc, out = nsf("checkpoint", "list", "--db", DB)
    return [{"id": c["id"], "status": c["status"], "path": c["path"]} for c in out] if isinstance(out, list) else out


c, p = Console(), Pocket()

# ---------------------------------------------------------------- voice (console voice API, stand-in ASR) -----------
def vpost(op, body):
    return c.req("POST", f"/api/voice/{op}", body)


def speak(sid, sentence):
    pcm = f"UTT:{sentence}|".encode()
    pcm = pcm + b"\0" * (12000 - len(pcm))            # 0.375 s of 16-bit PCM at 16 kHz (minimum 0.25 s)
    return c.req("POST", "/api/voice/audio", raw=pcm, headers={
        "Content-Type": "audio/L16; rate=16000", "X-NSF-Session": sid, "X-NSF-Utterance": "u" + uuid.uuid4().hex[:10],
        "X-NSF-Seq": "0", "X-NSF-Final": "1"})


def events(sid, since, until_type=None, wait=20):
    end, seen = time.time() + wait, []
    while time.time() < end:
        st, ev = c.req("GET", f"/api/voice/events?session={sid}&since={since}&wait=3")
        if st != 200:
            return st, seen, ev
        new = ev.get("events") or []
        seen += new
        since = ev.get("seq", since) if isinstance(ev.get("seq"), int) else (new[-1]["seq"] if new else since)
        if until_type and any(e.get("type") == until_type for e in new):
            break
    return 200, seen, since


json.dump({"rules": [{"match": W["voice_asr"], "reply": f"That must be annoying. Has {W['voice_asr']} said why?"},
                     {"match": W["voice_typed"], "reply": f"Lending to {W['voice_typed']} again sounds hard."}],
           "default": "I see. Tell me more.", "read": "casual few", "structured": {}}, open(f"{S}/tools/script.json", "w"))
st, ses = vpost("session", {"action": "start", "device": "uatfg01", "mode": "voice_in_text_out"})
sid = ses.get("session") if isinstance(ses, dict) else None
r_consent = vpost("consent", {"session": sid, "accept": True})
r_capture = vpost("capture", {"session": sid, "action": "acquire"})
r_audio = speak(sid, f"my neighbour {W['voice_asr']} borrowed my ladder and never gave it back")
_, ev1, since = events(sid, 0, "reply")
r_text = vpost("text", {"session": sid, "text": f"my cousin {W['voice_typed']} keeps borrowing money from me"})
_, ev2, since = events(sid, since, "reply")
step("voice_told", session=sid, start=st, consent=r_consent[0], capture=r_capture, audio=r_audio, text=r_text,
     event_types=[e.get("type") for e in ev1 + ev2])

# ---------------------------------------------------------------- knowledge: research conclusion, owner assertion -----
st, task = c.req("POST", "/api/web/tasks", {"objective": f"Was the {W['know_research']} compiler version 4.2.0 released?",
                                            "route": "research"})
ktask = task.get("id") if isinstance(task, dict) else None
for _ in range(120):
    _, t = c.req("GET", f"/api/web/tasks/{ktask}")
    if isinstance(t, dict) and t.get("status") in ("completed", "partial", "failed", "cancelled"):
        break
    time.sleep(1)
kstatus = t.get("status") if isinstance(t, dict) else t
_, kl = c.req("GET", "/api/web/knowledge")
items = kl.get("items", kl) if isinstance(kl, dict) else kl
mine = [k for k in (items if isinstance(items, list) else []) if W["know_research"].lower() in json.dumps(k).lower()]
kid = mine[0]["id"] if mine else None
review = c.req("POST", f"/api/web/knowledge/{kid}/review", {"accept": True}) if kid else None
rc, asserted = nsf("knowledge", "assert", f"My locker code word is {W['know_assert']}", "--db", DB)
aid = asserted.get("id") if isinstance(asserted, dict) else None
step("knowledge_told", task=ktask, task_status=kstatus, knowledge_ids=[k["id"] for k in mine],
     knowledge_status=[k.get("status") for k in mine], review=review, assert_rc=rc, assert_out=asserted)

# ---------------------------------------------------------------- project names: console and Pocket ------------------
st, pt = c.req("POST", "/api/web/tasks", {"objective": f"for project {W['proj_console']}: what is the boiling point of "
                                                       "water on a high mountain"})
ptask = pt.get("id") if isinstance(pt, dict) else None
inv = open(f"{S}/run/invite.txt").read() if os.path.exists(f"{S}/run/invite.txt") else ""
rc, invite = (None, "") if inv.strip() else nsf("pocket", "invite", "--db", PDB)
code = None
import re
pair = ("no code", invite)
for src in (inv, str(invite)):
    m = re.search(r"^\s*([A-Za-z0-9_-]{20,})\s*$", src) or re.search(r"\(5 minutes\):\s*([A-Za-z0-9_-]{20,})", src)
    if m:
        code = m.group(1)
        pair = p.req("pair", {"code": code})
        if pair[0] == 201:
            break
if isinstance(pair, tuple) and pair[0] == 201:
    p.token = pair[1]["key"]
pst, ppt = p.req("research_submit", {"objective": f"for project {W['proj_pocket']}: what is the boiling point of water "
                                                  "on a high mountain"})
pptask = ppt.get("id") if isinstance(ppt, dict) else None
time.sleep(3)
step("projects_told", console=[st, pt], pair=pair[0] if isinstance(pair, tuple) else pair, pocket=[pst, ppt])

# ---------------------------------------------------------------- archive check, used after every route's forget -----
def file_hits(paths):
    out = {}
    for path in paths:
        try:
            data = open(path, "rb").read()
        except OSError:
            continue
        for k, w in W.items():
            n = sum(data.count(f) for f in {w.encode(), w.lower().encode(), w.encode("utf-16-le"),
                                             w.lower().encode("utf-16-le")})
            if n:
                out.setdefault(k, {})[os.path.relpath(path, S)] = n
    return out


def archive_check(label):
    """Each registered archive: its status, the words in it (`nsf archive unpack`), and the words in a product restore
    of it (`nsf checkpoint restore`, every file it made)."""
    out = []
    for c in checkpoints() if isinstance(checkpoints(), list) else []:
        un = f"{S}/x/{label}-cp{c['id']}.unpacked"
        os.makedirs(f"{S}/x", exist_ok=True)
        urc, _ = nsf("archive", "unpack", c["path"], un)
        files = [os.path.join(dp, f) for dp, _, fs in os.walk(un) for f in fs] if os.path.isdir(un) else [un]
        rd = f"{S}/x/{label}-cp{c['id']}.restore"
        os.makedirs(rd, exist_ok=True)
        rrc, rmsg = nsf("checkpoint", "restore", str(c["id"]), f"{rd}/neuro.sqlite", "--db", DB)
        rfiles = [os.path.join(dp, f) for dp, _, fs in os.walk(rd) for f in fs]
        out.append({"id": c["id"], "status": c["status"], "unpack_rc": urc, "in_archive": file_hits(files),
                    "restore_rc": rrc, "restore_note": None if rrc == 0 else rmsg, "in_restore": file_hits(rfiles)})
    return out


def live_bytes():
    return file_hits([os.path.join(dp, f) for root in (f"{S}/ind", f"{S}/home", f"{S}/tmp")
                      for dp, _, fs in os.walk(root) for f in fs])


def forgot(route, **data):
    """After one route's forget: rows, live bytes, archives and restores; then, if an archive was left stale, the
    manual step the forget's reply names, so the next route starts from valid archives."""
    time.sleep(4)        # background archive rewrites (voice hub) finish first
    arch = archive_check(route)
    entry = {"archives": arch, "live_bytes": live_bytes()}
    if any(a["status"] == "stale" for a in arch):
        rc, rw = nsf("checkpoint", "rewrite", "--db", DB)
        entry["manual_rewrite"] = {"rc": rc, "reply": rw}
        entry["archives_after_manual_rewrite"] = archive_check(route + "-rw")
    step(route, **data, **entry)


# ---------------------------------------------------------------- checkpoint BEFORE the forgets ------------------------
rc, cp = nsf("checkpoint", "create", "--db", DB)
OUT["checkpoint"] = cp
step("checkpoint_created", rc=rc, checkpoint=cp, archives=archive_check("baseline"), live_bytes=live_bytes())

# ---------------------------------------------------------------- forgets, as the UI offers them ----------------------
# (a) voice: the voice Forget is a spoken command ("forget this conversation", then "confirm"; voice/commands.py:106,
# bridge.py:842, hub.py:1229). The Voice panel's JS has no forget button; /api/voice/forget exists but no page calls it.
r_f1 = speak(sid, "forget this conversation")
_, evf1, since = events(sid, since, "reply")
r_f2 = speak(sid, "confirm")      # the prompt says "Say 'confirm' or press Confirm"; "yes" is not a confirmation
_, evf2, since = events(sid, since, "forgotten", wait=25)
forgot("voice", forget=r_f1, confirm=r_f2, events=[(e.get("type"), (e.get("segment") or {}).get("text") or
                                                    (e.get("reply") or {}).get("text"), e.get("new_session"))
                                                   for e in evf1 + evf2][:12])

# (b1) research conclusion accepted as knowledge: the Knowledge view's Forget (console.js:2411 -> POST
# /api/web/knowledge/<id>/forget)
f_k = c.req("POST", f"/api/web/knowledge/{kid}/forget", {}) if kid else None
forgot("knowledge_research", forget=f_k)
# the research itself: Discard (console.js, ask-console.mjs:284) takes only a stopped research; else the CLI
f_disc = c.req("POST", f"/api/web/tasks/{ktask}/discard", {}) if ktask else None
f_cli = nsf("forget", "research", ktask, "--db", DB) if ktask and f_disc and f_disc[0] != 200 else None
forgot("research_task", discard=f_disc, cli=f_cli)

# (b2) owner assertion: the same Knowledge view Forget
_, kl2 = c.req("GET", "/api/web/knowledge")
listed = aid is not None and W["know_assert"] in json.dumps(kl2)
f_a = c.req("POST", f"/api/web/knowledge/{aid}/forget", {}) if aid else None
forgot("knowledge_assertion", listed_on_console=listed, forget=f_a)

# (c) project names. Console: there is no project forget; the project's research goes by Discard (stopped only) else
# `nsf forget research`; the active project is cleared by saying "no project" in the ask box.
_, ptk = c.req("GET", f"/api/web/tasks/{ptask}")
p_disc = c.req("POST", f"/api/web/tasks/{ptask}/discard", {}) if ptask else None
p_cli = nsf("forget", "research", ptask, "--db", DB) if ptask and p_disc and p_disc[0] != 200 else None
p_none = c.req("POST", "/api/web/tasks", {"objective": "no project"})
forgot("project_console", task_status=(ptk or {}).get("status") if isinstance(ptk, dict) else ptk,
       discard=p_disc, cli=p_cli, no_project=p_none)
# Pocket: "no project", then the phone's Erase this pairing (mobile.js:415 -> unpair {family:true}); Pocket has no
# research forget route (pocket/server.py:64-70)
pp_none = p.req("research_submit", {"objective": "no project"})
pp_unpair = p.req("unpair", {"family": True})
forgot("project_pocket_unpaired", no_project=pp_none, unpair=pp_unpair)
# the owner's remaining way for the phone's research: `nsf forget research` (the console lists Pocket tasks)
pp_cli = nsf("forget", "research", pptask, "--db", DB) if pptask else None
forgot("project_pocket_task_cli", cli=pp_cli)

OUT["checkpoints_after_forget"] = checkpoints()
json.dump(OUT, open(f"{S}/out/probe.json", "w"), indent=1, default=str)
print("probe done", flush=True)
