"""One trial of one workflow in a fresh process of the tree under test. Started by bench.py inside its own cgroup.

`run_*` drives the product and stamps the clock; `grade_*` decides, after the clock stopped, whether the outcome is
verified. Nothing here edits the tree: the cases come from bench_cases, the helpers (mesh_testkit, Spark, FixtureWeb)
from the tree's own tests.
"""
import csv
import gc
import hashlib
import io
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import sys
import shutil
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import bench_cases as cases

CGROUP = Path("/sys/fs/cgroup")
TERMINAL = ("completed", "partial", "failed", "cancelled")


# ---- the kernel's account of this trial ---------------------------------------------------------------------------

def cgroup_dir():
    return CGROUP / Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1].lstrip("/")


def _pairs(text):
    return {k: int(v) for k, v in (line.split() for line in text.splitlines())}


def cpu_seconds(group):
    return _pairs((group / "cpu.stat").read_text())["usage_usec"] / 1e6


def group_resources(group, unavailable):
    """CPU, peak memory, storage and process counts of a cgroup. A file the kernel does not offer is null."""
    out = {}
    readers = {
        "cpu_s": ("cpu.stat", lambda t: round(_pairs(t)["usage_usec"] / 1e6, 6)),
        "cpu_user_s": ("cpu.stat", lambda t: round(_pairs(t)["user_usec"] / 1e6, 6)),
        "cpu_system_s": ("cpu.stat", lambda t: round(_pairs(t)["system_usec"] / 1e6, 6)),
        "memory_peak_bytes": ("memory.peak", int),
        "pids_peak": ("pids.peak", int),
        "storage_read_bytes": ("io.stat", lambda t: _io(t, "rbytes")),
        "storage_write_bytes": ("io.stat", lambda t: _io(t, "wbytes")),
    }
    for key, (name, read) in readers.items():
        try:
            out[key] = read((group / name).read_text())
        except (OSError, KeyError, ValueError) as error:
            out[key] = None
            unavailable["resources." + key] = (
                "the io controller is not delegated to this user's systemd manager, so the cgroup has no io.stat"
                if name == "io.stat" and isinstance(error, FileNotFoundError) else f"{name}: {type(error).__name__}")
    return out


def _io(text, key):
    return sum(int(field.split("=")[1]) for field in text.split() if field.startswith(key + "="))


def process_resources():
    """This process only (its children are in the cgroup figures): peak resident set and block-layer bytes."""
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    io_ = _pairs(Path("/proc/self/io").read_text().replace(":", ""))
    return {"process_rss_peak_bytes": int(status["VmHWM"].split()[0]) * 1024,
            "process_read_bytes": io_["read_bytes"], "process_write_bytes": io_["write_bytes"]}


def leftovers(group):
    """Other processes still in the cgroup, by command name."""
    out = []
    for pid in (group / "cgroup.procs").read_text().split():
        if int(pid) != os.getpid():
            try:
                out.append({"pid": int(pid), "command": Path(f"/proc/{pid}/comm").read_text().strip()})
            except OSError:
                pass            # it ended between the two reads
    return out


def rss_bytes():
    return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")


# ---- the clock ----------------------------------------------------------------------------------------------------

class Trial:
    """Marks of one attempt, all time.monotonic(). `with trial.request():` is the measured window."""

    def __init__(self, group):
        self.began, self.group = time.monotonic(), group
        self.receipt = self.answered = self.cleaned = self.graded = self.grading = None
        self.cpu = [None, None]
        self.rss_before = None
        self.status = self.error = self.db = self.task_id = None
        self.report, self.usage, self.turns, self.failures = {}, {}, [], []
        self.verified, self.checks, self.extra = False, {}, {}
        self.thread = threading.get_ident()

    def request(self):
        return self

    def __enter__(self):
        self.rss_before = rss_bytes()
        self.cpu[0] = cpu_seconds(self.group)
        self.receipt = time.monotonic()
        return self

    def __exit__(self, kind, error, _tb):
        self.answered = time.monotonic()
        self.cpu[1] = cpu_seconds(self.group)
        if isinstance(error, Exception):
            self.status, self.error = "exception", f"{kind.__name__}: {error}"[:500]
            return True         # the product raised: a failed attempt with its time to stop, not a lost one
        return False

    def keep(self, db, state, done):
        """The product's own account of the task (after the clock stopped)."""
        self.status, self.error = done.get("status"), done.get("error")
        self.report = done.get("result") or {}
        self.turns.append(done.get("usage") or {})
        self.usage = {k: sum(turn.get(k) or 0 for turn in self.turns) for k in self.turns[-1]}
        self.failures = [{k: f.get(k) for k in ("stage", "code", "status", "detail")} for f in
                         (state.task(db, done["id"])["checkpoint"] or {}).get("failures", [])]

    def grade(self, function, *args):
        self.grading = time.monotonic()
        try:
            function(self, *args)
        except Exception as error:      # a grader that cannot read the outcome has not verified it
            self.verified = False
            self.checks["grader_error"] = f"{type(error).__name__}: {error}"[:300]
        self.graded = time.monotonic()

    @property
    def answer(self):
        return " ".join(str(v.get("text", "")) for v in self.report.get("answer") or [])


# ---- pdf: scripts/assistance/live.py evaluate() -------------------------------------------------------------------

def run_pdf(trial, root, i, url, term, witness, page):
    from neuroscifi.instance import store
    from neuroscifi.instance.errors import ValidationError
    from neuroscifi.webcortex import orchestrator, services, state
    path = root / "db"
    db = store.create(path, time.time())
    cfg = state.get_config(db)
    skip = cases.pdf_skip(i)
    state.set_config(db, {"enabled": True, "providers": [p for p in cfg.providers if p not in skip]}, time.time())
    svc = services.build(db, path)
    done = None
    try:
        with trial.request():
            try:
                t = orchestrator.submit(db, cases.pdf_question(url, term), time.time(), origin="console",
                                        surface="console")
                done = orchestrator.run(db, t["id"], svc)
            except ValidationError:
                trial.status = "privacy screen"
        if done:
            trial.keep(db, state, done)
            trial.grade(grade_pdf, db, state, done, url, witness, page)
    finally:
        svc.close()
        db.close()


def grade_pdf(trial, db, state, done, url, witness, page):
    t, report = done, trial.report
    text = " ".join(v["text"] for v in report.get("answer", []))
    src = [s for s in state.sources(db, t["id"]) if s["url"] == url and s["kind"] == "pdf"]
    passed = bool(src and witness in " ".join(text.casefold().split()) and
                  f"p. {page} " in text and any(s.get("cited") for s in report["sources"]))
    trial.verified = passed
    trial.checks = {"source": bool(src), "witness": witness in " ".join(text.casefold().split()),
                    "page": f"p. {page} " in text, "cited": any(s.get("cited") for s in report.get("sources", []))}


# ---- csv: scripts/assistance/workflows.py workflow() --------------------------------------------------------------

def run_csv(trial, root, i, path, column, value):
    from mesh_testkit import close_pair, make_pair
    from neuroscifi.console import server
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.webcortex import net, orchestrator, services, state
    oracle = net.SafeFetcher(net.NetPolicy()).fetch(cases.csv_url(path))
    rows = list(csv.reader(io.StringIO(oracle.body.decode("utf-8-sig"), newline="")))
    expected = [rows[0]] + [r for r in rows[1:] if r[rows[0].index(column)] == value]
    with patch.object(sandbox, "available", return_value=None):
        pair = make_pair(root)
        try:
            pair.ready()
            pair.run_device(wait=.2)
            state.set_config(pair.db, {"enabled": True}, time.time())
            svc = services.build(pair.db, pair.home_path)
            done = None
            try:
                with trial.request():
                    task = server._web_submit(SimpleNamespace(db=pair.db, now=time.time()), {}, {},
                                              {"objective": cases.csv_question(path, column, value)})
                    if "id" in task:
                        done = orchestrator.run(pair.db, task["id"], svc)
                    else:
                        trial.status = task.get("kind")
                if done:
                    trial.keep(pair.db, state, done)
                    trial.grade(grade_csv, pair, oracle, expected)
            finally:
                svc.close()
        finally:
            close_pair(pair)


def grade_csv(trial, pair, oracle, expected):
    report = trial.report
    files = list(pair.workspace.iterdir())
    data = files[0].read_bytes() if len(files) == 1 else b""
    digest = hashlib.sha256(data).hexdigest()
    physical = list(csv.reader(io.StringIO(data.decode("utf8"), newline="")))
    passed = (physical == expected and len(expected) > 1 and any(
        s["url"] in (oracle.final_url, oracle.url) and s.get("cited") for s in report.get("sources", [])))
    targets = [d for d, in pair.db.execute("SELECT device FROM nervous_requests")]
    trial.verified = passed
    trial.checks = {"file_equals_filter": physical == expected, "has_rows": len(expected) > 1, "cited": any(
        s["url"] in (oracle.final_url, oracle.url) and s.get("cited") for s in report.get("sources", []))}
    trial.extra = {"rows": len(expected)-1, "observed": max(0, len(physical)-1),
                   "wrong_target": any(d != pair.device_id for d in targets),
                   "sha256": digest if data else None, "operations": len(targets)}


# ---- dev: test_document_delivery.py test_document_task, the variants that expect a completed save -----------------

def run_dev(trial, root, variant):
    from mesh_testkit import close_pair, make_pair
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.webcortex import orchestrator, services, state
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    given = cases.device_inputs(variant)
    with patch.object(sandbox, "available", lambda: None):
        pair = make_pair(root)
        try:
            state.set_config(pair.db, {"enabled": True, "min_domain_interval": 0}, time.time())
            pair.ready()
            if variant == "dropped":
                pair.wire.cut.add("/mesh/result")
            pair.run_device(wait=0.15)
            dest = pair.workspace / given["name"]
            with FixtureWeb() as web:
                cases.device_site(web, variant, given["expected"])
                svc = services.build(pair.db, pair.home_path, fixture=web, providers=[])

                def ask(q):
                    t = orchestrator.submit(pair.db, q, time.time(), origin="console", surface="console",
                                            look_up=False)
                    return orchestrator.run(pair.db, t["id"], svc)
                first = done = None
                between = {}
                try:
                    with trial.request():
                        if variant == "follow":
                            first = ask(given["q"])
                            between = {"first_completed": first["status"] == "completed",
                                       "nothing_saved_before_asked": not dest.exists()}
                            done = ask(given["save"])
                        else:
                            done = ask(given["q"] + " and " + given["save"])
                    if first and done:
                        between["same_task"] = done["id"] == first["id"]
                    if done or first:
                        if first and done:      # the task starts its counters again for the second question
                            trial.turns.append(first.get("usage") or {})
                        trial.keep(pair.db, state, done or first)
                        if not done:            # the follow-up itself raised; keep() described the first answer
                            trial.status = "exception"
                        trial.grade(grade_dev, pair, dest, variant, given, between)
                finally:
                    svc.close()
        finally:
            close_pair(pair)


def grade_dev(trial, pair, dest, variant, given, between):
    trial.checks = {
        "status_completed": trial.status == "completed",
        "bytes_equal": dest.is_file() and dest.read_bytes() == given["expected"],
        "mode_0600": dest.is_file() and dest.stat().st_mode & 0o777 == 0o600,
        "only_file": [p.name for p in pair.workspace.iterdir()] == [given["name"]], **between}
    count = pair.db.execute("SELECT count(*) FROM nervous_requests").fetchone()[0]
    if variant == "dropped":
        trial.checks["one_request"] = count == 1
    trial.extra = {"operations": count, "usage_by_turn": trial.turns}
    trial.verified = all(trial.checks.values())


# ---- pkt: test_pocket_research.py test_packet_from_paired_phone, the "full outcome" rule for all six --------------

def revision_truth(case, data):
    """(cover marked revised, listing marks the served file revised), read from the fixture itself: the first page of
    the packet and the labels of the links that lead to it. Never from the product's output."""
    from pypdf import PdfReader
    pages = {}
    site = SimpleNamespace(add=lambda host, path, body, **_: pages.__setitem__((host, path), body),
                           add_redirect=lambda *_: None)
    cases.packet_site(site, case, data)
    links = re.findall(r'<a href="/file"([^>]*)>([^<]*)</a>', pages["records.example", "/list"])
    cover = PdfReader(io.BytesIO(data)).pages[0].extract_text()
    return "revised" in cover.casefold(), any("revised" in (a + b).casefold() for a, b in links)


def revision_answered(answer, cover, listed):
    """The question asks "Check whether it was revised": the answer says one of the product's revision sentences and
    none that the fixture contradicts."""
    marked = "Marked revised." in answer or "The cover is marked revised" in answer
    absent, listing_only = "No revision mark on" in answer, "The listing marks a revision" in answer
    if cover:
        return marked and not (absent or listing_only or (listed and "the listing does not say so" in answer))
    return (listing_only if listed else absent and not listing_only) and not marked


@contextmanager
def cove_environment(root):
    """pkt-cove asks to save on `laptop`, which the frozen fixture lacks: here the home the phone talks to has an
    enrolled recipient of that name with a default grant (as tests/nervous/mesh/test_paired_device_delivery.py builds
    it). The same on every tree; run_pkt marks the phone as the owner's own. Yields (Spark, Pair)."""
    from mesh_testkit import close_pair, make_pair
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.webcortex import state
    from test_pocket_research import Spark
    with patch.object(sandbox, "available", lambda: None):
        pair = make_pair(root)
        try:
            (root / "pocket").mkdir()
            spark = Spark(root / "pocket")
            try:
                spark.server.instance_db, spark.instance = str(pair.home_path), pair.home_path
                state.set_config(pair.db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0},
                                 time.time())
                pair.ready()
                pair.run_device(wait=0.15)
                yield spark, pair
            finally:
                spark.close()
        finally:
            close_pair(pair)


@contextmanager
def plain_environment(root):
    from test_pocket_research import Spark
    spark = Spark(root)
    try:
        yield spark, None
    finally:
        spark.close()


def run_pkt(trial, root, place, topic, case):
    from neuroscifi.webcortex import orchestrator, services, state
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from test_pocket_research import submit
    tracer = sys.modules.get("nsf_bench_tracer")
    with (cove_environment if case == "request" else plain_environment)(root) as (spark, pair):
        if tracer:      # the phone's own calls: what the server does meanwhile runs on its thread (overlapping)
            spark.req = tracer.wrap(spark.req, "pocket_http", "req")
        _, paired = spark.req("pair", {"code": "invite"})
        a = paired["key"]
        _, link = spark.req("link", {}, a)
        _, linked = spark.req("pair", {"code": link["code"]})
        b, c = linked["key"], spark.server.store.pair()
        if pair and spark.server.store.own(spark.server.store.label(a), True) is not True:
            raise RuntimeError("the phone could not be marked as the owner's own")
        data = cases.packet_pdf(place, topic)
        with FixtureWeb() as site, spark.owner() as db:
            cases.packet_site(site, case, data)
            svc = services.build(db, spark.instance, fixture=site, providers=[])
            task = done = shown = None
            try:
                with trial.request():
                    code, task = submit(spark, a, cases.packet_question(place, topic, case))
                    if code == 201 and "id" in task:
                        done = orchestrator.run(db, task["id"], svc)
                        while True:             # what the requesting phone does: read until the task has ended
                            code, shown = spark.req("research_get", {"id": task["id"]}, a)
                            if code != 200 or shown.get("status") in TERMINAL:
                                break
                            time.sleep(0.05)
                    else:
                        trial.status = f"submit answered HTTP {code}"
                if done:
                    trial.keep(db, state, done)
                    trial.grade(grade_pkt, spark, site, db, task, topic, b, c, code, shown, pair, data, case)
            finally:
                svc.close()


def grade_pkt(trial, spark, site, db, task, topic, b, c, code, shown, pair, data, case):
    status, other = spark.req("research_get", {"id": task["id"]}, b)
    report = (other.get("report") or {}) if status == 200 else {}
    text = (report.get("answer") or [{}])[0].get("text", "")
    trial.checks = {
        "status_completed": trial.status == "completed",
        "requester_reads_it": code == 200 and shown.get("status") == trial.status, "second_client_200": status == 200,
        "page": "p. 2" in text, "topic": topic in text, "date": "2026-08-14" in text,
        "source": any(s["url"] == "http://files.example/doc.pdf" for s in report.get("sources") or []),
        "expired_not_read": not site.requests_to("records.example", "/expired.pdf"),
        "unrelated_client_404": spark.req("research_get", {"id": task["id"]}, c)[0] == 404,
        "revision": revision_answered(" ".join(str(v.get("text", "")) for v in report.get("answer") or []),
                                      *revision_truth(case, data))}
    if pair is None:    # the frozen test ends with this for the plain packets: no request was made to any recipient
        trial.checks["no_request"] = not db.execute("SELECT 1 FROM nervous_requests").fetchone()
    else:            # what is at the recipient, read there and not from the report
        name = "document-" + hashlib.sha256(data).hexdigest()[:20] + ".pdf"
        dest = pair.workspace / name
        count = db.execute("SELECT count(*) FROM nervous_requests").fetchone()[0]
        trial.checks |= {"bytes_equal": dest.is_file() and dest.read_bytes() == data,
                         "mode_0600": dest.is_file() and dest.stat().st_mode & 0o777 == 0o600,
                         "only_file": [p.name for p in pair.workspace.iterdir()] == [name], "one_request": count == 1}
        trial.extra = {"operations": count, "environment": "enrolled recipient, default grant, phone marked own"}
    trial.verified = all(trial.checks.values())


# ---- ask: any request through the console's entry point, not graded ------------------------------------------------

# The web settings the real install's search and rendering follow. Order: the product sets question_rendering off
# with browser_rendering, so it comes after it.
WEB_SETTINGS = ("providers", "searxng_url", "searxng_engines", "engines", "openwebsearch_url", "browser_rendering",
                "news_rendering", "question_rendering", "daily_renders")


def apply_install(db, given, health=True):
    """Configure the scratch instance as this computer's install is, through the tree's own configuration functions.
    `given` is bench.owner_install(): the saved rows and the key file's path, never the key. Returns what may be
    recorded: names, host:port, booleans and, for what was not applied, why."""
    from neuroscifi.inference import config as iconfig
    from neuroscifi.webcortex import config as wconfig, state
    applied, not_applied = [], dict(given.get("not_applied") or {})

    def put(label, setter, name, value):
        try:
            setter(db, {name: value}, time.time())
            applied.append(label)
        except Exception as error:      # the message may quote the value, so only its kind is kept
            not_applied[label] = ("this tree has no such setting" if str(error).startswith("unknown ")
                                  else f"refused: {type(error).__name__}")

    model = dict(given.get("inference") or {})
    if given.get("key_file"):
        model["key_file"] = given["key_file"]
    for name, value in model.items():
        put("inference." + name, iconfig.set_config, name, value)
    web = given.get("web") or {}
    effective = wconfig.WebConfig.from_json(json.dumps(web))        # as this tree reads the owner's saved row
    for name in WEB_SETTINGS:
        if name not in web and name != "question_rendering":
            continue
        if not hasattr(effective, name):
            not_applied["web." + name] = "this tree has no such setting"
            continue
        put("web." + name, state.set_config, name, getattr(effective, name))

    cfg, saved = iconfig.get_config(db), state.get_config(db)

    def where(url):
        parts = urlsplit(url)
        return f"{parts.hostname}:{parts.port}" if parts.hostname else None

    available, why = False, "no model endpoint is configured"
    if cfg.base_url and not health:
        available, why = None, "not asked"
    elif cfg.base_url:
        try:
            from neuroscifi.inference.gateway import Gateway
            served = Gateway(cfg, key=iconfig.read_key(cfg)).models(retries=0)     # the one health request
            available = bool(served) and (not cfg.model or cfg.model in [m.get("id") for m in served])
            why = None if available else "the endpoint does not serve the configured model"
        except Exception as error:
            why = f"the endpoint did not answer a model listing ({getattr(error, 'code', None) or type(error).__name__})"
            if not given.get("key_file"):
                why += "; no key file was found"
    return {"name": "install", "model": cfg.model or None, "model_endpoint": where(cfg.base_url),
            "model_available": available, "model_unavailable_reason": why,
            "key_file_found": bool(given.get("key_file")), "providers": list(saved.providers),
            "searxng": bool(saved.searxng_url), "searxng_endpoint": where(saved.searxng_url),
            "rendering": {k: getattr(saved, k) for k in ("browser_rendering", "news_rendering", "question_rendering")
                          if hasattr(saved, k)},
            "applied": sorted(applied), "not_applied": not_applied}


def run_ask(trial, root, questions, install=None):
    """The live csv set-up (a recipient `laptop` with one granted folder `work`, simulated on loopback) with other
    words. Questions after the first are follow-ups in the same console session."""
    from mesh_testkit import close_pair, make_pair
    from neuroscifi.console import server
    from neuroscifi.nervous.levels import sandbox
    from neuroscifi.webcortex import orchestrator, services, state
    with patch.object(sandbox, "available", return_value=None):
        pair = make_pair(root)
        try:
            pair.ready()
            pair.run_device(wait=.2)
            state.set_config(pair.db, {"enabled": True}, time.time())
            profile = apply_install(pair.db, install) if install else {"name": "bare"}
            trial.extra = {"profile": profile}
            svc = services.build(pair.db, pair.home_path)
            replies = []
            try:
                with trial.request():
                    for question in questions:
                        reply = server._web_submit(SimpleNamespace(db=pair.db, now=time.time()), {}, {},
                                                   {"objective": question})
                        if "id" in reply:
                            reply = orchestrator.run(pair.db, reply["id"], svc)
                        replies.append(reply)
                raised = trial.error if trial.status == "exception" else None     # keep() overwrites both
                for reply in replies:
                    if "id" in reply:
                        trial.keep(pair.db, state, reply)
                if replies and "id" not in replies[-1]:     # answered without a task: talk, clarify, refused ...
                    trial.status = reply.get("kind")
                missing = questions[len(replies):]
                if missing:             # a question raised: the last kept reply must not stand for it
                    trial.status, trial.error = "exception", raised or "no reply"
                trial.extra |= {"questions": questions, "unanswered": missing, "exception": raised,
                                "operations": pair.db.execute(
                    "SELECT count(*) FROM nervous_requests").fetchone()[0],
                    "files": sorted(p.name for p in pair.workspace.iterdir())}
                (root / "replies.json").write_text(json.dumps(
                    [{"question": q, "reply": r} for q, r in zip(questions, replies)]
                    + [{"question": q, "reply": None, "error": raised} for q in missing], indent=1, default=str))
            finally:
                svc.close()
        finally:
            close_pair(pair)
        shutil.copytree(pair.workspace, root / "files")


# ---- the record ---------------------------------------------------------------------------------------------------

def _span(start, end):
    return round(end - start, 6) if start is not None and end is not None else None


def model_account(calls, unavailable, prefix=""):
    """Calls and tokens of the inference gateway. No call: 0 calls and 0 tokens are facts, and the GPU does not apply."""
    out = {"calls": len(calls), "seconds": round(sum(c["end"] - c["start"] for c in calls), 6)}
    for key in ("prompt_tokens", "completion_tokens"):
        known = [c.get(key) for c in calls if c.get(key) is not None]
        out[key] = sum(known) if len(known) == len(calls) else None
        if out[key] is None:
            unavailable[f"{prefix}model.{key}"] = f"{len(calls) - len(known)} of {len(calls)} calls reported none"
    return out


def network_account(spans, unavailable):
    """The fetch wrapper's counts. A failed fetch gives no size, so it is not in body_bytes, and alone it is null."""
    fetches = [s for s in spans if s["name"] == "fetch"]
    sizes = [s["bytes"] for s in fetches if s["bytes"] is not None]
    failed = len(fetches) - len(sizes)
    if failed:
        unavailable["network.body_bytes"] = f"{failed} of {len(fetches)} fetches failed and report no size" + (
            "; the figure is the others'" if sizes else "")
    return {"fetches": len(fetches), "exchanges": sum(s["name"] == "exchange" for s in spans),
            "body_bytes": sum(sizes) if sizes or not failed else None, "failed_fetches": failed}


def gpu_account(samples, called, unavailable, prefix=""):
    if not called:
        return "not applicable: no model call"
    used = [s["utilization"] for s in samples if s.get("utilization") is not None]
    unavailable[prefix + "gpu.memory"] = ("nvidia-smi reports memory.used as N/A on this GPU (GB10, unified memory); "
                                          "the model server's memory is outside this cgroup")
    if not used:
        unavailable[prefix + "gpu.utilization_mean"] = unavailable[prefix + "gpu.utilization_max"] = "nvidia-smi gave no utilization sample during the model calls"
    return {"utilization_mean": sum(used) / len(used) if used else None,
            "utilization_max": max(used) if used else None, "samples": len(used), "memory": None}


def record(trial, tracer, outcome=None):
    """Everything the trial knows, null with a reason where it was not measured."""
    unavailable = {"network.os_bytes": "per-process network bytes need privileges (eBPF or a network namespace); the "
                                       "product's counters and the fetch wrapper are reported instead"}
    end = trial.answered or time.monotonic()
    ran = trial.receipt is not None
    latency = _span(trial.receipt, end) if ran else None
    outcome = outcome or ("verified" if trial.verified else "failed")
    good = outcome == "verified"
    ungraded = outcome == "ungraded"
    times = {"answer_s": latency, "completion_s": latency if good else None,
             "time_to_stop_s": None if good or ungraded else latency,
             "responsiveness_s": None, "first_progress_s": None, "setup_s": _span(trial.began, trial.receipt),
             "grading_s": _span(trial.grading, trial.graded),
             "teardown_s": _span(trial.graded or trial.answered, trial.cleaned)}
    unavailable["times.time_to_stop_s" if good else "times.completion_s"] = (
        "verified: see completion_s" if good else "not verified: see time_to_stop_s")
    if ungraded:
        unavailable |= dict.fromkeys(("times.completion_s", "times.time_to_stop_s", "verified", "times.grading_s"),
                                     "not graded yet: see answer_s and `bench.py grade`")
    first_ms = (trial.report.get("assistance") or {}).get("first_ms")
    if first_ms is None:
        unavailable["product_first_ms"] = "the product reported none"
    if not ran:
        unavailable["times"] = "the workflow never reached its first product call"
    where = {"critical_path": None, "other_s": None, "overlapping": None}
    network = {"fetches": None, "exchanges": None, "body_bytes": None, "failed_fetches": None}
    model = gpu = None
    events, spans = [], []
    if tracer is None:
        for key in ("times.responsiveness_s", "times.first_progress_s", "critical_path", "other_s", "overlapping",
                    "network", "model", "gpu"):
            unavailable[key] = "the tracers were off in this trial"
    elif ran:
        events = [e for e in list(tracer.events) if trial.receipt <= e["t"] <= end]
        spans = [s for s in list(tracer.spans) if s["start"] >= trial.receipt and s["end"] <= end]
        late = sum(s["name"] == "fetch" and trial.receipt <= s["start"] <= end < s["end"] for s in list(tracer.spans))
        useful = [e["t"] for e in events if e["detail"].get("verified_document")]
        stages = [e["t"] for e in events if e["kind"] == "stage"]
        times["responsiveness_s"] = _span(trial.receipt, useful[0]) if useful else None
        times["first_progress_s"] = _span(trial.receipt, stages[0]) if stages else None
        if not useful:
            unavailable["times.responsiveness_s"] = "no event with verified_document: the task showed no verified evidence"
        if not stages:
            unavailable["times.first_progress_s"] = "no stage event"
        where = tracer.analyse(spans, trial.receipt, end, trial.thread)
        network = network_account(spans, unavailable) | {"fetches_unfinished_at_answer": late}
        calls = [s for s in spans if s["category"] == "model"]
        model = model_account(calls, unavailable)
        gpu = gpu_account(list(tracer.gpu), bool(calls), unavailable)
    if tracer is not None and tracer.missing:
        unavailable["tracers"] = "not in this tree: " + ", ".join(sorted(set(tracer.missing)))
    if not trial.usage:
        unavailable["usage"] = "the product returned no task usage"
    usage = {k: trial.usage.get(k) for k in ("queries", "requests", "pages", "bytes", "seconds", "browser_sessions",
                                             "render_requests", "tokens")} if trial.usage else None
    if usage:       # the product leaves these two out while they are 0 (types.Usage.to_json)
        usage |= {k: trial.usage.get(k, 0) for k in ("prefetch_unused_requests", "prefetch_unused_bytes")}
        unavailable |= {f"usage.{k}": "not in the product's usage" for k, v in usage.items() if v is None}
    group = trial.group
    resources = group_resources(group, unavailable) | process_resources()
    resources["cpu_window_s"] = _span(trial.cpu[0], trial.cpu[1])
    if resources["cpu_window_s"] is None:
        unavailable["resources.cpu_window_s"] = "the measured window did not close"
    out = {
        "outcome": outcome, "verified": None if ungraded else good, "product_status": trial.status,
        "false_completion": trial.status == "completed" and not good and not ungraded, "answer": trial.answer[:300],
        "reason": None if good else {"error": trial.error, "limitations": trial.report.get("limitations") or [],
                                     "failures": trial.failures},
        "checks": trial.checks, "detail": trial.extra,
        "hooks": None if tracer is None else {
            "attached": sorted(getattr(tracer, "attached", ())),
            "never_called": sorted(getattr(tracer, "attached", set()) - getattr(tracer, "called", set())),
            "not_in_tree": sorted(set(tracer.missing))},
        "product_first_ms": first_ms,
        "times": times, **where, "usage": usage, "network": network, "model": model, "gpu": gpu,
        "resources": resources, "unavailable": unavailable}
    timeline = {"receipt": trial.receipt, "answered": trial.answered, "task_thread": trial.thread,
                "events": events, "spans": spans, "gpu": list(tracer.gpu) if tracer else []}
    return out, timeline


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, default=str))
    temp.rename(path)


def main():
    """argv: case id, tree, scratch directory, result file, hard limit in seconds."""
    case, tree, root, result, limit = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), float(sys.argv[5])
    trial = Trial(cgroup_dir())
    tracer = sys.modules.get("nsf_bench_tracer")
    if tracer:
        tracer.keep_in_memory()
    ending = threading.Lock()

    def expire():
        """The hard limit: write what is known and end the process; bench.py kills whatever is left in the scope."""
        ending.acquire()
        out, timeline = record(trial, tracer, "timeout")
        out["reason"]["error"] = f"hard limit of {limit:g} s"
        out["open_calls"] = tracer.open_calls() if tracer else None     # what it was waiting in; not in the path
        out["unavailable"]["leaks"] = "the trial was cut, so no cleanup ran"
        write(result, {"record": out | {"leaks": None}, "timeline": timeline})
        os._exit(0)
    alarm = threading.Timer(limit, expire)
    alarm.daemon = True
    alarm.start()

    sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
    sys.path[:0] = [str(tree / "tests"), str(tree / "tests/nervous/mesh")]
    import neuroscifi
    if Path(neuroscifi.__file__).resolve() != tree / "src/neuroscifi/__init__.py":
        raise SystemExit(f"neuroscifi came from {neuroscifi.__file__}, not from {tree}")
    if case == "--import-only":
        from neuroscifi.console import server       # noqa: F401
        import mesh_testkit                         # noqa: F401
        import test_pocket_research                 # noqa: F401
        os._exit(0)
    group, inputs = cases.CASES[case] if case != "--ask" else (
        "ask", (json.loads((root / "questions.json").read_text()),
                json.loads((root / "install.json").read_text()) if (root / "install.json").exists() else None))
    work = root / "w"
    work.mkdir()
    crash = None
    try:
        globals()["run_" + group](trial, work, *inputs)
    except Exception as error:          # setup, the kit or the cleanup broke; the record says so
        crash = f"{type(error).__name__}: {error}"[:500]
    trial.cleaned = time.monotonic()
    if tracer:
        tracer.stop_gpu()
    threads = [t.name for t in threading.enumerate() if t is not threading.main_thread() and not t.daemon]
    daemons = [t.name for t in threading.enumerate() if t.daemon and t is not alarm]
    gc.collect()
    leaks = {"processes": leftovers(trial.group), "threads": threads, "daemon_threads": daemons,
             "rss_before_request_bytes": trial.rss_before, "rss_after_gc_bytes": rss_bytes()}
    ending.acquire()
    foreign = [n for n in ("mesh_testkit", "test_pocket_research") if n in sys.modules
               and tree / "tests" not in Path(sys.modules[n].__file__).resolve().parents]
    if crash or foreign:
        trial.error = trial.error or crash or f"helpers from another tree: {foreign}"
    if crash and trial.graded:      # the frozen test or script fails when its cleanup raises
        trial.verified, trial.error = False, f"cleanup: {crash}"
    out, timeline = record(trial, tracer, "crashed" if foreign or (crash and not trial.graded)
                           else "ungraded" if group == "ask" else None)
    out["leaks"] = leaks
    write(result, {"record": out, "timeline": timeline})
    sys.stderr.flush()
    os._exit(0)                 # a thread the product left behind is reported above, not waited for


if __name__ == "__main__":
    main()
