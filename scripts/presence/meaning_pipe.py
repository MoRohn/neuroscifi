"""Answers the requests of scripts/ui/semantic_demo.mjs as POST /api/presence/meaning would, one JSON line for each on
standard input (and for expressive_capture.py): made-up conversations, through the models of the individual's own settings (loopback only, its database
opened read-only for those settings alone; see semantic_fixtures.py)."""
from __future__ import annotations

import json
import sys
import time

from semantic_fixtures import gateway

from neuroscifi.presence import drawing, expression, meaning


def composed(text, chat, embed):
    """expression.propose for a question that is no task: the same reading, offer, prompt, grammar and parse."""
    from neuroscifi.presence import expression as x
    why, found, anchors = x.vectors(None, None, [text], embed)
    reading = {"source": "meaning", **x.reading_from(found[0], anchors)} if why is None else None
    x._cache.clear()
    x._cache[("reading", "t", x._digest(text))] = {"status": "ok", "reading": reading}
    made = x._compose(None, None, "t", "found", text, chat, lambda g: False, time.monotonic() + x.DEADLINE)
    return {"reading": {"status": "ok", "reading": reading}, "expression": made}


def answer(body, n, chat, embed):
    if "question" in body:       # the older composition of the whole body, as for a task with these words
        reply = composed(body["question"], chat, embed)
    elif "texts" in body:
        wrong = meaning.wrong(body["texts"])
        reply = {"status": "refused", "reason": wrong} if wrong else meaning.readings(None, None, body["texts"], gateway=embed)
    elif "idea" in body:
        wrong = drawing.wrong(body["text"], body["idea"])
        reply = {"status": "refused", "reason": wrong} if wrong else drawing.draw(None, None, body["text"], body["idea"], who=str(n), gateway=chat, asleep=lambda g: False)
    else:
        wrong = expression.wrong_exchange(body["text"], body["ideas"])
        reply = {"status": "refused", "reason": wrong} if wrong else expression.relate(None, None, body["text"], body["ideas"], who=str(n), gateway=chat, asleep=lambda g: False)
    return reply


def main():
    chat, embed = gateway("chat"), gateway("embed")
    for n, line in enumerate(sys.stdin):
        print(json.dumps(answer(json.loads(line), n, chat, embed)), flush=True)


if __name__ == "__main__":
    main()
