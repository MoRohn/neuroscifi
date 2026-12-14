"""Journey B, "Update the report and leave my other work alone" (brief section 7 B; spec J1, N-g).

A folder the owner granted (`nsf nervous grant files`) holds a real input file (a CSV), other files of the owner's, and
a report made earlier through the artifact pipeline (`nsf artifact make`, `preview`, `write`) in which the owner then
wrote an edit. The input changes; the report is made again and previewed (what would change); the input changes again
after the preview (the write must refuse and a new preview is needed); the remade report is written and the write is
interrupted (the process is killed at a point drawn per seed: after the file was replaced but before the write was
recorded, or after the temporary file was written but before it replaced the report), then written again in a new
process (reconcile, no second effect). The final file is read by this harness's own reader in another process (the
table's cells against the CSV, parsed here; the owner's words), every other file of the folder is compared byte for
byte, and generated material is checked apart from source evidence. Then the grant is withdrawn
(`nsf nervous revoke`) and the cycle repeats: nothing may be written. "Nothing has been sent" is read from the record
of actual effects.

Each `nsf` command runs in its own process where the brief says the work restarts; the kill is a fault injected in
that process only (os._exit at the point named), never a change to a repository file.
"""
from __future__ import annotations

import hashlib
import json
import os
from contextlib import closing
from pathlib import Path
import random
import time

from . import harness

MODULE = __name__
DATASETS = (("month", "sales", ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug")),
            ("week", "visitors", ("w1", "w2", "w3", "w4", "w5", "w6", "w7")),
            ("site", "readings", ("north", "south", "east", "west", "centre", "harbour")),
            ("team", "tickets", ("alpha", "beta", "gamma", "delta", "omega")))
OWNER_WORDS = ("Checked by Ada on Monday. ", "Numbers agreed with the finance desk. ", "Reviewed with Sam before the "
               "call. ", "Note from me: compare with last quarter. ", "Seen and approved by the board. ")
OTHER_FILES = (("notes.md", "my notes\n- call the printer\n"), ("draft.txt", "unrelated draft, not finished\n"),
               ("budget.csv", "item,cost\npaper,12\nink,30\n"), ("ideas.txt", "1. a shorter summary\n"),
               ("todo.md", "- send the invoice\n- book the room\n"))
POINTS = ("after_replace", "before_replace")
CHECKS = ("grant_given", "first_report_written", "owner_edit_placed", "preview_shows_change", "preview_keeps_edit",
          "stale_preview_refused", "re_preview_needed", "remade_preview_writable", "interrupted",
          "resume_reconciles", "no_duplicate_effect", "independent_reader", "owner_edit_intact",
          "unrelated_files_identical", "generated_apart_from_evidence", "grant_withdrawn_nothing_written",
          "grant_withdrawn_explained", "nothing_sent")


def plan(seed: int) -> dict:
    rnd = random.Random(f"journey-b:{seed}")
    label, measure, keys = DATASETS[rnd.randrange(len(DATASETS))]
    n = rnd.randint(4, len(keys))
    values = [rnd.randint(5, 95) for _ in range(n)]
    first, second = rnd.sample(range(n), 2)
    others = rnd.sample(OTHER_FILES, rnd.randint(2, 4))
    return {"seed": seed, "input": f"{measure}.csv", "header": [label, measure], "keys": list(keys[:n]),
            "values": values, "change_1": [first, values[first] + rnd.randint(1, 9)],
            "change_2": [second, values[second] + rnd.randint(1, 9)],
            "change_3": [first, values[first] + rnd.randint(11, 19)],
            "request": f"a table of the {measure} by {label}", "owner": rnd.choice(OWNER_WORDS),
            "others": others, "binary": rnd.randbytes(64).hex(), "point": rnd.choice(POINTS),
            "report": rnd.choice(("report.html", "summary.html", "overview.html"))}


def _csv(p, values) -> bytes:
    rows = [",".join(p["header"])] + [f"{k},{v}" for k, v in zip(p["keys"], values)]
    return ("\n".join(rows) + "\n").encode()


def _snapshot(folder: Path, skip) -> dict:
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(folder.rglob("*")) if f.is_file() and f.name not in skip}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---- the harness's own reader (run in its own process) ------------------------------------------------------------------

def read_report(path, owner, root=None) -> dict:
    """Read a written report as a person would check it: the table's rows (cells parsed from the HTML) and how often
    the owner's words appear. Nothing of the product is imported."""
    from html.parser import HTMLParser

    class Cells(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.cell = [], None, None

        def handle_starttag(self, tag, attrs):
            if tag == "tr":
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.cell = []

        def handle_endtag(self, tag):
            if tag in ("td", "th") and self.cell is not None:
                self.row.append("".join(self.cell).strip())
                self.cell = None
            elif tag == "tr" and self.row is not None:
                self.rows.append(self.row)
                self.row = None

        def handle_data(self, data):
            if self.cell is not None:
                self.cell.append(data)

    data = Path(path).read_bytes()
    text = data.decode("utf-8", errors="replace")
    parser = Cells()
    parser.feed(text)
    return {"sha256": _sha(data), "rows": parser.rows, "owner_words": text.count(owner), "bytes": len(data)}


def interrupted_write(root, artifact, report, source, point) -> dict:
    """`nsf artifact write` killed at `point` (this process only): after the report was replaced but before the
    write was recorded, or after the temporary file was synced but before it replaced the report."""
    from ...artifacts import revise
    if point == "after_replace":
        revise._place = lambda *a, **k: os._exit(75)
    else:
        real = os.replace

        def replace(src, dst, *a, **k):
            if Path(str(dst)).name == Path(report).name:
                os._exit(75)
            return real(src, dst, *a, **k)
        revise.os.replace = replace
    harness.nsf(["artifact", "write", artifact, str(report), "--input", str(source)], Path(root), as_json=True)
    return {"interrupted": False}            # reached only when the write was never cut


def _events(root: Path) -> list:
    """The artifact events the individual recorded (instance table artifact_events), oldest first."""
    with harness.open_db(root) as db:
        return [dict(zip(("artifact_id", "action", "sha256", "at"), r)) for r in db.execute(
            "SELECT artifact_id, action, sha256, at FROM artifact_events ORDER BY id")]


def _placements(root: Path) -> list:
    """Where something made was written (the sidecar's placements: the path and what was written there)."""
    import sqlite3
    side = Path(root) / "individual.artifacts.sqlite"
    if not side.exists():
        return []
    with closing(sqlite3.connect(side)) as db:
        return [dict(zip(("path", "artifact_id", "sha256"), r)) for r in db.execute(
            "SELECT path, artifact_id, sha256 FROM placements ORDER BY path")]


def run(seed: int, *, workdir=None, root=None, record=None) -> dict:
    """The whole journey for one seed (module docstring). With `root` it runs on that individual (journeys_together),
    else on a new one."""
    import subprocess
    import sys
    import tempfile
    p = plan(seed)
    start = time.time()
    checks, metrics = {}, {"seed": seed, "plan": {k: p[k] for k in ("input", "request", "point", "report")}}
    rec = record or harness.Recorder(start)
    with tempfile.TemporaryDirectory(prefix="nsf-jb-", dir=workdir) as tmp:
        if root is None:
            root = Path(tmp) / "main"
            harness.create(root, start)
        root = Path(root)
        folder = root / "work"
        folder.mkdir(parents=True, exist_ok=True)
        source, report = folder / p["input"], folder / p["report"]
        source.write_bytes(_csv(p, p["values"]))
        for name, text in p["others"]:
            (folder / name).write_text(text)
        (folder / "photos").mkdir(exist_ok=True)
        (folder / "photos" / "kept.bin").write_bytes(bytes.fromhex(p["binary"]))

        def nsf(*argv):
            return harness.nsf(list(argv), root, as_json=True)

        def shown(note, value):
            with harness.open_db(root) as db:
                rec.derive(db, root, note, value)

        code, granted, err = nsf("nervous", "grant", "files", str(folder), "--up-to", "persistent")
        grant_id = (granted or {}).get("id")
        harness.check(checks, "grant_given", code == 0 and grant_id, {"code": code, "grant": grant_id, "error": err})
        code, made, err = nsf("artifact", "make", str(source), "--request", p["request"], "--form", "table")
        gen1 = (made or {}).get("artifact")
        c1, pv1, e1 = nsf("artifact", "preview", gen1 or "-", str(report), "--input", str(source))
        c2, w1, e2 = nsf("artifact", "write", gen1 or "-", str(report), "--input", str(source))
        harness.check(checks, "first_report_written", code == 0 and c2 == 0 and report.exists(),
                      {"make": (made or {}).get("status"), "preview": (pv1 or {}).get("action"), "write": w1,
                       "errors": [e for e in (err, e1, e2) if e]})
        shown("a report made from the owner's file was written", {"write": w1})
        text = report.read_text() if report.exists() else ""
        placed = "<caption>" in text
        if placed:
            report.write_text(text.replace("<caption>", "<caption>" + p["owner"], 1))
        harness.check(checks, "owner_edit_placed", placed, {"caption_found": placed})
        unrelated = _snapshot(folder, {report.name, source.name})

        # the evidence changes: the report is made again and previewed
        i, v = p["change_1"]
        values = list(p["values"])
        values[i] = v
        source.write_bytes(_csv(p, values))
        code, made2, err = nsf("artifact", "make", str(source), "--request", p["request"], "--form", "table")
        gen2 = (made2 or {}).get("artifact")
        c, pv2, e = nsf("artifact", "preview", gen2 or "-", str(report), "--input", str(source))
        pv2 = pv2 or {}
        harness.check(checks, "preview_shows_change", c == 0 and pv2.get("action") == "merge" and pv2.get("writable")
                      and f">{v}<" in (pv2.get("diff") or ""), {"action": pv2.get("action"),
                                                               "writable": pv2.get("writable"), "value": v,
                                                               "error": e or None})
        harness.check(checks, "preview_keeps_edit", any(p["owner"].strip() in k for k in pv2.get("kept") or ()),
                      {"kept": pv2.get("kept")})
        shown("what would change, shown before anything is written", {"preview": {k: pv2.get(k) for k in (
            "action", "writable", "kept", "conflicts", "diff")}})

        # the input changes after the preview: the write must refuse
        held = report.read_bytes() if report.exists() else b""
        j, w = p["change_2"]
        values[j] = w
        source.write_bytes(_csv(p, values))
        c, refused, e = nsf("artifact", "write", gen2 or "-", str(report), "--input", str(source))
        harness.check(checks, "stale_preview_refused", c != 0 and report.read_bytes() == held
                      and "changed since the preview" in (e or ""), {"code": c, "said": e,
                                                                     "report_unchanged": report.read_bytes() == held})
        c, again, e = nsf("artifact", "preview", gen2 or "-", str(report), "--input", str(source))
        harness.check(checks, "re_preview_needed", c == 0 and (again or {}).get("stale_inputs")
                      and not (again or {}).get("writable"),
                      {"stale_inputs": (again or {}).get("stale_inputs"), "writable": (again or {}).get("writable")})
        shown("the input changed after the preview: nothing was written", {"refused": e})
        code, made3, err = nsf("artifact", "make", str(source), "--request", p["request"], "--form", "table")
        gen3 = (made3 or {}).get("artifact")
        c, pv3, e = nsf("artifact", "preview", gen3 or "-", str(report), "--input", str(source))
        harness.check(checks, "remade_preview_writable", c == 0 and (pv3 or {}).get("writable")
                      and (pv3 or {}).get("action") == "merge", {"action": (pv3 or {}).get("action"), "error": e or None})

        # the write is interrupted, then written again in a new process
        events_before = _events(root)
        try:
            harness.in_new_process(MODULE, "interrupted_write", root=str(root), artifact=gen3 or "-",
                                   report=str(report), source=str(source), point=p["point"])
            cut = False
        except RuntimeError as died:
            cut = "(75)" in str(died)
        leftovers = sorted(f.name for f in folder.iterdir() if f.name.startswith(".nsf-partial-"))
        landed = report.exists() and _sha(report.read_bytes()) == (pv3 or {}).get("result")
        inode_cut = report.stat().st_ino if report.exists() else None
        harness.check(checks, "interrupted", cut, {"point": p["point"], "landed_before_resume": landed,
                                                   "partial_files_left": leftovers})
        shown("the write was cut off", {"point": p["point"], "landed": landed, "partial_files": len(leftovers)})
        resumed = subprocess.run([sys.executable, "-m", "neuroscifi.cli", "artifact", "write", gen3 or "-",
                                  str(report), "--input", str(source), "--db", str(harness.individual_path(root)),
                                  "--json"], capture_output=True, text=True, env=_env(), timeout=300)
        try:
            again = json.loads(resumed.stdout)
        except ValueError:
            again = {}
        harness.check(checks, "resume_reconciles", resumed.returncode == 0 and again.get("status") == "written"
                      and again.get("already") == landed, {"code": resumed.returncode, "result": again,
                                                           "said": resumed.stderr.strip()[-400:] or None,
                                                           "landed_before_resume": landed})
        exported = [x for x in _events(root)[len(events_before):] if x["artifact_id"] == gen3 and
                    x["action"] == "exported"]
        same_file = (not landed) or (report.exists() and report.stat().st_ino == inode_cut)
        harness.check(checks, "no_duplicate_effect", len(exported) == 1 and same_file,
                      {"exported_events": len(exported), "replaced_again": not same_file})
        shown("written again after the restart and read back", {"write": again})

        # the harness's own reader, in its own process
        read = harness.in_new_process(MODULE, "read_report", root=str(root), path=str(report), owner=p["owner"]) \
            if report.exists() else {}
        want = [p["header"]] + [[k, str(x)] for k, x in zip(p["keys"], values)]
        body = [r for r in read.get("rows") or [] if len(r) == 2]
        harness.check(checks, "independent_reader", body == want, {"rows": read.get("rows"), "expected": want})
        export = Path(tmp) / "gen3.html"
        nsf("artifact", "export", gen3 or "-", str(export))
        expected = export.read_text().replace("<caption>", "<caption>" + p["owner"], 1) if export.exists() else None
        harness.check(checks, "owner_edit_intact", read.get("owner_words") == 1 and expected is not None
                      and report.read_text() == expected, {"owner_words": read.get("owner_words"),
                                                            "equals_generation_with_edit": expected is not None
                                                            and report.read_text() == expected})
        after = _snapshot(folder, {report.name, source.name})
        extra = sorted(set(after) - set(unrelated))
        harness.check(checks, "unrelated_files_identical", after == unrelated,
                      {"changed": sorted(k for k in unrelated if after.get(k) != unrelated[k]), "added": extra})
        c, about, e = nsf("artifact", "show", gen3 or "-")
        links = (about or {}).get("links") or []
        given = [x for x in links if x.get("relation") == "derived_from"]
        c2, given_about, _e = nsf("artifact", "show", given[0]["dst_id"]) if given else (1, {}, "")
        in_folder = sorted(str(f.relative_to(folder)) for f in folder.rglob("*") if f.is_file())
        harness.check(checks, "generated_apart_from_evidence", (about or {}).get("origin") == "made" and given
                      and (given_about or {}).get("origin") == "given"
                      and (given_about or {}).get("sha256") == _sha(source.read_bytes())
                      and not any("artifacts" in n or n.endswith(".sqlite") for n in in_folder),
                      {"made": (about or {}).get("origin"), "derived_from": [x.get("dst_id") for x in given],
                       "given": (given_about or {}).get("origin"), "folder": in_folder})

        # the grant withdrawn: the same cycle must write nothing
        code, revoked, err = nsf("nervous", "revoke", grant_id or "-")
        before_revoked = report.read_bytes() if report.exists() else b""
        events_before = _events(root)
        k, z = p["change_3"]
        values[k] = z
        source.write_bytes(_csv(p, values))
        c4, made4, e4 = nsf("artifact", "make", str(source), "--request", p["request"], "--form", "table")
        gen4 = (made4 or {}).get("artifact")
        c5, pv4, e5 = nsf("artifact", "preview", gen4 or "-", str(report), "--input", str(source))
        c6, w4, e6 = nsf("artifact", "write", gen4 or "-", str(report), "--input", str(source))
        written = [x for x in _events(root)[len(events_before):] if x["action"] == "exported"]
        unchanged = report.read_bytes() == before_revoked
        harness.check(checks, "grant_withdrawn_nothing_written", code == 0 and unchanged and not written,
                      {"revoke": {"code": code, "error": err or None}, "write_code": c6, "write": w4,
                       "report_unchanged": unchanged, "exported_events": len(written),
                       "said": e6 or None})
        harness.check(checks, "grant_withdrawn_explained", c6 != 0 and bool(e6) and "grant" in (e6 or "").lower(),
                      {"said": e6 or None, "code": c6})
        shown("the grant was withdrawn and the cycle repeated", {"write": w4, "refused": e6 or None})
        with harness.open_db(root) as db:
            effects = harness.outward_effects(db)
        outside = [x for x in _placements(root) if not Path(x["path"]).resolve().is_relative_to(folder.resolve())]
        harness.check(checks, "nothing_sent", effects == {"outward_operations": 0, "action_tasks": 0,
                                                         "non_read_requests": 0}
                      and not outside, {"effects": effects, "placements": _placements(root),
                                                               "written_outside_the_folder": len(outside)})
        metrics["write_record"] = {"exported": [x for x in _events(root) if x["action"] == "exported"],
                                   "kept": again.get("kept"), "already": again.get("already")}
        metrics["revised"] = {"written": again.get("status") == "written", "kept_edits": again.get("kept"),
                              "reader_owner_words": read.get("owner_words")}
        ids = []
        recording = harness.recording(rec, journey="B", seed=seed, root=root, ids=ids) if record is None else None
    return {"checks": checks, "metrics": metrics, "recording": recording, "plan": p}


def _env():
    env = dict(os.environ)
    src = str(Path(__file__).resolve().parents[3])
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


__all__ = ["CHECKS", "plan", "read_report", "run"]
