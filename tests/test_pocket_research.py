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

from neuroscifi.dialogue import turn
from neuroscifi.instance import store
from neuroscifi.pocket import server as bridge
from neuroscifi.webcortex import orchestrator, scheduler, services, state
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
    assert report["verdict"] == {"label": "supported", "confidence": 0.912, "statement": "s" * 300, "citations": [1, 2],
                                 "state": None, "independent_groups": None, "contradicting": [], "supporting": []}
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
    # Day 1 (package 1): without a model only a question about the world is sent; a bare topic is not one, and the
    # sentence it gets says how to ask
    status, said = submit(spark, c, "Zephyr compiler supported targets")
    from neuroscifi.dialogue import danger_help        # the sentence ends with the line of where to turn (text F)
    assert status == 200 and said["said"] == danger_help.where_to_turn("Zephyr compiler supported targets", turn.NO_MODEL)
    assert "Questions about the world" in said["said"]
    own = submit(spark, c, "Which targets does the Zephyr compiler support?")[1]["id"]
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
    assert submit(spark, a, "What did jane.doe@example.com write about Zephyr?") == (400, {"error": "private_data"})
    assert submit(spark, "not-a-credential")[0] == 403
    assert spark.req("research_list", {})[0] == 403
    assert spark.req("research_list", {}, a, origin="http://evil.example")[0] == 403
    assert spark.req("research_list", {}, a, origin="http://" + spark.host)[0] == 200
    with spark.owner() as db:
        assert orchestrator.listing(db) == [], "nothing was queued by a rejected request"


def test_a_resume_answer_is_a_read_and_spends_nothing_of_the_hourly_limit(spark, devices):
    """V1 K4 (spec 5.4: resume "inserts no task, needs no web access and spends no budget"): "Pick up where we
    stopped" answers with a state card and queues nothing, so it is not one of the family's queued questions."""
    a, _, _ = devices
    for _ in range(bridge.SUBMISSIONS_PER_HOUR + 2):
        status, card = submit(spark, a, "Pick up where we stopped")
        assert status == 200 and card["kind"] == "resume" and "id" not in card
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 0
    assert submit(spark, a, "Zephyr compiler question 1", mode="quick_lookup")[0] == 201     # the ten are whole
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 1          # a queued one counts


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
                           "freshness", "sources", "caution",  # reasoning: the model-written answer (R6 D8), None without one
                           # LIVING S2b-1, additive: what the answer model's chooser reads
                           *PHONE_ADDED}
    # ADR-065 (Wave 4 lane D): the caution reaches a family device as plain text only (no own-answer flag, no facts)
    assert set(report["caution"]) == {"answer", "verdict"} and len(report["caution"]["answer"]) == len(report["answer"])
    assert all(x is None or isinstance(x, str) for x in [*report["caution"]["answer"], report["caution"]["verdict"]])
    assert report["verdict"] is None, "only a claim check has a verdict"
    assert all(set(x) == {"text", "type", "citations", "status", "confidence", "copies", "independent_sources", "state"}
                   for x in report["answer"])
    assert all(x["confidence"] is None or 0 <= x["confidence"] <= 1 for x in report["answer"])
    assert {x["status"] for x in report["answer"][1:]} <= {"corroborated", "single_source", "contested"}
    assert report["live"] is True and len(report["sources"]) == 3
    assert {s["retrieval_mode"] for s in report["sources"]} == {"live"}
    assert all(set(s) == {"n", "title", "url", "domain", "published_at", "retrieved_at", "retrieval_mode", "cited", "flags",
                          "future_published_at", "date_source", "source_type"} for s in report["sources"])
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
    assert set(verdict) == {"label", "confidence", "statement", "citations", "state", "independent_groups", "contradicting",
                            "supporting"}
    assert verdict["state"] == "supported" and verdict["independent_groups"]["contradicting"] == 0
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
         "states": ["single_source"], "flagged": False, "hedged": True, "insufficiency": False},
        {"text": "Flagged sentence.", "citations": [2], "states": [], "flagged": True, "hedged": False, "insufficiency": False}],
        "status": "model", "abstained": False, "gaps": [], "rejected_count": 1, "period": None}
    assert "secret rejected text" not in json.dumps(phone_report(raw))
    template = phone_report({"answer": [], "reasoning": {"generated_by": "template", "answer": [{"text": "x"}],
                                                         "unanswered": {"text": "Not established."}}})["reasoning"]
    assert template == {"generated_by": "template", "answer": [], "note": None, "unanswered": "Not established.",
                        "status": None, "abstained": False, "gaps": [], "rejected_count": None, "period": None}
    assert phone_report({"answer": []})["reasoning"] is None
    # reasoning.py window_note: the period words reach the phone, without the claim count
    period = {"text": "NeuroSF note: no sentence of this answer rests on ...", "by": "rules", "window_seconds": 2678400,
              "claims": 2, "undated": 1, "search_dated": 1}
    sent = phone_report({"answer": [], "reasoning": {**raw["reasoning"], "period": period}})["reasoning"]["period"]
    assert sent == {"text": period["text"], "window_seconds": 2678400, "undated": 1, "search_dated": 1}
    # a NaN or an infinity never reaches the phone (its JSON would not parse there)
    for bad in (float("nan"), float("inf")):
        sent = phone_report({"answer": [], "reasoning": {**raw["reasoning"], "period": {**period, "window_seconds": bad}}})
        assert sent["reasoning"]["period"]["window_seconds"] is None
        json.loads(json.dumps(sent, allow_nan=False))


def test_a_long_note_is_shown_whole_sentences_only():
    """REVIEW_S2B1 M1: the verdict note on a 200-character statement, the period words and the sense note together pass
    600 characters; Pocket shows the cautions first, whole, and says further notes are left out, never a word cut."""
    from neuroscifi.pocket.server import phone_report
    from neuroscifi.webcortex import reasoning
    statement = ("the Zephyr 4.2.0 compiler release from the Northwind language foundation is recommended for production "
                 "builds on older embedded targets with very little memory in its long term support channel today")
    verdict = reasoning.verdict_note({"verdict": {"statement": statement, "state": "not_evaluated"}})["text"]
    period = ("No sentence of this answer rests on a statement dated within the period the question asks about (the "
              "last 31 days); 2 of the statements it rests on are undated; 1 of the statements it rests on is dated "
              "only by a search engine.")
    sense = "This answer is about Zephyr, the programming language. Zephyr also names a video game; those sources were read, not cited."
    text = f"{verdict} {period} {sense}"
    assert len(text) > 600
    shown = phone_report({"answer": [], "reasoning": {"generated_by": "template", "note": {"text": text}}})["reasoning"]["note"]
    assert shown == (f"{verdict} {period} This answer is about Zephyr, the programming language. "
                     f"{reasoning.NOTE_MORE}") and len(shown) <= 600


def test_the_largest_stored_report_still_fits_a_saved_copy():
    """REVIEW_S2B1 m7: the fields LIVING S2b-1 added make a saved copy larger; the largest report-shaped object stored
    in the tree (the corpus's stored part), saved as research-ui.mjs saveOffline builds the entry, stays under the
    vault's MAX_SAVED_BYTES (64000)."""
    import re
    import subprocess
    from neuroscifi.pocket.server import phone_report
    root = Path(__file__).resolve().parents[1]
    limit = int(re.search(r"MAX_SAVED_BYTES=(\d+)", (root / "src/neuroscifi/pocket/web/research-ui.mjs").read_text()).group(1))
    hints = {"sources", "reasoning", "verdict", "uncertainties", "limitations", "freshness", "comparison"}
    forbidden = re.compile(r"held.?out|sealed|withheld|blind", re.I)
    reports = []

    def walk(x):
        if isinstance(x, dict) and isinstance(x.get("answer"), list) and hints & set(x):
            reports.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for p in subprocess.run(["git", "ls-files", "*.json"], cwd=root, capture_output=True, text=True,
                            check=True).stdout.split("\n"):
        if p and not forbidden.search(p):
            try:
                walk(json.loads((root / p).read_text()))
            except (ValueError, UnicodeDecodeError):
                pass
    assert len(reports) > 700
    sizes = [len(json.dumps({"id": "0f8fad5b-d9cb-469f-a165-70867728950e", "created": 1796000000000, "keep": "day",
                             "research": {"id": "0f8fad5b-d9cb-469f-a165-70867728950e", "objective": "q" * 300,
                                          "status": "completed", "mode": "quick_lookup", "updated": 1796000000.0,
                                          "report": phone_report(r)}},
                            separators=(",", ":"), ensure_ascii=False).encode()) for r in reports]
    assert max(sizes) < limit == 64000, max(sizes)


def test_a_source_read_in_a_way_not_said_is_not_called_live():
    """REVIEW_S2B1 m8: a missing or unknown retrieval mode is sent as None (not asserted live); the page then shows no
    read badge (research-ui.mjs), the answer model reads it as unknown."""
    from neuroscifi.pocket.server import phone_report
    from neuroscifi.webcortex import synthesis, types
    modes = [None, "cache", "live", "rendered", "api", "feed", "carrier-pigeon", 7]
    sources = [{"n": i + 1, "title": "t", "url": "https://a.example/", "retrieval_mode": m} for i, m in enumerate(modes)]
    sent = [s["retrieval_mode"] for s in phone_report({"answer": [], "sources": sources})["sources"]]
    assert sent == [None, "cache", "live", "live", "live", "live", None, None]
    # N2: every mode of the one definition is said as cache or live; a new mode fails here until it is classified
    # (in synthesis.LIVE_MODES or as the cache), never silently turned into unknown or live
    assert set(types.RETRIEVAL_MODES) == {"cache", *synthesis.LIVE_MODES}
    every = [{"n": i + 1, "title": "t", "url": "https://a.example/", "retrieval_mode": m}
             for i, m in enumerate(types.RETRIEVAL_MODES)]
    sent = [s["retrieval_mode"] for s in phone_report({"answer": [], "sources": every})["sources"]]
    assert sent == ["cache" if m == "cache" else "live" for m in types.RETRIEVAL_MODES]


PHONE_ADDED = {"findings", "totals", "comparison", "methodology_rows", "sense", "set_aside_count", "monitoring", "table",
               "answered_from_memory", "change"}


def test_phone_report_carries_what_the_answer_model_reads_and_nothing_private():
    """LIVING S2b-1: the facts the answer model's chooser reads, added to the phone's shape (additive), each bounded;
    memory, consolidation, usage, the context pack and the refused sentences never reach a phone."""
    from neuroscifi.pocket.server import phone_report
    raw = {
        "live": True, "answer": [{"text": "2 sources read.", "status": "summary", "citations": [1]},
                                 {"text": "It is 412 km long.", "type": "quote", "citations": [1, 2], "status": "corroborated",
                                  "verification": {"state": "conflicting", "basis": "x"}},
                                 {"text": "Older item.", "type": "quote", "citations": [1], "status": "single_source"}],
        "findings": [{"statement": "It is 412 km long.", "citations": [1], "status": "contested",
                      "verification": {"state": "disputed"}, "claims": ["k1"], "key": "secretkey", "related": [2]}] * 3,
        "verdict": {"label": "supported", "state": "supported", "statement": "s", "citations": [1], "confidence": 0.9,
                    "independent_groups": {"supporting": 2, "contradicting": 1}, "contradicting": ["c9", 7, "x" * 99],
                    "reasons": ["r"]},
        "contradictions": [{"a": {"id": "c9", "text": "412", "citation": 1}, "b": {"id": "c3", "text": "520", "citation": 2},
                            "reason": "value", "assessment": "open", "verdict": True}],
        "uncertainties": ["u"] * 25, "limitations": [],
        "freshness": {"class": "release", "satisfied": False, "newest_source_at": 1.0, "window_seconds": 2678400.0},
        "sources": [{"n": 1, "title": "a", "url": "http://a.example/", "domain": "a.example", "published_at": 1.0,
                     "retrieved_at": 2.0, "retrieval_mode": "rendered", "cited": True, "date_source": "search_engine",
                     "search_published_at": 1.0, "source_type": "tertiary", "future_published_at": 9.0,
                     "flags": {"injection": [{"pattern": "p", "count": 1}], "truncated_extraction": True,
                               "js_suspected": True, "hidden_removed": 3, "boilerplate_removed": 9}}],
        "comparison": {"items": ["Zig", "Rust"], "rows": [{"aspect": "safety", "A": {"text": "a", "citations": [1]},
                                                           "B": {"text": "b", "citations": [2]}}]},
        "methodology": [{"source": 1}, {"source": 2}],
        "sense": {"name": "Rust", "sense": "language", "label": "the programming language", "note": "NeuroSF note: n.",
                  "set_aside": ["http://game.example/"], "sources": {"http://a.example/": "language"}},
        "set_aside": {"http://x.example/": "another sense"},
        "monitoring": {"below_threshold": True, "decision": "answer", "score": 0.2,
                       "sufficiency": {"enough": False, "why": ["one group"], "shown": ["s"]}},
        "dependencies": {"packages": []},
        "memory": {"answered_from_memory": True, "knowledge_ids": [41]}, "consolidation": {"provisional": [9]},
        "usage": {"tokens": 5}, "context_pack": {"items": [{"content": "private"}]},
        "reasoning": {"generated_by": "model:m", "status": "model", "abstained": True,
                      "answer": [{"text": "It is 412 km long.", "citations": [1], "claims": ["C1"],
                                  "states": {"C1": "temporally_unresolved"}, "hedged": True, "insufficiency": True}],
                      "rejected": [{"text": "secret rejected text", "reasons": ["x"]}] * 2,
                      "gaps": [{"text": "An independent measurement.", "by": "model"}, {"text": ""}]}}
    r = phone_report(raw)
    assert PHONE_ADDED <= set(r)
    assert r["answer"][1]["state"] == "conflicting" and r["answer"][2]["state"] is None
    assert r["findings"][0] == {"statement": "It is 412 km long.", "citations": [1], "status": "contested", "state": "disputed"}
    assert r["totals"] == {"answer": 3, "contradictions": 1, "uncertainties": 25, "limitations": 0, "sources": 1, "findings": 3}
    assert len(r["uncertainties"]) == 20, "the cap stays; totals says the list was cut"
    v = r["verdict"]
    assert (v["state"], v["independent_groups"], v["contradicting"]) == ("supported", {"supporting": 2, "contradicting": 1}, ["c9"])
    c = r["contradictions"][0]
    assert c["verdict"] is True and (c["a"]["id"], c["b"]["id"]) == ("c9", "c3")
    assert r["freshness"]["window_seconds"] == 2678400.0
    s = r["sources"][0]
    assert s["retrieval_mode"] == "live" and s["cited"] is True and s["future_published_at"] == 9.0
    assert (s["date_source"], s["source_type"]) == ("search_engine", "tertiary")
    assert s["flags"] == {"injection": 1, "truncated": True, "js_suspected": True, "hidden_removed": 3}
    assert r["comparison"] == {"items": ["Zig", "Rust"], "rows_total": 1, "rows": [
        {"aspect": "safety", "A": {"text": "a", "citations": [1]}, "B": {"text": "b", "citations": [2]}}]}
    assert r["methodology_rows"] == 2 and r["set_aside_count"] == 2 and r["table"] is True
    assert r["sense"] == {"label": "the programming language", "note": "NeuroSF note: n."}
    assert r["monitoring"] == {"below_threshold": True, "decision": "answer", "sufficiency": {"enough": False, "why": ["one group"]}}
    x = r["reasoning"]
    assert (x["status"], x["abstained"], x["gaps"], x["rejected_count"]) == ("model", True, ["An independent measurement."], 2)
    assert x["answer"][0]["states"] == ["temporally_unresolved"] and x["answer"][0]["hedged"] and x["answer"][0]["insufficiency"]
    text = json.dumps(r)
    assert r["answered_from_memory"] is True       # the phone already reads it in the lead; the knowledge ids stay
    for private in ("secret rejected text", "knowledge_ids", "consolidation", "context_pack",
                    "secretkey", "\"tokens\"", "\"score\""):
        assert private not in text, private
    # an old or bare report: every added field has its empty value, nothing raises
    bare = phone_report({"answer": []})
    assert bare["findings"] == [] and bare["comparison"] is None and bare["monitoring"] is None and bare["sense"] is None
    assert bare["totals"]["answer"] == 0 and bare["totals"]["findings"] is None and bare["table"] is False
    assert bare["answered_from_memory"] is False and bare["change"] is None


def test_every_claim_state_reaches_the_phone():
    """LIVING S2a review M3: the phone's sentence states came through a fixed list that dropped conflicting,
    temporally_unresolved and not_evaluated. The list is now derived from webcortex/claims.py VerificationState; a
    state added there and not passed here fails this test."""
    from neuroscifi.pocket.server import claim_states, phone_report
    from neuroscifi.webcortex import claims
    assert set(claims.VERIFICATION_STATES) <= set(claim_states())
    for value in [s.value for s in claims.VerificationState] + ["corroborated", "single_source", "contested"]:
        raw = {"answer": [], "sources": [], "reasoning": {"generated_by": "model:m", "status": "model", "answer": [
            {"text": "One sentence.", "citations": [1], "claims": ["C1"], "states": {"C1": value}}]}}
        assert phone_report(raw)["reasoning"]["answer"][0]["states"] == [value], value
    raw["reasoning"]["answer"][0]["states"] = {"C1": "<b>bogus</b>"}
    assert phone_report(raw)["reasoning"]["answer"][0]["states"] == []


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


def test_day1_p7_each_429_names_its_limit(spark, devices):
    """Day 1 package 7: every 429 Pocket's server sends says which limit was reached, so the phone can say it in
    plain words; none is an empty body."""
    import uuid
    a, _, c = devices
    for n in range(bridge.SUBMISSIONS_PER_HOUR):
        assert submit(spark, a, f"Zephyr compiler question {n}", mode="quick_lookup")[0] == 201
    assert submit(spark, a, "Zephyr compiler question 11", mode="quick_lookup") == (429, {"error": "hourly_limit"})
    save = lambda: spark.req("save", {"id": str(uuid.uuid4()), "channel": "light", "value": "dim", "learn": False}, c)
    assert {save()[0] for _ in range(128)} == {201}
    assert save() == (429, {"error": "events_full"})


def _console_of(spark):
    import types
    return types.SimpleNamespace(pocket_db=spark.server.store.path, db_path=spark.instance)


def test_day1_p7_unpair_takes_every_device_linked_through_it(spark):
    """K-1: a stolen phone links another browser, which links a third; Unpair of the stolen phone removes all three
    and the console's list said so before the press (who linked whom, and what Unpair takes with it)."""
    from neuroscifi.console import phones
    first = spark.req("pair", {"code": "invite"})[1]["key"]
    second = spark.req("pair", {"code": spark.req("link", {}, first)[1]["code"]})[1]["key"]
    third = spark.req("pair", {"code": spark.req("link", {}, second)[1]["code"]})[1]["key"]
    label = spark.server.store.label
    listed = {d["label"]: d for d in phones.devices(_console_of(spark))["devices"]}
    assert listed[label(second)]["linked_by"] == label(first) and listed[label(third)]["linked_by"] == label(second)
    assert listed[label(first)]["takes"] == [label(second), label(third)]
    assert listed[label(third)]["takes"] == []
    out = phones.unpair(_console_of(spark), label(first))
    assert out["unpaired"] == 3
    for key in (first, second, third):
        assert spark.req("research_list", {}, key)[0] == 403


def test_day1_p7_unpair_removes_the_device_before_it_forgets(spark, monkeypatch):
    """K-3: a request that lands while Unpair forgets is refused, so nothing is left behind with no device."""
    from neuroscifi.console import phones
    from neuroscifi.instance import store as istore
    token = spark.req("pair", {"code": "invite"})[1]["key"]
    real, codes = bridge.forget_family, []

    def forget_then_request(instance_db, family):
        codes.append(submit(spark, token, objective="What is the tallest mountain in Wales?")[0])
        return real(instance_db, family)
    monkeypatch.setattr(bridge, "forget_family", forget_then_request)
    phones.unpair(_console_of(spark), spark.server.store.label(token))
    assert codes == [403]
    with closing(istore.connect(spark.instance)) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_day1_p7_the_list_says_when_each_pairing_was_last_used(spark):
    """K-4: each device's last use is recorded (to the minute) and listed."""
    from neuroscifi.console import phones
    token = spark.req("pair", {"code": "invite"})[1]["key"]
    assert phones.devices(_console_of(spark))["devices"][0]["last_used"] is None
    spark.req("research_list", {}, token)
    used = phones.devices(_console_of(spark))["devices"][0]["last_used"]
    assert isinstance(used, int) and abs(used - time.time()) < 120


def test_day1_p7_unpairing_the_owners_own_phone_keeps_the_research_asked_from_it(spark):
    """Review N7: the owner's own phone asks as the owner; unpairing it ends its access and forgets its conversation
    and switches, never the owner's research."""
    from neuroscifi.console import phones
    from neuroscifi.instance import store as istore
    token = spark.req("pair", {"code": "invite"})[1]["key"]
    assert submit(spark, token)[0] == 201
    spark.server.store.own(spark.server.store.label(token), True)
    out = phones.unpair(_console_of(spark), spark.server.store.label(token))
    assert out == {"unpaired": 1, "forgotten": False}
    assert spark.req("research_list", {}, token)[0] == 403
    with closing(istore.connect(spark.instance)) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1


def test_day_followup_is_scoped_to_the_pairing(spark, devices):
    phone, linked, other = devices
    first = submit(spark, phone, "Is Harbor bus running tomorrow?")
    assert first[0] == 201, first
    status, answer = submit(spark, linked, "What about Sunday?")
    assert status == 201, answer
    task = spark.req("research_get", {"id": answer["id"]}, linked)[1]
    assert task["objective"] == "Is Harbor bus running on Sunday?"
    assert "Harbor" not in str(submit(spark, other, "What about Sunday?"))
    assert "Harbor" not in str(spark.req("research_list", {}, other))


@pytest.mark.parametrize("place,topic,case", [
    ("Vail", "housing", "revised"), ("Ashton", "roads", "slow"), ("Hillview", "zoning", "renamed"),
    ("Oakton", "schools", "duplicate"), ("Tilden", "lighting", "missing"), ("Cove", "water", "request"),
])
def test_packet_from_paired_phone(spark, devices, place, topic, case):
    """Transport, independent bytes and source citations through the phone projection, no physical phone."""
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    a, b, c = devices
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                             NameObject("/Subtype"): NameObject("/Type1"),
                                             NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for text in (f"{place} City Council Meeting Packet - Revised - August 14, 2026", "Item 8 - " + topic):
        sheet = writer.add_blank_page(600, 200)
        sheet[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
            {NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 10 Tf 10 50 Td ({text}) Tj ET".encode())
        sheet[NameObject("/Contents")] = writer._add_object(stream)
    data = BytesIO()
    writer.write(data)
    label = "Full package PDF" if case == "renamed" else "Meeting packet PDF"
    revise = "" if case == "missing" else "Revised"
    with FixtureWeb() as site, spark.owner() as db:
        site.add("city.example", "/", '<main><iframe src="http://records.example/list"></iframe></main>')
        site.add("records.example", "/list", f'''<main><a href="/expired.pdf">{label} Revised July 17, 2026</a>
            <a href="/original.pdf">{label} August 14, 2026</a>
            <a href="/file" aria-label="{label} {revise} August 14, 2026" target="_blank">View</a>''' +
                 (f'<a href="/file">{label} {revise} August 14, 2026</a>' if case == "duplicate" else "") + "</main>")
        site.add_redirect("records.example", "/file", "http://files.example/doc.pdf")
        site.add("files.example", "/doc.pdf", data.getvalue(), content_type="application/pdf",
                 delay=0.2 if case == "slow" else 0)
        query = (f"Find the latest meeting packet for {place} City Council at http://city.example/."
                 f" Check whether it was revised, find the {topic} items and their page numbers.")
        if case == "request":
            query += " Save it in my work folder on laptop."
        code, task = submit(spark, a, query)
        assert code == 201 and "id" in task, task
        svc = services.build(db, spark.instance, fixture=site, providers=[])
        try:
            done = orchestrator.run(db, task["id"], svc)
            assert done["status"] == ("partial" if case == "request" else "completed"), (
                done.get("error"), (done.get("result") or {}).get("answer"))
            status, other = spark.req("research_get", {"id": task["id"]}, b)
            assert status == 200
            report = other["report"]
            assert "p. 2" in report["answer"][0]["text"] and topic in report["answer"][0]["text"]
            assert "2026-08-14" in report["answer"][0]["text"]
            assert any(s["url"] == "http://files.example/doc.pdf" for s in report["sources"])
            assert not site.requests_to("records.example", "/expired.pdf")
            if case == "missing":     # 1.1.6: the listing is silent, the cover is not, and the other link is gone: said
                assert "The cover is marked revised; the listing does not say so." in report["answer"][0]["text"]
                assert "no longer published (HTTP 404)" in report["answer"][0]["text"]
                assert "Marked revised." not in report["answer"][0]["text"]
            assert spark.req("research_get", {"id": task["id"]}, c)[0] == 404
            assert not db.execute("SELECT 1 FROM nervous_requests").fetchone()
        finally:
            svc.close()
