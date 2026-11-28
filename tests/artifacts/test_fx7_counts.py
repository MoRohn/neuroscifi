"""Lane FX7 (the fourth security review's M2; the owner's decision that questions about an archive's members, a
drawing's links or a sound's times get "cannot"): between an archive, a drawing or a sound on one side and a document
or tree on the other, a count decides a QUESTION only when the question asks for a count (or an aggregate); any other
question gets the WITHDRAWN "cannot". A decline rule only. With no question the older count comparison answers as
before, and its answer carries one fixed plain line (`relate.COUNTS_ONLY`) wherever it is shown: the command's text,
its --json, and the made document's "How the sources relate". The review's eleven answered pairs are rebuilt here."""
from __future__ import annotations

import io
import math
import struct
import zipfile

import pytest

from neuroscifi.acceptance.omni.subject import relate
from neuroscifi.artifacts import produce as PR
from neuroscifi.artifacts import relate as R
from neuroscifi.artifacts import relate_cli
from neuroscifi.artifacts import store as A
from neuroscifi.instance import store

T0 = 1_800_000_000.0


def _zip(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def _wav(onsets, *, rate=16000, total=3.2, length=0.2, freq=660.0) -> bytes:
    n = int(total * rate)
    samples = [0] * n
    for t0 in onsets:
        a, e = int(t0 * rate), int((t0 + length) * rate)
        for i in range(a, e):
            samples[i] = int(0.6 * 32767 * math.sin(2 * math.pi * freq * (i - a) / rate))
    pcm = struct.pack("<%dh" % n, *samples)
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


def _svg(nodes, edges) -> bytes:
    pos = {n: (40 + 150 * i, 60 + 40 * (i % 2)) for i, n in enumerate(nodes)}
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="200">' % (150 * len(nodes) + 40)]
    for n, (x, y) in pos.items():
        out.append(f'<rect x="{x}" y="{y}" width="90" height="30" fill="#eee" stroke="#222"/>')
        out.append(f'<text x="{x + 8}" y="{y + 20}">{n}</text>')
    for a, b in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        out.append(f'<line x1="{x1 + 90}" y1="{y1 + 15}" x2="{x2}" y2="{y2 + 15}" stroke="#222"/>')
    return ("\n".join(out) + "</svg>").encode()


ZIP = _zip({"a.txt": b"alpha\n" * 9, "b.txt": b"beta\n" * 4})
LIST = b"a.txt\nc.txt\nThe archive holds 2 files.\n"                  # a wrong member, the right count
BEEPS = _wav([0.5, 1.4, 2.3])
CHART = _svg(["Ops", "Sales", "Legal"], [("Ops", "Sales"), ("Sales", "Legal")])
SHAPES = b"Ops -> Legal. The diagram has 8 shapes.\n"                  # 3 boxes, 3 labels, 2 lines: 8; a wrong link

# (name, files, question, truth): the review's eleven pairs an older count answered (its item 1 and item 1b), rebuilt;
# with this construction ten of them are answered before lane FX7 (y8 is not)
QUESTIONED = [
    ("y1", {"p.zip": ZIP, "l.txt": LIST}, "Are the files in the archive the ones the list names?", False),
    ("y2", {"p.zip": ZIP, "l.txt": LIST}, "Does the list give the archive's members?", False),
    ("y3", {"p.zip": ZIP, "l.txt": LIST}, "Is the list of members right?", False),
    ("y5", {"p.zip": ZIP, "l.txt": LIST}, "Does the inventory list the zip's entries correctly?", False),
    ("y6", {"b.wav": BEEPS, "c.txt": b"3 beeps: 0.5 s, 1.9 s, 2.3 s.\n"}, "Are the beeps where the sheet says?", False),
    ("y7", {"b.wav": BEEPS, "c.txt": b"There are 3 tones, at 0.5, 1.9 and 2.3 seconds.\n"},
     "Does the sheet place the tones correctly?", False),
    ("y8", {"o.svg": CHART, "o.txt": SHAPES}, "Does the text describe the diagram's arrangement?", False),
    ("l11", {"o.svg": CHART, "o.txt": b"The diagram has 4 shapes and 3 lines: Ops -> Legal, Sales -> Board.\n"},
     "Is the text right about the diagram?", False),
]
QUESTION_LESS = [("y4", {"p.zip": ZIP, "l.txt": LIST}), ("y9", {"o.svg": CHART, "o.txt": SHAPES})]
COUNT_ASKED = [
    ("m13", {"p.zip": ZIP, "note.txt": b"The archive holds 5 files.\n"},
     "How many files does the archive hold, as the note says?", False),
    ("own", {"p.zip": ZIP, "note.txt": b"The archive holds 2 files.\n"}, "How many files are in the archive?", True),
]


def _orders(files: dict):
    items = list(files.items())
    return [dict(items), dict(items[::-1])]


@pytest.mark.parametrize("name,files,question,truth", QUESTIONED, ids=[p[0] for p in QUESTIONED])
def test_a_question_that_does_not_ask_a_count_is_withdrawn_in_both_orders(name, files, question, truth):
    for pair in _orders(files):
        out = relate(pair, question)
        assert out["answer"] is None, name
        if name != "y8":                    # rebuilt here, y8 was "cannot" before too (another reason); the rest
            assert out["because"][0] == R.WITHDRAWN, name     # were answered by a count before lane FX7


@pytest.mark.parametrize("name,files", QUESTION_LESS, ids=[p[0] for p in QUESTION_LESS])
def test_with_no_question_the_older_count_answers_as_before_and_says_only_counts_were_compared(name, files):
    for pair in _orders(files):
        out = relate(pair, None)
        assert out["answer"] is True, name                     # as before the wave: the counts agree
        assert R.COUNTS_ONLY in out["because"] and R.NOT_RECORDED in out["because"]


@pytest.mark.parametrize("name,files,question,truth", COUNT_ASKED, ids=[p[0] for p in COUNT_ASKED])
def test_a_how_many_question_still_answers(name, files, question, truth):
    for pair in _orders(files):
        out = relate(pair, question)
        assert out["answer"] is truth, name
        assert R.COUNTS_ONLY not in out["because"]


def test_other_kind_pairs_are_untouched():
    # a table against a document: a question that asks no count is answered as before, with no counts-only line
    table = {"costs.csv": b"Item,Cost (EUR)\nRope,95\nPegs,25\n", "memo.txt": b"The total cost was 120 EUR.\n"}
    out = relate(table, "Is the total cost in the memo the total of the costs in the table?")
    assert out["answer"] is True and R.COUNTS_ONLY not in out["because"]


def test_the_line_is_shown_in_the_command_its_json_and_the_made_document(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    a = A.add(db, ZIP, name="p.zip", now=T0).id
    b = A.add(db, LIST, name="l.txt", now=T0).id
    out = relate_cli.relate(db, a, b, now=T0)
    assert out["answer"] is True
    assert R.COUNTS_ONLY in relate_cli.plain(out)                              # the command's text
    assert R.COUNTS_ONLY in out["relation"]["notes"] and R.COUNTS_ONLY in out["because"]     # its --json
    assert not [x for x in out["links"] if x["relation"] in relate_cli.VERDICTS]
    made = PR.produce(db, "a document of these files", [a, b], form="document", now=T0 + 5)
    assert made.status == "made"
    blocks = made.spec.data["blocks"]
    start = next(i for i, x in enumerate(blocks) if x["kind"] == "heading" and x["text"] == "How the sources relate")
    assert any(x["kind"] == "note" and x["text"] == R.COUNTS_ONLY for x in blocks[start:])
    assert R.COUNTS_ONLY in A.read_bytes(db, made.artifact).decode()
    db.close()
