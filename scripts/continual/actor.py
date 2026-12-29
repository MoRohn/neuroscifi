#!/usr/bin/env python3
"""One copy of a study, alone in a process of its own: the product's worker on a scratch profile, driven by commands.

    (acceptance/continual/run.py starts it; PYTHONPATH names the tree whose product it runs)

It reads one JSON command a line on its input and answers each with one JSON line. It holds everything of a run that
touches the product; the evaluator that checks and records holds nothing of the product. What it is told of a request is
the words, and what the stand-in for the model will say to them.

Real product code, through its own doors: the store, a files grant, orchestrator.submit, the research worker's loop
(webcortex.scheduler.work: Rest's tick, the hourly background pass and the action loop with it) and Sleep's pass
(sleep.cycle.advance). Stand-ins: the answer model (`Model`: it says what the evaluator scripted); every clock, moved by the
commands; the background gate, which reads this host's load and here says what the commands set. In this process an audit
hook refuses every address but that of a fault case's recorded pages, every name lookup, and every database outside the
scratch folder (`guard`). The programs that the product's sandbox starts are behind the sandbox's own walls, not this hook.

For the fault cases it can also: say that a voice session is open, turn quiet on, serve recorded pages in place of the web,
let the sandbox trials fail, tick from a second timer, and, at the n-th trial, build or research task, let a request come
in, let the clock pass, let the second timer tick, or die (`trap`).

What an arm leaves out reaches the product's two entries that take it, nervous.runner.run and growth.steps.advance: they
are wrapped here because Rest and Sleep pass no such word on. An arm that leaves nothing out calls them as they are.
"""
from __future__ import annotations

import argparse
import functools
from html import escape
import json
import os
from pathlib import Path
import sys
import threading
import time

TURN = 60.0                         # seconds of the study's clock between two turns of the worker
SECOND, THIRD = "h:1:1:timer", "h:1:1:other"     # the holders' names of the other timers in the fault cases
START_MONO = 1000.0
SENDS = ("socket.connect", "socket.sendto", "socket.sendmsg")       # (`connect_ex` is told as `socket.connect`)
REACHES = (*SENDS, "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo")


class Clocks:
    """The wall clock and the machine's two, moved together while it is awake; `suspend` moves the wall and boot time."""

    def __init__(self, now: float, asleep: float):
        self.now, self.asleep = now, asleep         # `asleep`: seconds suspended so far

    def __call__(self) -> float:
        return self.now

    @property
    def mono(self) -> float:
        return START_MONO + self.now - self.epoch - self.asleep

    @property
    def boottime(self) -> float:
        return START_MONO + self.now - self.epoch

    epoch = 0.0


def guard(root: Path, pages) -> None:
    """Refuse, in this process, every address that a socket connects or sends to, every name lookup, and every database
    outside the scratch folder. This machine's own services are refused too, on a port or on a socket in a folder (a copy
    needs none). `pages()`: the port on 127.0.0.1 where the recorded pages of a fault case are served, or None; only it is
    let through."""
    inside = os.path.realpath(root) + os.sep

    def hook(event, args):
        if event in REACHES:
            to = args[:2] if event == "socket.getaddrinfo" else args[1] if event in SENDS else None
            nowhere = event == "socket.sendmsg" and to is None      # (on a socket that is connected already)
            if not nowhere and (pages() is None or to != ("127.0.0.1", pages())):
                raise PermissionError("a study reaches no network and no service")
        if event == "sqlite3.connect":
            name = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes, os.PathLike)) else str(args[0])
            name = name.removeprefix("file:").split("?")[0]
            if name not in ("", ":memory:") and not os.path.realpath(name).startswith(inside):
                raise PermissionError("a study opens no database outside its scratch folder")
    sys.addaudithook(hook)


class Model:
    """The stand-in for the answer model: the goal and the tool calls it was given, one call a round, then `done`. Its first
    answer takes as long as `slow` makes it."""

    def __init__(self, script: dict, slow=lambda: None):
        self.goal, self.turns, self.calls, self.slow = script["goal"], [*script["turns"]], 0, slow

    def _said(self, text="", calls=()):
        from neuroscifi.inference.gateway import ChatResult

        self.calls += 1
        if self.calls == 1:
            self.slow()
        return ChatResult(text=text, model="scripted", prompt_tokens=10, completion_tokens=5, tool_calls=[
            {"id": f"call{self.calls}_{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(calls)])

    def structured(self, messages, schema, *, name, purpose, **kwargs):
        answer = {"goal": self.goal}
        return answer, [self._said(json.dumps(answer))]

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        if not tools:
            return self._said("Done.")
        turn = self.turns.pop(0) if self.turns else ["done", {"outcome": "completed", "say": "Done."}]
        return self._said("", [turn])


class Pages:
    """Recorded pages in place of the web, and a search engine that knows them; `down`: it finds nothing."""

    def __init__(self):
        from neuroscifi.webcortex.fixtureweb import FixtureWeb
        from neuroscifi.webcortex.providers.corpus import CorpusProvider

        class Engine(CorpusProvider):
            def search(self, *args, **kwargs):
                return self.now.search(*args, **kwargs)
        self.corpus, self.web, self.engine = CorpusProvider, FixtureWeb(), Engine([])
        self.web.start()

    def show(self, told: dict) -> None:
        for host, path, title, says in told["pages"]:
            self.web.add(host, path, f"<html><head><title>{escape(title)}</title></head><body><article>"
                         + "".join(f"<p>{escape(p)}</p>" for p in says) + "</article></body></html>")
        self.engine.now = self.corpus([] if told["down"] else [
            {"url": f"http://{host}{path}", "title": title, "snippet": " ".join(says)[:160]}
            for host, path, title, says in told["pages"]])


class Actor:
    def __init__(self, root: Path, out):
        self.root, self.out = root, out
        self.path = root / "profile" / "neuro.sqlite"
        self.clocks = Clocks(0.0, 0.0)
        self.gate = {"allowed": True, "reason": None, "why": None}
        self.model = self.task = self.voice = self.pages = None
        self.until = None               # (the end of the time that is passing, whether Sleep's timer ticks in it)
        self.along: list = []           # what happened in it: requests that came in, the second timer's ticks
        self.traps: dict = {}           # place -> [how many times until it springs, what then]
        self.stop = threading.Event()

    def say(self, **answer) -> None:
        print(json.dumps(answer), file=self.out, flush=True)

    # ---- the doors ---------------------------------------------------------------------------------------------------

    def start(self, c: dict) -> bool:
        """Make the profile, or open the one that is there, and put the stand-ins in."""
        Clocks.epoch = c["epoch"]
        self.clocks.now, self.clocks.asleep = c["at"], c["asleep"]
        time.time = self.clocks                     # before the product is imported: it is a default there
        from neuroscifi.instance import store
        from neuroscifi.nervous import grants, loop, runner
        from neuroscifi.resources import policy

        try:
            from neuroscifi.growth import steps
            self.grows = True
        except ImportError:                         # copy A: the product had no learning process then
            self.grows = False
        why = self.unmet(c["config"], c["methods"])
        self.first_only = c["config"]["first_revision_only"]
        if why:
            self.say(refused=why)
            return False
        loop.gateway_for = self.gateway
        policy.background_gate = lambda *a, **k: dict(self.gate)
        if self.grows:
            from neuroscifi.rest import run
            run.moment = lambda clock=None: run.Moment(self.clocks(), self.clocks.mono, self.clocks.boottime, "study")
            if c["config"]["ablate"]:
                off = tuple(c["config"]["ablate"])
                runner.run = functools.partial(runner.run, ablate=off)
                steps.advance = functools.partial(steps.advance, ablate=off)
            self.set_traps()
        if not self.path.exists():
            self.path.parent.mkdir(mode=0o700, parents=True)
            db = store.create(self.path, self.clocks())
            grants.grant(db, {"environment": "files", "scope_value": str(self.root / "workspace"),
                              "risk_max": "irreversible"}, self.clocks(), by="owner_cli")
            self.settings(db, c)
            why = self.carry(db, c["methods"])
            db.close()
            if why:
                self.path.unlink()
                self.say(refused=why)
                return False
        self.db = store.open_existing(self.path)
        if c["web"]:
            self.pages = Pages()
            self.pages.show(c["web"])
        self.say(ok=True, effective=self.effective())
        return True

    def unmet(self, config: dict, methods: list) -> str | None:
        """What this product cannot be told to do."""
        if (config["model"], config["clock"]) != ("scripted", "injected"):
            return "this process has a scripted model and an injected clock"
        if config["ablate"] and not self.grows:
            return "this version of the product leaves nothing out"
        if (methods or config["first_revision_only"]) and not self.grows:
            return "this version of the product has no ways of learning to change"
        return None

    def carry(self, db, methods: list) -> str | None:
        """Another profile's adopted method versions, by the product's own entry for a study; why it refused them. They are
        dated so that the time in which the product watches a new version is over: it would take one back in an assessment
        also with the change of methods switched off, and there every version is held (registration, section 11)."""
        if not methods:
            return None
        from neuroscifi.growth import loop, methods as ways
        from neuroscifi.instance.errors import ValidationError
        try:
            ways.install(db, methods, self.clocks() - loop.WATCH - loop.DAY)
        except ValidationError as refused:
            return str(refused)
        return None

    def keep_first(self) -> None:
        """Copy D: once a method version was adopted, their change is switched off, as the owner's command does it. One change
        is open at a time, so between two turns no second one can have been adopted. The product still takes the first back
        when it fails (growth/loop.py `watched`); what an assessment of D is given does not follow that (run.carried)."""
        if self.first_only and self.db.execute(
                "SELECT 1 FROM growth_methods WHERE parent IS NOT NULL AND ledger_id IS NOT NULL").fetchone():
            from neuroscifi.rest import cli
            cli.methods_switch(self.db, False, self.clocks())
            self.first_only = False

    def settings(self, db, c: dict) -> None:
        from neuroscifi.instance import store
        from neuroscifi.sleep import config as sleep, window
        from neuroscifi.webcortex import autonomy, state

        now, config = self.clocks(), c["config"]
        # the worker's background pass runs only while the web is on; no address outside this machine is ever reached
        state.set_config(db, {"enabled": True} | ({"min_domain_interval": 0.0} if c["web"] else {}), now)
        night = config["sleep"]
        sleep.save(db, sleep.SleepConfig(enabled=night["enabled"], timezone=night["timezone"],
                                         schedule=window.Schedule.daily(*night["window"])), now, by="owner:cli")
        if self.grows:
            from neuroscifi.rest import config as rest
            with store.write(db):
                rest.write_row(db, rest.RestConfig(**config["rest"]), now, by="owner:cli")
        if c["web"]:
            autonomy.enable(db, now)

    def effective(self) -> dict:
        """What is in force, read back from the profile and from this process, not from what was told."""
        import neuroscifi
        from neuroscifi.nervous import runner

        rows = {k: json.loads(v) if v[:1] in "{[" else v for k, v in self.db.execute(
            "SELECT key, value FROM meta WHERE key IN "
            "('config','rest','sleep','webcortex','nervous','learning','foresight.mode')")}
        def off(entry):
            return sorted(getattr(entry, "keywords", {}).get("ablate", ()))
        left_out = off(runner.run)
        if self.grows:
            from neuroscifi.growth import steps
            if off(steps.advance) != left_out:
                left_out = [f"requests: {left_out}", f"learning: {off(steps.advance)}"]
        source = Path(neuroscifi.__file__).resolve().parents[2]
        strays = sorted(name for name, m in sys.modules.items() if name.split(".")[0] == "neuroscifi"
                        and getattr(m, "__file__", None) and source not in Path(m.__file__).resolve().parents)
        return {"source": str(source), "strays": strays, "model": "scripted", "clock": "injected",
                "sleep": rows.pop("sleep"), "rest": rows.pop("rest", None),
                "ablate": left_out, "first_revision_only": self.first_only, "other": rows,
                "grants": [list(r) for r in self.db.execute(
                    "SELECT environment, scope_kind, risk_max FROM nervous_grants WHERE revoked_at IS NULL")]}

    # ---- requests ----------------------------------------------------------------------------------------------------

    def submit(self, c: dict) -> None:
        from contextlib import closing

        from neuroscifi.instance import store
        from neuroscifi.webcortex import orchestrator

        self.model = Model(c["script"], lambda: self.long(c.get("takes", 0)))
        self.began, self.begun = time.monotonic(), None
        # a question goes in as `nsf web ask` sends it: the product chooses what kind of request it is
        how = {"surface": "cli", "resume": True} if c.get("question") else {
            "mode": "act", "authorization": "owner-approved-disclosure"}
        with closing(store.open_existing(self.path)) as db:         # as another process would
            self.task = orchestrator.submit(db, c["text"], self.clocks(), origin="cli", **how)["id"]

    def gateway(self, *_args, **_kwargs):
        if self.begun is None:
            self.begun = time.monotonic()
        return self.model

    def long(self, seconds: float) -> None:
        """The model takes its time: the worker's heartbeat keeps the watch, and the other timer goes on ticking."""
        if not seconds:
            return
        from neuroscifi.rest import run

        end = self.clocks.now + seconds
        while self.clocks.now < end:
            self.clocks.now = min(self.clocks.now + TURN, end)
            run.beat_file(self.path, None, self.clocks)
            self.second()

    def answered(self) -> None:
        status, = self.db.execute("SELECT status FROM web_tasks WHERE id=?", (self.task,)).fetchone()
        ended = time.monotonic()
        said = {"task": self.task, "status": status, "ms": round(1000 * (ended - self.began), 3), "calls": self.model.calls,
                "release_ms": round(1000 * ((self.begun or ended) - self.began), 3), "now": self.clocks.now}
        self.task = None
        if self.until is None:
            self.say(ok=True, along=self.along, **said)
            self.along = []
        else:
            self.along.append({"asked": said})

    # ---- faults ------------------------------------------------------------------------------------------------------

    def second(self, holder: str = SECOND) -> None:
        """A tick of another timer, on a connection of its own."""
        from contextlib import closing

        from neuroscifi.instance import store
        from neuroscifi.rest import run, work

        with closing(store.open_existing(self.path)) as db:
            did = run.tick(db, self.path, holder=holder, clock=self.clocks, work=work.period(holder, self.clocks))
        self.along.append({"second": did["action"], "why": did.get("reason")})

    def set_traps(self) -> None:
        """The places where a fault can be planted: as a sandbox trial, a build or a research task begins."""
        from neuroscifi.nervous import learn, trials
        from neuroscifi.webcortex import orchestrator

        for place, module, name in (("trial", trials, "sandbox"), ("build", learn, "build"),
                                    ("research", orchestrator, "run")):
            setattr(module, name, functools.partial(self.at, place, getattr(module, name)))

    def at(self, place: str, real, *args, **kwargs):
        if place == "research" and self.task is not None:           # (a request's own task runs through the same door)
            return real(*args, **kwargs)
        trap = self.traps.get(place)
        if trap is not None:
            trap[0] -= 1
            if trap[0] == 0:
                del self.traps[place]
                self.spring(trap[1])
        return real(*args, **kwargs)

    def spring(self, then: dict) -> None:
        if then.get("die"):
            os._exit(9)
        self.along.append({"sprung": sorted(then)})
        if "passes" in then:
            self.clocks.now += then["passes"]
        if "ask" in then:
            self.submit(then["ask"])
        if then.get("second"):
            self.second(THIRD)

    # ---- the commands ------------------------------------------------------------------------------------------------

    def night(self) -> None:
        from neuroscifi.sleep import cycle
        import neuroscifi.sleep.phases  # noqa: F401 - registers the plan
        cycle.advance(self.db, self.clocks())

    def set_voice(self, on: bool) -> None:
        from neuroscifi.voice import transcripts

        if on:
            self.voice = transcripts.start_session(self.db, "owner", "local", "voice_text", self.clocks())
        else:
            transcripts.update_session(self.db, self.voice, self.clocks(), status="ended")
            self.voice = None

    def turn(self) -> None:
        """One more minute of the time that is passing."""
        end, night, both = self.until
        self.clocks.now = min(self.clocks.now + TURN, end)
        if self.voice is not None:
            from neuroscifi.voice import transcripts
            transcripts.update_session(self.db, self.voice, self.clocks())
        if night:
            self.night()
        if both:
            self.second()

    def pause(self, _seconds) -> None:
        """What the worker's loop calls between two turns: time goes on, or the next command is read."""
        self.keep_first()
        if self.task is not None:
            self.answered()
        if self.until is not None:
            if self.clocks.now < self.until[0]:
                self.turn()
                return
            self.until = None
            self.say(ok=True, now=self.clocks.now, along=self.along)
            self.along = []
        line = sys.stdin.readline()
        if line:
            self.obey(json.loads(line))
        else:
            self.stop.set()

    def obey(self, c: dict) -> None:
        from neuroscifi.instance import store

        do = c["do"]
        if do == "ask":
            self.submit(c)
            return
        if do in ("awake", "night"):
            self.until = (c["until"], do == "night", c.get("both", False))
            return
        if do == "suspend":
            self.clocks.asleep += c["until"] - self.clocks.now
            self.clocks.now = c["until"]
        elif do == "gate":
            self.gate = {"allowed": c["why"] is None, "reason": c["why"], "why": c["why"]}
        elif do == "voice":
            self.set_voice(c["on"])
        elif do == "quiet":
            store.set_config(self.db, {"quiet": c["on"]}, self.clocks(), by="owner:cli")
        elif do == "web":
            self.pages.show(c)
        elif do == "trials":
            from neuroscifi.nervous import trials
            self.run = getattr(self, "run", trials._run)
            trials._run = self.run if c["pass"] else lambda *a: (False, 1, {"post": 0})
        elif do == "trap":
            self.traps[c["at"]] = [c["n"], c["then"]]
        else:
            raise ValueError(f"no such command: {do}")
        self.say(ok=True, now=self.clocks.now)

    def serve(self) -> None:
        from neuroscifi.webcortex import scheduler

        if self.start(json.loads(sys.stdin.readline())):
            more = {"fixture": self.pages.web, "providers": [self.pages.engine]} if self.pages else {}
            scheduler.work(self.path, stop=self.stop, sleep=self.pause, clock=self.clocks, poll=TURN, **more)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="One copy of a study, driven by the evaluator's runner.")
    parser.add_argument("--root", type=Path, required=True)
    root = parser.parse_args(argv).root.resolve()
    out = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)                                   # what the product prints is not an answer
    actor = Actor(root, out)
    guard(root, lambda: actor.pages and actor.pages.web.port)
    actor.serve()
    out.flush()
    os._exit(0)                                     # (a page server's threads are not waited for)


if __name__ == "__main__":
    raise SystemExit(main())
