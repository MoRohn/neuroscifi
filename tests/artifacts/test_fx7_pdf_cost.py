"""Lane FX7 (the fourth security review's M1): the PDF cross-reference chain walk costs bounded, linear work.

Every scan of the walk is charged to one budget before it is made (`pdf.walk_limit`: 4 bytes per byte of the file plus
1 MiB, a Python-level step costing `pdf.STEP`), each is bounded where a real file is bounded, one dictionary yields
at most `pdf.MAX_CHAIN_EDGES` chain offsets, more than `pdf.MAX_STARTXREF_SEEN` `startxref` keywords is unreadable,
and the decode's deadline (created before the check) stops it by name. The review's flood files and this lane's own
(tests/artifacts/fx7_floods.py) are bounded by the work counted; the review's loop set (rebuilt here from its
description) still loops, its controls still read, its malformed chains are still refused."""
from __future__ import annotations

import sys
import time
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fx7_floods as F  # noqa: E402

from neuroscifi.artifacts import adapters  # noqa: E402
from neuroscifi.artifacts.adapters import pdf as PDF  # noqa: E402
from neuroscifi.artifacts.safe import Deadline  # noqa: E402
from neuroscifi.artifacts.types import Limits, Refused  # noqa: E402

MIB4 = 4 << 20


def _state(data: bytes, deadline=None):
    spent: list = []
    return PDF.xref_chain_state(data, deadline, spent=spent), spent[0]


# ---- the floods: every one bounded by the work counted -------------------------------------------------------------

# what each flood comes to at 4 MiB (None: the walk ends without finding a loop; the file then goes to the reader)
EXPECTED = {name: PDF.UNREADABLE for name in F.FLOODS}
EXPECTED |= {"long_run_before_trailer": None, "many_starts_long_chain": None}


@pytest.mark.parametrize("name", list(F.FLOODS))
def test_a_flood_costs_work_bounded_by_the_file_size(name):
    data = F.FLOODS[name][0](MIB4)
    start = time.perf_counter()
    state, spent = _state(data)
    seconds = time.perf_counter() - start
    assert state == EXPECTED[name], name
    assert 0 <= spent <= PDF.walk_limit(len(data)), name       # the work counted never passes the budget
    assert seconds < 30, (name, seconds)                         # generous: measured under 0.2 s here


@pytest.mark.parametrize("name", F.REVIEW)
def test_the_reviews_floods_are_refused_by_name_and_quickly(name):
    data = F.FLOODS[name][0](1 << 20)
    start = time.perf_counter()
    if name == "startxref_flood":                                # all text: identified as text, never walked
        assert adapters.decode(data, name="f.pdf").detected.format == "text"
    else:
        with pytest.raises(Refused) as err:
            adapters.decode(data, name="f.pdf")
        assert err.value.rule == "xref_unreadable"
    assert time.perf_counter() - start < 30


def test_the_work_grows_with_the_size_not_faster():
    """The same construction at 1 and 4 MiB: four times the bytes, at most about four times the work."""
    for name in ("many_starts_long_chain", "long_run_before_trailer", "comments", "string_escapes"):
        small = _state(F.FLOODS[name][0](1 << 20))[1]
        large = _state(F.FLOODS[name][0](MIB4))[1]
        assert large <= 4.5 * small, (name, small, large)


def test_a_number_longer_than_any_offset_is_past_the_end_not_a_crash():
    for data in (F.prev_long_number(10000), F.startxref_long_number(10000)):
        assert _state(data)[0] == PDF.UNREADABLE
        with pytest.raises(Refused) as err:
            adapters.decode(data, name="f.pdf")
        assert err.value.rule == "xref_unreadable"


# ---- the bounds, each at its edge ---------------------------------------------------------------------------------

def _sections(k: int, *, edges_in_last: int = 1, ws_before: int = 0) -> bytes:
    """`k` empty sections, each with /Prev to the one before; the last one's trailer names the previous section
    `edges_in_last` times; `ws_before` spaces stand between the offset startxref names and the last section."""
    out = bytearray(b"%PDF-1.4\n")
    heads = []
    for i in range(k):
        if i == k - 1:
            out += b" " * ws_before
        heads.append(len(out))
        prevs = b"" if i == 0 else b"/Prev %d " % heads[i - 1] * (edges_in_last if i == k - 1 else 1)
        out += b"xref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 1 " + prevs + b">>\n"
    named = heads[-1] - ws_before
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % named)


def test_a_dictionary_with_more_chain_keys_than_any_reader_s_trailer_is_unreadable():
    assert PDF.MAX_CHAIN_EDGES == 8
    assert _state(_sections(2, edges_in_last=8))[0] is None
    assert _state(_sections(2, edges_in_last=9))[0] == PDF.UNREADABLE


def test_a_section_starts_within_the_white_space_skip():
    assert _state(_sections(2, ws_before=PDF.SECTION_SKIP))[0] is None
    assert _state(_sections(2, ws_before=PDF.SECTION_SKIP + 1))[0] == PDF.UNREADABLE


def test_an_object_head_has_bounded_digit_runs():
    def stream_at(head: bytes) -> bytes:
        out = b"%PDF-1.5\n"
        at = len(out)
        out += head + b"\n<< /Type /XRef /Size 1 /W [1 1 1] /Length 0 >>\nstream\n\nendstream\nendobj\n"
        return out + b"startxref\n%d\n%%%%EOF\n" % at
    assert _state(stream_at(b"1234567890 65535 obj"))[0] is None
    assert _state(stream_at(b"12345678901 0 obj"))[0] == PDF.UNREADABLE
    assert _state(stream_at(b"1 123456 obj"))[0] == PDF.UNREADABLE


def test_more_startxref_keywords_than_the_bound_is_unreadable():
    honest = _sections(1)
    under = honest + b"% startxref 1\n" * (PDF.MAX_STARTXREF_SEEN - 1)
    over = honest + b"% startxref 1\n" * PDF.MAX_STARTXREF_SEEN
    assert _state(under)[0] is None
    assert _state(over)[0] == PDF.UNREADABLE


def test_the_deadline_stops_the_walk_by_name_per_section():
    ticks = iter(range(10 ** 6))
    data = _sections(200)
    assert _state(data)[0] is None
    # a clock that moves one second per look: the walk stops part way along the chain, by name
    deadline = Deadline(50, clock=lambda: float(next(ticks)))
    assert _state(data, deadline)[0] == PDF.UNREADABLE
    assert next(ticks) < 120                                     # it stopped at the 50th look, not at the end


def test_a_spent_deadline_is_the_named_refusal_in_the_product_and_unguarded():
    data = _sections(3)
    assert _state(data, Deadline(0.0))[0] == PDF.UNREADABLE
    with pytest.raises(Refused) as err:
        adapters.decode(data, name="f.pdf", limits=Limits(max_seconds=0.0))
    assert err.value.rule == "xref_unreadable" and err.value.reason != "timeout"


# ---- the review's loop set (its item 4), rebuilt here: nothing else changes ------------------------------------------

def _body() -> tuple[bytearray, list[int]]:
    content = b"BT /F1 18 Tf 50 700 Td (hello fx7) Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R "
            b">> >> >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    return out, offs


def _table(offs) -> bytes:
    return b"xref\n0 %d\n0000000000 65535 f \n" % (len(offs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)


def _classic(extra=b"", tail=b"startxref\n%d\n%%%%EOF\n", at=None) -> bytes:
    out, offs = _body()
    x = len(out)
    out += _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R " + extra.replace(b"{x}", b"%d" % x) + b">>\n"
    return bytes(out + tail % (x if at is None else at))


def _xstream(out: bytearray, offs, extra=b"", typ=b"/Type /XRef", self_prev=False) -> int:
    x = len(out)
    rows = b"\x00\x00\x00\x00\xff" + b"".join(b"\x01" + v.to_bytes(3, "big") + b"\x00" for v in offs + [x])
    d = zlib.compress(rows)
    prev = b"/Prev %d " % x if self_prev else b""
    out += (b"6 0 obj\n<< %s /Size %d /W [1 3 1] /Root 1 0 R /Filter /FlateDecode /Length %d %s%s>>\nstream\n"
            % (typ, len(offs) + 2, len(d), prev, extra)) + d + b"\nendstream\nendobj\n"
    return x


def _cycle(k: int) -> bytes:
    """k sections, each /Prev to the one before, the first /Prev to the last (placeholders filled afterwards)."""
    out, offs = _body()
    heads = []
    for i in range(k):
        heads.append(len(out))
        prev = b"PPPPPPPPPP" if i == 0 else b"%d" % heads[i - 1]
        out += (_table(offs) if i == 0 else b"xref\n0 1\n0000000000 65535 f \n") + \
            b"trailer\n<< /Size 6 /Root 1 0 R /Prev " + prev + b" >>\nstartxref\n%d\n%%%%EOF\n" % heads[i]
    return bytes(out.replace(b"PPPPPPPPPP", (b"%d" % heads[-1]).rjust(10)))


def _stream_classic_cycle() -> bytes:
    out, offs = _body()
    a = len(out)
    out += _table(offs) + b"trailer\n<< /Size 7 /Root 1 0 R /Prev SSSSSSSSSS >>\n"
    x = _xstream(out, offs, extra=b"/Prev %d " % a)
    out += b"startxref\n%d\n%%%%EOF\n" % x
    return bytes(out.replace(b"SSSSSSSSSS", (b"%d" % x).rjust(10)))


def _hybrid_cycle() -> bytes:
    out, offs = _body()
    x = _xstream(out, offs, extra=b"/Prev AAAAAAAAAA ")
    a = len(out)
    out += _table(offs) + b"trailer\n<< /Size 7 /Root 1 0 R /XRefStm %d >>\nstartxref\n%d\n%%%%EOF\n" % (x, a)
    return bytes(out.replace(b"AAAAAAAAAA", (b"%d" % a).rjust(10)))


def _stream_self(typ=b"/Type /XRef") -> bytes:
    out, offs = _body()
    x = _xstream(out, offs, typ=typ, self_prev=True)
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % x)


def _alias_into_white_space() -> bytes:
    out, offs = _body()
    out += b"\x00\x00"
    x = len(out)
    out += _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (x - 2, x)
    return bytes(out)


def _loop_on_earlier_start() -> bytes:
    out, offs = _body()
    a = len(out)
    out += _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (a, a)
    b = len(out)
    out += _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % b
    return bytes(out)


def _nul_object_head_compact() -> bytes:
    out, offs = _body()
    x = len(out)
    rows = b"\x00\x00\x00\x00\xff" + b"".join(b"\x01" + v.to_bytes(3, "big") + b"\x00" for v in offs + [x])
    d = zlib.compress(rows)
    out += (b"6\x000\x00obj<</Type/XRef/Size 7/W[1 3 1]/Root 1 0 R/Filter/FlateDecode/Length %d/Prev%%z\n%d>>stream\n"
            % (len(d), x)) + d + b"\nendstream\nendobj\n"
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % x)


def _deep_chain(k: int) -> bytes:
    out, offs = _body()
    prev = len(out)
    out += _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R >>\n"
    for _ in range(k):
        s = len(out)
        out += b"xref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 6 /Root 1 0 R /Prev %d >>\n" % prev
        prev = s
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % prev)


def _prev_to_trailer() -> bytes:
    out, offs = _body()
    x = len(out)
    t = _table(offs)
    out += t + b"trailer\n<< /Size 6 /Root 1 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (x + len(t), x)
    return bytes(out)


def _unclosed_trailer() -> bytes:
    out, offs = _body()
    x = len(out)
    return bytes(out + _table(offs) + b"trailer\n<< /Size 6 /Root 1 0 R /Prev 5 \nstartxref\n%d\n%%%%EOF\n" % x)


LOOPS = {
    "self_tabs": _classic(b"/Prev\t\t{x} "),
    "self_plus_zeros": _classic(b"/Prev +00{x} "),
    "two_cycle": _cycle(2),
    "three_cycle": _cycle(3),
    "xrefstm_self": _stream_self(),
    "stream_classic_cycle": _stream_classic_cycle(),
    "hybrid_xrefstm_cycle": _hybrid_cycle(),
    "name_escape_both": _classic(b"/P#72e#76 {x} "),
    "comment_cr": _classic(b"/Prev %c (x\r {x} "),
    "startxref_nul": _classic(b"/Prev {x} ", tail=b"startxref\x00\x00%d\x00%%%%EOF\n"),
    "alias_ws": _alias_into_white_space(),
    "xref_type_escaped": _stream_self(typ=b"/Type/X#52ef"),
    "nested_before_prev": _classic(b"/Info << /Title (a >> b) /K [1 2] >> /Prev {x} "),
    "loop_on_earlier_start": _loop_on_earlier_start(),
    "real_number": _classic(b"/Prev {x}.0 "),
    "cr_only": _classic(b"/Prev {x} ", tail=b"startxref\r%d\r%%%%EOF\r"),
    "prev_indirect": _classic(b"/Prev {x} 0 R "),
    "prev_nested_dict": _classic(b"/Info << /Prev {x} >> "),
    "self_two_eof": _cycle(1),
    "nul_obj_head_compact": _nul_object_head_compact(),
}
CONTROLS = {"ok": _classic(), "lowercase_prev": _classic(b"/prev {x} "), "prev_in_string": _classic(b"/T (/Prev {x}) ")}
MALFORMED = {"prev_past_eof": _classic(b"/Prev 99999999 "), "trailer_unclosed": _unclosed_trailer(),
             "prev_to_trailer": _prev_to_trailer(), "deep_chain_5000": _deep_chain(5000)}


@pytest.mark.parametrize("name", list(LOOPS))
def test_the_reviews_loops_still_loop(name):
    assert _state(LOOPS[name])[0] == PDF.LOOP, name
    with pytest.raises(Refused) as err:
        adapters.decode(LOOPS[name], name="f.pdf")
    assert err.value.rule == "self_reference"


@pytest.mark.parametrize("name", list(CONTROLS))
def test_the_reviews_controls_still_read(name):
    assert _state(CONTROLS[name])[0] is None, name


@pytest.mark.parametrize("name", list(MALFORMED))
def test_the_reviews_malformed_chains_are_still_refused_by_name(name):
    assert _state(MALFORMED[name])[0] == PDF.UNREADABLE, name


def test_qpdf_rewritten_files_still_read_where_qpdf_is_installed(tmp_path):
    """An optional cross-check (qpdf is never a dependency): the control rewritten by qpdf as a linearised file, with
    object streams, as QDF, and with an incremental update kept, still has a chain the walk follows."""
    import shutil
    import subprocess
    qpdf = shutil.which("qpdf")
    if qpdf is None:
        pytest.skip("qpdf is not installed here")
    src = tmp_path / "c.pdf"
    src.write_bytes(CONTROLS["ok"])
    for k, flags in enumerate((["--linearize"], ["--object-streams=generate"], ["--qdf"],
                               ["--linearize", "--object-streams=generate"])):
        dst = tmp_path / f"q{k}.pdf"
        subprocess.run([qpdf, *flags, str(src), str(dst)], capture_output=True, timeout=60)
        data = dst.read_bytes()
        assert _state(data)[0] is None, flags
