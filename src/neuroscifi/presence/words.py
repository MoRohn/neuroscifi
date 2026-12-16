"""The reading of a question from the meaning of its words, without a model (docs/presence/MORPHOGENESIS.md §Who
composes): where the embedding model is not there, as on Pocket, words.bin answers in its place.

words.bin holds, for some 18,000 English words, what each adds to the reading of expression.reading_from: twelve
numbers for the AXES and eight for the latent, distilled once from the local embedding model by
scripts/presence/distill_words.py and already weighted by rarity. A text's reading is the sum over its words, put
through the same last step. It knows words, not sentences: order, negation and irony are lost on it.

The file: one line of JSON (what it is, its source and licence, the scale of each number), then zlib: the words in one
line, then one signed byte per word and number. Read once, when first asked; nothing is downloaded or stored."""
from __future__ import annotations

from array import array
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import zlib

DATA = Path(__file__).with_name("words.bin")
LATENT = 8
PREFIX = 5                 # a word it does not know is read as the longest known beginning of at least this length
MAX_TEXT = 600             # as expression.MAX_TEXT
_WORD = re.compile(r"[^\W\d_]+")
_ENDINGS = (("ies", ("y",)), ("es", ("", "e")), ("s", ("",)), ("ing", ("", "e")), ("ed", ("", "e")), ("er", ("", "e")),
            ("est", ("", "e")), ("ly", ("",)))


@lru_cache(maxsize=1)
def _table():
    """(header, {word: its row}, all rows as one array of signed bytes), or None when the file is missing or damaged:
    then there is no reading by words (the page reads the letters), and the file is not looked at again."""
    try:
        head, body = DATA.read_bytes().split(b"\n", 1)
        header = json.loads(head)
        names, rows = zlib.decompress(body).split(b"\n", 1)
        index = {w: i for i, w in enumerate(names.decode("ascii").split(" "))}
        scale = header["scale"]
        if (len(scale) != 12 + LATENT or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in scale)
                or len(rows) != len(index) * len(scale)):
            return None
        return header, index, array("b", rows)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zlib.error):
        return None


def _row(index, word):
    """The row of a word, of its base form, or of its beginning; None when it knows none of them."""
    if word in index:
        return index[word]
    for ending, others in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            base = word[:-len(ending)]
            for other in others:
                if base + other in index:
                    return index[base + other]
            if len(base) > 3 and base[-1] == base[-2] and base[:-1] in index:
                return index[base[:-1]]
    return next((index[word[:n]] for n in range(len(word) - 1, PREFIX - 1, -1) if word[:n] in index), None)


def sums(text) -> list | None:
    """The 20 numbers of a text, summed over its words (12 for the AXES, 8 for the latent), or None when it knows no
    word of it."""
    if (table := _table()) is None:
        return None
    header, index, rows = table
    scale = header["scale"]
    size, total = len(scale), [0] * len(scale)
    for word in _WORD.findall(str(text or "")[:MAX_TEXT].lower()):
        at = _row(index, word)
        if at is not None:
            total = [t + x for t, x in zip(total, rows[at * size:(at + 1) * size])]
    return [t * s for t, s in zip(total, scale)] if any(total) else None


def read(text) -> dict | None:
    """{"source": "words", "axes": {name: 0..1}, "latent": [8 numbers in -1..1]}, or None when it knows no word of it."""
    from .expression import AXES
    if (total := sums(text)) is None:
        return None
    scores, side = total[:-LATENT], total[-LATENT:]
    mean = sum(scores) / len(scores)
    spread = math.sqrt(sum((s - mean) ** 2 for s in scores) / len(scores)) or 1.0
    # the text's own length is not kept: eight random directions of a unit vector have a length of about sqrt(8)
    unit = math.sqrt(LATENT) / (math.sqrt(sum(x * x for x in side)) or 1.0)
    return {"source": "words", "axes": {name: round(1 / (1 + math.exp(-1.6 * (s - mean) / spread)), 3) for name, s in zip(AXES, scores)},
            "latent": [round(math.tanh(0.9 * unit * x), 3) for x in side]}


__all__ = ["DATA", "read", "sums"]
