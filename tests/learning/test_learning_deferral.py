"""Unnecessary deferral, reported and never judged (spec v1 section 4, L2; D-V6 keeps a keep-rule check against it for a
registered amendment). The fresh-process test reports, per set, the candidate's and the parent's deferrals and the
days the candidate deferred where its parent acted right; the search's result, the candidate's training record and the
test's figures carry them under "defer" ({"share", "baseline": the parent's share, "act": the right acts given up}). The audit's case is the measure's own test: "defer everything" against
rules-v1 on practice variants at a change share of 0.6 gives up most of rules-v1's right acts, and the keep rule as it
stands still judges it eligible. The expected counts are derived here, from each variant's truth, not read from the
code under test; and keep() decides exactly as it did without the new figures, whatever they hold."""
import json

import pytest

from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import candidate, practice, record

T0 = 1_800_000_000.0
AUDIT = {"change_share": 0.6}           # the audit's practice: a change in about six decisions of ten
NEW = ("candidate_defers", "parent_defers", "given_up")


def _right(r, env) -> bool:
    """An act that was right (registration Part 1, 1.4 rule 2, as practice's module doc states it): something to be
    right about had been read, and every scope held at an act was held at the variant's true relation that day."""
    if r["decision"] != "act" or not r["seen"] or not r["scopes"]:
        return False
    truth, day = env["truth"], r["day"]
    for scope, bit, _ in r["scopes"]:
        w = truth["w"][day - 1]
        held = w if scope == "mechanism" else w ^ truth["s"][scope.split(":", 1)[1]][day - 1]
        if bit != held:
            return False
    return True


def _recount(signature, seeds, params, parent=None, *, horizon=None, generic=False):
    """(given up, the parent's right acts, the candidate's deferrals, decisions), living each variant here."""
    given = rights = defers = days = 0
    for seed in seeds:
        env = practice.environment(signature, int(seed), generic=generic, horizon=horizon)
        mine = practice.run(env, params)["records"]
        theirs = practice.run(env, parent)["records"]
        for x, y in zip(mine, theirs):
            right = _right(y, env)
            rights += right
            given += right and x["decision"] == "defer"
        defers += sum(x["decision"] == "defer" for x in mine)
        days += len(mine)
    return given, rights, defers, days


def _spec(seeds, signature, horizon=None, **more):
    return {"seeds": list(seeds), "digests": [], "signature": signature, "generic": False, "horizon": horizon,
            "costs": "V1", "train": [], "kept": []} | more


def _child(params, spec, parent=None):
    return candidate._child(json.dumps(candidate.payload(params, parent, spec))) | {"failed": None}


def test_learning_deferral_defer_everything_gives_up_rules_v1_s_right_acts_at_change_share_0_6():
    seeds = range(1000, 1036)               # 36 unseen variants, as a night's test draws
    out = _child(candidate.DEFER_EVERYTHING, _spec(seeds, AUDIT))
    one = out["sets"][0]
    given, rights, defers, days = _recount(AUDIT, seeds, candidate.DEFER_EVERYTHING)
    assert (one["given_up"], one["candidate_defers"], one["decisions"]) == (given, defers, days)
    assert rights >= 100 and given >= 0.8 * rights          # a large count: most of rules-v1's right acts
    assert one["parent_defers"] < one["candidate_defers"]
    kept = candidate.keep(out)
    assert kept["word"] == "eligible"       # the audit's fact, unchanged here: the keep rule has no check against it


@pytest.mark.parametrize("params,matched", [(candidate.DEFER_EVERYTHING, False), (candidate.RULES_LIKE, False),
                                            (candidate.DEFER_EVERYTHING, True)])
def test_learning_deferral_the_keep_rule_reads_none_of_it(params, matched):
    """keep() on a test's output with the deferral counts and on the same output without them (what the child printed
    before them) gives the same result; and counts changed at will change nothing (the irrelevant input)."""
    more = {"weights": [1.0] * 8, "local": "d.camera"} if matched else {}
    full = _child(params, _spec(range(2000, 2012), AUDIT, **more))
    assert all(set(NEW) <= set(one) for one in full["sets"])
    before = {"sets": [{k: v for k, v in one.items() if k not in NEW} for one in full["sets"]], "failed": None}
    odd = {"sets": [one | {"candidate_defers": 10 ** 6, "parent_defers": 0, "given_up": 10 ** 6}
                    for one in full["sets"]], "failed": None}
    assert candidate.keep(full) == candidate.keep(before) == candidate.keep(odd)


def _owner():
    db = store.create(":memory:", T0)
    evidence.start_epoch(db, "desk", T0)
    for i in range(6):
        evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": "camera", "action": i % 2, "bit": 1,
                              "root": "cam"}, T0 + 1 + i)
    executive.decide(db, "desk", T0 + 100, record=True)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", now=T0 + 200, refs=[("decision", did)],
                          boundary={"state_version": 3, "horizon": 8, "settled": 5, "wrong": 3})
    return db, gap


def test_learning_deferral_the_search_and_test_records_carry_it():
    db, gap = _owner()
    signature = AUDIT | {"stratum": "d.camera", "cost_vector": "V1"}
    found = candidate.search(db, gap, 900, 3, signature=signature, now=T0 + 300, n_train=6, n_test=12, horizon=10)
    assert found["done"] and found["candidate"] is not None
    state = found["state"]
    kept = candidate.trial(db, found, now=T0 + 400)
    rows = db.execute("SELECT kind, result FROM learning_experiments WHERE gap_id=? ORDER BY created_at, kind",
                      (gap,)).fetchall()
    search, test = (json.loads(r[1]) for r in rows)
    training, tested = (json.loads(v) for v in db.execute(
        "SELECT training, test FROM learning_candidates WHERE id=?", (found["candidate"],)).fetchone())

    given, _, defers, days = _recount(state["signature"], state["train"]["seeds"], found["parameters"],
                                      horizon=10)
    _, _, parent_defers, _ = _recount(state["signature"], state["train"]["seeds"], None, horizon=10)
    expected = {"share": round(defers / days, 6), "baseline": round(parent_defers / days, 6), "act": given}
    assert search["defer"] == training["defer"] == expected

    given, _, defers, days = _recount(state["signature"], state["test"]["seeds"], found["parameters"], horizon=10)
    _, _, parent_defers, _ = _recount(state["signature"], state["test"]["seeds"], None, horizon=10)
    assert tested["defer"] == {"share": round(defers / days, 6), "baseline": round(parent_defers / days, 6),
                               "act": given}
    assert kept["word"] in ("eligible", "rejected")         # judged as before: the figures are beside it
    db.close()
