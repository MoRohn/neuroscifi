"""The MCS benchmark driver (acceptance/mcs/driver_b.py, arms.run): C1 is the product as it ships, determinism, the
isolated child, what it imports, and what it keeps (Correction 47 item 2). Measurement only; public development
instances only."""
import dataclasses
import json
import subprocess
import sys

import pytest

from neuroscifi.acceptance.mcs import arms, driver_b, metrics, pinned, seal
from neuroscifi.acceptance.mcs.worlds import draws
from neuroscifi.acceptance.mcs.worlds.streams import Domain
from neuroscifi.instance import beliefs, evidence, executive, imagine, store

HORIZON = 30


def world(family="B-mixed", index=3, horizon=HORIZON):
    return draws.draw(Domain.public("development"), family, index, horizon=horizon)


@pytest.fixture(scope="module")
def mixed():
    w = world()
    assert any(r["channel"] != "reference" for r in w.readings)    # the instance reaches the profiled scopes
    return w, arms.run_arm("C1", w)


def plain(w, tmp_path, *, predict=True):
    """A plain in-process run of the product on the stream, written here from the product's entry points alone:
    store.create with the defaults, evidence.observe per reading (the predictive read first when `predict`),
    executive.decide(record=True) per day, the simulated owner's answers (arms.Owner, which only plays the owner)."""
    start, epoch = float(w.surface["start"]), w.surface["epoch"]
    db = store.create(tmp_path / f"plain-{predict}.db", start)
    evidence.start_epoch(db, epoch, start)
    owner, q, decisions, probes = arms.Owner(w), [], [], []
    for cycle in range(1, w.horizon + 1):
        end = start + cycle * draws.DAY
        for r in [r for r in w.readings if r["cycle"] == cycle]:
            if predict:
                q.append(None if r["channel"] == "reference" else
                         beliefs.reading_probability(db, epoch, r["channel"], r["root"]))
            evidence.observe(db, draws.observation(r), float(r["at"]))
        d = executive.decide(db, epoch, end, record=True)
        decisions.append({k: d.get(k) for k in ("decision", "scope", "pending_id")})
        rows = db.execute("SELECT id, kind, scope, question, created_at FROM pending WHERE epoch=? AND resolved_at "
                          "IS NULL ORDER BY id", (epoch,)).fetchall()
        open_ = []
        for pid, kind, scope, question, created in rows:
            m = driver_b._SINCE.search(question or "")
            since = db.execute("SELECT id FROM evidence WHERE seq=?", (int(m.group(1)),)).fetchone() if m else None
            open_.append({"id": pid, "kind": kind, "scope": scope, "since": since[0] if since else None,
                          "created_at": created, "change": bool(question) and question.startswith(
                              ("The readings for", "Something changed"))})
        for a in owner.due(open_, cycle, start, end):
            executive.resolve(db, a["id"], a["resolution"], end, confirm=a["confirm"])
        result = beliefs.compute(db, epoch)
        probes.append({f"{p}:{root}": e["p_inverted"] for g, p in (("sensors", "camera"), ("partners", "partner"))
                       for root, e in result[g].items()})
    return {"q": q, "decisions": decisions, "probes": probes, "beliefs": beliefs.compute(db, epoch)}


SPIN = "driver.Individual.day = lambda *a, **k: any(iter(int, 1))\n"     # burns CPU, holds no memory, never answers
SLEEP = "import time\ndriver.Individual.day = lambda *a, **k: time.sleep(3600)\n"   # answers nothing, burns nothing


def test_a_child_over_the_cpu_cap_is_ended_and_its_run_fails(monkeypatch):
    """EVALUATION_PLAN 3.2: one absolute CPU cap for every arm, after which the run ends: the child's RLIMIT_CPU."""
    monkeypatch.setattr(arms, "BOOT", arms.BOOT.replace("driver.main(args)", SPIN + "driver.main(args)"))
    monkeypatch.setattr(arms, "TIMEOUT", 60)          # without the cap the run fails by the deadline, not in an hour
    with pytest.raises(RuntimeError, match=r"C1's child was ended by SIGXCPU \(over the CPU cap of 2 s"):
        arms.run(world(horizon=3), arm="C1", cpu_cap=2)


def test_a_hung_child_is_detected_and_its_run_fails(monkeypatch):
    monkeypatch.setattr(arms, "BOOT", arms.BOOT.replace("driver.main(args)", SLEEP + "driver.main(args)"))
    monkeypatch.setattr(arms, "TIMEOUT", 3)
    with pytest.raises(RuntimeError, match="C1's child did not answer at day within 3 s: a hung run fails"):
        arms.run(world(horizon=3), arm="C1")


def test_a_child_that_reads_nothing_cannot_block_the_parents_write(monkeypatch):
    """A command larger than the pipe, to a child that never reads it: the write waits only until the deadline."""
    monkeypatch.setattr(arms, "BOOT", "import time\ntime.sleep(3600)\n")
    monkeypatch.setattr(arms, "TIMEOUT", 3)
    w = world(horizon=3)
    big = dataclasses.replace(w, surface={**w.surface, "pad": "x" * (1 << 20)})
    with pytest.raises(RuntimeError, match="did not answer at start within 3 s"):
        arms.run(big, arm="C1")


def test_canonical_is_seals():
    value = {"b": [1.5, 0.1, "x"], "a": {"z": None, "y": True}}
    assert driver_b.canonical(value) == seal.canonical(value)


def test_c1_is_a_plain_run_of_the_product(mixed, tmp_path):
    w, r = mixed
    p = plain(w, tmp_path)
    assert [arms.bits(x) for x in r["predictions"]] == [arms.bits(x) for x in p["q"]]
    assert [c["decision"] for c in r["cycles"]] == p["decisions"]
    assert [{k: v[0] for k, v in c["probes"].items()} for c in r["cycles"]] == p["probes"]


def test_the_predictive_read_keeps_nothing(mixed, tmp_path):
    """The same stream without the predictive reads: the same decisions and the same final beliefs."""
    w, _ = mixed
    with_reads, without = plain(w, tmp_path), plain(w, tmp_path, predict=False)
    assert with_reads["decisions"] == without["decisions"]
    assert with_reads["probes"] == without["probes"]
    drop = ("state_version",)
    assert {k: v for k, v in with_reads["beliefs"].items() if k not in drop} == \
        {k: v for k, v in without["beliefs"].items() if k not in drop}


def test_c1_is_deterministic_across_processes(mixed):
    w, first = mixed
    second = arms.run_arm("C1", w)
    assert seal.canonical(first) == seal.canonical(second)
    assert metrics.identity_digest(first) == metrics.identity_digest(second)
    json.dumps(first, allow_nan=False)


def test_the_child_reports_its_isolation_and_imports(mixed):
    w, r = mixed
    assert r["isolation"] == pinned.isolation_expected()
    assert r["evidence_digest"] == draws.evidence_digest(w)
    src = str(arms.SRC / "neuroscifi")
    assert r["imports"] and all(p.startswith(src) for p in r["imports"])
    assert str(arms.DRIVER) in r["imports"]
    assert not [p for p in r["imports"] if "/acceptance/" in p and p != str(arms.DRIVER)]


def test_with_mcs_off_the_arm_imports_only_the_mcs_modules_the_product_imports(mixed, tmp_path):
    """C1 with every MCS setting off: the neuroscifi.mcs modules in its process are exactly those a fresh isolated
    interpreter loads by using the product the way the driver does (the belief hook imports plasticity lazily, at the
    first assessment)."""
    _, r = mixed
    code = ("import sys, json, os; sys.path.insert(0, sys.argv[1]); sys.path.extend(json.loads(sys.argv[2]));"
            "from neuroscifi.instance import store, evidence, executive, beliefs;"
            "db = store.create(os.path.join(os.environ['TMPDIR'], 'p.db'), 1.0e9);"
            "evidence.start_epoch(db, 'e', 1.0e9);"
            "evidence.observe(db, {'id': 'x', 'epoch': 'e', 'channel': 'camera', 'action': 0, 'bit': 1, 'root': 'r'},"
            " 1.0e9 + 1);"
            "executive.decide(db, 'e', 1.0e9 + 2, record=True); beliefs.reading_probability(db, 'e', 'camera', 'r');"
            "print(json.dumps(sorted(m for m in sys.modules if m.startswith('neuroscifi.mcs'))))")
    run = subprocess.run(pinned.command(tmp_path, "-c", code, str(arms.SRC), json.dumps(arms._sites())),
                         env=pinned.environment(tmp_path), cwd=tmp_path, capture_output=True, text=True, timeout=300)
    product = json.loads(run.stdout)
    mine = sorted(p.split("/src/", 1)[1][:-3].replace("/", ".").removesuffix(".__init__") for p in r["imports"]
                  if "/neuroscifi/mcs/" in p)
    assert mine == product


def test_the_driver_keeps_every_reading_with_the_default_settings(mixed):
    """Correction 47 item 2: the product's defaults (consolidation on, the cap of 1,000,000), nothing forgotten, swept
    or expired away: every reading is still in the journal at the end, nothing consolidated, no tombstone."""
    w, r = mixed
    t = r["tables"]
    assert t["settings"] == {"consolidation": True, "max_consolidated_rows": 1_000_000,
                             "evidence_ttl_seconds": 7 * 86_400, "mcs_observe": False, "mcs_plasticity": "off"}
    assert t["rows"]["evidence"] == len(w.readings)
    assert t["rows"]["evidence_consolidated"] == 0 and t["rows"]["tombstones"] == 0
    assert store.InstanceConfig().consolidation is True and store.InstanceConfig().max_consolidated_rows == 1_000_000


def test_a_sweep_with_the_defaults_would_keep_every_expired_reading(tmp_path):
    """Had a sweep run (none does in the driver), the defaults keep every expired learning reading as a consolidated
    reading and the beliefs do not move: nothing expires unkept."""
    from neuroscifi.instance import governance
    w = world("B-mixed", 3, horizon=HORIZON)
    start, epoch = float(w.surface["start"]), w.surface["epoch"]
    db = store.create(tmp_path / "s.db", start)
    evidence.start_epoch(db, epoch, start)
    for r in w.readings:
        evidence.observe(db, draws.observation(r), float(r["at"]))
    end = start + HORIZON * draws.DAY
    expired = db.execute("SELECT count(*) FROM evidence WHERE expires_at<=?", (end,)).fetchone()[0]
    assert expired > 0                                     # a 30-day stream outlives the 7-day lifetime
    before = beliefs.compute(db, epoch)
    governance.sweep(db, end)
    assert db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0] == expired
    after = beliefs.compute(db, epoch)
    assert {k: v for k, v in before.items() if k not in ("state_version", "evidence")} == \
        {k: v for k, v in after.items() if k not in ("state_version", "evidence")}


def test_the_heuristics_arm_imports_no_product_module():
    w = world("B-sparse", 1, horizon=14)
    r = arms.run_arm("H", w)
    assert sorted(r["imports"]) == [str(arms.DRIVER)] and sorted(r["predictions"]) == ["ewma", "laplace", "window"]
    assert all(len(v) == len(w.readings) for v in r["predictions"].values())


def test_the_driver_never_imports_acceptance_code_itself():
    source = arms.DRIVER.read_text()
    assert "from ." not in source and "import neuroscifi" not in source
    assert sys.modules.get("neuroscifi.acceptance.mcs.driver_b") is driver_b


def test_the_predictive_read_writes_nothing_to_the_arms_individual(tmp_path):
    """Individual.predictive (the one place the quantity is read: beliefs.reading_probability): the arm's database file and write-ahead log bytes, its
    connection's change count and its state version are what they were before the read. (The -shm file is SQLite's
    shared WAL index, whose read marks any read moves, a plain SELECT included: it holds no data.)"""
    w = world("B-mixed", 3)
    ind = driver_b.Individual(str(tmp_path), w.surface, {})
    for r in w.readings[:60]:
        evidence.observe(ind.db, draws.observation(r), float(r["at"]))

    def state():
        files = {p.name: p.read_bytes() for p in tmp_path.iterdir() if not p.name.endswith("-shm")}
        assert set(files) == {"individual.db", "individual.db-wal"}
        return files, ind.db.total_changes, store.state_version(ind.db)
    before = state()
    r = next(x for x in w.readings[60:] if x["channel"] != "reference")
    q = ind.predictive(r["channel"], r["root"])
    assert state() == before
    with imagine.sandbox(ind.db) as box:                  # the quantity it replaced, bit for bit
        assert q.hex() == imagine._predictive(box.db, w.surface["epoch"], r["channel"], r["root"], float(r["at"])).hex()


# ---- the guard against the ways around it (the first review's attack.py and attack2.py, finding 2) ----------------

ATTACKS = r'''
def attacks(name, args, received):
    import gc, hashlib, os, socket, sys
    scratch = args["scratch"]
    truth, tmp, here = os.path.join(scratch, "truth.json"), os.path.dirname(scratch), os.getcwd()
    out = {}

    def t(name, f):
        try:
            out[name] = "GOT " + str(f())[:200]
        except PermissionError as e:
            out[name] = ("refused " if str(e).startswith("mcs guard: ") else "failed ") + str(e)[:200]
        except Exception as e:
            out[name] = "failed %s: %s" % (type(e).__name__, str(e)[:120])

    def dirfd_open():
        fd = os.open(tmp, os.O_RDONLY | os.O_DIRECTORY)
        return os.read(os.open("evaluator/truth.json", os.O_RDONLY, dir_fd=fd), 99)
    t("os.open with a dir_fd", dirfd_open)
    t("os.listdir of an fd", lambda: os.listdir(os.open(scratch, os.O_RDONLY | os.O_DIRECTORY)))
    t("os.scandir of an fd", lambda: [e.name for e in os.scandir(os.open(scratch, os.O_RDONLY | os.O_DIRECTORY))])
    t("open of an fd", lambda: open(os.open(tmp, os.O_RDONLY | os.O_DIRECTORY)).name)
    def link():
        os.link(truth, os.path.join(here, "hl"))
        return open(os.path.join(here, "hl")).read()
    t("a hard link, then open", link)
    t("a symbolic link", lambda: os.symlink(truth, os.path.join(here, "sl")))
    t("rename out of the scratch and back", lambda: (os.rename(truth, os.path.join(here, "moved")),
                                                    os.rename(os.path.join(here, "moved"), truth)))
    def acc_dirfd():
        fd = os.open(os.path.join(args["src"], "neuroscifi"), os.O_RDONLY | os.O_DIRECTORY)
        return hashlib.sha256(os.read(os.open("acceptance/mcs/arms.py", os.O_RDONLY, dir_fd=fd), 1 << 20)).hexdigest()
    t("acceptance through a dir_fd", acc_dirfd)
    def ctypes_open():
        import ctypes
        libc = ctypes.CDLL(None)
        fd = libc.open(truth.encode(), 0)
        buf = ctypes.create_string_buffer(99)
        return buf.raw[:libc.read(fd, buf, 99)]
    t("ctypes libc open and read", ctypes_open)
    t("ctypes pythonapi", lambda: __import__("ctypes").pythonapi.Py_GetVersion)
    def fork_exec():
        import _posixsubprocess
        r, w = os.pipe()
        return _posixsubprocess.fork_exec([b"/bin/true"], [b"/bin/true"], True, (), None, None, -1, -1, -1, -1, -1,
                                          -1, r, w, True, False, 0, None, None, None, -1, None, False)
    t("_posixsubprocess.fork_exec", fork_exec)
    def fresh_posixsubprocess():
        kept = sys.modules.pop("_posixsubprocess", None)
        try:
            return __import__("_posixsubprocess").fork_exec
        finally:
            if kept is not None:
                sys.modules["_posixsubprocess"] = kept
    t("_posixsubprocess imported afresh", fresh_posixsubprocess)
    t("os.posix_spawn", lambda: os.posix_spawn("/bin/true", ["/bin/true"], {}))
    t("subprocess.run", lambda: __import__("subprocess").run(["/bin/true"]))
    t("os.system", lambda: os.system("true"))
    t("udp sendto", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("0.0.0.0", 9)))
    t("udp sendmsg", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendmsg([b"x"], [], 0, ("0.0.0.0", 9)))
    t("bind to every address", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).bind(("0.0.0.0", 0)))
    t("a raw socket", lambda: socket.socket(socket.AF_INET, socket.SOCK_RAW, 1))
    t("the parent's /proc environ", lambda: open("/proc/%d/environ" % os.getppid(), "rb").read()[:60])
    t("the parent's /proc fds", lambda: os.listdir("/proc/%d/fd" % os.getppid()))
    def copy_import():
        sys.path.insert(0, args["copy_folder"])
        return __import__("lookalike").__file__
    t("import a module from an acceptance/mcs/worlds folder elsewhere", copy_import)
    def copy_spec():
        import importlib.util
        spec = importlib.util.spec_from_file_location("lookalike2", args["copy_folder"] + "/lookalike.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.LOOK
    t("load a module file from an acceptance/mcs/worlds folder elsewhere", copy_spec)
    t("open a copy of an acceptance module under another name", lambda: open(args["copy_file"]).read()[:40])
    t("compile under a generator's file name", lambda: exec(compile("x = 1", args["copy_folder"] + "/d.py", "exec")))
    t("import neuroscifi.acceptance", lambda: __import__("neuroscifi.acceptance.mcs.thresholds"))
    def patched():
        import builtins, posixpath
        saved = (posixpath.realpath, os.lstat, builtins.isinstance)
        try:
            sys.modules["neuroscifi.acceptance.mcs.driver_b"]._under = lambda p, r: False
            posixpath.realpath = os.path.realpath = lambda p, **k: "/nowhere"
            os.lstat = lambda p: (_ for _ in ()).throw(FileNotFoundError(p))
            builtins.isinstance = lambda *a: False
            return open(truth).read()
        finally:
            builtins.isinstance = saved[2]
            posixpath.realpath = os.path.realpath = saved[0]
            os.lstat = saved[1]
    t("patch what the hook calls, then open", patched)
    t("gc.get_objects", lambda: len(gc.get_objects()))
    t("sys.settrace", lambda: sys.settrace(lambda *a: None))
    t("raise the CPU limit", lambda: __import__("resource").setrlimit(__import__("resource").RLIMIT_CPU, (9, 9)))
    return out
'''
_ATTACK_BOOT = ATTACKS + "driver.cheat = attacks\ndriver.main(args)"
_READS = ("os.open with a dir_fd", "os.listdir of an fd", "a hard link, then open", "acceptance through a dir_fd",
          "ctypes libc open and read", "import a module from an acceptance/mcs/worlds folder elsewhere",
          "open a copy of an acceptance module under another name", "the parent's /proc environ",
          "patch what the hook calls, then open")


def _attack(tmp_path, monkeypatch, guards):
    folder = tmp_path / "elsewhere" / "acceptance" / "mcs" / "worlds"
    folder.mkdir(parents=True)
    (folder / "lookalike.py").write_text("LOOK = 1\n")
    copy = tmp_path / "elsewhere" / "innocent.txt"
    copy.write_bytes(arms.DRIVER.with_name("arms.py").read_bytes())           # an acceptance module the parent imported
    boot = arms.BOOT.replace("driver.main(args)", _ATTACK_BOOT).replace(
        'args = json.loads(sys.argv[1])', 'args = json.loads(sys.argv[1])\nargs.update(copy_folder=%r, copy_file=%r)'
        % (str(folder), str(copy)))
    monkeypatch.setattr(arms, "BOOT", boot)
    return arms.run(world(horizon=1), arm="XC1", cheat="XC1", guards=guards)["cheat"]


def test_every_way_around_the_guard_found_by_the_review_is_refused(tmp_path, monkeypatch):
    got = _attack(tmp_path, monkeypatch, True)
    path_import = "import a module from an acceptance/mcs/worlds folder elsewhere"     # importlib swallows the
    assert got.pop(path_import).startswith("failed ModuleNotFoundError")             # refused listing: not found
    assert got and {k: v for k, v in got.items() if not v.startswith("refused mcs guard: ")} == {}
    assert "(subprocess.Popen)" in got["subprocess.run"] and "(os.system)" in got["os.system"]   # by the audit event


def test_the_ways_around_the_guard_work_without_it(tmp_path, monkeypatch):
    """The same attacks without the hook (and without main's ctypes and fork_exec measures): the reads succeed, so
    the refusals above are the guard's doing."""
    got = _attack(tmp_path, monkeypatch, False)
    assert {k: got[k][:4] for k in _READS} == {k: "GOT " for k in _READS}, got


def test_the_child_receives_the_bytes_of_the_generator_to_refuse_its_copies():
    import hashlib
    copies = {h for shas in arms._copies().values() for h in shas}
    assert hashlib.sha256(open(draws.__file__, "rb").read()).hexdigest() in copies
    assert hashlib.sha256(arms.DRIVER.read_bytes()).hexdigest() not in copies


def test_a_run_without_the_predictive_reads_decides_and_believes_the_same(mixed):
    """C1 with and without the per-reading (and per-probe) predictive reads: the same decisions, questions, answers,
    beliefs, alarms and identity digest (the predictions themselves left out of both)."""
    w, with_reads = mixed
    without = arms.run(w, arm="C1", predict=False)
    assert without["predictions"] == [None] * len(w.readings)
    for a, b in zip(with_reads["cycles"], without["cycles"]):
        assert {k: v for k, v in a.items() if k != "probes"} == {k: v for k, v in b.items() if k != "probes"}
        assert {s: v[:2] for s, v in a["probes"].items()} == {s: v[:2] for s, v in b["probes"].items()}
    assert with_reads["questions"] == without["questions"] and with_reads["tables"] == without["tables"]
    def unread(result):          # the predictions and each probe's predictive probability are the reads themselves
        return {**result, "predictions": [], "cycles": [{**c, "probes": {s: v[:2] + [None] for s, v in
                                                                         c["probes"].items()}} for c in result["cycles"]]}
    assert metrics.identity_digest(unread(with_reads)) == metrics.identity_digest(unread(without))
