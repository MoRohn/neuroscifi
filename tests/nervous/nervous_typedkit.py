"""What the tests of skills on the typed route share: one individual with a granted files folder, requests carried by the
real loop through the typed interface (or the plan interface) with a scripted model, and the Sleep sub-steps that learn
from them. Every figure is read back from the individual's rows."""
import json
from types import SimpleNamespace

from nervous_loopkit import Clock, Scripted, act, act_task, call, events, grant, handle, individual, run
from nervous_skillkit import lay_out
from neuroscifi.nervous import consolidate, record, runner
from neuroscifi.nervous.policy import ORIGINAL, Policy
from neuroscifi.webcortex import state

TYPED = Policy(interface="typed")
SLEEP_STEPS = ("nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3", "nervous.promote",
               "nervous.regress")
PAIRS = (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt"))
FOLDERS = ("reports", "drafts", "archive")


class Dies(Exception):
    """The worker dying between two model calls."""


def die(_messages):
    raise Dies()


def exists(path):
    return {"p": "file_exists", "path": path}


def there(path):
    return {"p": "folder_exists", "path": path}


def absent(path):
    return {"p": "file_absent", "path": path}


def move(src, dst):
    return "move_file", {"from": src, "to": dst}


def make(path):
    return "make_folder", {"path": path}


def write(path, content):
    return "write_file", {"path": path, "content": content}


def read(path):
    return "read_file", {"path": path}


def renaming(src, dst, said="Rename {} to {}", also=()):
    """(request, files, goal, calls) of one rename."""
    return said.format(src, dst), [src], [exists(dst), absent(src)], [move(src, dst), *also]


def folder(name, said="Create a folder named {}", goal=there):
    return said.format(name), [], [goal(name)], [make(name)]


class Person:
    """One individual, its folder `ws` and its clock."""

    def __init__(self, tmp_path, **granted):
        self.db, self.path = individual(tmp_path)
        self.ws = tmp_path / "ws"
        self.ws.mkdir()
        self.grant = grant(self.db, **dict({"environment": "files", "scope_value": str(self.ws),
                                            "risk_max": "persistent"}, **granted))
        self.clock = Clock()

    def ask(self, said, files, goal, calls, *, dies_after=None, dying=die, before=None, ablate=(), **task):
        """One typed request. `files`: names, or a name -> text map. `calls`: (tool, arguments) the model makes, one a
        round, then `done`. `dies_after` n: the worker dies after n calls (`dying`: the turn it dies in) and the task is
        resumed for the rest. `before`: called once the folder is laid out. `ablate`: what an arm leaves out."""
        lay_out(self.ws, files if isinstance(files, dict) else {f: f"{f} body\n" for f in files}, "index.txt")
        if before is not None:
            before()
        self.clock.advance(60)
        task_id = act_task(self.db, said, **task)
        turns = [[call(name, **arguments)] for name, arguments in calls]
        ending = [[call("done", outcome="completed", say="Done.")]] * 2
        resume = False
        if dies_after is not None:
            try:
                run(self.db, self.path, task_id, Scripted({"goal": goal}, turns[:dies_after] + [dying]),
                    clock=self.clock, policy=TYPED)
            except Dies:
                pass
            self.clock.advance(runner.LEASE_SECONDS + 1)
            turns, resume = turns[dies_after:], True
        gateway = Scripted({"goal": goal}, turns + ending)
        run(self.db, self.path, task_id, gateway, clock=self.clock, policy=TYPED, resume=resume, ablate=ablate)
        return self.seen(task_id, gateway)

    def ask_plan(self, said, files, plan, turns=()):
        """The same through the plan interface."""
        lay_out(self.ws, {f: f"{f} body\n" for f in files}, "index.txt")
        self.clock.advance(60)
        task_id = act_task(self.db, said)
        gateway = Scripted(plan, [*turns, [call("finish", summary="done")]])
        run(self.db, self.path, task_id, gateway, clock=self.clock, policy=ORIGINAL)
        return self.seen(task_id, gateway)

    def seen(self, task_id, gateway=None):
        task = state.task(self.db, task_id)
        ep = record.episodes(self.db, task_id=task_id)[0]
        told = events(self.db, task_id)
        return SimpleNamespace(
            task=task_id, episode=ep, outcome=ep["outcome"], fired=bool(ep["reflex"]), calls=ep["model_calls"],
            steps=record.steps(self.db, ep["id"]), plan=(task["checkpoint"] or {}).get("plan_body") or {},
            gateway=gateway, events=told,
            quiet=[(d["quiet"], d.get("skill"), d["rule"]) for _k, d in told if d.get("phase") == "reflex"
                   and "quiet" in d])

    def sleep(self, cycle="cycle-1"):
        """The nervous Sleep sub-steps, as sleep/phases.py calls them."""
        self.clock.advance(60)
        for step in SLEEP_STEPS:
            consolidate.sleep_step(self.db, cycle, step, self.clock())

    def learn(self, asks):
        """Ask each, sleep once, and return the one active skill's row."""
        done = [self.ask(*a) for a in asks]
        assert [d.outcome for d in done] == ["verified"] * len(done), [d.events for d in done if d.outcome != "verified"]
        self.sleep()
        (row,) = record.skills(self.db, state="active")
        return row

    def skill(self, row):
        return record.skill(self.db, row["id"])

    def uses(self, row):
        now = self.skill(row)
        return now["live_passed"], now["live_failed"]

    def words_of_passes(self):
        """The [intent class, env class, word] items of every pass record, oldest first."""
        return [json.loads(t)["nervous"].get("classes", []) for (t,) in self.db.execute(
            "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
            "json_extract(detail,'$.nervous.classes') IS NOT NULL ORDER BY id")]


def planned(verb, parameters, goal):
    return {"intentions": [{"verb": verb, "object": parameters["path"], "expect": [], "parameters": parameters}],
            "goal": goal}


def plan_rename(src, dst):
    """(request, files, plan, turns) of a rename on the plan interface."""
    return f"Rename {src} to {dst}", [src], planned("organize", {"path": src, "to": dst}, [exists(dst), absent(src)]), \
        [lambda m: [act(0, "move", handle(m, src))]]


def plan_folder(name, said="Create a folder named {}", goal=there):
    return said.format(name), [], planned("create", {"path": name}, [goal(name)]), [[act(0, "make_dir")]]
