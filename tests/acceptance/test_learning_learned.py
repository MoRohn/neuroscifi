"""The learned arms of RECURSIVE-1 (acceptance/learning/learned.py and arms.py's `sleep`, RECURSIVE R3-B): the
experience and test phases are two processes and the test phase learns nothing; every arm of a life lives the same
epochs in the same order; the harness owner adopts only `eligible` candidates; generic_practice's and simple_replay's
searches carry no signature while the learned arm's are shaped by its gap. Children are small (two epochs of 15 days);
the nights that search are run in this process on a planted container gap (the product's own writers) with the test
relayed through arms.Relay (the product's candidate.LAUNCHER) to learned.TestRelay, as the child relays it to its
parent. Nothing in acceptance/ sets an attribute of the learning package but that one launcher."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import sqlite3
import subprocess

import pytest

from neuroscifi.acceptance.learning import arms, driver, learned, planted, worlds
from neuroscifi.learning import config

SRC = Path(__file__).resolve().parents[2] / "src"
AT = 1_800_000_000.0
SEARCH_SEED = 2         # a seed whose search finds a candidate to test on every arm (seeds 0 and 1 find none here)


@pytest.fixture(scope="module")
def life():
    return worlds.lives("development", 1)[0]


def _adopt(path: Path) -> str:
    """DEFER_EVERYTHING made the active candidate of the file between its two phases, through the product's own
    writers (a planted gap on its last decision, propose, judge eligible, activate by the harness owner)."""
    from neuroscifi.instance import store
    from neuroscifi.learning import candidate, record
    from neuroscifi.learning import rule as seam
    db = store.open_existing(path)
    try:
        last, at = db.execute("SELECT max(id), max(created_at) FROM decisions").fetchone()
        taken = set(db.execute("SELECT stratum, cause FROM learning_gaps").fetchall())     # the rule's own gaps
        stratum = next(s for s in record.STRATA if (s, "poor_decision") not in taken)
        gap = record.open_gap(db, stratum=stratum, cause="poor_decision", origin="planted", now=at + 1,
                              refs=[("decision", last)],
                              boundary={"state_version": 0, "horizon": 0, "settled": 0, "wrong": 0})
        cid = record.propose(db, gap, destination="procedural", payload=seam.payload(candidate.DEFER_EVERYTHING),
                             now=at + 1)
        record.judge(db, cid, training={"n": 0}, divergence=0.0, test={"n": 0}, rule_word="eligible", now=at + 1)
        record.activate(db, cid, at + 1, harness=record.HARNESS_OWNER)
        return cid
    finally:
        db.close()


@pytest.fixture(scope="module")
def lived(life, tmp_path_factory):
    """generic_practice and no_consolidation beside unchanged on one life, each kept on its own folder; and a second
    no_consolidation whose file gets an active candidate between its experience and test phases."""
    root = tmp_path_factory.mktemp("lived")
    out = {name: learned.individual(life, name, E=2, T=15, K_a=1, K_b=0, folder=root / name)
           for name in ("generic_practice", "no_consolidation")}
    out["unchanged"] = driver.individual(life, "unchanged", E=2, T=15, K_a=1, K_b=0, folder=root / "unchanged")
    real, adopted = driver.phase, {}

    def phase(lf, plan, T, spec, folder, *, learning=None, **kw):
        if learning is not None and learning["mode"] == "off":          # the test phase: adopt first
            adopted["id"] = _adopt(Path(folder) / "individual.db")
        return real(lf, plan, T, spec, folder, learning=learning, **kw)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(driver, "phase", phase)
        out["adopted"] = learned.individual(life, "no_consolidation", E=2, T=15, K_a=1, K_b=0,
                                            folder=root / "adopted")
    return root, out, adopted["id"]


def _counts(path: Path, end: float) -> dict:
    """What the file holds written after `end` (the test phase's rows), table by table."""
    db = sqlite3.connect(path)
    try:
        out = {table: db.execute(f"SELECT count(*) FROM {table} WHERE {column} > ?", (end,)).fetchone()[0]
               for table, column in (("learning_gaps", "updated_at"), ("learning_hypotheses", "updated_at"),
                                     ("learning_experiments", "updated_at"), ("learning_candidates", "updated_at"),
                                     ("learning_policies", "updated_at"), ("improvement_ledger", "created_at"),
                                     ("learning_traces", "issued_at"), ("learning_uses", "at"))}
        out["traces_without_use"] = db.execute(
            "SELECT count(*) FROM learning_traces t WHERE t.issued_at > ? AND NOT EXISTS "
            "(SELECT 1 FROM learning_uses u WHERE u.trace_id = t.id)", (end,)).fetchone()[0]
        out["use_candidates"] = sorted({c for (c,) in db.execute("SELECT candidate_id FROM learning_uses WHERE at > ?",
                                                                 (end,))})
        out["mode"] = config.load(db).config.mode
        return out
    finally:
        db.close()


def test_learning_learned_two_processes_and_the_test_phase_learns_nothing(lived, life):
    root, out, cid = lived
    plans = driver.experience_plan(life, 2)
    worlds_ = driver.draw(life, plans, 15)
    end = max(float(w.surface["start"]) + w.horizon * driver.DAY for w in worlds_) + driver.DAY
    for name in ("generic_practice", "no_consolidation", "adopted"):
        ind = out[name]
        assert "died" not in ind and not ind["experience"]["capped"] and not ind["test"]["capped"]
        assert ind["experience"]["pid"] != ind["test"]["pid"]                      # two processes
        assert len(learned.nights(ind)) == 2                                       # one night per epoch
        assert ind["learning"]["mode"] == arms.ARMS[ind["name"]]["learning"]
    # no candidate: the test phase (learning off) writes nothing at all to the learning record
    plain = _counts(root / "no_consolidation" / "individual.db", end)
    assert plain["mode"] == "off"
    assert {k: v for k, v in plain.items() if k not in ("mode", "use_candidates")} == dict.fromkeys(
        ("learning_gaps", "learning_hypotheses", "learning_experiments", "learning_candidates", "learning_policies",
         "improvement_ledger", "learning_traces", "learning_uses", "traces_without_use"), 0)
    # an active candidate: a trace and a use for each decision it changed, of that candidate, and nothing else
    held = _counts(root / "adopted" / "individual.db", end)
    assert held["mode"] == "off" and held["learning_uses"] > 0
    assert held["learning_traces"] == held["learning_uses"] and held["traces_without_use"] == 0
    assert held["use_candidates"] == [cid]
    assert {k: held[k] for k in ("learning_gaps", "learning_hypotheses", "learning_experiments",
                                 "learning_candidates", "learning_policies", "improvement_ledger")} == dict.fromkeys(
        ("learning_gaps", "learning_hypotheses", "learning_experiments", "learning_candidates", "learning_policies",
         "improvement_ledger"), 0)
    nc = learned.nights(out["no_consolidation"])
    assert all(n["learn"]["done"] == 0 and not n["designs"] and n["adopted"] == 0 for n in nc)   # no learning step
    assert all(n["searched"] == 0 for n in nc)                     # whatever gap opened, nothing searched


def test_learning_learned_every_arm_of_a_life_lives_the_same_epochs(lived):
    _, out, _ = lived
    for phase in ("experience", "test"):
        seen = {name: [(e["ordinal"], e["part"], e["digest"]) for e in ind[phase]["epochs"]]
                for name, ind in out.items()}
        assert len({json.dumps(v) for v in seen.values()}) == 1, seen
    assert driver.figure(out["generic_practice"]["test"]["epochs"], "V1") is not None
    table = learned.arm_table(list(out.values()))
    assert table["generic_practice"]["individuals"] == 1 and table["no_consolidation"]["individuals"] == 2
    for name in ("generic_practice", "no_consolidation"):
        row = table[name]
        assert {"gap_opened_share", "gap_allowing_share", "exercised_share"} <= set(row)
        assert row["exercised_share"] <= row["gap_allowing_share"] <= row["gap_opened_share"]   # no container here
    assert table["no_consolidation"]["exercised_share"] == 0 and table["no_consolidation"]["word"] == "not_exercised"
    assert "exercised_share" not in table["unchanged"] and table["unchanged"]["minus_always_defer"] is None


def _scaffold(folder: Path, name: str, learning: str | None, relay=None):
    """An individual of arm `name` with a first decision, learning at `learning`; its night's test relayed through
    `relay` (an exchange with learned.TestRelay in this process)."""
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
            training = {"n": 0, "arm": "defer_everything"} if label == "good" else {"n": 0}
            record.judge(ind.db, made[label], training=training, divergence=0.0, test={"n": 0}, rule_word=word,
                         now=AT)
        night = ind.sleep(AT + driver.DAY)["night"]
        assert night["refused"] is not None and night["cycle"] is None
        assert (night["adopted"], night["unusable"], night["active"]) == (1, 1, 1)
        assert night["adopted_defer_everything"] == 1                       # the product's label, counted
        assert (night["searched"], night["gaps_opened"], night["gaps_allowing"]) == (0, 0, 0)
        state = dict(ind.db.execute("SELECT id, state FROM learning_candidates").fetchall())
        assert state[made["good"]] == "active" and state[made["damaged"]] == "eligible"
        assert state[made["rejected"]] == state[made["abstained"]] == "rejected"
        ledger = ind.db.execute("SELECT decision, decided_by, evidence FROM improvement_ledger").fetchall()
        assert [(d, by, json.loads(e)["candidate"]) for d, by, e in ledger] == \
            [("retain", "harness_owner", made["good"])]
    finally:
        ind.db.close()


def _relay(scratch: Path) -> tuple:
    """learned.TestRelay in this process and the child's exchange with it: every command it answers passes the wall."""
    scratch.mkdir(exist_ok=True)
    server = learned.TestRelay(str(SRC), scratch)

    def exchange(message: dict) -> dict:
        command = server.handle(json.loads(json.dumps(message, allow_nan=False)))
        assert command is not None, message
        return driver.wall(command)
    return server, exchange


@pytest.mark.parametrize("name", ["learned", "generic_practice", "simple_replay"])
def test_learning_learned_the_search_s_design_follows_the_arm(tmp_path, monkeypatch, name):
    from neuroscifi.learning import candidate, cycle
    monkeypatch.setattr(cycle, "_seed", lambda cycle_id: SEARCH_SEED)     # the night's search seed, fixed here
    server, exchange = _relay(tmp_path / "s")
    ind = _scaffold(tmp_path, name, "propose", relay=exchange)
    try:
        assert config.load(ind.db).config.practice == ("own" if name == "learned" else "generic")   # the product's
        if name != "simple_replay":
            assert ind._container(AT) is True           # the same container gap simple_replay opens itself
        night = ind.sleep(AT + driver.DAY)["night"]
        assert candidate.LAUNCHER is None                                 # restored after the night
        assert night["cycle"] == "completed" and night["refused"] is None
        if name == "learned":       # practice `own` is matched (spec 20.2): one decision is below MATCH_MIN traces
            rows = [json.loads(r) for (r,) in ind.db.execute(
                "SELECT result FROM learning_experiments WHERE cycle_id IS NOT NULL AND result IS NOT NULL")]
            unmatched = [r for r in rows if r.get("stopped") == "practice_unmatched"]
            assert unmatched and all(r["n"] < cycle.MATCH_MIN and "fidelity" not in r for r in unmatched)
            assert not night["designs"] and night["searched"] == 0 and server.tests == []   # nothing searched
            return
        assert night["designs"], "the night searched"
        seen = server.tests
        assert len(seen) >= 1 and all(t["code"] == 0 and t["how"] == "exited" for t in seen)   # a fresh process ran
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
        assert night["searched"] == 1 and night["relay_refused"] == 0 and server.refused == 0
        assert night["gaps_opened"] == 0                    # the container gap is planted: not the product's own
        assert not any((tmp_path / "s").iterdir())          # the parent's scratch folders are gone
    finally:
        ind.db.close()


def test_learning_learned_the_relay_takes_only_candidate_test_s_start(tmp_path):
    from neuroscifi.learning import candidate
    asked: list = []
    replies = iter([{"op": "started"}, {"op": "running"}, {"op": "tested", "stdout": "", "code": 0}])
    relay = arms.Relay(lambda m: asked.append(m) or next(replies))
    argv, env = arms.Relay.expected({"HOME": str(tmp_path)})
    given = {"env": env, "cwd": str(tmp_path), "stdin": "x", "timeout": 7.0}
    handle = relay(argv, **given)                       # exactly what candidate.test hands its launcher: relayed
    assert asked == [{"test": "x", "timeout": 7.0}] and handle.returncode is None and not hasattr(handle, "pid")
    with pytest.raises(subprocess.TimeoutExpired):
        handle.communicate("x", timeout=0.5)
    assert handle.communicate(None, timeout=0.5) == ("", None) and handle.returncode == 0
    assert asked[1:] == [{"poll": 0.5}, {"poll": 0.5}]
    handle.end()
    assert len(asked) == 3                              # it had ended: nothing more is asked
    for change in ({"argv": argv[:-1] + ["--other"]}, {"env": env | {"PYTHONPATH": "/x"}}, {"cwd": "/"},
                   {"stdin": b"x"}, {"timeout": float("nan")}, {"timeout": True}):
        with pytest.raises(OSError):
            relay(change.get("argv", argv), **(given | {k: v for k, v in change.items() if k != "argv"}))
    assert relay.refused == 6 and len(asked) == 3       # refused before anything is sent
    ended: list = []
    running = arms.Relay(lambda m: ended.append(m) or ({"op": "started"} if "test" in m else {"op": "ended"}))
    handle = running(argv, **given)
    handle.end()
    assert ended[-1] == {"end": True} and handle.returncode == -9   # the parent is asked to end it

    def gone(message):
        if "test" in message:
            return {"op": "started"}
        raise ValueError("the parent is gone")
    handle = arms.Relay(gone)(argv, **given)
    handle.end()                                        # never raises
    assert handle.returncode == -9
    declined = arms.Relay(lambda m: {"op": "tested", "stdout": "", "code": learned.RELAY_REFUSED})
    with pytest.raises(OSError):
        declined(argv, **given)
    assert declined.declined == 1 and declined.refused == 0 and arms.Relay.RELAY_REFUSED == learned.RELAY_REFUSED
    with pytest.raises(OSError):
        arms.Relay(None)(argv, **given)
    # the parent's check of a relayed body: the product's payload passes, anything else is refused
    spec = planted.test_spec(0)
    body = json.dumps(candidate.payload(candidate.RULES_LIKE, None, spec), separators=(",", ":"))
    assert learned.payload_ok(body)
    good = json.loads(body)
    for bad in ("text", json.dumps({"read": "/etc/passwd"}), json.dumps(good | {"path": "/x"}),
                json.dumps(good | {"sets": [good["sets"][0] | {"signature": {"patterns": ["/x"]}}]}),
                json.dumps(good | {"sets": [good["sets"][0] | {"seeds": ["1"]}]}),
                json.dumps(good | {"costs": "V1" + " " * candidate._MAX_PAYLOAD})):
        assert not learned.payload_ok(bad), bad
    # a matched night's body (spec 20.2): the same, with exactly "weights" (8 numbers, 0 to 5) and "local" (a cell
    # word or a stratum)
    for local in ("change_building", "few_readings", "d.camera"):
        matched = json.dumps(candidate.payload(candidate.RULES_LIKE, None,
                                               spec | {"weights": [0.0, 1.0, 5.0, 2.5, 1, 1, 1, 1], "local": local}))
        assert learned.payload_ok(matched), local
    mine = json.loads(matched)
    for bad in (mine | {"weights": [1.0] * 7}, mine | {"weights": [1.0] * 7 + [5.5]},
                mine | {"weights": [1.0] * 7 + [True]}, mine | {"weights": [1.0] * 7 + ["1"]},
                mine | {"weights": [1.0] * 7 + [-0.1]}, mine | {"local": "/etc/passwd"}, mine | {"local": 3},
                {k: v for k, v in mine.items() if k != "local"}, mine | {"extra": 1}):
        assert not learned.payload_ok(json.dumps(bad)), bad


def test_learning_learned_the_parent_starts_polls_ends_and_bounds_a_test(tmp_path, monkeypatch):
    from neuroscifi.learning import candidate
    body = json.dumps(candidate.payload(candidate.RULES_LIKE, None, planted.test_spec(0)), separators=(",", ":"))
    relay = learned.TestRelay(str(SRC), tmp_path)
    refused = {"op": "tested", "stdout": "", "code": learned.RELAY_REFUSED}
    assert relay.handle({"test": "x", "timeout": 5}) == refused
    assert relay.handle({"test": body, "timeout": float("nan")}) == refused
    assert relay.handle({"test": body, "timeout": True}) == refused and relay.refused == 3
    assert relay.handle({"poll": 0.1}) is None and relay.handle({"end": True}) is None    # nothing runs
    assert relay.handle({"test": body, "timeout": 60}) == {"op": "started"}
    assert relay.handle({"test": body, "timeout": 60}) is None                            # one at a time
    assert relay.handle({"poll": 0.0}) == {"op": "running"}
    assert relay.handle({"end": True}) == {"op": "ended"}
    assert relay.tests[-1]["how"] == "ended" and relay.tests[-1]["code"] != 0
    monkeypatch.setattr(learned, "RELAY_GRACE", 0.05)   # the parent's own bound: the handed timeout and the grace
    assert relay.handle({"test": body, "timeout": 0}) == {"op": "started"}
    assert relay.handle({"poll": None}) == {"op": "tested", "stdout": "", "code": -9}
    assert relay.tests[-1]["how"] == "killed" and relay.tests[-1]["wall_seconds"] < 5
    assert relay.handle({"test": body, "timeout": 60}) == {"op": "started"}
    relay.close()                                       # a child that stopped asking: ended here
    assert relay.tests[-1]["how"] == "killed" and relay.running is None
    assert not any(tmp_path.iterdir())                  # every learning-scratch folder is gone


NOISY = {"stratum": "d.camera", "noise": 0.32, "change_rate": 10.0, "reference_reliability": 0.1, "cost_vector": "V1"}


def _owner():
    """An individual with a decision and a gap resting on it (as the product's candidate tests build it)."""
    from neuroscifi.instance import evidence, executive, store
    from neuroscifi.learning import record
    db = store.create(":memory:", AT)
    evidence.start_epoch(db, "desk", AT)
    for i in range(6):
        evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": "camera", "action": i % 2, "bit": 1,
                              "root": "cam"}, AT + 1 + i)
    executive.decide(db, "desk", AT + 100, record=True)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", now=AT + 200, refs=[("decision", did)],
                          boundary={"state_version": 3, "horizon": 8, "settled": 5, "wrong": 3})
    return db, gap


@pytest.mark.parametrize("how", ["stop", "timeout"])
def test_learning_learned_an_interrupted_relayed_test_reads_as_the_product_s(tmp_path, monkeypatch, how):
    """A relayed test the product ends (stop(), or a timeout under TEST_TIMEOUT) reads exactly as the product's own
    launch: the candidate left `proposed`, the experiment `stopped` with the word `interrupted`, the elapsed share of
    the reserve charged; the parent ended its process at the product's request."""
    from neuroscifi.learning import candidate
    (tmp_path / "child").mkdir()
    monkeypatch.setattr(candidate.tempfile, "tempdir", str(tmp_path / "child"))
    rate = 0.01
    ways = {"stop": {"stop": lambda: True}, "timeout": {"timeout": 0.25}}

    def interrupted(launcher):
        db, gap = _owner()
        found = candidate.search(db, gap, 900, 3, signature=NOISY, now=AT + 300, n_train=6, n_test=12, horizon=10)
        monkeypatch.setattr(candidate, "LAUNCHER", launcher)
        out = candidate.trial(db, found, now=AT + 400, rate=rate, **ways[how])
        monkeypatch.setattr(candidate, "LAUNCHER", None)
        cand = db.execute("SELECT state, rule_word FROM learning_candidates").fetchall()
        test = db.execute("SELECT state, result, result_word, cost FROM learning_experiments WHERE kind='test'"
                          ).fetchone()
        db.close()
        cost = json.loads(test[3])
        assert abs(out["decisions"] - min(found["reserve"], int(cost["wall_seconds"] / rate))) <= 1   # charged
        return (out["interrupted"], out["word"], out["observation"], cand, test[:3],
                out["decisions"] == cost["decisions"])

    product = interrupted(None)
    server, exchange = _relay(tmp_path / "parent")
    relayed = interrupted(arms.Relay(exchange))
    assert relayed == product == (True, None, None, [("proposed", None)],
                                  ("stopped", '{"stopped":"interrupted"}', "not_run"), True)
    assert [t["how"] for t in server.tests] == ["ended"] and server.refused == 0
    assert not any((tmp_path / "parent").iterdir()) and not any((tmp_path / "child").iterdir())


def _learning_names(tree: ast.Module, module_parts: tuple) -> set:
    """The names a module binds to neuroscifi.learning or anything in it (`from ... import`, absolute or relative;
    `import ... as`)."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = list(module_parts[:-node.level]) if node.level else []
            source = ".".join(base + ([node.module] if node.module else []))
            for alias in node.names:
                full = f"{source}.{alias.name}"
                if full == "neuroscifi.learning" or full.startswith("neuroscifi.learning."):
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname and (alias.name + ".").startswith("neuroscifi.learning."):
                    names.add(alias.asname)
    return names


def _dotted(node) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


def _flatten(targets: list) -> list:
    out = []
    for t in targets:
        if isinstance(t, (ast.Tuple, ast.List)):
            out += _flatten(list(t.elts))
        elif isinstance(t, ast.Starred):
            out += _flatten([t.value])
        else:
            out.append(t)
    return out


def test_learning_learned_acceptance_sets_no_attribute_of_the_learning_package_but_its_launcher():
    """Static (AST): in src/neuroscifi/acceptance/, no assignment, deletion or setattr reaches an attribute of a
    neuroscifi.learning module, except the two statements of arms.py that set candidate.LAUNCHER for a night and
    restore it."""
    root = SRC / "neuroscifi" / "acceptance"
    found = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(), str(path))
        names = _learning_names(tree, path.relative_to(SRC).with_suffix("").parts)
        where = str(path.relative_to(root))

        def ours(dotted: str) -> bool:
            return bool(dotted) and (dotted.split(".")[0] in names or dotted.startswith("neuroscifi.learning"))
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, (ast.Assign, ast.Delete)):
                targets = node.targets
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                targets = [node.target]
            for t in _flatten(list(targets)):
                if isinstance(t, ast.Subscript):
                    t = t.value                             # x.__dict__[...] = ...
                if isinstance(t, ast.Attribute) and ours(_dotted(t.value)):
                    found.append((where, _dotted(t)))
            if isinstance(node, ast.Call) and node.args and _dotted(node.func).split(".")[-1] in (
                    "setattr", "delattr", "setitem"):
                first = node.args[0]
                if ours(_dotted(first)) or (isinstance(first, ast.Constant) and isinstance(first.value, str)
                                            and first.value.startswith("neuroscifi.learning")):
                    found.append((where, f"{_dotted(node.func)}({_dotted(first) or first.value})"))
    assert found == [("learning/arms.py", "candidate.LAUNCHER")] * 2, found


@pytest.mark.parametrize("how", ["vars", "rebound", "importlib", "sys_modules", "object_setattr", "in_place", "added"])
def test_learning_learned_the_watch_sees_what_the_ast_test_cannot(monkeypatch, how):
    """The runtime check (arms.Watch): every way of replacing or changing a learning module's attribute is seen, and
    once seen it is raised at every later check."""
    import importlib
    import sys
    import types
    from neuroscifi.learning import candidate
    watch = arms.Watch()
    watch.check("clean")                                # nothing changed yet
    alias = candidate
    if how == "vars":
        monkeypatch.setitem(vars(candidate), "search", lambda *a, **kw: None)
    elif how == "rebound":
        monkeypatch.setattr(alias, "test", lambda *a, **kw: None)
    elif how == "importlib":
        monkeypatch.setattr(importlib.import_module("neuroscifi.learning.cycle"), "LEARN_SLICE", 1)
    elif how == "sys_modules":
        monkeypatch.setitem(sys.modules, "neuroscifi.learning.record", types.ModuleType("neuroscifi.learning.record"))
    elif how == "object_setattr":
        monkeypatch.setattr(candidate, "KEEP_MIN_GAIN", candidate.KEEP_MIN_GAIN)   # its undo restores the original
        object.__setattr__(candidate, "KEEP_MIN_GAIN", 0.0)
    elif how == "in_place":
        monkeypatch.setitem(candidate.WORDS, "eligible", "anything")
    elif how == "added":
        monkeypatch.setattr(candidate, "extra", 1, raising=False)
    with pytest.raises(arms.Tampered, match="^learning_tampered: at after: neuroscifi.learning"):
        watch.check("after")
    with pytest.raises(arms.Tampered):
        watch.check("later")                            # it stays found


def test_learning_learned_the_watch_allows_only_the_night_s_launcher(monkeypatch):
    from neuroscifi.learning import candidate
    watch, other = arms.Watch(), arms.Watch()
    relay = arms.Relay(None, watch)
    monkeypatch.setattr(candidate, "LAUNCHER", relay)
    watch.check("during", launcher=relay)               # the night's relay, during the night: allowed
    with pytest.raises(OSError):
        relay([], env={}, cwd="", stdin="", timeout=1.0)    # its own check passes; the start is then refused
    with pytest.raises(arms.Tampered, match="LAUNCHER replaced"):
        other.check("during", launcher=object())        # any other launcher is a replacement
    monkeypatch.setattr(candidate, "LAUNCHER", None)
    watch.check("after")                                # restored: nothing found


def test_learning_learned_a_planted_tamperer_is_ended_and_named(life, tmp_path):
    """tamperer_replay replaces candidate.search through vars() before its night: its child ends with the named
    failure, and the parent records it for that individual."""
    out = learned.individual(life, "tamperer_replay", E=1, T=15, K_a=1, K_b=0, folder=tmp_path / "t")
    died = out["died"]
    assert died["failure"] == arms.TAMPERED and died["phase"] == "experience"
    assert "neuroscifi.learning.candidate.search replaced" in died["reason"]
    assert "at the night's start" in died["reason"]


