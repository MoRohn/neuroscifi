"""Compact forget_matrix.json and forget_table.txt from $S/out/probe.json and scan_*.json. Usage: make_matrix.py OUTDIR"""
import json, os, sys
S, OUT = os.environ.get("S", "/tmp/claude-1000/uat/security/web/fg"), sys.argv[1]
p = json.load(open(f"{S}/out/probe.json"))
scans = {ph: json.load(open(f"{S}/out/scan_{ph}.json")) for ph in ("after_forget", "after_maintenance", "stopped")}
ROUTE = {"voice": ("voice_asr", "voice_typed"), "knowledge_research": ("know_research",), "research_task": ("know_research",),
         "knowledge_assertion": ("know_assert",), "project_console": ("proj_console",),
         "project_pocket_unpaired": ("proj_pocket",), "project_pocket_task_cli": ("proj_pocket",)}
steps = {s["step"]: s for s in p["steps"]}
base = steps["checkpoint_created"]


def tot(d):
    return sum(d.values()) if isinstance(d, dict) else 0


m = {"words": p["words"], "kind": "D (product code) + S (stand-in model replies, stand-in ASR transcripts)", "routes": {}}
for step, words in ROUTE.items():
    s = steps[step]
    a = s["archives"][0]
    row = {"how": {k: s.get(k) for k in ("forget", "confirm", "discard", "cli", "no_project", "unpair", "listed_on_console")
                   if k in s},
           "archive_status_after_forget": a["status"], "manual_rewrite_needed": "manual_rewrite" in s}
    for w in words:
        row[w] = {"before": {"live_rows": base["rows_holding"].get(w, {}), "live_bytes": tot(base["live_bytes"].get(w)),
                             "archive": tot(base["archives"][0]["in_archive"].get(w)),
                             "restore": tot(base["archives"][0]["in_restore"].get(w))},
                  "after": {"live_rows": s["rows_holding"].get(w, {}), "live_bytes": s["live_bytes"].get(w, {}),
                            "archive": tot(a["in_archive"].get(w)), "restore_of_that_archive": tot(a["in_restore"].get(w))}}
        if "manual_rewrite" in s:
            b = s["archives_after_manual_rewrite"][0]
            row[w]["after_manual_rewrite"] = {"archive": tot(b["in_archive"].get(w)), "restore": tot(b["in_restore"].get(w))}
    for h in ("forget", "cli"):
        if isinstance(row["how"].get(h), list) and isinstance(row["how"][h][1], dict):
            r = row["how"][h][1]
            row["how"][h] = [row["how"][h][0], {k: r.get(k) for k in ("status", "next_steps", "remains", "checkpoints_rewritten",
                                                                      "checkpoints_stale") if k in r}]
    m["routes"][step] = row
m["final_scans"] = {}
for ph, sc in scans.items():
    f = {}
    for item in sc["live"]:
        for w, e in item.get("found", {}).items():
            f.setdefault(w, {})[f"live:{item['file']}"] = e["utf8"] + e["utf16le"]
    for sect in ("archives", "restores"):
        for it in sc.get(sect, []):
            for fl in it.get("files") or []:
                for w, e in (fl or {}).get("found", {}).items():
                    f.setdefault(w, {})[f"{sect[:-1]}:{fl['file']}"] = e["utf8"] + e["utf16le"]
    m["final_scans"][ph] = {"checkpoints": sc["checkpoint_list"], "found": f,
                            "files_scanned": len(sc["live"]) + sum(len(i.get("files") or []) for s_ in ("archives", "restores")
                                                                   for i in sc.get(s_, []))}
json.dump(m, open(f"{OUT}/forget_matrix.json", "w"), indent=1, default=str)
L = [f"D4 forget matrix (UAT 2026-12-16, security web sub-lane; words {p['words']})",
     "counts = occurrences (UTF-8 + UTF-16LE, case-insensitive); before = at the checkpoint, after = right after that route's forget",
     f"{'route / word':40} {'archive status':16} {'live rows (after)':28} {'live bytes':10} {'archive':9} {'restore':8} {'after manual rewrite'}"]
for step, row in m["routes"].items():
    for w in ROUTE[step]:
        e = row[w]
        L.append(f"{step + ' / ' + w:40} {row['archive_status_after_forget']:16} {json.dumps(e['after']['live_rows'])[:28]:28} "
                 f"{tot(e['after']['live_bytes']):<10} {e['before']['archive']}->{e['after']['archive']:<6} "
                 f"{e['after']['restore_of_that_archive']:<8} {json.dumps(e.get('after_manual_rewrite', '-'))}")
L.append("")
for ph, f in m["final_scans"].items():
    L.append(f"final scan {ph}{' (live files only)' if ph == 'stopped' else ''}: checkpoints {[(c['id'], c['status']) for c in f['checkpoints']]}; files {f['files_scanned']}; "
             f"found {json.dumps(f['found'])}")
open(f"{OUT}/forget_table.txt", "w").write("\n".join(L) + "\n")
print("\n".join(L))
open(f"{OUT}/forget_table.txt", "a").write(
    "notes: project_console live bytes 1 = the main file's old page of web_surfaces, superseded by a WAL frame after 'no project'"
    " (gone at the next WAL checkpoint: 0 in the 'stopped' scan). project_pocket_unpaired: the family's task (and its project tag)"
    " outlives Erase this pairing. Remaining archive/restore hits after every forget and rewrite: web_surfaces.project.\n")
