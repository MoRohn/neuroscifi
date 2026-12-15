"""The reading from the meaning of single words (presence/words.py) and its data file, words.bin."""
import hashlib
import json
from pathlib import Path
import time
import tomllib
import zlib

import pytest

from neuroscifi.presence import words
from neuroscifi.presence.expression import AXES

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "How are the parts of a bridge connected to each other?"


def apart(a, b):
    return sum((a["axes"][k] - b["axes"][k]) ** 2 for k in AXES) ** 0.5


def test_a_reading_has_the_shape_the_page_accepts():
    r = words.read(QUESTION)
    assert set(r) == {"source", "axes", "latent"} and r["source"] == "words"
    assert list(r["axes"]) == list(AXES) and all(0 <= v <= 1 for v in r["axes"].values())
    assert len(r["latent"]) == 8 and all(-1 <= v <= 1 for v in r["latent"])
    assert all(v == round(v, 3) for v in [*r["axes"].values(), *r["latent"]])
    assert json.loads(json.dumps(r)) == r


def test_the_same_text_reads_the_same_also_from_a_fresh_table():
    first = words.read(QUESTION)
    words._table.cache_clear()
    assert words.read(QUESTION) == first == words.read(QUESTION.upper())


@pytest.mark.parametrize("text", ["", None, "   ", "?!", "12 34", "zzqx", "這是什麼"])
def test_a_text_without_a_known_word_has_no_reading(text):
    assert words.read(text) is None


def test_it_reads_base_forms_and_beginnings():
    index = words._table()[1]
    for word, base in (("volcanoes", "volcano"), ("planning", "plan"), ("refrigerators", "refrigerator"), ("berries", "berry")):
        assert words._row({base: 7}, word) == 7
    assert words._row({"photo": 3}, "photosynthetic") == 3 and words._row({"phot": 3}, "photosynthetic") is None
    assert index["the"] != index["bridge"]


@pytest.mark.parametrize("text, axis", [("How do the seasons repeat in a cycle?", "cycle"), ("What are the steps, in order?", "sequence"),
                                        ("What is the hidden cause underneath?", "depth"), ("A network of links between related parts", "connection")])
def test_a_plain_relation_is_among_the_strongest(text, axis):
    axes = words.read(text)["axes"]
    assert axis in sorted(axes, key=axes.get)[-3:]


def test_other_words_for_one_thing_are_nearer_than_another_thing():
    a, b = words.read("Is the physician at the hospital?"), words.read("Can I see a doctor in the clinic?")
    assert apart(a, b) < apart(a, words.read("Which guitar strings sound best?"))


def test_a_reading_takes_less_than_a_millisecond():
    words.read("warm")
    long, best = " ".join([QUESTION] * 20), 1.0
    for text in (QUESTION, long):
        for _ in range(20):
            t = time.perf_counter()
            words.read(text)
            best = min(best, time.perf_counter() - t)
        assert best < 0.001
        best = 1.0


def test_the_data_file_is_small_says_where_it_comes_from_and_fits_the_axes():
    assert words.DATA.stat().st_size <= 400_000
    header, index, rows = words._table()
    assert header["schema"] == "nsf.presence.words/1" and header["license"] == "Apache-2.0"
    assert "Qwen3-Embedding-0.6B" in header["source"] and "tokenizer" in header["vocabulary"]
    assert header["words"] == len(index) and len(header["scale"]) == len(AXES) + words.LATENT
    assert len(rows) == len(index) * len(header["scale"])
    # the describing sentences it was distilled against: after changing AXES, run scripts/presence/distill_words.py
    assert header["axes"] == hashlib.sha256(json.dumps(AXES).encode()).hexdigest()[:16]


def test_the_wheel_carries_the_data_file():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    assert words.DATA.name in data["neuroscifi.presence"]


@pytest.mark.parametrize("data", [None, b"", b"no header line", b'{"scale": [1]}\n' + b"x", b"[1]\n" + zlib.compress(b"a\n" + bytes(20)),
                                  b'{"scale": [1]}\n' + zlib.compress(b"a b\n" + bytes(20)), b"\xff\xfe\n" + zlib.compress(b"a\n")])
def test_a_missing_or_damaged_file_gives_no_reading_and_is_read_once(tmp_path, monkeypatch, data):
    path = tmp_path / "words.bin"
    if data is not None:
        path.write_bytes(data)
    monkeypatch.setattr(words, "DATA", path)
    words._table.cache_clear()
    try:
        assert words.read("How do rivers reach the sea?") is None and words.read("rivers") is None
        assert words._table.cache_info().misses == 1          # looked at once, not on every request
    finally:
        words._table.cache_clear()
