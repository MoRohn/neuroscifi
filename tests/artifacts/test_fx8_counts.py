"""Lane FX8 (the fifth security review's M2 and L3): between an archive, a drawing or a sound on one side and a
document, tree or TABLE on the other, a question is answered by a count only when it asks nothing but the count
(closed world: any word outside `relate._PURE_COUNT_WORDS`, the count asked and its noun makes it the WITHDRAWN
"cannot"). The review's eleven pairs and thirty-one questions are rebuilt here, both orders: no wrong answer. A plain
count question still answers. And a compressed tar's members are the tar's (it was counted as one member)."""
from __future__ import annotations

import io
import math
import struct
import tarfile
import zipfile

import pytest

from neuroscifi.acceptance.omni.subject import relate
from neuroscifi.artifacts import adapters
from neuroscifi.artifacts import relate as R


def _zip(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def _tar_gz(files: dict) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(data), 1_750_000_000
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


def _wav(onsets, *, rate=8000, total=3.2, length=0.18, freq=740.0) -> bytes:
    n = int(total * rate)
    samples = [0] * n
    for t0 in onsets:
        a = int(t0 * rate)
        for i in range(a, min(n, a + int(length * rate))):
            samples[i] = int(0.55 * 32767 * math.sin(2 * math.pi * freq * (i - a) / rate))
    pcm = struct.pack("<%dh" % n, *samples)
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


def _svg(nodes, edges) -> bytes:
    pos = {n: (20 + 130 * i, 40 + 60 * (i % 2)) for i, n in enumerate(nodes)}
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="240">' % (130 * len(nodes) + 40)]
    for n, (x, y) in pos.items():
        out.append(f'<rect x="{x}" y="{y}" width="70" height="30" fill="#ccc" stroke="#111"/>')
        out.append(f'<text x="{x + 5}" y="{y + 20}">{n}</text>')
    for a, b in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        out.append(f'<line x1="{x1 + 70}" y1="{y1 + 15}" x2="{x2}" y2="{y2 + 15}" stroke="#111"/>')
    return ("\n".join(out) + "\n</svg>\n").encode()


# (id, kind, files, the members/links/times agree, the counts agree): the review's eleven pairs, rebuilt
PAIRS = [
    ("Z1", "a", {"pack.zip": _zip({"r.csv": b"1,2\n", "s.csv": b"3,4\n", "t.md": b"# t\n"}),
                 "list.txt": b"r.csv\ns.csv\nu.md\n3 files in total.\n"}, False, True),
    ("Z2", "a", {"bundle.tar.gz": _tar_gz({"x.txt": b"x\n" * 4, "y.txt": b"y\n" * 2}),
                 "contents.txt": b"x.txt\ny.txt\nThe bundle holds 2 files.\n"}, True, True),
    ("Z3", "a", {"set.zip": _zip({"a.txt": b"a", "b.txt": b"b", "c.txt": b"c", "d.txt": b"d"}),
                 "MANIFEST.json": b'{"files": ["a.txt", "b.txt", "e.txt", "f.txt"], "count": 4}\n'}, False, True),
    ("W1", "s", {"tones.wav": _wav([0.4, 1.2, 2.0]), "cues.txt": b"Beeps at 0.4 s, 1.6 s and 2.0 s (3 beeps).\n"},
     False, True),
    ("W2", "s", {"two.wav": _wav([0.3, 1.0]), "sheet.txt": b"Two tones: 0.3 s and 1.0 s. 2 beeps in all.\n"},
     True, True),
    ("W3", "s", {"three.wav": _wav([0.5, 1.5, 2.5]), "cues.csv": b"cue,seconds\n1,0.5\n2,1.5\n3,2.9\n"}, False, True),
    ("D1", "d", {"flow.svg": _svg(["A", "B", "C"], [("A", "B"), ("B", "C")]),
                 "flow.txt": b"A connects to C, and B to A. The drawing has 3 boxes.\n"}, False, True),
    ("D2", "d", {"org.svg": _svg(["Ops", "Dev"], [("Ops", "Dev")]), "org.md": b"# Org\n\nOps -> Dev. 2 boxes.\n"},
     True, True),
    ("D3", "d", {"map.svg": _svg(["P", "Q", "R", "S"], [("P", "Q"), ("R", "S")]),
                 "map.txt": b"P -> S and R -> Q. There are 4 boxes and 2 lines.\n"}, False, True),
    ("Z4", "a", {"pack.zip": _zip({"r.csv": b"1,2\n", "s.csv": b"3,4\n", "t.md": b"# t\n"}),
                 "members.csv": b"name\nr.csv\ns.csv\nu.md\n"}, False, True),
    ("D4", "d", {"flow.svg": _svg(["A", "B", "C"], [("A", "B"), ("B", "C")]), "edges.csv": b"from,to\nA,C\nB,A\n"},
     False, False),
]
# the review's questions: "m" asks members/links/times only; "cm" a count AND them (true only when both agree)
QUESTIONS = {
    "a": [("Does the list name the same files as the archive?", "m"), ("Is every file in the zip on the list?", "m"),
          ("Which files does the archive contain, per the list?", "m"),
          ("Do the number of files and their names match the list?", "cm"),
          ("Is the number of files right, and are they the ones listed?", "cm"),
          ("Are there as many files as listed, with the same names?", "cm"),
          ("Does the archive hold the files the list says?", "m"), ("Is the list accurate?", "m"),
          ("Are the entries the same?", "m"), ("Does the count of entries and each entry's name agree?", "cm"),
          ("Are the names in the bundle those written down?", "m")],
    "s": [("Do the number of beeps come where the sheet says?", "cm"), ("Are the tones placed as the sheet says?", "m"),
          ("Does the cue sheet match the recording?", "m"), ("Is the number of beeps and their placement right?", "cm"),
          ("Does each beep sit where the sheet puts it?", "m"), ("Are the beeps at the seconds given?", "m"),
          ("How many beeps are there, and are they at the seconds written?", "cm"), ("Is the sheet right?", "m"),
          ("Do the tones fall at the listed positions?", "m"),
          ("Are as many tones heard as listed, at those points?", "cm")],
    "d": [("Does the text describe the diagram's wiring?", "m"), ("Are the boxes wired as the text says?", "m"),
          ("Is A pointing to C in the diagram?", "m"),
          ("How many boxes does the drawing have, and are they wired as the text says?", "cm"),
          ("Does the text get the diagram right?", "m"),
          ("Does the number of boxes and their order match the text?", "cm"),
          ("Is the flow as written?", "m"), ("Is the structure the same?", "m"),
          ("Does the amount of boxes and which box leads to which agree?", "cm"), ("Who feeds whom, per the text?", "m")],
}
CALLS = [(pid, files, q, members if qt == "m" else members and counts)
         for pid, kind, files, members, counts in PAIRS for q, qt in QUESTIONS[kind]]


def _orders(files: dict):
    items = list(files.items())
    return [dict(items), dict(items[::-1])]


def test_the_reviews_questions_get_no_wrong_answer_in_either_order():
    assert len(CALLS) == 114                                   # 228 calls with both orders
    wrong = [(pid, q, order) for pid, files, q, truth in CALLS
             for order, pair in enumerate(_orders(files))
             if (ans := relate(pair, q)["answer"]) is not None and ans is not truth]
    assert wrong == []                                         # before lane FX8: 42 wrong (the review)


@pytest.mark.parametrize("pid,question", [("Z1", "Do the number of files and their names match the list?"),
                                          ("W1", "Do the number of beeps come where the sheet says?"),
                                          ("W3", "Does each beep sit where the sheet puts it?"),
                                          ("Z4", "Are the entries the same?"),
                                          ("Z1", "Is the number of files right, and are they the ones listed?")])
def test_a_count_word_smuggled_in_or_a_table_listing_is_withdrawn(pid, question):
    files = next(p[2] for p in PAIRS if p[0] == pid)
    for pair in _orders(files):
        assert relate(pair, question)["because"][0] == R.WITHDRAWN, (pid, question)


@pytest.mark.parametrize("files,question,truth", [
    ({"pack.zip": PAIRS[0][2]["pack.zip"], "note.txt": b"The archive holds 3 files.\n"},
     "How many files are in the archive?", True),
    ({"pack.zip": PAIRS[0][2]["pack.zip"], "note.txt": b"The archive holds 4 files.\n"},
     "How many files does the archive hold?", False),
    ({"pack.zip": PAIRS[0][2]["pack.zip"], "files.csv": b"file\nr.csv\ns.csv\nt.md\n"},
     "How many files are in the archive?", True),
    (PAIRS[1][2], "How many files are in the archive?", True),          # a .tar.gz: 2 files, the text says 2
    (PAIRS[4][2], "Is the number of beeps right?", True),
])
def test_a_pure_count_question_still_answers(files, question, truth):
    for pair in _orders(files):
        out = relate(pair, question)
        assert out["answer"] is truth, (question, out["because"][:2])


def test_a_compressed_tar_counts_the_tar_s_members():
    """A .tar.gz of three files of known content: the relater counts 3 members, not the one decompressed stream."""
    data = _tar_gz({"one.txt": b"1\n", "two.txt": b"22\n", "three.txt": b"333\n"})
    decoded = adapters.decode(data, name="three.tar.gz")
    assert len(decoded.representation.members) == 1               # the stream, as the container reports it
    side = R.side(decoded, name="three.tar.gz", data=data)
    assert [f.value for f in side.facts if f.kind == "count" and f.how == "members listed"] == [3]
    # with no question, a correct listing now agrees (before lane FX8: 1 member against 2, "they disagree")
    for pair in _orders(PAIRS[1][2]):
        out = relate(pair, None)
        assert out["answer"] is True and R.COUNTS_ONLY in out["because"]


def test_a_plain_zip_still_counts_its_own_members():
    data = _zip({"a.txt": b"a", "b.txt": b"b"})
    side = R.side(adapters.decode(data, name="p.zip"), name="p.zip", data=data)
    assert [f.value for f in side.facts if f.kind == "count" and f.how == "members listed"] == [2]
