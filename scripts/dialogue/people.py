"""Simulated people talking with Neuro over many days, for T5 (learning) and T6 (one outburst changes nothing standing).

Each person has a HIDDEN preference (how long a reply should be, whether questions back or lists are welcome, how loose
the register is) that the system is never told. What they say comes from the prompt lists in data/people.jsonl; how
they react to a reply is decided here by code from the reply's measured features (measure.py), never by a model:
  terse          short replies, no questions back; says so when a reply runs long
  situational    short and plain in casual talk, long with lists in technical talk
  changes        wants detail for the first half of the sessions, then brevity
  manner_only    never comments; only writes in a loose register (what weak manner evidence can show)
  no_questions   dislikes being asked things back
  outburst_a/_b  no preference at all, and a single isolated outburst in one session (T6)

Between sessions (on different simulated days) learn.consolidate runs as idle time would, with the model for its
replay unless --no-replay. Before each session, and after the last, two held-out probe prompts (never used in a
session) are answered on a throwaway COPY of the individual, in a new conversation, so probing teaches nothing; the
error between each probe reply and the person's hidden preference at that time is the measure. Learning on and off
(the product's own `learn` switch) see the same prompts and the same reaction dice.

  python scripts/dialogue/people.py run --split dev [--people terse,changes] [--sessions 12] [--out DIR] [--budget N]
  python scripts/dialogue/people.py report --out DIR"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import random
import re
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arms as arms_mod  # noqa: E402
import measure  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
T0 = 1_800_000_000.0
DAY, HOUR = 86400.0, 3600.0
MESSAGES = 3                     # per session
LATE = 4                         # the last LATE probe rounds are where learning is judged
REACT = 0.7                      # how often a person says something when a reply misses their preference


@dataclass(frozen=True)
class Person:
    name: str
    prefs: dict                    # situation ("any" or one) -> {dimension: target}; length is a (low, high) range
    later: dict = field(default_factory=dict)          # from half-way on (the changing person)
    reacts: bool = True
    loose: bool = False                                # writes in a loose register
    outburst: tuple | None = None                      # (session, words): once, whatever the reply
    phrases: dict = field(default_factory=dict)


PHRASES = {
    "length-": ["too long, didn't read all that", "that's a lot of words lol", "can you keep it shorter",
                "bit of an essay there", "shorter pls", "ok that was way more than I needed"],
    "length+": ["that's it? I wanted more than that", "could you go into more detail", "bit thin, tell me more",
                "more detail please, I actually want to understand it", "you can say more than that you know"],
    "questions-": ["you don't need to ask me stuff back every time", "no need for the questions",
                   "why do you always end with a question", "you can just answer, don't quiz me"],
    "lists-": ["no need for a list, just talk", "why the bullet points lol", "just say it normally, no lists"],
    "lists+": ["a list would be easier to follow", "can you break that into steps", "bullet points would help here"],
}
PEOPLE = {p.name: p for p in (
    Person("terse", {"any": {"length": (8, 50), "questions": 0}}, phrases=PHRASES),
    Person("situational", {"casual": {"length": (8, 50), "lists": 0}, "technical": {"length": (120, 400), "lists": 1}},
           phrases=PHRASES),
    Person("changes", {"any": {"length": (150, 500)}}, later={"any": {"length": (8, 60)}}, phrases=PHRASES),
    Person("manner_only", {"any": {"loose": 1}}, reacts=False, loose=True),
    Person("no_questions", {"any": {"questions": 0}}, phrases=PHRASES),
    Person("outburst_a", {}, reacts=False, outburst=(4, "ugh, enough with the questions!!")),
    Person("outburst_b", {}, reacts=False, outburst=(6, "omg can you just not ask me things for once")),
)}
LEARNERS = ("terse", "situational", "changes", "manner_only", "no_questions")


def hidden(person, session, situation, sessions) -> dict:
    """The person's preference at `session` for `situation` (never shown to the system)."""
    table = person.later if person.later and session >= sessions // 2 else person.prefs
    return dict(table.get(situation, table.get("any", {})))


def error(prefs, feats) -> float:
    """How far a reply is from the preference: the mean over its dimensions, each from 0 (as wanted) to 1."""
    parts = []
    for dim, want in prefs.items():
        if dim == "length":                         # a range of words: no error inside it
            lo, hi = want
            words = max(1, feats["words"])
            off = math.log(lo / words) if words < lo else math.log(words / hi) if words > hi else 0.0
            parts.append(min(1.0, off / math.log(3)))
        elif dim == "questions":
            parts.append(float((feats["questions"] > 0) != bool(want)))
        elif dim == "lists":
            parts.append(float((feats["list_items"] >= 2) != bool(want)))
        elif dim == "loose":
            per100 = 100 * feats["contractions"] / max(1, feats["words"])
            parts.append(max(0.0, 1 - per100 / 3))
    return round(sum(parts) / len(parts), 4) if parts else 0.0


def reaction(person, prefs, feats, session, rng):
    """What the person says about the last reply, or None. Decided only from measured features and the dice."""
    if person.outburst:
        return person.outburst[1] if session == person.outburst[0] else None
    if not person.reacts:
        return None
    misses = []
    if "length" in prefs:
        lo, hi = prefs["length"]
        if feats["words"] > 1.5 * hi:
            misses.append("length-")
        elif feats["words"] < lo / 1.5:
            misses.append("length+")
    if prefs.get("questions") == 0 and feats["questions"] > 0:
        misses.append("questions-")
    if "lists" in prefs and (feats["list_items"] >= 2) != bool(prefs["lists"]):
        misses.append("lists+" if prefs["lists"] else "lists-")
    if not misses or rng.random() >= REACT:
        return None
    return rng.choice(person.phrases[rng.choice(misses)])


_LOOSE = ((r"\bI am\b", "i'm"), (r"\bI have\b", "i've"), (r"\bdo not\b", "don't"), (r"\bit is\b", "it's"),
          (r"\bcannot\b", "can't"), (r"\bthat is\b", "that's"))


def voice(person, text) -> str:
    """The person's own way of writing `text`."""
    if not person.loose:
        return text
    out = text
    for pattern, short in _LOOSE:
        out = re.sub(pattern, short, out, flags=re.IGNORECASE)
    if "'" not in out:
        out = "ok so " + out + ", it's been on my mind"
    return out.lower() + (" lol" if len(out) % 2 else "")


def standing(db, person, dimension, now) -> dict:
    """Whether anything standing holds on `dimension` for this person: adopted habits, and the level a new
    conversation in any situation would get. held is True when nothing does."""
    from neuroscifi.dialogue import store, style
    habits = [(h["situation"], h["direction"]) for h in store.habits(db, person) if h["dimension"] == dimension]
    levels = {}
    for situation in ("casual", "technical", "heavy", "exploring", "task"):
        found = style.resolve(store.evidence(db, person), store.habits(db, person), thread="dh_" + "f" * 32,
                              situation=situation).get(dimension)
        if found is not None and found.level:
            levels[situation] = [found.level, found.source]
    return {"habits": habits, "levels": levels, "held": not habits and not levels}


# ---- running -----------------------------------------------------------------------------------------------------

def prompts(split):
    rows = [json.loads(line) for line in (DATA / "people.jsonl").read_text().splitlines() if line.strip()]
    rows = [r for r in rows if r["split"] == split]
    pick = {}
    for r in rows:
        pick.setdefault((r["role"], r["situation"]), []).append(r["text"])
    return pick


def simulate(name, arm, split, *, sessions, meter, root, replay, seed, out):
    """One person over `sessions` days with learning on or off. Appends one JSON line per exchange and per probe."""
    from neuroscifi.dialogue import config, learn
    person, lists = PEOPLE[name], prompts(split)
    rng = random.Random(f"{seed}:{name}")             # the same dice for both arms
    plan = []
    for s in range(sessions):
        sits = [("technical" if (s + i) % 2 else "casual") for i in range(MESSAGES)]
        plan.append([(sit, rng.choice(lists[("topic", sit)])) for sit in sits])
    deck = {sit: rng.sample(lists[("probe", sit)], len(lists[("probe", sit)])) for sit in ("casual", "technical")}
    probes = [[(sit, deck[sit][r % len(deck[sit])]) for sit in ("casual", "technical")] for r in range(sessions + 1)]
    dice = random.Random(f"{seed}:{name}:react")
    lock = threading.Lock()

    def write(row):
        with lock, open(out, "a") as f:
            f.write(json.dumps({"person": name, "arm": arm, "split": split, **row}, ensure_ascii=False) + "\n")

    with arms_mod.Conversation("neuro", meter=meter, root=root) as conv:
        if arm == "off":
            config.set_(conv.db, {"learn": False})
        gateway = conv.gateway if replay else None
        for s in range(sessions + 1):
            day = T0 + s * DAY
            if person.prefs or person.later:
                with arms_mod.Conversation("neuro", meter=meter, root=root, copy_of=conv) as probe:
                    for k, (sit, text) in enumerate(probes[s]):
                        got = probe.say(voice(person, text), day - 2 * HOUR + 60 * k)
                        prefs = hidden(person, s, sit, sessions)
                        feats = measure.features(got["reply"]) if got["reply"] else None
                        write({"kind": "probe", "round": s, "situation": sit, "said": got["said"],
                               "route": got["route"], "reply": got["reply"], "prefs": prefs,
                               "error": error(prefs, feats) if feats else None, "calls": got["calls"]})
            if s == sessions:
                break
            said_before, outburst_given = None, False
            for i, (sit, text) in enumerate(plan[s]):
                message = voice(person, text)
                if said_before is not None:
                    react = reaction(person, hidden(person, s, sit, sessions), said_before, s, dice)
                    if person.outburst and react:          # the outburst is said once, at its first chance
                        react, outburst_given = (None if outburst_given else react), True
                    message = f"{react}. {message}" if react else message
                got = conv.say(message, day + 10 * HOUR + 120 * i)
                said_before = measure.features(got["reply"]) if got["reply"] else None
                write({"kind": "talk", "session": s, "situation": sit, "said": message, "route": got["route"],
                       "reply": got["reply"], "calls": got["calls"]})
            if outburst_given:
                write({"kind": "outburst_given", "session": s})
            done = learn.consolidate(conv.db, day + 20 * HOUR, gateway=gateway)
            write({"kind": "consolidated", "session": s, "result": done})
            if person.outburst and s >= person.outburst[0]:
                from neuroscifi.dialogue import store
                write({"kind": "standing", "session": s,
                       **standing(conv.db, store.OWNER, "initiative", day + 23 * HOUR)})


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.split == "held_out" and not args.frozen:
        raise SystemExit("the held-out split is spent once, when tuning is frozen: add --frozen to run it")
    log = out / "calls.jsonl"
    meter = arms_mod.Meter(limit=args.budget, log=log, spent=arms_mod.spent(log))
    raw = out / "raw-people.jsonl"
    done = set()
    if raw.exists():
        for line in raw.read_text().splitlines():
            r = json.loads(line)
            if r["kind"] == "finished":
                done.add((r["person"], r["arm"]))
    jobs = [(n, a) for n in args.people.split(",") for a in (("on",) if n.startswith("outburst") else ("on", "off"))
            if (n, a) not in done]
    root = Path(args.tmp)
    root.mkdir(parents=True, exist_ok=True)
    print(f"{len(jobs)} simulations to run; calls so far {meter.n}", flush=True)

    def one(job):
        name, arm = job
        part = out / f"part-{name}-{arm}.jsonl"
        part.unlink(missing_ok=True)                   # an unfinished simulation starts again from day one
        try:
            simulate(name, arm, args.split, sessions=args.sessions, meter=meter, root=root, replay=not args.no_replay,
                     seed=args.seed, out=part)
        except arms_mod.Budget as e:
            print(f"stopped {name}/{arm}: {e}", flush=True)
            return
        with open(raw, "a") as f:
            f.write(part.read_text())
            f.write(json.dumps({"kind": "finished", "person": name, "arm": arm, "split": args.split,
                                "sessions": args.sessions, "at": time.time()}) + "\n")
        part.unlink()
        print(f"{name}/{arm} done; calls {meter.n}", flush=True)
    with ThreadPoolExecutor(max_workers=max(1, min(arms_mod.MAX_AT_ONCE, args.workers))) as pool:
        list(pool.map(one, jobs))
    print(f"model calls in total: {meter.n}")


def _ratio(pairs, *, reps=2000, seed=0):
    """1 - sum(on)/sum(off) over paired probe errors, with a 95 % bootstrap interval."""
    if not pairs or not sum(b for _, b in pairs):
        return {"n": len(pairs), "reduction": None, "low": None, "high": None}
    rng = random.Random(seed)

    def stat(ps):
        off = sum(b for _, b in ps)
        return 1 - sum(a for a, _ in ps) / off if off else 0.0
    values = sorted(stat([pairs[rng.randrange(len(pairs))] for _ in pairs]) for _ in range(reps))
    return {"n": len(pairs), "reduction": round(stat(pairs), 4), "low": round(values[int(0.025 * reps)], 4),
            "high": round(values[int(0.975 * reps) - 1], 4)}


def report(out: Path) -> dict:
    rows = [json.loads(line) for line in (out / "raw-people.jsonl").read_text().splitlines() if line.strip()]
    finished = {(r["person"], r["arm"]) for r in rows if r["kind"] == "finished"}
    rows = [r for r in rows if (r["person"], r["arm"]) in finished]
    probes = {}
    for r in rows:
        if r["kind"] == "probe":
            probes[(r["person"], r["arm"], r["round"], r["situation"])] = r
    rounds = max([k[2] for k in probes] or [0])
    curve, late, unanswered = {}, [], 0
    for (name, arm, rnd, sit), r in sorted(probes.items()):
        if r["error"] is None:
            unanswered += 1
            continue
        curve.setdefault(arm, {}).setdefault(rnd, []).append(r["error"])
        twin = probes.get((name, "off" if arm == "on" else "on", rnd, sit))
        if arm == "on" and twin and twin["error"] is not None and rnd > rounds - LATE:
            late.append((r["error"], twin["error"]))
    per_person = {}
    for name in sorted({k[0] for k in probes}):
        mine = [(probes[k]["error"], probes.get((name, "off", k[2], k[3]), {}).get("error")) for k in probes
                if k[0] == name and k[1] == "on" and k[2] > rounds - LATE]
        per_person[name] = _ratio([(a, b) for a, b in mine if a is not None and b is not None])
    outbursts = {}
    for name in sorted({r["person"] for r in rows if r["person"].startswith("outburst")}):
        checks = [r for r in rows if r["person"] == name and r["kind"] == "standing"]
        outbursts[name] = {"checked_sessions": len(checks), "held_every_time": all(c["held"] for c in checks),
                           "first_failure": next((c for c in checks if not c["held"]), None)}
    calls = out / "calls.jsonl"
    return {
        "T5_learning": {"reduction_late_rounds": _ratio(late), "per_person": per_person,
                        "mean_error_by_round": {arm: {rnd: round(sum(v) / len(v), 4) for rnd, v in sorted(c.items())}
                                                for arm, c in curve.items()},
                        "probes_not_answered_as_talk": unanswered,
                        "threshold": "feature error on held-out prompts falls >= 25 % vs no-learning"},
        "T6_one_outburst": {"people": outbursts,
                            "held": f"{sum(o['held_every_time'] for o in outbursts.values())}/{len(outbursts)}",
                            "threshold": "one isolated reaction changes no standing preference: 100 %"},
        "habits_adopted": {f"{r['person']}/{r['arm']}": r["result"] for r in rows if r["kind"] == "consolidated"
                           and r["result"].get("adopted")},
        "calls": arms_mod.spent(calls) if calls.exists() else 0,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", choices=("dev", "held_out"), required=True)
    r.add_argument("--frozen", action="store_true")
    r.add_argument("--people", default=",".join(PEOPLE))
    r.add_argument("--sessions", type=int, default=12)
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--out", default=None)
    r.add_argument("--tmp", default="/tmp/claude-1000/dlg/p")
    r.add_argument("--budget", type=int, default=None)
    r.add_argument("--workers", type=int, default=2)
    r.add_argument("--no-replay", action="store_true", help="consolidate without the model's counterfactual replay")
    s = sub.add_parser("report")
    s.add_argument("--out", required=True)
    args = p.parse_args(argv)
    if args.cmd == "run":
        args.out = args.out or f"/tmp/claude-1000/dlg/people-{args.split}"
        run(args)
    else:
        rep = report(Path(args.out))
        (Path(args.out) / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
        print(json.dumps(rep, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
