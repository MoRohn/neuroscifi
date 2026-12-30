"""The twin run (continual learning, spec 15.2): what the product does over a scripted week with everything new off.

    PYTHONPATH=<source>/src .venv/bin/python scripts/continual/twin_record.py --out FILE

The record of commit 05ee925e is tests/data/continual/twin/expected.json; tests/growth/test_twin_run.py replays the
week on the current tree and compares. The source measured is the first PYTHONPATH entry that holds neuroscifi, else
this repo's src. The week runs in a child process on one scratch individual under TMPDIR, with HOME, XDG_* and TMPDIR
inside it; an audit hook refuses every non-local socket, every name lookup and every sqlite file outside it.

Real product code: the store and its migrations, grants, orchestrator.submit and prepare, nervous.runner.run on the plan
and the typed interface with the cli level on real files, consolidate.background_pass, the whole Sleep cycle
(sleep.cycle.advance, so every registered sub-step), the learning gate's undo, checkpoints create and restore,
governance.forget_research, projects.tag and autonomy.admission.

Test kit and stand-ins: the model is `Scripted` of tests/nervous/nervous_loopkit.py, the place layout and the rename
plan come from tests/nervous/nervous_skillkit.py; resources.policy.background_gate (it reads this host's load) always
allows, and webcortex.scheduler.worker_status is not consulted because research stays off until the last probe;
time.time is the script's clock, and so is the stopwatch of sleep.cycle (_monotonic): it adds what a night really took to
the night's time, which reaches the decayed route weights (nervous_routes.s); uuid4 and secrets.token_* count instead
of drawing random bytes, with one count for each function that asks and each kind of id it asks for. Routing seeds its
draw with the task's id: with one shared count, one more skill or trial would give every later task another id and so
another draw. So the n-th task has the same id, and the same draw, however many ids other records took; the product
still makes the draw, from the seed it derives itself. No other product function is replaced.
tests/nervous/conftest.py's default-policy patch is NOT applied: a plan request is given policy.ORIGINAL, a typed one
the product's default.

The record: {"tables": the table names, "events": web_events in order, "steps": what each step of the week returned,
"live.<table>" and "restored.<table>": the rows of the individual and of the restored copy}. Rows are in insertion
order. Ids and digests become <kind:n> in order of first appearance, times become T+seconds from the week's start,
paths become <scratch>, the product's version <version>, and what depends on the host (sizes, durations such as the
ms of a sandbox trial or of an action, the machine a task ran on) <varies>.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

REPO = Path(__file__).resolve().parents[2]
CHILD = "NSF_TWIN_ROOT"
DIRS = {"HOME": "h", "XDG_CONFIG_HOME": "h/.config", "XDG_DATA_HOME": "h/.local/share",
        "XDG_STATE_HOME": "h/.local/state", "XDG_CACHE_HOME": "h/.cache", "XDG_RUNTIME_DIR": "r", "TMPDIR": "t"}
DAY = 86400.0
DAY0 = 1_999_987_200.0              # a UTC midnight; no wall clock of this decade is near it
WINDOW = (8 * 60, 10 * 60)          # Sleep's window, UTC; requests are made outside it
# keys and columns whose value depends on the host, not on the product
HOST = ("executed_on", "latency_ms", "ms", "seconds", "bytes", "free_bytes", "rss", "peak_rss")
VARIES = re.compile(rf'(\\*"(?:{"|".join(HOST)})\\*": ?)-?\d+(\.\d+)?(e-?\d+)?')
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
HEX = re.compile(r"(?<![0-9a-f])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{16,}(?![0-9a-f])|(?<![0-9a-f])[0-9a-f]{32,}")
STAMP = re.compile(r"(?<![\d.])(199\d{7}|200\d{7})(\.\d+)?(?!\d)")


# ---- the parent: a scratch root, a clean environment, the child, the clean-up -----------------------------------------

def source() -> str:
    for entry in filter(None, os.environ.get("PYTHONPATH", "").split(os.pathsep)):
        if (Path(entry) / "neuroscifi" / "__init__.py").is_file():
            return str(Path(entry).resolve())
    return str(REPO / "src")


def parent(out: Path) -> int:
    root = Path(tempfile.mkdtemp(prefix="tw"))
    try:
        for part in DIRS.values():
            (root / part).mkdir(mode=0o700, parents=True, exist_ok=True)
        (root / "h" / "keep").touch()
        env = {k: str(root / part) for k, part in DIRS.items()} | {
            "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0",
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join((source(), str(REPO / "tests/nervous"))),
            "NSF_SEARCH_KEY_DIR": str(root / "no-keys"), "NSF_MEMORY_DIR": str(root / "no-memory"), CHILD: str(root)}
        return subprocess.run([sys.executable, str(Path(__file__).resolve()), "--out", str(out)], env=env,
                              cwd=root).returncode
    finally:
        shutil.rmtree(root, ignore_errors=True)


def guard(root: Path) -> None:
    """Refuse the network, and every sqlite file outside the scratch root."""
    inside = str(root) + os.sep

    def hook(event, args):
        if event == "socket.connect" and not isinstance(args[1], (str, bytes)) or event == "socket.getaddrinfo":
            raise PermissionError("the twin run reaches no network")
        if event == "sqlite3.connect":
            name = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes, os.PathLike)) else str(args[0])
            name = name.removeprefix("file:").split("?")[0]
            if name not in ("", ":memory:") and not os.path.realpath(name).startswith(os.path.realpath(inside)):
                raise PermissionError("the twin run opens no database outside its scratch root")
    sys.addaudithook(hook)


# ---- the clock and the ids --------------------------------------------------------------------------------------------

def stand_ins():
    """Install the clock, the counted ids and the open background gate; returns the clock."""
    import secrets

    import nervous_loopkit as kit
    from neuroscifi.resources import policy
    from neuroscifi.sleep import cycle

    clock = kit.Clock(DAY0 + 12 * 3600)
    time.time = clock
    cycle._monotonic = clock
    drawn: Counter = Counter()

    def draw(n: int) -> bytes:
        """The next n bytes for the function that asked: its count, then a mark that no other function's ids carry."""
        asked = sys._getframe(2)
        kind = asked.f_locals.get("kind") or asked.f_locals.get("prefix") or ""
        who = f"{asked.f_globals['__name__']}.{asked.f_code.co_name}:{kind}"
        drawn[who] += 1
        return (drawn[who].to_bytes(4, "big") + hashlib.sha256(who.encode()).digest() * (n // 32 + 1))[:n]
    uuid.uuid4 = lambda: uuid.UUID(bytes=draw(16), version=4)
    secrets.token_bytes = lambda n=32: draw(n)
    secrets.token_hex = lambda n=32: draw(n).hex()
    secrets.token_urlsafe = lambda n=32: draw(n).hex()
    policy.background_gate = lambda *a, **k: {"allowed": True, "reason": None, "why": None}
    return clock


# ---- the week ---------------------------------------------------------------------------------------------------------

class Week:
    def __init__(self, root: Path, clock):
        import nervous_loopkit as kit
        self.kit, self.clock, self.steps = kit, clock, []
        home = root / "i"
        home.mkdir()
        self.db, self.path = kit.individual(home)
        self.ws = home / "ws"
        self.ws.mkdir()
        self.cps, self.copy = home / "cps", home / "restored.sqlite"
        kit.grant(self.db, clock(), environment="files", scope_value=str(self.ws), risk_max="persistent")

    def day(self, n: int, hour: float = 12) -> None:
        self.clock.t = DAY0 + n * DAY + hour * 3600

    def note(self, what: str, value=None) -> None:
        self.steps.append({"step": what, "at": self.clock(), "value": value})

    def request(self, kind: str, a: str, b: str, interface: str) -> str:
        """One request from submission to its end: rename a to b, move a to b (in a folder that is there), or make the
        folder a."""
        import nervous_skillkit as sk
        from neuroscifi.nervous import policy, runner
        from neuroscifi.webcortex import orchestrator
        kit, call = self.kit, self.kit.call
        self.clock.advance(60)
        if kind == "rename":
            sk.lay_out(self.ws, sk.LAYOUT, a)
            plan, said = sk.plan(a, b), f"Rename {a} to {b}"
            planned = [lambda m: [kit.act(0, "move", kit.handle(m, a))], [call("finish", summary="done")]]
            typed = [[call("move_file", **{"from": a, "to": b})], [call("done", outcome="completed", say="Renamed.")]]

            def done():
                return (self.ws / b).is_file() and not (self.ws / a).exists()
        elif kind == "move":
            sk.lay_out(self.ws, sk.LAYOUT | {f"{Path(b).parent}/kept.txt": "kept\n"}, a)
            plan, said = sk.plan(a, b), f"Move {a} into the folder {Path(b).parent}"
            planned = []                                                   # only ever asked on the typed interface
            typed = [[call("move_file", **{"from": a, "to": b})], [call("done", outcome="completed", say="Moved.")]]

            def done():
                return (self.ws / b).is_file() and not (self.ws / a).exists()
        else:
            sk.lay_out(self.ws, {}, "index.txt")
            plan = {"intentions": [{"verb": "create", "object": a, "expect": [], "parameters": {"path": a}}],
                    "goal": [{"p": "file_exists", "path": a}]}
            said = f"Create a folder named {a}"
            planned = [[kit.act(0, "make_dir")], [call("finish", summary="done")]]
            typed = [[call("make_folder", path=a)], [call("done", outcome="completed", say="Made.")]]

            def done():
                return (self.ws / a).is_dir()
        gateway = kit.Scripted(plan if interface == "plan" else {"goal": plan["goal"]},
                               planned if interface == "plan" else typed)
        task = orchestrator.submit(self.db, said, self.clock(), mode="act", origin="cli",
                                   authorization="owner-approved-disclosure")["id"]
        runner.run(self.db, task, kit.Services(self.path, self.clock), gateway=gateway,
                   policy=policy.ORIGINAL if interface == "plan" else None)
        status = self.db.execute("SELECT status FROM web_tasks WHERE id=?", (task,)).fetchone()[0]
        self.note(f"request, {interface} interface: {said}",
                  {"status": status, "the_folder_is_as_asked": done(), "model_calls": len(gateway.requests)})
        return task

    def consolidate(self) -> None:
        from neuroscifi.nervous import consolidate
        self.clock.advance(3600)
        try:
            out = consolidate.background_pass(self.db, self.clock(), db_path=self.path)
            said = {"ran": out["ran"], "skipped": out["skipped"]}
        except Exception as exc:  # noqa: BLE001 - what the product did is what is recorded (difference 1)
            self.db.rollback()
            said = {"raised": f"{type(exc).__name__}: {exc}"}
        self.note("consolidation while Sleep is off", said)

    def night(self, n: int) -> None:
        from neuroscifi.sleep import config, cycle, window
        import neuroscifi.sleep.phases  # noqa: F401 - registers the plan
        self.day(n, 7)
        if not config.load(self.db).config.enabled:
            config.save(self.db, config.SleepConfig(enabled=True, timezone="UTC",
                                                    schedule=window.Schedule.daily(*WINDOW)),
                        self.clock(), by="owner:twin")
        self.day(n, 8)
        self.clock.advance(60)
        for _ in range(40):
            out = cycle.advance(self.db, self.clock())
            if out.get("state") in ("completed", "cancelled"):
                break
            self.clock.advance(60)
        steps = self.db.execute("SELECT step, state FROM sleep_steps WHERE cycle_id=? ORDER BY rowid",
                                (out.get("cycle"),)).fetchall()
        self.note("a night of Sleep", {"state": out.get("state"), "sub_steps": [list(s) for s in steps]})

    def undo_and_restore(self) -> None:
        """A checkpoint, then what the owner undoes, then the checkpoint restored beside the individual."""
        from neuroscifi.instance import checkpoints, learning_gate as gate
        gate.ensure(self.db, self.clock())
        made = checkpoints.create(self.db, self.path, self.cps, self.clock())
        self.note("checkpoint", {"status": made["status"]})
        self.clock.advance(60)
        undone = []
        for item in gate.listing(self.db)["items"]:
            if item["kind"] in ("skill", "routing"):
                gate.undo(self.db, item["id"], self.clock())
                undone.append(item["kind"])
        self.note("the owner undoes what was learned", undone)
        self.clock.advance(60)
        out = checkpoints.restore(self.db, made["id"], self.copy, self.clock())
        self.note("restore of the checkpoint",
                  {k: v for k, v in out.items() if k not in ("checkpoint", "path", "not_in_checkpoint")})

    def forget(self, task: str) -> None:
        from neuroscifi.instance import governance
        self.clock.advance(60)
        out = governance.forget_research(self.db, task, self.clock())
        self.note("forget one request", {"status": out.get("status")})

    def project_probe(self) -> None:
        """Last, so that nothing else of the week can see it: two stale records, one in a project, and what research
        nobody asked for would take of them and would send."""
        from neuroscifi.instance import store
        from neuroscifi.instance.errors import ValidationError
        from neuroscifi.webcortex import autonomy, claims, orchestrator, projects, state
        then = self.clock() - 400 * DAY
        with store.write(self.db):
            for text, project in (("The Zephyr compiler version 4.2.0 was released on 17 November 2026.", None),
                                  ("The Ostra basin covers 9,400 square kilometres of lowland.", "quillon harbour")):
                kid = self.db.execute(
                    "INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
                    "first_verified_at,last_verified_at,created_at,updated_at) VALUES(?,1,?,'stale',0.6,0.4,"
                    "'release',?,?,?,?)", (claims.claim_key(text), text, then, then, then, then)).lastrowid
                projects.tag(self.db, "knowledge", kid, project)
        state.set_config(self.db, {"enabled": True, "idle_recheck": True}, self.clock())
        autonomy.enable(self.db, self.clock())
        self.clock.advance(60)
        out = autonomy.admission(self.db, self.clock(), path="idle", limit=10)
        rows = [{"list": name, "knowledge_id": c.get("knowledge_id") or (c.get("target") or {}).get("knowledge_id"),
                 "reason": c.get("reason") if name == "refused" else None}
                for name in ("chosen", "refused") for c in out[name]]
        self.note("probe: autonomous research over a project's record and another", {"gate": out["gate"], "rows": rows})
        for origin in ("curiosity", "console"):
            try:
                orchestrator.prepare(self.db, "The Quillon Harbour basin covers 9,400 square kilometres.",
                                     self.clock(), mode="fact_verification", origin=origin)
                word = "accepted"
            except ValidationError as error:
                word = f"refused: {error}"
            self.note(f"probe: a project's name in a request of origin {origin}", word)

    def run(self) -> None:
        self.day(0)
        for a, b in (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt")):
            self.request("rename", a, b, "plan")
        self.consolidate()
        for name in ("reports", "drafts", "archive"):
            self.request("folder", name, "", "typed")
        self.consolidate()
        self.day(1)
        first = self.request("rename", "old.txt", "new.txt", "typed")
        self.request("rename", "memo.txt", "letter.txt", "typed")
        self.request("folder", "letters", "", "plan")
        self.consolidate()
        self.night(2)
        self.day(2)
        self.request("rename", "plan.txt", "goal.txt", "plan")
        self.request("rename", "list.txt", "table.txt", "typed")
        self.day(3)
        self.undo_and_restore()
        self.day(4)
        self.forget(first)
        self.request("rename", "first.txt", "second.txt", "plan")
        self.request("folder", "minutes", "", "typed")
        self.night(5)
        self.day(5)                         # a skill taught on the typed interface, then asked for on it once more
        for a in ("bill.txt", "photo.txt", "recipe.txt"):
            self.request("move", a, f"box/{a}", "typed")
        self.night(6)
        self.day(6, 11)
        self.request("move", "ticket.txt", "box/ticket.txt", "typed")
        self.day(6)
        self.project_probe()


# ---- the record -------------------------------------------------------------------------------------------------------

class Canon:
    """One row as one line, the same in every run. Ids are numbered per kind over the whole record."""

    def __init__(self, root: Path):
        self.roots = sorted({str(root), os.path.realpath(root)}, key=len, reverse=True)
        self.seen: dict = {}

    def name(self, kind: str, value: str) -> str:
        held = self.seen.setdefault(kind, {})
        return f"<{kind}:{held.setdefault(value, len(held) + 1)}>"

    def text(self, value: str) -> str:
        from neuroscifi import __version__
        value = value.replace(__version__, "<version>")             # a release must not change the record
        for root in self.roots:
            value = value.replace(root, "<scratch>")
        value = VARIES.sub(r'\1<varies>', value)
        value = UUID.sub(lambda m: self.name("uuid", m[0]), value)

        def hexed(match):
            before = re.search(r"([a-z]+)_$", match.string[:match.start()])
            return self.name(before[1] if before else "hex", match[0])
        value = HEX.sub(hexed, value)
        return STAMP.sub(lambda m: f"T{float(m[0]) - DAY0:+.0f}", value)

    def __call__(self, value, key: str = ""):
        if isinstance(value, dict):
            return {self.text(k): self(v, k) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self(v, key) for v in value]
        if isinstance(value, bytes):
            return f"<blob of {len(value)} bytes>"
        if key in HOST and value is not None and not isinstance(value, bool):
            return "<varies>"
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, (int, float)) and DAY0 - 800 * DAY < value < DAY0 + 800 * DAY:
            return f"T{value - DAY0:+.0f}"
        return value


def tables(db) -> list:
    return [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                     "ORDER BY name")]


def rows(db, table: str) -> list:
    virtual = "WITHOUT ROWID" in db.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0]
    cursor = db.execute(f'SELECT * FROM "{table}"' + ("" if virtual else " ORDER BY rowid"))
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, r)) for r in cursor.fetchall()]


def record(week: Week, root: Path) -> dict:
    from neuroscifi.instance import store
    canon = Canon(root)
    events = "web_events"
    out = {"tables": tables(week.db), "steps": [canon(s) for s in week.steps],
           "events": [canon(r) for r in rows(week.db, events)]}
    copy = store.open_existing(week.copy)
    try:
        for label, db in (("live", week.db), ("restored", copy)):
            for table in tables(db):
                if label == "live" and table == events:
                    continue
                found = [canon(r) for r in rows(db, table)]
                if found:
                    out[f"{label}.{table}"] = found
    finally:
        copy.close()
    return out


def dumps(sections: dict) -> str:
    """JSON with one row on each line, so that a difference reads as a diff."""
    parts = [f"{json.dumps(name)}: [\n" + ",\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True)
                                                      for r in found) + "\n]" for name, found in sorted(sections.items())]
    return "{\n" + ",\n".join(parts) + "\n}\n"


def child(root: Path, out: Path) -> int:
    guard(root)
    week = Week(root, stand_ins())
    week.run()
    text = dumps(record(week, root))
    week.db.close()
    for private in (str(root), str(REPO), "/home/", "/tmp/"):
        if private in text:
            at = text.index(private)
            raise SystemExit(f"the record holds a private path; nothing was written: {text[at - 80:at + 40]!r}")
    out.write_text(text, encoding="utf-8")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args(argv).out.resolve()
    root = os.environ.get(CHILD)
    return child(Path(root), out) if root else parent(out)


if __name__ == "__main__":
    raise SystemExit(main())
