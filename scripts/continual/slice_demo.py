#!/usr/bin/env python3
"""The thin slice of continual learning, played end to end on a scratch profile: three typed requests of one wording,
Rest switched on, a gap, one Rest period, and the fourth request, which the learned skill then does.

    mkdir -p /tmp/demo/home
    HOME=/tmp/demo/home PYTHONPATH=src python scripts/continual/slice_demo.py --profile /tmp/demo/profile [--out FILE]

It refuses to run (exit 2, nothing made) when HOME, an XDG folder, NSF_DB or the profile is the real account's, or when
the profile folder is not empty. The profile stays, to look at; --out writes the result rows as JSON. Exit 1: the
slice did not come out as it should.

Everything goes through the product's own front doors: `nsf init`, `nsf nervous grant files`, `nsf web ask --queue`,
`nsf rest on | status` and the research worker (`nsf web work`), with the web switched off. What is read back comes
from the profile's rows, and from the folder itself.

Stand-ins, all of them: the answer model (Scripted, tests/nervous/nervous_loopkit.py: it always names the right move);
the clocks (each wait of the worker moves them by its poll, 5 seconds, so that a gap of half an hour takes no half hour);
the background gate, which reads this machine's load and always allows here. An audit hook refuses every network
connection and name lookup. So this shows that the parts work together and what they save with a perfect model. It says
nothing about how a real model does. The folder holds about the same number of files all along, because a lesson counts
only together with lessons from folders of about that size.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import pwd
import sqlite3
import sys
import time

REPO = Path(__file__).resolve().parents[2]
NOON = 1_800_014_400.0                              # 2027-01-15 12:00 UTC: the demo's clock starts here
MINUTE = 60.0
PAIRS = (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt"), ("plan.txt", "goal.txt"))
XDG = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")


# ---- never the real account ------------------------------------------------------------------------------------------

def refusal(profile: Path) -> str | None:
    """Why the demo must not run here, or None. Paths are compared with links resolved; nothing is opened."""
    real = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    own = [real / part for part in (".config", ".local", ".cache")]

    def theirs(path) -> bool:
        path = Path(path).expanduser().resolve()
        return path == real or path in real.parents or any(path == o or o in path.parents for o in own)
    if not os.environ.get("HOME") or theirs(os.environ["HOME"]):
        return "HOME is your real home folder. Set HOME to an empty scratch folder"
    for name in (*XDG, "NSF_DB"):
        if os.environ.get(name) and theirs(os.environ[name]):
            return f"{name} points into your real profile. Unset it, or set it to a scratch folder"
    if theirs(profile):
        return "the profile folder is part of your real profile. Name a scratch folder"
    if profile.exists() and (not profile.is_dir() or any(profile.iterdir())):
        return "the profile folder is not empty. Name a new one"
    return None


# ---- the stand-ins ---------------------------------------------------------------------------------------------------

class Clocks:
    """The wall clock and the two clocks of the machine, moved together: it is awake all the time."""

    def __init__(self):
        self.passed = 0.0

    def __call__(self) -> float:
        return NOON + self.passed


def no_network() -> None:
    def hook(event, args):
        if event == "socket.getaddrinfo" or event == "socket.connect" and not isinstance(args[1], (str, bytes)):
            raise PermissionError("the demo reaches no network")
    sys.addaudithook(hook)


def stand_ins(clocks: Clocks) -> dict:
    """Put the stand-ins in; returns what the scripted model counts: {"calls": requests made to it}."""
    time.time = clocks                              # (before the product is imported: it is the default clock there)
    sys.path.insert(0, str(REPO / "tests" / "nervous"))
    import nervous_loopkit as kit
    from neuroscifi.nervous import loop
    from neuroscifi.resources import policy
    from neuroscifi.rest import run
    from neuroscifi.webcortex import scheduler

    model = {"calls": 0, "until": 0.0}

    class Counted(kit.Scripted):
        def structured(self, *args, **kwargs):
            model["calls"] += 1
            return super().structured(*args, **kwargs)

        def chat(self, *args, **kwargs):
            model["calls"] += 1
            return super().chat(*args, **kwargs)

    def gateway(db, db_path, task_id):
        (said,) = db.execute("SELECT objective FROM web_tasks WHERE id=?", (task_id,)).fetchone()
        _, src, _, dst = said.split()
        return Counted({"goal": [{"p": "file_exists", "path": dst}, {"p": "file_absent", "path": src}]},
                       [[kit.call("move_file", **{"from": src, "to": dst})],
                        *[[kit.call("done", outcome="completed", say="Done.")]] * 2])

    def wait(db, seconds, stop=None, **kwargs):
        clocks.passed += seconds
        if clocks.passed >= model["until"]:
            stop.set()
        return stop.is_set()
    loop.gateway_for = gateway
    scheduler.wait_for_queue = wait
    policy.background_gate = lambda *a, **k: {"allowed": True, "reason": None, "why": None}
    run.moment = lambda clock=None: run.Moment(clocks(), 1000.0 + clocks.passed, 1000.0 + clocks.passed, "demo")
    return model


# ---- the play --------------------------------------------------------------------------------------------------------

class Slice:
    def __init__(self, profile: Path):
        self.db, self.folder = profile / "demo.sqlite", profile / "files"
        self.folder.mkdir(parents=True)
        for src, _ in PAIRS:                        # (all from the start: a skill belongs to folders of about one size)
            (self.folder / src).write_text(f"{src} body\n")
        self.clocks = Clocks()
        self.model = stand_ins(self.clocks)

    def nsf(self, *argv) -> str:
        """One `nsf` command, as typed; what it printed."""
        from neuroscifi import cli

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([*argv, "--db", str(self.db)])
        if code:
            raise RuntimeError(f"nsf {' '.join(argv[:3])} ended with {code}: {err.getvalue().strip()}")
        return out.getvalue()

    def work(self, minutes: float) -> None:
        """The research worker for so many minutes of the demo's clock."""
        self.model["until"] = self.clocks.passed + minutes * MINUTE
        self.nsf("web", "work")

    def rows(self, sql: str, *params) -> list[dict]:
        with contextlib.closing(sqlite3.connect(f"{self.db.as_uri()}?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, params)]

    def ask(self, src: str, dst: str) -> dict:
        before = self.model["calls"]
        said = f"Rename {src} to {dst}"
        self.nsf("web", "ask", said, "--queue")
        self.work(1)
        (did,) = self.rows("SELECT e.id, e.outcome, e.reflex, e.skill_id FROM nervous_episodes e JOIN web_tasks t ON "
                           "t.id=e.task_id WHERE t.objective=?", said)
        there = (self.folder / dst).is_file() and (self.folder / dst).read_text() == f"{src} body\n"
        return {"said": said, "episode": did["id"], "outcome": did["outcome"], "by_a_skill": bool(did["reflex"]),
                "skill": did["skill_id"], "model_calls": self.model["calls"] - before,
                "seen_on_disk": there and not (self.folder / src).exists()}

    def status(self) -> dict:
        return json.loads(self.nsf("rest", "status", "--json"))


def play(profile: Path, say=print) -> dict:
    demo = Slice(profile)
    say("Scripted model, no network, moved clocks, scratch profile. Rest is off when it begins.\n")
    demo.nsf("init")
    demo.nsf("nervous", "grant", "files", str(demo.folder), "--up-to", "persistent")
    asked = [demo.ask(*pair) for pair in PAIRS[:3]]
    for r in asked:
        say(told(r))

    say("\n$ nsf rest on")
    say(demo.nsf("rest", "on").strip())
    calls = demo.model["calls"]
    demo.work(29)
    early = {"minutes": 29, "periods": len(demo.rows("SELECT 1 FROM rest_periods")), "why": demo.status()["why"]}
    say(f"\nAfter {early['minutes']} minutes away: {early['periods']} Rest periods ({early['why']}).")
    demo.work(4)
    steps = [r["kind"] for r in demo.rows("SELECT kind FROM growth_steps WHERE state='done' ORDER BY rowid")]
    periods = [{"close_reason": p["close_reason"], "gap_seconds": p["gap_seconds"], "steps": steps,
                "operations": json.loads(p["spent"]).get("operations", 0), "model_calls": demo.model["calls"] - calls}
               for p in demo.rows("SELECT * FROM rest_periods ORDER BY opened_at")]
    allowance = demo.status()["trial_operations"]
    skills = demo.rows("SELECT id, state FROM nervous_skills")
    needs = demo.rows("SELECT id, decided_by FROM growth_opportunities")
    skill = skills[0] | {"sandbox_trials": len(demo.rows(
        "SELECT 1 FROM nervous_trials WHERE kind='sandbox' AND passed=1"))} if skills else None
    evidence = [r["ref"] for r in demo.rows(
        "SELECT r.ref FROM growth_refs r JOIN nervous_episodes e ON e.id=r.ref WHERE r.role='evidence' "
        "ORDER BY e.finished_at, e.rowid")]
    for p in periods:
        say(f"After {p['gap_seconds'] // 60} minutes away a Rest period opened. It did: {', '.join(p['steps'])}. "
            f"Model calls: {p['model_calls']}. It ended because there was nothing left to do ({p['close_reason']}).")
    say(f"Trial allowance used today: {allowance['used']} of {allowance['limit']} sandbox operations.")
    say(f"The skill is {skill['state']} after {skill['sandbox_trials']} passed sandbox trials." if skill else
        "No skill was learned.")
    say("\n$ nsf rest status")
    say(demo.nsf("rest", "status").strip() + "\n")

    asked.append(demo.ask(*PAIRS[3]))
    say(told(asked[3]))
    say(f"\nModel calls for one request: {asked[2]['model_calls']} before, {asked[3]['model_calls']} after.")
    out = {"requests": asked, "before_the_gap_was_long_enough": early, "periods": periods,
           "trial_operations": allowance, "skill": skill,
           "link": needs[0] | {"evidence": evidence} if needs else None}
    out["passed"] = bool(
        all(r["outcome"] == "verified" and r["seen_on_disk"] for r in asked) and early["periods"] == 0
        and len(periods) == 1 and periods[0]["model_calls"] == 0 and skill and skill["state"] == "active"
        and out["link"]["decided_by"] == f"skill:{skill['id']}" and asked[3]["skill"] == skill["id"]
        and asked[3]["model_calls"] < asked[2]["model_calls"])
    say("The slice came out as it should." if out["passed"] else "The slice did NOT come out as it should.")
    return out


def told(r: dict) -> str:
    who = "a learned skill did it" if r["by_a_skill"] else "the model did it"
    return (f"\"{r['said']}\": {r['outcome']}, {who}, {r['model_calls']} model call{'s'[:r['model_calls'] != 1]}; "
            f"the folder {'shows' if r['seen_on_disk'] else 'does NOT show'} the change.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Play the continual learning slice on a scratch profile.")
    parser.add_argument("--profile", type=Path, required=True, help="a new or empty scratch folder")
    parser.add_argument("--out", type=Path, help="write the result rows here as JSON")
    args = parser.parse_args(argv)
    why = refusal(args.profile)
    if why:
        print(f"slice_demo: {why}. Nothing was started.", file=sys.stderr)
        return 2
    no_network()
    out = play(args.profile.resolve())
    if args.out:
        args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
