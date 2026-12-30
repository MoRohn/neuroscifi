"""Where a learned skill is lost on the request path: a baseline trace over isolated scratch individuals.

    .omc/bin/capped .venv/bin/python scripts/continual/baseline_trace.py [--out DIR] [--arms P,T,...]

Every arm is a fresh individual under a short scratch root, in a child process whose HOME, XDG_* and TMPDIR point into
that root. An audit hook in the child refuses every non-local socket connection, every name lookup and every sqlite file
outside the root. The model is `Scripted`, the scripted gateway of tests/nervous/nervous_loopkit.py; the place layout
and the plan of a rename come from tests/nervous/nervous_skillkit.py. No product function is replaced:
tests/nervous/conftest.py makes the plan interface the default by monkeypatching, and that is NOT done here. A plan task
is given `policy.ORIGINAL` through runner.run's own `policy` argument; a typed task is given no policy, so it runs under
the product's default. One observer is installed around `skills.applicable`: it calls the original and returns its
answer unchanged, and notes what it was asked.

The request is submitted through webcortex.orchestrator.submit (mode act, origin cli) and run by nervous.runner.run in a
granted files place. The figures are read back from the individual's rows.

Arms (each differs from its neighbour in one thing):
  P                  plan interface, three renames, the Sleep sub-steps, a fourth rename
  T                  as P, typed interface (the product default) throughout
  T-with-P-skill     as P, only the fourth request is typed
  P-then-background  as P, but `consolidate.background_pass` at default settings instead of the Sleep sub-steps
  P-mkdir, T-mkdir   as P and T with another class of request (make a folder), which has no target to unify
  P-beside-T-mkdir   as P, with three typed make-a-folder requests between the renames and the consolidation
  lead-a             P's renames at promotion_floor 0.60 and skill_k 9, against skill_k 9 alone
  lead-b             skills.home_only for a skill with no sources
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs/continual/evidence/2026-12-28-baseline"
SCRATCH = Path("/tmp/claude-1000/bt")
LABEL = "isolated scratch profiles, scripted model, no network, no live service"
ARMS = ("P", "T", "T-with-P-skill", "P-then-background", "P-mkdir", "T-mkdir", "P-beside-T-mkdir",
        "lead-a", "lead-b")
CHILD = "NSF_BASELINE_TRACE_ROOT"
DIRS = {"HOME": "h", "XDG_CONFIG_HOME": "h/.config", "XDG_DATA_HOME": "h/.local/share",
        "XDG_STATE_HOME": "h/.local/state", "XDG_CACHE_HOME": "h/.cache", "XDG_RUNTIME_DIR": "r", "TMPDIR": "t"}
SLEEP_STEPS = ("nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3", "nervous.promote",
               "nervous.regress")
CHAIN = ("plan_goal", "authorisation", "execution", "read_back", "episode", "induction", "trials", "gate", "active",
         "new_request")
DAY = 86400.0


# ---- the parent: a scratch root, a clean environment, the child, the clean-up ------------------------------------------

def parent(argv) -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="", dir=SCRATCH))
    try:
        for part in DIRS.values():
            (root / part).mkdir(mode=0o700, parents=True, exist_ok=True)
        env = {k: str(root / part) for k, part in DIRS.items()} | {
            "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join((str(REPO / "src"), str(REPO / "tests/nervous"))),
            "NSF_SEARCH_KEY_DIR": str(root / "no-keys"), "NSF_MEMORY_DIR": str(root / "no-memory"),
            CHILD: str(root)}
        return subprocess.run([sys.executable, str(Path(__file__).resolve()), *argv], env=env, cwd=REPO).returncode
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if SCRATCH.is_dir() and not any(SCRATCH.iterdir()):
            SCRATCH.rmdir()


GUARD = {"sockets_refused": 0, "databases_outside_refused": 0}


def guard(root: Path) -> None:
    """Refuse the network, and every sqlite file outside the scratch root."""
    inside = str(root) + os.sep

    def hook(event, args):
        if event == "socket.connect" and not isinstance(args[1], (str, bytes)) or event == "socket.getaddrinfo":
            GUARD["sockets_refused"] += 1
            raise PermissionError("the baseline trace reaches no network")
        if event == "sqlite3.connect":
            name = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes, os.PathLike)) else str(args[0])
            name = name.removeprefix("file:").split("?")[0]
            if name not in ("", ":memory:") and not os.path.realpath(name).startswith(inside):
                GUARD["databases_outside_refused"] += 1
                raise PermissionError("the baseline trace opens no database outside its scratch root")
    sys.addaudithook(hook)


# ---- one individual --------------------------------------------------------------------------------------------------

RENAMES = [("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt"),
           ("old.txt", "new.txt")] + [(f"in{n:02d}.txt", f"out{n:02d}.txt") for n in range(20)]
FOLDERS = ["reports", "drafts", "archive", "letters"]
SEEN: list = []                     # what the observer noted since it was last cleared


def observe() -> None:
    from neuroscifi.nervous import skills
    original = skills.applicable

    def applicable(db, environment, percept, plan, *, veto=None):
        found = original(db, environment, percept, plan, veto=veto)
        filled = dict(plan, intentions=SEEN_PLAN["intentions"]) if SEEN_PLAN else None
        SEEN.append({
            "plan_verbs": [it.get("verb") for it in plan.get("intentions") or ()],
            "active_skills_of_the_place_class": db.execute(
                "SELECT count(*) FROM nervous_skills WHERE state='active' AND env_class=?",
                (percept.env_class,)).fetchone()[0],
            "found": found is not None,
            # a read-only probe, never handed to the product: the same call with only the plan's intentions filled in
            "found_with_the_plans_intentions_filled_in": None if filled is None else
            original(db, environment, percept, filled, veto=veto) is not None})
        return found
    skills.applicable = applicable


SEEN_PLAN: dict = {}


class Individual:
    def __init__(self, root: Path, name: str):
        import nervous_loopkit as kit
        self.kit = kit
        home = root / "i" / name
        home.mkdir(parents=True)
        self.db, self.path = kit.individual(home)
        self.ws = home / "ws"
        self.ws.mkdir()
        kit.grant(self.db, environment="files", scope_value=str(self.ws), risk_max="persistent")
        self.clock = kit.Clock()

    def close(self) -> None:
        self.db.close()

    def one(self, sql, *params):
        return self.db.execute(sql, params).fetchone()

    def request(self, kind: str, n: int, interface: str) -> dict:
        """One request, from submission to its rows. `interface`: plan (policy.ORIGINAL) or typed (no policy given)."""
        import nervous_skillkit as sk
        from neuroscifi.nervous import policy, runner
        from neuroscifi.webcortex import orchestrator
        kit, call = self.kit, self.kit.call
        if kind == "rename":
            src, dst = RENAMES[n]
            sk.lay_out(self.ws, sk.LAYOUT, src)
            plan, said = sk.plan(src, dst), f"Rename {src} to {dst}"
            # no expectation of the model's own: the typed interface has none to give, so the arms stay alike
            planned = [lambda m: [kit.act(0, "move", kit.handle(m, src))],
                       [call("finish", summary="done")]]
            typed = [[call("move_file", **{"from": src, "to": dst})],
                     [call("done", outcome="completed", say="Renamed.")]]

            def world():
                return (self.ws / dst).is_file() and not (self.ws / src).exists()
        else:
            name = FOLDERS[n]
            sk.lay_out(self.ws, {}, "index.txt")
            plan = {"intentions": [{"verb": "create", "object": name, "expect": [], "parameters": {"path": name}}],
                    "goal": [{"p": "file_exists", "path": name}]}
            said = f"Create a folder named {name}"
            planned = [[kit.act(0, "make_dir")], [call("finish", summary="done")]]
            typed = [[call("make_folder", path=name)], [call("done", outcome="completed", say="Made.")]]

            def world():
                return (self.ws / name).is_dir()
        self.clock.advance(60)
        SEEN.clear()
        SEEN_PLAN.clear()
        SEEN_PLAN.update(plan)
        gateway = kit.Scripted(plan if interface == "plan" else {"goal": plan["goal"]},
                               planned if interface == "plan" else typed)
        task = orchestrator.submit(self.db, said, self.clock(), mode="act", origin="cli",
                                   authorization="owner-approved-disclosure")["id"]
        runner.run(self.db, task, kit.Services(self.path, self.clock), gateway=gateway,
                   policy=policy.ORIGINAL if interface == "plan" else None)
        return self.trace(task, said, world())

    def trace(self, task: str, said: str, world_ok: bool) -> dict:
        from neuroscifi.nervous import record, skills
        status, checkpoint = self.one("SELECT status, checkpoint FROM web_tasks WHERE id=?", task)
        plan = (json.loads(checkpoint) or {}).get("plan_body") or {}
        row = self.one("SELECT id FROM nervous_episodes WHERE task_id=?", task)
        ep = record.episode(self.db, row[0]) if row else None
        steps = record.steps(self.db, ep["id"]) if ep else []
        found = skills.material(self.db, ep) if ep else None
        policy = ep and ep["policy"]
        policy = json.loads(policy) if isinstance(policy, str) else policy
        return {
            "request": said, "task_status": status, "scripted_check_of_the_folder": world_ok,
            "interface": (policy or {}).get("interface", "plan"),
            "plan": {"intentions": plan.get("intentions"), "goal": plan.get("goal")},
            "episode": {k: ep[k] for k in ("outcome", "channel", "reflex", "skill_id", "steps", "model_calls", "verbs",
                                           "intent_class", "env_class", "device")} if ep else None,
            "steps": [{k: s[k] for k in ("intention", "op", "args", "decision", "refusal", "result", "verdict",
                                         "channel")} | {"has_target": s["target"] is not None,
                                                        "has_grant": s["grant_id"] is not None} for s in steps],
            "stored_parameters_for_induction": None if found is None else
            {f"{i}.{key}": value for (i, key), value in found["params"].items()},
            "usable_as_a_source": found is not None and bool(found["steps"]),
            "skill_lookup": list(SEEN)}

    # what consolidation left, from the rows
    def passes(self) -> list:
        return [json.loads(t)["nervous"] for (t,) in self.db.execute(
            "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
            "json_extract(detail,'$.nervous.pass') IS NOT NULL ORDER BY id")]

    def skills(self) -> list:
        out = []
        for row in self.db.execute("SELECT id, version, state, reason, trials_passed, trials_failed, lower, evidence, "
                                   "live_passed, live_failed, body FROM nervous_skills ORDER BY created_at, id"):
            body = json.loads(row[10]) if row[10] else None
            trials = [{"kind": k, "passed": p, "count": c} for k, p, c in self.db.execute(
                "SELECT kind, passed, count(*) FROM nervous_trials WHERE skill_id=? GROUP BY kind, passed "
                "ORDER BY kind, passed", (row[0],))]
            out.append({"id": row[0], "version": row[1], "state": row[2], "reason": row[3], "trials_passed": row[4],
                        "trials_failed": row[5], "lower": row[6], "evidence": json.loads(row[7]) if row[7] else None,
                        "live_passed": row[8], "live_failed": row[9], "nervous_trials": trials,
                        "body": body and {k: body[k] for k in ("verbs", "params", "pre", "steps", "post")}
                        | {"sources": len(body["sources"]), "held": len(body["held"])}})
        return out

    def after(self, errors: dict) -> dict:
        passes = self.passes()
        return {"errors": errors, "pass_records": len(passes),
                "induction_words": [c[2] for p in passes for c in p.get("classes", ())],
                "skipped": [p["skipped"] for p in passes if p.get("skipped")],
                "operations": [p["operations"] for p in passes], "skills": self.skills()}

    def sleep(self, cycle: str = "cycle-1") -> dict:
        """The nervous Sleep sub-steps in Sleep's order, through the function sleep/phases.py calls."""
        from neuroscifi.nervous import consolidate
        errors = {}
        self.clock.advance(60)
        for step in SLEEP_STEPS:
            try:
                consolidate.sleep_step(self.db, cycle, step, self.clock())
            except Exception as exc:  # noqa: BLE001 - the exception is the observation
                errors[step] = f"{type(exc).__name__}: {exc}"
                self.db.rollback()
        return self.after(errors)

    def background(self) -> dict:
        from neuroscifi.nervous import consolidate
        errors = {}
        self.clock.advance(60)
        try:
            consolidate.background_pass(self.db, self.clock(), db_path=self.path)
        except Exception as exc:  # noqa: BLE001 - the exception is the observation
            errors["background_pass"] = f"{type(exc).__name__}: {exc}"
            self.db.rollback()
        return self.after(errors)

    def probe_filled(self, typed: list) -> dict:
        """A probe, the last thing done to this scratch individual, which edits its rows by SQL. First the stored plan
        of every typed task is given the one intention a plan would have held (path and to are the step row's own), and
        induction is asked again; then the steps' intention index is set to that intention's place too, and it is asked
        once more. The answers show what stops induction besides the empty plan."""
        from neuroscifi.instance import store
        from neuroscifi.nervous import skills
        out, ep = {}, typed[-1]["episode"]

        def ask() -> str:
            try:
                return skills.induce(self.db, ep["intent_class"], ep["env_class"], self.clock())["word"]
            except Exception as exc:  # noqa: BLE001 - the exception is the observation
                self.db.rollback()
                return f"{type(exc).__name__}: {exc}"
        with store.write(self.db):
            for t in typed:
                (step,), args = t["steps"], t["steps"][0]["args"]
                task, text = self.one("SELECT id, checkpoint FROM web_tasks WHERE objective=?", t["request"])
                held = json.loads(text)
                held["plan_body"]["intentions"] = [{
                    "verb": step["intention"]["verb"], "object": args["path"], "expect": [],
                    "parameters": {k: args[k] for k in ("path", "to") if args.get(k)}}]
                self.db.execute("UPDATE web_tasks SET checkpoint=? WHERE id=?", (json.dumps(held), task))
        out["plan_filled_in"] = ask()
        try:
            with store.write(self.db):
                self.db.execute("UPDATE nervous_steps SET intention=json_set(intention, '$.i', 0)")
        except sqlite3.Error as error:
            out["and_the_step_index_set"] = f"not possible: {error}"
        else:
            out["and_the_step_index_set"] = ask()
        return out

    def settings(self, **fields) -> None:
        from neuroscifi.instance import store
        from neuroscifi.nervous import config
        with store.write(self.db):
            config.write_row(self.db, config.NervousConfig(**fields), self.clock(), by="owner_cli")


# ---- the arms --------------------------------------------------------------------------------------------------------

def life(root: Path, name: str, kind: str, training: str, new: str, consolidation: str, beside: str = "") -> dict:
    """Three requests, one consolidation, one new request of the class. `beside`: a class of which three typed requests
    are made just before the consolidation."""
    me = Individual(root, name)
    try:
        out = {"settings": {"class": kind, "training_interface": training, "new_request_interface": new,
                            "consolidation": consolidation},
               "training": [me.request(kind, n, training) for n in range(3)]}
        if beside:
            out["settings"]["beside"] = beside
            out["beside"] = [me.request(beside, n, "typed") for n in range(3)]
        out["consolidation"] = getattr(me, consolidation)()
        out["new_request"] = me.request(kind, 3, new)
        out["skills_after_the_new_request"] = [{k: s[k] for k in ("state", "live_passed", "live_failed")}
                                              for s in me.skills()]
        if out["consolidation"]["errors"]:           # is the class ever left alone after the exception?
            me.clock.advance(DAY)
            out["consolidation_a_day_later"] = me.sleep("cycle-2") if consolidation == "sleep" else me.background()
            me.clock.advance(DAY)
            out["background_pass_two_days_later"] = me.background()
        if consolidation == "background":            # does waiting help?
            for _ in range(5):
                me.clock.advance(DAY)
                later = me.background()
            out["after_five_more_daily_passes"] = later
        if training == "typed":
            out["probe_plan_filled_in"] = me.probe_filled(out["training"] + [out["new_request"]])
        return out | {"chain": chain(out)}
    finally:
        me.close()


def lead_a(root: Path) -> dict:
    out = {}
    for name, fields, consolidation in (
            ("k9-only-sleep", {"skill_k": 9}, "sleep"),
            ("k9-floor60-sleep", {"skill_k": 9, "promotion_floor": 0.60}, "sleep"),
            ("k9-floor60-background", {"skill_k": 9, "promotion_floor": 0.60}, "background")):
        me = Individual(root, "a-" + name)
        try:
            me.settings(**fields)
            made = [me.request("rename", n, "plan") for n in range(18)]
            result = getattr(me, consolidation)()
            new = me.request("rename", 18, "plan")
            out[name] = {"settings": fields, "consolidation_path": consolidation,
                         "verified_training_episodes": sum(t["episode"]["outcome"] == "verified" for t in made),
                         "consolidation": result, "new_request": new}
        finally:
            me.close()
    return out


def lead_b(root: Path) -> dict:
    from neuroscifi.instance import governance
    from neuroscifi.instance import learning_gate as gate
    from neuroscifi.nervous import record, skills
    me = Individual(root, "b")

    def word(fn):
        try:
            return {"returned": fn()}
        except Exception as exc:  # noqa: BLE001 - the exception is the observation
            me.db.rollback()
            return {"raised": f"{type(exc).__name__}: {exc}"}
    try:
        for n in range(3):
            me.request("rename", n, "plan")
        me.background()
        (row,) = record.skills(me.db)
        out = {"with_sources": {"sources": len(record.skill_sources(me.db, row["id"])), "state": row["state"],
                                "home_only": skills.home_only(me.db, row)}}
        new = {k: row[k] for k in record.SKILL_NEW}
        out["propose_with_no_sources"] = word(lambda: skills.propose(
            me.db, dict(row["body"], sources=[], held=[]), me.clock()))
        out["add_skill_with_no_sources"] = word(lambda: record.add_skill(me.db, new, [], me.clock()))
        tasks = [t for (t,) in me.db.execute("SELECT task_id FROM nervous_episodes")]
        for task in tasks:
            governance.forget_research(me.db, task, me.clock())
        row = record.skill(me.db, row["id"])
        out["after_forgetting_every_source"] = {
            "sources": len(record.skill_sources(me.db, row["id"])), "state": row["state"], "reason": row["reason"],
            "body_cleared": row["body"] is None, "home_only": skills.home_only(me.db, row),
            "learning_gate": list(gate.tier(me.db, gate.skill_change(me.db, row), now=me.clock()).__dict__.values()),
            "promote_validated_caller": word(lambda: skills.promote(me.db, row["id"], me.clock(), by="validated"))}
        return out
    finally:
        me.close()


# ---- the chain and the comparison ------------------------------------------------------------------------------------

def chain(out: dict) -> dict:
    """One comparable value per transition, without ids."""
    first, held, new = out["training"][0], out["consolidation"], out["new_request"]
    skill = held["skills"][0] if held["skills"] else None
    after = out["skills_after_the_new_request"]
    counts = {f"{t['kind']}_{'passed' if t['passed'] else 'failed'}": t["count"]
              for t in (skill["nervous_trials"] if skill else ())}
    return {
        "plan_goal": {"intentions": [i["verb"] for i in first["plan"]["intentions"] or ()],
                      "goal": [g["p"] for g in first["plan"]["goal"] or ()]},
        "authorisation": [s["decision"] for s in first["steps"]],
        "execution": [[s["op"], s["result"]] for s in first["steps"]],
        "read_back": [[s["verdict"], s["channel"]] for s in first["steps"]],
        "episode": {"verified": sum((t["episode"] or {}).get("outcome") == "verified" for t in out["training"]),
                    "channel": first["episode"]["channel"], "reflex": first["episode"]["reflex"],
                    "parameters": sorted(first["stored_parameters_for_induction"] or {})},
        "induction": sorted(held["errors"].values()) or held["induction_words"],
        "trials": counts,
        "gate": skill and {"lower": skill["lower"], "reason": skill["reason"]},
        "active": skill["state"] if skill else "no skill",
        "new_request": {"outcome": new["episode"]["outcome"], "lookup_found": [s["found"] for s in new["skill_lookup"]],
                        "reflex": new["episode"]["reflex"], "skill_named": new["episode"]["skill_id"] is not None,
                        "credited": sum(s["live_passed"] for s in after),
                        "model_calls": new["episode"]["model_calls"], "steps": new["episode"]["steps"]}}


def differs(arm: dict, base: dict) -> list:
    return [t for t in CHAIN if arm["chain"][t] != base["chain"][t]]


def short(value) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k} {short(v)}" for k, v in value.items()) or "none"
    if isinstance(value, list):
        return " ".join(short(v) for v in value) or "none"
    return "none" if value is None else str(value)


def table(arms: dict) -> str:
    names = [a for a in ARMS if a in arms and "chain" in arms[a]]
    lines = ["| Transition | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for t in CHAIN:
        lines.append(f"| {t} | " + " | ".join(short(arms[a]["chain"][t]).replace("|", "/") for a in names) + " |")
    return "\n".join(lines)


def child(root: Path, options) -> int:
    guard(root)
    observe()
    runs = {"P": lambda: life(root, "p", "rename", "plan", "plan", "sleep"),
            "T": lambda: life(root, "t", "rename", "typed", "typed", "sleep"),
            "T-with-P-skill": lambda: life(root, "tp", "rename", "plan", "typed", "sleep"),
            "P-then-background": lambda: life(root, "pb", "rename", "plan", "plan", "background"),
            "P-mkdir": lambda: life(root, "pm", "mkdir", "plan", "plan", "sleep"),
            "T-mkdir": lambda: life(root, "tm", "mkdir", "typed", "typed", "sleep"),
            "P-beside-T-mkdir": lambda: life(root, "pt", "rename", "plan", "plan", "sleep", "mkdir"),
            "lead-a": lambda: lead_a(root), "lead-b": lambda: lead_b(root)}
    arms = {}
    for name in options.arms:
        arms[name] = runs[name]()
    for name, arm in arms.items():
        base = "P-mkdir" if name == "T-mkdir" else "P"
        if "chain" in arm and base in arms and name not in ("P", "P-mkdir"):
            arm["differs_from"] = {"arm": base, "at": differs(arm, arms[base])}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    changed = subprocess.run(["git", "status", "--porcelain", "--", "src", "tests"], cwd=REPO, capture_output=True,
                             text=True).stdout.strip()
    result = {"label": LABEL, "commit": commit, "src_and_tests_unchanged": not changed, "guard": dict(GUARD),
              "arms": arms}
    text = json.dumps(result, indent=1, sort_keys=True, default=str) + "\n"
    for private in (str(root), str(SCRATCH), str(REPO), str(Path.home()), "/home/"):
        if private in text:
            raise SystemExit("the trace holds a private path; nothing was written")
    options.out.mkdir(parents=True, exist_ok=True)
    (options.out / "trace.json").write_text(text, encoding="utf-8")
    print(LABEL)
    print(table(arms))
    for name, arm in arms.items():
        if "differs_from" in arm:
            print(f"{name} differs from {arm['differs_from']['arm']} at: {', '.join(arm['differs_from']['at'])}")
    for name in ("lead-a", "lead-b"):
        if name in arms:
            brief = arms[name] if name == "lead-b" else {
                k: {"skills": [{x: s[x] for x in ("state", "reason", "lower", "nervous_trials", "evidence")}
                               for s in v["consolidation"]["skills"]], "new_reflex": v["new_request"]["episode"]["reflex"]}
                for k, v in arms[name].items()}
            print(name, json.dumps(brief, indent=1, default=str))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--arms", type=lambda s: s.split(","), default=list(ARMS), help=",".join(ARMS))
    options = parser.parse_args(argv)
    if set(options.arms) - set(ARMS):
        parser.error(f"arms are {', '.join(ARMS)}")
    options.out = options.out.resolve()
    root = os.environ.get(CHILD)
    return child(Path(root), options) if root else parent(argv)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except sqlite3.Error as error:
        raise SystemExit(f"sqlite: {error}") from error
