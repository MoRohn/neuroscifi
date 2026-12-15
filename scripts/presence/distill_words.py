"""Distils src/neuroscifi/presence/words.bin (read by presence/words.py) from the local embedding model.

  PYTHONPATH=src .venv/bin/python scripts/presence/distill_words.py --tokenizer MODEL_DIR/vocab.json [--add FILE] [--out FILE]

It asks the embedding endpoint of the individual's own settings (as presence/expression.py does; loopback only) for
about 72,000 short texts, some three minutes on the reference machine, and changes nothing else. The steps:

1. Vocabulary: the words of the present words.bin, the words of --add (plain text, "#" lines skipped), and the
   tokenizer's 16,000 earliest whole words. The order of a tokenizer's entries follows how often they occur, so it is
   also the measure of rarity: no word or frequency list of anybody else is used.
2. Each word is embedded in four short contexts; the common centre of the 8,000 commonest is taken off, the four are
   added, and each word is drawn toward its 60 nearest neighbours, so that two words for one thing read alike.
3. Only what a reading needs is kept: the projections on the twelve AXES (centred, as reading_from centres them) and on
   the eight latent directions, times the rarity log((rank + 30) / 10), a tenth of it for words that only hold a
   sentence together; one signed byte each.

The settings were chosen on eighty development pairs of questions, never on the pairs the result is reported on."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import zlib

import numpy as np

from neuroscifi.inference.gateway import Gateway
from neuroscifi.instance import store
from neuroscifi.presence import words
from neuroscifi.presence.expression import AXES, _sign

CONTEXTS = ("{}", "What about {}?", "the meaning of the word {}", "This is about {}.")
COMMON, WHOLE, UNRANKED = 8000, 16000, 24000
NEAR, PULL, DAMPED, STEPS = 60, 2.0, 0.1, 6          # STEPS: steps of a byte per standard deviation
HOLDING = set("""a an the of to in on at by for from with as is are was were be been being am do does did done can could
will would shall should may might must has have had having what which who whom whose when where why how that this these
those there here it its i me my we us our you your he him his she her they them their and or but if then than so not no
into out up down over under about between during after before some any all more most other such only own same too very
just one get way ways""".split())
SOURCE = ("numbers distilled from Qwen/Qwen3-Embedding-0.6B (revision 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3, "
          "Apache-2.0, Alibaba Cloud): its embeddings of single words, reduced to 20 numbers a word")
VOCABULARY = "whole words of the same model's tokenizer (Apache-2.0) and an everyday list written for this project"


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def vocabulary(tokenizer, extra):
    """[(word, rank, the form the tokenizer prefers)], commonest first."""
    entries = json.loads(Path(tokenizer).read_text())
    seen = {}
    for token, at in sorted(entries.items(), key=lambda kv: kv[1]):
        if re.fullmatch(r"Ġ[A-Za-z][a-z]+", token):
            seen.setdefault(token[1:].lower(), token[1:])
    rank = {w: i for i, w in enumerate(seen) if i < UNRANKED}
    chosen = {*extra, *[w for w, i in rank.items() if i < WHOLE]}
    return [(w, rank.get(w, UNRANKED), seen.get(w, w)) for w in sorted(chosen, key=lambda w: (rank.get(w, UNRANKED), w))]


def drawn_together(v):
    v = unit(v)
    out = v.copy()
    for i in range(0, len(v), 2000):
        like = v[i:i + 2000] @ v.T
        near = np.argpartition(-like, NEAR + 1, axis=1)[:, :NEAR + 1]          # the word itself is among them
        share = np.take_along_axis(like, near, 1)
        out[i:i + 2000] += PULL * (share[:, :, None] * v[near]).sum(1) / share.sum(1)[:, None]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--tokenizer", required=True, help="vocab.json of the embedding model")
    p.add_argument("--add", help="more words, plain text")
    p.add_argument("--db", default=str(store.default_db_path()), help="the individual whose embedding endpoint is used")
    p.add_argument("--out", default=str(words.DATA))
    a = p.parse_args()
    extra = set(words._table()[1]) if words.DATA.exists() else set()
    if a.add:
        extra |= {w for line in Path(a.add).read_text().splitlines() if not line.startswith("#")
                  for w in line.lower().split() if re.fullmatch("[a-z]{2,}", w)}
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    gateway = Gateway.from_db(db, None, provider="embed")
    if gateway.locality()[0] != "loopback":
        raise SystemExit("the embedding model is not on this machine")

    def embed(texts):
        return np.array([v for i in range(0, len(texts), 128)
                         for v in gateway.embed(texts[i:i + 128], purpose="presence_words", timeout=60)], np.float32)

    vocab = vocabulary(a.tokenizer, extra)
    rank = np.array([r for _, r, _ in vocab])
    v = 0
    for context in CONTEXTS:
        e = embed([context.format(form) for _, _, form in vocab])
        v = v + unit(e - e[rank < COMMON].mean(0))
    v = drawn_together(v)
    anchors = embed(list(AXES.values()))
    dims = anchors.shape[1]
    onto = np.vstack([unit(anchors - anchors.mean(0)),
                      np.array([[_sign(k, i) for i in range(dims)] for k in range(words.LATENT)]) / np.sqrt(dims)])
    weight = np.log((rank + 30) / 10) * np.where([w in HOLDING for w, _, _ in vocab], DAMPED, 1.0)
    numbers = weight[:, None] * (v @ onto.T)
    scale = numbers.std(0) / STEPS
    rows = np.clip(np.round(numbers / scale), -127, 127).astype(np.int8)
    header = {"schema": "nsf.presence.words/1", "source": SOURCE, "license": "Apache-2.0", "vocabulary": VOCABULARY,
              "words": len(vocab), "axes": hashlib.sha256(json.dumps(AXES).encode()).hexdigest()[:16],
              "scale": [float(f"{s:.4g}") for s in scale]}
    body = zlib.compress(" ".join(w for w, _, _ in vocab).encode("ascii") + b"\n" + rows.tobytes(), 9)
    data = json.dumps(header).encode("ascii") + b"\n" + body
    Path(a.out).write_bytes(data)
    print(f"{a.out}: {len(vocab)} words, {len(data)} bytes")


if __name__ == "__main__":
    main()
