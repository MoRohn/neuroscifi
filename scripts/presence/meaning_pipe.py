"""Answers the requests of scripts/ui/semantic_demo.mjs as POST /api/presence/meaning would, one JSON line for each on
standard input: made-up conversations, through the models of the individual's own settings (loopback only, its database
opened read-only for those settings alone; see semantic_fixtures.py)."""
from __future__ import annotations

import json
import sys

from semantic_fixtures import gateway

from neuroscifi.presence import expression, meaning


def main():
    chat, embed = gateway("chat"), gateway("embed")
    for line in sys.stdin:
        body = json.loads(line)
        if "texts" in body:
            wrong = meaning.wrong(body["texts"])
            reply = {"status": "refused", "reason": wrong} if wrong else meaning.readings(None, None, body["texts"], gateway=embed)
        else:
            wrong = expression.wrong_exchange(body["text"], body["ideas"])
            reply = {"status": "refused", "reason": wrong} if wrong else expression.relate(None, None, body["text"], body["ideas"], gateway=chat, asleep=lambda g: False)
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
