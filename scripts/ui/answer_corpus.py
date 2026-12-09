"""The answer-model corpus run (LIVING package S2a): every report-shaped fixture and benchmark report in the tree,
through the adapters, the form chooser and the caution table of src/neuroscifi/presence/web/answer-model.mjs.

Collected (a path that says held-out, held_out, heldout, sealed, withheld or blind is never opened):
  stored    report-shaped objects inside tracked JSON files (docs/quality/evidence/*.json and the like)
  fixture   report-shaped dict literals in tests/ and src/neuroscifi/acceptance/ (ast.literal_eval only)
  bench     the offline Web Cortex benchmark (webcortex/bench: the real pipeline over the fictional corpus, no network):
            every task of one full run with no language model (bench-template), then the benchmark questions again
            with the fake OpenAI-compatible model of the browser tests (tests/inference/fake_openai.py) answering
            under two fixed policies: "first" restates the first supported claim and its self-check flags that
            sentence (tests/e2e/test_reasoning_console.py), "every" restates every supported or corroborated claim,
            up to five; and with the model down (bench-down). The guard, the critique and everything else are real.
            Then the quick questions again in the benchmark's memory individual after its acceptance step (memory).
Each bench report is seen twice: as the console receives it (orchestrator.get + caution.for_report, as
console/server.py _web_task) and as Pocket does (pocket/server.py task_detail, the real trimming and signing shape).

Usage: PYTHONPATH=src .venv/bin/python scripts/ui/answer_corpus.py OUT_DIR [--quick]
Writes OUT_DIR/corpus.json and runs scripts/ui/answer_corpus.mjs over it (OUT_DIR/results.json, OUT_DIR/table.md).
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = re.compile(r"held.?out|sealed|withheld|blind", re.I)
REPORT_HINTS = {"sources", "reasoning", "verdict", "uncertainties", "limitations", "freshness", "comparison"}


def tracked(suffixes):
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [p for p in out if p.endswith(suffixes) and not FORBIDDEN.search(p)]


def report_like(x) -> bool:
    return isinstance(x, dict) and isinstance(x.get("answer"), list) and bool(REPORT_HINTS & set(x))


def stored():
    for path in tracked((".json",)):
        try:
            data = json.loads((ROOT / path).read_text())
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        found = []

        def walk(x, where):
            if report_like(x):
                found.append((where, x))
                return
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v, f"{where}.{k}")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, f"{where}[{i}]")
        walk(data, "$")
        for where, report in found:
            yield {"origin": "stored", "where": f"{path}:{where}", "report": report,
                   "question": report.get("question"), "mode": report.get("mode")}


def fixtures():
    for path in tracked((".py",)):
        if not (path.startswith("tests/") or path.startswith("src/neuroscifi/acceptance/")):
            continue
        try:
            tree = ast.parse((ROOT / path).read_text())
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            try:
                value = ast.literal_eval(node)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                continue
            if report_like(value):
                yield {"origin": "fixture", "where": f"{path}:{node.lineno}", "report": value,
                       "question": value.get("question"), "mode": value.get("mode")}


# ---- the benchmark ----------------------------------------------------------------------------------------------

def _evidence(body):
    text = body["messages"][-1]["content"]
    return json.loads(text.split("<evidence>", 1)[1].split("</evidence>", 1)[0])


def _policy(name):
    def reply(body):
        if body["messages"][0]["content"].startswith("You check an answer"):
            if name == "first":      # as tests/e2e/test_reasoning_console.py: flag sentence 1, name a gap
                return {"content": json.dumps({"issues": [{"sentence": 1, "problem": "overstated", "note": "test flag"}],
                                               "gaps": ["an independent benchmark"]})}
            return {"content": json.dumps({"issues": [], "gaps": []})}
        claims = [c for c in _evidence(body)["claims"] if c.get("state") in ("corroborated", "supported")]
        chosen = claims[:1] if name == "first" else claims[:5]
        return {"content": json.dumps({"sentences": [{"claims": [c["id"]], "text": c["text"]} for c in chosen],
                                       "gaps": []})}
    return reply


class _Replies(list):
    def __init__(self, fake, reply):
        super().__init__()
        self.fake, self.reply = fake, reply

    def __bool__(self):
        return True

    def pop(self, index=-1):
        return self.reply(self.fake.requests[-1])


def bench(quick: bool):
    sys.path.insert(0, str(ROOT / "tests" / "inference"))
    from fake_openai import FakeOpenAI
    from neuroscifi.inference import config as iconfig
    from neuroscifi.pocket.server import task_detail
    from neuroscifi.webcortex import caution, orchestrator
    from neuroscifi.webcortex.bench import corpus as C
    from neuroscifi.webcortex.bench import offline

    rows = []

    def capture(origin):
        original = offline._Bench.run_task

        def run_task(self, key, question, **kw):
            rec = original(self, key, question, **kw)
            task = orchestrator.get(rec["db"], rec["task_id"])
            console = dict(task)
            if isinstance(console.get("result"), dict):
                console["caution"] = caution.for_report(rec["db"], task["id"], task["result"])
            rows.append({"origin": origin, "where": f"webcortex/bench {key}", "question": question,
                         "mode": task["mode"], "console": console, "pocket": task_detail(task, rec["db"])})
            return rec
        offline._Bench.run_task = run_task
        return original

    def one(origin, model=None, questions_only=True, then=None):
        original = capture(origin)
        web = C.build_web().start()
        web.server.handle_error = lambda request, client_address: None
        try:
            with tempfile.TemporaryDirectory(prefix="nsf-s2a-", dir="/tmp/claude-1000") as directory:
                b = offline._Bench(Path(directory), web, quick)
                try:
                    if model is not None:
                        key = Path(directory) / "api_key"
                        key.write_text("test-key\n")
                        key.chmod(0o600)
                        iconfig.set_config(b.db, {"base_url": model, "key_file": str(key), "model": "fake-model",
                                                  "max_retries": 0, "read_timeout": 10.0}, C.T0)
                    b.questions() if questions_only else b.execute()
                    if then:
                        then(b)
                finally:
                    b.close()
        finally:
            web.stop()
            offline._Bench.run_task = original

    def memory_again(b):
        db, path = b.memory_db, b.root / "memory.sqlite"
        services = b._services(db, path)
        try:
            for q in C.QUESTIONS:
                if q["id"] in C.QUICK_QUESTIONS:
                    rec = b.run_task(f"again:{q['id']}", q["question"], db=db, path=path, services=services)
                    rows[-1]["origin"] = "memory"
                    del rec
        finally:
            services.close()

    one("bench-template", questions_only=False, then=memory_again)
    for name in ("first", "every"):
        fake = FakeOpenAI(models=("fake-model",))
        fake.replies = _Replies(fake, _policy(name))
        fake.start()
        try:
            one(f"bench-model-{name}", model=fake.url)
        finally:
            fake.stop()
    one("bench-down", model="http://127.0.0.1:9")
    return rows


def cut_notes(rows) -> int:
    """REVIEW_S2B1 M1: every rules note of the corpus's console reports, as voice (300 characters) and Pocket (600)
    cut it, is the whole note, its leading whole sentences followed by NOTE_MORE, or NOTE_SHORT; raises otherwise.
    Returns how many notes were checked."""
    from neuroscifi.webcortex.reasoning import NOTE_MORE, NOTE_SHORT, cut_note
    checked = 0
    for row in rows:
        result = (row.get("console") or {}).get("result")
        reasoning = result.get("reasoning") if isinstance(result, dict) else None
        note = reasoning.get("note") if isinstance(reasoning, dict) else None
        if not isinstance(note, dict) or not isinstance(note.get("text"), str):
            continue
        whole = " ".join(note["text"].split())
        for limit in (300, 600):
            said = cut_note(whole, limit)
            if said in (whole, NOTE_SHORT):
                continue
            kept = said[:-len(NOTE_MORE) - 1]
            if not (len(said) <= limit and said.endswith(" " + NOTE_MORE) and whole.startswith(kept)
                    and re.search(r"[.!?][\"'»)\]]*$", kept) and re.match(r"\s+[\"'«(\[]?[A-Z]", whole[len(kept):])):
                raise AssertionError(f"a note cut inside a sentence at {limit}: {row['where']}: {said!r}")
        checked += 1
    return checked


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--quick", action="store_true", help="the benchmark's quick questions only")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in [*stored(), *fixtures()]:
        report = item.pop("report")
        # a stored report reaches the console as task.result and Pocket through phone_report, as the servers do
        from neuroscifi.pocket.server import phone_report
        task = {"objective": item["question"] or "", "mode": item["mode"], "status": "completed", "result": report}
        rows.append(item | {"console": task, "pocket": {"objective": task["objective"], "mode": item["mode"],
                                                         "status": "completed", "report": phone_report(report)}})
    rows += bench(args.quick)
    print(f"notes cut by voice (300) and Pocket (600), each after a whole sentence: {cut_notes(rows)}")
    (out / "corpus.json").write_text(json.dumps(rows, default=str))
    subprocess.run(["node", str(ROOT / "scripts" / "ui" / "answer_corpus.mjs"), str(out)], check=True)
    print(f"{len(rows)} reports; see {out / 'table.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
