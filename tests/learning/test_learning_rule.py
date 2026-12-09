"""learned-v1 (learning/rule.py and the seam in executive._policy; spec RECURSIVE 4, 15.9, 16.3): with no candidate it
is rules-v1 on 20 development worlds; a candidate made by hand turns a region-d act into a reference request with
rule 3's text, writes the use, spends the ask budget, keeps the request until a reference reading serves it, and after
a rollback the decision is rules-v1's again; a damaged or failing candidate falls back with `rule_error`; no question
it opens is one rules-v1 would not ask or one precision cannot classify; the change hypothesis below the threshold is
beliefs._detect's own."""
import json
import math
import re

import numpy as np
import pytest

import learning_worlds as worlds
from neuroscifi.instance import beliefs, evidence, executive, store
from neuroscifi.learning import features, policy, record
from neuroscifi.learning import rule as seam
from neuroscifi.mcs import lineage

T0 = 1_800_000_000.0
DAY = 86_400.0
E = "desk"
NOTE = " [learned-v1: no candidate is active; decided by rules-v1]"
# the question texts rules-v1 writes (executive._rules, _late_rules); learned-v1 has no other
FORMS = [r"Run a known mechanical reference to tell whether \S+ or [^?]+ changed since evidence #\d+\. "
         r"\(evidence through #\d+\)",
         r"Please try a known mechanical reference from a distinct root \(mechanism p_inverted=[0-9.]+\)\. "
         r"\(evidence through #\d+\)",
         r"Something changed around evidence #\d+: was it \S+ or [^?]+\? \(evidence through #\d+\)",
         r"What does \S+ mean by their words\? .*",
         r"The readings for \S+ since evidence #\d+ fit a flipped mapping .*",
         r"This looks like .*; continue with that calibration\? \(evidence through #\d+\)"]


def add(db, channel, root, corrected, n=1):
    for _ in range(n):
        k = db.execute("SELECT count(*) FROM evidence").fetchone()[0] + 1
        evidence.observe(db, {"id": f"e{k}", "epoch": E, "channel": channel, "action": k % 2,
                              "bit": corrected ^ (k % 2), "root": root}, T0 + k)


def resolved(mode="off"):
    db = store.create(":memory:", T0)
    if mode != "off":
        from neuroscifi.learning import config
        config.save(db, config.LearningConfig(mode=mode), T0, by="owner:cli")
    evidence.start_epoch(db, E, T0)
    add(db, "camera", "cam-a", 0, 6)
    add(db, "reference", "r1", 0, 6)
    add(db, "reference", "r2", 0, 6)
    return db


def biases(act, test_reference, ask, defer):
    return [0.0] * 56 + [act, test_reference, ask, defer]


def candidate(db, params=None, *, payload=None, now=T0 + 50, epoch=E):
    """A candidate adopted by the owner, its gap resting on the latest decision (one is made when none exists)."""
    if db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0:
        executive.decide(db, epoch, now - 10, record=True)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gid = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=now, refs=[("decision", did)],
                          boundary={"state_version": 1, "horizon": 1, "settled": 0, "wrong": 0})
    cid = record.propose(db, gid, destination="procedural", now=now,
                         payload=payload if payload is not None else seam.payload(params))
    record.judge(db, cid, training={}, divergence=0.0, test={}, rule_word="eligible", now=now + 1)
    record.activate(db, cid, now + 2)
    store.set_config(db, {"executive_rule": "learned-v1"}, now + 3)
    return cid


def rules_v1(db, epoch=E):
    return executive._policy(db, epoch, True, None, executive._horizon(db, epoch), "rules-v1")


def counters(db):
    return dict(db.execute("SELECT name, value FROM counters"))


# ---- the seam with no candidate ----------------------------------------------------------------------------------

def test_with_no_candidate_learned_v1_is_rules_v1_on_twenty_worlds():
    plain, learned = worlds.run(20, "rules-v1"), worlds.run(20, "learned-v1")
    assert sum(len(w["decided"]) for w in plain) == 300
    for a, b in zip(plain, learned):
        for x, y in zip(a["decided"], b["decided"]):
            assert (y.pop("rule"), y.pop("rule_error")) == ("learned-v1", NOTE[2:-1])
            assert y.pop("reason") == x.pop("reason") + NOTE
            assert y == x
        assert b["tables"]["pending"] == a["tables"]["pending"]
        # decisions: (id, epoch, state_version, decision, scope, reason, created_at)
        assert [r[3:5] + [r[5].removesuffix(NOTE), r[6]] for r in b["tables"]["decisions"]] == \
            [r[3:7] for r in a["tables"]["decisions"]]
        assert all(r[5].endswith(NOTE) for r in b["tables"]["decisions"])
        assert all(rows == [] for name, rows in b["tables"].items() if name.startswith("learning_"))


def test_the_digests_are_mcs_lineages():
    db = resolved()
    named = seam.digester(db)
    assert named(E) == named(E, "mechanism") == lineage.digest(db, E)
    assert named(E, "camera:cam-a") == lineage.digest(db, E, "camera", "cam-a")
    assert named(E, "partner:ana") == lineage.digest(db, E, "word", "ana")


def test_the_hypothesis_below_the_threshold_is_the_change_tests_own():
    """Every day of 8 worlds: the walk over the tested scopes gives _detect's penalised gain, its best scope and its
    start, and hypothesis() names that scope when _detect does not."""
    checked = below = 0
    for world in worlds.worlds(8):
        db = worlds.born(world)
        epoch = world.surface["epoch"]

        def look(db, day):
            nonlocal checked, below
            assessed = beliefs._assess(db, epoch, legacy=False)
            change = assessed[0]["change"]
            if not change["tried"]:
                assert seam.hypothesis(db, epoch, assessed) is None
                return
            window, tested = seam._tested(db, epoch, assessed[3])
            walked = seam._walk(window, tested, assessed[3], (assessed[1] or {}).get("terms"), list(tested))
            order = {"mechanism": 0, "camera": 1, "partner": 2}
            best, (gain, start) = sorted(walked.items(), key=lambda kv: (-kv[1][0], order[kv[0].split(":")[0]],
                                                                          kv[0]))[0]
            assert gain - math.log(change["tried"]) == pytest.approx(change["llr"], abs=1e-9)
            hyp = seam.hypothesis(db, epoch, assessed)
            assert hyp["scope"] == best
            if change["suspected"]:
                assert (change["scope"], change["since_seq"]) == (best, start)
            else:
                assert seam.since(assessed, hyp) == start
                below += 1
            checked += 1
        worlds.days(db, world, between=look)
        db.close()
    assert checked > 40 and below > 20


# ---- a candidate made by hand ----------------------------------------------------------------------------------------

def test_a_candidate_turns_a_region_d_act_into_a_reference_request_and_a_rollback_undoes_it():
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    assert rules_v1(db)[0] == "act"
    first = executive.decide(db, E, T0 + 1000, record=True)
    assert (first["decision"], first["scope"], first["pending_id"], first["asks_used"]) == \
        ("test_reference", "mechanism", 1, 1)
    assert first["reason"].startswith(f"learned-v1, candidate {cid}: test_reference scored 1.000, the highest of "
                                      "act 0.000, test_reference 1.000, defer -1.000; its largest contributions: ")
    kind, scope, question = db.execute("SELECT kind, scope, question FROM pending WHERE id=1").fetchone()
    assert executive._rule_of(kind, scope, question) == "reference_test"
    assert question == "Run a known mechanical reference to tell whether mechanism or camera:cam-a changed since " \
                       "evidence #7. (evidence through #18)"
    use = db.execute("SELECT u.candidate_id, u.rules_action, u.taken_action, t.stratum, t.action, t.candidate_id "
                     "FROM learning_uses u JOIN learning_traces t ON t.id = u.trace_id").fetchall()
    assert use == [(cid, "act", "test_reference", "d.mechanism", "test_reference", cid)]
    # with learning off, the record of what the candidate changed is all the learning tables hold
    assert db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 1

    kept = executive.decide(db, E, T0 + 1100, record=True)            # no reading: it keeps its own request
    assert (kept["pending_id"], kept["closed_pending"], kept["asks_used"]) == (1, [], 1)
    assert "keeps its open request #1" in kept["reason"]

    before = counters(db).get("teacher_interventions", 0)
    add(db, "reference", "r1", 0)
    served = executive.decide(db, E, T0 + 1200, record=True)          # a reading served it: closed, a new one opens
    assert served["closed_pending"] == [1] and served["pending_id"] == 2 and served["asks_used"] == 2
    assert db.execute("SELECT resolution FROM pending WHERE id=1").fetchone()[0] == \
        "resolved by evidence: the reference reading #19 arrived"
    assert counters(db).get("teacher_interventions", 0) == before
    assert executive.precision(db)["by_rule"]["reference_test"]["withdrawn"] == 1

    record.rollback(db, cid, T0 + 1300)
    after = executive.decide(db, E, T0 + 1400)
    assert after["decision"] == "act" == rules_v1(db)[0]
    assert after["rule_error"] == "learned-v1: no candidate is active; decided by rules-v1"


def test_each_reference_request_in_region_d_counts_against_the_ask_budget():
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    budget = store.config(db).ask_budget_per_epoch
    made = []
    for step in range(budget + 2):
        made.append(executive.decide(db, E, T0 + 1000 + 100 * step, record=True))
        add(db, "reference", "r1", 0)
    assert [m["decision"] for m in made] == ["test_reference"] * budget + ["defer"] * 2
    assert made[budget]["reason"].startswith(f"ask budget exhausted: {budget} of {budget} questions already asked")
    assert f"(counting {budget} reference request(s) learned-v1 made where rules-v1 would have acted); deferring " \
           "instead of: learned-v1, candidate" in made[budget]["reason"]
    assert db.execute("SELECT count(*) FROM pending WHERE kind='test_reference'").fetchone()[0] == budget
    store.set_config(db, {"executive_rule": "rules-v1"}, T0 + 2000)
    assert executive.decide(db, E, T0 + 2000)["asks_used"] == 0         # rules-v1's own count is unchanged


def test_a_candidate_that_defers_writes_a_closed_trace_with_no_outcome():
    db = resolved("observe")
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, biases(-1.0, -1.0, -1.0, 1.0))
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert (made["decision"], made["scope"]) == ("defer", "mechanism")
    row = db.execute("SELECT t.action, t.outcome, t.settled_at, u.rules_action, t.candidate_id FROM learning_traces t "
                     "JOIN learning_uses u ON u.trace_id = t.id").fetchone()
    assert row == ("defer", None, T0 + 1000, "act", cid)


def test_the_reason_names_the_rule_the_candidate_and_the_two_largest_contributions():
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    params = list(policy.threshold("reference_root", 0.5, above="test_reference", below="act"))
    params[features.NAMES.index("budget_left")] = 0.25                    # act's weight on the budget left
    cid = candidate(db, params)
    reason = executive.decide(db, E, T0 + 1000)["reason"]
    assert reason.startswith(f"learned-v1, candidate {cid}: test_reference scored ")
    words = re.findall(r"its largest contributions: (.*?) \(([-+][0-9.]+)\) and (.*?) \(([-+][0-9.]+)\);", reason)
    assert words and words[0][0] == features.WORDS["reference_root"] and words[0][1] == "+1.000"


@pytest.mark.parametrize("payload,why", [({"threshold": 0.7}, "it holds no policy for this rule"),
                                         ({"parameters": [0.0] * 60, "sha256": "ab" * 32},
                                          "it was made for another list of features"),
                                         ({"parameters": [0.0] * 59, "sha256": features.DIGEST},
                                          f"its policy is not 60 finite numbers within +-{policy.PARAMETER_BOUND:g}")])
def test_a_candidate_that_cannot_be_used_leaves_the_decision_to_rules_v1(payload, why):
    db = resolved()
    cid = candidate(db, payload=payload)
    made = executive.decide(db, E, T0 + 1000)
    assert made["decision"] == rules_v1(db)[0] == "act"
    assert made["rule_error"] == f"learned-v1: the active candidate {cid} cannot be used ({why}); decided by rules-v1"


def test_a_failure_of_the_rule_leaves_the_decision_to_rules_v1(monkeypatch):
    db = resolved()
    candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    monkeypatch.setattr(seam, "_choose", lambda *a: 1 / 0)
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert made["decision"] == "act" and made["rule_error"] == "learned-v1 failed (ZeroDivisionError); decided by " \
                                                               "rules-v1"
    assert db.execute("SELECT count(*) FROM learning_uses").fetchone()[0] == 0


def test_no_question_is_one_rules_v1_would_not_ask_or_one_precision_cannot_classify():
    """Eight worlds under candidates of every kind (the zero policy, threshold rules, random policies): every question
    and request opened is one of rules-v1's texts and classified; no candidate ever put a question to the owner where
    rules-v1 would not have; every use names two different actions."""
    rng = np.random.default_rng(23)
    policies = [policy.zero(), policy.threshold("margin", 1.0, "test_reference", "act"),
                policy.threshold("budget_left", 0.5, "defer", "ask"), biases(0, 0, 5, 0), biases(0, 0, 0, 5)]
    policies += [tuple(rng.normal(0, 2, size=60)) for _ in range(5)]
    opened = uses = 0
    for n, params in enumerate(policies):
        for world in worlds.worlds(8):
            db = worlds.born(world, mode="observe" if n % 2 else "off")
            epoch = world.surface["epoch"]

            def adopt(db, day, params=params, epoch=epoch):
                if day == 1:
                    candidate(db, params, now=float(world.surface["start"]) + day * DAY + 1, epoch=epoch)
            worlds.days(db, world, between=adopt)
            for kind, scope, question in db.execute("SELECT kind, scope, question FROM pending"):
                assert executive._rule_of(kind, scope, question) is not None
                assert any(re.fullmatch(form, question) for form in FORMS), question
                opened += 1
            for rules_action, taken in db.execute("SELECT rules_action, taken_action FROM learning_uses"):
                assert taken != "ask" and rules_action != taken
                uses += 1
            db.close()
    assert opened > 100 and uses > 100


def test_the_candidates_payload_is_its_numbers_and_the_features_digest():
    params = biases(0.0, 1.0, 2.0, -1.0)
    assert seam.payload(params) == {"parameters": [float(v) for v in params], "sha256": features.DIGEST}
    assert json.loads(json.dumps(seam.payload(params))) == seam.payload(params)
    with pytest.raises(ValueError):
        seam.payload([0.0] * 59)


# ---- review fixes: nothing the learning code does takes a decision down; requests known by id -------------------------

REVIEWER = [0.0] * 60       # the review's candidate: weights of 1e12 on two features of test_reference
REVIEWER[14 + features.NAMES.index("reference_root")] = 1e12
REVIEWER[14 + features.NAMES.index("kind_mechanism")] = 1e12


def learning_rows(db):
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("learning_traces", "learning_trace_scopes", "learning_uses")}


@pytest.mark.parametrize("mode", ["off", "observe"])
def test_the_reviewers_candidate_leaves_every_decision_to_rules_v1(mode):
    db = resolved(mode)
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, payload={"parameters": REVIEWER, "sha256": features.DIGEST})
    for step in range(3):
        made = executive.decide(db, E, T0 + 1000 + 100 * step, record=True)
        assert made["decision"] == "act" == rules_v1(db)[0]
        assert made["rule_error"] == (f"learned-v1: the active candidate {cid} cannot be used (its policy is not 60 "
                                      f"finite numbers within +-{policy.PARAMETER_BOUND:g}); decided by rules-v1")
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 4
    assert executive.wanted(db, E) == (None, None)


def test_a_score_out_of_range_leaves_the_decision_to_rules_v1(monkeypatch):
    db = resolved()
    cid = candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    monkeypatch.setattr(policy, "scores", lambda p, x: {a: math.inf for a in policy.ACTIONS})
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert made["decision"] == "act"
    assert made["rule_error"] == (f"learned-v1: the active candidate {cid} cannot be used (its scores leave the range "
                                  "a trace holds (+-1e+12)); decided by rules-v1")


@pytest.mark.parametrize("broken", ["write_trace", "record_use", "close_trace"])
@pytest.mark.parametrize("mode", ["off", "observe"])
def test_a_learned_decision_whose_record_fails_is_undone_and_rules_v1_decides(monkeypatch, broken, mode):
    """Review fix 1c: a fault in the trace or the use of a decision the candidate changed leaves no partial row and
    no question of the attempt; the decision is rules-v1's, recorded, with rule_error."""
    db = resolved(mode)
    executive.decide(db, E, T0 + 40, record=True)
    candidate(db, biases(-1.0, -1.0, -1.0, 1.0) if broken == "close_trace" else biases(0.0, 1.0, 2.0, -1.0))
    rows, version = learning_rows(db), store.state_version(db)

    def fault(*a, **k):
        raise RuntimeError("injected")
    monkeypatch.setattr(record, broken, fault)
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert (made["decision"], made["pending_id"]) == ("act", None)
    assert made["rule_error"] == "learned-v1 failed (RuntimeError); decided by rules-v1"
    assert made["reason"].endswith("[learned-v1 failed (RuntimeError); decided by rules-v1]")
    assert db.execute("SELECT count(*) FROM pending").fetchone()[0] == 0
    assert db.execute("SELECT decision FROM decisions ORDER BY id DESC LIMIT 1").fetchone()[0] == "act"
    assert learning_rows(db) == rows and store.state_version(db) == version + 1


def test_a_candidate_that_cannot_be_read_leaves_the_decision_to_rules_v1(monkeypatch):
    db = resolved()
    candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    monkeypatch.setattr(record, "active", lambda *a: 1 / 0)
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert made["decision"] == "act"
    assert made["rule_error"] == ("learned-v1: the active candidate could not be read (ZeroDivisionError); decided "
                                  "by rules-v1")


def learned_request(db, cid, at, scope="mechanism"):
    """An open reference request that learned-v1 made where rules-v1 would act (by hand): its decision, the question,
    the trace and the use naming the question by its id. Returns the question's id."""
    horizon = executive._horizon(db, E)
    with store.write(db):
        did = db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                         "VALUES(?,?,?,?,?,?)", (E, 1, "test_reference", scope, "by hand", at)).lastrowid
        pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                         (E, "test_reference", scope, executive.reference_question(scope, "camera:cam-a", 7, horizon),
                          at)).lastrowid
        tid = record.write_trace(db, epoch_digest=seam.digester(db)(E), decision_id=did, state_version=1,
                                 horizon=horizon, stratum="d.mechanism", rule="learned-v1", features=[0.0] * 14,
                                 allowed={"act": 0.0, "test_reference": 1.0}, action="test_reference",
                                 confidence=0.9, issued_at=at, candidate_id=cid)
        record.record_use(db, decision_id=did, candidate_id=cid, trace_id=tid, rules_action="act",
                          taken_action="test_reference", at=at, pending_id=pid)
    return pid


def test_in_region_c_an_open_request_does_not_hold_the_decision():
    db = resolved()
    add(db, "word", "ana", 0, 3)
    add(db, "word", "ana", 1, 3)
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, biases(0.0, 5.0, 2.0, 0.0))
    pid = learned_request(db, cid, T0 + 900)
    assert seam._open_request(db, E, T0 + 1000)[0] == pid
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert (made["decision"], made["scope"]) == ("ask", "partner:ana")       # region c's own choice, no hold
    assert pid in made["closed_pending"]


def test_in_region_d_prime_an_open_request_does_not_hold_the_decision(monkeypatch):
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, biases(0.0, 5.0, 0.0, 1.0))
    pid = learned_request(db, cid, T0 + 900)
    real = seam.region
    monkeypatch.setattr(seam, "region", lambda *a: "d_prime" if real(*a) == "d" else real(*a))
    made = executive.decide(db, E, T0 + 1000, record=True)
    assert (made["decision"], made["scope"]) == ("defer", None)            # d_prime allows act and defer only
    assert pid in made["closed_pending"]
    monkeypatch.setattr(seam, "region", real)                              # in d the same kind of request holds
    pid = learned_request(db, cid, T0 + 1100)
    held = executive.decide(db, E, T0 + 1200, record=True)
    assert held["pending_id"] == pid and "keeps its open request" in held["reason"]


def test_a_request_is_learned_v1s_by_its_id_not_by_its_time_and_scope():
    """Two decisions at the same time and scope: a request rules-v1 opened is not taken for learned-v1's because a
    use of learned-v1 has that time and scope."""
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    cid = candidate(db, biases(0.0, 1.0, 2.0, -1.0))
    at = T0 + 900
    with store.write(db):           # rules-v1's request, its decision at `at`
        db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) VALUES(?,?,?,?,?,?)",
                   (E, 1, "test_reference", "mechanism", "by hand", at))
        rules_pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                               (E, "test_reference", "mechanism", "Please try a known mechanical reference from a "
                                "distinct root (mechanism p_inverted=0.500). (evidence through #18)", at)).lastrowid
        did = db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                         "VALUES(?,?,?,?,?,?)", (E, 1, "test_reference", "mechanism", "kept", at)).lastrowid
        tid = record.write_trace(db, epoch_digest=seam.digester(db)(E), decision_id=did, state_version=1,
                                 horizon=18, stratum="d.mechanism", rule="learned-v1", features=[0.0] * 14,
                                 allowed={"act": 0.0, "test_reference": 1.0}, action="test_reference",
                                 confidence=0.9, issued_at=at, candidate_id=cid)
        record.record_use(db, decision_id=did, candidate_id=cid, trace_id=tid, rules_action="act",
                          taken_action="test_reference", at=at)          # it kept the request: no id of its own
    add(db, "reference", "r1", 0)                                       # #19 answers rules-v1's request
    assert seam.served(db, E) == {} and seam._open_request(db, E, at + 10) is None
    assert seam.region_d_requests(db, E, at + 10, 0) == 0
    pid = learned_request(db, cid, at)                                  # learned-v1's, at the same time and scope
    assert seam._open_request(db, E, at + 10)[0] == pid and seam.served(db, E) == {}
    add(db, "reference", "r2", 0)
    assert seam.served(db, E) == {pid: 20} and seam.region_d_requests(db, E, at + 10, 0) == 1
    assert [r[0] for r in seam._requests(db, E)] == [pid] and rules_pid != pid
