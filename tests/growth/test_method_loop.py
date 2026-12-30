"""The method loop (growth/loop.py), on planted histories: which stage's way of learning lost, what is proposed instead,
and what is left alone. Development cases, every one of them."""
import pytest

import growthkit as kit
import methodkit as mk
from neuroscifi.growth import cases, forecasts, loop, methods, queue, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate

DAY = kit.DAY


@pytest.fixture
def p(tmp_path, monkeypatch):
    mk.plant(monkeypatch)
    p = mk.Profile(tmp_path / "i.sqlite")
    yield p
    p.db.close()


def faulty(p, monkeypatch, slot, **kw):
    """The slot's faulty rule in force, and what came of it."""
    version = mk.put_in_force(p.db, slot, mk.register(monkeypatch, slot))
    # (what the careless order of trials let through, any admitted one stops)
    return version, mk.history(p, slot, version, planted_lost="plain", **kw)


# What the planted history costs, by hand: of the 20 held-out skills of one step, the careless order lets all through at 16
# trials each, twice; the one that takes its place does so with the ten sound ones and stops the ten others at their second
# failed trial. A composite costs five uses either way, and the other slots run nothing.
COST = {mk.VARIANTS: (10 * 16 + 10 * 2) / (20 * 16)}


@pytest.mark.parametrize("slot", list(vocab.SLOTS), ids="_".join)
def test_a_planted_fault_is_laid_to_its_own_stage_replaced_and_the_replacement_kept(p, monkeypatch, slot):
    version, rows = faulty(p, monkeypatch, slot)
    name = mk.FAULTY[slot][0]
    assert [(stage, s, sorted(c.ref[1] for c in lost)) for stage, s, lost in loop.located(p.db, p.now)] == [
        (*slot, sorted(ref for _, ref in rows["probes"]))]
    p.advance()
    baseline = vocab.SLOTS[slot][0]
    assert p.rule(slot) == baseline
    adopted = methods.versions(p.db, *slot)[-1]
    assert (adopted["parent"], adopted["state"]) == (version, "adopted")
    assert adopted["evidence"] == {"fixes": 10, "breaks": 0, "lost_correct": 0, "sound": 10, "defective": 10, "unstable": 0,
                                   "cost_ratio": COST.get(slot, 1.0)}
    p.days(40)
    assert p.rule(slot) == baseline and [o["state"] for o in p.changes] == ["retained"]
    assert p.states(slot) == [(baseline, "superseded"), (name, "superseded"), (baseline, "adopted")]


@pytest.mark.parametrize("slot", list(vocab.SLOTS), ids="_".join)
def test_a_healthy_record_proposes_nothing(p, slot):
    """Four losses among many good outcomes, in each stage: fewer than the rule asks for."""
    version = methods.active(p.db, *slot, kit.T0)[0]
    mk.history(p, slot, version, probes=4, losses=10, sound=30)
    assert loop.located(p.db, p.now) == []
    p.days(3)
    assert p.changes == [] and {v["state"] for v in methods.versions(p.db)} == {"baseline"}
    assert not any(s["kind"] in loop.KINDS for s in queue.steps(p.db))


def test_what_is_proposed_is_an_admitted_rule_without_numbers_and_names_what_it_rests_on(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    rows = mk.history(p, mk.VARIANTS, version)
    p.advance(left=lambda: 600.0 if not methods.versions(p.db)[-1]["parent"] else 0.0)       # to the proposal, no further
    (made,) = [v for v in methods.versions(p.db) if v["parent"]]
    assert (made["rule"], made["params"], made["parent"], made["state"]) == ("edge_first", {}, version, "challenger")
    refs = growth.refs(p.db, "method", made["id"])
    assert {(k, r) for role, k, r in refs if role == "evidence"} == set(rows["probes"])
    assert {(k, r) for role, k, r in refs if role == "subject"} == {*rows["losses"], *rows["sound"]}
    assert made["design"]["losses"] == 5 and made["design"]["cases"] == 20
    (said,) = forecasts.forecasts(p.db, kind="method_effect")
    assert (said["subject"], said["check_word"], said["state"]) == (made["id"], "advantage_seen", "open")
    p.advance()
    assert [(f["check_word"], f["state"], f["outcome"]) for f in forecasts.forecasts(p.db, kind="method_effect")] == [
        ("advantage_seen", "resolved", "hit"), ("delayed_success", "open", "")]


def test_the_cases_that_found_the_fault_never_decide(p):
    """The half a case falls in is fixed by the individual and the lineage: no second draw moves it."""
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version, probes=5, losses=0, sound=30)
    assert loop.located(p.db, p.now) and loop.propose(p.db, p.now) is None       # nothing it could be held to
    halves = {c.ref: cases.half(p.db, *mk.VARIANTS, c.group) for c in cases.found(p.db, *mk.VARIANTS, p.now)}
    p.now += 5 * DAY
    assert halves == {c.ref: cases.half(p.db, *mk.VARIANTS, c.group) for c in cases.found(p.db, *mk.VARIANTS, p.now)}
    assert set(halves.values()) == {0, 1}


@pytest.mark.parametrize("losses, sound", [(5, 15), (15, 5), (6, 13)])
def test_no_proposal_without_twenty_cases_and_both_quotas(p, losses, sound):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version, losses=losses, sound=sound)
    p.days(2)
    assert loop.located(p.db, p.now) and p.changes == []


def test_only_the_losses_of_the_version_in_force_and_of_the_last_thirty_days_count(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version, probes=4)
    mk.of(p, mk.VARIANTS, True, False, version, at=p.now - 60 * DAY)
    mk.of(p, mk.VARIANTS, True, False, None)                                      # (made before there were versions)
    assert loop.located(p.db, p.now) == []
    mk.of(p, mk.VARIANTS, True, False, version)
    assert [len(lost) for *_, lost in loop.located(p.db, p.now)] == [5]


def test_the_stage_that_lost_most_comes_first_and_one_change_is_made_at_a_time(p, monkeypatch):
    first = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, first, probes=5, at=p.now - 5 * DAY)
    due, _ = faulty(p, monkeypatch, mk.DUE, probes=7)
    assert [slot for *slot, _ in loop.located(p.db, p.now)] == [list(mk.DUE), list(mk.VARIANTS)]
    p.advance()
    assert p.rule(mk.DUE) == "fixed_30" and p.rule(mk.VARIANTS) == "seeded" and len(p.changes) == 1
    p.days(13)
    assert p.rule(mk.VARIANTS) == "seeded"                                        # the first is still being watched
    p.days(2)
    assert p.rule(mk.VARIANTS) == "edge_first" and [o["state"] for o in p.changes] == ["retained", "active"]


# ---- off -------------------------------------------------------------------------------------------------------------

def test_off_nothing_is_proposed_compared_or_adopted(p, monkeypatch):
    """Copy B of the study: the same record, and nothing of the loop."""
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.days(20, methods=False)
    assert p.changes == [] and p.rule(mk.VARIANTS) == "seeded" and forecasts.forecasts(p.db, kind="method_effect") == []
    assert p.db.execute("SELECT count(*) FROM nervous_trial_days").fetchone()[0] == 0


def test_turned_off_half_way_the_comparison_stops_where_it_is(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance(cap=400)
    (made,) = [v for v in methods.versions(p.db) if v["parent"]]
    assert made["state"] == "challenger"
    p.days(5, cap=400, methods=False)
    assert methods.get(p.db, made["id"]) == made


# ---- the owner -------------------------------------------------------------------------------------------------------

def test_a_way_the_owner_took_back_closes_its_slot_for_good(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance()
    made = methods.versions(p.db, *mk.VARIANTS)[-1]
    gate.undo(p.db, made["id"], p.now)
    assert p.rule(mk.VARIANTS) == "seeded"
    p.now += DAY
    mk.history(p, mk.VARIANTS, version, at=p.now - 2 * DAY)
    p.days(30)
    assert p.rule(mk.VARIANTS) == "seeded" and [o["state"] for o in p.changes] == ["lapsed"]
    assert len([v for v in methods.versions(p.db) if v["parent"]]) == 1


def test_a_slot_closed_during_the_comparison_ends_it(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance(cap=400)
    with growth.transaction(p.db):
        gate.refuse(p.db, "method.validation.variants")
    p.days(1)
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "rejected") and [o["state"] for o in p.changes] == ["rejected"]


# ---- taken to another profile ----------------------------------------------------------------------------------------

def test_adopted_ways_are_carried_as_names_and_digests_and_nothing_else(p, tmp_path):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    assert methods.adopted(p.db) == []
    p.advance()
    carried = methods.adopted(p.db)
    (way,) = carried
    assert set(way) == {"stage", "slot", "rule", "code"} and way["rule"] == "edge_first" and len(way["code"]) == 64
    other = kit.individual(tmp_path / "assessment.sqlite")
    try:
        methods.install(other, carried, p.now)
        assert methods.active(other, *mk.VARIANTS, p.now)[1] == "edge_first" and methods.adopted(other) == carried
        assert other.execute("SELECT count(*) FROM growth_opportunities").fetchone()[0] == 0
        assert other.execute("SELECT count(*) FROM growth_refs").fetchone()[0] == 0
        assert other.execute("SELECT count(*) FROM nervous_skills").fetchone()[0] == 0
    finally:
        other.close()


def test_a_carried_way_is_refused_when_it_is_not_the_same_code_or_the_owner_closed_the_slot(p, tmp_path, monkeypatch):
    from neuroscifi.growth import rules
    way = {"stage": "validation", "slot": "variants", "rule": "edge_first",
           "code": rules.digest("validation", "variants", "edge_first", {})}
    for bad in (way | {"code": "0" * 64}, way | {"rule": "made_up"}, way | {"params": {"n": 1}},
                {k: v for k, v in way.items() if k != "code"}):
        with pytest.raises(Exception, match="carried|admitted"):
            methods.install(p.db, [bad], p.now)
        assert not [v for v in methods.versions(p.db) if v["parent"]]
    with growth.transaction(p.db):
        gate.refuse(p.db, "method.validation.variants")
    with pytest.raises(Exception, match="took back"):
        methods.install(p.db, [way], p.now)


def test_a_way_is_never_carried_into_the_accounts_own_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "neuroscifi").mkdir()
    own = kit.individual(tmp_path / "neuroscifi" / "individual.sqlite")
    try:
        with pytest.raises(Exception, match="own profile"):
            methods.install(own, [], kit.T0)
    finally:
        own.close()


def test_a_change_is_told_in_plain_words_and_taken_back_from_the_list(p):
    from neuroscifi.growth import cli, view

    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance()
    (shown,) = [i for i in view.listing(p.db) if i["id"] == p.changes[0]["id"]]
    assert shown["words"] == "A change in how it learns (Which made-up cases it is tried on: awkward cases first)"
    assert (shown["group"], shown["undo"]) == ("learned", True)
    assert view.since(p.db, p.now - 1, p.now)[0]["words"] == shown["words"]
    done, (said,) = cli.undo(p.db, shown["id"], p.now)
    assert done["kind"] == "method" and "is not changed again" in said and p.rule(mk.VARIANTS) == "seeded"
    (shown,) = [i for i in view.listing(p.db) if i["id"] == shown["id"]]
    assert (shown["group"], shown["why"], shown["undo"]) == ("left", "You took it back.", False)


def test_a_skill_that_failed_at_once_is_the_trials_to_answer_for_and_not_the_later_checks(p):
    trials, checks = (methods.active(p.db, *slot, kit.T0)[0] for slot in (mk.VARIANTS, mk.DUE))
    made = p.now - 20 * DAY
    for n, (good, bad) in {11: (3, 2), 12: (4, 2)}.items():         # five uses, and six
        skill = mk.skill(p, n, made=made, at=made + DAY, state="rolled_back", reason="live_failure", good=good, bad=bad,
                         slot=mk.VARIANTS, version=trials)
        methods.link(p.db, skill, *mk.DUE, checks)
        forecasts.commit(p.db, kind="hypothesis", subject=skill, check_word="delayed_success", now=made, due_at=made + 30 * DAY,
                         expires_at=made + 60 * DAY, probability=0.9, inputs={"after_s": int(30 * DAY)}, version="fixed_30")
    assert [c.ref[1] for c in cases.found(p.db, *mk.VARIANTS, p.now) if c.lost] == [kit.skill_id(11)]
    assert [c.ref[1] for c in cases.found(p.db, *mk.DUE, p.now) if c.lost] == [kit.skill_id(12)]


# ---- one loss, one stage ---------------------------------------------------------------------------------------------

def laid_to(p):
    """[(stage, what was lost)], over all stages."""
    return [(stage, c.ref[1]) for stage, slot in vocab.SLOTS for c in cases.found(p.db, stage, slot, p.now) if c.lost]


def test_a_failed_early_use_and_a_failed_retest_of_one_skill_are_one_loss(p):
    made = p.now - 40 * DAY
    sid = mk.skill(p, 11, made=made, at=made + 35 * DAY, state="rolled_back", reason="live_failure", good=3, bad=2)
    fid = forecasts.commit(p.db, kind="hypothesis", subject=sid, check_word="delayed_success", now=made, due_at=made + 30 * DAY,
                           expires_at=made + 60 * DAY, probability=0.9, inputs={"after_s": int(30 * DAY)}, version="fixed_30")
    forecasts.resolve(p.db, fid, "failed", made + 31 * DAY)
    assert laid_to(p) == [("validation", sid)]


def test_a_composite_turned_down_that_worked_later_is_the_trials_loss_alone(p):
    made = p.now - 20 * DAY
    body = {"schema": "skill1", "steps": [], "sources": [], "held": []}
    sid = mk.skill(p, 12, made=made, state="retired", reason="trial_failed", body=body)
    oid = mk.opportunity(p, 12, made, kind="composite", end="rejected", skill_id=sid)
    assert laid_to(p) == [("development", oid)]
    kit.write(p.db, "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, verbs, "
                    "body, body_digest, support, origin_device, live_passed, created_at, state_at, updated_at) SELECT ?, "
                    "'00000000000000ff', 1, 'superseded', 'superseded_by_version', environment, env_class, intent_class, verbs, "
                    "body, body_digest, support, origin_device, 3, ?, ?, ? FROM nervous_skills WHERE id=?",
              (kit.skill_id(13), made + DAY, made + DAY, made + DAY, sid))
    assert laid_to(p) == [("validation", sid)]


def test_a_composite_that_failed_is_no_loss_of_the_choice_as_well(p):
    """It was taken before a need that ended well: a loss of the choice, were it not already one of what it was built from."""
    at = p.now - 20 * DAY
    oid = mk.decision(p, 14, at, chosen={"score": 9.0, "end": "rejected", "later": 0},
                      passed={"score": 1.0, "end": "promote", "later": 0}, kind="composite")
    assert laid_to(p) == [("development", oid)]


# ---- more than two hundred at once -----------------------------------------------------------------------------------

def many(p, n=201):
    """So many other needs, all newer than what there is."""
    p.now += DAY
    return [kit.opportunity(p.db, [("episode", mk.request(p, 7_000_000 + k, p.now))], now=p.now,
                            effect_class=f"{7_000_000 + k:016x}") for k in range(n)]


def test_the_oldest_of_more_than_two_hundred_needs_is_served_too(p):
    oldest, *others = many(p)
    p.advance(left=0.0)
    assert {s["opportunity_id"] for s in queue.steps(p.db)} == {oldest, *others}


def test_a_running_comparison_is_not_turned_down_for_two_hundred_newer_needs(p):
    version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    mk.history(p, mk.VARIANTS, version)
    p.advance(cap=400)
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "challenger")
    many(p)
    p.advance(left=0.0)
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "challenger") and p.changes[-1]["state"] == "screened"
