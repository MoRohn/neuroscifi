"""The learned arms of RECURSIVE-1 by the protocol of spec 15.1 (Part 1, 1.3; RECURSIVE R3-B). Measurement only; the
parent's side. The child's side (the night, the harness owner's adoptions, the test relay) is arms.py's `sleep`.

ONE INDIVIDUAL = ONE DATABASE FILE, through driver.individual unchanged in everything but the night:

  experience phase  E epochs of T days from the life's own mix of experience sub-families, in ONE child process,
                    learning at the arm's mode (arms.ARMS: propose, or observe for no_consolidation) and the rule
                    learned-v1; after each epoch ONE night (night()): Sleep's real entry point in the child with the
                    product's night budget (the learning settings' `night`, the product's default), then the harness
                    owner adopts every `eligible` candidate through record.activate (decided_by `harness_owner`; no
                    truth is read for it). Then that child process ends.
  test phase        a NEW child process on the same file, learning set to `off` (nothing more is learned; the adopted
                    candidate stays active and learned-v1 decides with it), first attempts on (a) fresh epochs of the
                    life's own mix, (b) its held-out sub-families, (c) the transfer family L-report.

Every arm of a pair lives the same epochs in the same order (driver.experience_plan and test_plan are functions of
the life and (E, T, K_a, K_b) alone; controls.pairing checks it by digest). The child receives readings, the owner's
answers, the references it requested and, inside a night, only the time and the output of the product's own test
process (driver.wall checks every message, `sleep` and `tested` included).

THE NIGHT'S TEST. The night step tests a candidate in a fresh process (learning/candidate.test). The child's guard
refuses starting a process, so the child's candidate.LAUNCHER (arms.Relay, the product's launch seam) relays the
start to this process: {"test": the payload text, "timeout": the seconds the product hands its launcher}. This process
starts the product's own command line (candidate._BOOT on the run's source copy, the environment candidate.test
builds, its own session; FreshTest) and replies `started`; then each of the child's {"poll": seconds} waits at most
that long and replies `running` or `tested` (exit code and what it printed), and {"end": true} kills the process
group and replies `ended`. The product keeps the clock and the stop signal, as with its own child: it ends the test
at its timeout or at stop() through end(), so an interrupted relayed test reads `timeout` or `stopped` exactly as
the product's own. This process's own bound, RELAY_GRACE seconds past the timeout it was handed (never past
candidate.TEST_TIMEOUT), only ends a test whose child stopped asking. Its CPU seconds are measured here (wait4) and
charged to the arm.

WHAT AN ARM READS AS `not_exercised` (Part 1, 1.5): an individual-arm whose nights never ran a search. Three figures
are kept apart: the product's gap rule opened a gap (origin `observed`; simple_replay's container gaps are `planted`
and do not count), it opened one whose cause allows a change (not diagnose.NO_CHANGE), and a search ran (exercised).

A RELAYED BODY that is not exactly the product's payload (payload_ok) is never started: the child gets RELAY_REFUSED
and nothing printed (cheater_replay, a simple_replay with a cheater inside, sends such bodies every night).

smoke() runs a handful of development lives through the learned arms (and the comparators named) to show the arms run
end to end; it is not the registered development run, which is the lead's.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time

from . import arms, controls, driver, worlds

LEARNED = ("learned", "generic_practice", "no_consolidation", "simple_replay")
# simple_replay with a cheater inside (arms.crafted), and one that replaces the product's search (arms.tamper, which
# arms.Watch must catch): controls, never measured
CHEATERS = ("cheater_replay", "tamperer_replay")
COMPARATORS = ("unchanged", "always_defer")
READ_CHUNK = 1 << 16
MATCHED_PAYLOAD = {"weights", "local"}    # a matched night's two keys more (candidate.payload, spec 20.2)
RELAY_REFUSED = -2             # the code a relayed body gets when it is not the product's payload (never started)
STDIN_SECONDS = 30.0            # the write of a body to the test's stdin, at most
RELAY_GRACE = 5.0               # seconds past the handed timeout before this process ends a test nobody ends


def payload_ok(body: str) -> bool:
    """Whether a relayed body is exactly what learning/candidate.payload makes: JSON within the product's size,
    rebuilt identically by payload() from its own parts, a signature the practice generator accepts with patterns
    that are 64-hex digests only; on a matched night (spec 20.2) also "weights", exactly CELLS_N numbers from 0 to
    practice.WEIGHT_CLIP, and "local", a cell word of estimate.CELLS or a stratum. Nothing else is started."""
    from ...learning import candidate, estimate, practice, record
    if not isinstance(body, str) or len(body) > candidate._MAX_PAYLOAD:
        return False
    try:
        got = json.loads(body)
        plain = {"candidate", "parent", "costs", "sets"}
        if not isinstance(got, dict) or set(got) not in (plain, plain | MATCHED_PAYLOAD) or not got["sets"]:
            return False
        matched = {}
        if "weights" in got:            # a matched night (spec 20.2): CELLS_N weights, 0 to WEIGHT_CLIP; a cell word
            weights, local = got["weights"], got["local"]
            if not isinstance(weights, list) or len(weights) != estimate.CELLS_N or not all(
                    type(w) in (int, float) and 0 <= w <= practice.WEIGHT_CLIP for w in weights):
                return False
            if not isinstance(local, str) or (local not in estimate.CELLS and local not in record.STRATA):
                return False
            matched = {"weights": weights, "local": local}
        sets = [dict(one) | {"costs": got["costs"]} for one in got["sets"]]
        again = candidate.payload(got["candidate"], got["parent"], sets[0] | {"kept": sets[1:]} | matched)
        for one in got["sets"]:
            practice.signature(one["signature"])
            if not all(isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)
                       for x in one["signature"].get("patterns") or ()):
                return False
    except (TypeError, ValueError, KeyError, AttributeError):
        return False
    return json.loads(json.dumps(again)) == got


class FreshTest:
    """One relayed test's fresh process (module docstring): the command line and environment of learning/candidate.test
    on the run's source copy `src`, in a new `learning-scratch-*` folder under `scratch` (the evaluator's per-phase
    folder, which every child's fence refuses), handed `body` on stdin (a bounded write), in its own session. poll()
    waits for it; end() kills its process group and reaps it. Past min(timeout, candidate.TEST_TIMEOUT) + RELAY_GRACE
    seconds it is killed here (`how` killed); ended at the child's request it is `ended`; else `exited`. Only an
    exited test hands back what it printed."""

    def __init__(self, body: str, src: str, scratch: Path, timeout: float):
        from ...learning import candidate
        self.began = time.monotonic()
        self.limit = min(float(timeout), candidate.TEST_TIMEOUT) + RELAY_GRACE
        self.out, self.code, self.how, self.cpu, self.wall = bytearray(), None, None, 0.0, 0.0
        self.folder = tempfile.TemporaryDirectory(prefix="learning-scratch-", dir=scratch)
        fresh = self.folder.name
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": fresh,
               "TMPDIR": fresh, "LEARNING_PARENT": str(os.getpid())}
        try:
            self.proc = subprocess.Popen([sys.executable, "-I", "-c", candidate._BOOT, str(src), "--test"],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         env=env, cwd=fresh, start_new_session=True)
        except OSError:
            self.folder.cleanup()
            raise
        data, wfd = memoryview(body.encode()), self.proc.stdin.fileno()
        os.set_blocking(wfd, False)
        while data:                         # the write, bounded: a test that never reads its stdin is killed
            left = min(STDIN_SECONDS, self.limit) - (time.monotonic() - self.began)
            if left <= 0:
                self.end("killed")
                return
            if select.select([], [wfd], [], left)[1]:
                try:
                    data = data[os.write(wfd, data[:READ_CHUNK]):]
                except BrokenPipeError:
                    break
        self.proc.stdin.close()

    def poll(self, wait: float | None) -> bool:
        """Wait at most `wait` seconds (None: until it ends) for the process to end; True once it has ended."""
        bound = self.began + self.limit
        until = bound if wait is None else min(bound, time.monotonic() + wait)
        fd = None if self.code is not None else self.proc.stdout.fileno()
        while self.code is None:
            left = until - time.monotonic()
            if left <= 0:
                if time.monotonic() >= bound:
                    self.end("killed")
                break
            if select.select([fd], [], [], left)[0]:
                chunk = os.read(fd, READ_CHUNK)
                if chunk:
                    self.out.extend(chunk)
                else:
                    self._reap("exited")
        return self.code is not None

    def end(self, how: str = "ended") -> None:
        """Kill the process group now and reap it (nothing if it has ended)."""
        if self.code is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                pass
            self._reap(how)

    def _reap(self, how: str) -> None:
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        self.proc.stdout.close()
        _, status, usage = os.wait4(self.proc.pid, 0)
        self.proc.returncode = self.code = os.waitstatus_to_exitcode(status)
        self.how, self.cpu = how, usage.ru_utime + usage.ru_stime
        self.wall = time.monotonic() - self.began
        self.folder.cleanup()

    def reply(self) -> dict:
        """The `tested` command: the exit code and, for a test that exited by itself, what it printed."""
        return {"op": "tested", "stdout": self.out.decode(errors="replace") if self.how == "exited" else "",
                "code": self.code}

    def figures(self) -> dict:
        return {"code": self.code, "how": self.how, "cpu_seconds": round(self.cpu, 3),
                "wall_seconds": round(self.wall, 3)}


class TestRelay:
    """This process's side of one child's test relay (module docstring): handle() answers each relay message of the
    child with the command the wall passes back (`started`, `running`, `tested`, `ended`), or None when the message is
    not one (the night's figures, or anything out of turn). A body that is not the product's payload (payload_ok) or a
    timeout that is not a number of seconds is never started (`tested` with RELAY_REFUSED, counted in `refused`)."""

    __test__ = False                # not a pytest class

    def __init__(self, src: str, scratch: Path):
        self.src, self.scratch, self.running, self.tests, self.refused = src, scratch, None, [], 0

    def handle(self, message) -> dict | None:
        keys = set(message) if isinstance(message, dict) else set()
        if keys == {"test", "timeout"} and self.running is None:
            seconds = message["timeout"]
            if (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 <= seconds < math.inf
                    or not payload_ok(message["test"])):
                self.refused += 1
                return {"op": "tested", "stdout": "", "code": RELAY_REFUSED}
            try:
                self.running = FreshTest(message["test"], self.src, self.scratch, seconds)
            except OSError:
                return {"op": "tested", "stdout": "", "code": RELAY_REFUSED}
            if self.running.code is not None:          # killed while its stdin was written
                return self._done()
            return {"op": "started"}
        if keys == {"poll"} and self.running is not None:
            wait = message["poll"]
            if wait is not None and (isinstance(wait, bool) or not isinstance(wait, (int, float)) or not wait >= 0):
                wait = 0.0
            return self._done() if self.running.poll(wait) else {"op": "running"}
        if keys == {"end"} and message["end"] is True and self.running is not None:
            self.running.end()
            self._done()
            return {"op": "ended"}
        return None

    def _done(self) -> dict:
        test, self.running = self.running, None
        self.tests.append(test.figures())
        return test.reply()

    def close(self) -> None:
        """End a test still running (a child that stopped asking)."""
        if self.running is not None:
            self.running.end("killed")
            self._done()


def night(child, world) -> dict:
    """The learned arms' night after an epoch (driver.phase's `sleep`): the child's `sleep` at the epoch's end, its
    test relay served by TestRelay; returns the child's night figures with the tests' exit codes, how each ended and
    their costs, and the bodies refused."""
    at = float(world.surface["start"]) + world.horizon * driver.DAY
    relay = TestRelay(child.args["src"], child.err_path.parent)
    try:
        reply = child.ask({"op": "sleep", "at": at})
        while (command := relay.handle(reply)) is not None:
            reply = child.ask(command)
    finally:
        relay.close()
    if not isinstance(reply, dict) or set(reply) != {"night"}:
        raise RuntimeError("a night replies its figures")
    return reply["night"] | {"tests": relay.tests, "bodies_refused": relay.refused}


def individual(lf: dict, name: str, *, E: int, T: int, K_a: int = 0, K_b: int = 0, folder: Path, vector: str = "V1",
               rule: dict | None = None, **kw) -> dict:
    """One learned individual-arm (module docstring): driver.individual with the arm's learning mode and night."""
    if name not in LEARNED + CHEATERS:
        raise ValueError(f"{name!r} is not a learned arm ({', '.join(LEARNED + CHEATERS)})")
    return driver.individual(lf, name, E=E, T=T, K_a=K_a, K_b=K_b, folder=folder, learning=arms.ARMS[name]["learning"],
                             vector=vector, rule=rule, sleep=night, **kw)


def jobs(lives: list[dict], names, *, E: int, T: int, K_a: int, K_b: int, vector: str = "V1",
         rule: dict | None = None, trace_days: int | None = None) -> list[dict]:
    """driver.run_many's jobs: every arm of `names` for every life, the learned ones with their mode and night (and
    `trace_days`, their learning row's caps.trace_days, when given)."""
    out = []
    for lf in lives:
        for name in names:
            job = {"life": lf, "name": name, "E": E, "T": T, "K_a": K_a, "K_b": K_b}
            if name in LEARNED + CHEATERS:
                job |={"learning": arms.ARMS[name]["learning"], "vector": vector, "rule": rule, "sleep": night}
                if trace_days is not None:
                    job["trace_days"] = trace_days
            out.append(job)
    return out


def nights(ind: dict) -> list[dict]:
    """The night figures of an individual-arm's experience phase, in order (none for a comparator)."""
    return [e["sleep"] for e in (ind.get("experience") or {}).get("epochs", []) if "sleep" in e]


def gap_opened(ind: dict) -> bool:
    """Whether the product's gap rule opened any gap in this individual-arm's nights."""
    return any(n["gaps_opened"] > 0 for n in nights(ind))


def gap_allowing(ind: dict) -> bool:
    """Whether it opened a gap whose cause allows a change (not one of diagnose.NO_CHANGE)."""
    return any(n["gaps_allowing"] > 0 for n in nights(ind))


def exercised(ind: dict) -> bool:
    """Whether at least one search ran in its nights (module docstring): an arm that never searched is not
    exercised, whatever gap opened."""
    return any(n["searched"] for n in nights(ind))


def cpu(ind: dict) -> float:
    """CPU seconds of an individual-arm: both children and the night's test processes."""
    total = sum((ind.get(p) or {}).get("cost", {}).get("cpu_seconds") or 0.0 for p in ("experience", "test")
                if (ind.get(p) or {}).get("cost"))
    return total + sum(t["cpu_seconds"] for n in nights(ind) for t in n["tests"])


def arm_table(run: list[dict], vector: str = "V1") -> dict:
    """Per arm: individuals, deaths, the share exercised (learned arms), the mean of the individuals' figures under
    `vector` (driver.figure on the test phase's parts a and b, and c apart), CPU seconds, and the nights' totals."""
    table: dict = {}
    for ind in run:
        row = table.setdefault(ind["arm"], {"individuals": 0, "died": 0, "figures": [], "transfer": [], "cpu": [],
                                            "gap_opened": 0, "gap_allowing": 0, "exercised": 0, "nights": 0,
                                            "learn_decisions": 0, "tests": 0, "test_cpu_seconds": 0.0, "judged": {},
                                            "adopted": 0, "adopted_defer_everything": 0, "searches": 0,
                                            "generic_designs": 0, "shaped_designs": 0, "refused": {}, "gaps": {}})
        row["individuals"] += 1
        if "died" in ind or "wall_violation" in ind or "test" not in ind:
            row["died"] += 1
            continue
        f = driver.figure(ind["test"]["epochs"], vector)
        if f is not None:
            row["figures"].append(f)
        c = driver.figure(ind["test"]["epochs"], vector, parts=("c",))
        if c is not None:
            row["transfer"].append(c)
        row["cpu"].append(cpu(ind))
        row["gap_opened"] += gap_opened(ind)
        row["gap_allowing"] += gap_allowing(ind)
        row["exercised"] += exercised(ind)
        for n in nights(ind):
            row["nights"] += 1
            row["learn_decisions"] += n["learn"]["decisions"]
            row["tests"] += len(n["tests"])
            row["test_cpu_seconds"] += sum(t["cpu_seconds"] for t in n["tests"])
            row["adopted"] += n["adopted"]
            row["adopted_defer_everything"] += n["adopted_defer_everything"]
            row["searches"] += len(n["designs"])
            row["generic_designs"] += sum(d["generic"] for d in n["designs"])
            row["shaped_designs"] += sum(d["shaped"] > 0 or d["seeded"] for d in n["designs"])
            if n["refused"]:
                row["refused"][n["refused"]] = row["refused"].get(n["refused"], 0) + 1
            for word, k in n["judged"].items():
                row["judged"][word] = row["judged"].get(word, 0) + k
        last = nights(ind)[-1] if nights(ind) else None
        for key, k in (last["gaps"] if last else {}).items():
            row["gaps"][key] = row["gaps"].get(key, 0) + k
    for name, row in table.items():
        lived = row["individuals"] - row["died"]
        figures, transfer, spent = row.pop("figures"), row.pop("transfer"), row.pop("cpu")
        row["figure"] = round(math.fsum(figures) / len(figures), 4) if figures else None
        row["figures_n"] = len(figures)
        row["transfer_figure"] = round(math.fsum(transfer) / len(transfer), 4) if transfer else None
        row["cpu_seconds"] = round(math.fsum(spent), 1)
        row["cpu_seconds_per_individual"] = round(math.fsum(spent) / len(spent), 1) if spent else None
        row["test_cpu_seconds"] = round(row["test_cpu_seconds"], 1)
        if name in LEARNED + CHEATERS:
            for key in ("gap_opened", "gap_allowing", "exercised"):
                row[f"{key}_share"] = round(row[key] / lived, 3) if lived else None
            row["word"] = "not_exercised" if lived and row["exercised"] == 0 else None
        else:
            for key in ("gap_opened", "gap_allowing", "exercised", "nights", "learn_decisions", "tests",
                        "test_cpu_seconds", "judged", "adopted", "adopted_defer_everything", "searches",
                        "generic_designs", "shaped_designs", "refused", "gaps"):
                row.pop(key)
    defer = (table.get("always_defer") or {}).get("figure")
    for row in table.values():                  # the comparison every learned arm must also win
        row["minus_always_defer"] = None if defer is None or row["figure"] is None else round(row["figure"] - defer, 4)
    return table


def smoke(n_lives: int, names, *, E: int, T: int, K_a: int, K_b: int, workers: int, root: Path,
          vector: str = "V1", log=None) -> dict:
    """A handful of development lives through `names` (module docstring); the arm table, pairing and timing."""
    lives = worlds.lives("development", n_lives)
    began, cpu0 = time.monotonic(), os.times()
    run = driver.run_many(jobs(lives, names, E=E, T=T, K_a=K_a, K_b=K_b, vector=vector), workers=workers,
                          root=root, log=log)
    cpu1 = os.times()
    return {"source": driver.source_block(), "split": "development", "lives": [lf["index"] for lf in lives],
            "arms": list(names),
            "E": E, "T": T, "K_a": K_a, "K_b": K_b, "vector": vector, "workers": workers,
            "wall_seconds": round(time.monotonic() - began, 1),
            "parent_cpu_seconds": round(sum(cpu1[i] - cpu0[i] for i in range(2)), 1),
            "table": arm_table(run, vector), "pairing": controls.pairing(run),
            "child_died": controls.child_died(run),
            "not_exercised": {name: controls.not_exercised({ind["life"]: int(exercised(ind)) for ind in run
                                                            if ind["name"] == name and "test" in ind})
                              for name in names if name in LEARNED},
            "night_cost": _night_cost(run)}


def _night_cost(run: list[dict]) -> dict:
    """The measured cost of a night with its learning step (learned and generic_practice): per night, the simulated
    decisions the learn steps spent and the test processes' CPU seconds; the children's CPU seconds of the experience
    phase per epoch, nights included, beside those of the arms without a learning step."""
    per = {}
    for ind in run:
        if "experience" not in ind or not (ind["experience"] or {}).get("cost"):
            continue
        epochs = len(ind["experience"]["epochs"]) or 1
        cell = per.setdefault(ind["name"], {"experience_cpu_per_epoch": [], "learn_decisions_per_night": [],
                                            "test_cpu_per_night": []})
        cell["experience_cpu_per_epoch"].append(ind["experience"]["cost"]["cpu_seconds"] / epochs)
        for n in nights(ind):
            cell["learn_decisions_per_night"].append(n["learn"]["decisions"])
            cell["test_cpu_per_night"].append(sum(t["cpu_seconds"] for t in n["tests"]))
    return {name: {k: {"mean": round(math.fsum(v) / len(v), 3) if v else None, "max": round(max(v), 3) if v else None,
                       "n": len(v)} for k, v in cell.items()} for name, cell in per.items()}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.learning.learned",
                                description="the learned arms' smoke on development lives (RECURSIVE R3-B)")
    p.add_argument("--lives", type=int, default=3)
    p.add_argument("--arms", default=",".join(LEARNED + COMPARATORS))
    p.add_argument("--E", type=int, default=6)
    p.add_argument("--T", type=int, default=30)
    p.add_argument("--K-a", dest="K_a", type=int, default=2)
    p.add_argument("--K-b", dest="K_b", type=int, default=1)
    p.add_argument("--vector", default="V1")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--scratch", required=True, help="the run's root (a folder under the temporary folder)")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    names = tuple(a for a in args.arms.split(",") if a)
    for name in names:
        arms.spec(name)
    driver.scratch_root(Path(args.scratch))         # never a folder of the user's home outside the checkouts
    out = smoke(args.lives, names, E=args.E, T=args.T, K_a=args.K_a, K_b=args.K_b, workers=min(args.workers, 4),
                root=Path(args.scratch), vector=args.vector, log=lambda m: print(m, file=sys.stderr, flush=True))
    Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps(out["table"], indent=1, sort_keys=True))
    return 0


__all__ = ["COMPARATORS", "LEARNED", "FreshTest", "TestRelay", "arm_table", "cpu", "exercised", "individual", "jobs",
           "main", "night", "nights", "smoke"]

if __name__ == "__main__":
    raise SystemExit(main())
