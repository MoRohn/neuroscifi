#!/usr/bin/env python3
"""One chain of continual learning on a scratch profile, from a missed opportunity to the next decision about a way of
learning, written as records. SCRIPTED DEMONSTRATION: it shows that the parts work together. It is no evidence of a
learning gain.

    mkdir -p /tmp/chain/home
    env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME HOME=/tmp/chain/home PYTHONPATH=src \\
        python docs/continual/evidence/2026-12-29-chain/make_chain.py --profile /tmp/chain/profile [--out FOLDER]

It writes `records.jsonl` and `cycles.md` to FOLDER (this folder when none is named). Exit 2: it refused to run (HOME, an XDG
folder or the profile is the real account's, or the profile folder is not empty). Exit 1: a link is missing.

Every row under "row" was written by the product and is read back through the product's own readers; the "label" beside it is
this program's. Rest's own switch `scripted` is on, so the product marks every break it notes as scripted. A "cycle" record is
put together here from several rows of the product, and the planned time of a Rest period is computed here. The stand-ins are those
of the tests (tests/growth/chainkit.py): a scripted model, an injected clock, a background gate that always allows. An
audit hook refuses every network connection. The history that the last decision rests on is chosen: the requests that fail
do so because the script put a file in their way.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import pwd
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
for part in ("scripts/continual", "tests/growth"):
    sys.path.insert(0, str(REPO / part))

import slice_demo  # noqa: E402

LABEL = "scripted"                                  # stands beside the product's row in every record, never in it
ABOUT = "scripted demonstration, no evidence of a learning gain"
LINKS = ("missed_opportunity", "rejected_hypothesis", "verified_acquisition", "ordinary_use", "delayed_retention",
         "next_method_decision", "refused_promotion")
MINUTE, HOUR, DAY = 60.0, 3600.0, 86400.0
SLOT = ("validation", "variants")
LONG = 200                                          # the characters of a file name in the lessons of the first candidate
RAISED = 2000                                       # the day's total of sandbox operations while a way is compared
QUIET = ("no_work", "work_done")                    # how a period and a cycle end that nothing cut short
MOST_DAYS = 45                                      # days waited for the last decision


class Chain:
    def __init__(self, profile: Path, monkeypatch):
        import chainkit as ck
        from neuroscifi.webcortex import orchestrator, state

        profile.mkdir(parents=True, exist_ok=True)
        self.ck, self.patch = ck, monkeypatch
        self.world = ck.World(profile, monkeypatch, enabled=True, scripted=True)
        self.db, self.gaps, self.checks, self.links = self.world.db, [], [], []
        state.set_config(self.db, {"enabled": True}, self.now)          # (a question may be asked; nothing is reached)
        # requests come in by the product's own intake, not by the row the tests write
        monkeypatch.setattr(ck.typed, "act_task",
                            lambda db, said, **_: orchestrator.submit(db, said, self.now)["id"])
        ck.sleepkit.sleep_on(self.db)
        ck.until(self.world, ck.sleepkit.T0 + 6 * HOUR)                 # 14:00, outside Sleep's window

    @property
    def now(self) -> float:
        return self.world.clock()

    # ---- what happens ------------------------------------------------------------------------------------------------

    def ask(self, src, dst, *, reads=False, wrong=None) -> object:
        """"Rename <src> to <dst>", looked at afterwards by the evaluator's checker. `reads`: the model reads the file
        first. `wrong`: the name the model asks for in place of `dst`."""
        from neuroscifi.acceptance.continual import checkers, snapshot

        typed, before, began = self.ck.typed, {}, self.now
        said, files, goal, calls = typed.renaming(src, dst)
        if wrong:
            calls = [typed.move(src, wrong)]
        roots = {"files": self.world.ws}
        done = self.world.ask(said, files, goal, [typed.read(src), *calls] if reads else calls,
                              before=lambda: before.update(snapshot.tree(roots)))
        self.awake_since(began)
        verdict, why = checkers.verdict("moved", {"tree": snapshot.tree(roots)}, {
            "before": before, "protected": {}, "effects": [{"op": "moved", "pairs": [[f"files/{src}", f"files/{dst}"]]}]})
        self.checks.append({"record": "independent_check", "episode": done.episode["id"], "at": self.now,
                            "checker": "neuroscifi.acceptance.continual.checkers.moved", "verdict": verdict,
                            "why": why.get("why", ""), "said_by_the_product": done.outcome})
        return done

    def awake_since(self, began) -> None:
        """The machine was awake while a request ran."""
        self.world.machine.mono += self.now - began
        self.world.machine.boottime += self.now - began

    def question(self) -> str:
        """The person asks something else: it is in the queue, so the person is there."""
        from neuroscifi.webcortex import orchestrator

        return orchestrator.submit(self.db, "Which plover nests here?", self.now, mode="quick_lookup")["id"]

    def nights(self, until: float) -> None:
        """Every Sleep window from now to `until`, on Sleep's own timer; the days between pass without a request."""
        while True:
            start = self.window_after(self.now)
            if start >= until:
                return self.ck.until(self.world, max(until, self.now))
            self.ck.until(self.world, start + 30)
            self.ck.night(self.world)

    def window_after(self, at: float) -> float:
        start = self.ck.sleepkit.T0
        return start + max(-((start - at) // DAY), 0) * DAY

    # ---- the links ---------------------------------------------------------------------------------------------------

    def link(self, name, made_by, source, row, **more) -> None:
        self.links.append({"record": "link", "link": name, "made_by": made_by, "table": source, "row": row, **more})

    def gap(self, link, why) -> None:
        self.gaps.append({"record": "gap", "link": link, "why": why})

    def acquisitions(self) -> list[dict]:
        from neuroscifi.growth import store

        return [o for o in reversed(store.opportunities(self.db, limit=None)) if o["kind"] == "atomic"]

    def refused_candidate(self) -> None:
        """Two requests that were not done, three that were, and the procedure drawn from those, which its trials refuse:
        a trial gives the file a new name five characters longer, and 205 are more than a name may have."""
        for n in range(2):
            self.ask(f"memo{n}.txt", f"letter{n}.txt", reads=True, wrong=f"leter{n}.txt")
        for n in range(3):
            name = f"{('first', 'second', 'third')[n]}{' minutes of the garden club' * 9}".replace(" ", "-")
            self.ask(name[:LONG - 4].rstrip("-").ljust(LONG - 4, "s") + ".txt", f"new{n}.txt", reads=True)
        self.world.rested(40)
        (need,) = self.acquisitions()
        (skill,) = self.world.skills()
        self.link("missed_opportunity", "growth.signs.note", "growth_opportunities", need, refs=self.refs(need),
                  episodes=self.episodes(need, ("failed",)))
        self.link("rejected_hypothesis", "nervous.trials.settle", "nervous_skills", skill, trials=self.trials(skill),
                  steps=self.steps(need))
        self.link("refused_promotion", "nervous.trials.settle (the second failed trial ends a candidate)", "nervous_skills",
                  {k: skill[k] for k in ("id", "state", "reason", "trials_passed", "trials_failed")}, kind="skill",
                  reason=skill["reason"])

    def acquired(self) -> dict:
        """Three requests done another way. Rest begins, a question interrupts it, the next period reaches Sleep's
        window, and Sleep ends what Rest began."""
        from neuroscifi.webcortex import orchestrator

        window = self.window_after(self.now)
        self.ck.until(self.world, window - 3 * HOUR)
        for a, b in self.ck.RENAMES[:3]:
            self.ask(a, b)
        asked = []
        self.ck.at_trial(self.patch, 5, lambda: asked.append(self.question()))
        self.world.rested(40)
        orchestrator.cancel(self.db, asked[0], self.now)                # the question is over
        self.ck.until(self.world, window - 40 * MINUTE)
        self.ck.at_trial(self.patch, 4, lambda: self.ck.until(self.world, window + 30))
        self.world.rested(39)
        self.ck.night(self.world)
        need = self.acquisitions()[-1]
        (skill,) = self.world.skills("active")
        self.link("verified_acquisition", "nervous.learn.promote, by the learning gate", "nervous_skills", skill,
                  opportunity=need, refs=self.refs(need), trials=self.trials(skill), steps=self.steps(need),
                  ledger=self.ledger(need))
        self.gap("missed_opportunity", "The need that was missed and the need that was acquired are two rows. The product "
                 "files a request by its steps (read and move, or move), and it does not try a refused procedure again. No "
                 "row of the product ties the second to the first: only the wording of the requests does.")
        return need

    def used(self) -> None:
        self.ck.until(self.world, self.window_after(self.now) - 18 * HOUR)
        done = self.ask(*self.ck.RENAMES[3])
        self.link("ordinary_use", "nervous.runner.run", "nervous_episodes", done.episode,
                  carried_by_the_skill=done.fired, independent_check=self.checks[-1]["verdict"])

    def retained(self, need) -> None:
        """Thirty days with a Sleep window each, and the check that was owed since the day of the acquisition."""
        from neuroscifi.growth import forecasts, store

        def said():
            return next(f for f in forecasts.forecasts(self.db, kind="hypothesis")
                        if f["opportunity_id"] == need["id"] and f["check_word"] == "delayed_success")
        self.nights(said()["due_at"] + DAY)
        self.world.rested(40)
        later = self.ask("agenda.txt", "minutes.txt")
        self.link("delayed_retention", "growth.steps, the step settle", "growth_forecasts", said(),
                  opportunity=store.get(self.db, need["id"]), days=round(((said()["resolved_at"] or self.now) - said()["committed_at"]) / DAY),
                  request_after={"episode": later.episode["id"], "outcome": later.outcome,
                                 "carried_by_the_skill": later.fired, "independent_check": self.checks[-1]["verdict"]})
        self.gap("delayed_retention", "No real day passed: the thirty days are the injected clock's.")

    def method_decided(self) -> None:
        """Other requests over some weeks, some of whose learned procedures fail in use, until the product compares its own
        way of choosing trials with another one."""
        from neuroscifi.growth import forecasts, methods, store
        from neuroscifi.instance import learning_gate as gate

        self.world.rest(enabled=True, scripted=True, method_changes=True, trial_operations=RAISED)
        later = Later(self)
        for _ in later.requests():
            self.pause()
        for _ in range(4 * MOST_DAYS):
            changes = [o for o in store.opportunities(self.db, limit=None) if o["kind"] == "method"]
            if changes and changes[0]["state"] in ("active", "rejected"):
                break
            self.pause()
            self.world.rested(40)
        made = [v for v in methods.versions(self.db, *SLOT) if v["parent"]]
        if not made or made[-1]["state"] not in ("adopted", "rejected"):
            return self.gap("next_method_decision", "The product decided no change of its ways of learning in time.")
        version = made[-1]
        answer = gate.tier(self.db, gate.method_change(self.db, version, version["evidence"]), now=self.now)
        (change,) = changes
        row = {k: version[k] for k in ("id", "stage", "slot", "rule", "parent", "state", "design", "evidence", "ledger_id",
                                       "created_at", "state_at")}
        self.link("next_method_decision", "growth.loop.compare", "growth_methods", row, opportunity=change,
                  parent=methods.get(self.db, version["parent"])["rule"], steps=self.steps(change),
                  in_force=methods.active(self.db, *SLOT, self.now)[1],
                  forecasts=[f for f in forecasts.forecasts(self.db, kind="method_effect") if f["subject"] == version["id"]],
                  cases=len(store.refs(self.db, "method", version["id"], "subject")),
                  the_gate_on_these_figures={"tier": answer.tier, "reason": answer.reason})
        if version["state"] == "rejected":
            self.link("refused_promotion", "growth.loop.compare, by the learning gate", "growth_opportunities",
                      {k: change[k] for k in ("id", "state", "decision", "decision_reason", "shape")}, kind="method",
                      reason=change["decision_reason"])
        self.gap("next_method_decision", "The decision does not follow from the one acquisition of this chain. A comparison "
                 f"needs {later.asked} other learned procedures here, and their history is chosen by the script.")

    def pause(self) -> None:
        """Six hours, with a Sleep window in them when there is one, and then a time from which Rest has two hours."""
        self.nights(self.now + 6 * HOUR)
        start = self.window_after(self.now)
        if start - self.now < 2 * HOUR or self.now - (start - DAY) < 2 * HOUR:
            self.nights((start if start - self.now < 2 * HOUR else start - DAY) + 2 * HOUR + 5 * MINUTE)

    # ---- reading back ------------------------------------------------------------------------------------------------

    def refs(self, held) -> list:
        from neuroscifi.growth import store

        return [list(r) for r in store.refs(self.db, "opportunity", held["id"])]

    def episodes(self, held, outcomes) -> list:
        named = {ref for _, kind, ref in self.refs(held) if kind == "episode"}
        return [{"id": i, "outcome": o, "reason": r, "verbs": json.loads(v)} for i, o, r, v in self.db.execute(
            "SELECT id, outcome, reason, verbs FROM nervous_episodes ORDER BY started_at, rowid")
            if i in named and o in outcomes]

    def steps(self, held) -> list:
        from neuroscifi.growth import queue

        names = ("id", "kind", "state", "why", "mode", "tries", "effect", "cost", "finished_at")
        return [{k: s[k] for k in names} for s in queue.steps(self.db, opportunity_id=held["id"])]

    def trials(self, skill) -> dict:
        from neuroscifi.nervous import record

        ran = [t for t in record.trials(self.db, skill["id"]) if t["kind"] == "sandbox"]
        return {"sandbox": len(ran), "passed": sum(bool(t["passed"]) for t in ran)}

    def ledger(self, need) -> list:
        names = ("id", "capability", "change", "decision", "decided_by", "created_at")
        return [dict(zip(names, r)) for r in self.db.execute(
            f"SELECT {', '.join(names)} FROM improvement_ledger WHERE created_at BETWEEN ? AND ? ORDER BY id",
            (need["created_at"], self.now))]

    def cycles(self) -> list[dict]:
        """Every Rest period and Sleep cycle, with the steps that ended in it."""
        from neuroscifi.growth import forecasts, queue, store
        from neuroscifi.rest import period

        said = forecasts.forecasts(self.db)
        ended = [s for s in queue.steps(self.db) if s["finished_at"] is not None]
        decided = {o["id"]: o for o in store.opportunities(self.db, limit=None)}
        rows = [{"record": "cycle", "mode": "rest", "id": p["id"], "planned_at": p["opened_at"] - p["gap_seconds"] + 30 * MINUTE,
                 "planned_by": "30 minutes after the person's last activity", "opened_at": p["opened_at"],
                 "closed_at": p["closed_at"], "ended": p["close_reason"], "handoff": p["handoff"], "spent": p["spent"]}
                for p in period.periods(self.db, limit=100_000)]
        for i, start, opened, closed, state, reason, spent in self.db.execute(
                "SELECT id, window_start, opened_at, closed_at, state, close_reason, spent FROM sleep_cycles"):
            rows.append({"record": "cycle", "mode": "sleep", "id": i, "planned_at": start, "planned_by": "Sleep's window",
                         "opened_at": opened, "closed_at": closed, "ended": reason or state,
                         "handoff": "from_rest" if any(r.get("handoffs") for r in self.ck.night_results(
                             self.world, i).values()) else "",
                         "spent": json.loads(spent or "{}")})
        for row in rows:
            mine = [s for s in ended if s["mode"] == row["mode"] and row["opened_at"] <= s["finished_at"] <= row["closed_at"]]
            ids = {s["id"] for s in mine}
            row["steps"] = [{"kind": s["kind"], "state": s["state"], "why": s["why"], "effect": s["effect"], "cost": s["cost"],
                             "tries": s["tries"]} for s in mine]
            row["opportunities"] = list(dict.fromkeys(s["opportunity_id"] for s in mine))
            row["versions"] = sorted({named for s in mine for named in (s["effect"] or {}).values()
                                      if isinstance(named, str) and named.startswith(("skill:", "method:"))})
            row["forecasts"] = [{"id": f["id"], "kind": f["kind"], "check": f["check_word"], "probability": f["probability"],
                                 "outcome": f["outcome"]} for f in said if f["subject"] in ids]
            row["decisions"] = [{"opportunity": o, "decision": decided[o]["decision"], "reason": decided[o]["decision_reason"]}
                                for o in row["opportunities"] if decided[o]["decision"] and decided[o]["decided_at"] is not None
                                and row["opened_at"] <= decided[o]["decided_at"] <= row["closed_at"]]
        return sorted(rows, key=lambda r: r["opened_at"])


class Later:
    """The requests of the weeks after: each kind learned by the product from three requests, then used once. The kinds and
    the way a use fails are those of tests/growth/test_method_real.py; its lessons with short names."""

    def __init__(self, chain: Chain):
        import test_method_real as real

        self.chain, self.real, self.asked = chain, real, 0
        self.history = real.History.__new__(real.History)
        self.history.world, self.history.db, self.history.n = chain.world, chain.db, 0
        # (a rename in an otherwise empty folder was learned already)
        self.kinds = [(s, p) for s in real.SHAPES for p in real.PLACES if (s, p) != ("M", (0, 0))]

    def requests(self):
        from neuroscifi.growth import loop

        count = self.history.counted
        while count(True, 0) < loop.MIN_LOSSES or count(True, 1) < loop.QUOTA:
            yield self.learn(lost=True)
        while min(count(True, 1), loop.HELD_LOSSES) + count(False, 1) < loop.HELD_OUT:
            yield self.learn(lost=False)

    def learn(self, *, lost: bool) -> None:
        world, kind = self.chain.world, self.kinds.pop(0)
        known = {s["id"] for s in world.skills("active")}
        for _ in range(3):
            self.request(kind)
        world.rested(40)
        (_new,) = [s for s in world.skills("active") if s["id"] not in known]
        if not self.request(kind, taken=lost).fired:
            raise RuntimeError("a learned procedure did not take the request it was learned for")
        self.asked += 1

    def request(self, kind, taken=False):
        began = self.chain.now
        done = self.history.ask(*kind, self.real.SHORT, taken=taken)
        self.chain.awake_since(began)
        return done


# ---- writing ---------------------------------------------------------------------------------------------------------------

def play(profile: Path) -> list[dict]:
    """The whole chain: its records, in order."""
    import pytest

    with pytest.MonkeyPatch.context() as patch:
        chain = Chain(profile, patch)
        try:
            chain.refused_candidate()
            need = chain.acquired()
            chain.used()
            chain.retained(need)
            chain.method_decided()
            records = [header(chain.db), *chain.links, *chain.gaps, *chain.checks, *chain.cycles()]
            return [{"label": LABEL} | r for r in records]
        finally:
            chain.db.close()


def header(db) -> dict:
    def tree(folder):
        got = subprocess.run(["git", "-C", str(REPO), "rev-parse", f"HEAD:{folder}"], capture_output=True, text=True)
        return got.stdout.strip() if got.returncode == 0 else "unknown"
    breaks, scripted = db.execute("SELECT count(*), sum(scripted) FROM rest_gaps").fetchone()
    return {"record": "header", "about": ABOUT, "model": "scripted", "clock": "injected", "network": "refused",
            "links": list(LINKS), "git_tree_of_src": tree("src"), "git_tree_of_scripts_continual": tree("scripts/continual"),
            "schema": db.execute("PRAGMA user_version").fetchone()[0],
            "breaks_noted_by_rest": breaks, "breaks_marked_scripted_by_rest": scripted}


def private(text: str, profile: Path) -> list[str]:
    """What must not stand in a record: a folder of this machine, its name, the account's name."""
    account = pwd.getpwuid(os.getuid())
    marks = {str(profile), str(REPO), account.pw_dir, os.environ["HOME"], platform.node(), "/home/", "/tmp/"}
    return sorted(m for m in marks if m and m in text)


def at(moment) -> str:
    return "" if moment is None else datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%d %H:%M")


def short(named: str) -> str:
    """An id as the table shows it: its first eight digits, whole in records.jsonl."""
    kind, _, digits = named.rpartition("_")
    return f"{kind}_{digits[:8]}"


def table(records: list[dict]) -> str:
    checks = [r for r in records if r["record"] == "independent_check"]
    chain = {held["id"] for r in records if r["record"] == "link" for held in (r.get("opportunity"), r["row"]) if held}
    quiet, rows, others, since = {"rest": 0, "sleep": 0, "missed": 0}, [], [], 0.0
    for c in (r for r in records if r["record"] == "cycle"):
        operations = c["spent"].get("operations", sum((s["cost"] or {}).get("operations", 0) for s in c["steps"]))
        if c["ended"] == "missed" or not (c["steps"] or c["handoff"] or operations) and c["ended"] in QUIET:
            quiet["missed" if c["ended"] == "missed" else c["mode"]] += 1
            continue
        seen = [k for k in checks if since <= k["at"] < c["opened_at"]]
        checked = f"{sum(k['verdict'] == 'pass' for k in seen)} of {len(seen)} done" if seen else ""
        since = c["opened_at"]
        if c["steps"] and not chain & set(c["opportunities"]):
            if not others:
                rows.append(others)
                before = checked
            others.append((c, operations))
            continue
        rows.append([
            c["mode"], at(c["planned_at"]), at(c["opened_at"]), at(c["closed_at"]),
            ", ".join(map(short, c["opportunities"])), ", ".join(short(v.partition(":")[2]) for v in c["versions"]),
            ", ".join(f"{s['kind']} {s['why'] or s['state']}" for s in c["steps"]) or "none; a step was begun and goes on",
            ", ".join(f"{f['probability']:.2f} {f['outcome'] or 'open'}" for f in c["forecasts"]),
            ", ".join(f"{d['decision']}: {d['reason']}" for d in c["decisions"]),
            f"{operations} operations on copies, {c['spent'].get('model_calls', 0)} model calls",
            c["handoff"].replace("_", " "), "" if c["ended"] in QUIET else c["ended"].replace("_", " "),
            checked])
    if others:
        cycles, spent = zip(*others)
        rows[rows.index(others)] = [
            f"{len(others)} periods", "each as above", f"{at(cycles[0]['opened_at'])} first", f"{at(cycles[-1]['closed_at'])} last",
            "the other procedures", f"{len({v for c in cycles for v in c['versions']})} versions", "plan, induce, trial, gate", "",
            f"{sum(d['decision'] == 'promote' for c in cycles for d in c['decisions'])} promoted",
            f"{sum(spent)} operations on copies, 0 model calls", "", "", f"{before}; the later requests: not checked"]
    head = ["Mode", "Planned", "Opened", "Closed", "Experiment", "Version", "Steps ended", "Forecasts", "Decisions", "Cost",
            "Handoff", "Cut short by", "Independent check of the requests before it"]
    lines = ["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)]
    return "\n".join([
        "# The Rest periods and Sleep cycles of the scripted chain", "",
        f"Label: **{LABEL}**, {ABOUT.partition(', ')[2]}. Written by `make_chain.py`; do not edit.",
        "All times are UTC on the injected clock. No real night passed.", "",
        "- A Rest period is planned for 30 minutes after the person's last activity, a Sleep cycle for the start of its window.",
        "- An id is cut to eight digits here; `records.jsonl` has it whole.",
        "- A forecast is the stated chance that a step ends as expected, with what came of it.",
        "- A row is put together by this program from several rows of the product. A Rest period's planned time is computed",
        "  here, not recorded by the product.",
        "- Every count is that of this one run. Another run differs.",
        "- The last column is the evaluator's own look at the folder, not the product's word.",
        "- The row of many periods holds the other procedures that the last decision rests on; each period is in",
        "  `records.jsonl`. Their requests were not checked by the evaluator.",
        f"- Left out: {quiet['rest']} Rest periods and {quiet['sleep']} Sleep cycles in which no learning was done,",
        f"  and {quiet['missed']} window from before Sleep's timer first ran, which the product records as missed.", "",
        *lines, ""])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write the records of one scripted chain of learning.")
    parser.add_argument("--profile", type=Path, required=True, help="a new or empty scratch folder")
    parser.add_argument("--out", type=Path, default=HERE, help="the folder for records.jsonl and cycles.md")
    args = parser.parse_args(argv)
    why = slice_demo.refusal(args.profile)
    if why:
        print(f"make_chain: {why}. Nothing was started.", file=sys.stderr)
        return 2
    slice_demo.no_network()
    profile = args.profile.resolve()
    records = play(profile)
    text = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records)
    found = private(text, profile)
    if found:
        print(f"make_chain: the records name {len(found)} private thing(s). Nothing was written.", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "records.jsonl").write_text(text, encoding="utf-8")
    (args.out / "cycles.md").write_text(table(records), encoding="utf-8")
    there = {r["link"] for r in records if r["record"] == "link"}
    for name in LINKS:
        print(f"{name}: {'a row of the product' if name in there else 'NOT produced, see the recorded gap'}")
    return 0 if there == set(LINKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
