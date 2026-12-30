"""What the tests of the five-night tools share: a scratch individual that sleeps five nights on an injected clock (the
product's own cycles), and rows a night's learning would leave. Everything made with it is labelled `simulated`."""
import hashlib
import json
from pathlib import Path
import sys

for folder in ("growth", "sleep"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

import growthkit  # noqa: E402
from neuroscifi.acceptance.continual import live  # noqa: E402
from neuroscifi.growth import discovery, forecasts, process, queue  # noqa: E402
from neuroscifi.growth import store as growth  # noqa: E402
from neuroscifi.inference import ledger  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.rest import config as rest_config  # noqa: E402
from neuroscifi.rest import period  # noqa: E402
from neuroscifi.sleep import cycle  # noqa: E402
from sleep_testkit import ON_AT, T0, create, noop, open_gate, sleep_on, steps  # noqa: E402

DAY, HOUR = 86400.0, 3600.0
SEALED_AT = ON_AT + 60
ASKED = ("Rename a.txt to b.txt", "Count the words of c.txt")
BUILD = {"commit": "c" * 40, "clean": True, "frozen_same": True, "evaluator": "e" * 64, "package": "a" * 64,
         "installed": "a" * 64, "qualification": "f" * 64}
SAID = {"sha256": "1" * 64, "recorded": "1" * 64, "frozen": "c" * 40, "sealed_set": None}
EFFECTS = {"rest": "1" * 16, "sleep": "2" * 16}


def sha(text) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def window(n: int) -> tuple:
    return T0 + (n - 1) * DAY, T0 + (n - 1) * DAY + 2 * HOUR


def planned(*requests, restart=None) -> bytes:
    """A schedule: ASKED at 14:00 of days 1 and 2 (or the (text, at) given), and the restart after cycle 3."""
    requests = requests or tuple((text, T0 + n * DAY + 6 * HOUR) for n, text in enumerate(ASKED))
    return json.dumps([{"id": f"ask-{n}", "kind": "request", "at": at, "sha256": sha(text)}
                       for n, (text, at) in enumerate(requests)]
                      + [{"id": "restart", "kind": "restart", "at": restart or window(3)[1] + 5 * HOUR}]).encode()


class Run:
    """One rehearsal. `sleep(n)` lives night n, `read(n)` takes its evidence; `holder` is the worker's process."""

    def __init__(self, folder: Path, monkeypatch):
        self.path, self.evidence = folder / "profile" / "test.sqlite", folder / "evidence"
        for made in (self.path.parent, self.evidence):
            made.mkdir(parents=True)
        self.db = create(self.path)
        open_gate(monkeypatch)
        self.wall = 0.0                                             # (one step fills a slice: a cycle takes three passes)
        monkeypatch.setattr(cycle, "_monotonic", lambda: self.wall)
        steps(monkeypatch, *(noop(step=f"part{n}", kind="safe", run=self.part) for n in range(2)))
        sleep_on(self.db)
        with store.write(self.db):
            rest_config.write_row(self.db, rest_config.RestConfig(
                enabled=True, scripted=True, method_changes=True), ON_AT, by="owner:cli")
        self.call(ON_AT, "act", task="t")
        self.holder, self.taken, self.records, self.seal = "h:11:1:100", 0, [], None

    def beat(self, now):
        Path(f"{self.path}.worker").write_text(json.dumps({"holder": self.holder, "at": now - 5}))

    def take(self, now):
        self.beat(now)
        self.taken += 1
        folder = self.evidence / f"take-{self.taken}"
        folder.mkdir()
        return live.take(self.path, folder)

    def sealed(self, schedule=None):
        taken = self.take(SEALED_AT)
        row = json.loads(live.settings(taken.profile)["sleep"])
        captured = {"windows": live.planned_windows(row, SEALED_AT, "UTC"), "host": {}, "model": {}, "modes": {}}
        self.seal = live.seal(taken, [], captured, SAID, BUILD, schedule or planned(), live.injected_clock(SEALED_AT))
        return self

    def call(self, at, purpose, *, task=None):
        ledger.Ledger(ledger.ledger_path(self.path)).record({"at": at, "purpose": purpose, "model": "scripted-model",
                                                             "status": "ok", "task_id": task})

    def write(self, sql, *params):
        return growthkit.write(self.db, sql, params)

    def part(self, _ctx):
        self.wall += cycle.SLICE_SECONDS
        return {"n": 1}

    def sleep(self, n, within=lambda at: None):
        """Night n through the product's own scheduler; `within` is called at a moment when its cycle is open."""
        cycle.advance(self.db, window(n)[0] + 60)
        assert cycle.current(self.db) is not None
        within(window(n)[0] + 600)
        for later in range(1, 5):
            cycle.advance(self.db, window(n)[0] + HOUR + 900 * later - 900)
        assert cycle.current(self.db) is None

    def read(self, n, *, now=None, previous=None, build=BUILD, clock=None, **kw):
        now = now or window(n)[1] + live.EVIDENCE_AFTER
        previous = previous or (self.records[-1] if n > 1 else None)
        return live.night(self.take(now), self.seal, n, previous, clock or live.injected_clock(now), build=build, **kw)

    def ask(self, text, at, *, origin="cli", n=None):
        n = n or int(at) % 10**8
        self.write("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at, finished_at) "
                   "VALUES(?, ?, 'act', 'completed', ?, ?, ?, ?)", growthkit.task_id(n), text, origin, at, at, at + 9)
        return growthkit.task_id(n)

    def live_through(self, nights, before=lambda n: None, within=lambda n, at: None):
        """The nights up to `nights`, the planned restart after the third."""
        for n in range(len(self.records) + 1, nights + 1):
            before(n)
            self.sleep(n, lambda at, n=n: within(n, at))
            self.records.append(self.read(n))
            if n == 3:
                self.holder = "h:22:1:200"
        return self

    # --- what learning leaves ---
    def episode(self, n, at, *, effect, place, skill=None):
        self.ask(f"earlier request {n}", SEALED_AT - DAY + n, n=n)
        self.write("INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
                   "objective_digest, ceiling, initial_digest, started_at, finished_at, outcome, reflex, skill_id) "
                   "VALUES(?, ?, 'task', 'home', 'files', ?, ?, '[\"create\"]', ?, 'persistent', ?, ?, ?, 'verified', ?, ?)",
                   growthkit.episode_id(n), growthkit.task_id(n), place, effect, "0" * 64, "1" * 64, at, at + 5,
                   int(skill is not None), skill)

    def step(self, opportunity, kind, at, *, mode, owner, result):
        """One step of the learning process, from its queue to its end, in the mode given."""
        step = process.queue_step(self.db, opportunity, kind, at)
        assert process.take(self.db, step, growthkit.OWNER, process.Clock(at, at, "injected"), mode=mode, owner_ref=owner)
        queue.intend(self.db, step, growthkit.OWNER, {"attempt": 1})
        process.complete(self.db, step, growthkit.OWNER, at, process.Result(result))

    def look(self, n, at, *, mode, held, place, effect) -> tuple:
        """A search sent by the learning process's own research step, in the mode given: (its opportunity, its task)."""
        found = process.notice(self.db, kind="research", source="rejected_candidate", environment="files", env_class=place,
                               effect_class=effect, shape={}, evidence=[("episode", growthkit.episode_id(n))], now=at)
        self.step(found.id, "research", at, mode=mode, owner=f"period:{held}" if mode == "rest" else held,
                  result={"submitted": 1})
        task = self.ask(f"look up {n}", at, origin="curiosity", n=n + 500)
        with growth.transaction(self.db):
            growth.add_ref(self.db, "opportunity", found.id, "task", "task", task)
        return found.id, task

    def acquire(self, n, at, *, mode, effect=None, split=False, uses=1, searched="sleep", sent=None,
                read="sleep", decided=None, role="hint", evidence="live"):
        """A need found and worked to an active skill between `at` and `at` + 60 s, in Rest or in Sleep (there from a
        live source); then used on an ordinary request. `split`: over two Rest periods. `searched`: the mode in which the
        search for that source was sent, `sent` when (else at `at`), None: by no step of the learning process. `read`: the
        mode in which its page was read; `decided`: that of the gate, if another. The source is planted as growth/outside.py
        `harvest` and `tried` leave it; `role` and `evidence` are what they write there, or something else."""
        effect = effect or EFFECTS[mode]
        if self.db.execute("SELECT 1 FROM nervous_grants").fetchone() is None:
            raise AssertionError("grant before sealing")
        place = f"{n:016x}"                                         # (one kind of place each: the same need is one)
        self.episode(n, at - HOUR, effect=effect, place=place)
        source = None
        if mode == "sleep":
            sent = at if sent is None else sent
            period_ = self.period(sent - 5, closed=False) if searched == "rest" else growthkit.CYCLE
            look, task = self.look(n, sent, mode=searched, held=period_, place=place, effect=effect) if searched else \
                (None, self.ask(f"look up {n}", at, origin="curiosity", n=n + 500))
            if searched == "rest":
                self.end(period_, sent + 5)
            source = discovery.add_source(self.db, type="repository", upstream=f"{n:032x}", version="1", task_id=task,
                                          url=f"https://example.org/{n}", content_digest=f"{n:064x}", evidence=evidence,
                                          now=at + 2)
            if look:
                with growth.transaction(self.db):
                    growth.add_ref(self.db, "source", source, "result", "opportunity", look)
                self.step(look, "harvest", at + 2, mode=read, result={"sources": 1, "hints": 1},
                          owner=growthkit.PERIOD if read == "rest" else growthkit.CYCLE)
        held = self.period(at - 10, closed=False) if mode == "rest" else growthkit.CYCLE
        found = process.notice(self.db, kind="atomic", source="repeat_success",
                               environment="files", env_class=place, effect_class=effect, shape={"slots": 1},
                               evidence=[("episode", growthkit.episode_id(n))], now=at)
        if source:
            with growth.transaction(self.db):
                growth.add_ref(self.db, "opportunity", found.id, role, "source", source)
        plan = process.Plan("induce", [{"way": "induce", "value": 1}],
                            {"checker": "sandbox_post", "trials": 1, "floor": 0.7, "collateral": 0}, at + 30 * DAY,
                            {"probability": 0.5, "inputs": {"uses_30d": 1}, "version": "fixed_value",
                             "expires_at": at + DAY})
        skill = growthkit.skill_id(n)
        for later, kind in enumerate(("plan", "induce", "trial", "gate")):
            now = at + 10 * (later + 1)
            if split and kind == "gate":
                self.end(held, now)
                now += 2 * HOUR
                held = self.period(now - 5, closed=False)
            step = process.queue_next(self.db, found.id, now)
            assert queue.get(self.db, step)["kind"] == kind
            if kind == "induce":
                self.write("INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, "
                           "intent_class, verbs, body, body_digest, support, origin_device, created_at, state_at, updated_at) "
                           "VALUES(?, ?, 1, 'proposed', 'induced', 'files', ?, ?, '[\"create\"]', ?, ?, 1, 'home', ?, ?, ?)",
                           skill, f"{n:016x}", place, effect, '{"steps":[]}', f"{n:064x}", now, now, now)
            if kind == "gate":
                self.write("UPDATE nervous_skills SET state='eligible', reason='trials_passed', trials_passed=1, state_at=? "
                           "WHERE id=?", now, skill)
                self.write("UPDATE nervous_skills SET state='active', reason='validated' WHERE id=?", skill)
            clock = process.Clock(now, now, "injected")
            as_, owner = mode, f"period:{held}" if mode == "rest" else held
            if kind == "gate" and decided:
                as_, owner = decided, growthkit.PERIOD
            assert process.take(self.db, step, growthkit.OWNER, clock, mode=as_, owner_ref=owner)
            queue.intend(self.db, step, growthkit.OWNER, {"attempt": 1})
            made = f"skill:{skill}"
            process.complete(self.db, step, growthkit.OWNER, now, {
                "plan": process.Result(plan=plan), "induce": process.Result({"skill": made}),
                "trial": process.Result({"trials": 1, "passed": 1}),
                "gate": process.Result({"decision": "promote", "reason": "validated", "skill": made})}[kind])
        if mode == "rest":
            self.end(held, now + 5)
        for use in range(uses):
            self.episode(n + 1000 + use, now + HOUR, effect=effect, place=place, skill=skill)
        return skill

    def period(self, at, *, closed=True, reason="no_work", handoff=None) -> str:
        made = forecasts.commit(self.db, kind="abstain", subject="gap", inputs={}, version="none", check_word="gap_lasted",
                                now=at, expires_at=at + DAY)
        held = period.open(self.db, growthkit.OWNER, entry="fixed", gap_seconds=1800, horizon_seconds=600,
                           forecast_id=made, now=at, mono=at, boot="injected")
        if handoff:
            period.hand_off(self.db, held, growthkit.OWNER, handoff)
        if closed:
            self.end(held, at + 300, reason)
        return held

    def end(self, held, at, reason="no_work"):
        period.close(self.db, held, growthkit.OWNER, reason, at)

    def grant(self):
        self.write("INSERT INTO nervous_grants(id, device, environment, scope_kind, scope_value, risk_max, origins, network, "
                   "live_session, budget, created_at, created_by) VALUES(?, 'home', 'files', 'path_prefix', '/srv/a', "
                   "'persistent', '[\"cli\"]', 0, 0, "
                   "'{\"tasks_per_day\":9,\"operations_per_day\":99,\"outward_per_day\":0}', ?, 'owner_cli')",
                   f"ng_{1:032x}", ON_AT)
