"""snapshot: per-table row count + sha256 of rows (ordered by every column) for an individual DB (read-only)."""
import hashlib, json, sqlite3, sys
db = sys.argv[1]
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
out = {}
for (t,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by 1"):
    cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
    rows = con.execute(f'select * from "{t}"').fetchall()
    rows = sorted(repr(r) for r in rows)
    h = hashlib.sha256("\n".join(rows).encode()).hexdigest()[:12]
    out[t] = [len(rows), h]
out["_integrity"] = con.execute("pragma integrity_check").fetchone()[0]
out["_user_version"] = con.execute("pragma user_version").fetchone()[0]
json.dump(out, sys.stdout, indent=None)
