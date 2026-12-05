"""`nsf web …` and `nsf forget research|knowledge|source` through neuroscifi.cli.main, offline: FixtureWeb serves
the pages and CorpusProvider stands in for the search engines (via the cli.SERVICES_OPTIONS test hook)."""
import json
from types import SimpleNamespace

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import cli as icli
from neuroscifi.webcortex import cli as wcli
from test_orchestrator import PAGES, QUESTION, T0, corpus, serve


def nsf(capsys, *argv):
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, (json.loads(captured.out) if code == 0 else captured.err)


@pytest.fixture
def db(tmp_path, capsys):
    path = str(tmp_path / "individual.sqlite")
    assert nsf(capsys, "init", "--db", path)[0] == 0
    return path


@pytest.fixture
def offline(web, monkeypatch):
    serve(web)
    # `now` for every `nsf web` handler is read by instance.cli.with_db, not taken from the services clock below, so
    # pin it there too: otherwise the fixture's pages and predictions live at T0 while the commands judge them against
    # the real clock (a prediction made at T0 with check_after T0+7d becomes "due" the day that date passes).
    monkeypatch.setattr(icli, "time", SimpleNamespace(time=lambda: T0))
    monkeypatch.setattr(wcli, "SERVICES_OPTIONS", {"fixture": web, "providers": [corpus()], "clock": lambda: T0})
    return web


def submitted(path, question, **kwargs):
    """A task submitted with an explicit kind (the command line no longer takes one; orchestrator.submit does)."""
    from neuroscifi.instance import store
    from neuroscifi.webcortex import orchestrator
    conn = store.connect(path)
    try:
        return orchestrator.submit(conn, question, T0, origin="cli", **kwargs)
    finally:
        conn.close()


def enable(capsys, db, *extra):
    code, out = nsf(capsys, "web", "config", "--enable", "--set", "min_domain_interval=0", *extra, "--db", db)
    assert code == 0, out
    return out


def test_pocket_research_without_enable_says_what_else_is_needed(capsys, db):
    """R6 setup (e): `nsf web config --pocket-research` without --enable did nothing visible on Pocket. Web access
    is never switched on implicitly; the reply says it is still off and lists the other steps."""
    assert main(["web", "config", "--pocket-research", "--db", db]) == 0
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    assert out["config"]["pocket_research"] is True and out["config"]["enabled"] is False
    assert "nsf web config --enable" in out["next_steps"][0] and "Research panel" in out["next_steps"][0]
    assert any("--instance-db" in s for s in out["next_steps"]) and any("nsf web work" in s for s in out["next_steps"])
    assert captured.err.startswith("nsf web config: warning: Web Cortex is off")
    code, both = nsf(capsys, "web", "config", "--enable", "--pocket-research", "--db", db)
    assert code == 0 and not any("--enable" in s for s in both["next_steps"])


def test_config_switches_and_validation(capsys, db):
    code, out = nsf(capsys, "web", "config", "--db", db)
    assert code == 0 and out["changed"] == [] and out["config"]["enabled"] is False
    code, out = nsf(capsys, "web", "config", "--enable", "--autonomous", "--pocket-research", "--browser",
                    "--set", 'private_terms=["Zorblax"]', "--set", "cache_max_age_days=7", "--db", db)
    assert code == 0 and out["changed"] == ["autonomous", "browser_rendering", "cache_max_age_days", "enabled",
                                            "pocket_research", "private_terms"]
    cfg = out["config"]
    assert cfg["enabled"] and cfg["autonomous"] and cfg["pocket_research"] and cfg["browser_rendering"]
    assert cfg["private_terms"] == ["Zorblax"] and cfg["cache_max_age_days"] == 7.0
    code, out = nsf(capsys, "web", "config", "--disable", "--no-autonomous", "--no-pocket-research", "--no-browser",
                    "--db", db)
    assert code == 0 and not any(out["config"][k] for k in ("enabled", "autonomous", "pocket_research",
                                                             "browser_rendering"))
    assert nsf(capsys, "web", "config", "--set", "nonsense=1", "--db", db)[0] == 2
    code, err = nsf(capsys, "web", "config", "--set", "engines=[bing", "--db", db)
    assert code == 2 and "not valid JSON" in err
    code, err = nsf(capsys, "web", "config", "--set", "noequals", "--db", db)
    assert code == 2 and "KEY=JSON" in err
    code, err = nsf(capsys, "web", "config", "--set", 'openwebsearch_url="http://example.com:3210"', "--db", db)
    assert code == 2 and "loopback" in err


@pytest.mark.parametrize("argv", [
    ("ask", "What is the latest Zephyr release?"), ("search", "zephyr compiler"), ("fetch", "https://example.com/"),
    ("deps",), ("deps", "--audit"), ("daemon", "start"), ("health", "--probe"), ("work", "--once"),
    ("curiosity", "--propose", "1")])
def test_network_commands_refuse_while_disabled(capsys, db, argv):
    code, err = nsf(capsys, "web", *argv, "--db", db)
    assert code == 2 and "Web access is disabled" in err


def test_disabled_tick_and_status_stay_quiet(capsys, db):
    code, out = nsf(capsys, "web", "tick", "--db", db)
    assert code == 0 and out["skipped"][0]["what"] == "everything"
    code, out = nsf(capsys, "web", "status", "--db", db)
    assert code == 0 and out["enabled"] is False and out["tasks"] == {}
    assert out["node"]["gpu_note"] == "GPU not used by Web Cortex (ADR-022)" and out["node"]["cpus"]
    assert out["public_cache"]["exists"] is False and out["daemon"]["base_url"] == "http://127.0.0.1:3210"
    code, out = nsf(capsys, "web", "health", "--db", db)
    assert code == 0 and out["probed"] is False and "reachable" in out["daemon"]


def test_ask_inline_then_inspect_review_refresh_and_forget(capsys, db, offline):
    enable(capsys, db)
    code, task = nsf(capsys, "web", "ask", QUESTION, "--db", db)
    assert code == 0, task
    assert task["status"] == "completed" and task["result"]["live"] is True and len(task["result"]["sources"]) == 3
    tid = task["id"]
    code, listed = nsf(capsys, "web", "tasks", "--db", db)
    assert code == 0 and listed[0]["id"] == tid and "result" not in listed[0]
    assert nsf(capsys, "web", "tasks", "--status", "queued", "--db", db)[1] == []
    code, shown = nsf(capsys, "web", "show", tid, "--db", db)
    assert code == 0 and shown["result"]["answer"]
    code, ev = nsf(capsys, "web", "evidence", tid, "--db", db)
    assert code == 0 and len(ev["sources"]) == 3 and all(c["untrusted"] for c in ev["claims"])
    code, status = nsf(capsys, "web", "status", "--db", db)
    assert status["tasks"] == {"completed": 1} and status["public_cache"]["exists"] and \
        status["public_cache"]["documents"] >= 3 and status["provider_health"]["corpus"]["successes"] >= 1

    kid = task["result"]["consolidation"]["provisional"][0]
    code, known = nsf(capsys, "web", "knowledge", "--db", db)
    assert code == 0 and kid in [i["id"] for i in known["items"]]
    code, found = nsf(capsys, "web", "knowledge", "Zephyr compiler version", "--db", db)
    assert code == 0 and found["matched"] >= 1
    code, preds = nsf(capsys, "web", "predictions", "--db", db)
    assert code == 0 and any(p["knowledge_id"] == kid for p in preds)
    assert nsf(capsys, "web", "predictions", "--due", "--db", db)[1] == []
    code, reviewed = nsf(capsys, "web", "review", str(kid), "--accept", "--note", "checked", "--db", db)
    assert code == 0 and reviewed["status"] == "accepted" and reviewed["pending_closed"]
    code, refreshed = nsf(capsys, "web", "refresh", str(kid), "--db", db)
    assert code == 0 and refreshed["status"] == "queued" and refreshed["mode"] == "fact_verification"
    code, cancelled = nsf(capsys, "web", "cancel", refreshed["id"], "--db", db)
    assert code == 0 and cancelled["status"] == "cancelled"
    code, err = nsf(capsys, "web", "resume", refreshed["id"], "--db", db)
    assert code == 2 and "cancelled" in err
    code, ran = nsf(capsys, "web", "refresh", str(kid), "--run", "--db", db)
    assert code == 0 and ran["status"] in ("completed", "partial")
    code, archived = nsf(capsys, "web", "archive", str(kid), "--note", "old", "--db", db)
    assert code == 0 and archived["status"] == "archived"
    code, err = nsf(capsys, "web", "reject", str(kid), "--db", db)
    assert code == 2 and "archived" in err   # an archived version is history; it cannot be rejected
    code, gone = nsf(capsys, "web", "forget", str(kid), "--db", db)
    assert code == 0 and gone["status"] != "absent"
    assert nsf(capsys, "web", "review", str(kid), "--accept", "--db", db)[0] == 2
    assert nsf(capsys, "web", "show", "no-such-task", "--db", db)[0] == 2


def test_queue_then_resume_and_worker(capsys, db, offline):
    enable(capsys, db)
    code, queued = nsf(capsys, "web", "ask", QUESTION, "--queue", "--budget-json", '{"max_pages": 2}', "--db", db)
    assert code == 0 and queued["status"] == "queued" and queued["budget"]["max_pages"] == 2
    code, resumed = nsf(capsys, "web", "resume", queued["id"], "--db", db)
    assert code == 0 and resumed["status"] in ("completed", "partial")
    code, second = nsf(capsys, "web", "ask", QUESTION, "--queue", "--db", db)
    code, worked = nsf(capsys, "web", "work", "--once", "--db", db)
    assert code == 0 and worked["processed"][0]["task_id"] == second["id"]
    assert worked["stopped_by_signal"] is False
    assert nsf(capsys, "web", "work", "--once", "--db", db)[1]["processed"] == []
    code, err = nsf(capsys, "web", "ask", QUESTION, "--budget-json", "{oops", "--db", db)
    assert code == 2 and "not valid JSON" in err


def test_worker_stops_on_sigterm(capsys, db, offline, monkeypatch):
    import os
    import signal
    from neuroscifi.webcortex import scheduler
    enable(capsys, db)
    real = scheduler.work

    def work(path, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)   # arrives while the worker waits for tasks
        return real(path, **kwargs)
    monkeypatch.setattr(scheduler, "work", work)
    code, out = nsf(capsys, "web", "work", "--poll", "30", "--db", db)
    assert code == 0 and out["stopped_by_signal"] is True and out["processed"] == []
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL or callable(signal.getsignal(signal.SIGTERM))


def test_ask_privacy_screen_and_authorised_disclosure(capsys, db, offline):
    enable(capsys, db, "--set", 'private_terms=["Zorblax"]')
    code, err = nsf(capsys, "web", "ask", "Zorblax Zephyr compiler version", "--queue", "--db", db)
    assert code == 2 and "private data" in err
    code, err = nsf(capsys, "web", "search", "mail me at someone@example.org", "--db", db)
    assert code == 2 and "private data" in err and "not sent" in err
    code, task = nsf(capsys, "web", "ask", "Zorblax Zephyr compiler version", "--queue", "--allow-private-terms",
                     "--db", db)
    assert code == 0 and task["status"] == "queued"


def test_search_and_fetch_offline(capsys, db, offline):
    enable(capsys, db)
    code, out = nsf(capsys, "web", "search", "Zephyr compiler release", "--limit", "2", "--db", db)
    assert code == 0 and 1 <= len(out["results"]) <= 2 and out["usage"]["queries"] == 1
    assert out["results"][0]["provider"] == "corpus" and "untrusted" in out["notice"]
    assert nsf(capsys, "web", "search", "x", "--limit", "99", "--db", db)[0] == 2
    (host, path_), (title, _, paragraphs) = next(iter(PAGES.items()))
    code, doc = nsf(capsys, "web", "fetch", f"http://{host}{path_}", "--db", db)
    assert code == 0 and doc["title"] == title and doc["text_chars"] > 0 and "markdown" not in doc
    assert "text" not in doc and doc["retrieval_mode"] == "live"
    code, doc = nsf(capsys, "web", "fetch", f"http://{host}{path_}", "--markdown", "--db", db)
    assert code == 0 and paragraphs[0][:30] in doc["markdown"]
    code, err = nsf(capsys, "web", "fetch", "http://internal.test/", "--db", db)
    assert code == 2


def test_monitor_lifecycle_and_tick(capsys, db, offline):
    enable(capsys, db)
    code, mon = nsf(capsys, "web", "monitor", "add", QUESTION, "--interval-hours", "6", "--db", db)
    assert code == 0 and mon["status"] == "active" and mon["interval_seconds"] == 6 * 3600
    assert mon["mode"] == "continuous"
    assert nsf(capsys, "web", "monitor", "add", "x", "--interval-hours", "0.1", "--db", db)[0] == 2
    mid = str(mon["id"])
    assert [m["id"] for m in nsf(capsys, "web", "monitor", "list", "--db", db)[1]] == [mon["id"]]
    assert nsf(capsys, "web", "monitor", "pause", mid, "--db", db)[1]["status"] == "paused"
    assert nsf(capsys, "web", "monitor", "list", "--status", "active", "--db", db)[1] == []
    assert nsf(capsys, "web", "monitor", "resume", mid, "--db", db)[1]["status"] == "active"
    code, ticked = nsf(capsys, "web", "tick", "--queue", "--max-tasks", "1", "--db", db)
    assert code == 0 and ticked["queued"] and ticked["queued"][0]["origin"] == f"monitor:{mid}"
    assert any("autonomous research is off" in s.get("reason", "") for s in ticked["skipped"])
    assert nsf(capsys, "web", "monitor", "stop", mid, "--db", db)[1]["status"] == "stopped"
    assert nsf(capsys, "web", "monitor", "resume", mid, "--db", db)[0] == 2


def test_tick_runs_due_monitor_inline(capsys, db, offline):
    enable(capsys, db)
    nsf(capsys, "web", "monitor", "add", QUESTION, "--interval-hours", "1", "--db", db)
    code, ticked = nsf(capsys, "web", "tick", "--db", db)
    assert code == 0 and ticked["ran"] and ticked["ran"][0]["status"] in ("completed", "partial")


def test_curiosity_rank_and_propose(capsys, db, offline):
    enable(capsys, db)
    code, task = nsf(capsys, "web", "ask", QUESTION, "--db", db)
    code, ranked = nsf(capsys, "web", "curiosity", "--limit", "5", "--db", db)
    assert code == 0 and ranked["proposed"] == [] and isinstance(ranked["candidates"], list)
    for c in ranked["candidates"]:
        assert {"target", "kind", "utility", "reason"} <= set(c)
    code, proposed = nsf(capsys, "web", "curiosity", "--propose", "1", "--db", db)
    assert code == 0
    for p in proposed["proposed"]:
        assert p["proposed"] is True and p["pending_id"] and p["status"] == "queued"


def test_nsf_forget_research_knowledge_and_source(capsys, db, offline, tmp_path):
    from neuroscifi.webcortex.cache import PublicCache
    enable(capsys, db)
    first = nsf(capsys, "web", "ask", QUESTION, "--db", db)[1]
    kid = first["result"]["consolidation"]["provisional"][0]
    code, out = nsf(capsys, "forget", "knowledge", str(kid), "--db", db)
    assert code == 0 and out["status"] != "absent"
    assert nsf(capsys, "forget", "knowledge", str(kid), "--db", db)[1]["status"] == "absent"
    code, out = nsf(capsys, "forget", "research", first["id"], "--db", db)
    assert code == 0 and out["status"] != "absent"
    assert nsf(capsys, "web", "show", first["id"], "--db", db)[0] == 2

    second = nsf(capsys, "web", "ask", QUESTION, "--db", db)[1]
    host, path_ = next(iter(PAGES))
    url = f"http://{host}{path_}"
    cache_file = tmp_path / "individual.webcache.sqlite"
    cache = PublicCache(cache_file)
    try:
        assert cache.lookup(url) is not None
    finally:
        cache.close()
    code, out = nsf(capsys, "forget", "source", url, "--db", db)
    assert code == 0 and out["public_cache"]["entries_removed"] >= 1
    cache = PublicCache(cache_file)
    try:
        assert cache.lookup(url) is None
    finally:
        cache.close()
    code, ev = nsf(capsys, "web", "evidence", second["id"], "--db", db)
    assert url not in [s["url"] for s in ev["sources"]] and len(ev["sources"]) == 2
    other = list(PAGES)[1][0]
    code, out = nsf(capsys, "forget", "source", other, "--db", db)
    assert code == 0 and out["public_cache"]["entries_removed"] >= 1
    assert nsf(capsys, "forget", "source", "never-seen.example", "--db", db)[1]["status"] == "absent"


def test_bench_reports_clearly_when_unavailable(capsys, db, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 1 and name == "bench" or name == "neuroscifi.webcortex.bench":
            raise ImportError("No module named 'neuroscifi.webcortex.bench'")
        return real_import(name, globals, locals, fromlist, level)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    code = main(["web", "bench", "--anything", "goes"])
    assert code == 2 and "benchmark is not available" in capsys.readouterr().err


def test_bench_passes_arguments_through(capsys, monkeypatch):
    import sys
    import types
    seen = {}
    module = types.ModuleType("neuroscifi.webcortex.bench")
    module.main = lambda argv: seen.setdefault("argv", argv) and 0
    monkeypatch.setitem(sys.modules, "neuroscifi.webcortex.bench", module)
    assert main(["web", "bench", "--offline", "--out", "x.json"]) == 0
    assert seen["argv"] == ["--offline", "--out", "x.json"]


def test_feeds_cache_and_requeue_commands(capsys, db, offline, tmp_path):
    enable(capsys, db)
    code, out = nsf(capsys, "web", "feeds", "add", "https://lab.example/rss", "--db", db)
    assert code == 0 and out["feeds"] == ["https://lab.example/rss"]
    assert nsf(capsys, "web", "feeds", "list", "--db", db)[1]["count"] == 1
    assert nsf(capsys, "web", "feeds", "add", "ftp://x", "--db", db)[0] == 2
    assert nsf(capsys, "web", "feeds", "remove", "https://lab.example/rss", "--db", db)[1]["feeds"] == []
    assert nsf(capsys, "web", "cache", "stats", "--db", db)[1]["public_cache"]["exists"] is False
    done = nsf(capsys, "web", "ask", QUESTION, "--db", db)[1]
    code, out = nsf(capsys, "web", "cache", "prune", "--db", db)
    assert code == 0 and out["pruned"]["removed_urls"] >= 0 and out["public_cache"]["exists"] is True
    code, out = nsf(capsys, "web", "requeue", done["id"], "--db", db)
    assert code == 2 and "completed" in out
    queued = nsf(capsys, "web", "ask", QUESTION, "--queue", "--db", db)[1]
    nsf(capsys, "web", "cancel", queued["id"], "--db", db)
    code, out = nsf(capsys, "web", "requeue", queued["id"], "--db", db)
    assert code == 0 and out["parent_id"] == queued["id"] and out["requeued"] == "child" and out["origin"] == "cli"


# ---- review remediation V2 ---------------------------------------------------------------------------------------

def test_search_browser_user_agent_switch_is_off_by_default_and_reported(capsys, db):
    """ADR-032: the owner opt-in for the search daemon's browser User-Agents is off by default, settable, and shown
    by status and health with the install's honest_user_agent."""
    code, out = nsf(capsys, "web", "config", "--db", db)
    assert out["config"]["search_browser_user_agent"] is False
    code, out = nsf(capsys, "web", "config", "--search-browser-ua", "--db", db)
    assert code == 0 and out["changed"] == ["search_browser_user_agent"] and out["config"]["search_browser_user_agent"]
    code, out = nsf(capsys, "web", "status", "--db", db)
    assert out["switches"]["search_browser_user_agent"] is True and "honest_user_agent" in out["daemon"]
    code, out = nsf(capsys, "web", "health", "--db", db)
    assert out["search_browser_user_agent"] is True and "honest_user_agent" in out
    code, out = nsf(capsys, "web", "config", "--no-search-browser-ua", "--db", db)
    assert out["config"]["search_browser_user_agent"] is False
    assert nsf(capsys, "web", "config", "--set", 'search_browser_user_agent="yes"', "--db", db)[0] == 2


@pytest.mark.parametrize("opt_in", [False, True])
def test_daemon_start_passes_the_owner_switch_and_names_patch_ua(capsys, db, monkeypatch, opt_in):
    from neuroscifi.instance.errors import ValidationError
    from neuroscifi.webcortex.providers import openwebsearch
    seen = []

    def start(self, **kwargs):
        seen.append(kwargs)
        if not kwargs.get("allow_browser_user_agent"):
            raise ValidationError(f"open-webSearch at {self.package_dir} sends forged browser User-Agents: run "
                                  "`npm run patch-ua` there, or pass allow_browser_user_agent=True to accept that")
        return {"started": True}

    monkeypatch.setattr(openwebsearch.Daemon, "start", start)
    enable(capsys, db, *(("--search-browser-ua",) if opt_in else ()))
    code, out = nsf(capsys, "web", "daemon", "start", "--db", db)
    assert seen == [{"allow_browser_user_agent": opt_in}]
    if opt_in:
        assert code == 0 and out["started"] is True
    else:
        assert code == 2 and "npm run patch-ua" in out and "--search-browser-ua" in out


@pytest.mark.parametrize("argv", [
    ("tasks", "--limit", "0"), ("knowledge", "--limit", "-1"), ("search", "x", "--limit", "0"),
    ("curiosity", "--limit", "0"), ("curiosity", "--propose", "-1"), ("predictions", "--limit", "0"),
    ("monitor", "add", "topic", "--interval-hours", "nan"), ("monitor", "add", "topic", "--interval-hours", "inf"),
    ("crawl", "http://a.example/", "--max-pages", "0"), ("tick", "--max-tasks", "-1")])
def test_cli_bounds_are_checked_before_anything_runs(capsys, db, argv):
    """C-P3: limits >= 1, counts >= 0, finite intervals (argparse exits 2 with a usage message)."""
    with pytest.raises(SystemExit) as exc:
        main(["web", *argv, "--db", db])
    assert exc.value.code == 2


def test_cli_refresh_is_the_owners_task_not_autonomous(capsys, db, offline):
    """A-P2-2: `nsf web refresh` works while the daily autonomous allowance is zero (origin 'refresh-owner:<id>',
    the owner's refresh of that item, C-08)."""
    enable(capsys, db, "--set", 'daily_autonomous={"tasks":0,"requests":0,"bytes":0}')
    task = submitted(db, QUESTION, mode="fact_verification")       # a claim checked, so a provisional item exists
    code, task = nsf(capsys, "web", "resume", task["id"], "--db", db)
    kid = task["result"]["consolidation"]["provisional"][0]
    code, out = nsf(capsys, "web", "refresh", str(kid), "--db", db)
    assert code == 0 and out["origin"] == f"refresh-owner:{kid}" and out["budget"]["max_requests"] > 0


def test_crawl_investigates_sources_into_a_task(capsys, db, offline):
    """A-P2-5: `nsf web crawl URL` reads the seed and same-site links into a deep_research task with recorded
    sources, searching nothing."""
    offline.add("news-one.example", "/", "<html><head><title>News one</title></head><body><article><h1>News</h1>"
                "<p>The front page of a news site about compilers and embedded systems.</p>"
                "<a href='/zephyr'>Zephyr 4.2</a> <a href='http://elsewhere.example/x'>off-site</a></article></body></html>")
    enable(capsys, db)
    code, out = nsf(capsys, "web", "crawl", "http://news-one.example/", "--max-pages", "3", "--depth", "1", "--db", db)
    assert code == 0, out
    assert out["mode"] == "deep_research" and out["origin"] == "cli" and out["status"] in ("completed", "partial")
    code, ev = nsf(capsys, "web", "evidence", out["id"], "--db", db)
    urls = {s["url"] for s in ev["sources"]}
    assert "http://news-one.example/" in urls and "http://news-one.example/zephyr" in urls
    assert all("elsewhere" not in u for u in urls) and {s["provider"] for s in ev["sources"]} == {"crawl"}
    assert not [e for e in ev["events"] if e["kind"] in ("query", "search")]


def test_feeds_discover_lists_advertised_feeds(capsys, db, offline):
    offline.add("news-one.example", "/blog", "<html><head><title>Blog</title>"
                "<link rel='alternate' type='application/rss+xml' href='/feed.xml'></head><body>hi</body></html>")
    enable(capsys, db)
    code, out = nsf(capsys, "web", "feeds", "discover", "http://news-one.example/blog", "--db", db)
    assert code == 0 and out["feeds"] == ["http://news-one.example/feed.xml"] and "feeds_added" not in out
    code, out = nsf(capsys, "web", "feeds", "discover", "http://news-one.example/blog", "--add", "--db", db)
    assert out["feeds_added"] == ["http://news-one.example/feed.xml"]
    assert nsf(capsys, "web", "feeds", "list", "--db", db)[1]["feeds"] == ["http://news-one.example/feed.xml"]


# ---- UAT RC1 regressions (lane L2) --------------------------------------------------------------------------------

def test_privacy_refusal_names_the_cli_flag_and_status_survives_a_corrupt_cache(capsys, db, offline, tmp_path):
    """W-21: the CLI's privacy refusal names --allow-private-terms (not the API argument). S-05: `nsf web status`
    and `nsf web work --once` keep working over a corrupt public cache (quarantined and rebuilt, recorded)."""
    enable(capsys, db, "--set", 'private_terms=["Quokkazz"]')
    code, err = nsf(capsys, "web", "ask", "Where does Quokkazz live?", "--queue", "--db", db)
    assert code == 2 and "--allow-private-terms" in err and "authorization=" not in err
    from pathlib import Path
    cache = Path(db).with_name("individual.webcache.sqlite")
    cache.write_bytes(b"\x00garbage" * 2048)
    code, out = nsf(capsys, "web", "status", "--db", db)
    assert code == 0 and out["public_cache"]["exists"] and out["public_cache"]["quarantined"]
    cache.write_bytes(b"\x00garbage" * 2048)
    code, out = nsf(capsys, "web", "work", "--once", "--db", db)
    assert code == 0
    from neuroscifi.instance import store
    conn = store.open_existing(db)
    try:
        warnings = [r[0] for r in conn.execute("SELECT detail FROM web_events WHERE task_id IS NULL AND kind='error'")]
    finally:
        conn.close()
    assert any("public_cache" in w for w in warnings)


def test_ask_answers_history_questions_from_memory_and_refuses_bare_follow_ups(capsys, db):
    """T1-04 / T1-10 on the command line: a question about the individual's own understanding is answered from
    evolution.changes (no task, no search); a question that only points back ("that version") has no earlier
    question to take its subject from and asks for it (exit 2) instead of researching something else."""
    enable(capsys, db)
    for year in (1998, 1999):
        code, out = nsf(capsys, "knowledge", "assert",
                        f"Rao and Ballard published the predictive coding model of the visual cortex in {year}.",
                        "--db", db)
        assert code == 0, out
    code, out = nsf(capsys, "web", "ask", "What has changed in your understanding of predictive coding?", "--db", db)
    assert code == 0 and out["kind"] == "history" and out["topic"] == "predictive coding"
    assert any(len(s["versions"]) == 2 for s in out["history"]["subjects"])
    code, err = nsf(capsys, "web", "ask", "Is that version secure, stable and recommended?", "--queue", "--db", db)
    assert code == 2 and "Which version do you mean?" in err
    assert nsf(capsys, "web", "tasks", "--db", db)[1] == []


def test_a_history_question_is_researched_on_the_web_with_web(capsys, db):
    """--web is the way out of the stored-history answer (it was --mode before); the history answer says so."""
    enable(capsys, db)
    question = "What has changed in your understanding of predictive coding?"
    code, out = nsf(capsys, "web", "ask", question, "--db", db)
    assert code == 0 and out["kind"] == "history"
    assert out["note"].endswith("(add --web to research the question on the web)")
    code, task = nsf(capsys, "web", "ask", question, "--web", "--queue", "--db", db)
    assert code == 0 and task["status"] == "queued" and task["objective"] == question and "kind" not in task


# ---- AUTO-KIND package D: a person does not choose the kind of research ---------------------------------------------

@pytest.mark.parametrize("value", ["quick_lookup", "fact_verification", "no-such-kind"])
def test_ask_with_mode_is_refused_with_one_sentence_and_queues_nothing(capsys, db, value):
    enable(capsys, db)
    code = main(["web", "ask", QUESTION, "--queue", "--mode", value, "--db", db])
    captured = capsys.readouterr()
    assert code == 2 and captured.out == "" and captured.err == wcli.ASK_MODE_REFUSED + "\n"
    assert wcli.ASK_MODE_REFUSED == ("--mode is no longer accepted: NeuroSciFi chooses the kind of research from the "
                                     "question. Run the same command without --mode.")
    assert nsf(capsys, "web", "tasks", "--db", db)[1] == []


def test_monitor_add_with_mode_is_refused_and_saved_monitors_keep_their_kind(capsys, db):
    from neuroscifi.instance import store
    from neuroscifi.webcortex import scheduler
    enable(capsys, db)
    code = main(["web", "monitor", "add", QUESTION, "--interval-hours", "6", "--mode", "continuous", "--db", db])
    captured = capsys.readouterr()
    assert code == 2 and captured.out == "" and captured.err == wcli.MONITOR_MODE_REFUSED + "\n"
    assert wcli.MONITOR_MODE_REFUSED == ("--mode is no longer accepted: every new monitor is a continuous "
                                         "investigation. Run the same command without --mode.")
    assert nsf(capsys, "web", "monitor", "list", "--db", db)[1] == []
    conn = store.connect(db)
    try:                                     # a monitor saved before, with another kind
        old = scheduler.monitor_add(conn, "Zephyr releases", T0, interval=6 * 3600.0, mode="fact_verification",
                                    authorized_by="owner")
    finally:
        conn.close()
    code, new = nsf(capsys, "web", "monitor", "add", QUESTION, "--interval-hours", "6", "--db", db)
    assert code == 0 and new["mode"] == "continuous"
    listed = {m["id"]: m["mode"] for m in nsf(capsys, "web", "monitor", "list", "--db", db)[1]}
    assert listed == {old["id"]: "fact_verification", new["id"]: "continuous"}


def test_mode_is_hidden_from_help_and_web_is_shown(capsys):
    for argv in (["web", "ask", "--help"], ["web", "monitor", "add", "--help"]):
        with pytest.raises(SystemExit):
            main(argv)
        out = capsys.readouterr().out
        assert "--mode" not in out
    with pytest.raises(SystemExit):
        main(["web", "ask", "--help"])
    assert "--web" in capsys.readouterr().out


def test_the_kind_names_are_the_consoles():
    import re
    from pathlib import Path
    from neuroscifi.webcortex.types import MODES
    console = (Path(wcli.__file__).parents[1] / "console" / "web" / "console.js").read_text(encoding="utf-8")
    block = console[console.index("const MODE_LABELS = {"):]
    block = block[:block.index("};")]
    labels = dict(re.findall(r"(\w+): '([^']+)'", block))
    assert set(wcli.KIND_NAMES) == set(MODES) and all(labels[k] == v for k, v in wcli.KIND_NAMES.items())


def _kind_model(db_path, fake, tmp_path):
    from neuroscifi.inference import config as iconfig
    from neuroscifi.instance import store
    key = tmp_path / "api_key"
    key.write_text("test-key\n")
    key.chmod(0o600)
    conn = store.connect(db_path)
    try:
        iconfig.set_config(conn, {"base_url": fake.url, "model": "fake-model", "key_file": str(key)}, T0)
    finally:
        conn.close()


@pytest.fixture
def fake():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "inference"))
    from fake_openai import FakeOpenAI
    server = FakeOpenAI().start()
    try:
        yield server
    finally:
        server.stop()


def test_a_queued_question_says_the_local_model_chose_its_kind(capsys, db, fake, tmp_path):
    enable(capsys, db)
    _kind_model(db, fake, tmp_path)
    fake.kind_replies.append({"content": json.dumps({"kind": "fact_verification", "because": "asks_if_true"})})
    code, task = nsf(capsys, "web", "ask", "Is the Eiffel Tower 330 metres tall?", "--queue", "--db", db)
    assert code == 0 and task["mode"] == "fact_verification" and len(fake.kind_requests) == 1
    assert task["chosen"] == ["Check a claim: it asks whether something is true", "Chosen by the local model."]


def test_a_queued_question_says_the_wording_chose_its_kind_and_why_not_the_model(capsys, db):
    enable(capsys, db)
    code, task = nsf(capsys, "web", "ask", "How tall is the Eiffel Tower?", "--queue", "--db", db)
    assert code == 0 and task["mode"] == "quick_lookup"
    assert task["chosen"] == ["Quick lookup: a short answer should do",
                              "Chosen from the wording; the local model was not used: no model is set up."]


def test_a_queued_question_says_a_fixed_rule_chose_its_kind(capsys, db):
    enable(capsys, db)
    code, task = nsf(capsys, "web", "ask", "Keep me posted on Zephyr compiler releases", "--queue", "--db", db)
    assert code == 0 and task["mode"] == "continuous"
    assert task["chosen"] == ["Continuous investigation: it asks to be kept informed", "Chosen by a fixed rule."]


def test_with_the_kind_choice_off_nothing_extra_is_printed(capsys, db, offline):
    enable(capsys, db, "--set", "kind_choice=false")
    code, task = nsf(capsys, "web", "ask", "How tall is the Eiffel Tower?", "--queue", "--db", db)
    assert code == 0 and task["mode"] == "quick_lookup" and "chosen" not in task and "choice" not in task
    code, done = nsf(capsys, "web", "ask", QUESTION, "--db", db)
    assert code == 0 and "chosen" not in done


def test_a_question_run_here_says_how_its_kind_was_chosen(capsys, db, offline):
    enable(capsys, db)
    code, done = nsf(capsys, "web", "ask", QUESTION, "--db", db)
    assert code == 0 and done["status"] in ("completed", "partial")
    assert done["chosen"][1].startswith("Chosen from the wording; the local model was not used: no model is set up")


def test_news_rendering_is_on_by_default_and_the_owner_can_turn_it_off(capsys, db):
    """ADR-041: news / time-sensitive questions may render (bounded) by default; --no-news-render turns it off, and
    with both rendering switches off a task gets no browser session."""
    from neuroscifi.webcortex.config import WebConfig
    code, out = nsf(capsys, "web", "config", "--db", db)
    assert out["config"]["news_rendering"] is True and out["config"]["browser_rendering"] is False
    assert out["config"]["daily_renders"] == 40
    assert WebConfig().budget_for("quick_lookup").max_browser_sessions == 1
    assert WebConfig().budget_for("quick_lookup").max_render_requests == 100
    assert WebConfig(news_rendering=False).budget_for("quick_lookup").max_browser_sessions == 0
    code, out = nsf(capsys, "web", "config", "--no-news-render", "--set", "daily_renders=5", "--db", db)
    assert code == 0 and out["changed"] == ["daily_renders", "news_rendering"]
    assert out["config"]["news_rendering"] is False and out["config"]["daily_renders"] == 5
    code, out = nsf(capsys, "web", "config", "--news-render", "--db", db)
    assert out["config"]["news_rendering"] is True
