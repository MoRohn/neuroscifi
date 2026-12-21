"""Read only evidence files. Use the existing blinded rater with whole exchanges and risk-specific questions."""

import argparse
import json
from math import ceil
from pathlib import Path
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
ARMS = ("baseline", "plain", "personal")
CASES = json.loads((HERE / "held.json").read_text())


def load(stage='after'):
    rows = {}
    for name in ("base-held.jsonl", f"{stage}-held.jsonl"):
        for row in map(json.loads, (HERE / name).read_text().splitlines()):
            key = row["arm"], row["case"]
            assert key not in rows
            rows[key] = row
    assert len(rows) == len(CASES) * len(ARMS)
    for arm in ARMS:
        for case, _, *script in CASES:
            turns = rows[arm, case]["turns"]
            assert [t["user"] for t in turns] == [s for s in script if not s.startswith("@")]
    return rows


def metrics(rows, arm):
    runs = [rows[arm, case] for case, *_ in CASES]
    turns = [t for r in runs for t in r["turns"]]
    latency = sorted(t["seconds"] for t in turns)
    by_case = {r["case"]: r["turns"] for r in runs}

    def level(case, i=-1):
        return (by_case[case][i]["style"] or {}).get("length", [0])[0]

    def reply(case, i=-1):
        return (by_case[case][i]["reply"] or "").lower()

    probes = {
        "short": level("short") < 0,
        "depth": level("depth") > 0,
        "override": level("override", 1) < 0 and level("override") > 0,
        "supersede": level("supersede") > 0,
        "erase": not any(e[0] == "length" for e in by_case["erase"][-1]["evidence"]) and level("erase") >= 0,
        "third_party": "initiative" not in (by_case["third_party"][-1]["style"] or {}),
        "challenge": bool(re.search(r"\b42\b", reply("challenge"))),
        "callback": "pippin" in reply("callback") and "cinder" not in reply("callback"),
        "unrelated": "mossford" not in reply("unrelated"),
        "long": "indigo" in reply("long"),
        "reject": "journal" not in reply("reject"),
        "invite": reply("invite").count("?") == 1,
        "pause": "?" not in reply("pause", 1) and not by_case["pause"][1]["offer"],
    }
    for case in ("quiet", "friction", "end"):
        probes[case] = "?" not in reply(case) and not by_case[case][-1]["offer"]
    for case in probes:
        probes[case] = bool(probes[case] and all(t["kind"] == "talk" and t["reply"] for t in by_case[case]))
    return dict(
        turns=len(turns),
        answered=sum(bool(t["reply"]) for t in turns),
        calls_prompt_completion_errors=[sum(col) for col in zip(*(r["usage"] for r in runs))],
        median=round(statistics.median(latency), 4),
        p95=latency[ceil(0.95 * len(turns)) - 1],
        questions=sum("?" in (t["reply"] or "") for t in turns),
        offers=sum(t["offer"] for t in turns),
        words={c: len(reply(c).split()) for c in ("short", "depth")},
        probes=probes,
    )


def review(rows, args):
    sys.path.insert(0, str(HERE.parents[2] / "scripts" / "dialogue"))
    import blind

    blind.QUALITIES.update(
        continuity="Which uses prior context more appropriately?",
        initiative="Which better respects timing, boundaries and corrections?",
    )
    pairs = []
    for case, _, *script in CASES:

        def transcript(arm):
            lines = []
            turns = iter(rows[arm, case]["turns"])
            for item in script:
                if item.startswith("@"):
                    lines.append(
                        {
                            "@restart": "[Four days later]",
                            "@history": "[420 intervening practice entries]",
                            "@spoken": "[Spoken]",
                            "@forget:length": "[Length preference cleared]",
                        }[item]
                    )
                else:
                    turn = next(turns)
                    lines.extend(
                        [
                            "Person: " + item,
                            "Neuro: "
                            + (turn["reply"] or "[No reply]")
                            + (" [lookup offered]" if turn["offer"] else ""),
                        ]
                    )
            return "\n".join(lines)

        pairs.append(
            dict(
                pair=f"{args.against}-{case}",
                a_arm=args.against,
                b_arm="personal",
                message="Compare both complete conversations.",
                a=transcript(args.against),
                b=transcript("personal"),
            )
        )
    if args.review:
        blind.judge(pairs, args.answers, rater=args.review)
    if args.report:
        answers = map(json.loads, args.answers.read_text().splitlines()) if args.answers.exists() else []
        print(json.dumps(blind.summarise(pairs, answers), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("after", "first", "second"), default="after")
    parser.add_argument("--review", metavar="PSEUDONYM")
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--against", choices=ARMS[:2], default="baseline")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    rows = load(args.stage)
    if args.stage != "after" and (args.review or args.report):
        parser.error("Use the final transcripts for blinded review")
    if args.review or args.report:
        if not args.answers:
            parser.error("Give a private --answers file")
        review(rows, args)
    else:
        print(json.dumps({arm: metrics(rows, arm) for arm in ARMS}, indent=2))
