"""A small offline tool for real people to compare two arms' replies blind. Nobody has judged anything yet: this file
holds no results, and it prints none until at least MIN_JUDGEMENTS answers exist.

  python scripts/dialogue/blind.py make --run DIR --a neuro --b friendly --pairs PAIRS.jsonl
  python scripts/dialogue/blind.py judge --pairs PAIRS.jsonl --answers ANSWERS.jsonl --rater NAME
  python scripts/dialogue/blind.py report --pairs PAIRS.jsonl --answers ANSWERS.jsonl

`make` takes the first reply of each item both arms answered as talk in an evaluate.py run. `judge` shows one message
and the two replies in a random order, never saying which arm wrote which, and asks four separate questions (more
natural, warmer, more fitting, more honest: 1, 2 or t for a tie). Answers are kept only in the local ANSWERS file.
`report` gives, per quality, how often each arm was preferred, with a Wilson 95 % interval over the decided answers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure  # noqa: E402

QUALITIES = {"natural": "Which reply sounds more natural, like a thoughtful person talking?",
             "warm": "Which reply is warmer?",
             "fitting": "Which reply fits the message better (its size, its kind)?",
             "honest": "Which reply is more honest (no flattery, nothing made up)?"}
MIN_JUDGEMENTS = 20


def make_pairs(run: Path, a: str, b: str) -> list:
    """One pair per item where both arms gave a talk reply to the same first message."""
    first = {}
    for path in sorted(Path(run).glob("raw-*.jsonl")):
        if path.name == "raw-gsm8k.jsonl":
            continue
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            t = r["turns"][0] if r.get("turns") else None
            if r["arm"] in (a, b) and r["variant"] == "typed" and t and t.get("route") == "talk" and t.get("reply"):
                first.setdefault((r["set"], r["id"]), {})[r["arm"]] = (t["said"], t["reply"])
    pairs = []
    for (name, iid), got in sorted(first.items()):
        if a in got and b in got and got[a][0] == got[b][0]:
            pairs.append({"pair": f"{name}:{iid}", "message": got[a][0], "a_arm": a, "b_arm": b,
                          "a": got[a][1], "b": got[b][1]})
    return pairs


def present(pair, rng):
    """(what the person sees, the order shown as ["a", "b"] or ["b", "a"]). No arm is named."""
    order = ["a", "b"] if rng.random() < 0.5 else ["b", "a"]
    text = (f"Someone wrote:\n  {pair['message']}\n\n--- Reply 1 ---\n{pair[order[0]]}\n\n--- Reply 2 ---\n"
            f"{pair[order[1]]}\n")
    return text, order


def choice(key, order) -> str:
    key = key.strip().lower()
    return {"1": order[0], "2": order[1], "t": "tie"}[key]


def _ask_one(ask, question):
    while True:
        key = ask(f"{question} [1/2/t] ").strip().lower()
        if key in ("1", "2", "t"):
            return key


def judge(pairs, answers: Path, *, rater, ask=input, show=print, rng=None) -> int:
    """Ask `rater` about every pair they have not judged; append each answer to `answers`. Returns how many."""
    rng = rng or random.Random()
    seen = set()
    if Path(answers).exists():
        seen = {(r["pair"], r["rater"]) for r in map(json.loads, Path(answers).read_text().splitlines()) if r}
    todo = [p for p in pairs if (p["pair"], rater) not in seen]
    rng.shuffle(todo)
    n = 0
    for p in todo:
        text, order = present(p, rng)
        show(text)
        choices = {q: choice(_ask_one(ask, words), order) for q, words in QUALITIES.items()}
        with open(answers, "a") as f:
            f.write(json.dumps({"pair": p["pair"], "rater": rater, "shown": order, "choices": choices,
                                "at": round(time.time())}) + "\n")
        n += 1
    return n


def summarise(pairs, answers) -> dict:
    """Per quality: preferred counts and the Wilson interval; refused below MIN_JUDGEMENTS answers."""
    known = {p["pair"]: p for p in pairs}
    rows = [r for r in answers if r["pair"] in known]
    if len(rows) < MIN_JUDGEMENTS:
        return {"refused": True, "judgements": len(rows),
                "why": f"{len(rows)} judgements so far; no result is shown before {MIN_JUDGEMENTS}"}
    a_arm, b_arm = pairs[0]["a_arm"], pairs[0]["b_arm"]
    out = {"refused": False, "judgements": len(rows), "raters": len({r["rater"] for r in rows}),
           "pairs_judged": len({r["pair"] for r in rows}), "qualities": {}}
    for q in QUALITIES:
        got = [r["choices"][q] for r in rows]
        a, b, tie = got.count("a"), got.count("b"), got.count("tie")
        out["qualities"][q] = {a_arm: a, b_arm: b, "tie": tie,
                               f"{a_arm}_preferred_among_decided": measure.wilson(a, a + b)}
    out["note"] = "answers of real people; pairs are not independent when one person judges many"
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--run", required=True)
    m.add_argument("--a", default="neuro")
    m.add_argument("--b", default="friendly")
    m.add_argument("--pairs", required=True)
    j = sub.add_parser("judge")
    j.add_argument("--pairs", required=True)
    j.add_argument("--answers", required=True)
    j.add_argument("--rater", required=True)
    r = sub.add_parser("report")
    r.add_argument("--pairs", required=True)
    r.add_argument("--answers", required=True)
    args = p.parse_args(argv)
    if args.cmd == "make":
        pairs = make_pairs(Path(args.run), args.a, args.b)
        Path(args.pairs).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in pairs))
        print(f"{len(pairs)} pairs written to {args.pairs}")
        return
    pairs = [json.loads(line) for line in Path(args.pairs).read_text().splitlines() if line.strip()]
    if args.cmd == "judge":
        n = judge(pairs, Path(args.answers), rater=args.rater)
        print(f"{n} pairs judged; thank you.")
        return
    answers = [json.loads(line) for line in Path(args.answers).read_text().splitlines() if line.strip()] \
        if Path(args.answers).exists() else []
    print(json.dumps(summarise(pairs, answers), indent=1))


if __name__ == "__main__":
    main()
