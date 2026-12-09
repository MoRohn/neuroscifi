"""The answer model (LIVING package S2a; src/neuroscifi/presence/web/answer-model.mjs): its node checks, and the
allow-list completeness test of V3-3 (.omc/handoffs/living/DESIGN_SURFACES.md section 6): every key the report
builders emit, at every depth, is either a field of a caution row or listed in NOT_CAUTIONS with why (no prefix covers
what lies under it). The keys are read from reports the real pipeline writes (the offline benchmark's quick questions
with no model, with the browser tests' fake model and with the model down) and from the builders' own source (every
top-level key they assign; every source flag, source key, answer item key, finding key and verdict key, the
package-registry verdict included), so a new cautionary field
fails here until the table names it. Limit: a key below the second level that no bench question triggers and that the
source scan does not read (for example inside dependencies or change) is not seen. That a row reads each field it
names is checked by the node checks (answer_model_check.mjs, one probe per row and field)."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODULE = ROOT / "src" / "neuroscifi" / "presence" / "web" / "answer-model.mjs"
BUILDERS = [ROOT / "src" / "neuroscifi" / "webcortex" / name for name in ("synthesis.py", "orchestrator.py", "reasoning.py")]
# containers whose keys are data (a URL, a claim id), not field names
MAPS = {"set_aside", "sense.sources", "reasoning.answer[].states"}


def test_answer_model_node_checks():
    out = subprocess.run(["node", "--max-old-space-size=512", str(HERE / "answer_model_check.mjs")], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "answer model checks passed" in out.stdout


def tables():
    script = (f"const m = await import({json.dumps(MODULE.as_uri())}); console.log(JSON.stringify("
              "{fields: m.CAUTIONS.flatMap((r) => r.fields), not: Object.keys(m.NOT_CAUTIONS)}));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, check=True)
    return json.loads(out.stdout)


def paths(report):
    found = set()

    def walk(x, p):
        if p:
            found.add(p)
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{p}.*" if p in MAPS else (f"{p}.{k}" if p else k))
        elif isinstance(x, list):
            for v in x:
                walk(v, f"{p}[]")
    walk(report, "")
    return found


def uncovered(found, listed):
    """A listed path covers itself, its list elements (x[]) and the data keys of a map (x.*); a path above a listed one
    is a container, whose own keys are checked one by one. Nothing is covered by a prefix (REVIEW_S2A M1)."""
    listed = set(listed)

    def covered(p):
        if p in listed or (p.endswith("[]") and p[:-2] in listed) or (p.endswith(".*") and p[:-2] in listed):
            return True
        return any(x.startswith(p + ".") or x.startswith(p + "[]") for x in listed)
    return sorted(p for p in found if not covered(p))


def _const(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _dict_keys(node):
    return {k for k in (_const(x) for x in node.keys if x is not None) if k}


def nested_keys():
    """Second-level keys the builders write, read from their source:
    - sources[].flags.<k>: flags["k"] = ..., x.flags["k"] = ..., a dict literal bound to flags (flags = {...},
      flags={...}) in extract.py and safety.py (every flag a Document can carry reaches the report: synthesis.py
      _report_flags copies them all);
    - sources[].<k>: the source entries synthesis.py _Sources writes (dict literals with n, url and flags) and the
      dates _source_dates adds (out["k"] = ...);
    - answer[].<k> and findings[].<k>: the item and finding literals and finding["k"] = ... in synthesis.py;
    - verdict.<k>: the keywords of dict(base|head, k=...) in _verdict (with unevaluated) and _registry_verdict (the
      package-registry path the bench does not take), and the base literal (REVIEW_S2A m1)."""
    keys = set()
    for name in ("extract.py", "safety.py"):
        tree = ast.parse((ROOT / "src" / "neuroscifi" / "webcortex" / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) and _const(node.slice) and (
                    (isinstance(node.value, ast.Name) and node.value.id == "flags")
                    or (isinstance(node.value, ast.Attribute) and node.value.attr == "flags")):
                keys.add(f"sources[].flags.{_const(node.slice)}")
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and any(
                    isinstance(t, ast.Name) and t.id == "flags" for t in node.targets):
                keys |= {f"sources[].flags.{k}" for k in _dict_keys(node.value)}
            if isinstance(node, ast.keyword) and node.arg == "flags" and isinstance(node.value, ast.Dict):
                keys |= {f"sources[].flags.{k}" for k in _dict_keys(node.value)}
    tree = ast.parse((ROOT / "src" / "neuroscifi" / "webcortex" / "synthesis.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            k = _dict_keys(node)
            if {"n", "url", "flags"} <= k:
                keys |= {f"sources[].{x}" for x in k}
        if isinstance(node, ast.FunctionDef) and node.name == "_source_dates":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Subscript) and isinstance(sub.ctx, ast.Store) and isinstance(sub.value, ast.Name) \
                        and sub.value.id == "out" and _const(sub.slice):
                    keys.add(f"sources[].{_const(sub.slice)}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "append" \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "items" and node.args \
                and isinstance(node.args[0], ast.Dict):
            if "text" in _dict_keys(node.args[0]):          # an answer item (the context pack appends {"content", ...})
                keys |= {f"answer[].{x}" for x in _dict_keys(node.args[0])}
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and any(
                isinstance(t, ast.Name) and t.id == "finding" for t in node.targets):
            keys |= {f"findings[].{x}" for x in _dict_keys(node.value)}
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name) \
                and node.value.id in ("f", "finding", "entry") and _const(node.slice):
            keys |= {f"findings[].{_const(node.slice)}"} | ({f"answer[].{_const(node.slice)}"} if node.value.id == "entry" else set())
        # verdict.<k>: the verdict builders (_verdict with its unevaluated, _registry_verdict, the package-registry path):
        # the base and head literals and every keyword of dict(base|head, k=...); "_" keys stay inside synthesis
        if isinstance(node, ast.FunctionDef) and node.name in ("_verdict", "_registry_verdict"):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Dict) and any(
                        isinstance(t, ast.Name) and t.id == "base" for t in sub.targets):
                    keys |= {f"verdict.{x}" for x in _dict_keys(sub.value)}
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "dict" and sub.args \
                        and isinstance(sub.args[0], ast.Name) and sub.args[0].id in ("base", "head"):
                    for kw in sub.keywords:
                        if kw.arg and not kw.arg.startswith("_"):
                            keys.add(f"verdict.{kw.arg}")
                            if isinstance(kw.value, ast.Dict):
                                keys |= {f"verdict.{kw.arg}.{x}" for x in _dict_keys(kw.value)}
    return keys


def builder_keys():
    """Every top-level report key the builders write: the dict synthesize() returns, report["k"] = ..., and
    report.setdefault("k", ...) in synthesis, orchestrator and reasoning."""
    keys = set()
    for path in BUILDERS:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "synthesize":
                for ret in ast.walk(node):
                    if isinstance(ret, ast.Return) and isinstance(ret.value, ast.Dict):
                        keys |= {k.value for k in ret.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name) \
                    and node.value.id == "report" and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                keys.add(node.slice.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setdefault" \
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "report" and node.args \
                    and isinstance(node.args[0], ast.Constant):
                keys.add(node.args[0].value)
    return keys


@pytest.fixture(scope="module")
def emitted():
    """Key paths of real reports: the benchmark's quick questions through the real pipeline, with no model, with the
    fake model of tests/e2e/test_reasoning_console.py (it restates the first supported claim and flags it) and with the
    model unreachable."""
    sys.path.insert(0, str(ROOT / "tests" / "inference"))
    from fake_openai import FakeOpenAI
    from neuroscifi.inference import config as iconfig
    from neuroscifi.webcortex.bench import corpus as C
    from neuroscifi.webcortex.bench import offline

    def reply(body):
        if body["messages"][0]["content"].startswith("You check an answer"):
            return {"content": json.dumps({"issues": [{"sentence": 1, "problem": "overstated", "note": "test flag"}],
                                           "gaps": ["an independent benchmark"]})}
        text = body["messages"][-1]["content"]
        claims = json.loads(text.split("<evidence>", 1)[1].split("</evidence>", 1)[0])["claims"]
        chosen = [c for c in claims if c.get("state") in ("corroborated", "supported")][:1]
        return {"content": json.dumps({"sentences": [{"claims": [c["id"]], "text": c["text"]} for c in chosen], "gaps": []})}

    class Replies(list):
        def __init__(self, fake):
            super().__init__()
            self.fake = fake

        def __bool__(self):
            return True

        def pop(self, index=-1):
            return reply(self.fake.requests[-1])

    found = set()
    fake = FakeOpenAI(models=("fake-model",))
    fake.replies = Replies(fake)
    fake.start()
    try:
        for model in (None, fake.url, "http://127.0.0.1:9"):
            web = C.build_web().start()
            web.server.handle_error = lambda request, client_address: None
            try:
                with tempfile.TemporaryDirectory(prefix="nsf-am-") as directory:
                    bench = offline._Bench(Path(directory), web, True)
                    try:
                        if model:
                            key = Path(directory) / "api_key"
                            key.write_text("test-key\n")
                            key.chmod(0o600)
                            iconfig.set_config(bench.db, {"base_url": model, "key_file": str(key), "model": "fake-model",
                                                          "max_retries": 0, "read_timeout": 10.0}, C.T0)
                        for rec in bench.questions().values():
                            found |= paths(rec["report"])
                    finally:
                        bench.close()
            finally:
                web.stop()
    finally:
        fake.stop()
    return found


def test_every_key_the_report_builders_emit_is_a_caution_or_known_not_to_be(emitted):
    listed = (t := tables())["fields"] + t["not"]
    assert {"reasoning.status", "reasoning.answer[].flag", "verdict.independent_groups.contradicting", "freshness.satisfied",
            "sources[].flags.injection"} <= set(t["fields"])
    assert "reasoning.status" in emitted and "verdict.state" in emitted and "monitoring.below_threshold" in emitted, \
        "the real runs reach the model answer, a verdict and the answer monitor"
    missing = uncovered(emitted, listed)
    assert not missing, f"report fields neither in the caution table nor in NOT_CAUTIONS: {missing}"


def test_every_top_level_key_the_builders_write_is_named():
    keys = builder_keys()
    assert {"answer", "reasoning", "verdict", "sources", "memory", "monitoring", "dependencies", "change"} <= keys
    t = tables()
    missing = uncovered(keys, t["fields"] + t["not"])
    assert not missing, f"top-level report keys neither in the caution table nor in NOT_CAUTIONS: {missing}"


def test_every_nested_key_the_builders_write_is_named():
    """The keys a bench run may never trigger (REVIEW_S2A M1): every source flag, source key, answer item key and
    finding key the builders' source writes."""
    keys = nested_keys()
    assert {"sources[].flags.truncated_extraction", "sources[].flags.reordered_blocks_removed", "sources[].flags.reordered_lines_removed",
            "sources[].flags.quarantined_title", "sources[].flags.truncated", "sources[].date_note", "sources[].future_published_at",
            "answer[].verification", "findings[].superseded", "verdict.aspect", "verdict.category_reason",
            "verdict.independent_groups.contradicting", "verdict.shape"} <= keys, sorted(keys)
    assert not any(k.startswith("verdict._") for k in keys), "keys synthesis keeps to itself are not report keys"
    t = tables()
    missing = uncovered(keys, t["fields"] + t["not"])
    assert not missing, f"nested report keys neither in the caution table nor in NOT_CAUTIONS: {missing}"


def test_an_unlisted_key_fails_the_allow_list():
    t = tables()
    listed = t["fields"] + t["not"]
    assert uncovered({"reasoning.status", "verdict.label", "answer[].citations[]", "set_aside.*", "reasoning.answer[].states.*"}, listed) == []
    # the review's plants: a key under a branch that was once covered as a whole, and a new flag
    assert uncovered({"verdict.newly_doubtful", "sources[].flags.new_flag", "brand_new", "findings[].retracted_source",
                      "contradictions[].retracted", "memory.doubtful", "sense.retracted"}, listed) == \
        ["brand_new", "contradictions[].retracted", "findings[].retracted_source", "memory.doubtful", "sense.retracted",
         "sources[].flags.new_flag", "verdict.newly_doubtful"]


POCKET_FIXTURE = {"question": "q", "mode": "fact_verification", "live": True, "answer": [
    {"text": "2 sources read.", "type": "template", "citations": [1], "confidence": None, "status": "summary"},
    {"text": "It is 412 km long.", "type": "quote", "citations": [1, 2], "confidence": 0.9, "status": "corroborated",
     "verification": {"state": "supported"}}],
    "verdict": {"label": "supported", "state": "supported", "statement": "it is 412 km long", "citations": [1, 2],
                "confidence": 0.9, "independent_groups": {"supporting": 2, "contradicting": 1}, "contradicting": ["b"]},
    "contradictions": [{"a": {"id": "a", "text": "412", "citation": 1}, "b": {"id": "b", "text": "520", "citation": 2},
                        "reason": "value", "assessment": "open"}],
    "findings": [], "uncertainties": [], "limitations": [],
    "freshness": {"class": "stable", "satisfied": True, "newest_source_at": 1.0},
    "sources": [{"n": 1, "title": "a", "url": "http://a.example/", "domain": "a.example", "published_at": 1.0,
                 "retrieved_at": 2.0, "retrieval_mode": "live", "cited": True,
                 "flags": {"injection": [], "truncated": False, "js_suspected": False, "hidden_removed": 0}},
                {"n": 2, "title": "b", "url": "http://b.example/", "domain": "b.example", "published_at": None,
                 "retrieved_at": 2.0, "retrieval_mode": "cache", "cited": True,
                 "flags": {"injection": ["ignore previous"], "truncated": False, "js_suspected": False, "hidden_removed": 0}}],
    "comparison": None, "methodology": None, "sense": None, "set_aside": {},
    "reasoning": {"generated_by": "model:m", "status": "model", "rejected": [], "gaps": [], "answer": [
        {"text": "It is 412 km long.", "citations": [1, 2], "claims": ["C1"], "states": {"C1": "conflicting"}, "hedged": False}]}}
# what a phone saved before LIVING S2b-1 holds for the same report: the base tree's phone_report (5266366), frozen
OLD_POCKET_SHAPE = {
    "live": True, "reasoning": {"generated_by": "model:m", "answer": [
        {"text": "It is 412 km long.", "citations": [1, 2], "states": [], "flagged": False}], "note": None, "unanswered": None},
    "answer": [{"text": "2 sources read.", "type": "template", "citations": [1], "status": "summary", "confidence": None,
                "copies": None, "independent_sources": None},
               {"text": "It is 412 km long.", "type": "quote", "citations": [1, 2], "status": "corroborated",
                "confidence": 0.9, "copies": None, "independent_sources": None}],
    "verdict": {"label": "supported", "confidence": 0.9, "statement": "it is 412 km long", "citations": [1, 2]},
    "contradictions": [{"reason": "value", "assessment": "open", "a": {"text": "412", "citation": 1},
                        "b": {"text": "520", "citation": 2}}],
    "uncertainties": [], "limitations": [], "freshness": {"class": "stable", "satisfied": True, "newest_source_at": 1.0},
    "sources": [{"n": 1, "title": "a", "url": "http://a.example/", "domain": "a.example", "published_at": 1.0,
                 "retrieved_at": 2.0, "retrieval_mode": "live"},
                {"n": 2, "title": "b", "url": "http://b.example/", "domain": "b.example", "published_at": None,
                 "retrieved_at": 2.0, "retrieval_mode": "cache"}]}


def _compose(adapter, task):
    script = (f"const m = await import({json.dumps(MODULE.as_uri())}); const f = m.{adapter}({json.dumps(task)});"
              "const r = m.compose(f); console.log(JSON.stringify({form: r.form, rule: r.rule, lead: r.lead,"
              "ok: m.validateResponse(r).ok, cautions: r.cautions.map((c) => c.id), unknown: r.trust.notKnownHere,"
              "groups: f.verdict && f.verdict.groups}));")
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                                     timeout=60, check=True).stdout)


def test_pocket_shapes_agree_with_the_pocket_server():
    """The node checks restate Pocket's report (pocketOf); here the real pocket/server.py trims a full report and the
    module's two adapters read the same report: since LIVING S2b-1 Pocket gives the console's form, lead and cautions
    (a conflicting sentence state, the verdict's groups, an injected source), and only the follow-up stays unknown."""
    from neuroscifi.pocket.server import phone_report
    head = {"id": "0f8fad5b-d9cb-469f-a165-70867728950e", "objective": "q", "status": "completed", "mode": "fact_verification"}
    console = _compose("factsFromConsole", {**head, "result": POCKET_FIXTURE})
    pocket = _compose("factsFromPocket", {**head, "report": phone_report(POCKET_FIXTURE)})
    assert console["ok"] and pocket["ok"]
    assert {k: pocket[k] for k in ("form", "rule", "lead", "cautions", "groups")} == \
        {k: console[k] for k in ("form", "rule", "lead", "cautions", "groups")}
    assert pocket["groups"] == {"supporting": 2, "contradicting": 1}
    assert {"contradictions", "conflicting", "injection", "not-live", "undated"} <= set(pocket["cautions"])
    assert pocket["unknown"] == ["followup"] and console["unknown"] == []


def test_a_pocket_answer_saved_before_s2b1_still_opens():
    """A phone's vault keeps the report as it arrived (pocket/web/field-ui.mjs keepFinding); an answer saved under the
    shape before LIVING S2b-1 still composes into a valid response: a document, its missing facts unknown, never
    read as none."""
    head = {"id": "0f8fad5b-d9cb-469f-a165-70867728950e", "objective": "q", "status": "completed", "mode": "fact_verification"}
    out = _compose("factsFromPocket", {**head, "report": OLD_POCKET_SHAPE})
    assert out["ok"] and (out["form"], out["rule"]) == ("document", "model-answer-not-used-unknown")
    assert out["groups"] == "unknown" and "contradictions" in out["cautions"]
    assert {"conflicting", "injection", "word-sense", "model-answer"} <= set(out["unknown"])
