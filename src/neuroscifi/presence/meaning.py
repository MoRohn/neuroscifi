"""What a few clauses of the conversation on the screen are about (docs/presence/SEMANTIC_FORM.md §Meaning), for the
living entity's shape. Each clause gets the twelve relations of expression.AXES, 0..1, and a sketch: a short list of
whole numbers whose angle to another clause's sketch is about the angle between their meanings, by which the page
notices that the subject stays, returns or changes.

Measured by the embedding model on this machine; where there is none, from the meaning of the words (words.py). The
clauses are the page's own: what the person sent and what your Neuro agent answered, both already known to this server.
Nothing is stored, cached or logged, and nothing goes to another machine. No answer, frame or word waits for this."""
from __future__ import annotations

import hashlib
import math
import threading

MAX_TEXTS = 12
MAX_CHARS = 240
DIMS = 48                  # numbers in a sketch of the embedding model (words.py: its own 20)
SCALE = 99

_signs: dict = {}
_reading = threading.BoundedSemaphore(2)     # requests measured at once; another is told "busy" and its page goes by the words


def _sign_rows(dims):
    """DIMS rows of signs, fixed for a length of vector: a random projection that keeps angles."""
    rows = _signs.get(dims)
    if rows is None:
        rows = []
        for k in range(DIMS):
            bits = int.from_bytes(hashlib.shake_128(f"nsf.sketch:{k}".encode()).digest((dims + 7) // 8), "big")
            rows.append([1.0 if bits >> i & 1 else -1.0 for i in range(dims)])
        _signs.clear()
        _signs[dims] = rows
    return rows


def _whole(v):
    top = max((abs(x) for x in v), default=0) or 1.0
    return [round(SCALE * x / top) for x in v]


def sketch_from(vector, anchors) -> list[int]:
    """The sketch of one embedded text: its direction from the relations' common centre, projected."""
    centre = [sum(column) / len(anchors) for column in zip(*anchors)]
    text = [v - c for v, c in zip(vector, centre)]
    return _whole([sum(s * x for s, x in zip(row, text)) for row in _sign_rows(len(text))])


def wrong(texts) -> str | None:
    """What is wrong with a request's clauses, or None."""
    if not isinstance(texts, list) or not 1 <= len(texts) <= MAX_TEXTS:
        return f"texts must be a list of 1 to {MAX_TEXTS} clauses"
    if not all(isinstance(t, str) and t.strip() and len(t) <= MAX_CHARS for t in texts):
        return f"a clause must be 1 to {MAX_CHARS} characters"
    return None


def readings(db, db_path, texts, *, gateway=None, model=True) -> dict:
    """{"status": "ok", "source": "meaning"|"words", "readings": [{"axes", "latent", "sketch"} or None, ...]}, one per
    clause in order; or a status that says why there is none. `model` False: read by words only, no model call."""
    if not _reading.acquire(blocking=False):
        return {"status": "busy"}
    try:
        return _readings(db, db_path, texts, gateway, model)
    finally:
        _reading.release()


def _readings(db, db_path, texts, gateway, model=True) -> dict:
    from . import expression, words
    why, found, anchors = expression.vectors(db, db_path, texts, gateway) if model else \
        ({"status": "unavailable"}, None, None)
    if why is None:
        out = [{**expression.reading_from(v, anchors), "sketch": sketch_from(v, anchors)} for v in found]
        return {"status": "ok", "source": "meaning", "readings": [{k: r[k] for k in ("axes", "latent", "sketch")} for r in out]}
    out = []
    for text in texts:
        read = words.read(text)
        # the relations' numbers count less than the direction: both say what it is about
        out.append(read and {"axes": read["axes"], "latent": read["latent"], "sketch": _whole(_even(words.sums(text)))})
    return {"status": "ok", "source": "words", "readings": out} if any(out) else why


def _even(total):
    """The twelve relations' numbers without their common part, and the eight of the latent, each part of length one."""
    from .words import LATENT
    mean = sum(total[:-LATENT]) / (len(total) - LATENT)
    parts = [x - mean for x in total[:-LATENT]], total[-LATENT:]
    return [x / (math.sqrt(sum(y * y for y in part)) or 1.0) for part in parts for x in part]


__all__ = ["DIMS", "MAX_CHARS", "MAX_TEXTS", "readings", "sketch_from", "wrong"]
