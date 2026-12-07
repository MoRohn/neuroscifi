"""Pocket research (ADR-028) over a real in-process HTTP bridge and a temporary individual.

Scenario F end to end: a phone queues a task, the Spark's worker runs it offline (FixtureWeb + CorpusProvider), a
linked tablet reads the report and can cancel, an unrelated pairing sees nothing, and the owner sees everything.
"""
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import threading
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.pocket import server as bridge
from neuroscifi.webcortex import orchestrator, scheduler, state
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from neuroscifi.webcortex.providers.corpus import CorpusProvider

QUESTION = "What is the latest version of the Zephyr compiler?"
PAGES = {
    ("news-one.example", "/zephyr"): ("Zephyr compiler 4.2 released", "2026-11-18T10:00:00Z", [
        "The Zephyr compiler version 4.2.0 was released on 17 November 2026 by the Zephyr project team.",
        "The release adds faster incremental builds for large embedded projects."]),
    ("tech-two.example", "/news/zephyr-42"): ("Zephyr 4.2 is out", "2026-11-19T09:00:00Z", [
        "The Zephyr compiler version 4.2.0 was released on 17 November 2026 after a long beta.",
        "Developers report that the compiler now supports more targets."]),
    ("blog-three.example", "/zephyr-review"): ("Hands on with the Zephyr compiler", "2026-11-20T09:00:00Z", [
        "We tested the Zephyr compiler version 4.2.0 released on 17 November 2026 on three boards.",
        "Build times dropped by 30 percent in our tests."]),
}


def html(title, date, paragraphs):
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (f"<html><head><title>{title}</title><meta property='article:published_time' content='{date}'></head>"
            f"<body><article><h1>{title}</h1>{body}</article></body></html>")


def corpus():
    return CorpusProvider([{"url": f"http://{host}{path}", "title": title, "snippet": " ".join(paragraphs)[:160]}
                           for (host, path), (title, _, paragraphs) in PAGES.items()])


@pytest.fixture
def web():
    w = FixtureWeb().start()
    for (host, path), (title, date, paragraphs) in PAGES.items():
        w.add(host, path, html(title, date, paragraphs))
    try:
        yield w
    finally:
        w.stop()


class Spark:
    """The bridge on a free port, its own Pocket DB, and an individual with Pocket research switched on."""

    def __init__(self, root):
        self.instance = root / "individual.sqlite"
        with closing(store.create(self.instance, time.time())) as db:
            state.set_config(db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0.0}, time.time())
        self.server = bridge.PocketServer(("127.0.0.1", 0), bridge.Handler)
        self.server.store = bridge.Store(root / "mobile-private.sqlite")
        self.server.pair_lock = threading.Lock()
        self.server.invitation, self.server.invitation_deadline = "invite", time.monotonic() + 60
        self.server.instance_db = str(self.instance)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.host = f"127.0.0.1:{self.server.server_port}"
        self.signers = {}      # token -> tests/nodekeys.NodeKey of an enrolled node: it signs as Pocket does
        self.last = None       # (status, path, nonce, body bytes, response headers) of the last request

    def req(self, route, data=None, token="", origin=None, raw=None, headers=None, sign=True):
        from neuroscifi.pocket import research_routes
        c = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        body = raw if raw is not None else json.dumps({} if data is None else data)
        sent = {"Content-Type": "application/json", "X-NSF-Nonce": "test-nonce-" + str(time.monotonic_ns())}
        if token:
            sent["Authorization"] = "Bearer " + token
        if origin:
            sent["Origin"] = origin
        if sign and token in self.signers and isinstance(data, dict) and research_routes.state_changing(route, data):
            sent.update(self.signers[token].headers(route, body.encode()))
        sent.update(headers or {})
        c.request("POST", "/api/" + route, body, sent)
        resp = c.getresponse()
        status, reply = resp.status, resp.read()
        self.last = (status, "/api/" + route, sent["X-NSF-Nonce"], reply, dict(resp.getheaders()))
        c.close()
        return status, json.loads(reply) if reply else {}

    def get(self, path):
        c = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        c.request("GET", path)
        resp = c.getresponse()
        status, body = resp.status, resp.read()
        c.close()
        return status, body

    def configure(self, **changes):
        with closing(store.connect(self.instance)) as db:
            state.set_config(db, changes, time.time())

    def owner(self):
        return closing(store.connect(self.instance))

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.fixture
def devices(spark):
    """Phone A paired by invitation, tablet B linked by A's handoff code, unrelated C paired separately."""
    status, a = spark.req("pair", {"code": "invite"})
    assert status == 201
    status, link = spark.req("link", {}, a["key"])
    assert status == 201
    status, b = spark.req("pair", {"code": link["code"]})
    assert status == 201
    c = spark.server.store.pair()
    return a["key"], b["key"], c


def submit(spark, token, objective=QUESTION, **extra):
    return spark.req("research_submit", {"objective": objective, **extra}, token)


def test_feature_is_invisible_when_off(spark, devices):
    a, _, _ = devices
    on = {"research_submit": {"objective": QUESTION}, "research_list": {}, "research_get": {"id": "x"},
          "research_cancel": {"id": "x"}}
    assert spark.req("state", {}, a)[1]["research"] is True
    for changes in ({"pocket_research": False}, {"pocket_research": True, "enabled": False}):
        spark.configure(**changes)
        for route, body in on.items():
            assert spark.req(route, body, a)[0] == 404, (changes, route)
        assert "research" not in spark.req("state", {}, a)[1]
    spark.configure(enabled=True, pocket_research=True)
    spark.server.instance_db = None   # bridge started without --instance-db
    for route, body in on.items():
        assert spark.req(route, body, a)[0] == 404
    assert "research" not in spark.req("state", {}, a)[1]


def test_unauthenticated_callers_cannot_tell_whether_research_is_on(spark, devices):
    """Without a live credential every research route answers the same empty 403 in both states, whatever the
    body; a paired device alone learns the state (404 while off)."""
    a, _, _ = devices
    big = json.dumps({"objective": "x" * 600})
    probes = [dict(), dict(token="not-a-credential"), dict(raw=big), dict(raw="not json"),
              dict(token="not-a-credential", raw=big), dict(token=a, origin="http://evil.example")]
    routes = {"research_submit": {"objective": QUESTION}, "research_list": {}, "research_get": {"id": "x"},
              "research_cancel": {"id": "x"}}

    def observe():
        return {(route, i): spark.req(route, body, **probe) for route, body in routes.items()
                for i, probe in enumerate(probes)}

    on = observe()
    spark.configure(pocket_research=False)
    off = observe()
    spark.configure(pocket_research=True, enabled=False)
    disabled = observe()
    spark.server.instance_db = None
    absent = observe()
    assert on == off == disabled == absent
    assert all(v == (403, {}) for v in on.values())
    with spark.owner() as db:
        assert orchestrator.listing(db) == []
    assert spark.req("research_list", {}, a)[0] == 404
    spark.server.instance_db = str(spark.instance)
    spark.configure(enabled=True)
    assert spark.req("research_list", {}, a)[0] == 200


def test_omitted_mode_is_assessed_by_the_spark(spark, devices):
    """No mode means the Spark assesses one, as the console does; Pocket does not default to quick_lookup."""
    a, _, _ = devices
    compare = "Compare Zephyr 4.2 and Zephyr 4.1 build speed"
    first = submit(spark, a, compare)[1]["id"]
    chosen = submit(spark, a, compare, mode="quick_lookup")[1]["id"]
    modes = {t["id"]: t["mode"] for t in spark.req("research_list", {}, a)[1]["tasks"]}
    assert modes == {first: "comparative", chosen: "quick_lookup"}
    assert submit(spark, a, compare, mode=None)[0] == 400, "an explicit mode must be a known one"


def test_share_target_opens_the_page_with_its_query(spark):
    page = spark.get("/")
    assert page[0] == 200 and b"/research-ui.mjs" in page[1]
    assert spark.get("/?share_url=https%3A%2F%2Fexample.org%2Fa&share_text=x") == page
    assert spark.get("/style.css?x=1")[0] == 404, "only the page takes a query"
    manifest = json.loads(spark.get("/manifest.webmanifest")[1])
    assert manifest["share_target"] == {"action": "/", "method": "GET",
                                        "params": {"title": "share_title", "text": "share_text", "url": "share_url"}}


def test_phone_report_bounds_verdict_and_answer_confidence():
    raw = {"answer": [{"text": "t", "type": "quote", "citations": [1, "2", True, 3], "status": "corroborated" * 9,
                       "confidence": 0.8234}, {"text": "u", "confidence": float("nan")},
                      {"text": "v", "confidence": 7}, {"text": "w", "confidence": True}],
           "verdict": {"label": "supported", "confidence": 0.91234, "statement": "s" * 900, "citations": [1, 2],
                       "reasons": ["kept on the Spark"]}}
    report = bridge.phone_report(raw)
    assert [x["confidence"] for x in report["answer"]] == [0.823, None, None, None]
    assert report["answer"][0]["citations"] == [1, 3] and len(report["answer"][0]["status"]) == 40
    assert report["verdict"] == {"label": "supported", "confidence": 0.912, "statement": "s" * 300, "citations": [1, 2]}
    json.dumps(report, allow_nan=False)
    assert bridge.phone_report(raw | {"verdict": {"label": "<b>true</b>", "confidence": 1}})["verdict"] is None
    assert bridge.phone_report(raw | {"verdict": None})["verdict"] is None
    assert bridge.phone_report(raw | {"verdict": {"label": "disputed", "confidence": -1}})["verdict"]["confidence"] is None


def test_submit_list_get_cancel(spark, devices):
    a, _, _ = devices
    status, body = submit(spark, a, mode="quick_lookup")
    assert status == 201 and set(body) == {"id"}
    status, listed = spark.req("research_list", {}, a)
    assert status == 200 and [t["id"] for t in listed["tasks"]] == [body["id"]]
    assert set(listed["tasks"][0]) == {"id", "objective", "status", "stage", "mode", "created", "updated"}
    assert listed["tasks"][0]["status"] == "queued" and listed["tasks"][0]["mode"] == "quick_lookup"
    status, task = spark.req("research_get", {"id": body["id"]}, a)
    assert status == 200 and task["objective"] == QUESTION and task["report"] is None
    status, task = spark.req("research_cancel", {"id": body["id"]}, a)
    assert status == 200 and task["status"] == "cancelled"
    second = submit(spark, a, "Compare Zephyr 4.2 and Zephyr 4.1 build speed", mode="comparative")[1]["id"]
    assert [t["id"] for t in spark.req("research_list", {}, a)[1]["tasks"]] == [second, body["id"]]
    with spark.owner() as db:
        row = orchestrator.get(db, second)
    assert row["origin"] == "pocket" and row["family"] and row["status"] == "queued"


def test_family_scoping_and_owner_view(spark, devices):
    a, b, c = devices
    first = submit(spark, a)[1]["id"]
    assert [t["id"] for t in spark.req("research_list", {}, b)[1]["tasks"]] == [first]
    assert spark.req("research_list", {}, c)[1]["tasks"] == []
    assert spark.req("research_get", {"id": first}, c)[0] == 404
    assert spark.req("research_cancel", {"id": first}, c)[0] == 404
    assert spark.req("research_get", {"id": "6f1c1f0e-8c9a-4f63-9f0e-3f3f2c1b2a10"}, a)[0] == 404   # unknown id
    own = submit(spark, c, "Zephyr compiler supported targets")[1]["id"]
    assert [t["id"] for t in spark.req("research_list", {}, c)[1]["tasks"]] == [own]
    assert spark.req("research_get", {"id": own}, a)[0] == 404
    status, cancelled = spark.req("research_cancel", {"id": first}, b)
    assert status == 200 and cancelled["status"] == "cancelled"
    assert spark.req("research_get", {"id": first}, a)[1]["status"] == "cancelled"
    with spark.owner() as db:
        assert {t["id"] for t in orchestrator.listing(db)} == {first, own}
        digests = {t["id"]: t["family"] for t in orchestrator.listing(db)}
    assert digests[first] != digests[own] and len(digests[first]) == 16
    for token in (a, b):
        assert token not in digests[first] and bridge.fingerprint(token) not in digests[first]
    # Erasing the originating phone leaves the task with the individual and visible to the linked tablet.
    assert spark.req("unpair", {}, a)[0] == 200
    assert spark.req("research_list", {}, a)[0] == 403
    assert [t["id"] for t in spark.req("research_list", {}, b)[1]["tasks"]] == [first]
    with spark.owner() as db:
        assert orchestrator.get(db, first)["status"] == "cancelled"


def test_request_rules(spark, devices):
    a, _, _ = devices
    big = json.dumps({"objective": "x" * 600})
    assert spark.req("research_submit", token=a, raw=big)[0] == 400
    assert submit(spark, a, "y" * 301)[0] == 400
    assert submit(spark, a, "   ")[0] == 400
    assert submit(spark, a, QUESTION, budget={"max_pages": 50})[0] == 400
    assert submit(spark, a, QUESTION, mode="continuous")[0] == 400
    assert submit(spark, a, QUESTION, mode=None)[0] == 400
    assert spark.req("research_list", {"family": "x"}, a)[0] == 400
    assert spark.req("research_get", {"id": "not-a-uuid"}, a)[0] == 400
    assert spark.req("research_get", {"id": "6f1c1f0e-8c9a-4f63-9f0e-3f3f2c1b2a10", "x": 1}, a)[0] == 400
    assert submit(spark, a, "Write to jane.doe@example.com about Zephyr") == (400, {"error": "private_data"})
    assert submit(spark, "not-a-credential")[0] == 403
    assert spark.req("research_list", {})[0] == 403
    assert spark.req("research_list", {}, a, origin="http://evil.example")[0] == 403
    assert spark.req("research_list", {}, a, origin="http://" + spark.host)[0] == 200
    with spark.owner() as db:
        assert orchestrator.listing(db) == [], "nothing was queued by a rejected request"


def test_rate_limit_per_family_survives_a_restart(spark, devices):
    """UAT S-02: the hourly limit is per pairing family (a linked device does not get its own ten) and is kept in
    the Pocket database, so restarting the bridge does not reset it."""
    a, b, c = devices
    for n in range(bridge.SUBMISSIONS_PER_HOUR):
        assert submit(spark, a, f"Zephyr compiler question {n}", mode="quick_lookup")[0] == 201
    assert submit(spark, a, "Zephyr compiler question 11", mode="quick_lookup")[0] == 429
    assert submit(spark, b, "Zephyr compiler question 12", mode="quick_lookup")[0] == 429, "per family"
    assert submit(spark, c, "Zephyr compiler question 13", mode="quick_lookup")[0] == 201, "another family"
    spark.server.store = bridge.Store(spark.server.store.path)   # a restarted bridge on the same database
    assert submit(spark, b, "Zephyr compiler question 14", mode="quick_lookup")[0] == 429
    assert len(spark.req("research_list", {}, b)[1]["tasks"]) == 10
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 11
    assert spark.req("unpair", {"family": True}, a)[0] == 200
    spark.server.store.sweep()
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 1, "erased family leaves no trace"


def test_writes_paused_is_507_not_a_dropped_connection(spark, devices, monkeypatch):
    """UAT S-04: instance regulation pausing writes answers 507 with a code the page can explain."""
    from neuroscifi.instance.errors import WritesPaused

    def paused(*args, **kwargs):
        raise WritesPaused("web memory writes are paused: low disk")
    monkeypatch.setattr(orchestrator, "submit", paused)
    a, _, _ = devices
    assert submit(spark, a) == (507, {"error": "writes_paused"})
    assert spark.req("research_list", {}, a)[0] == 200


def test_non_latin_question_fits_the_research_body_cap(spark, devices):
    """UAT S-08: 300 characters of CJK are ~900 UTF-8 bytes. research_submit accepts up to 1024 bytes; every other
    route keeps 512."""
    a, _, _ = devices
    question = "量子" * 150
    body = json.dumps({"objective": question, "mode": "quick_lookup"}, ensure_ascii=False).encode()
    assert 900 < len(body) <= bridge.RESEARCH_BODY_LIMIT
    assert spark.req("research_submit", token=a, raw=body)[0] == 201
    too_long = json.dumps({"objective": "量" * 301}, ensure_ascii=False).encode()
    assert spark.req("research_submit", token=a, raw=too_long)[0] == 400, "still at most 300 characters"
    oversized = json.dumps({"objective": "量" * 300, "mode": "x" * 200}, ensure_ascii=False).encode()
    assert len(oversized) > bridge.RESEARCH_BODY_LIMIT and spark.req("research_submit", token=a, raw=oversized)[0] == 400
    assert spark.req("research_list", token=a, raw=json.dumps({"x": "y" * 600}))[0] == 400
    assert spark.req("state", token=a, raw=json.dumps({"x": "y" * 600}))[0] == 400


def test_family_cap_over_http(spark, devices):
    """UAT S-02: a pairing family holds at most six devices; link refuses to mint a code for a full family and a code
    minted before it filled up is refused at pairing."""
    a, b, _ = devices
    first = spark.req("link", {}, a)[1]["code"]
    second = spark.req("link", {}, b)[1]["code"]
    status, latest = spark.req("pair", {"code": first})   # the third device
    assert status == 201
    for _ in range(bridge.FAMILY_DEVICES - 3):            # fourth to sixth, each linked by the previous one
        code = spark.req("link", {}, latest["key"])[1]["code"]
        status, latest = spark.req("pair", {"code": code})
        assert status == 201
    assert spark.req("link", {}, a) == (409, {"error": "family_full"})
    assert spark.req("pair", {"code": second}) == (409, {"error": "family_full"})
    with spark.owner() as db:
        tag = bridge.family_tag(spark.server.store.family(a), db)
        assert len([p for p in spark.server.store.pairings(db) if p[1] == tag]) == 6


def test_pocket_says_plainly_when_no_research_worker_runs(spark, devices, tmp_path):
    """R6 setup (h): without a worker, Pocket questions stayed "Queued" with no reason. research_list says whether a
    worker runs (its heartbeat, scheduler.worker_status); a stale beat or a dead process is no worker."""
    from neuroscifi.webcortex import scheduler, services
    a, _, _ = devices
    submit(spark, a, QUESTION)
    assert spark.req("research_list", {}, a)[1]["worker_running"] is False
    scheduler._beat(str(spark.instance), services.holder_id())          # a worker of this process beats
    assert spark.req("research_list", {}, a)[1]["worker_running"] is True
    status = scheduler.worker_status(str(spark.instance), now=time.time() + scheduler.HEARTBEAT_STALE + 1)
    assert status["running"] is False and status["note"].startswith("Your machine has no research worker running")
    dead = subprocess.Popen(["true"])
    dead.wait()
    scheduler._beat(str(spark.instance), f"{services.host_digest()}:{dead.pid}:1:0")
    assert spark.req("research_list", {}, a)[1]["worker_running"] is False


def test_a_running_worker_beats_and_removes_its_beat_when_it_stops(tmp_path, monkeypatch):
    from neuroscifi.webcortex import scheduler
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True}, time.time())
    stop = threading.Event()
    worker = threading.Thread(target=scheduler.work, args=(str(path),), kwargs={"stop": stop, "poll": 0.05,
                                                                              "idle": False}, daemon=True)
    worker.start()
    deadline = time.monotonic() + 10
    while not scheduler.worker_status(str(path))["running"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert scheduler.worker_status(str(path))["running"] is True
    assert json.loads(Path(scheduler.heartbeat_path(path)).read_text()).keys() == {"holder", "at"}
    stop.set()
    worker.join(10)
    assert not Path(scheduler.heartbeat_path(path)).exists() and not scheduler.worker_status(str(path))["running"]


def test_scenario_f_phone_queues_spark_runs_tablet_reads(spark, devices, web):
    a, b, c = devices
    task_id = submit(spark, a, QUESTION)[1]["id"]
    queued = submit(spark, a, "Zephyr compiler build time improvements", mode="quick_lookup")[1]["id"]
    assert spark.req("research_cancel", {"id": queued}, b)[1]["status"] == "cancelled"   # tablet cancels
    out = scheduler.work(spark.instance, once=True, fixture=web, providers=[corpus()])
    assert [(p["task_id"], p["status"]) for p in out["processed"]] == [(task_id, "completed")]
    status, done = spark.req("research_get", {"id": task_id}, b)
    assert status == 200 and done["status"] == "completed" and done["stage"] is None
    assert done["stages_done"] == ["discovering", "reading", "evaluating", "synthesizing"]
    report = done["report"]
    assert set(report) == {"live", "reasoning", "answer", "verdict", "contradictions", "uncertainties", "limitations",
                           "freshness", "sources", "caution"}  # reasoning: the model-written answer (R6 D8), None without one
    # ADR-065 (Wave 4 lane D): the caution reaches a family device as plain text only (no own-answer flag, no facts)
    assert set(report["caution"]) == {"answer", "verdict"} and len(report["caution"]["answer"]) == len(report["answer"])
    assert all(x is None or isinstance(x, str) for x in [*report["caution"]["answer"], report["caution"]["verdict"]])
    assert report["verdict"] is None, "only a claim check has a verdict"
    assert all(set(x) == {"text", "type", "citations", "status", "confidence", "copies", "independent_sources"}
                   for x in report["answer"])
    assert all(x["confidence"] is None or 0 <= x["confidence"] <= 1 for x in report["answer"])
    assert {x["status"] for x in report["answer"][1:]} <= {"corroborated", "single_source", "contested"}
    assert report["live"] is True and len(report["sources"]) == 3
    assert {s["retrieval_mode"] for s in report["sources"]} == {"live"}
    assert all(set(s) == {"n", "title", "url", "domain", "published_at", "retrieved_at", "retrieval_mode"}
               for s in report["sources"])
    quotes = [x for x in report["answer"] if x["type"] == "quote"]
    assert quotes and "4.2.0" in quotes[0]["text"] and quotes[0]["citations"]
    assert {n for x in report["answer"] for n in x["citations"]} <= {s["n"] for s in report["sources"]}
    assert len(json.dumps(done)) < 64_000
    assert spark.req("research_get", {"id": task_id}, c)[0] == 404
    assert [t["status"] for t in spark.req("research_list", {}, b)[1]["tasks"]] == ["cancelled", "completed"]
    with spark.owner() as db:
        owner = {t["id"]: t["status"] for t in orchestrator.listing(db)}
        full = orchestrator.get(db, task_id)
    assert owner == {task_id: "completed", queued: "cancelled"}
    assert "usage" in full["result"] and "usage" not in report, "the phone gets a trimmed report"
    assert spark.req("research_cancel", {"id": task_id}, b)[1]["status"] == "completed"   # terminal stays


def test_claim_check_reports_its_verdict(spark, devices, web):
    a, b, _ = devices
    claim = "Is it true that the Zephyr compiler version 4.2.0 was released on 17 November 2026?"
    task_id = submit(spark, a, claim)[1]["id"]
    out = scheduler.work(spark.instance, once=True, fixture=web, providers=[corpus()])
    assert [(p["task_id"], p["status"]) for p in out["processed"]] == [(task_id, "completed")]
    done = spark.req("research_get", {"id": task_id}, b)[1]
    assert done["mode"] == "fact_verification"
    verdict = done["report"]["verdict"]
    assert set(verdict) == {"label", "confidence", "statement", "citations"}
    assert verdict["label"] == "supported" and 0.5 < verdict["confidence"] <= 1
    assert "4.2.0" in verdict["statement"]
    assert set(verdict["citations"]) <= {s["n"] for s in done["report"]["sources"]}


def test_main_rejects_missing_instance(tmp_path, capsys):
    with pytest.raises(SystemExit):
        bridge.main(["--db", str(tmp_path / "m.sqlite"), "--instance-db", str(tmp_path / "missing.sqlite")])
    assert "cannot open instance" in capsys.readouterr().err


def test_phone_report_carries_copies_and_independent_sources():
    """Integrator fix after L7: the Pocket projection forwarded only text/type/citations/status/confidence, so the
    "N copies, M independent sources" line never reached a phone. Values are bounded integers or None."""
    from neuroscifi.pocket.server import phone_report
    report = phone_report({"answer": [{"text": "q", "type": "quote", "citations": [1, 2, 3], "status": "single_source",
                                       "confidence": 0.6, "copies": 3, "independent_sources": 1},
                                      {"text": "r", "type": "quote", "citations": [1], "copies": "3",
                                       "independent_sources": -1}],
                           "sources": []})
    items = report["answer"]
    assert (items[0]["copies"], items[0]["independent_sources"]) == (3, 1)
    assert (items[1]["copies"], items[1]["independent_sources"]) == (None, None)


def test_phone_report_carries_the_model_written_answer_and_its_rules_note():
    """R6 D8: Pocket never showed the model-written answer although its Limitations said "Model-written answer ... 1
    sentence(s) passed". The projection now carries who wrote it, the guarded sentences with citations and claim
    states, and the rules notes; a template report carries only its notes."""
    from neuroscifi.pocket.server import phone_report
    note = "NeuroSciFi note: this answer is about Rust, the programming language."
    raw = {"answer": [], "sources": [], "reasoning": {
        "generated_by": "model:qwen3", "status": "model", "label": "Model-written summary by qwen3",
        "answer": [{"text": "Rust 1.0 was published in May 2015, according to one source.", "citations": [1, "2", 3],
                    "claims": ["C1"], "states": {"C1": "single_source", "C2": "<b>bogus</b>"}, "hedged": True},
                   {"text": "Flagged sentence.", "citations": [2], "states": {}, "flag": {"problem": "overstated"}},
                   {"text": 7, "citations": [1]}],
        "rejected": [{"text": "secret rejected text", "reasons": ["x"]}], "usage": {"calls": 2},
        "note": {"text": note, "by": "rules"}}}
    x = phone_report(raw)["reasoning"]
    assert x == {"generated_by": "model:qwen3", "note": note, "unanswered": None, "answer": [
        {"text": "Rust 1.0 was published in May 2015, according to one source.", "citations": [1, 3],
         "states": ["single_source"], "flagged": False},
        {"text": "Flagged sentence.", "citations": [2], "states": [], "flagged": True}]}
    assert "secret rejected text" not in json.dumps(phone_report(raw))
    template = phone_report({"answer": [], "reasoning": {"generated_by": "template", "answer": [{"text": "x"}],
                                                         "unanswered": {"text": "Not established."}}})["reasoning"]
    assert template == {"generated_by": "template", "answer": [], "note": None, "unanswered": "Not established."}
    assert phone_report({"answer": []})["reasoning"] is None


def test_pocket_private_data_rules_are_the_sparks_own():
    """R2-05 (R4 retest): Pocket POSTed a question with an e-mail address to research_submit and showed the Spark's
    400 refusal. research-ui.mjs now refuses before sending, with copies of the webcortex/safety.py patterns whose
    rule is the pattern alone; this keeps the copies identical (source and flags) and the Spark still screens."""
    import re
    from pathlib import Path
    from neuroscifi.webcortex import safety
    js = (Path(bridge.__file__).parent / "web" / "research-ui.mjs").read_text()
    block = re.search(r"const PRIVATE_RULES=\[\n(.*?)\n\]\.map", js, re.S).group(1)
    copied = re.findall(r'\["(\w+)",String\.raw`([^`]*)`,"(i?)"\],', block)
    assert len(copied) == len(block.splitlines()), block
    expected = [(k, rx.pattern, "i" if rx.flags & re.IGNORECASE else "") for k, rx in safety._PRIVACY_PATTERNS
                if k in {k for k, _, _ in copied}]
    assert copied == expected
    for kind in ("credit_card", "iban", "phone", "ipv4", "ipv6", "secret"):     # need a check beyond the pattern
        assert kind not in {k for k, _, _ in copied}
