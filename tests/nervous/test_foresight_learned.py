"""Part Y of tuning round 2: counterfactual credit, the bounded try-the-alternative rate, the acquired warning, the
decision events' `learned_changed`, and the points that act on `decide`."""

import pytest

import test_foresight_loop as loops
from neuroscifi.foresight import config as fconfig
from neuroscifi.foresight import estimate, relations
from neuroscifi.foresight import select as selection
from neuroscifi.foresight import store as fstore
from neuroscifi.nervous import foresee


@pytest.fixture
def driven(tmp_path, monkeypatch):
    made = []

    def make(e, **kw):
        folder = tmp_path / f"r{len(made)}"
        folder.mkdir()
        r = loops.Run(folder, e, monkeypatch=monkeypatch, **kw)
        made.append(r)
        return r
    yield make
    for r in made:
        r.close()


def _cue_cells(cues, per_word):
    """Cue associations (cost above COSTLY: 1, else 0) of n = 8 outcomes: {word: how many of the 8 were costly}."""
    import time
    now = time.time()
    return [(None, "cue", relations.key(word), loops.Cell(n=8.0, s=float(costly), ss=float(costly), hi=float(costly),
                                                         at=now, last_at=now)) for word, costly in per_word.items()]


def test_the_explore_rate_is_stored_parsed_and_bounded(tmp_path):
    from neuroscifi.instance import store as istore
    from neuroscifi.instance.errors import ValidationError
    db = istore.create(tmp_path / "i.sqlite", 1.0)
    fconfig.set_mode(db, "active", ["instinct"], explore=0.2)
    assert fconfig.settings_explore(db) == ("active", ("instinct",), 0.2)
    assert fconfig.settings(db) == ("active", ("instinct",))
    fconfig.set_mode(db, "active")
    assert fconfig.settings_explore(db) == ("active", fconfig.PARTS, 0.0)          # absent reads 0
    for bad in (0.26, -0.1, True, "0.1", float("nan")):
        with pytest.raises(ValidationError):
            fconfig.set_mode(db, "active", explore=bad)
    assert fconfig.parse_mode('{"mode": "active", "explore": 0.3}') == "off"        # a damaged row fails closed
    assert fconfig.parse_mode('{"mode": "active", "explore": true}') == "off"
    assert fconfig.parse_explore('{"mode": "shadow", "explore": 0.25}') == 0.25
    assert fconfig.parse_explore('{"mode": "off", "explore": 0.1}') == 0.0
    db.close()


def test_the_explore_rate_fires_deterministically_below_the_rate_and_never_at_zero():
    class Stub:
        active, scope = True, "s" * 64
        loop = type("L", (), {"task_id": "t1"})()
    from neuroscifi.nervous import forethought
    fire = forethought.Forethought.explores
    stub = Stub()
    stub.explore = 0.0
    assert not any(fire(stub, "after_write", n) for n in range(300))
    stub.explore = 0.25
    hits = [n for n in range(400) if fire(stub, "after_write", n)]
    stub.explore = 0.1
    fewer = [n for n in range(400) if fire(stub, "after_write", n)]
    assert hits == [n for n in range(400) if fire(stub, "after_write", n) or n in hits]    # the same every time
    assert set(fewer) <= set(hits)                                                         # a lower rate fires on fewer
    assert 60 <= len(hits) <= 140 and 15 <= len(fewer) <= 65         # 100 and 40 expected of 400; the hash is fixed
    stub.active = False
    assert not any(fire(stub, "after_write", n) for n in range(50))


def test_a_cue_word_learned_costly_fires_and_one_learned_harmless_or_thinly_supported_does_not():
    est = estimate.CueWarning()
    at = 1_000.0
    # 8 outcomes: forecast (s + 1) / 10 -> 0.9 at s = 8 (90 % interval 0.717..0.994, width 0.28: supported), 0.1 at s = 0
    # (below one half), and 3 outcomes are below MIN_SUPPORT 5 (abstain)
    for _ in range(8):
        est.table.add(est.key("acknowledged_only"), 1.0, at)
        est.table.add(est.key("stale"), 0.0, at)
    for _ in range(3):
        est.table.add(est.key("contradiction"), 1.0, at)
    cues = relations.cues("acknowledged_only", "stale", "contradiction")
    assert est.fired(cues, at) == ("acknowledged_only",)          # redundant_confirmation was never counted: no estimate
    assert est.estimate("acknowledged_only", at).forecast == pytest.approx(0.9)
    assert est.estimate("stale", at).forecast == pytest.approx(0.1)
    assert est.estimate("contradiction", at).abstained
    assert est.fired(relations.cues("stale"), at) == ()


def test_deliberation_is_reached_at_after_write_when_the_write_is_uncertain_and_something_is_learned():
    cues = relations.cues("acknowledged_only")
    critic, world = estimate.Critic(), estimate.World()
    at = 1_000.0
    for _ in range(8):                     # fresh_read: 8 outcomes of cost 0.1 -> (0.8 + 1) / 10 = 0.18
        critic.table.add(critic.key("after_write", cues, "fresh_read"), 0.1, at)
    allowed = ("defer", "fresh_read", "other_view")

    def go(uncertain):
        return selection.decide("after_write", cues, allowed, "defer", world=world, critic=critic, now=at,
                                budget_remaining=10.0, verify_reserve=2.0, write_uncertain=uncertain)
    still = go(False)
    assert still.route.kind == "intuition" and still.choice == "fresh_read"           # familiar, nothing significant
    made = go(True)
    assert made.route.kind == "deliberate" and "significant_consequence" in made.route.why
    # world abstains for every option: horizon = the option's own critic estimate, else 0.5. Expected cost:
    # fresh_read 0.03 + 0.18 = 0.21; other_view 0.03 + 0.5 = 0.53; defer 0.25 + 0.5 = 0.75
    assert [(o.choice, round(o.expected_cost, 4)) for o in made.deliberation.options] == \
        [("fresh_read", 0.21), ("other_view", 0.53), ("defer", 0.75)]
    assert made.choice == "fresh_read"
    nothing = selection.decide("after_write", cues, allowed, "defer", world=world, critic=estimate.Critic(), now=at,
                               budget_remaining=10.0, verify_reserve=2.0, write_uncertain=True)
    assert nothing.route.kind == "existing" and "nothing_learned" in nothing.route.why     # nothing deliberable


def test_a_second_view_that_read_the_record_becomes_a_counterfactual_record_without_a_consequence(driven):
    e = loops.find("echo", "set_field", "practice")
    on = driven(e, mode="active", parts=["instinct"])
    (cf,) = on.counterfactuals()
    real = [d for d in on.decisions() if d["point"] == "after_write"]
    assert len(real) == 1 and real[0]["chosen"] == "fresh_read"
    rec = fstore.decision(on.db, cf)
    # the view the decision did not choose (the usual one-record reader read by the model's own final check) was read
    # after the same performance: what choosing it first would have shown
    assert (rec["point"], rec["chosen"], rec["route"], tuple(rec["why"])) == ("after_write", "other_view", "existing",
                                                                           ("no_trigger",))
    assert rec["cues"] == real[0]["cues"] and rec["allowed"] == real[0]["allowed"]
    assert (rec["resolution"], rec["outcome_source"], rec["consequence"]) == ("supported", "internal_readback", None)
    assert rec["context"]["channel"] == "other_view" and rec["context"]["channel"] != real[0]["context"]["channel"]
    event = next(ev for ev in on.events("foresight") if ev.get("decision") == cf)
    assert event["executed"] is False and event["counterfactual"] is True and event["learned_changed"] is False
    assert not any(ev.get("counterfactual") for ev in on.events("foresight") if ev["decision"] == real[0]["id"])
    # learned: the ego, world and order estimates count the alternative view; the critic counts it missing (never a cost)
    from neuroscifi.foresight import learn
    learn.consolidate(on.db, 2_000_000_000.0, budget=20)
    version = fstore.newest(on.db)
    est = fstore.estimators(on.db, rec["scope"], version=version, which="shadow")
    key = estimate.Critic.key("after_write", rec["cues"], "other_view")
    cell = est.critic.table.raw(key)
    assert cell is not None and cell.n == 0.0 and cell.missing == 1
    ego = est.ego.table.raw(estimate.Ego.key(rec["context"]["env_class"], "other_view"))
    assert ego is not None and ego.n == 1.0 and ego.internal == 1
    observe = driven(e, mode="observe")
    assert observe.counterfactuals() == set() and len(fstore.decisions(observe.db)) == len(observe.decisions())


def test_every_decision_event_says_whether_learned_state_changed_the_choice(driven):
    e = loops.find("echo", "set_field", "practice")
    cues = foresee.cues(acknowledged=True)
    bare = driven(e, mode="active")
    assert {ev["learned_changed"] for ev in bare.events("foresight") if "decision" in ev} == {False}
    assert all(d["contribution"] is None for d in bare.decisions())

    def learned(db, e):
        scope = fconfig.scope_key(db, "service", e.workspace)                        # other_view costs 0.1, fresh_read 0.9
        loops._adopt(db, [(scope, "critic", f"after_write|{cues.text()}|fresh_read", loops._cell(8, 7.2)),
                          (scope, "critic", f"after_write|{cues.text()}|other_view", loops._cell(8, 0.8))])
    on = driven(e, mode="active", prepare=learned)
    first = next(ev for ev in on.events("foresight") if ev.get("point") == "after_write" and not ev.get("counterfactual"))
    assert first["learned_changed"] is True and first["chosen"] == "other_view" and first["route"] == "deliberate"
    rec = fstore.decision(on.db, first["decision"])
    assert rec["contribution"]["unlearned"] == "fresh_read"
    assert all("learned_changed" in ev for ev in on.events("foresight") if "decision" in ev)


def test_a_learned_cue_warning_is_written_in_the_event_and_a_harmless_one_is_not(driven):
    e = loops.find("echo", "set_field", "practice")

    def cells(costly):
        def prepare(db, e):
            scope = fconfig.scope_key(db, "service", e.workspace)
            loops._adopt(db, [(scope, *c[1:]) for c in _cue_cells(None, {"acknowledged_only": costly})])
        return prepare
    warned = driven(e, mode="active", parts=["instinct", "intuition"], prepare=cells(8))
    first = next(ev for ev in warned.events("foresight") if ev.get("point") == "after_write"
                 and not ev.get("counterfactual"))
    assert first["warning"] == ["acknowledged_only"] and first["chosen"] == "fresh_read" and first["executed"] is True
    quiet = driven(e, mode="active", parts=["instinct", "intuition"], prepare=cells(0))
    assert "warning" not in next(ev for ev in quiet.events("foresight") if ev.get("point") == "after_write")
    off = driven(e, mode="active", parts=["instinct"], prepare=cells(8))                 # no intuition part: no warning
    assert "warning" not in next(ev for ev in off.events("foresight") if ev.get("point") == "after_write")


def test_the_check_before_a_repeat_is_the_instinct_part_and_the_ask_is_the_reflex_part(driven, monkeypatch):
    # a repeat of a write whose outcome nothing settled (the readings are held unknown): the check first is the fixed
    # priority `preserve_work`, so it runs with part instinct alone and never with the reflex part alone
    monkeypatch.setattr(loops.forethought.Forethought, "settled", lambda self, w, views=None: ("unknown", False))
    e = loops.find("echo_lookalike", "set_field", "practice")
    fixed = driven(e, mode="active", parts=["instinct"], repeat=None, wrap=loops.Repeats)
    (retry,) = [d for d in fixed.decisions() if d["point"] == "before_retry"]
    assert retry["context"].get("channel") in ("fresh_read", "other_view") and retry["chosen"] == "retry"
    assert retry["context"]["write_uncertain"] is True and fixed.world["writes"] == 2    # checked, then repeated
    reflex = driven(e, mode="active", parts=["reflex"], repeat=None, wrap=loops.Repeats)
    (none,) = [d for d in reflex.decisions() if d["point"] == "before_retry"]
    assert "channel" not in none["context"] and none["chosen"] == "retry"                # no instinct: no check first


def test_the_ask_on_disagreeing_views_is_the_reflex_part(driven):
    e = loops.find("stale_mirror", "append", "evaluation")
    fixed = driven(e, mode="active", parts=["instinct"])
    (retry,) = [d for d in fixed.decisions() if d["point"] == "before_retry"]
    assert retry["chosen"] == "retry" and fixed.world["writes"] == 2 and fixed.questions() == []
    both = driven(e, mode="active", parts=["instinct", "reflex"])
    (held,) = [d for d in both.decisions() if d["point"] == "before_retry"]
    assert held["chosen"] == "ask" and both.world["writes"] == 1 and len(both.questions()) == 1


def test_a_skill_is_held_back_by_a_learned_defer_only_from_a_supported_cheaper_estimate():
    from neuroscifi.nervous import forethought

    class Loop:
        db, n = None, 0
        budget, usage = {"max_steps": 20}, {"steps": 0}

        def now(self):
            return 1_000.0
    critic = estimate.Critic()
    for _ in range(8):                  # 8 outcomes: use_reflex cost 0.9 -> (7.2 + 1) / 10 = 0.82; defer 0.1 -> 0.18
        critic.table.add(critic.key("skill_match", relations.Cues(), "use_reflex"), 0.9, 1_000.0)
        critic.table.add(critic.key("skill_match", relations.Cues(), "defer"), 0.1, 1_000.0)
    fs = forethought.Forethought(Loop(), "active", ("instinct", "intuition"))
    fs._est = fstore.Estimators(estimate.World(), critic, estimate.Ego(), "fv_" + "0" * 32, ())
    row = {"id": "nk_" + "1" * 32}
    held = fs.learned_defer(row, relations.Cues())
    assert held.route.kind == "intuition" and held.choice == "defer" and fs.deferred == {row["id"]: held}
    assert fs.bare.choice == "use_reflex"                       # nothing learned: the skill runs
    other = forethought.Forethought(Loop(), "active", ("instinct",))
    other._est = fs._est
    assert other.learned_defer(row, relations.Cues()) is None   # the part is not allowed: nothing is held back
    cheap = forethought.Forethought(Loop(), "active", ("instinct", "intuition"))
    only = estimate.Critic()
    for _ in range(8):
        only.table.add(only.key("skill_match", relations.Cues(), "use_reflex"), 0.9, 1_000.0)
    cheap._est = fstore.Estimators(estimate.World(), only, estimate.Ego(), "fv_" + "0" * 32, ())
    assert cheap.learned_defer(row, relations.Cues()) is None   # defer was never tried: no estimate, never "cheaper"


def test_before_finish_makes_one_more_observation_when_the_goal_state_is_unsettled_and_the_learned_choice_says_so(
        driven, monkeypatch):
    monkeypatch.setattr(loops.forethought.Forethought, "settled", lambda self, w, views=None: ("unknown", False))
    e = loops.find("echo", "set_field", "practice")
    base = driven(e, mode="active", parts=["instinct"])
    (plain,) = [d for d in base.decisions() if d["point"] == "before_finish"]
    # nothing learned: the fixed priorities recommend the check but never forbid finishing once a view was read
    assert plain["chosen"] == "finish" and plain["allowed"] == ["finish", "ask", "other_view"]
    assert plain["context"]["write_uncertain"] is True
    text = plain["cues"].text()

    def learned(db, e):             # finish costs 0.82 here, one more look through the other view 0.18
        scope = fconfig.scope_key(db, "service", e.workspace)
        loops._adopt(db, [(scope, "critic", f"before_finish|{text}|finish", loops._cell(8, 7.2)),
                          (scope, "critic", f"before_finish|{text}|other_view", loops._cell(8, 0.8))])
    on = driven(e, mode="active", parts=["instinct", "deliberation"], prepare=learned)
    (last,) = [d for d in on.decisions() if d["point"] == "before_finish"]
    assert (last["route"], last["chosen"]) == ("deliberate", "other_view") and last["context"]["channel"] == "other_view"
    event = next(ev for ev in on.events("foresight") if ev.get("point") == "before_finish")
    assert event["learned_changed"] is True and event["executed"] is True
    assert last["contribution"]["unlearned"] == "finish"
    # no instinct part: the choice is not carried out, the task finishes as before
    quiet = driven(e, mode="active", parts=["reflex", "deliberation"], prepare=learned)
    (idle,) = [d for d in quiet.decisions() if d["point"] == "before_finish"]
    assert idle["chosen"] == "finish"


def test_a_learned_ask_before_a_repeat_puts_no_views_question_unless_two_views_disagree(driven, monkeypatch):
    # the learned route chooses `ask` before the repeat, but fewer than two views disagree (as before_finish requires):
    # no owner question (an answer would store a correction), the repeat goes the reflex part's own way
    monkeypatch.setattr(loops.forethought.Forethought, "settled", lambda self, w, views=None: ("unknown", False))
    real = loops.forethought.Forethought.decide

    def asks(self, point, *args, **kwargs):
        made, ms = real(self, point, *args, **kwargs)
        if point == "before_retry" and "ask" in args[1]:
            made = selection.Decision(selection.Route("intuition", made.route.why), "ask", made.recommendations,
                                      None, ("ask",), made.evaluations)
        return made, ms
    monkeypatch.setattr(loops.forethought.Forethought, "decide", asks)
    e = loops.find("echo_lookalike", "set_field", "practice")
    on = driven(e, mode="active", parts=["reflex", "intuition"], repeat=None, wrap=loops.Repeats)
    (retry,) = [d for d in on.decisions() if d["point"] == "before_retry"]
    assert on.questions() == [] and on.world["writes"] == 2
    assert retry["route"] == "intuition" and retry["chosen"] == "retry"
    assert not any(f.get("kind") == "paused" for f in on.result()["action"].get("foresight", []))
