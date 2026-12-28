"""The rules of the benchmark harness in scripts/assistance that decide a verdict. Offline: no scope, no network."""
import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import urllib.error

import pytest

HARNESS = Path(__file__).resolve().parents[1] / "scripts/assistance"
for part in (str(HARNESS), str(HARNESS / "bench_tracer")):
    if part not in sys.path:
        sys.path.append(part)

import bench                                    # noqa: E402
import bench_cases as cases                     # noqa: E402
import bench_child as child                     # noqa: E402
import nsf_bench_tracer as tracing              # noqa: E402


def line(trace, case, verified, *, harness="h", failures=(), **more):
    return {"trace": trace, "id": case, "group": cases.CASES.get(case, ("other",))[0], "trial": 1, "harness": harness,
            "outcome": "verified" if verified else "failed", "verified": verified, "false_completion": False,
            "product_status": "completed", "detail": {}, "context": {"tree": "t", "revision": "r", "loadavg": [1.0]},
            "times": {"wall_s": 1.0, "completion_s": 0.5 if verified else None},
            "reason": None if verified else {"error": None, "limitations": [], "failures": list(failures)}} | more


def results(path, lines, planned=None):
    path.mkdir()
    for name, found in (("trials.jsonl", lines), ("planned.jsonl", planned if planned is not None else lines)):
        (path / name).write_text("".join(json.dumps(x) + "\n" for x in found))
    return str(path)


def compared(capsys, ref, cand, allow=False):
    bench.compare(SimpleNamespace(ref=ref, cand=cand, json=True, allow_mixed_harness=allow))
    return json.loads(capsys.readouterr().out)


def test_a_planned_trial_without_a_line_and_a_missing_workflow_are_lost(tmp_path, capsys):
    ref = [line("a", "dev-slow", True), line("b", "dev-follow", True)]
    planned = [line("c", "dev-slow", True), line("d", "dev-follow", True)]
    out = compared(capsys, results(tmp_path / "ref", ref), results(tmp_path / "cand", planned[1:], planned))
    assert out["lost"] == ["dev-slow"]
    assert out["accounts"]["candidate"] | {"absent": ["dev-slow#1"], "planned": 2, "recorded": 1} == out["accounts"]["candidate"]
    nothing = compared(capsys, str(tmp_path / "ref"), results(tmp_path / "cand2", planned[1:]))
    assert nothing["lost"] == ["dev-slow"] and nothing["unequal_trials"] == ["dev-slow"]


def test_mixed_or_unrecorded_harness_files_are_refused(tmp_path, capsys):
    ref = results(tmp_path / "ref", [line("a", "dev-slow", True)])
    for name, harness in (("other", "g"), ("old", None)):
        cand = results(tmp_path / name, [line("b", "dev-slow", True, harness=harness)])
        with pytest.raises(SystemExit, match="one recorded harness"):
            compared(capsys, ref, cand)
        assert compared(capsys, ref, cand, allow=True)["warnings"]


def test_blocked_needs_an_independent_client_that_was_refused_too():
    failed = line("a", "pdf-02", False, failures=[{"code": "timeout"}])
    assert bench.verdict([failed], [failed]) == bench.NOT_DETERMINED
    answered = failed | {"probe": {"get": {"status": 200}}}
    assert bench.verdict([failed], [answered]) == "failed on both (a plain client was answered)"
    refused = failed | {"probe": {"get": {"error": "timeout"}}}
    assert bench.verdict([failed], [refused]) == "blocked"
    for code in ("blocked_policy", "tls_error"):        # the product's own rules are never the site's refusal
        own = line("a", "pdf-02", False, failures=[{"code": code}]) | {"probe": {"get": {"status": 503}}}
        assert bench.verdict([own], [own]) == bench.NOT_DETERMINED


def test_the_probe_is_one_head_and_one_get_with_its_own_name():
    asked = []

    def opener(request, timeout):
        asked.append((request.get_method(), request.get_header("User-agent"), timeout))
        raise urllib.error.URLError(ConnectionRefusedError())
    out = bench.probe("http://example.invalid/", opener)
    assert asked == [("HEAD", "bench-probe/1", 15), ("GET", "bench-probe/1", 15)]
    assert out["get"] == {"error": "connect_failed"} and bench.probe_refused({"probe": out})


def test_a_second_verdict_needs_amend(tmp_path):
    found = line("a", "mine", None, detail={"questions": ["q"]}) | {"outcome": "ungraded"}
    found["times"]["answer_s"] = 0.5
    where = results(tmp_path / "d", [found])
    (tmp_path / "d/answers/a").mkdir(parents=True)
    (tmp_path / "d/answers/a/replies.json").write_text("[]")
    given = dict(dir=where, trace="a", verdict="fail", grader="me", reason="wrong", amend=False)
    with pytest.raises(SystemExit, match="--grader"):
        bench.grade(SimpleNamespace(**given | {"grader": None}))
    bench.grade(SimpleNamespace(**given))
    with pytest.raises(SystemExit, match="--amend"):
        bench.grade(SimpleNamespace(**given | {"verdict": "pass"}))
    bench.grade(SimpleNamespace(**given | {"verdict": "pass", "amend": True}))
    assert bench.account(bench.load(where))["amended_verdicts"] == 1
    assert bench.rows(where, "verdicts.jsonl")[0]["sha256"].keys() == {"replies.json"}


def test_pair_alternates_which_tree_goes_first(tmp_path, monkeypatch):
    order = bench.pair_order(["x", "y"], 2)
    assert [(n, c, first[0]) for n, c, first in order] == [(1, "x", "ref"), (1, "y", "cand"), (2, "x", "cand"), (2, "y", "ref")]
    ran = []

    def trial(trace, case, number, tree, python, facts, out, *_):
        ran.append((case, out.name))
        return line(trace, case, True, harness=bench.harness()) | {"trial": number, "product_status": "completed",
                                                                  "times": {"wall_s": 1.0, "completion_s": 0.5}}
    monkeypatch.setattr(bench, "prepare", lambda tree: ("python", "3", False))
    monkeypatch.setattr(bench, "trial", trial)
    monkeypatch.setattr(bench, "context", lambda *a: {})
    bench.pair(SimpleNamespace(command="pair", ref=str(tmp_path), cand=str(tmp_path), out=str(tmp_path / "o"),
                               only="dev-slow", trials=2, timeout=5.0, label=None))
    assert [side for _, side in ran] == ["ref", "cand", "cand", "ref"]
    assert len(bench.load(tmp_path / "o/cand")) == 2 == len(bench.rows(tmp_path / "o/ref", "planned.jsonl"))


def packet_verdict(answer, case="revised", requests=()):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE nervous_requests(device)")
    db.executemany("INSERT INTO nervous_requests VALUES(?)", [(r,) for r in requests])
    report = {"answer": [{"text": answer}], "sources": [{"url": "http://files.example/doc.pdf"}]}

    def req(_name, _body, key):
        return (404, {}) if key == "c" else (200, {"status": "completed", "report": report})
    trial = SimpleNamespace(status="completed", extra={})
    child.grade_pkt(trial, SimpleNamespace(req=req), SimpleNamespace(requests_to=lambda *a: []), db, {"id": "1"},
                    "roads", "b", "c", 200, {"status": "completed"}, None, cases.packet_pdf("Ashton", "roads"), case)
    return trial


def test_a_plain_packet_fails_on_a_request_or_a_contradicted_revision():
    said = "Meeting date 2026-08-14. {} PDF verified (2 pages). p. 2 — Item 8 - roads"
    assert packet_verdict(said.format("Marked revised.")).verified
    requested = packet_verdict(said.format("Marked revised."), requests=["laptop"])
    assert not requested.verified and requested.checks["no_request"] is False
    for wrong in ("", "No revision mark on the listing or the cover.",
                  "The cover is marked revised; the listing does not say so.",     # the listing does say so
                  "Marked revised. The listing marks a revision that the cover of the document does not show."):
        assert not packet_verdict(said.format(wrong)).verified, wrong
    unlisted = "The cover is marked revised; the listing does not say so."
    assert packet_verdict(said.format(unlisted), case="missing").verified
    assert child.revision_truth("missing", cases.packet_pdf("Tilden", "lighting")) == (True, False)


def test_the_tracer_never_replaces_the_value_or_the_exception(monkeypatch):
    def broken(*_args):
        raise RuntimeError("tracer")
    value, mistake = object(), ValueError("product")

    def product(fail=False):
        if fail:
            raise mistake
        return value
    for target in ("_facts", "_emit"):
        with monkeypatch.context() as patched:
            patched.setattr(tracing, target, broken)
            wrapped = tracing.wrap(product, "network", "fetch", "x.product")
            assert wrapped() is value
            with pytest.raises(ValueError) as raised:
                wrapped(True)
            assert raised.value is mistake
            db = tracing._wrap_event(lambda *a, **kw: value)
            assert db(None, "t", "stage", {}) is value
    assert "x.product" in tracing.called


def test_the_install_is_read_without_writing_and_applied_without_the_key(tmp_path):
    from neuroscifi.inference import config as iconfig
    from neuroscifi.instance import store
    from neuroscifi.webcortex import state
    home = tmp_path / "config"
    (home / "inference").mkdir(parents=True)
    secret = "sk-not-to-be-recorded"
    (home / "inference/api_key").write_text(secret)
    (home / "inference/api_key").chmod(0o600)
    real = tmp_path / "real.sqlite"
    db = store.create(real, 1.0)
    iconfig.set_config(db, {"base_url": "http://127.0.0.1:1/v1", "model": "m"}, 1.0)
    state.set_config(db, {"enabled": True, "searxng_url": "http://127.0.0.1:2", "browser_rendering": False}, 1.0)
    db.close()
    (home / "setup.json").write_text(json.dumps({"db": str(real)}))
    before = sorted(p.name for p in tmp_path.iterdir())
    given = bench.owner_install(home)
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    assert given["key_file"] == str(home / "inference/api_key") and secret not in json.dumps(given)
    scratch = store.create(tmp_path / "scratch.sqlite", 1.0)
    told = child.apply_install(scratch, given | {"inference": given["inference"] | {"later_setting": 1}}, health=False)
    assert told["model"] == "m" and told["model_endpoint"] == "127.0.0.1:1" and told["searxng_endpoint"] == "127.0.0.1:2"
    assert told["not_applied"]["inference.later_setting"] == "this tree has no such setting"
    assert secret not in json.dumps(told)
    assert iconfig.read_key(iconfig.get_config(scratch)) == secret
    assert state.get_config(scratch).question_rendering == state.get_config(store.connect(real)).question_rendering
    scratch.close()


def test_a_follow_up_that_raises_keeps_its_exception_and_the_missing_reply(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HARNESS.parents[1] / "tests/nervous/mesh"))
    monkeypatch.syspath_prepend(str(HARNESS.parents[1] / "tests"))
    monkeypatch.setattr(child, "cpu_seconds", lambda group: 0.0)
    from neuroscifi.console import server

    def submit(_context, _params, _query, body):
        if body["objective"] == "second":
            raise RuntimeError("boom")
        return {"kind": "talk"}
    monkeypatch.setattr(server, "_web_submit", submit)
    trial = child.Trial(None)
    child.run_ask(trial, tmp_path, ["first", "second"])
    assert trial.status == "exception" and trial.error == "RuntimeError: boom"
    assert trial.extra["unanswered"] == ["second"] and trial.extra["profile"] == {"name": "bare"}
    assert json.loads((tmp_path / "replies.json").read_text())[1] == {
        "question": "second", "reply": None, "error": "RuntimeError: boom"}
