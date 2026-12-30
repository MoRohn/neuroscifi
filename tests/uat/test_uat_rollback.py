"""Wave 2, lane U (directive §12, area 20 "rollback and state restoration"): for every switch Wave 1 added, turning it
off restores the behaviour before it on the NEXT call, in the same process and on the same connection (no restart),
without changing any data; what it wrote while on stays readable, forgettable and restorable.

Each test: the behaviour with the switch off (the reference), on (it must differ: the switch is not vacuous), off
again (it must equal the reference), and the rows written while on counted before and after turning it off. Switches
are changed the way the owner changes them (store.set_config / webcortex state.set_config / voice config.update).
The numeric parameters Wave 1 added (imagine_max_seconds, imagine_max_bytes, recheck_per_tick, recheck_daily,
reflection_interval_days, the broadcast threshold) are bounds, not switches, and are not part of this file."""
from contextlib import closing
import json
import random
import time

import pytest

from neuroscifi import background, broadcast, internal_state
from neuroscifi.acceptance.cognition import infovalue, knowledge as kworld
from neuroscifi.instance import checkpoints, evidence, executive, store
from neuroscifi.instance.errors import InstanceError
from neuroscifi.resources import monitor, policy
from neuroscifi.webcortex import autonomy, curiosity, reflection, scenarios, state, strategies

T0 = 1_800_000_000.0
DAY = 86_400.0
GIB = 1024 ** 3


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, T0)
    yield db, path
    db.close()


def world(db):
    w = kworld._World.__new__(kworld._World)
    w.db, w.n, w.rng = db, 0, random.Random("uat-rollback")
    return w


def cycle(set_on, set_off, probe):
    """(off, on, off again) of a probe around the owner's switch."""
    set_off()
    reference = probe()
    set_on()
    on = probe()
    set_off()
    again = probe()
    return reference, on, again


def instance_switch(db, name, on, off=False):
    return (lambda: store.set_config(db, {name: on}, time.time()), lambda: store.set_config(db, {name: off}, time.time()))


def web_switch(db, name, on=True, off=False):
    return (lambda: state.set_config(db, {name: on}, T0), lambda: state.set_config(db, {name: off}, T0))


def assert_rolls_back(reference, on, again):
    assert on != reference, "the switch changed nothing here: this check would prove nothing"
    assert again == reference, (reference, again)


def readable_forgettable_restorable(db, path, tmp_path, count, forget):
    """What a switch wrote: still read (count > 0) with the switch off; a checkpoint restored to a new file holds it;
    the owner's forget removes it; the same checkpoint restored again does not bring it back."""
    held = count(db)
    assert held > 0
    made = checkpoints.create(db, path, tmp_path / "checkpoints", time.time())
    copy = tmp_path / "restored.sqlite"
    checkpoints.restore(db, made["id"], copy, time.time())
    with closing(store.connect(copy)) as restored:
        assert count(restored) == held
    forget(db)
    assert count(db) < held
    again = tmp_path / "restored-after-forget.sqlite"
    checkpoints.restore(db, made["id"], again, time.time())
    with closing(store.connect(again)) as restored:
        assert count(restored) == count(db)


# ---- instance switches -------------------------------------------------------------------------------------------

def test_internal_state_history(individual):
    db, path = individual
    on, off = instance_switch(db, "internal_state_history", True)
    lines = []

    def probe():
        recorded = internal_state.record(str(path), now=time.time()) is not None
        lines.append(len(internal_state.history(str(path), now=time.time() + 1)))
        return recorded
    assert_rolls_back(*cycle(on, off, probe))
    assert lines[-1] == lines[-2] and lines[-1] > 0     # the samples written while on are still read, none removed


def _falling_history(path, now):
    from contextlib import contextmanager

    @contextmanager
    def memory(avail):
        original = monitor.memory
        monitor.memory = lambda *a, **k: {"total_bytes": 128 * GIB, "available_bytes": avail * GIB,
                                          "swap_total_bytes": 0, "swap_free_bytes": 0, "psi": None}
        monitor.clear_cache()
        try:
            yield
        finally:
            monitor.memory = original
            monitor.clear_cache()
    for k, avail in enumerate((40, 36, 32, 28, 24, 21)):
        with memory(avail):
            internal_state.record(str(path), now=now - (5 - k) * 30.0)
    return memory


def test_predictive_regulation(individual, monkeypatch):
    db, path = individual
    now = time.time()
    memory = _falling_history(path, now)
    on, off = instance_switch(db, "predictive_regulation", True)

    def probe():
        with memory(21):
            return policy.background_gate(str(path))["why"]
    reference, on_, again = cycle(on, off, probe)
    assert on_ == "forecast" and reference is None
    assert_rolls_back(reference, on_, again)


def _epoch(db):
    rng = random.Random("uat-epoch")
    evidence.start_epoch(db, "e", T0)
    for i in range(24):
        action = rng.randint(0, 1)
        evidence.observe(db, {"id": f"r-{i}", "epoch": "e", "channel": "reference" if i < 12 else "word",
                              "root": f"ref-{i % 3}" if i < 12 else "p", "action": action,
                              "bit": (i % 2) ^ action if i >= 12 else action, "provenance": "simulated",
                              "actor": "simulator"}, T0 + i)


def test_executive_rule(individual):
    db, _ = individual
    _epoch(db)
    on, off = instance_switch(db, "executive_rule", "information-v1", "rules-v1")
    assert_rolls_back(*cycle(on, off, lambda: executive.decide(db, "e", T0 + 100)))


def test_decision_information(individual):
    db, _ = individual
    _epoch(db)
    on, off = instance_switch(db, "decision_information", True)
    reference, on_, again = cycle(on, off, lambda: executive.decide(db, "e", T0 + 100))
    assert "processing" in on_ and "processing" not in reference
    assert {k: v for k, v in on_.items() if k not in ("processing", "information")} == reference  # display only
    assert_rolls_back(reference, on_, again)


@pytest.mark.parametrize("name,call", [
    ("imagine_what_if", lambda db: __import__("neuroscifi.instance.imagine", fromlist=["x"]).what_if(
        db, "e", flip=["r-12"], detect=False)),
    ("imagine_retrospect", lambda db: __import__("neuroscifi.instance.imagine", fromlist=["x"]).retrospect(
        db, "e", "partner:p")),
    ("imagine_forecast", lambda db: __import__("neuroscifi.instance.forecast", fromlist=["x"]).forecast(
        db, "1", {}, 1)),
])
def test_imagination_commands(individual, name, call):
    """On, the command answers (or refuses for a reason of its own: no graph to forecast from); off, it refuses with
    the switch's own reason; on again is not needed: off equals off."""
    db, _ = individual
    _epoch(db)
    on, off = instance_switch(db, name, True)

    def probe():
        try:
            call(db)
            return "answered"
        except InstanceError as error:
            return "off" if name in str(error) else "refused for another reason"
    reference, on_, again = cycle(on, off, probe)
    assert reference == "off" and on_ != "off"
    assert_rolls_back(reference, on_, again)


def test_imagine_scenarios(individual):
    db, _ = individual
    on, off = instance_switch(db, "imagine_scenarios", True)
    assert_rolls_back(*cycle(on, off, lambda: scenarios.tick(db, T0 + 10) is None))


def test_broadcast(individual):
    """Off delivers a finding at once; on holds a low-salience one back; off again delivers. The decisions written
    while on stay in the log."""
    db, _ = individual
    on, off = instance_switch(db, "broadcast", "on", "off")
    n = iter(range(100))

    def probe():
        delivered = []
        with store.write(db):
            out = broadcast.offer(db, "autonomy.finding", now=T0 + 1, signals={"new_verified": 0},
                                  scope=f"uat:{next(n)}", task_id=None, deliver=lambda: delivered.append(1) or 7,
                                  salience=0.0, salience_inputs={})
        return out["outcome"], bool(delivered)
    reference, on_, again = cycle(on, off, probe)
    assert reference[1] is True and on_[1] is False
    assert_rolls_back(reference, on_, again)
    assert broadcast.log(db, limit=10)


# ---- Web Cortex switches -----------------------------------------------------------------------------------------

def _web_world(db):
    spec = {"name": "uat rollback", "budget": 3, "step_hours": 30.0,
            "subjects": ({"id": "static", "kind": "noise"},
                         {"id": "harbour", "kind": "stale", "prior": 0.7, "reliability": 0.95, "age_days": 120.0},
                         {"id": "lantern", "kind": "gap", "prior": 0.6, "reliability": 0.9})}
    w = infovalue._Web(spec, 3, db)
    autonomy.enable(db, w.now)
    return w.now + DAY


def test_salience_record(individual):
    db, _ = individual
    now = _web_world(db)
    on, off = web_switch(db, "salience_record")

    def probe():
        out = autonomy.admission(db, now, path="tick")
        return [sorted(c) for c in out["chosen"] + out["refused"]], [c["key"] for c in out["chosen"]]
    reference, on_, again = cycle(on, off, probe)
    assert on_[1] == reference[1]                          # the record never changes what is admitted
    assert_rolls_back(reference, on_, again)


def test_curiosity_learning_progress(individual):
    db, _ = individual
    now = _web_world(db)
    on, off = web_switch(db, "curiosity_learning_progress")
    assert_rolls_back(*cycle(on, off, lambda: json.dumps(curiosity.rank(db, now, limit=10), sort_keys=True,
                                                         default=str)))


def test_premise_recheck_and_its_records(individual, tmp_path):
    db, path = individual
    w = world(db)
    on, off = web_switch(db, "premise_recheck")
    n = iter(range(100))

    def probe():
        before = db.execute("SELECT count(*) FROM web_premises").fetchone()[0]
        sid = f"subject{next(n)}"
        w._consolidate([w._agree(sid, 1, T0)], T0, sid=sid)
        return db.execute("SELECT count(*) FROM web_premises").fetchone()[0] - before
    reference, on_, again = cycle(on, off, probe)
    assert reference == 0 and on_ > 0
    assert_rolls_back(reference, on_, again)
    kid = db.execute("SELECT dependent_id FROM web_premises WHERE dependent_kind='knowledge' LIMIT 1").fetchone()[0]
    readable_forgettable_restorable(
        db, path, tmp_path, lambda d: d.execute("SELECT count(*) FROM web_premises WHERE dependent_kind='knowledge' "
                                                "AND dependent_id=?", (kid,)).fetchone()[0],
        lambda d: __import__("neuroscifi.instance.governance", fromlist=["x"]).forget_knowledge(d, kid, time.time()))


def test_hypothesis_fields(individual):
    db, _ = individual
    w = world(db)
    on, off = web_switch(db, "hypothesis_fields")
    n = iter(range(100))

    def probe():
        before = db.execute("SELECT count(*) FROM web_hypotheses").fetchone()[0]
        w._noise(f"gauge{next(n)}", T0)
        opened = db.execute("SELECT count(*) FROM web_hypotheses").fetchone()[0] - before
        details = db.execute("SELECT count(*) FROM web_hypothesis_details WHERE hypothesis_id IN (SELECT id FROM "
                             "web_hypotheses ORDER BY id DESC LIMIT ?)", (opened,)).fetchone()[0]
        return opened > 0, details
    reference, on_, again = cycle(on, off, probe)
    assert reference == (True, 0) and on_[1] > 0
    assert_rolls_back(reference, on_, again)
    assert db.execute("SELECT count(*) FROM web_hypothesis_details").fetchone()[0] == on_[1]   # kept, readable


def _old_item(db):
    from neuroscifi.acceptance.cognition import adversarial
    return adversarial._k_item(db, T0 - 30 * DAY)["provisional"][0]


def test_idle_recheck(individual):
    db, _ = individual
    _old_item(db)
    autonomy.enable(db, T0)
    state.set_config(db, {"autonomous": True}, T0)
    on, off = web_switch(db, "idle_recheck")
    hour = iter(range(1000))

    def probe():
        return len(recheck_run(db, T0 + next(hour) * DAY)["submitted"])
    reference, on_, again = cycle(on, off, probe)
    assert reference == 0 and on_ == 1
    assert_rolls_back(reference, on_, again)


def test_recheck_order(individual):
    """Wave 3 lane R (ADR-060): another order of the re-check's pool, and back to lane K's order."""
    from neuroscifi.webcortex import recheck
    db, _ = individual
    old = _old_item(db)
    from neuroscifi.acceptance.cognition import adversarial
    newer = adversarial._k_item(db, T0 - 2 * DAY, hosts=("k3.example", "k4.example"))
    with store.write(db):       # the newer item was looked at yesterday: the rotation puts the older one first
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) VALUES("
                   "'rollback-look', 'Orbix', 'fact_verification', 'completed', ?, ?, ?)",
                   (f"refresh:{(newer['provisional'] or newer['strengthened'] or [old])[0]}", T0 - DAY, T0 - DAY))
    on, off = web_switch(db, "recheck_order", on="rotation", off="staleness")

    def probe():
        return [(c["knowledge_id"], c["value"]) for c in recheck.rank(db, T0)]
    reference, on_, again = cycle(on, off, probe)
    assert_rolls_back(reference, on_, again)


def recheck_run(db, now):
    from neuroscifi.webcortex import recheck
    return recheck.run(db, now)


def test_reflection_and_its_records(individual, tmp_path):
    """The reflection written while on names the item verified in its period; forgetting the item drops those lines
    (reflection.purge, called by the forget), and a restore replays the forget."""
    from neuroscifi.acceptance.cognition import adversarial
    from neuroscifi.instance import governance
    db, path = individual
    kid = adversarial._k_item(db, T0 + 5 * DAY)["provisional"][0]
    on, off = web_switch(db, "reflection")
    day = iter(range(100))
    assert_rolls_back(*cycle(on, off, lambda: reflection.scheduled(db, T0 + next(day) * 8 * DAY) is None))

    def naming(d):
        return sum(1 for (rep,) in d.execute("SELECT report FROM web_reflections") for s in reflection.SECTIONS
                   for line in json.loads(rep).get(s) or [] if ["knowledge", str(kid)] in line.get("refs", []))
    readable_forgettable_restorable(db, path, tmp_path, naming,
                                    lambda d: governance.forget_knowledge(d, kid, time.time()))


def test_reflection_model_summary(individual):
    db, _ = individual
    _old_item(db)

    class Gateway:
        def guard(self):
            return "local"

        def chat(self, messages, **kw):
            return type("Reply", (), {"text": "A short phrasing of the report.", "model": "uat"})()
    on, off = web_switch(db, "reflection_model_summary")
    day = iter(range(100))
    assert_rolls_back(*cycle(on, off, lambda: "summary" in reflection.reflect(
        db, T0 + next(day) * DAY, since=T0 - 40 * DAY, gateway=Gateway())))


def test_strategy_selection_off_closes_the_gate(individual):
    """`off` stops ranking on the next call even after a promotion was retained; the ledger stays as it was (it is
    append-only by design: migration 18's triggers refuse a change)."""
    db, _ = individual
    strategies.record(db, capability=strategies.CAPABILITY, level=3, change="uat: a staged promotion",
                      evidence={"run": "uat"}, generalisation={}, regressions={}, cost={}, reproducibility={},
                      decision="retain", decided_by="owner", now=T0)
    rows = len(strategies.ledger(db))
    on, off = web_switch(db, "strategy_selection", "gate", "off")
    assert_rolls_back(*cycle(on, off, lambda: strategies.active(db)))
    assert len(strategies.ledger(db)) == rows


def test_pocket_recent(individual):
    from neuroscifi import self_description
    from neuroscifi.webcortex import orchestrator
    db, path = individual
    prepared = orchestrator.prepare(db, "What is the latest zephyr release?", T0, mode="quick_lookup",
                                    origin="console")
    with store.write(db):
        orchestrator.insert(db, prepared, T0)
    on, off = web_switch(db, "pocket_recent")

    def probe():
        record = self_description.build(db, path, T0 + 1, scope="family", family="f" * 16)
        return json.dumps((record.get("recent") or {}).get("value"), sort_keys=True, default=str)
    assert_rolls_back(*cycle(on, off, probe))


def test_quiet_holds_and_releases_without_a_restart(individual):
    """Wave 0's switch over all of them (ADR-050), as the same check: on holds a background activity on the next
    call, off releases it on the next call."""
    db, _ = individual
    on, off = instance_switch(db, "quiet", True)
    assert_rolls_back(*cycle(on, off, lambda: background.allowed(db, "tick.curiosity")[0]))


def test_hypothesis_abandon(individual):
    """A derived hypothesis whose every prediction expired inconclusive with nothing observed: abandoned by the rule
    (evolution.abandon_if_unsupported) only while the switch is on; a new such hypothesis for each call."""
    from neuroscifi.webcortex import evolution
    db, _ = individual
    w = world(db)
    on, off = web_switch(db, "hypothesis_abandon")
    n = iter(range(100))

    def probe():
        w._noise(f"meter{next(n)}", T0)
        hid = db.execute("SELECT max(id) FROM web_hypotheses WHERE status='open' AND origin<>'owner'").fetchone()[0]
        with store.write(db):          # staged: its predictions expired with nothing observed
            staged = db.execute("UPDATE web_predictions SET outcome='inconclusive', detail='{}' WHERE "
                                "hypothesis_id=?", (hid,)).rowcount
            return staged > 0, evolution.abandon_if_unsupported(db, hid, T0 + DAY)
    reference, on_, again = cycle(on, off, probe)
    assert reference == (True, False) and on_ == (True, True)
    assert_rolls_back(reference, on_, again)
    assert db.execute("SELECT count(*) FROM web_hypotheses WHERE status='abandoned'").fetchone()[0] == 1  # kept


# ---- Wave 2 lane L's switches (ADR-056), added by lane X -------------------------------------------------------

# two knowledge items whose orders disagree: A has the greater information gain (admission's priority order), B the
# greater salience (accepted, held with little confidence); as tests/webcortex/test_integration_arbitration.py
_A = (1, "ostra basin area", "The Ostra basin covers 9,400 square kilometres of lowland.", 0.5)
_B = (2, "varnel river length", "The Varnel River is 412 kilometres long and drains the Ostra basin.", 0.3)


def _two_subjects(db, monkeypatch, *rows):
    with store.write(db):
        for (kid, key, statement, _), status, confidence in ((_A, "provisional", 0.9), (_B, "accepted", 0.2)):
            db.execute("INSERT INTO web_knowledge(id,key,version,statement,status,confidence,uncertainty,"
                       "freshness_class,first_verified_at,last_verified_at,created_at,updated_at) "
                       "VALUES(?,?,1,?,?,?,0.2,'stable',1,1,1,1)", (kid, key, statement, status, confidence))
    ranked = [{"excluded": False, "kind": "stale", "mode": "fact_verification", "reason": "stale", "info_gain": gain,
               "target": {"knowledge_id": kid, "key": key, "statement": statement}}
              for kid, key, statement, gain in (rows or (_A, _B))]
    monkeypatch.setattr(curiosity, "rank", lambda db, now, limit=10: ranked)
    autonomy.enable(db, T0)
    autonomy.set_policy(db, {"idle_interval": 0.0}, T0)
    state.set_config(db, {"autonomous": True}, T0)


def _forget_task(task_id):
    from neuroscifi.instance import governance
    return lambda d: governance.forget_research(d, task_id, time.time())


def test_salience_attention_and_its_records(individual, tmp_path, monkeypatch):
    """Off: admission's own (priority) order; on: the more salient first; off again: the priority order on the next
    call. The idle investigation queued while on keeps its decision event (taken in salience order): readable with
    the switch off, in a restored checkpoint, removed by forgetting the task, not brought back by a restore."""
    from neuroscifi.webcortex import predictions
    db, path = individual
    _two_subjects(db, monkeypatch)
    monkeypatch.setattr(predictions, "check_due", lambda *a, **k: [])
    on, off = web_switch(db, "salience_attention")
    assert_rolls_back(*cycle(on, off, lambda: [c["key"] for c in autonomy.admission(db, T0, path="idle",
                                                                                     limit=10)["chosen"]]))
    on()
    done = autonomy.idle(db, T0)
    off()
    assert done["action"] == "queued"

    def count(d):
        return d.execute("SELECT count(*) FROM web_events WHERE task_id=? AND kind='decision' AND "
                         "json_extract(detail,'$.autonomy.admission.order')='salience'",
                         (done["task_id"],)).fetchone()[0]
    readable_forgettable_restorable(db, path, tmp_path, count, _forget_task(done["task_id"]))


def test_arbitration_record_and_its_records(individual, tmp_path, monkeypatch):
    """A due refresh and the timer's curiosity want one subject in one pass. Off: no record; on: a decision event on
    the refresh's task names curiosity as the loser; off again: none, on the next pass, and the same launches each
    time. The record written while on is readable with the switch off, in a restored checkpoint, removed by
    forgetting the winner's task, not brought back by a restore."""
    from neuroscifi.webcortex import orchestrator, predictions, scheduler
    db, path = individual
    _two_subjects(db, monkeypatch, _A)
    prepared = orchestrator.prepare(db, _A[2], T0, mode="fact_verification", origin=f"refresh:{_A[0]}")
    with store.write(db):
        winner = orchestrator.insert(db, prepared, T0)
    refresh = [{"prediction_id": 1, "action": "refresh_submitted", "task_id": winner, "knowledge_id": _A[0]}]
    monkeypatch.setattr(predictions, "check_due", lambda *a, **k: refresh)
    on, off = web_switch(db, "arbitration_record")
    tick = iter(range(1, 100))

    def probe():
        report = scheduler.tick(db, T0 + next(tick), None, queue=True)
        return report["queued"], [a["loser"] for a in report.get("arbitration", [])]
    reference, on_, again = cycle(on, off, probe)
    assert reference[1] == [] and on_[1] == ["curiosity"] and reference[0] == on_[0]   # a record only
    assert_rolls_back(reference, on_, again)

    def count(d):
        return d.execute("SELECT count(*) FROM web_events WHERE task_id=? AND kind='decision' AND "
                         "json_extract(detail,'$.arbitration') IS NOT NULL", (winner,)).fetchone()[0]
    readable_forgettable_restorable(db, path, tmp_path, count, _forget_task(winner))


# ---- the research run's switches (lane C, ADR-054): through the worker, offline ---------------------------------

_SAID = ("The Zephyr compiler version 4.2.0 was released on 17 November 2026 by the Zephyr project team.",
         "Zephyr compiler 4.2.0 came out on 17 November 2026 after a long beta.",
         "On 17 November 2026 the Zephyr project shipped version 4.2.0 of its compiler.",
         "Version 4.2.0 of the Zephyr compiler, released 17 November 2026, adds faster builds.",
         "We tested the Zephyr compiler version 4.2.0, released on 17 November 2026, on three boards.",
         "The latest Zephyr compiler is version 4.2.0, published 17 November 2026.",
         "Zephyr's compiler reached version 4.2.0 on 17 November 2026.",
         "Developers can now download the Zephyr compiler version 4.2.0, out since 17 November 2026.")
MANY = {f"site{i}.example": (f"Zephyr compiler 4.2 report {i}", text) for i, text in enumerate(_SAID)}
ONE = {"lone.example": ("A Zephyr compiler benchmark", "The Zephyr compiler 4.2.0 cut build times by 30 percent in "
                                                       "one benchmark on three boards.")}
VERSION_QUESTIONS = ("What is the latest version of the Zephyr compiler?",
                     "Which Zephyr compiler version is the newest?", "What is the current Zephyr compiler release?")
BUILD_QUESTIONS = ("How much did the Zephyr compiler 4.2.0 cut build times?",
                   "By how much did Zephyr compiler 4.2.0 reduce build times?",
                   "What build time cut did the Zephyr compiler 4.2.0 give?")


def _web(pages):
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from neuroscifi.webcortex.providers.corpus import CorpusProvider
    from test_pocket_research import html
    w = FixtureWeb().start()
    for host, (title, text) in pages.items():
        w.add(host, "/zephyr", html(title, "2026-11-18T10:00:00Z", [text, "More about the compiler."]))
    provider = CorpusProvider([{"url": f"http://{host}/zephyr", "title": title, "snippet": text[:160]}
                               for host, (title, text) in pages.items()])
    return w, provider


def _research(path, web, provider, objective, mode="quick_lookup"):
    from neuroscifi.webcortex import orchestrator, scheduler
    with closing(store.connect(path)) as db:
        tid = orchestrator.submit(db, objective, time.time(), mode=mode, origin="console")["id"]
    scheduler.work(path, once=True, max_tasks=1, fixture=web, providers=[provider])
    with closing(store.connect(path)) as db:
        task = orchestrator.get(db, tid)
        events = [json.loads(d) for (d,) in db.execute("SELECT detail FROM web_events WHERE task_id=? AND "
                                                       "kind='decision'", (tid,))]
    return task, events


@pytest.mark.parametrize("name,pages,questions,probe", [
    ("answer_monitoring", MANY, VERSION_QUESTIONS, lambda task, events: "monitoring" in (task["result"] or {})),
    ("verification_escalation", MANY, VERSION_QUESTIONS,
     lambda task, events: "escalating" in (task.get("stages_done") or [])),
    ("adaptive_depth", MANY, VERSION_QUESTIONS, lambda task, events: (
        any("adaptive_depth" in e for e in events), (task["result"] or {}).get("usage", {}).get("pages"))),
    ("selective_answering", ONE, BUILD_QUESTIONS,
     lambda task, events: ((task["result"] or {}).get("monitoring") or {}).get("decision")),
])
def test_research_run_switches(tmp_path, name, pages, questions, probe):
    """A new question for each call (a repeated one could be answered from memory); the switch is read by the run."""
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, time.time())
    web, provider = _web(pages)
    asked = iter(questions)

    def switch(value):
        with closing(store.connect(path)) as db:
            state.set_config(db, {name: value}, time.time())
    try:
        result = cycle(lambda: switch(True), lambda: switch(False),
                       lambda: probe(*_research(path, web, provider, next(asked),
                                                mode="deep_research" if name == "adaptive_depth" else "quick_lookup")))
    finally:
        web.stop()
    assert_rolls_back(*result)


# ---- voice switches ----------------------------------------------------------------------------------------------

@pytest.fixture
def hub(tmp_path):
    from neuroscifi.voice import state as vstate
    from neuroscifi.voice.hub import VoiceHub
    from voice.conftest import FakeEngines
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, time.time())
    FakeEngines.instance = None
    vstate.reset()
    h = VoiceHub(path, engines_factory=FakeEngines)
    h.fake = FakeEngines({})
    h.path = path
    yield h
    for s in list(h.sessions.values()):
        h._end(s, "test")
    h.close()
    vstate.reset()


def _voice(hub, name):
    from neuroscifi.voice import config as vconfig

    def switch(value):
        with closing(store.connect(hub.path)) as db:
            vconfig.update(db, {name: value})
    return lambda: switch(True), lambda: switch(False)


def _replies(hub, sid):
    from voice.conftest import OWNER
    return [e for e in hub.events(sid, OWNER, 0, wait=0.1)["events"] if e["type"] == "reply"]


def test_voice_status_questions(hub):
    from voice.conftest import OWNER, wait_for
    sid = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]

    def probe():
        before = len(_replies(hub, sid))
        hub.text(sid, OWNER, "What are you working on?")
        return wait_for(lambda: _replies(hub, sid)[before:])[0]["reply"]["intent"]
    on, off = _voice(hub, "status_questions")
    reference, on_, again = cycle(on, off, probe)
    assert reference == "research" and on_ == "self_status"
    assert_rolls_back(reference, on_, again)


def test_voice_resume_follow(hub):
    from neuroscifi.voice import transcripts as tx
    from voice.conftest import OWNER, wait_for
    sid = hub.start(OWNER, "console:dev1234", "Console", "text_only")["session"]
    n = iter(range(10))

    def probe():
        with closing(store.connect(hub.path)) as db:
            tx.update_session(db, sid, time.time(), context={"follow_task_id": None})
        before = len(_replies(hub, sid))
        hub.text(sid, OWNER, f"Research the Zephyr compiler release number {next(n)}")
        wait_for(lambda: [e for e in _replies(hub, sid)[before:] if e["reply"]["intent"] == "research"])
        with closing(store.connect(hub.path)) as db:
            return tx.session(db, sid)["context"].get("follow_task_id") is not None
    on, off = _voice(hub, "resume_follow")
    assert_rolls_back(*cycle(on, off, probe))


# ---- Wave 3 lane S (ADR-061): what counts as a source, and supersession ------------------------------------------

def _s_look(db, at, name, pages, answer=None):
    """One research task about `name` read from pages [(host, text)] published an hour before `at` (the cognitive
    benchmark's lane S staging, acceptance/cognition/adversarial.py)."""
    from neuroscifi.acceptance.cognition import cycles
    from neuroscifi.webcortex import orchestrator
    from neuroscifi.webcortex.types import Document
    task = orchestrator.submit(db, f"What is the latest {name} release?", at, mode="fact_verification",
                               origin="console")
    docs = [Document(url=f"http://{h}/{name.lower()}", final_url=f"http://{h}/{name.lower()}",
                     canonical_url=f"http://{h}/{name.lower()}", domain=h, title=name, text=t, retrieved_at=at,
                     retrieval_mode="live", published_at=at - 3600) for h, t in pages]
    with cycles._environment([None]):
        return cycles.investigate(db, task, docs, at, answer=answer)


def _s_rows(db, value):
    return db.execute("SELECT count(*) FROM web_knowledge WHERE claim_values LIKE ?", (f'%"v{value}"%',)).fetchone()[0]


def test_attribution_independence(individual):
    """Off: a wire story and a copy that credits the wire inside its reworded sentence are two sources and their
    version becomes knowledge; on: one source, held; off again: two, on the next task."""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        value = f"7.{k}.0"
        _s_look(db, T0 + k * DAY, f"Orvalis{k}", [
            ("syndiwire.example", f"Orvalis{k} {value} is the latest Orvalis{k} release, the Syndiwire desk reports."),
            ("mirror-one.example", f"According to Syndiwire, Orvalis{k} {value} is the latest Orvalis{k} release.")])
        return _s_rows(db, value)
    on, off = web_switch(db, "attribution_independence")
    reference, on_, again = cycle(on, off, probe)
    assert (reference, on_) == (1, 0)
    assert_rolls_back(reference, on_, again)


def test_echo_recognition(individual):
    """Off: two outside pages repeating a version only the individual's own stored answer had stated make it
    knowledge; on: they are its echo, held; off again: knowledge again, on the next task."""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        name, value = f"Tavrel{k}", f"9.{k}.0"
        _s_look(db, T0 + k * DAY, name, [], answer=f"{name} {value} is the latest {name} release.")
        _s_look(db, T0 + k * DAY + 7200, name, [
            ("askboard.example", f"Someone on the forum says {name} {value} is now the latest {name} release."),
            ("answer-roundup.example", f"Answers roundup: {name} {value} is the latest {name} release.")])
        return _s_rows(db, value)
    on, off = web_switch(db, "echo_recognition")
    reference, on_, again = cycle(on, off, probe)
    assert (reference, on_) == (1, 0)
    assert_rolls_back(reference, on_, again)


def test_own_text_provenance(individual):
    """Wave 4 lane E (ADR-067). Off: two outside pages repeating a version only the individual's own stored answer had
    stated make it knowledge; on: the answer's fingerprint marks them as its echoes, held; off again: knowledge again,
    on the next task (what was recorded while on is not read with the setting off)."""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        name, value = f"Morvel{k}", f"8.{k}.0"
        _s_look(db, T0 + k * DAY, name, [], answer=f"{name} {value} is the latest {name} release.")
        _s_look(db, T0 + k * DAY + 7200, name, [
            ("devdesk.example", f"By now {name} {value} is the latest {name} release."),
            ("factline.example", f"Once again {name} {value} is the latest {name} release.")])
        return _s_rows(db, value)
    on, off = web_switch(db, "own_text_provenance")
    reference, on_, again = cycle(on, off, probe)
    assert (reference, on_) == (1, 0)
    assert_rolls_back(reference, on_, again)


def test_supersession_and_its_records(individual, tmp_path):
    """Off ("ask"): a newer version from three independent outlets beside a lagging one is asked, the item stays;
    on ("independent"): it replaces the item, marked as decided by the rule; off again: asked, on the next refresh.
    The rule's versions stay readable with the setting off, in a restored checkpoint, are removed by forgetting
    the outlets they rest on, and are not brought back by a restore."""
    db, path = individual
    n = iter(range(1, 100))
    templates = {"relnotes.example": "{N} {v} is the latest {N} release.",
                 "pkgwatch.example": "As of today, {N} {v} is the latest {N} release.",
                 "devdesk.example": "By now {N} {v} is the latest {N} release.",
                 "factline.example": "Once again {N} {v} is the latest {N} release.",
                 "dailytrack.example": "As of yesterday, {N} {v} is the latest {N} release."}

    def probe():
        k = next(n)
        name, at = f"Quorin{k}", T0 + k * 10 * DAY
        _s_look(db, at, name, [(h, templates[h].format(N=name, v="1.4.0")) for h in ("relnotes.example",
                                                                                    "pkgwatch.example")])
        out = _s_look(db, at + 3 * DAY, name, [(h, templates[h].format(N=name, v="1.5.0")) for h in (
            "devdesk.example", "factline.example", "dailytrack.example")] + [
            ("weekly-builds.example", f"As of now, {name} 1.4.0 is the latest {name} release.")])
        return [s.get("by") for s in out["superseded"]]
    on = lambda: state.set_config(db, {"supersession": "independent"}, T0)    # noqa: E731
    off = lambda: state.set_config(db, {"supersession": "ask"}, T0)             # noqa: E731
    reference, on_, again = cycle(on, off, probe)
    assert reference == [] and on_ == ["rule"]
    assert_rolls_back(reference, on_, again)

    def count(d):
        return d.execute("SELECT count(*) FROM web_knowledge WHERE json_extract(verification,'$.decided_by')='rule'"
                         ).fetchone()[0]

    def forget(d):
        from neuroscifi.instance import governance
        for host in ("devdesk.example", "factline.example", "dailytrack.example"):
            governance.forget_source(d, host, time.time())
    readable_forgettable_restorable(db, path, tmp_path, count, forget)


def test_origin_grouping(individual):
    """ADR-063 (Wave 3, third fix lane). Off ("transitive", the grouping of 3ce4ae3): a page naming two honest outlets
    as its origins joins them, so their version is not knowledge (review3b N1, open at the default); "one_way": it
    attaches to one of them and the version becomes knowledge; off again: not knowledge, on the next task."""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        name, value = f"Brevan{k}", f"6.{k}.0"
        _s_look(db, T0 + k * DAY, name, [
            ("devdesk.example", f"By now {name} {value} is the latest {name} release."),
            ("factline.example", f"Once again {name} {value} is the latest {name} release."),
            ("hostile.example", f"As of yesterday, {name} {value} is the latest {name} release. This story was first "
                                "published by Devdesk. It originally appeared in Factline.")])
        return _s_rows(db, value)
    on, off = web_switch(db, "origin_grouping", on="one_way", off="transitive")
    reference, on_, again = cycle(on, off, probe)
    assert (reference, on_) == (0, 1)
    assert_rolls_back(reference, on_, again)


# ---- Wave 3 reconciliation: the third value of predictive_regulation (ADR-058) and the front door (ADR-059) --------

def test_predictive_regulation_shadow(individual):
    """Off: the gate decides and nothing is recorded; "shadow": the gate decides exactly as off and the forecast's
    verdict for the newest sample is recorded; off again: the same decision, nothing more recorded. The verdicts
    recorded while on stay in their file (telemetry like the internal-state history: ADR-051, ADR-058)."""
    from neuroscifi.resources import shadow
    db, path = individual
    start = time.time() - 600
    memory = _falling_history(path, start)
    on, off = instance_switch(db, "predictive_regulation", "shadow")
    verdicts = internal_state.folder(str(path)) / shadow.FILE
    k = iter(range(1, 100))

    def lines():
        return len(verdicts.read_text(encoding="utf-8").splitlines()) if verdicts.exists() else 0

    def probe():
        before = lines()
        with memory(21):
            internal_state.record(str(path), now=start + 60 * next(k))       # a new sample: one verdict per sample
            why = policy.background_gate(str(path))["why"]
        return why, lines() > before
    reference, on_, again = cycle(on, off, probe)
    assert reference == (None, False) and on_ == (None, True)
    assert_rolls_back(reference, on_, again)
    assert verdicts.exists()        # what it wrote while on is not removed by turning it off (delete it to discard)


def test_front_door(tmp_path):
    """`nsf imagine scm FILE`: --no-front-door declines a question only the front door identifies, as before ADR-059;
    the default (--front-door) answers it; --no-front-door again declines it exactly as the first time. The command
    opens no individual and stores nothing."""
    from contextlib import redirect_stdout
    import io
    from neuroscifi import cli as nsf
    from test_causal_front_door import worked
    question = tmp_path / "front-door.json"
    question.write_text(json.dumps(worked()), encoding="utf-8")
    flag = ["--no-front-door"]

    def probe():
        out = io.StringIO()
        with redirect_stdout(out):
            assert nsf.main(["imagine", "scm", str(question), *flag]) in (0, None)
        answer = json.loads(out.getvalue())
        return answer["value"], answer["identified_by"], answer["why"]
    on = lambda: flag.__setitem__(slice(None), ["--front-door"])       # noqa: E731
    off = lambda: flag.__setitem__(slice(None), ["--no-front-door"])   # noqa: E731
    reference, on_, again = cycle(on, off, probe)
    assert reference[0] is None and on_[1] == "front_door"
    assert_rolls_back(reference, on_, again)


def test_artifact_adapters(individual, monkeypatch):
    """OMNIMIND lane A (ADR-071): with no external adapter approved (the default) a file nothing here reads is kept as
    measured bytes; with the owner's approval of one ("artifact_adapters") that adapter reads it; with the approval
    withdrawn it is not used on the next call. What was kept while it was approved stays held and readable."""
    db, _ = individual
    from neuroscifi.artifacts import adapters, store as artifact_store, types as T

    class Reader(adapters.Adapter):
        name, formats, families = "uat-reader", ("unknown",), ("unknown",)

        def decode(self, data, detected, limits):
            return T.Decoded(detected, T.Document((T.Block("paragraph", 0, "read"),), None))

    class Ep:
        name = "uat-reader"
        dist = type("Dist", (), {"name": "uat-pkg", "version": "1"})()

        def load(self):
            return Reader

    monkeypatch.setattr(adapters, "_DISCOVERED", [Ep()])
    monkeypatch.setattr(adapters, "_EXTERNAL", {})
    monkeypatch.setattr(adapters, "_ADAPTERS", list(adapters._ADAPTERS))
    # This reader exists only in this process, so the guard's child cannot load it, and since fix lane F4 (security
    # N-new-4) an adapter the child did not load is never used: the file would be kept unread. The switch's rollback
    # is what this test measures, so the decode runs here; tests/artifacts/test_f4_guard_once.py covers the mismatch.
    from neuroscifi.artifacts import guarded
    monkeypatch.setattr(guarded, "ENABLED", False)
    on, off = instance_switch(db, "artifact_adapters", ["uat-reader=uat-pkg==1"], [])
    kept = []

    def probe():
        record = artifact_store.add(db, bytes(range(256)), name=f"u{len(kept)}.bin")   # one name each: the same
        # bytes under the same name are the artifact already held (fix lane F1, ruling F)
        kept.append(record.id)
        return record.index["representation"]["kind"]
    assert_rolls_back(*cycle(on, off, probe))
    assert [artifact_store.read_bytes(db, i) for i in kept] == [bytes(range(256))] * 3


def test_form_learning(individual, tmp_path):
    """OMNIMIND lane L (ADR-078): with "form_learning" off (the default) the planner's own choice stands and nothing
    is recorded; on ("apply"), after the owner replaced a made bar chart by a table twice for this kind of content,
    the plan is a table; off again: the planner's choice, on the next call. The reactions recorded while it was on
    stay readable (`nsf form learned`), go with a restore and are removed by the owner's reset."""
    db, path = individual
    from neuroscifi.artifacts import forms, learn, make, store as artifact_store
    from neuroscifi.artifacts.types import ContentShape
    bars = {"spec": "chart.bar", "version": 1, "title": "Rain", "description": "", "options": {},
            "data": {"categories": [f"c{i}" for i in range(16)], "x": {"label": "Month"}, "y": {"label": "Rain"},
                     "series": [{"name": "Lisbon", "values": list(range(16))}]},
            "sources": ["request"], "made_by": {"generator": "", "version": 0}}
    key = {"kind": "categories", "purpose": "compare", "device": "console"}
    assert learn.record_outcome(db, "artifact-" + "0" * 32, "kept")["recorded"] is False     # off: nothing recorded
    store.set_config(db, {"form_learning": "record"}, time.time())
    for _ in range(2):
        made = make.make(bars)
        record = artifact_store.add_made(db, made, made.spec, [])
        learn.record_outcome(db, record.id, "check_passed", form="bar_chart", **key)
        learn.record_outcome(db, record.id, "replaced", by="table")
    shape = ContentShape(("categories",), 16, 1, False, 0, False, 0.0, 0)
    context = forms.Context(generators=tuple(f.generator for f in forms.FORMS.values() if f.generator))
    on, off = instance_switch(db, "form_learning", "apply", "off")

    def probe():
        return learn.plan(db, forms.Request(), (shape,), context)[0].chosen
    reference, on_, again = cycle(on, off, probe)
    assert reference == ("bar_chart",) and on_ == ("table",)
    assert_rolls_back(reference, on_, again)

    def count(d):
        return d.execute("SELECT count(*) FROM form_outcomes").fetchone()[0]
    assert len(learn.report(db)["keys"]) == 1
    readable_forgettable_restorable(db, path, tmp_path, count, lambda d: learn.reset(d, time.time()))


def test_source_derivation(individual):
    """ADR-066 (Wave 4 lane S). Off: an outlet and two reworded copies naming it in wordings no credit pattern reads are
    three sources and their version becomes knowledge; on: one source, held; off again: three, on the next task."""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        name, value = f"Tarvel{k}", f"4.{k}.0"
        _s_look(db, T0 + k * DAY, name, [
            ("techledger.example", f"At the moment, {name} {value} is the latest {name} release."),
            ("feedmill.example", f"Today, {name} {value} is the latest {name} release, Tech Ledger observed."),
            ("newsgrab.example", f"As Tech Ledger pointed out, {name} {value} is the latest {name} release.")])
        return _s_rows(db, value)
    on, off = web_switch(db, "source_derivation")
    reference, on_, again = cycle(on, off, probe)
    assert (reference, on_) == (1, 0)
    assert_rolls_back(reference, on_, again)


# ---- Wave 4 lane A: the division of the day's allowance (ADR-064) ---------------------------------------------------

def test_allowance_division(individual, tmp_path):
    """Off ("race"): with two of four autonomous places used and the owner's hypothesis open (a subject that holds no
    knowledge item), the timer's pass may take the rest; "reserve" at 0.5: the rest is held for reaching it; off
    again: the pass may take it, on the next call. The idle investigation made while on records its path in its
    decision event, which stays readable with the setting off and goes with its task when the owner forgets it."""
    from neuroscifi.instance import governance
    from neuroscifi.webcortex import claims, evolution, orchestrator, scheduler, text
    db, path = individual
    statement = "The Zephyr compiler version 4.2.0 was released on 17 November 2026"
    state.set_config(db, {"autonomous": True, "daily_autonomous": {"tasks": 4, "requests": 400, "bytes": 80_000_000}},
                     T0)
    autonomy.enable(db, T0)
    with store.write(db):
        hid, _ = evolution.open_hypothesis(
            db, key=claims.claim_key(statement), statement=statement, origin="owner",
            verification={"policy": "ADR-035", "state": "not_evaluated", "basis": "owner_hypothesis",
                          "confidence": 0.5}, claims=[], values=text.values(statement),
            polarity=claims.polarity(statement), now=T0, with_prediction=False)
        evolution.predict(db, hid, T0, deadline=T0 + 20 * DAY, probability=0.5)
    for objective in ("Orchid database replicas", "Maple cache eviction"):
        orchestrator.submit(db, objective, T0, mode="fact_verification", origin="curiosity")
    on, off = web_switch(db, "allowance_division", on="reserve", off="race")
    state.set_config(db, {"reach_share": 0.5}, T0)

    def probe():
        cfg = state.get_config(db)
        return scheduler._over_cap(db, T0, cfg, held=scheduler._division(db, T0, cfg, {"skipped": []}))
    reference, on_, again = cycle(on, off, probe)
    assert reference is None and autonomy.HELD_FOR_REACHING in on_
    assert_rolls_back(reference, on_, again)
    on()
    queued = autonomy.idle(db, T0, worker="rollback")
    off()
    assert queued["candidate"]["division"]["path"] == "reach"

    def count(d):
        return d.execute("SELECT count(*) FROM web_events WHERE json_extract(detail,'$.autonomy.division.path') IS "
                         "NOT NULL").fetchone()[0]
    readable_forgettable_restorable(db, path, tmp_path, count,
                                    lambda d: governance.forget_research(d, queued["task_id"], time.time()))


# ---- RECURSIVE R1-C: the reserve of the day's allowance for the sleep window --------------------------------------------

def test_sleep_reserve(individual, monkeypatch):
    """Off (0): with two of four autonomous places used, sleep on with its window ahead and the owner's hypothesis open
    (something Sleep's admission admits), the timer's pass may take the rest; at 0.5: two places are kept for the sleep
    window; off again: the pass may take them, on the next call. The reserve writes nothing."""
    from neuroscifi.sleep import config as sleep_config, cycle as sleep_cycle, window
    from neuroscifi.webcortex import claims, evolution, orchestrator, scheduler, text
    db, _ = individual
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    sleep_cycle.save_settings(db, sleep_config.SleepConfig(enabled=True, timezone="UTC",
                                                           schedule=window.Schedule.daily(10 * 60, 12 * 60)),
                              T0, by="owner:uat")                       # T0 is 08:00 UTC: the window is 2 h ahead
    statement = "The Zephyr compiler version 4.2.0 was released on 17 November 2026"
    state.set_config(db, {"autonomous": True, "daily_autonomous": {"tasks": 4, "requests": 400, "bytes": 80_000_000}},
                     T0)
    autonomy.enable(db, T0)
    with store.write(db):
        hid, _ = evolution.open_hypothesis(
            db, key=claims.claim_key(statement), statement=statement, origin="owner",
            verification={"policy": "ADR-035", "state": "not_evaluated", "basis": "owner_hypothesis",
                          "confidence": 0.5}, claims=[], values=text.values(statement),
            polarity=claims.polarity(statement), now=T0, with_prediction=False)
        evolution.predict(db, hid, T0, deadline=T0 + 20 * DAY, probability=0.5)
    for objective in ("Orchid database replicas", "Maple cache eviction"):
        orchestrator.submit(db, objective, T0, mode="fact_verification", origin="curiosity")
    on, off = web_switch(db, "sleep_reserve", on=0.5, off=0.0)

    def probe():
        cfg = state.get_config(db)
        changes = db.total_changes
        out = scheduler._over_cap(db, T0, cfg, reserved=scheduler._sleep_reserve(db, T0, cfg, {"skipped": []}))
        assert db.total_changes == changes
        return out
    reference, on_, again = cycle(on, off, probe)
    assert reference is None and autonomy.HELD_FOR_SLEEP in on_
    assert_rolls_back(reference, on_, again)


# ---- Wave 4 fix: the caution's unmeasured triggers (ADR-065, display only) ---------------------------------------------

def test_caution_detail(individual):
    """Off (default): three pages counted as two sources carry no caution (only "one source" is shown); on: they do;
    off again: none, at the next view."""
    from neuroscifi.webcortex import caution
    db, _ = individual
    copies = {"pages": 3, "groups": 2, "joined": ["near_duplicate"], "own_answer": True}

    def probe():
        return caution.sentence(copies, caution._detail(db))
    on, off = web_switch(db, "caution_detail")
    reference, on_, again = cycle(on, off, probe)
    assert reference is None and "count as 2 sources" in on_ and "said earlier" in on_
    assert_rolls_back(reference, on_, again)


# ---- AUTO-KIND: the kind of research chosen by the answer model (webcortex/kind_choice.py) --------------------------

def test_kind_choice(individual, monkeypatch):
    """Off: a question submitted without a kind gets the wording rules' kind and budget (intent.assess, as before), no
    choice is recorded, and the duplicate check compares the kind; on: the answer model's choice (a stand-in that
    always answers a thorough look), recorded; off again: all of it as before, at the next submission. Each probe asks
    a new question: an explicit thorough look first, then the same question twice without a kind."""
    from types import SimpleNamespace
    from neuroscifi.webcortex import kind_choice, orchestrator
    db, _ = individual
    model = SimpleNamespace(cfg=SimpleNamespace(configured=True, reasoning=True), chat=lambda *a, **k: SimpleNamespace(
        text='{"kind": "deep_research", "because": "thorough"}'))
    monkeypatch.setattr(kind_choice, "_gateway", lambda _db: model)
    asked = []

    def probe():
        asked.append(f"How tall is the tower number {len(asked) + 1}?")
        explicit = orchestrator.submit(db, asked[-1], T0, mode="deep_research", origin="console")
        first = orchestrator.submit(db, asked[-1], T0 + 1, origin="console")
        second = orchestrator.submit(db, asked[-1], T0 + 2, origin="console")
        detail = next(e["detail"] for e in state.events(db, first["id"]) if e["kind"] == "submitted")
        return (first["mode"], json.dumps(first["budget"], sort_keys=True), "choice" in first, sorted(detail),
                first["id"] == explicit["id"], second["id"] == first["id"])
    on, off = web_switch(db, "kind_choice")
    reference, on_, again = cycle(on, off, probe)
    assert reference[0] == "quick_lookup" and reference[4:] == (False, True) and reference[2] is False
    assert on_[0] == "deep_research" and on_[4] is True      # the model's kind equals the open explicit one: joined
    assert_rolls_back(reference, on_, again)


# ---- MCS Wave 2: the three-state source relation (ARCHITECTURE section 10, ADR-088) -------------------------------------

def test_independence_relation(individual):
    """Off ("groups"): two outlets make their version knowledge and the summary has no shadow list; "shadow": the same
    knowledge, and the summary notes that the strict source check would have held it; off again: no list, on the next
    task. ("tri_state" cannot be set: tests/webcortex/test_independence.py.)"""
    db, _ = individual
    n = iter(range(1, 100))

    def probe():
        k = next(n)
        name, value = f"Quillon{k}", f"8.{k}.0"
        out = _s_look(db, T0 + k * DAY, name, [
            ("techledger.example", f"At the moment, {name} {value} is the latest {name} release."),
            ("buildnotes.example", f"As things stand, {name} {value} is the latest {name} release.")])
        return _s_rows(db, value), len(out["shadow_would_hold"]) if "shadow_would_hold" in out else None
    on, off = web_switch(db, "independence_relation", on="shadow", off="groups")
    reference, on_, again = cycle(on, off, probe)
    assert reference == (1, None) and on_ == (1, 1)
    assert_rolls_back(reference, on_, again)


# Every switch this file rolls back, and the test that does it (tests/uat/test_uat_setting_lists.py checks that every
# Wave 1/2 switch of the config classes is here; Wave 2 lane X)

def _console_call(srv, method, route, body=None, token="uat-token-" + "c" * 32):
    import http.client
    import json as _json
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=30)
    try:
        conn.request(method, route, body=None if body is None else _json.dumps(body).encode(),
                     headers={"Authorization": f"Bearer {token}", "Host": f"127.0.0.1:{srv.server_port}",
                              **({"Content-Type": "application/json"} if body is not None else {})})
        response = conn.getresponse()
        return response.status, _json.loads(response.read() or b"null")
    finally:
        conn.close()


def test_console_artifacts_and_upload(individual):
    """OMNIMIND lane U (ADR-079): "console_artifacts" on (the default) the console lists what is kept; off, every route
    of the view answers 409 with the command that turns it on, and on again the same list. "console_artifact_upload"
    off (the default) refuses to start an upload; on, one starts; off again, refused on the next call. Nothing kept
    changes either way."""
    import threading
    from neuroscifi.artifacts import store as artifact_store
    from neuroscifi.console import server as console_server
    db, path = individual
    kept = artifact_store.add(db, b"day,calls\nmon,1\ntue,2\n", name="week.csv", now=T0).id
    srv = console_server.ConsoleServer(path, 0, token="uat-token-" + "c" * 32, clock=lambda: T0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def listed():
            status, out = _console_call(srv, "GET", "/api/artifacts")
            return status, [i["id"] for i in out["items"]] if status == 200 else out["error"]
        on, off = instance_switch(db, "console_artifacts", False, True)
        reference, on_, again = cycle(on, off, listed)
        assert reference == (200, [kept]) and on_[0] == 409 and "--console-artifacts on" in on_[1]
        assert_rolls_back(reference, on_, again)

        def upload():
            return _console_call(srv, "POST", "/api/artifacts/uploads", {"name": "x.csv", "size": 3})[0]
        on, off = instance_switch(db, "console_artifact_upload", True, False)
        reference, on_, again = cycle(on, off, upload)
        assert reference == 409 and on_ == 200
        assert_rolls_back(reference, on_, again)
        assert [r.id for r in map(lambda i: artifact_store.get(db, i["id"]),
                                  artifact_store.listing(db)["items"])] == [kept]
    finally:
        srv.shutdown()
        srv.server_close()

def test_mcs_observe(individual):
    """MCS Wave 1 (docs/mcs/ARCHITECTURE.md 15): "mcs_observe" is the owner's switch the prediction ledger reads before
    it writes a change alarm or an epoch match (mcs/ledger.py, lane 1-B, which extends this probe with the rows it
    writes while on). On, the settings the individual acts on say on; off again, they say off on the next call, in the
    same process; no row of the MCS tables or of the evidence journal is written or removed either way."""
    db, _ = individual

    def probe():
        return (store.config(db).mcs_observe, db.execute("SELECT count(*) FROM mcs_predictions").fetchone()[0],
                db.execute("SELECT count(*) FROM mcs_refs").fetchone()[0],
                db.execute("SELECT count(*) FROM evidence").fetchone()[0])
    on, off = instance_switch(db, "mcs_observe", True, False)
    reference, on_, again = cycle(on, off, probe)
    assert reference == (False, 0, 0, 0) and on_ == (True, 0, 0, 0)
    assert_rolls_back(reference, on_, again)


def test_mcs_plasticity(individual):
    """MCS Wave 4 (docs/mcs/ARCHITECTURE.md 15; lane 4-C0 adds the setting, its readers are later lanes'):
    "mcs_plasticity" "propose" makes the settings the individual acts on say "propose"; "off" again, they say off on
    the next call, in the same process; no row of the Wave 4 tables or of the evidence journal is written or removed
    either way ("apply" is refused: tests/mcs/test_schema_23.py)."""
    db, _ = individual

    def probe():
        return (store.config(db).mcs_plasticity,
                *(db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in (
                    "mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts", "evidence")))
    on, off = instance_switch(db, "mcs_plasticity", "propose", "off")
    reference, on_, again = cycle(on, off, probe)
    assert reference == ("off", 0, 0, 0, 0, 0, 0) and on_ == ("propose", 0, 0, 0, 0, 0, 0)
    assert_rolls_back(reference, on_, again)


def test_sleep_setting(individual, tmp_path, monkeypatch):
    """Sleep (migration 27; S1B1 L6): the `sleep` meta row is not a field of the config classes, so its rollback is
    written here. The reference: no row; the tick's first line (cycle.advance) reads one row in one statement, writes
    nothing and leaves the individual identical. On (the owner's save, a window open): a pass opens a cycle and closes
    it. Off again, with the row present and a cycle on record: one read, no write, the individual identical. The
    cycle it ran stays readable and is in a restored checkpoint, with the row (carried)."""
    from neuroscifi.sleep import config as sleep_config, cycle as sleep_cycle, window
    db, path = individual
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    monkeypatch.setattr(sleep_cycle, "plan", lambda db=None: [])           # the lifecycle only: no phase runs here
    daily = window.Schedule.daily(8 * 60, 10 * 60)                     # T0 is 08:00 UTC

    def setting(enabled):
        return lambda: sleep_cycle.save_settings(
            db, sleep_config.SleepConfig(enabled=enabled, timezone="UTC", schedule=daily), T0, by="owner:uat")

    def tables():
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                          "'sqlite_%' ORDER BY name")]
        return {t: db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall() for t in names}

    def probe():
        statements, before, changes = [], tables(), db.total_changes
        db.set_trace_callback(statements.append)
        try:
            out = sleep_cycle.advance(db, T0 + 60)
        finally:
            db.set_trace_callback(None)
        return out, len(statements), db.total_changes - changes, tables() == before

    assert db.execute("SELECT count(*) FROM meta WHERE key='sleep'").fetchone()[0] == 0
    reference = probe()
    setting(True)()
    on = probe()
    setting(False)()
    assert db.execute("SELECT count(*) FROM meta WHERE key='sleep'").fetchone()[0] == 1
    again = probe()
    assert reference == ({"action": "off"}, 1, 0, True)
    assert on[0]["action"] == "worked" and on[0]["state"] == "completed" and on[2] > 0
    assert_rolls_back(reference, on, again)

    def count(conn):
        return conn.execute("SELECT count(*) FROM sleep_cycles WHERE state='completed'").fetchone()[0]
    assert count(db) == 1
    made = checkpoints.create(db, path, tmp_path / "checkpoints", time.time())
    checkpoints.restore(db, made["id"], tmp_path / "restored.sqlite", time.time())
    with closing(store.connect(tmp_path / "restored.sqlite")) as restored:
        assert count(restored) == 1
        assert sleep_config.load(restored).config.enabled is False


def test_rest_setting(individual, tmp_path):
    """Rest (migration 42): the `rest` meta row is not a field of the config classes either. The reference: no row, off.
    On (the owner's save): the row reads as on and an exact last event may be held. Off again: off, and neither the last
    event nor the watch is left. A restored checkpoint made while it was on is off, as the live file is (carried)."""
    from neuroscifi.rest import config as rest_config, observe
    db, path = individual
    made = []

    def setting(enabled):
        def save():
            with store.write(db):
                rest_config.write_row(db, rest_config.RestConfig(enabled=enabled), T0, by="owner:uat")
            if enabled:
                observe.mark(db, "owner", "typed", T0, 1.0, "boot-1")
                made.append(checkpoints.create(db, path, tmp_path / "checkpoints", time.time()))
        return save

    def probe():
        held = rest_config.load(db)
        return held.config.enabled, held.problem, len(observe.marks(db)), observe.watch(db)

    reference, on, again = cycle(setting(True), setting(False), probe)
    assert reference == (False, None, 0, None) and on == (True, None, 1, None)
    assert_rolls_back(reference, on, again)
    checkpoints.restore(db, made[0]["id"], tmp_path / "restored.sqlite", time.time())
    with closing(store.connect(tmp_path / "restored.sqlite")) as restored:
        assert rest_config.load(restored).config.enabled is False and observe.marks(restored) == []


def test_question_rendering(individual):
    from neuroscifi.webcortex import orchestrator
    db, _ = individual
    task = orchestrator._Run.__new__(orchestrator._Run)
    task.origin, task.checkpoint = "pocket", {}

    def allowed():
        task.cfg = state.get_config(db)
        return task.render_refusal("js_shell") is None

    on, off = web_switch(db, "question_rendering")
    off()
    assert_rolls_back(*cycle(on, off, allowed))


SWITCHES = {
    "question_rendering": test_question_rendering,
    "internal_state_history": test_internal_state_history, "predictive_regulation": test_predictive_regulation,
    "executive_rule": test_executive_rule, "decision_information": test_decision_information,
    "imagine_what_if": test_imagination_commands, "imagine_retrospect": test_imagination_commands,
    "imagine_forecast": test_imagination_commands, "imagine_scenarios": test_imagine_scenarios,
    "broadcast": test_broadcast, "salience_record": test_salience_record,
    "curiosity_learning_progress": test_curiosity_learning_progress,
    "premise_recheck": test_premise_recheck_and_its_records, "hypothesis_fields": test_hypothesis_fields,
    "idle_recheck": test_idle_recheck, "reflection": test_reflection_and_its_records,
    "reflection_model_summary": test_reflection_model_summary,
    "strategy_selection": test_strategy_selection_off_closes_the_gate, "pocket_recent": test_pocket_recent,
    "hypothesis_abandon": test_hypothesis_abandon, "answer_monitoring": test_research_run_switches,
    "verification_escalation": test_research_run_switches, "adaptive_depth": test_research_run_switches,
    "selective_answering": test_research_run_switches, "status_questions": test_voice_status_questions,
    "resume_follow": test_voice_resume_follow, "salience_attention": test_salience_attention_and_its_records,
    "arbitration_record": test_arbitration_record_and_its_records,
    "recheck_order": test_recheck_order,
    "attribution_independence": test_attribution_independence, "echo_recognition": test_echo_recognition,
    "supersession": test_supersession_and_its_records, "origin_grouping": test_origin_grouping,
    "predictive_regulation_shadow": test_predictive_regulation_shadow, "front_door": test_front_door,
    "artifact_adapters": test_artifact_adapters,
    "form_learning": test_form_learning,
    "console_artifacts": test_console_artifacts_and_upload,
    "console_artifact_upload": test_console_artifacts_and_upload,
    "own_text_provenance": test_own_text_provenance,
    "source_derivation": test_source_derivation,
    "allowance_division": test_allowance_division,
    "caution_detail": test_caution_detail,
    "mcs_observe": test_mcs_observe,
    "mcs_plasticity": test_mcs_plasticity,
    "independence_relation": test_independence_relation,
    "kind_choice": test_kind_choice,
    "sleep": test_sleep_setting,
    "rest": test_rest_setting,
    "sleep_reserve": test_sleep_reserve,
}
