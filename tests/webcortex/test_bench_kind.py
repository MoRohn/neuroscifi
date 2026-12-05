"""scripts/bench_kind.py against tests/inference/fake_openai.FakeOpenAI and a hand-made set of eight items whose every
figure is worked out here by hand (none is computed by the code under test), plus one run of the rules alone over the
real set."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "inference"))
from fake_openai import FakeOpenAI                                                   # noqa: E402

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/bench_kind.py"
spec = importlib.util.spec_from_file_location("bench_kind_script", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

NONE = {"items": 0, "stale": 0, "disputed": 0, "answers": False, "asked_before": False}
EIFFEL = "How tall is the Eiffel Tower?"
ORBIX_CHANGE = "What changed in the Orbix server since last month?"


def item(n, half, question, kind, accept=None, memory=None, settled="both", pair=None):
    return {"id": f"t{n}", "half": half, "subject": f"s{n}", "pair": pair, "question": question,
            "memory": memory or NONE, "kind": kind, "accept": accept or [kind], "settled_by": settled}


# What the wording rules choose for each question is stated in the comment: quick_lookup for a plain fact, and so on.
ITEMS = [
    item(1, "development", EIFFEL, "quick_lookup", pair="p2",                     # rules quick_lookup
         memory={"items": 1, "stale": 1, "disputed": 0, "answers": True, "asked_before": False}),
    item(2, "development", "Is it true that the Eiffel Tower grows in summer?", "fact_verification",
         settled="third", pair="p2"),                                             # rules fact_verification
    item(3, "development", "Compare Rust and Go for servers", "comparative",      # rules comparative
         memory={"items": 2, "stale": 1, "disputed": 0, "answers": True, "asked_before": False}),
    item(4, "development", "Keep me posted on Orbix server releases", "continuous"),    # fixed: continuous, no call
    item(5, "held_out", "What do studies show about sleep and memory?", "scientific",
         accept=["scientific", "deep_research"], pair="p1"),                      # rules scientific
    item(6, "held_out", "Tell me about the Orbix server", "deep_research", settled="third", pair="p1"),  # rules quick
    item(7, "held_out", ORBIX_CHANGE, "change_detection", pair="p3"),             # rules change_detection
    item(8, "held_out", ORBIX_CHANGE, "change_detection", pair="p3",
         memory=dict(NONE, asked_before=True)),
]
DATA = {"about": "hand-made", "kinds": ["quick_lookup", "fact_verification", "comparative", "deep_research",
                                        "scientific", "technical", "change_detection", "continuous"], "items": ITEMS}


def reply(kind, because):
    return {"content": json.dumps({"kind": kind, "because": because})}


@pytest.fixture
def fake():
    server = FakeOpenAI().start()
    try:
        yield server
    finally:
        server.stop()


@pytest.fixture
def run(tmp_path, monkeypatch, fake):
    data = tmp_path / "set.json"
    data.write_text(json.dumps(DATA))
    key = tmp_path / "key"
    key.write_text("test-key\n")
    key.chmod(0o600)
    monkeypatch.setattr(bench, "DATA", data)

    def go(*extra):
        out = tmp_path / "out.json"
        assert bench.main(["--label", "t", "--out", str(out), "--base-url", fake.url, "--model", "fake-model",
                           "--key-file", str(key), *extra]) == 0
        return json.loads(out.read_text())
    return go


def test_the_figures_of_a_scripted_model_against_the_rules(run, fake):
    # items 1, 2, 3, 5, 6, 7 reach the model; 4 is routed locally; 8 gets no scripted answer (the fake refuses)
    fake.kind_replies += [reply("quick_lookup", "short"), reply("deep_research", "thorough"),
                          reply("comparative", "compares"), reply("deep_research", "thorough"),
                          reply("deep_research", "thorough"), reply("change_detection", "changed")]
    out = run()
    assert out["set_sha256"] and out["model"] == "fake-model" and out["server_host"] == fake.url.split("/")[2]
    assert out["halves"] == ["development", "held_out"] and out["items"] == 8 and out["memory_reproduced"] == 8
    assert out["answer_only_in_stale_memory"] == {"count": 1, "ids": ["t1"]}
    rows = {r["id"]: r for r in out["rows"]}
    assert rows["t6"]["rules"]["mode"] == "quick_lookup" and rows["t6"]["model"]["mode"] == "deep_research"
    assert rows["t4"]["model"] == dict(rows["t4"]["model"], mode="continuous", by="rules", fallback=None)
    assert rows["t8"]["model"]["by"] == "rules" and rows["t8"]["model"]["fallback"] == "error"
    assert rows["t2"]["model"]["because"] == "thorough" and rows["t1"]["facts"]["answered"] is False

    everything, dev, held = out["summaries"]["all"], out["summaries"]["development"], out["summaries"]["held_out"]
    assert everything["rules"]["accuracy"] == 0.875 and everything["model"]["accuracy"] == 0.875
    assert dev["rules"]["accuracy"] == 1.0 and dev["model"]["accuracy"] == 0.75
    assert held["rules"]["accuracy"] == 0.75 and held["model"]["accuracy"] == 1.0
    assert everything["rules"]["accuracy_mean_over_kinds"] == pytest.approx(6 / 7, abs=1e-4)
    assert everything["rules"]["accuracy_mean_over_kinds_without_continuous"] == pytest.approx(5 / 6, abs=1e-4)
    assert dev["model"]["accuracy_mean_over_kinds"] == 0.75
    assert dev["model"]["accuracy_mean_over_kinds_without_continuous"] == pytest.approx(2 / 3, abs=1e-4)
    assert everything["rules"]["fact_verification_recall"] == 1.0 == everything["rules"]["fact_verification_precision"]
    assert everything["model"]["fact_verification_recall"] == 0.0
    assert everything["model"]["fact_verification_precision"] is None
    assert (everything["rules"]["over_spending"], everything["rules"]["under_spending"]) == (0.0, 0.125)
    assert (everything["model"]["over_spending"], everything["model"]["under_spending"]) == (0.125, 0.0)
    assert everything["mcnemar_model_over_rules"] == {"model_only_right": 1, "rules_only_right": 1,
                                                      "p_one_sided": 0.75}
    assert dev["mcnemar_model_over_rules"]["p_one_sided"] == 1.0
    assert held["mcnemar_model_over_rules"] == {"model_only_right": 1, "rules_only_right": 0, "p_one_sided": 0.5}
    assert everything["rules"]["pairs"] == 3 and everything["rules"]["pairs_both_right"] == pytest.approx(2 / 3, abs=1e-4)
    assert everything["model"]["pairs_both_right"] == pytest.approx(2 / 3, abs=1e-4)
    assert everything["rules"]["confusion"]["deep_research"] == {"quick_lookup": 1}
    assert everything["model"]["confusion"]["fact_verification"] == {"deep_research": 1}
    assert everything["model"]["fallbacks"] == {"error": 1} and everything["model"]["decided_by_model"] == 0.75
    assert everything["model"]["model_path_ms"]["asked"] == 7 and everything["model"]["model_path_ms"]["max"] > 0
    both = everything["settled_by_both"]                  # without items 2 and 6
    assert both["rules"]["items"] == 6 and both["rules"]["accuracy"] == 1.0 == both["model"]["accuracy"]
    assert both["mcnemar_model_over_rules"]["p_one_sided"] == 1.0


def test_the_model_is_told_the_counts_of_the_items_memory_and_asked_before(run, fake):
    fake.kind_replies += [reply("quick_lookup", "short")] * 6
    run()
    told = [json.loads(r["messages"][1]["content"].split("Facts: ", 1)[1].split("\n", 1)[0]) for r in fake.kind_requests]
    assert len(told) == 7 and told[0] == {"remembered": 1, "stale": 1, "disputed": 0, "answered": False,
                                          "two_sides": False, "asked_before": False}
    assert told[2] == {"remembered": 2, "stale": 1, "disputed": 0, "answered": True, "two_sides": True,
                       "asked_before": False}
    assert told[5]["asked_before"] is False and told[6]["asked_before"] is True      # the pair's two items


def test_a_model_that_answers_nothing_gives_the_rules_choice_and_a_fallback_each(run):
    out = run("--half", "held_out")
    s = out["summaries"]["all"]
    assert out["halves"] == ["held_out"] and set(out["summaries"]) == {"held_out", "all"}
    assert s["model"]["fallbacks"] == {"error": 4} and s["model"]["decided_by_model"] == 0.0
    assert s["model"]["accuracy"] == s["rules"]["accuracy"] == 0.75
    assert s["mcnemar_model_over_rules"] == {"model_only_right": 0, "rules_only_right": 0, "p_one_sided": 1.0}


def test_an_answer_cut_short_counts_as_asked_in_the_latency_figures(run, fake):
    """The model was asked and answered too long: its time is a model-path time like a timeout's."""
    fake.kind_replies.append({"content": '{"kind": "scientific", "because": "studies"}' + " " * 400})
    s = run("--half", "held_out")["summaries"]["all"]["model"]
    assert s["fallbacks"] == {"cut_short": 1, "error": 3} and s["model_path_ms"]["asked"] == 4


def test_the_server_host_never_holds_a_user_or_password():
    assert bench.server_host("http://user:secret@127.0.0.1:8811/v1") == "127.0.0.1:8811"
    assert bench.server_host("https://alice@Model.Example/v1") == "model.example"
    assert bench.server_host("http://u:p@[::1]:8811/v1") == "[::1]:8811"


def test_the_result_names_the_server_by_server_host(run, fake, monkeypatch):
    """The result's server_host is server_host()'s (a URL with a user and password does not even reach the run: the
    model configuration refuses it)."""
    seen = []
    monkeypatch.setattr(bench, "server_host", lambda url: seen.append(url) or "host-and-port-only")
    assert run("--half", "held_out")["server_host"] == "host-and-port-only" and seen == [fake.url]


def test_a_tiny_p_is_written_unrounded_and_shown_as_below_one_in_a_million(capsys):
    """30 questions the model gets right and the rules wrong: p = 2^-30, which rounded to six places would be 0."""
    rows = [{"id": f"r{n}", "kind": "deep_research", "accept": ["deep_research"], "pair": None, "settled_by": "both",
             "rules": {"mode": "quick_lookup"}, "model": {"mode": "deep_research", "by": "model", "fallback": None,
                                                          "ms": 1.0}} for n in range(30)]
    summary = bench.summarise(rows, True)
    p = summary["mcnemar_model_over_rules"]["p_one_sided"]
    assert p == 2 ** -30 and isinstance(p, float) and json.loads(json.dumps(p)) == p
    bench.show({"label": "t", "items": 30, "halves": ["held_out"], "set_sha256": "s" * 64, "prompt_sha256": "p" * 64,
                "answer_only_in_stale_memory": {"count": 0, "ids": []}, "summaries": {"all": summary}})
    out = capsys.readouterr().out
    assert "one-sided p < 1e-06" in out and "p 0.0" not in out
    assert bench.show_p(0.75) == "0.75"


def test_limit_takes_the_first_items(run):
    assert run("--limit", "3")["items"] == 3


def test_a_memory_that_cannot_be_reproduced_stops_the_run_with_the_items_id(tmp_path, monkeypatch):
    bad = dict(ITEMS[0], id="tbad", memory={"items": 1, "stale": 0, "disputed": 0, "answers": True,
                                            "asked_before": False}, question="what is the")
    data = tmp_path / "set.json"
    data.write_text(json.dumps(dict(DATA, items=[bad])))
    monkeypatch.setattr(bench, "DATA", data)
    with pytest.raises(SystemExit, match="tbad"):
        bench.main(["--label", "t", "--out", str(tmp_path / "o.json")])


def test_the_rules_alone_over_the_real_set_complete_with_every_memory_reproduced(tmp_path):
    real = Path(__file__).resolve().parents[2] / "src/neuroscifi/webcortex/bench/kind_questions.json"
    assert bench.DATA == real
    out = tmp_path / "rules.json"
    assert bench.main(["--half", "both", "--label", "rules", "--out", str(out)]) == 0
    result = json.loads(out.read_text())
    assert result["items"] == result["memory_reproduced"] == 320 and result["model"] is None
    assert result["answer_only_in_stale_memory"] == {"count": 6, "ids": [
        "q035", "q138", "q156", "q172", "q300", "q305"]}
    assert "model" not in result["summaries"]["all"] and "model" not in result["rows"][0]
