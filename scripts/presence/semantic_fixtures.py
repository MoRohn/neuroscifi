"""Makes the conversations of scripts/ui/semantic_eval.mjs: sentences the local chat model writes (not the author of the
code they test), with the real readings and relations of presence/meaning.py and presence/expression.py for each.

    PYTHONPATH=src .venv/bin/python scripts/presence/semantic_fixtures.py --out FILE [--split held|dev]

Uses the models of the individual's own settings (loopback only; its database is opened read-only, for those settings
alone). The conversations are made up; nothing about a person is read, and nothing is written but FILE."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import time

from neuroscifi.inference import config as iconfig
from neuroscifi.inference.gateway import Gateway
from neuroscifi.instance import store
from neuroscifi.presence import expression, meaning

SAYS = {"in": "{a} is inside {b}, or a part of it, or sheltered by it", "needs": "{a} cannot do without {b} and rests on it",
        "against": "{a} and {b} work against each other", "then": "{a} turns into {b} or brings {b} about, in that order",
        "over": "{a} is in charge of {b}", "like": "{a} and {b} are much the same", "with": "{a} and {b} are tied to each other and work together",
        "apart": "{a} and {b} have no bearing on each other"}
PAIRS = {"held": [("music", "silence"), ("teacher", "classroom"), ("engine", "software"), ("hope", "fear"), ("village", "forest"),
                  ("law", "custom"), ("theory", "experiment"), ("heart", "brain"), ("market", "government"), ("dream", "memory")],
         "third": [("painting", "frame"), ("storm", "sailor"), ("recipe", "kitchen"), ("rumour", "village"), ("pilot", "engine"),
                   ("desert", "rain"), ("mother", "daughter"), ("rhythm", "melody"), ("prison", "school"), ("patience", "anger")],
         "fresh": [("poetry", "grammar"), ("mountain", "weather"), ("doctor", "patient"), ("rumour", "truth"), ("harbour", "ship"),
                   ("habit", "courage"), ("editor", "writer"), ("glacier", "lake"), ("library", "archive"), ("justice", "mercy")],
         "dev": [("river", "city"), ("trust", "money"), ("leader", "team"), ("winter", "garden")]}


QUESTION = "What do you make of {a} and {b}?"
WEB = Path(__file__).resolve().parents[2] / "src/neuroscifi/presence/web"


class NONE:                # no embedding model: the meaning of the words answers
    class cfg:
        configured = False


def clause_texts(texts):
    """Every clause the page would ask about, as web/discourse.mjs cuts them."""
    code = f"import {{ clauses }} from '{WEB.as_uri()}/discourse.mjs'; let s=''; for await (const c of process.stdin) s+=c; console.log(JSON.stringify([...new Set(JSON.parse(s).flatMap((t) => clauses(t).map((c) => c.text)))]))"
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(texts), capture_output=True, text=True, check=True).stdout)


def gateway(provider):
    db = sqlite3.connect(f"file:{store.default_db_path()}?mode=ro", uri=True)
    try:
        cfg = iconfig.get_config(db, provider)
        out = Gateway(cfg, key=iconfig.read_key(cfg, provider))
    finally:
        db.close()
    if out.locality()[0] != "loopback":
        raise SystemExit(f"the {provider} model is not on this machine")
    out.provider, out.db_path = provider, None
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True)
    p.add_argument("--split", choices=sorted(PAIRS), default="held")
    p.add_argument("--again", action="store_true", help="keep FILE's sentences and only measure them again")
    args = p.parse_args()
    chat, embed = gateway("chat"), gateway("embed")
    items = json.loads(Path(args.out).read_text())["items"] if args.again else []
    for a, b in [] if args.again else PAIRS[args.split]:
        for kind, says in SAYS.items():
            for way in (0, 1):
                style = "the way a person says it in a chat" if way == 0 else "the way someone explains it calmly, in other words than the obvious ones"
                reply = chat.chat([{"role": "user", "content": f"Write one or two short plain sentences (at most 28 words in all) that say that {says.format(a=a, b=b)}, {style}. "
                                    f"Use the words \"{a}\" and \"{b}\". Only the sentences, no quotes."}], purpose="measure", max_tokens=70, temperature=0.9, timeout=30)
                items.append({"id": f"{a}-{b}-{kind}-{way}", "pair": f"{a} {b}", "a": a, "b": b, "kind": kind, "way": way, "text": " ".join(reply.text.split())})
    took, clauses = [], {}
    for text in clause_texts([i["text"] for i in items] + [QUESTION.format(a=a, b=b) for a, b in PAIRS[args.split]]):
        clauses[text] = {"meaning": meaning.readings(None, None, [text[:meaning.MAX_CHARS]], gateway=embed), "words": meaning.readings(None, None, [text[:meaning.MAX_CHARS]], gateway=NONE)}
    for i in items:
        i["reading"] = meaning.readings(None, None, [i["text"][:meaning.MAX_CHARS]], gateway=embed)
        start = time.monotonic()
        i["relate"] = expression.relate(None, None, i["text"], [w for w in (i["a"], i["b"]) if w in i["text"].lower()], who=i["id"], gateway=chat, asleep=lambda g: False) if i["a"] in i["text"].lower() and i["b"] in i["text"].lower() else {"status": "skipped"}
        took.append(time.monotonic() - start)
    right = sum(i["relate"].get("links", [{}])[0].get("kind") == i["kind"] for i in items)
    Path(args.out).write_text(json.dumps({"split": args.split, "model": chat.cfg.model, "embedding": embed.cfg.model, "relate_median_s": round(sorted(took)[len(took) // 2], 3),
                                          "relate_kind_right": right, "question": QUESTION, "clauses": clauses, "items": items}, ensure_ascii=False, indent=1))
    print(f"{len(items)} texts; relation named as meant {right}; median {sorted(took)[len(took) // 2]:.2f} s")


if __name__ == "__main__":
    main()
