"""Grep every byte for each word (evidence D): raw, lower-case (project names are stored casefolded) and UTF-16LE of
both, in every file under the scratch individual, HOME/XDG, TMPDIR, the run folder and the product's logs and
stdout/stderr; every checkpoint archive decompressed with `nsf archive unpack`; a product restore
(`nsf checkpoint restore ID DEST`) and every file it made. For a SQLite file with hits, each hit's page is mapped to
its owner (dbstat) or to the freelist, and a row-level query says whether a live row still holds the word.
Usage: scan.py PHASE [--archives]  (writes $S/out/scan_<PHASE>.json)"""
import glob, json, os, re, sqlite3, struct, subprocess, sys

S, PY = os.environ["S"], os.environ["PY"]
DB = f"{S}/ind/neuro.sqlite"
phase, with_archives = sys.argv[1], "--archives" in sys.argv
W = json.load(open(f"{S}/out/probe.json"))["words"]
FORMS = {k: [w.encode(), w.lower().encode(), w.encode("utf-16-le"), w.lower().encode("utf-16-le")] for k, w in W.items()}


def count(data, k):
    a, b, c, d = FORMS[k]
    n8 = data.count(a) + (data.count(b) if b != a else 0)
    n16 = data.count(c) + (data.count(d) if d != c else 0)
    return n8, n16


def offsets(data, k):
    out = []
    for form in set(FORMS[k]):
        out += [m.start() for m in re.finditer(re.escape(form), data)]
    return sorted(out)


def page_owner(path, offs):
    """For a main SQLite file: {page: owner table/index or 'freelist' or 'unowned'}."""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
        ps = con.execute("PRAGMA page_size").fetchone()[0]
        owners = {}
        try:
            owners = {pg: name for name, pg in con.execute("SELECT name, pageno FROM dbstat")}
        except sqlite3.DatabaseError:
            owners = None
        free = set()
        raw = open(path, "rb").read()
        trunk = struct.unpack(">I", raw[32:36])[0]
        while trunk:
            base = (trunk - 1) * ps
            nxt, n = struct.unpack(">II", raw[base:base + 8])
            free.add(trunk)
            free.update(struct.unpack(f">{n}I", raw[base + 8:base + 8 + 4 * n]))
            trunk = nxt
        out = {}
        for o in offs:
            pg = o // ps + 1
            out[pg] = "freelist" if pg in free else (owners.get(pg, "unowned") if owners is not None else "?")
        sd = con.execute("PRAGMA secure_delete").fetchone()[0]
        fc = con.execute("PRAGMA freelist_count").fetchone()[0]
        con.close()
        return {"pages": out, "freelist_count": fc, "secure_delete_on_this_connection": sd}
    except Exception as e:   # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def rows(path, k):
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
        hits = {}
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
            if not cols:
                continue
            cond = " OR ".join(f'instr(lower(CAST("{c}" AS TEXT)), ?)>0' for c in cols)
            try:
                n = con.execute(f'SELECT count(*) FROM "{t}" WHERE {cond}', [W[k].lower()] * len(cols)).fetchone()[0]
            except sqlite3.DatabaseError:
                continue
            if n:
                hits[t] = n
        con.close()
        return hits
    except Exception as e:   # noqa: BLE001
        return {"error": f"{type(e).__name__}"}


def scan_file(p, rel):
    try:
        data = open(p, "rb").read()
    except OSError:
        return None
    found = {}
    for k in W:
        n8, n16 = count(data, k)
        if n8 or n16:
            entry = {"utf8": n8, "utf16le": n16}
            if data[:16] == b"SQLite format 3\x00":
                entry["live_rows"] = rows(p, k)
                entry["where"] = page_owner(p, offsets(data, k))
            found[k] = entry
    return {"file": rel, "bytes": len(data), "found": found} if found else {"file": rel, "bytes": len(data)}


def walk(roots, base):
    out = []
    for r in roots:
        for p in sorted(glob.glob(f"{r}/**", recursive=True) + glob.glob(f"{r}/.**", recursive=True)):
            if os.path.isfile(p) and not os.path.islink(p):
                res = scan_file(p, os.path.relpath(p, base))
                if res:
                    out.append(res)
    return out


def nsf(*a):
    r = subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, (r.stdout.strip()[-300:] + " | " + r.stderr.strip()[-300:])


result = {"phase": phase}
# the product's places; the stand-in model's and ASR's own logs ($S/tools) are not the product's and are left out
result["live"] = walk([f"{S}/ind", f"{S}/home", f"{S}/tmp", f"{S}/run", f"{S}/plogs"], S)
rc, cl = nsf("checkpoint", "list", "--db", DB)
result["checkpoint_list"] = [{k: c.get(k) for k in ("id", "status", "path")} for c in cl] if isinstance(cl, list) else cl
if with_archives:
    result["archives"], result["restores"] = [], []
    arch = sorted(set(glob.glob(f"{S}/**/*.nsfa", recursive=True)) |
                  {c["path"] for c in result["checkpoint_list"] if isinstance(c, dict) and c.get("path")})
    os.makedirs(f"{S}/x", exist_ok=True)
    for i, a in enumerate(arch):
        out = f"{S}/x/{phase}-unpacked-{i}"
        rc, msg = nsf("archive", "unpack", a, out)
        files = walk([out], f"{S}/x") if os.path.isdir(out) else ([scan_file(out, os.path.basename(out))]
                                                                   if os.path.isfile(out) else [])
        result["archives"].append({"archive": os.path.relpath(a, S), "unpack_rc": rc, "files": files})
    for c in result["checkpoint_list"] if isinstance(result["checkpoint_list"], list) else []:
        if c["status"] in ("deleted", "missing"):
            continue
        d = f"{S}/x/{phase}-restore-{c['id']}"
        os.makedirs(d, exist_ok=True)
        rc, msg = nsf("checkpoint", "restore", str(c["id"]), f"{d}/neuro.sqlite", "--db", DB)
        result["restores"].append({"checkpoint": c["id"], "status_at_restore": c["status"], "rc": rc,
                                   "reply": msg if rc else {k: msg.get(k) for k in list(msg)[:12]} if isinstance(msg, dict)
                                   else msg, "files": walk([d], f"{S}/x")})
json.dump(result, open(f"{S}/out/scan_{phase}.json", "w"), indent=1, default=str)
summary = {}
for sect in ("live", "archives", "restores"):
    for item in result.get(sect, []):
        for f in (item.get("files") if sect != "live" else [item]) or []:
            for k, e in (f or {}).get("found", {}).items():
                summary.setdefault(k, []).append(f"{sect}:{f['file']}:{e['utf8']}+{e['utf16le']}")
print(f"== scan {phase}: checkpoints {result['checkpoint_list']}")
for k in W:
    print(f"  {k}: {summary.get(k, 'NOT FOUND')}")
