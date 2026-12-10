"""The learned arms of RECURSIVE-1 (acceptance/learning/learned.py and arms.py's `sleep`, RECURSIVE R3-B): the
experience and test phases are two processes and the test phase learns nothing; every arm of a life lives the same
epochs in the same order; the harness owner adopts only `eligible` candidates; generic_practice's and simple_replay's
searches carry no signature while the learned arm's are shaped by its gap. Children are small (two epochs of 15 days);
the nights that search are run in this process on a planted container gap (the product's own writers) with the test
relayed to learned.fresh_test, as the child relays it to its parent."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

import pytest

from neuroscifi.acceptance.learning import arms, driver, learned, planted, worlds
from neuroscifi.learning import config

SRC = Path(__file__).resolve().parents[2] / "src"
AT = 1_800_000_000.0
SEARCH_SEED = 2         # a seed whose search finds a candidate to test on every arm (seeds 0 and 1 find none here)


@pytest.fixture(scope="module")
def life():
    return worlds.lives("development", 1)[0]


@pytest.fixture(scope="module")
def lived(life, tmp_path_factory):
    """generic_practice and no_consolidation beside unchanged on one life, each kept on its own folder."""
    root = tmp_path_factory.mktemp("lived")
    out = {name: learned.individual(life, name, E=2, T=15, K_a=1, K_b=0, folder=root / name)
           for name in ("generic_practice", "no_consolidation")}
    out["unchanged"] = driver.individual(life, "unchanged", E=2, T=15, K_a=1, K_b=0, folder=root / "unchanged")
    return root, out


def test_learning_learned_two_processes_and_the_test_phase_learns_nothing(lived, life):
    root, out = lived
    plans = driver.experience_plan(life, 2)
    worlds_ = driver.draw(life, plans, 15)
    end = max(float(w.surface["start"]) + w.horizon * driver.DAY for w in worlds_) + driver.DAY
    for name in ("generic_practice", "no_consolidation"):
        ind = out[name]
        assert "died" not in ind and not ind["experience"]["capped"] and not ind["test"]["capped"]
        assert ind["experience"]["pid"] != ind["test"]["pid"]                      # two processes
        assert len(learned.nights(ind)) == 2                                       # one night per epoch
        assert ind["learning"]["mode"] == arms.ARMS[name]["learning"]
        db = sqlite3.connect(root / name / "individual.db")
        try:
            assert config.load(db).config.mode == "off"                    # the test phase opened it with learning off
            for table, column in (("learning_gaps", "updated_at"), ("learning_hypotheses", "updated_at"),
                                  ("learning_experiments", "updated_at"), ("learning_candidates", "updated_at"),
                                  ("learning_policies", "updated_at"), ("improvement_ledger", "created_at")):
                assert db.execute(f"SELECT count(*) FROM {table} WHERE {column} > ?", (end,)).fetchone()[0] == 0, \
                    f"the test phase wrote {table}"
            # learned-v1 still traces a decision its active candidate changed (rule.py), and only that
            assert db.execute("SELECT count(*) FROM learning_traces t WHERE t.issued_at > ? AND NOT EXISTS "
                              "(SELECT 1 FROM learning_uses u WHERE u.trace_id = t.id)", (end,)).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM learning_traces WHERE issued_at <= ?", (end,)).fetchone()[0] > 0
        finally:
            db.close()
    nc = learned.nights(out["no_consolidation"])
    assert all(n["learn"]["done"] == 0 and not n["designs"] and n["adopted"] == 0 for n in nc)   # no learning step


def test_learning_learned_every_arm_of_a_life_lives_the_same_epochs(lived):
    _, out = lived
    for phase in ("experience", "test"):
        seen = {name: [(e["ordinal"], e["part"], e["digest"]) for e in ind[phase]["epochs"]]
                for name, ind in out.items()}
        assert len({json.dumps(v) for v in seen.values()}) == 1, seen
    assert driver.figure(out["generic_practice"]["test"]["epochs"], "V1") is not None
    table = learned.arm_table(list(out.values()))
    assert table["generic_practice"]["individuals"] == 1 and "exercised_share" in table["no_consolidation"]
    assert "exercised_share" not in table["unchanged"]


def _scaffold(folder: Path, name: str, learning: str | None, relay=None):
    """An individual of arm `name` with a first decision, learning at `learning`; its night's test relayed to
    learned.fresh_test in this process."""
    from neuroscifi.instance import evidence
    settings = None if learning is None else driver.learning_settings(learning, 15, "owner", "V1", None)
    ind = arms.Individual(str(folder), arms.spec(name), {"executive_rule": "learned-v1"}, settings, AT, relay=relay)
    evidence.start_epoch(ind.db, "scaffold", AT)
    ind.executive.decide(ind.db, "scaffold", AT, record=True)
    return ind


def test_learning_learned_harness_owner_adopts_only_eligible(tmp_path):
    from neuroscifi.learning import candidate, record
    from neuroscifi.learning import rule as seam
    ind = _scaffold(tmp_path, "learned", None)          # Sleep stays off: the night is refused, adoption still runs
    try:
        first = ind.db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        gap = record.open_gap(ind.db, stratum="d.camera", cause="poor_decision", origin="planted", now=AT,
                              refs=[("decision", first)],
                              boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
        made = {}
        for label, payload, word in (("good", seam.payload(candidate.DEFER_EVERYTHING), "eligible"),
                                     ("rejected", seam.payload(candidate.RULES_LIKE), "rejected"),
                                     ("abstained", seam.payload(candidate.RULES_LIKE), "abstained"),
                                     ("damaged", {"parameters": [1.0], "sha256": "0" * 64}, "eligible")):
            made[label] = record.propose(ind.db, gap, destination="procedural", payload=payload, now=AT)
            record.judge(ind.db, made[label], training={"n": 0}, divergence=0.0, test={"n": 0}, rule_word=word,
                         now=AT)
        night = ind.sleep(AT + driver.DAY)["night"]
        assert night["refused"] is not None and night["cycle"] is None
        assert (night["adopted"], night["unusable"], night["active"]) == (1, 1, 1)
        state = dict(ind.db.execute("SELECT id, state FROM learning_candidates").fetchall())
        assert state[made["good"]] == "active" and state[made["damaged"]] == "eligible"
        assert state[made["rejected"]] == state[made["abstained"]] == "rejected"
        ledger = ind.db.execute("SELECT decision, decided_by, evidence FROM improvement_ledger").fetchall()
        assert [(d, by, json.loads(e)["candidate"]) for d, by, e in ledger] == \
            [("retain", "harness_owner", made["good"])]
    finally:
        ind.db.close()


def _relay(scratch: Path, seen: list):
    def relay(body: str) -> tuple:
        ran = learned.fresh_test(body, str(SRC), scratch)
        seen.append(ran)
        return ran["stdout"], ran["code"]
    return relay


@pytest.mark.parametrize("name", ["learned", "generic_practice", "simple_replay"])
def test_learning_learned_the_search_s_design_follows_the_arm(tmp_path, monkeypatch, name):
    from neuroscifi.learning import cycle
    monkeypatch.setattr(cycle, "_seed", lambda cycle_id: SEARCH_SEED)     # the night's search seed, fixed here
    seen: list = []
    (tmp_path / "s").mkdir()
    ind = _scaffold(tmp_path, name, "propose", relay=_relay(tmp_path / "s", seen))
    try:
        if name != "simple_replay":
            assert ind._container(AT) is True           # the same container gap simple_replay opens itself
        night = ind.sleep(AT + driver.DAY)["night"]
        assert night["cycle"] == "completed" and night["refused"] is None
        assert night["designs"], "the night searched"
        assert len(seen) >= 1 and all(r["code"] == 0 for r in seen)     # the relayed test ran in a fresh process
        assert sum(night["judged"].values()) == len(seen)                # one judgement per relayed test
        generic = [d["generic"] for d in night["designs"]]
        shaped = [d["shaped"] + d["seeded"] for d in night["designs"]]
        if name == "learned":
            assert generic == [0] * len(generic) and all(shaped)          # shaped by its gap's signature
        else:
            assert generic == [1] * len(generic) and not any(shaped)      # no signature reaches the search
        ledger = ind.db.execute("SELECT decided_by FROM improvement_ledger").fetchall()
        assert ledger == [("harness_owner",)] * night["adopted"]
        assert night["adopted"] == night["judged"].get("eligible", 0)
    finally:
        ind.db.close()


def test_learning_learned_fresh_test_is_killed_at_its_timeout(tmp_path):
    from neuroscifi.learning import candidate
    body = json.dumps(candidate.payload(candidate.RULES_LIKE, None, planted.test_spec(0)), separators=(",", ":"))
    ran = learned.fresh_test(body, str(SRC), tmp_path, timeout=0.05)
    assert ran["stdout"] == "" and ran["code"] != 0
    assert not any(tmp_path.iterdir())                  # its learning-scratch folder is gone
