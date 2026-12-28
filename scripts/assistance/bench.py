#!/usr/bin/env python3
"""Measure the public document workflows of one source tree, the same way for every tree.

The measured tree's source is not edited (only its bytecode is compiled): its own virtual environment runs each
trial, the frozen inputs live in bench_cases.py, and the tracers (bench_tracer/) are attached by an import hook.

    bench.py list                                   the 33 workflows
    bench.py selfcheck --baseline TREE              the copied inputs equal the frozen ones (e00df223)
    bench.py run --tree T --out DIR [--only a,b] [--trials N] [--order forward|reverse] [--label L]
                 [--timeout 180] [--no-tracer]
    bench.py pair --ref TREE --cand TREE --out DIR [--only a,b] [--trials N] [--timeout 180] [--label L]
                                                    two trees back to back, into DIR/ref and DIR/cand
    bench.py overhead --tree T --out DIR [--only dev-filtered,pkt-vail] [--trials 10]   tracers on and off, alternating
    bench.py wrap --id ID --out DIR [--timeout S] [--label L] -- COMMAND...    the same account around any command
    bench.py ask --tree T --out DIR --id ID [--profile bare|install] [--timeout S] QUESTION [FOLLOW-UP...]
                                                    any request, not graded
    bench.py grade DIR TRACE pass|fail --grader NAME --reason TEXT [--amend]    the verdict on an `ask`
    bench.py summarize DIR [DIR...]                 per workflow and per group; --json
    bench.py compare REF_DIR CAND_DIR [--allow-mixed-harness]    verdicts, lost passes first, paired differences; --json

A run is sequential, and a lock refuses a second run, overhead or wrap on this host meanwhile. Every trial is a fresh
process in its own memory-capped systemd scope with an empty HOME, XDG folders, TMPDIR and database under
/tmp/claude-1000, deleted afterwards. DIR gets trials.jsonl (one line per trial, timeouts and crashes included; later
runs append), traces/<trace>.json (every event and traced call), meta.json, and planned.jsonl: every trial a command
is going to run, written before the first one. A planned trial with no line in trials.jsonl reads as `absent`, which
is not verified. Each line carries the SHA-256 of the harness files (`harness`) and, in `context`, the tree's HEAD and
the SHA-256 of `git diff HEAD` plus the untracked files under src/ (`diff_sha256`).

Declared differences from the frozen pass rules (pkt-* only): 1. the "full outcome" rule for all six; 2. pkt-cove's
recipient environment and recipient checks (below); 3. the answer to "Check whether it was revised" must say one of the
product's revision sentences and none the fixture contradicts (truth read from the fixture's listing label and cover).
The frozen "no request was made" assertion is kept for the five plain packets (check no_request).

What a trial line means (all times are time.monotonic(), in seconds; null always has its reason in `unavailable`)
  outcome               verified, failed, timeout (hard limit), crashed (setup or the harness broke, not graded), or
                        absent (planned, never recorded). A cleanup that raises after grading is failed, `cleanup: ...`
  probe                 failed or timed-out live trials (pdf-*, csv-*) only: after the trial's scope ended, one HEAD
                        then one GET of the case's URL with Python's urllib as `bench-probe/1` (no retries, 15 s, 2 KiB
                        of the body read). In `pair` it waits until both trees of that pair have run
  hooks                 traced functions attached, attached but never called, and not in this tree. `navigation` is
                        find and the helpers newer trees split it into; `link_extraction` is links/read
  verified              the frozen pass rule held; for pkt-* the stricter "full outcome" rule, for all six
  product_status        what the product said; false_completion: it said completed and the rule failed
  times.responsiveness_s   request receipt to the first event with verified_document (logged inside its transaction,
                        so just before another reader could see it). Acknowledgements and stages do not count
  times.first_progress_s   request receipt to the first stage event
  times.answer_s        request receipt to the final answer, whatever the verdict
  times.completion_s    request receipt to the final answer in the hands of the asking interface: orchestrator.run()
                        returned (pdf, csv, dev), or the asking phone's research_get read an ended task (pkt).
                        Verified trials only; the others have times.time_to_stop_s and `reason`
  times.setup_s, grading_s, teardown_s    outside the latency. Setup includes the oracle fetch (csv), pairing, and
                        services.build(), which the packet test calls after the submit: here before it, for all groups
  critical_path         exclusive seconds by category on the thread that ran the task, longest first; other_s is the
                        latency less their sum (database writes, waiting on untraced code, plain Python). `network`
                        includes name lookup and robots.txt; `throttle` is the wait between requests to one host;
                        `pocket_http` is the phone waiting for Pocket's bridge
  overlapping           the same for other threads (read-ahead, a render's sub-requests). Never added to the path
  open_calls            timeouts only: the calls that had not returned
  usage                 the task's own counters. dev-follow asks twice and the task starts them again, so usage is the
                        sum of both turns (detail.usage_by_turn); network.exchanges is the independent check on it
  network               the fetch wrapper's counts in the window; body_bytes are decoded bodies of the fetches that
                        succeeded, usage.bytes what the product counted on the wire
  resources             the trial's cgroup: cpu_s (whole process: imports, setup, fixtures, grading), cpu_window_s
                        (the cgroup's CPU inside the latency window), memory_peak_bytes, pids_peak. process_* are this
                        process only. The fixture web, the recipient and Pocket's bridge run inside the same process,
                        and the scratch files are RAM (tmpfs), so all of them count in CPU and memory, in every tree.
                        process_rss_peak_bytes can exceed memory_peak_bytes: shared library pages already in the page
                        cache are charged to another cgroup
  leaks                 after cleanup: other processes in the cgroup, live non-daemon threads, resident set after gc;
                        rss_before_request_bytes is the resident set as the measured window opened
  context               host, revision, load, memory available and cache state when the trial began

Not measurable here: storage bytes of the cgroup (no io controller for user scopes; process_read/write_bytes stand in
for the main process), network bytes counted by the kernel (needs privileges), GPU memory (N/A on GB10). With no model
call the GPU is "not applicable", not zero.

The caches: the process, the database, HOME and the product's web cache are cold. Bytecode is compiled and one unscored
import is made before the first trial, so all trials start alike; the kernel's page cache and the public sites' own
caches are not controlled.

`wrap` runs COMMAND in the same kind of scope with the caller's environment. The command may write a JSON object to the
file named by $NSF_BENCH_RESULT with any of verified, product_status, completion_s, responsiveness_s, answer, reason,
detail; without it the verdict is null, never false. A product process inside it writes its timeline to
traces/<trace>.<pid>.jsonl; the critical path then spans the first submit to the end of the last task.

`ask` sends the words through the console's entry point (_web_submit, then the task is run) in a fresh trial like the
csv ones: live web, an enrolled recipient `laptop` with one granted folder `work`, no viewer. outcome is ungraded and
verified null until `grade` adds a verdict (verdicts.jsonl; trials.jsonl is not rewritten, the last verdict counts).
answers/<trace>/ keeps every full reply (replies.json) and what was saved at the recipient (files/). A second verdict
needs --amend; each verdict keeps the SHA-256 of replies.json and of every saved file.
`--profile bare` (default) is a fresh instance with web access on: no model, no SearXNG. `--profile install` reads,
and only reads, this computer's ~/.config/neuroscifi (setup.json, the key file's path) and the `inference` and
`webcortex` rows of the instance it names, and applies model endpoint, search providers, SearXNG and rendering through
the tree's own set_config. The key is read by the product from the owner's file, never copied, printed or recorded.
Not applied: Brave (its key and usage record live in the owner's folder), memory and vision models, the viewer.

pkt-cove runs with an enrolled recipient `laptop`, a default grant and the phone marked as the owner's own, on every
tree, and is verified only if the packet is at the recipient as well (bytes, mode 0600, the only file, one request).

summarize: each build (tree, revision, diff) apart, with planned and recorded counts; median, and nearest-rank p95
(unstable_percentile below 20 trials). Group figures pool different workflows: never compare them across builds.
verified_per_hour_of_all_attempts is verified trials over the summed wall time of all trials, start of scope to exit:
throughput at concurrency 1, not a speed measure across builds. Costs are totals of ALL attempts over verified ones.
compare: refuses results of different or unrecorded harness files unless --allow-mixed-harness, and warns about a tree
with uncommitted changes. A workflow counts as verified on a side when every trial was; a lower share of verified
trials, or a workflow absent on the candidate, is listed as lost. Speed differences are shown only for workflows
verified in every trial on both sides, with n, median, min, max (standard deviation from n=3); n=1 is not
interpretable. "blocked": verified on neither side, every failure the candidate met was the site refusing or not
answering (HTTP 401, 403, 429, 5xx, timeout, connection, name lookup, robots, limits) AND the probe of every one of
those trials was refused or unanswered too. Without that it is "failed on both (site or product, not determined)".
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import sqlite3
import ssl
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench_cases as cases                         # noqa: E402
import bench_child as child                         # noqa: E402
sys.path.insert(0, str(HERE / "bench_tracer"))
import nsf_bench_tracer as tracing                  # noqa: E402

SCRATCH = Path("/tmp/claude-1000")          # short: a unix socket path must stay under 108 bytes
BROWSERS = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / ".cache/ms-playwright")
MEMORY = "6G"
GRACE = 20                                  # seconds after the hard limit before the scope is killed from outside
GROUPS = ("pdf", "csv", "dev", "pkt", "other")
REFUSED = {"timeout", "connect_failed", "dns_failure", "rate_limited", "blocked_robots"}
SCHEMA = 2
LIVE = ("pdf", "csv")                       # the groups that fetch from public sites
UNANSWERED = ("timeout", "connect_failed", "dns_failure")
PROBE_AGENT, PROBE_SECONDS = "bench-probe/1", 15
NOT_DETERMINED = "failed on both (site or product, not determined)"


# ---- scopes -------------------------------------------------------------------------------------------------------

def scope(unit, command):
    return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={MEMORY}", "-p", "MemorySwapMax=0",
            "--unit", unit, "--", *command]


def unit_state(unit):
    text = subprocess.run(["systemctl", "--user", "show", "-p", "ActiveState,Result,ControlGroup", unit + ".scope"],
                          capture_output=True, text=True).stdout
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def close_scope(unit):
    """Kill whatever outlived the trial. Returns why the kernel or systemd ended the scope, if it did."""
    state = unit_state(unit)
    if state.get("ActiveState") == "active":
        subprocess.run(["systemctl", "--user", "kill", "--signal=SIGKILL", unit + ".scope"], capture_output=True)
        subprocess.run(["systemctl", "--user", "stop", unit + ".scope"], capture_output=True)
    if state.get("ActiveState") == "failed":
        subprocess.run(["systemctl", "--user", "reset-failed", unit + ".scope"], capture_output=True)
    return state.get("Result") if state.get("Result") not in ("success", None, "") else None


def scratch_environment(root, trace, sink, traced):
    dirs = {"HOME": "h", "XDG_CONFIG_HOME": "h/.config", "XDG_DATA_HOME": "h/.local/share",
            "XDG_STATE_HOME": "h/.local/state", "XDG_CACHE_HOME": "h/.cache", "XDG_RUNTIME_DIR": "r", "TMPDIR": "t"}
    for part in dirs.values():
        (root / part).mkdir(mode=0o700, parents=True, exist_ok=True)
    return ({k: str(root / part) for k, part in dirs.items()}
            | {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "PLAYWRIGHT_BROWSERS_PATH": BROWSERS}
            | tracer_environment(trace, sink, traced, ""))


def tracer_environment(trace, sink, traced, path):
    return {"PYTHONPATH": os.pathsep.join(p for p in (str(HERE / "bench_tracer"), path) if p),
            "NSF_BENCH_TRACE": trace, "NSF_BENCH_TRACER": "1" if traced else "0", "NSF_BENCH_SINK": str(sink)}


# ---- context ------------------------------------------------------------------------------------------------------

def harness():
    """SHA-256 over the harness files that decide a result, read as they are on disk now."""
    files = [HERE / n for n in ("bench.py", "bench_cases.py", "bench_child.py")] + sorted((HERE / "bench_tracer").glob("*.py"))
    digest = hashlib.sha256()
    for path in files:
        digest.update(f"{path.relative_to(HERE)}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def revision(tree):
    def git(*args):
        done = subprocess.run(["git", "--no-optional-locks", "-C", str(tree), *args], capture_output=True)
        return done.stdout if done.returncode == 0 else None
    head, status = git("rev-parse", "HEAD"), git("status", "--short")
    diff = git("diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z", "--", "src")
    out = {"tree": str(tree), "revision": head.decode().strip() if head else None,
           "dirty": len(status.splitlines()) if status is not None else None, "modified": None, "diff_sha256": None,
           "helpers_sha256": {}}
    if diff is not None and untracked is not None:
        names = sorted(n for n in untracked.split(b"\0") if n)
        digest = hashlib.sha256(diff)
        for name in names:
            path = Path(tree) / os.fsdecode(name)
            digest.update(name + b"\0" + (hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"-"))
        out |= {"modified": bool(diff or names), "diff_sha256": digest.hexdigest()}
    for name in ("tests/nervous/mesh/mesh_testkit.py", "tests/test_pocket_research.py",
                 "src/neuroscifi/webcortex/fixtureweb.py"):
        path = Path(tree) / name
        if path.is_file():
            out["helpers_sha256"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def context(source, version, model):
    memory = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    return source | {
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "host": platform.node(),
        "kernel": platform.release(), "cpus": os.cpu_count(), "python": version, "model_configured": model,
        "browser_path": BROWSERS, "concurrency": 1, "cache_state": "cold process, database, HOME and web cache; warm "
        "bytecode; kernel page cache not controlled", "gpu_sampling_interval_s": tracing.GPU_INTERVAL,
        "loadavg": list(os.getloadavg()), "memory_available_bytes": int(memory["MemAvailable"].split()[0]) * 1024}


def append(out, line, name="trials.jsonl"):
    with (out / name).open("a") as file:
        file.write(json.dumps(line, default=str) + "\n")


def plan(out, case, number, tree, label, group=None):
    """Write down a trial before it runs; returns its trace. One that never gets its line reads as absent."""
    trace = uuid.uuid4().hex
    append(out, {"trace": trace, "id": case, "group": group or cases.CASES[case][0], "trial": number, "label": label,
                 "harness": harness(), "context": revision(tree) if tree else {"tree": None, "revision": None}},
           "planned.jsonl")
    return trace


# ---- an independent client, for failed live trials -----------------------------------------------------------------

def probe_error(error):
    reason = getattr(error, "reason", error) if isinstance(error, urllib.error.URLError) else error
    for kind, name in ((TimeoutError, "timeout"), (socket.gaierror, "dns_failure"), (ssl.SSLError, "tls_error"),
                       (ConnectionError, "connect_failed"), (OSError, "connect_failed")):
        if isinstance(reason, kind):
            return name
    return type(reason).__name__


def probe(url, opener=urllib.request.urlopen):
    """What a plain client on this host gets from `url` now: one HEAD, then one GET, no retries."""
    out = {"url": url, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "client": PROBE_AGENT}
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(url, method=method, headers={"User-Agent": PROBE_AGENT})
        try:
            with opener(request, timeout=PROBE_SECONDS) as response:
                if method == "GET":
                    response.read(2048)
                out[method.lower()] = {"status": response.status}
        except urllib.error.HTTPError as error:
            out[method.lower()] = {"status": error.code}
            error.close()
        except Exception as error:
            out[method.lower()] = {"error": probe_error(error)}
    return out


def probe_refused(line):
    said = get(line, "probe", "get") or {}
    status = said.get("status") or 0
    return status in (401, 403, 429) or status >= 500 or said.get("error") in UNANSWERED


def commit(out, line):
    """Probe a failed live trial (its scope has ended, so outside every measured window), then record it."""
    if line["outcome"] in ("failed", "timeout") and line["group"] in LIVE:
        group, inputs = cases.CASES[line["id"]]
        line["probe"] = probe(inputs[1] if group == "pdf" else cases.csv_url(inputs[1]))
    append(out, line)
    print(brief(line), flush=True)


# ---- this computer's install, read and never written ---------------------------------------------------------------

def owner_install(config=None):
    """The saved model and web settings of this computer's install and the path of the model's key file. Reads only."""
    config = Path(config or Path.home() / ".config/neuroscifi")
    try:
        saved = Path(json.loads((config / "setup.json").read_text())["db"])
        log = Path(f"{saved}-wal")
        # immutable: SQLite then creates no -wal or -shm; only safe while there is no write-ahead log to read
        mode = "mode=ro" if log.exists() and log.stat().st_size else "immutable=1"
        db = sqlite3.connect(f"file:{urllib.request.pathname2url(str(saved))}?{mode}", uri=True)
        try:
            rows = dict(db.execute("SELECT key, value FROM meta WHERE key IN ('inference', 'webcortex')"))
        finally:
            db.close()
        model, web = (json.loads(rows.get(key) or "{}") for key in ("inference", "webcortex"))
    except (OSError, KeyError, ValueError, sqlite3.Error) as error:
        raise SystemExit(f"--profile install: this computer's install could not be read ({type(error).__name__})") from None
    key = Path(model.get("key_file") or config / "inference/api_key")
    notes = {"memory and vision models": "not part of this profile"}
    if (config / "search/brave.key").exists():
        notes["brave"] = ("the install has a Brave key; it is not used here: the product keeps a usage record beside "
                          "the key and each query spends the owner's allowance, so SearXNG leads")
    return {"inference": model, "web": {k: web[k] for k in child.WEB_SETTINGS if k in web},
            "key_file": str(key) if key.is_file() else None, "not_applied": notes}


def note_run(out, facts):
    path = out / "meta.json"
    meta = json.loads(path.read_text()) if path.exists() else {"schema": 1, "runs": []}
    meta["runs"].append(facts)
    path.write_text(json.dumps(meta, indent=1, default=str) + "\n")


# ---- run ----------------------------------------------------------------------------------------------------------

def prepare(tree):
    """The tree's python and what it reports, after compiling its bytecode and one unscored import."""
    python = tree / ".venv/bin/python"
    if not python.exists():
        raise SystemExit(f"no {python}")
    compiled = subprocess.run([str(python), "-m", "compileall", "-q", str(tree / "src/neuroscifi"),
                               str(tree / "tests/nervous"), str(tree / "tests/test_pocket_research.py")],
                              stdout=subprocess.DEVNULL, check=False)
    if compiled.returncode:
        print(f"warning: compileall failed in {tree}; the first trials may pay for compiling", file=sys.stderr)
    root = Path(tempfile.mkdtemp(prefix="nb", dir=SCRATCH))
    unit = "nsfb-warm-" + uuid.uuid4().hex[:12]
    environment = scratch_environment(root, "warm", root, True)
    try:
        subprocess.run(scope(unit, ["env", "-i", *(f"{k}={v}" for k, v in environment.items()), str(python),
                                    str(HERE / "bench_child.py"), "--import-only", str(tree), str(root),
                                    str(root / "none"), "120"]), check=True, timeout=150)
        code = ("import sys, time; from pathlib import Path; from neuroscifi.instance import store; "
                "from neuroscifi.inference import config; db = store.create(Path(sys.argv[1]), time.time()); "
                "print(sys.version.split()[0], bool(config.get_config(db).base_url))")
        said = subprocess.run(scope(unit + "b", ["env", "-i", *(f"{k}={v}" for k, v in environment.items()
                                                                if not k.startswith("NSF_BENCH")),
                                                 str(python), "-c", code, str(root / "probe.sqlite")]),
                              capture_output=True, text=True, timeout=60)
        words = said.stdout.split()
    finally:
        close_scope(unit)
        shutil.rmtree(root, ignore_errors=True)
    return python, words[0] if words else None, words[1] == "True" if len(words) == 2 else None


def trial(trace, case, number, tree, python, facts, out, limit, traced, label, questions=None, install=None):
    """Run one planned trial and return its line, not yet recorded."""
    unit, sink = "nsfb-" + trace[:16], out / "traces"
    line = {"schema": SCHEMA, "trace": trace, "id": case, "group": "other" if questions else cases.CASES[case][0],
            "trial": number, "label": label, "tracers": traced, "timeout_s": limit, "harness": harness(),
            "context": context(revision(tree), *facts[1:])}
    root = Path(tempfile.mkdtemp(prefix="nb", dir=SCRATCH))
    result, log = root / "result.json", root / "log"
    if questions:
        (root / "questions.json").write_text(json.dumps(questions))
        if install:
            (root / "install.json").write_text(json.dumps(install))
    environment = scratch_environment(root, trace, sink, traced)
    command = scope(unit, ["env", "-i", *(f"{k}={v}" for k, v in environment.items()), str(python),
                           str(HERE / "bench_child.py"), "--ask" if questions else case, str(tree), str(root), str(result), str(limit)])
    started, killed, outside = time.monotonic(), False, {}
    try:
        with log.open("wb") as stream:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)
            try:
                process.wait(limit + GRACE)
            except subprocess.TimeoutExpired:
                killed = True
                outside = observe(unit)
                close_scope(unit)
                process.kill()
                process.wait()
        wall = time.monotonic() - started
        why = close_scope(unit)
        if result.exists():
            said = json.loads(result.read_text())
            line |= said["record"]
            timeline = said["timeline"]
        else:
            reason = {"error": f"exit {process.returncode}" + (f", scope {why}" if why else ""), "limitations": [],
                      "failures": [], "log": log.read_text(errors="replace")[-2000:]}
            line |= {"outcome": "timeout" if killed else "crashed", "verified": False, "product_status": None,
                     "false_completion": False, "answer": None, "reason": reason, "checks": {}, "detail": {},
                     "times": dict.fromkeys(("answer_s", "completion_s", "time_to_stop_s", "responsiveness_s", "first_progress_s",
                                             "setup_s", "grading_s", "teardown_s")), "critical_path": None,
                     "other_s": None, "overlapping": None, "usage": None, "network": None, "model": None, "gpu": None,
                     "leaks": None, "resources": outside.get("resources"),
                     "unavailable": outside.get("unavailable", {}) | {
                         "record": "the trial process wrote no record; only what the parent saw is here"}}
            timeline = {}
        if questions:
            kept = out / "answers" / trace
            kept.mkdir(parents=True)
            for name in ("replies.json", "files"):
                if (root / "w" / name).exists():
                    shutil.move(root / "w" / name, kept / name)
    finally:
        close_scope(unit)
        shutil.rmtree(root, ignore_errors=True)
    line["times"]["wall_s"] = round(wall, 6)
    others = sorted(p.name for p in sink.glob(trace + ".*.jsonl"))
    if others:
        line["subprocess_traces"] = others
    (sink / f"{trace}.json").write_text(json.dumps({"trace": trace, "id": case, "trial": number} | timeline, default=str))
    return line


def observe(unit):
    """The account of a scope whose main process no longer answers, read from outside before it is killed."""
    group = Path("/sys/fs/cgroup") / unit_state(unit).get("ControlGroup", "").lstrip("/")
    unavailable = {}
    if not (group / "cpu.stat").exists():
        return {}
    return {"resources": child.group_resources(group, unavailable), "unavailable": unavailable}


def brief(line):
    times = line["times"]
    seconds = times.get("completion_s") or times.get("time_to_stop_s") or times.get("answer_s")
    first = times.get("responsiveness_s")
    text = (f"{line['id']:<13} {str(line['trial']):<3} {line['outcome']:<9} "
            f"{'-' if seconds is None else format(seconds, '.3f'):>8} s  "
            f"first {'-' if first is None else format(first, '.3f'):>7}  {line['product_status'] or '-'}")
    if not line["verified"]:
        reason = line["reason"] or {}
        text += "  " + "; ".join([*([reason["error"]] if reason.get("error") else []),
                                  *(str(f.get("code")) + (f" {f['status']}" if f.get("status") else "")
                                    for f in reason.get("failures") or []), *(reason.get("limitations") or [])])[:150]
    if line["false_completion"]:
        text += "  FALSE COMPLETION"
    return text


def chosen(only):
    ids = [i.strip() for i in only.split(",") if i.strip()] if only else list(cases.CASES)
    unknown = [i for i in ids if i not in cases.CASES]
    if unknown:
        raise SystemExit(f"unknown workflow: {', '.join(unknown)} (see `bench.py list`)")
    return ids


def ready(args):
    out, tree = Path(args.out).resolve(), Path(args.tree).resolve()
    (out / "traces").mkdir(parents=True, exist_ok=True)
    source = revision(tree)
    python, version, model = prepare(tree)
    return out, tree, python, (source, version, model)


def finish(out, args, facts, ids, started, lines, tree=None):
    note_run(out, {"command": args.command, "label": args.label, "ids": ids, "trials": args.trials,
                   "harness_sha256": harness(),
                   "started_utc": started, "timeout_s": args.timeout, "elapsed_s": round(sum(
                       line["times"]["wall_s"] for line in lines), 3), "revision_after": revision(Path(tree or args.tree).resolve()),
                   "context": context(*facts), "harness": revision(HERE), "memory_max": MEMORY})


def run(args):
    ids = chosen(args.only)
    ids = ids[::-1] if args.order == "reverse" else ids
    out, tree, python, facts = ready(args)
    started, lines = datetime.now(timezone.utc).isoformat(timespec="seconds"), []
    planned = [(plan(out, case, number, tree, args.label), case, number)
               for number in range(1, args.trials + 1) for case in ids]
    try:
        for trace, case, number in planned:
            lines.append(trial(trace, case, number, tree, python, facts, out, args.timeout, not args.no_tracer, args.label))
            commit(out, lines[-1])
    finally:
        finish(out, args, facts, ids, started, lines)
    print(f"{sum(line['verified'] for line in lines)} of {len(lines)} verified")


def overhead(args):
    """The same workflow with and without tracers, in alternating pairs whose first member alternates too."""
    ids = chosen(args.only)
    out, tree, python, facts = ready(args)
    started, lines = datetime.now(timezone.utc).isoformat(timespec="seconds"), []
    planned = {(case, number, traced): plan(out, case, number, tree, args.label)
               for case in ids for number in range(1, args.trials + 1) for traced in (True, False)}
    try:
        for case in ids:
            pairs, broken = [], 0
            for number in range(1, args.trials + 1):
                pair = {}
                for traced in (True, False) if number % 2 else (False, True):
                    line = trial(planned[case, number, traced], case, number, tree, python, facts, out, args.timeout,
                                 traced, args.label)
                    lines.append(line)
                    commit(out, line)
                    pair[traced] = line["times"]["completion_s"]
                if None in pair.values():
                    broken += 1
                else:
                    pairs.append(pair)
            if len(pairs) < 2:
                print(f"{case}: {broken} of {args.trials} pairs had an unverified trial; nothing to compare")
                continue
            on, off = [p[True] for p in pairs], [p[False] for p in pairs]
            gaps = [a - b for a, b in zip(on, off)]
            low, _, high = statistics.quantiles(gaps, n=4)
            print(f"{case}: {len(pairs)} pairs ({broken} unusable). Median {statistics.median(on)*1000:.1f} ms on, "
                  f"{statistics.median(off)*1000:.1f} ms off. Paired difference: median "
                  f"{statistics.median(gaps)*1000:+.1f} ms ({statistics.median(gaps)/statistics.median(off)*100:+.1f} %), "
                  f"mean {statistics.mean(gaps)*1000:+.1f} ms, standard error "
                  f"{statistics.stdev(gaps)/math.sqrt(len(gaps))*1000:.1f} ms, quartiles {low*1000:+.1f} to "
                  f"{high*1000:+.1f} ms. Standard deviation {statistics.stdev(on)*1000:.1f} ms on, "
                  f"{statistics.stdev(off)*1000:.1f} ms off.", flush=True)
    finally:
        finish(out, args, facts, ids, started, lines)


def pair_order(ids, trials):
    """[(trial, case, (first side, second side))]: which tree goes first alternates from one workflow to the next and
    from one trial to the next (ref-cand, cand-ref, ...), so neither side is always the warmer or the later one."""
    return [(number, case, ("ref", "cand") if (number - 1 + index) % 2 == 0 else ("cand", "ref"))
            for number in range(1, trials + 1) for index, case in enumerate(ids)]


def pair(args):
    ids = chosen(args.only)
    sides = {}
    for name in ("ref", "cand"):
        out, tree = Path(args.out).resolve() / name, Path(getattr(args, name)).resolve()
        (out / "traces").mkdir(parents=True, exist_ok=True)
        python, version, model = prepare(tree)
        sides[name] = {"out": out, "tree": tree, "python": python, "facts": (revision(tree), version, model), "lines": []}
    order = pair_order(ids, args.trials)
    planned = {(number, case, name): plan(side["out"], case, number, side["tree"], args.label)
               for number, case, _ in order for name, side in sides.items()}
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        for number, case, first in order:
            ran = []
            try:
                for name in first:
                    side = sides[name]
                    ran.append((side, trial(planned[number, case, name], case, number, side["tree"], side["python"],
                                            side["facts"], side["out"], args.timeout, True, args.label)))
            finally:            # recorded after both ran, so a probe never comes between the two
                for side, line in ran:
                    side["lines"].append(line)
                    print(f"{side['out'].name:<5}", end="")
                    commit(side["out"], line)
    finally:
        for side in sides.values():
            finish(side["out"], args, side["facts"], ids, started, side["lines"], side["tree"])
    for name, side in sides.items():
        print(f"{name}: {sum(line['verified'] for line in side['lines'])} of {len(side['lines'])} verified, {side['out']}")


def ask(args):
    args.trials = 1
    install = owner_install() if args.profile == "install" else None
    out, tree, python, facts = ready(args)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    trace = plan(out, args.id, args.trial, tree, args.label, "other")
    line = trial(trace, args.id, args.trial, tree, python, facts, out, args.timeout, True, args.label, args.question,
                 install)
    line["profile"] = args.profile
    if install:
        line["context"]["model_configured"] = bool(get(line, "detail", "profile", "model_endpoint"))
    append(out, line)
    finish(out, args, facts, [args.id], started, [line])
    print(brief(line))
    print(f"trace {line['trace']}\nreplies and saved files: {out / 'answers' / line['trace']}")


def grade(args):
    if not any(line["trace"] == args.trace and line["outcome"] == "ungraded" and
               "questions" in (line.get("detail") or {}) for line in rows(args.dir, "trials.jsonl")):
        raise SystemExit("no ungraded `ask` trial with that trace here; fixed workflows and cut trials keep their verdict")
    if not (args.grader or "").strip() or not (args.reason or "").strip():
        raise SystemExit("grade needs --grader and --reason")
    before = [v for v in rows(args.dir, "verdicts.jsonl") if v["trace"] == args.trace]
    if before and not args.amend:
        raise SystemExit("that trace has a verdict already; to change it, say --amend with the reason")
    kept = Path(args.dir) / "answers" / args.trace
    hashes = {str(p.relative_to(kept)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(kept.rglob("*")) if p.is_file() and not p.is_symlink()}
    append(Path(args.dir), {"trace": args.trace, "verified": args.verdict == "pass", "reason": args.reason,
                            "grader": args.grader, "amended": bool(before), "sha256": hashes,
                            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}, "verdicts.jsonl")


# ---- wrap ---------------------------------------------------------------------------------------------------------

def supervise(result, limit, command):
    """Inside the scope: run the command, then read this cgroup. Its own python (about 15 MB) is in the figures."""
    group = child.cgroup_dir()
    before = child.cpu_seconds(group)
    started, timed_out, code, error = time.monotonic(), False, None, None
    try:
        process = subprocess.Popen(command, start_new_session=True)
        try:
            code = process.wait(limit)
        except subprocess.TimeoutExpired:
            timed_out = True
    except OSError as failure:
        error = f"{type(failure).__name__}: {failure}"
    ended = time.monotonic()
    unavailable = {"leaks.threads": "threads of a wrapped command cannot be told apart after it ended",
                   "leaks.rss_after_gc_bytes": "the wrapped command has ended"}
    resources = child.group_resources(group, unavailable)
    resources["cpu_window_s"] = round(child.cpu_seconds(group) - before, 6)
    child.write(Path(result), {"started": started, "ended": ended, "exit": code, "timed_out": timed_out, "error": error,
                               "resources": resources, "unavailable": unavailable,
                               "leaks": {"processes": child.leftovers(group), "threads": None,
                                         "rss_after_gc_bytes": None}})
    if timed_out:
        os.killpg(process.pid, signal.SIGKILL)
    raise SystemExit(124 if timed_out else 127 if error else code if code >= 0 else 128 - code)


def read_timeline(paths):
    found = defaultdict(list)
    for path in paths:
        for text in path.read_text().splitlines():
            row = json.loads(text)
            row["thread"] = (row["pid"], row.get("thread"))
            found[row["type"]].append(row)
    return found


def wrap(args):
    if not args.argv:
        raise SystemExit("wrap needs a command after --")
    out = Path(args.out).resolve()
    sink = out / "traces"
    sink.mkdir(parents=True, exist_ok=True)
    trace = uuid.uuid4().hex
    unit = "nsfb-" + trace[:16]
    root = Path(tempfile.mkdtemp(prefix="nw", dir=SCRATCH))
    account, verdict = root / "account.json", root / "verdict.json"
    source = revision(Path(args.tree).resolve()) if args.tree else {"tree": None, "revision": None, "dirty": None}
    group = args.id.split("-")[0]
    append(out, {"trace": trace, "id": args.id, "group": group if group in GROUPS else "other", "trial": args.trial,
                 "label": args.label, "harness": harness(), "context": source}, "planned.jsonl")
    line = {"schema": SCHEMA, "trace": trace, "id": args.id, "group": group if group in GROUPS else "other",
            "trial": args.trial, "label": args.label, "tracers": True, "timeout_s": args.timeout, "harness": harness(),
            "context": context(source, None, None) | {"cache_state": "decided by the wrapped command"}}
    environment = os.environ | tracer_environment(trace, sink, True, os.environ.get("PYTHONPATH", "")) | {
        "NSF_BENCH_RESULT": str(verdict)}
    started = time.monotonic()
    try:
        done = subprocess.run(scope(unit, [sys.executable, str(HERE / "bench.py"), "_supervise", str(account),
                                           str(args.timeout), *args.argv]), env=environment)
        wall = time.monotonic() - started
        why = close_scope(unit)
        seen = json.loads(account.read_text()) if account.exists() else None
        said = json.loads(verdict.read_text()) if verdict.exists() else {}
    finally:
        close_scope(unit)
        shutil.rmtree(root, ignore_errors=True)
    unavailable = {"context.python": "chosen by the wrapped command", "context.model_configured": "not asked",
                   "times.setup_s": "inside the command", "times.grading_s": "inside the command",
                   "times.teardown_s": "inside the command", "usage": "read it from the command's detail, if it gives it",
                   "network.os_bytes": "per-process network bytes need privileges"}
    if not args.tree:
        unavailable["context.revision"] = "no --tree given"
    if seen is None:
        unavailable["resources"] = "the supervisor was killed before it could read the cgroup" + (f" ({why})" if why else "")
        seen = {"resources": None, "unavailable": {}, "leaks": None, "timed_out": False, "exit": done.returncode, "error": why}
    unavailable |= seen["unavailable"]
    verified = said.get("verified")
    if verified is None:
        unavailable["verified"] = "the command wrote no verdict to $NSF_BENCH_RESULT"
    outcome = ("timeout" if seen["timed_out"] else "crashed" if seen["exit"] != 0 and verified is None
               else {True: "verified", False: "failed", None: "ungraded"}[verified])
    if outcome == "verified" and seen["exit"] != 0:     # a command that then failed has not verified anything
        outcome, verified = "failed", False
    verified = False if outcome in ("timeout", "crashed") else verified

    found = read_timeline(sorted(sink.glob(trace + ".*.jsonl")))
    spans, tasks = found["span"], [s for s in found["span"] if s["category"] == "task"]
    submits = [s for s in spans if s["category"] == "submit"]
    where, first, progress = {"critical_path": None, "other_s": None, "overlapping": None}, None, None
    network = model = gpu = None
    if tasks and submits:
        begin, last = min(s["start"] for s in submits), max(tasks, key=lambda s: s["end"])
        where = tracing.analyse(spans, begin, last["end"], last["thread"])
        useful = [e["t"] for e in found["event"] if e["detail"].get("verified_document") and e["t"] >= begin]
        stages = [e["t"] for e in found["event"] if e["kind"] == "stage" and e["t"] >= begin]
        first = round(min(useful) - begin, 6) if useful else None
        progress = round(min(stages) - begin, 6) if stages else None
        network = child.network_account([s for s in spans if s["start"] >= begin], unavailable)
        where["window_s"] = round(last["end"] - begin, 6)
    else:
        unavailable |= dict.fromkeys(("critical_path", "other_s", "overlapping", "network"), "no traced product process submitted and ran a task")
    if spans:
        calls = [s for s in spans if s["category"] == "model"]
        model = child.model_account(calls, unavailable)
        gpu = child.gpu_account(found["gpu"], bool(calls), unavailable)
    else:
        unavailable |= dict.fromkeys(("model", "gpu"), "no traced product process")
    completion = said.get("completion_s")
    if completion is None:
        unavailable["times.completion_s"] = "the command reported none; wall_s is the whole command"
        unavailable["times.time_to_stop_s"] = unavailable["times.completion_s"]
    unavailable |= {k: "the command reported none" for k in ("product_status", "answer") if said.get(k) is None}
    if progress is None:
        unavailable["times.first_progress_s"] = "no stage event from a traced process"
    responsiveness = said.get("responsiveness_s", first)
    if responsiveness is None:
        unavailable["times.responsiveness_s"] = "neither reported by the command nor seen in a traced process"
    good = verified is True
    if completion is not None:
        unavailable["times.time_to_stop_s" if good else "times.completion_s"] = "see the other of the two"
    line |= {"outcome": outcome, "verified": verified, "product_status": said.get("product_status"),
             "false_completion": said.get("product_status") == "completed" and verified is False,
             "answer": str(said["answer"])[:300] if said.get("answer") else None,
             "reason": None if good else {"error": seen["error"] or (f"hard limit of {args.timeout:g} s" if seen["timed_out"] else f"exit {seen['exit']}"), "limitations": [],
                                          "failures": [], "said": said.get("reason")},
             "checks": {}, "detail": said.get("detail") or {},
             "times": {"completion_s": completion if good else None, "time_to_stop_s": None if good else completion,
                       "responsiveness_s": responsiveness, "first_progress_s": progress, "setup_s": None,
                       "grading_s": None, "teardown_s": None, "wall_s": round(wall, 6),
                       "command_s": round(seen["ended"] - seen["started"], 6) if "ended" in seen else None},
             **where, "usage": None, "network": network, "model": model, "gpu": gpu, "resources": seen["resources"],
             "leaks": seen["leaks"], "exit": seen["exit"], "unavailable": unavailable,
             "subprocess_traces": sorted(p.name for p in sink.glob(trace + ".*.jsonl"))}
    append(out, line)
    print(brief(line), file=sys.stderr)
    raise SystemExit(done.returncode)


# ---- summarize and compare ----------------------------------------------------------------------------------------

def rows(directory, name):
    path = Path(directory) / name
    return [json.loads(text) for text in path.read_text().splitlines() if text.strip()] if path.exists() else []


def absent(planned):
    """The line of a trial that was planned and never recorded: not verified, nothing measured."""
    return planned | {
        "schema": SCHEMA, "outcome": "absent", "verified": False, "false_completion": False, "product_status": None,
        "reason": {"error": "planned but never recorded", "limitations": [], "failures": []}, "detail": {},
        "times": dict.fromkeys(("answer_s", "completion_s", "time_to_stop_s", "responsiveness_s")) | {"wall_s": 0.0}}


def load(directory):
    lines, planned = rows(directory, "trials.jsonl"), rows(directory, "planned.jsonl")
    if not lines and not planned:
        raise SystemExit(f"no trials in {directory}")
    given = defaultdict(list)
    for verdict_line in rows(directory, "verdicts.jsonl"):
        given[verdict_line["trace"]].append(verdict_line)
    recorded, known = {line["trace"] for line in lines}, {p["trace"] for p in planned}
    lines += [absent(p) for p in planned if p["trace"] not in recorded]
    for line in lines:
        line["planned"] = line["trace"] in known
        if line["trace"] in given and line["outcome"] == "ungraded":
            last, times = given[line["trace"]][-1], line["times"]
            good = last["verified"]
            line |= {"verified": good, "outcome": "verified" if good else "failed",
                     "false_completion": line["product_status"] == "completed" and not good,
                     "amended": len(given[line["trace"]]) > 1}
            times["completion_s" if good else "time_to_stop_s"] = times["answer_s"]
    return lines


def spread(values):
    known = sorted(v for v in values if v is not None)
    if not known:
        return {"n": 0, "median": None, "p95": None}
    return {"n": len(known), "median": round(statistics.median(known), 6),
            "p95": known[math.ceil(.95 * len(known)) - 1], **({"unstable_percentile": True} if len(known) < 20 else {})}


def get(line, *path):
    for key in path:
        line = line.get(key) if isinstance(line, dict) else None
    return line


def total(lines, *path):
    """The sum over all attempts, or None when one of them did not measure it (a partial sum would look cheap)."""
    values = [get(line, *path) for line in lines]
    return None if None in values or not values else sum(values)


def summary(lines):
    verified = [line for line in lines if line["verified"]]
    peaks = [v for v in (get(line, "resources", "memory_peak_bytes") for line in lines) if v is not None]
    wall = sum(line["times"]["wall_s"] for line in lines)
    out = {"n": len(lines), "verified": len(verified), "false_completions": sum(line["false_completion"] for line in lines),
           "outcomes": {k: sum(line["outcome"] == k for line in lines) for k in sorted({x["outcome"] for x in lines})},
           "completion_s": spread(get(line, "times", "completion_s") for line in verified),
           "responsiveness_s": spread(get(line, "times", "responsiveness_s") for line in verified),
           "time_to_stop_s": spread(get(line, "times", "time_to_stop_s") for line in lines if not line["verified"]),
           "slowest": [{"id": line["id"], "trace": line["trace"], "seconds": line["times"]["completion_s"]}
                       for line in sorted((v for v in verified if v["times"]["completion_s"] is not None),
                                          key=lambda x: -x["times"]["completion_s"])[:3]],
           "wall_s": round(wall, 3),
           "verified_per_hour_of_all_attempts": round(len(verified) / wall * 3600, 1) if wall else None,
           "memory_peak_bytes": {"n": len(peaks), "max": max(peaks), "median": statistics.median(peaks)} if peaks else None}
    costs = {"cpu_s": ("resources", "cpu_s"), "cpu_window_s": ("resources", "cpu_window_s"),
             "bytes": ("usage", "bytes"), "requests": ("usage", "requests"), "body_bytes": ("network", "body_bytes")}
    out["cost_per_verified"], out["cost_totals"], out["cost_unmeasured"] = {}, {}, {}
    for name, path in costs.items():
        amount = total(lines, *path)
        out["cost_totals"][name] = round(amount, 3) if amount is not None else None
        out["cost_per_verified"][name] = round(amount / len(verified), 3) if amount is not None and verified else None
        lacking = sum(get(line, *path) is None for line in lines)
        if lacking:
            out["cost_unmeasured"][name] = f"{lacking} of {len(lines)} attempts did not measure it"
    return out


def grouped(lines):
    by = defaultdict(list)
    for line in lines:
        by[line["id"]].append(line)
    return dict(sorted(by.items(), key=lambda kv: (GROUPS.index(kv[1][0]["group"]), kv[0])))


def number(value, form=".3f", scale=1):
    return "-" if value is None else format(value * scale, form)


def build_of(line):
    return tuple(get(line, "context", key) for key in ("tree", "revision", "diff_sha256"))


def named(lines):
    return ", ".join(f"{x['id']}#{x['trial']}" for x in lines)


def account(lines):
    """What the verdict columns do not show."""
    planned = [x for x in lines if x.get("planned")]
    return {"planned": len(planned) if planned else None, "recorded": sum(x["outcome"] != "absent" for x in lines),
            "absent": [x for x in lines if x["outcome"] == "absent"],
            "ungraded": [x for x in lines if x["outcome"] == "ungraded"],
            "amended_verdicts": sum(bool(x.get("amended")) for x in lines),
            "cleanup_failures": [x for x in lines if str(get(x, "reason", "error") or "").startswith("cleanup:")],
            "leaked": [x for x in lines if get(x, "leaks", "processes") or get(x, "leaks", "threads")]}


def account_text(lines):
    a = account(lines)
    out = [f"planned {'not written down' if a['planned'] is None else a['planned']}, recorded {a['recorded']}"
           + (f", ABSENT {len(a['absent'])}: {named(a['absent'])}" if a["absent"] else ""),
           f"amended verdicts: {a['amended_verdicts']}"]
    for key, label in (("ungraded", "ungraded (counted as not verified)"), ("cleanup_failures", "CLEANUP FAILED"),
                       ("leaked", "LEFT PROCESSES OR THREADS BEHIND")):
        if a[key]:
            out.append(f"{label}: {named(a[key])}")
    if not a["leaked"]:
        out.append("leftover processes or threads: none")
    return "\n".join(out)


def summarize(args):
    lines = [line for directory in args.dirs for line in load(directory)]
    builds = defaultdict(list)
    for line in lines:
        builds[build_of(line)].append(line)
    out = []
    for key, mine in builds.items():
        workflows = {k: summary(v) for k, v in grouped(mine).items()}
        groups = {g: summary([line for line in mine if line["group"] == g]) for g in GROUPS
                  if any(line["group"] == g for line in mine)} | {"all": summary(mine)}
        out.append({"tree": key[0], "revision": key[1], "diff_sha256": key[2], "workflows": workflows, "groups": groups,
                    **{k: ([f"{x['id']}#{x['trial']}" for x in v] if isinstance(v, list) else v)
                       for k, v in account(mine).items()}})
    if args.json:
        print(json.dumps({"builds": out}, indent=1))
        return
    head = f"{'':<14}{'ok/n':>7}{'median':>9}{'p95':>10}{'first':>9}{'p95':>10}{'peak MB':>9}{'med MB':>8}{'cpu s/ok':>10}" \
           f"{'req/ok':>8}{'KB/ok':>9}{'ok/h all':>10}"
    for found, (key, mine) in zip(out, builds.items()):
        print(f"\nbuild {key[0]} @ {str(key[1])[:8]} diff {str(key[2])[:8]}")
        print(account_text(mine))
        for title in ("workflows", "groups"):
            print(f"{title}\n{head}")
            for name, s in found[title].items():
                done, first, peak, cost = s["completion_s"], s["responsiveness_s"], s["memory_peak_bytes"] or {}, s["cost_per_verified"]
                print(f"{name:<14}{str(s['verified']) + '/' + str(s['n']):>7}{number(done['median']):>9}"
                      f"{number(done['p95']) + ('*' if done.get('unstable_percentile') else ''):>10}{number(first['median']):>9}"
                      f"{number(first['p95']) + ('*' if first.get('unstable_percentile') else ''):>10}"
                      f"{number(peak.get('max'), '.0f', 1/2**20):>9}{number(peak.get('median'), '.0f', 1/2**20):>8}"
                      f"{number(cost['cpu_s'], '.2f'):>10}{number(cost['requests'], '.1f'):>8}"
                      f"{number(cost['bytes'], '.1f', 1/1024):>9}{number(s['verified_per_hour_of_all_attempts'], '.0f'):>10}"
                      + ("  FALSE COMPLETION" if s["false_completions"] else ""))
        whole = found["groups"]["all"]
        print("slowest: " + ", ".join(f"{x['id']} {x['seconds']:.3f} s" for x in whole["slowest"]))
        for name, why in whole["cost_unmeasured"].items():
            print(f"{name}: {why}, so no total")
    print("* nearest-rank p95 of fewer than 20 trials: unstable. Seconds and first evidence: verified trials only.\n"
          "ok/h all = verified_per_hour_of_all_attempts: throughput at concurrency 1; not a speed measure across builds.\n"
          "Group rows pool that build's own workflows; do not compare them across builds.")


def refused_by_site(line):
    """Every failure the product met was the site, not the product: it refused or did not answer this host."""
    failures = get(line, "reason", "failures") or []
    return bool(failures) and all(
        f.get("status") in (401, 403, 429) or (f.get("status") or 0) >= 500 if f.get("code") == "http_error"
        else f.get("code") in REFUSED for f in failures)


def verdict(ref, cand):
    if not cand or all(line["outcome"] == "absent" for line in cand):
        return "lost"                   # not run is not verified
    if not ref:
        return "only in candidate"
    if any(line["outcome"] == "absent" for line in ref):
        return "reference incomplete"
    if any(line["verified"] is None for line in ref + cand):
        return "ungraded"
    share = [sum(line["verified"] for line in side) / len(side) for side in (ref, cand)]
    if share[1] < share[0]:
        return "lost"
    if share[0] == 1:
        return "kept"
    if share[1] == 1:
        return "newly verified"
    if share[1] > 0:
        return "unstable"
    if all(refused_by_site(line) and probe_refused(line) for line in cand):
        return "blocked"
    if all(line.get("probe") and not probe_refused(line) for line in cand):
        return "failed on both (a plain client was answered)"
    return NOT_DETERMINED


def side_stats(values):
    return {"n": len(values), "median": statistics.median(values), "min": min(values), "max": max(values),
            "stdev": statistics.stdev(values) if len(values) >= 3 else None}


def change(ref, cand):
    values = [[v for v in side if v is not None] for side in (ref, cand)]
    if not all(values):
        return None
    before, after = (side_stats(v) for v in values)
    enough = min(before["n"], after["n"]) > 1
    difference = round(after["median"] - before["median"], 6)
    return {"reference": before, "candidate": after, "difference": difference, "interpretable": enough,
            "percent": round(difference / before["median"] * 100, 2) if enough and before["median"] else None}


def mean_load(lines):
    loads = [x["context"]["loadavg"][0] for x in lines if get(x, "context", "loadavg")]
    return round(statistics.mean(loads), 2) if loads else None


METRICS = {"completion_s": (("times", "completion_s"), ".3f", 1), "responsiveness_s": (("times", "responsiveness_s"), ".3f", 1),
           "cpu_s": (("resources", "cpu_s"), ".2f", 1), "cpu_window_s": (("resources", "cpu_window_s"), ".2f", 1),
           "memory_peak_bytes": (("resources", "memory_peak_bytes"), ".0f", 1/2**20),
           "bytes": (("usage", "bytes"), ".0f", 1), "requests": (("usage", "requests"), ".1f", 1)}


def compare(args):
    ref_lines, cand_lines = load(args.ref), load(args.cand)
    hashes = {line.get("harness") for line in ref_lines + cand_lines}
    mixed = len(hashes) != 1 or None in hashes
    if mixed and not args.allow_mixed_harness:
        raise SystemExit("the two sides were not all measured with one recorded harness (" + ", ".join(
            sorted(str(h)[:8] for h in hashes)) + "); run them again, or say --allow-mixed-harness")
    ref, cand = grouped(ref_lines), grouped(cand_lines)
    found = {}
    for case in dict.fromkeys([*ref, *cand]):
        a, b = ref.get(case, []), cand.get(case, [])
        row = {"verdict": verdict(a, b), "reference": f"{sum(bool(x['verified']) for x in a)}/{len(a)}",
               "candidate": f"{sum(bool(x['verified']) for x in b)}/{len(b)}",
               "false_completions": [sum(x["false_completion"] for x in side) for side in (a, b)],
               "load": [mean_load(a), mean_load(b)],
               "candidate_reason": next((x["reason"] for x in b if not x["verified"]), None)}
        if row["verdict"] == "kept":
            row |= {name: change(*([get(x, *path) for x in side] for side in (a, b)))
                    for name, (path, _, _) in METRICS.items()}
        found[case] = row
    lost = [k for k, r in found.items() if r["verdict"] == "lost"]
    false = [k for k, r in found.items() if r["false_completions"][1] > 0 and r["false_completions"][0] == 0]
    unequal = [k for k, r in found.items() if len(ref.get(k, [])) != len(cand.get(k, []))]
    sides = {name: sorted({f"{get(x, 'context', 'tree')} {get(x, 'context', 'revision')} "
                           f"diff={str(get(x, 'context', 'diff_sha256'))[:8]}" for x in lines})
             for name, lines in (("reference", ref_lines), ("candidate", cand_lines))}
    warnings = [f"{name}: measured with uncommitted changes in the tree" for name, lines in
                (("reference", ref_lines), ("candidate", cand_lines)) if any(get(x, "context", "modified") for x in lines)]
    warnings += [f"{name}: more than one build in this directory" for name, seen in sides.items() if len(seen) > 1]
    if mixed:
        warnings.append("mixed or unrecorded harness files (--allow-mixed-harness)")
    counts = {v: sum(r["verdict"] == v for r in found.values()) for v in dict.fromkeys(r["verdict"] for r in found.values())}
    load_of = {"reference": mean_load(ref_lines), "candidate": mean_load(cand_lines)}
    if args.json:
        print(json.dumps({"lost": lost, "new_false_completions": false, "unequal_trials": unequal, "warnings": warnings,
                          "counts": counts, "sources": sides, "mean_load": load_of,
                          "accounts": {name: {k: ([f"{x['id']}#{x['trial']}" for x in v] if isinstance(v, list) else v)
                                              for k, v in account(lines).items()}
                                       for name, lines in (("reference", ref_lines), ("candidate", cand_lines))},
                          "workflows": found}, indent=1))
        return
    print("LOST: " + (", ".join(lost) or "none"))
    print("NEW FALSE COMPLETIONS: " + (", ".join(false) or "none"))
    print("UNEQUAL TRIAL COUNTS: " + (", ".join(unequal) or "none"))
    for warning in warnings:
        print("WARNING " + warning)
    for name, lines in (("reference", ref_lines), ("candidate", cand_lines)):
        print(f"{name}: {'; '.join(sides[name])}; mean load {load_of[name]}")
        print("  " + account_text(lines).replace("\n", "\n  "))
    print(", ".join(f"{n} {v}" for v, n in counts.items()))
    print(f"{'':<14}{'ref':>6}{'cand':>6}  {'load ref/cand':<15}verdict")
    for case, r in found.items():
        print(f"{case:<14}{r['reference']:>6}{r['candidate']:>6}  "
              f"{number(r['load'][0], '.1f') + ' / ' + number(r['load'][1], '.1f'):<15}{r['verdict']}")

    def shown(s, form, scale):
        text = f"n={s['n']} median {number(s['median'], form, scale)} [{number(s['min'], form, scale)}, {number(s['max'], form, scale)}]"
        return text + (f" sd {number(s['stdev'], form, scale)}" if s["stdev"] is not None else "")

    print("\ndifferences (workflows verified in every trial on both sides; memory in MB; median [min, max])")
    for case, r in found.items():
        for name, (_, form, scale) in METRICS.items():
            c = r.get(name)
            if not c:
                continue
            tail = ("n=1: not interpretable as a speed difference" if not c["interpretable"] else
                    f"{c['difference'] * scale:+{form}}" + (f" ({c['percent']:+.0f} %)" if c["percent"] is not None else ""))
            print(f"{case:<14}{name:<18}ref {shown(c['reference'], form, scale)} | cand {shown(c['candidate'], form, scale)} | {tail}")


def listing(_args):
    for case, (_, inputs) in cases.CASES.items():
        print(f"{case:<13} {' | '.join(str(v) for v in inputs)}")
    print(f"{len(cases.CASES)} workflows, inputs frozen at {cases.FROZEN[:8]}")


def selfcheck(args):
    tree = Path(args.baseline).resolve()
    raise SystemExit(subprocess.run([str(tree / ".venv/bin/python"), str(HERE / "bench_cases.py"), str(tree)]).returncode)


def main():
    if sys.argv[1:2] == ["_supervise"]:
        supervise(sys.argv[2], float(sys.argv[3]), sys.argv[4:])
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog="Fields and limits: the docstring of this file.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list").set_defaults(call=listing)
    sub = commands.add_parser("selfcheck")
    sub.add_argument("--baseline", required=True)
    sub.set_defaults(call=selfcheck)
    for name, call, trials, only in (("run", run, 1, None), ("overhead", overhead, 10, "dev-filtered,pkt-vail")):
        sub = commands.add_parser(name)
        sub.add_argument("--tree", required=True)
        sub.add_argument("--out", required=True)
        sub.add_argument("--only", default=only)
        sub.add_argument("--trials", type=int, default=trials)
        sub.add_argument("--timeout", type=float, default=180)
        sub.add_argument("--label")
        if name == "run":
            sub.add_argument("--order", choices=("forward", "reverse"), default="forward")
            sub.add_argument("--no-tracer", action="store_true")
        sub.set_defaults(call=call)
    sub = commands.add_parser("pair")
    for name in ("--ref", "--cand", "--out"):
        sub.add_argument(name, required=True)
    sub.add_argument("--only")
    sub.add_argument("--trials", type=int, default=1)
    sub.add_argument("--timeout", type=float, default=180)
    sub.add_argument("--label")
    sub.set_defaults(call=pair)
    sub = commands.add_parser("ask")
    for name in ("--tree", "--out", "--id"):
        sub.add_argument(name, required=True)
    sub.add_argument("--profile", choices=("bare", "install"), default="bare")
    sub.add_argument("--trial", type=int, default=1)
    sub.add_argument("--timeout", type=float, default=180)
    sub.add_argument("--label")
    sub.add_argument("question", nargs="+")
    sub.set_defaults(call=ask)
    sub = commands.add_parser("grade")
    sub.add_argument("dir")
    sub.add_argument("trace")
    sub.add_argument("verdict", choices=("pass", "fail"))
    sub.add_argument("--reason")
    sub.add_argument("--grader")
    sub.add_argument("--amend", action="store_true")
    sub.set_defaults(call=grade)
    sub = commands.add_parser("wrap")
    sub.add_argument("--id", required=True)
    sub.add_argument("--out", required=True)
    sub.add_argument("--tree", help="the measured source, for the record")
    sub.add_argument("--trial", type=int, default=1)
    sub.add_argument("--timeout", type=float, default=180)
    sub.add_argument("--label")
    sub.add_argument("argv", nargs="*")
    sub.set_defaults(call=wrap)
    sub = commands.add_parser("summarize")
    sub.add_argument("dirs", nargs="+")
    sub.add_argument("--json", action="store_true")
    sub.set_defaults(call=summarize)
    sub = commands.add_parser("compare")
    sub.add_argument("ref")
    sub.add_argument("cand")
    sub.add_argument("--allow-mixed-harness", action="store_true")
    sub.add_argument("--json", action="store_true")
    sub.set_defaults(call=compare)
    args = parser.parse_args()
    if args.command in ("run", "overhead", "pair", "ask", "wrap"):
        SCRATCH.mkdir(mode=0o700, exist_ok=True)
        lock = (SCRATCH / "nsf-bench.lock").open("w")       # held until this process ends
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("another bench run is measuring on this host; two at once would disturb both") from None
    args.call(args)


if __name__ == "__main__":
    main()
