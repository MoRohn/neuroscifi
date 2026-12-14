"""The research adapter of foresight (webcortex/foresee.py, PREDICTIVE spec 1.3 item 8, AM7): the cue words the pages
read so far give, on the three announcement cases and on lookalikes, and that the mode off and observe leave every
research report as it was."""
import pytest

from neuroscifi.acceptance.foresight import research_baseline as R
from neuroscifi.foresight import config as fconfig
from neuroscifi.webcortex import claims, foresee
from neuroscifi.webcortex.bench import corpus as C
from neuroscifi.webcortex.bench import corpus_announcements as A
from neuroscifi.webcortex.types import Document


def doc(url, host, text, title="", published=None):
    return Document(url=url, final_url=url, canonical_url=url, domain=host, title=title or host, text=text,
                    retrieved_at=C.T0, retrieval_mode="live", published_at=published)


def page_doc(page):
    return doc(page["url"], page["host"], " ".join(page["paras"]), page["title"], C.epoch(page["date"]))


def situate(question, docs):
    pages = [(d, claims.extract_claims(d, question)) for d in docs]
    everything = [c for _, found in pages for c in found]
    scored = [claims.score(c, now=C.T0, freshness_class="stable") for c in claims.cluster(everything)]
    return foresee.situation(pages, scored)


def case_docs(case):
    return [page_doc(A.BY_ID[i]) for i in case["pages"]]


# ---- the cue on the three cases -------------------------------------------------------------------------------------

def test_announcement_only_traces_to_one_announcement_with_nothing_independent():
    case = A.CASES[0]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("common_origin", "redundant_confirmation")
    assert sorted(s.classes.values()) == ["derived", "derived", "derived", "own"]
    assert (s.accounts, s.independent, set(s.parties)) == (3, 0, {"kalder"})


def test_announcement_plus_independent_has_one_origin_and_one_observation():
    case = A.CASES[1]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("common_origin", "independent_observation")
    assert s.classes[A.BY_ID["R09"]["url"]] == "observed" and s.classes[A.BY_ID["R05"]["url"]] == "own"
    assert (s.accounts, s.independent) == (3, 1)
    # before the lab record is read, the same pages are a redundant confirmation
    early = situate(case["question"], case_docs(case)[:4])
    assert "redundant_confirmation" in early.cues and early.independent == 0


def test_the_control_rests_on_three_observations_and_no_common_origin():
    case = A.CASES[2]
    s = situate(case["question"], case_docs(case))
    assert s.cues.words == ("independent_observation",)
    assert set(s.classes.values()) == {"observed"} and (s.accounts, s.independent) == (0, 3)


def test_two_pages_are_needed_for_a_common_origin():
    case = A.CASES[0]
    s = situate(case["question"], [page_doc(A.BY_ID["R02"])])
    assert "common_origin" not in s.cues and s.accounts == 1


# ---- lookalikes -----------------------------------------------------------------------------------------------------

Q = "Is it true that the Tessar-5 sensor runs for 40 months on one battery?"
CLAIM = "The Tessar-5 sensor runs for 40 months on one battery"
TERMS = foresee.terms(CLAIM)


def test_a_report_that_quotes_the_release_and_adds_its_own_measurement_is_independent():
    text = (f'In its release the company wrote that "{CLAIM.lower()}". Our lab measured three Tessar-5 sensors on a '
            "test rig: the sensor runs for 40 months on one battery at one reading a minute.")
    assert foresee.classify(text, "sensorlab.example", TERMS, {"kalder"}) == "observed"


def test_a_measurement_the_company_reports_is_not_an_observation():
    text = f"Kalder Systems said its own lab tested the sensor. {CLAIM}, the company added."
    assert foresee.classify(text, "gadgetpost.example", TERMS, {"kalder"}) == "derived"


def test_a_negated_measurement_is_not_an_observation():
    text = f"{CLAIM}. The figure was not measured by anyone outside, and the battery was never tested in the cold."
    assert foresee.classify(text, "blog.example", TERMS, set()) == "unattributed"


def test_an_observation_of_something_else_does_not_make_a_report_independent():
    text = f"{CLAIM}, according to Kalder Systems. We tested the coffee in the press room: it was cold."
    assert foresee.classify(text, "gadgetpost.example", TERMS, {"kalder"}) == "derived"


def test_the_announcers_own_host_is_its_own_page_and_a_shared_quote_is_derived():
    assert foresee.classify(f"{CLAIM}.", "www.kaldersystems.example", TERMS, {"kalder"}) == "own"
    quoted = f'Readers asked about it. "{CLAIM}," the page reads.'
    other = foresee._normal(f"Some text. {CLAIM}. More text.")
    assert foresee.classify(quoted, "aggregator.example", TERMS, set(), [other]) == "derived"
    assert foresee.classify(quoted, "aggregator.example", TERMS, set(), []) == "unattributed"


def test_parties_are_named_speakers_and_sources_not_sentence_openings():
    assert foresee.parties("The Tessar-5 sensor runs long, Kalder Systems said.") == {"kalder"}
    assert foresee.parties("It ships soon, according to the announcement Orvane Labs made.") == {"orvane"}
    assert foresee.parties("The company said it would ship. We said nothing.") == set()


def test_two_announcers_or_an_unattributed_report_are_not_one_origin():
    a = doc("https://a.example/1", "a.example", f"{CLAIM}, Kalder Systems said.")
    b = doc("https://b.example/2", "b.example", f"{CLAIM}, Brightwave Labs said in a statement.")
    s = situate(Q, [a, b])
    assert "common_origin" not in s.cues and len(s.parties) == 2
    c = doc("https://c.example/3", "c.example", f"{CLAIM}, Kalder Systems said.")
    d = doc("https://d.example/4", "d.example", f"{CLAIM}. It is a small grey box.")
    s = situate(Q, [c, d])
    assert "common_origin" not in s.cues and sorted(s.classes.values()) == ["derived", "unattributed"]


def test_the_cue_adds_contradiction_and_stale_from_the_statement():
    a = doc("https://a.example/1", "a.example", f"{CLAIM}, Kalder Systems said.", published=C.T0 - 400 * 86400)
    b = doc("https://b.example/2", "b.example", "The Tessar-5 sensor runs for 20 months on one battery, Kalder Systems "
                                                "said.", published=C.T0 - 400 * 86400)
    pages = [(d, claims.extract_claims(d, Q)) for d in (a, b)]
    scored = [claims.score(c, now=C.T0, freshness_class="stable") for c in claims.cluster(
        [c for _, f in pages for c in f])]
    s = foresee.situation(pages, scored, stale=lambda newest: C.T0 - newest > 365 * 86400)
    assert "contradiction" in s.cues and "stale" in s.cues


# ---- the mode off and observe change no research report ---------------------------------------------------------------

def test_off_and_observe_give_the_same_reports_as_the_baseline():
    off = R.measure()
    assert R.measure("off") == off
    assert R.measure("observe") == off


def test_the_adapter_opens_only_when_the_mode_is_on(tmp_path):
    from neuroscifi.instance import store

    class Run:
        documents, checkpoint, project = [], {}, None

        def __init__(self, db):
            self.db = db

        def clock(self):
            return C.T0

        def scored(self, everything):
            return []

        def page_claims(self, doc):
            return []

        def ttl_overrides(self):
            return None
    db = store.create(tmp_path / "a.sqlite", C.T0)
    try:
        assert foresee.open(Run(db)) is None
        fconfig.set_mode(db, "observe")
        assert foresee.open(Run(db)).mode == "observe"
    finally:
        db.close()


@pytest.mark.parametrize("row, mode, parts", [
    ('{"mode": "active"}', "active", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": ["instinct"]}', "active", {"instinct"}),
    ('{"mode": "shadow", "parts": []}', "shadow", set()),
    ('{"mode": "active", "parts": ["instinct", "instinct"]}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": ["hunch"]}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "parts": "instinct"}', "off", set(fconfig.PARTS)),
    ('{"mode": "active", "more": 1}', "off", set(fconfig.PARTS)),
])
def test_the_mode_row_may_carry_the_parts_an_ablation_enables(row, mode, parts):
    assert fconfig.parse_mode(row) == mode and set(fconfig.parse_parts(row)) == parts


def test_set_mode_writes_the_parts(tmp_path):
    from neuroscifi.instance import store
    from neuroscifi.instance.errors import ValidationError
    db = store.create(tmp_path / "p.sqlite", C.T0)
    try:
        assert set(fconfig.parts(db)) == set(fconfig.PARTS)
        fconfig.set_mode(db, "active", ["intuition"])
        assert (fconfig.mode(db), set(fconfig.parts(db))) == ("active", {"intuition"})
        fconfig.set_mode(db, "active")
        assert set(fconfig.parts(db)) == set(fconfig.PARTS)
        with pytest.raises(ValidationError):
            fconfig.set_mode(db, "active", ["hunch"])
    finally:
        db.close()


# ---- the decision record (item 2) -------------------------------------------------------------------------------------

class Bench:
    """The three cases (or others) through the real orchestrator, offline, in one scratch individual whose foresight
    mode is set; the database stays open for inspection."""

    def __init__(self, tmp_path, mode=None, parts=None, *, articles=None, results=None):
        from pathlib import Path
        from neuroscifi.instance import store
        from neuroscifi.webcortex import services as svc_mod, state
        from neuroscifi.webcortex.providers.corpus import CorpusProvider
        Path(tmp_path).mkdir(parents=True, exist_ok=True)
        self.path = Path(tmp_path) / "research.sqlite"
        self.web = A.build_web().start()
        self.web.server.handle_error = lambda request, client_address: None
        self.db = store.create(self.path, C.T0, note="research foresight test")
        state.set_config(self.db, {"enabled": True, "min_domain_interval": 0.0}, C.T0)
        if mode is not None:
            fconfig.set_mode(self.db, mode, parts)
        self.clock = R._Clock(C.T0)
        self.services = svc_mod.build(self.db, self.path, fixture=self.web,
                                      providers=[CorpusProvider(results or A.search_results())], clock=self.clock,
                                      sleep=lambda seconds: None)
        self.n = 0

    def run(self, case):
        from neuroscifi.webcortex import orchestrator
        self.n += 1
        self.clock.t = C.T0 + 60.0 * self.n
        with R._Watch() as watch:
            task = orchestrator.submit(self.db, case["question"], self.clock.t, origin="bench")
            done = orchestrator.run(self.db, task["id"], self.services)
        return done, [R._origin_of(u) for u in watch.read]

    def close(self):
        self.db.close()
        self.web.stop()


def of_task(db, decisions, task_id):
    """The decisions of one task in reading order (one clock time per task: by step)."""
    from neuroscifi.foresight import store as fstore
    return sorted((d for d in decisions if ("task", task_id) in fstore.refs(db, d["id"])), key=lambda d: d["step"])


@pytest.fixture
def observed(tmp_path):
    bench = Bench(tmp_path, "observe")
    try:
        yield bench, {case["id"]: bench.run(case) for case in A.CASES}
    finally:
        bench.close()


def test_one_decision_per_reading_point_resolved_after_its_page(observed):
    from neuroscifi.foresight import store as fstore
    bench, runs = observed
    every = fstore.decisions(bench.db)
    for case in A.CASES:
        done, read = runs[case["id"]]
        mine = of_task(bench.db, every, done["id"])
        assert len(mine) == len(read) and [d["step"] for d in mine] == list(range(len(read)))
        assert all(d["domain"] == "research" and d["point"] == "reading_order" and d["mode"] == "observe"
                   and d["scope"] == "no_project" and d["resolved_at"] is not None and d["chosen"] == d["context"]["existing"]
                   for d in mine)
        assert all(d["outcome_source"] == "independent_check" for d in mine)
        # what was known: the source ids of the pages read, then the digests of the candidates not read
        assert [o.startswith("source:") for o in mine[-1]["observations"]].count(True) == len(read) - 1


def test_the_lab_record_is_a_separating_observation_that_settles_the_redundant_confirmation(observed):
    from neuroscifi.foresight import store as fstore
    bench, runs = observed
    done, read = runs["announcement-plus-independent"]
    mine = of_task(bench.db, fstore.decisions(bench.db), done["id"])
    last = mine[read.index("R09")]
    assert last["chosen"] == "seek_separating_observation" and "redundant_confirmation" in last["cues"]
    assert (last["resolution"], last["observed"], last["consequence"]["unresolved"]) == ("supported", [], False)
    second = mine[1]                 # after the announcement only: no cue yet, the lab record is already a choice
    assert set(second["allowed"]) == {"repeat_acknowledgement", "seek_separating_observation"}
    assert second["chosen"] == "repeat_acknowledgement" and second["resolution"] == "supported"
    assert second["observed"] == ["goal_unresolved"]


def test_the_control_offers_only_separating_observations(observed):
    from neuroscifi.foresight import store as fstore
    bench, runs = observed
    done, _ = runs["independent-three"]
    mine = of_task(bench.db, fstore.decisions(bench.db), done["id"])
    assert {d["chosen"] for d in mine} == {"seek_separating_observation"}
    assert [d["resolution"] for d in mine] == ["supported"] * 3 and "redundant_confirmation" not in mine[-1]["cues"]


def test_each_decision_is_committed_before_its_page_is_recorded(tmp_path, monkeypatch):
    from neuroscifi.foresight import store as fstore
    bench = Bench(tmp_path, "observe")
    seen = []
    original = foresee.Adapter.after_read

    def after_read(self, doc):
        held = fstore.decisions(bench.db)
        seen.append((len(held), sum(d["resolved_at"] is None for d in held)))
        return original(self, doc)
    monkeypatch.setattr(foresee.Adapter, "after_read", after_read)
    try:
        bench.run(A.CASES[1])
    finally:
        bench.close()
    assert seen == [(n, 1) for n in range(1, 6)]      # the page's decision exists and waits for it


def test_a_forgotten_task_takes_its_decisions(observed):
    from neuroscifi.foresight import store as fstore
    from neuroscifi.instance import store
    bench, runs = observed
    done, _ = runs["announcement-only"]
    before = len(fstore.decisions(bench.db))
    with store.write(bench.db):
        bench.db.execute("DELETE FROM web_tasks WHERE id=?", (done["id"],))
    assert len(fstore.decisions(bench.db)) == before - 4


# ---- shadow and active (item 3) ---------------------------------------------------------------------------------------

def run_all(tmp_path, mode=None, parts=None, *, prepare=None, read_ahead=None):
    bench = Bench(tmp_path, mode, parts)
    try:
        if read_ahead is not None:
            from neuroscifi.webcortex import state
            state.set_config(bench.db, {"read_ahead": read_ahead}, C.T0)
        if prepare is not None:
            prepare(bench.db)
        out = {}
        for case in A.CASES:
            done, read = bench.run(case)
            out[case["id"]] = {"read": read, "label": done["result"]["verdict"]["label"],
                               "sources": [s["url"] for s in done["result"]["sources"]],
                               "pages": done["usage"]["pages"],
                               "entry": (done["result"].get("monitoring") or {}).get("foresight"), "id": done["id"],
                               "prefetch_unused": done["usage"].get("prefetch_unused_requests", 0)}
        from neuroscifi.foresight import store as fstore
        out["decisions"] = fstore.decisions(bench.db)
        out["refs"] = {d["id"]: fstore.refs(bench.db, d["id"]) for d in out["decisions"]}
        return out
    finally:
        bench.close()


def learned_support(n=10, p_unresolved=0.1, seed=0, baseline=True):
    """A prepare step: action-side records (tests/foresight/synthetic.py) where choosing the separating observation
    after a bare acknowledgement settled the question, beside three times as many observations after a stale page that mostly did
    not (what is known without the cue: the pooled rate the cue's rate must beat), consolidated and adopted (the
    harness decides)."""
    import synthetic
    from neuroscifi.foresight import learn, relations, store as fstore

    def prepare(db):
        situation = synthetic.Situation(relations.cues("acknowledged_only"), "other_view", p_unresolved=p_unresolved)
        synthetic.write(db, synthetic.stream(seed, n, [situation], scope=synthetic.scope("action"),
                                             start=C.T0 - 30 * 86400))
        if baseline:
            others = synthetic.Situation(relations.cues("stale"), "other_view", p_unresolved=0.85)
            synthetic.write(db, synthetic.stream(seed, 3 * n, [others], scope=synthetic.scope("action"),
                                                 start=C.T0 - 29 * 86400))
        made = learn.consolidate(db, C.T0, budget=1000)
        fstore.to_shadow(db, made["version"], C.T0, by="harness")
        fstore.adopt(db, made["version"], C.T0, by="harness")
    return prepare


@pytest.fixture(scope="module")
def baseline_runs(tmp_path_factory):
    return run_all(tmp_path_factory.mktemp("off"))


def strip(runs):
    return {k: {x: v[x] for x in ("read", "label", "sources", "pages")} for k, v in runs.items() if k in
            {c["id"] for c in A.CASES}}


def test_shadow_changes_no_order_and_records_the_would_be_move(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "shadow", ["instinct"])
    assert strip(runs) == strip(baseline_runs)
    plus = runs["announcement-plus-independent"]["entry"]
    assert plus["reordered"] == [] and plus["would_reorder"][0] == {
        "after_pages": 2, "by": "instinct", "moved": A.BY_ID["R09"]["url"]}
    assert runs["independent-three"]["entry"]["would_reorder"] == []
    assert runs["announcement-only"]["entry"]["would_reorder"] == []      # nothing from another origin to move
    assert all(d["chosen"] == d["context"]["existing"] for d in runs["decisions"])
    assert baseline_runs["announcement-plus-independent"]["entry"] is None


def test_active_with_the_fixed_rule_reads_the_lab_record_third_and_leaves_the_rest(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "active", ["instinct"])
    assert runs["announcement-plus-independent"]["read"] == ["R05", "R06", "R09", "R08", "R07"]
    for case in A.CASES:
        assert runs[case["id"]]["label"] == baseline_runs[case["id"]]["label"] == "supported"
        assert sorted(runs[case["id"]]["sources"]) == sorted(baseline_runs[case["id"]]["sources"])
    assert runs["announcement-only"]["read"] == baseline_runs["announcement-only"]["read"]
    assert runs["independent-three"]["read"] == baseline_runs["independent-three"]["read"]
    assert runs["independent-three"]["entry"]["reordered"] == []                   # no unnecessary interruption
    moved = [d for d in runs["decisions"] if d["chosen"] != d["context"]["existing"]]
    assert len(moved) == 1 and moved[0]["chosen"] == "seek_separating_observation"
    assert moved[0]["contribution"] is None and moved[0]["resolution"] == "supported"   # the fixed rule, nothing learned


def test_active_without_learned_support_keeps_the_static_order(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "active", ["intuition"])
    assert strip(runs) == strip(baseline_runs)
    assert runs["announcement-plus-independent"]["entry"]["estimate"] is None


def test_active_with_too_little_learned_support_abstains_and_keeps_the_order(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "active", ["intuition"], prepare=learned_support(n=3))
    assert strip(runs) == strip(baseline_runs)
    found = runs["announcement-plus-independent"]["entry"]["estimate"]
    assert found["abstain"] == ["thin_support", "wide_interval"] and not found["supported"]


def test_active_with_supported_learned_estimate_moves_the_lab_record_and_names_what_changed_it(tmp_path):
    from neuroscifi.foresight import relations
    runs = run_all(tmp_path, "active", ["intuition"], prepare=learned_support())
    assert runs["announcement-plus-independent"]["read"] == ["R05", "R06", "R09", "R08", "R07"]
    assert runs["independent-three"]["entry"]["reordered"] == []
    entry = runs["announcement-plus-independent"]["entry"]
    assert entry["reordered"][0]["by"] == "learned" and entry["estimate"]["supported"]
    moved = [d for d in runs["decisions"] if d["chosen"] != d["context"]["existing"] and d["domain"] == "research"]
    assert len(moved) == 1 and moved[0]["route"] == "intuition" and moved[0]["why"] == ["intuition_supported"]
    c = moved[0]["contribution"]
    assert c["mode"] == "product" and c["unlearned"] == "repeat_acknowledgement" and c["version"] == moved[0][
        "policy_version"] and c["assoc"] == moved[0]["evidence"]
    assert moved[0]["scores"]["seek_separating_observation"] > 0.5
    assert relations.SHARED_SCOPE not in {d["scope"] for d in runs["decisions"]}


def test_a_cue_no_better_than_the_pooled_rate_keeps_the_order(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "active", ["intuition"], prepare=learned_support(baseline=False))
    assert strip(runs) == strip(baseline_runs)
    found = runs["announcement-plus-independent"]["entry"]["estimate"]
    assert found["abstain"] == [] and found["forecast"] > 0.5 and not found["supported"]


def test_a_supported_estimate_against_seeking_keeps_the_order(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "active", ["intuition"], prepare=learned_support(n=12, p_unresolved=0.9))
    assert strip(runs) == strip(baseline_runs)
    found = runs["announcement-plus-independent"]["entry"]["estimate"]
    assert found["abstain"] == [] and found["forecast"] < 0.5 and not found["supported"]


def test_read_ahead_and_one_page_at_a_time_read_the_same_after_a_reorder(tmp_path):
    one = run_all(tmp_path / "one", "active", ["instinct"], read_ahead=1)
    four = run_all(tmp_path / "four", "active", ["instinct"], read_ahead=4)
    assert strip(one) == strip(four)
    assert one["announcement-plus-independent"]["read"][2] == "R09"


def test_a_resumed_task_reads_in_the_order_its_reorder_saved(tmp_path, monkeypatch):
    from neuroscifi.webcortex import orchestrator, services as svc_mod, state
    from neuroscifi.webcortex.providers.corpus import CorpusProvider

    class Crash(BaseException):
        """The worker process dying (nothing in the run catches a BaseException)."""

    bench = Bench(tmp_path, "active", ["instinct"])
    original = orchestrator._Run.record
    lab = A.BY_ID["R09"]["url"]

    def record(run, doc, **kwargs):
        if doc.url == lab:
            raise Crash()
        return original(run, doc, **kwargs)
    try:
        case = A.CASES[1]
        monkeypatch.setattr(orchestrator._Run, "record", record)
        task = orchestrator.submit(bench.db, case["question"], C.T0 + 60, origin="bench")
        with pytest.raises(Crash):
            orchestrator.run(bench.db, task["id"], bench.services)
        mid = state.task(bench.db, task["id"])
        assert mid["status"] == "reading" and len(mid["checkpoint"]["documents"]) == 2
        order = mid["checkpoint"]["foresight"]["order"]
        assert order.index(lab) == 2 < order.index(A.BY_ID["R08"]["url"])  # the saved order: the lab record next
        monkeypatch.setattr(orchestrator._Run, "record", original)
        # the fixed rule switched off before the resume: only the saved order can put the lab record first
        fconfig.set_mode(bench.db, "active", [])
        later = svc_mod.build(bench.db, bench.path, fixture=bench.web,
                              providers=[CorpusProvider(A.search_results())], clock=lambda: C.T0 + 120,
                              sleep=lambda seconds: None)
        with R._Watch() as watch:
            done = orchestrator.resume(bench.db, task["id"], later)
        assert done["status"] == "completed", done["error"]
        resumed = [R._origin_of(u) for u in watch.read]
        assert resumed[:2] == ["R05", "R06"] and resumed[2:] == ["R09", "R08", "R07"]
        assert done["result"]["monitoring"]["foresight"]["reordered"][0]["moved"] == lab
    finally:
        bench.close()


def test_the_announcers_own_page_with_an_observing_sentence_is_not_independent():
    text = f"Our lab tested three Tessar-5 sensors on a test rig: {CLAIM.lower()}."
    assert foresee.observing(text, TERMS)
    assert foresee.classify(text, "www.kaldersystems.example", TERMS, {"kalder"}) == "own"
    assert foresee.classify(text, "sensorlab.example", TERMS, {"kalder"}) == "observed"


def test_a_candidate_on_the_announcers_host_is_not_promoted():
    snippet = "Our lab tested three Tessar-5 sensors and measured 40 months."
    assert foresee.candidate_origin("Test results", snippet, "www.kaldersystems.example", {"kalder"}, set()) == "same"
    assert foresee.candidate_origin("Test results", snippet, "sensorlab.example", {"kalder"}, set()) == "other"
    assert foresee.candidate_origin("Test results", snippet, "www.sensorlab.example", set(), {"sensorlab.example"}) == "same"


# ---- the sentence (item 4) ------------------------------------------------------------------------------------------

MISSING = "All three accounts trace back to one announcement. Independent confirmation is still missing."
CONFIRMED = "Three accounts trace back to one announcement. One account reports its own check."


@pytest.mark.parametrize("cues, accounts, independent, text", [
    (["common_origin", "redundant_confirmation"], 3, 0, MISSING),
    (["common_origin", "independent_observation"], 3, 1, CONFIRMED),
    (["common_origin", "independent_observation"], 2, 2,
     "Two accounts trace back to one announcement. Two accounts report their own checks."),
    (["common_origin", "redundant_confirmation"], 1, 0,
     "The one account traces back to one announcement. Independent confirmation is still missing."),
    (["common_origin", "redundant_confirmation"], 12, 0,
     "All 12 accounts trace back to one announcement. Independent confirmation is still missing."),
    (["independent_observation"], 0, 3, None),
    (["common_origin", "redundant_confirmation"], 0, 0, None),
    (["redundant_confirmation"], "3", 0, None),
])
def test_the_sentence_says_what_the_record_holds(cues, accounts, independent, text):
    entry = {"cues": cues, "accounts": accounts, "independent": independent}
    assert foresee.sentence(entry) == text
    assert foresee.brief(entry) == (None if text is None or independent else
                                    "Careful: these accounts all trace back to one announcement.")


def test_active_shows_the_sentence_where_cautions_are_shown_and_leaves_every_label(baseline_runs):
    rows = {r["case"]: r for r in R.measure("active", ["instinct"])}
    assert rows["announcement-only"]["caution"] == {"detail_off": MISSING, "detail_on": MISSING}
    assert rows["announcement-plus-independent"]["caution"] == {"detail_off": CONFIRMED, "detail_on": CONFIRMED}
    assert rows["independent-three"]["caution"] == {"detail_off": None, "detail_on": None}
    # the verdict label is the existing rules' word in every case: "supported" beside "still missing"
    assert {r["verdict"]["label"] for r in rows.values()} == {"supported"}
    assert rows["announcement-plus-independent"]["pages_read_before_independent"] == 2


def test_shadow_keeps_the_sentence_in_the_monitoring_record_only(tmp_path):
    from neuroscifi.webcortex import caution
    bench = Bench(tmp_path, "shadow", ["instinct"])
    try:
        done, _ = bench.run(A.CASES[0])
        assert done["result"]["monitoring"]["foresight"]["text"] == MISSING
        assert caution.for_report(bench.db, done["id"], done["result"], own_check=False)["verdict"] is None
        fconfig.set_mode(bench.db, "active", ["instinct"])       # a later mode does not rewrite an old report's view
        assert caution.for_report(bench.db, done["id"], done["result"], own_check=False)["verdict"] is None
    finally:
        bench.close()


def test_the_sentence_joins_an_existing_caution():
    from neuroscifi.webcortex import caution
    report = {"monitoring": {"foresight": {"mode": "active", "cues": ["common_origin", "redundant_confirmation"],
                                           "accounts": 3, "independent": 0}}}
    held = {"text": "Only one source says this.", "brief": "Careful: only one source says this.", "pages": 1}
    joined = caution._with_foresight(held, report)
    assert joined["text"] == f"Only one source says this. {MISSING}" and joined["brief"] == held["brief"]
    assert joined["pages"] == 1 and caution._with_foresight(None, report)["text"] == MISSING
    assert caution._with_foresight(held, {"monitoring": {}}) is held


def test_shadow_with_a_supported_estimate_records_the_learned_move_and_changes_nothing(tmp_path, baseline_runs):
    runs = run_all(tmp_path, "shadow", ["intuition"], prepare=learned_support())
    assert strip(runs) == strip(baseline_runs)
    wanted = runs["announcement-plus-independent"]["entry"]["would_reorder"]
    assert wanted and {w["by"] for w in wanted} == {"learned"}
    marked = [d for d in runs["decisions"] if d["domain"] == "research" and d["contribution"]]
    assert marked and all(d["contribution"]["mode"] == "shadow" and d["chosen"] == d["context"]["existing"]
                          for d in marked)
