"""Lane FX8 (the fifth security review's M1 and L2): the PDF chain walk's searches are charged the window they were
allowed to scan, found or not; the walk's state is shared by every `startxref` start, so the work does not multiply by
the number of starts; and `header_facts`' page-count search is one linear pass that finds what the two lazy searches
before it found.

Every flood (tests/artifacts/fx8_floods.py: the review's four shapes rebuilt, and this lane's own) is checked on BOTH
the work counted (the budget consumed never passes `pdf.walk_limit`) and the wall time (the review: lane FX7's tests
checked the work counted only, and a search that finds nothing was not counted)."""
from __future__ import annotations

import random
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fx7_floods  # noqa: E402
import fx8_floods as F  # noqa: E402

from neuroscifi.artifacts import adapters  # noqa: E402
from neuroscifi.artifacts.adapters import pdf as PDF  # noqa: E402
from neuroscifi.artifacts.types import Refused  # noqa: E402

MIB4 = 4 << 20
WALL = 5.0          # seconds at 4 MiB, generous for a loaded machine: measured under 0.1 s here; before lane FX8 the
#                     review's shapes ran to the 20 s deadline at 4 MiB


def _state(data: bytes):
    spent: list = []
    start = time.perf_counter()
    state = PDF.xref_chain_state(data, spent=spent)
    return state, spent[0], time.perf_counter() - start


# what each flood comes to at 4 MiB (None: the walk from the reader's start ends; the file goes to the reader)
EXPECTED = {name: PDF.UNREADABLE for name in F.FLOODS} | {"disjoint_chains_64": None, "dense_dag_64": None}


@pytest.mark.parametrize("name", list(F.FLOODS))
def test_a_flood_is_bounded_by_the_work_counted_and_by_the_clock(name):
    data = F.FLOODS[name][0](MIB4)
    state, spent, seconds = _state(data)
    assert state == EXPECTED[name], name
    assert 0 <= spent <= PDF.walk_limit(len(data)), name
    assert seconds < WALL, (name, seconds)


@pytest.mark.parametrize("name", list(fx7_floods.FLOODS))
def test_lane_fx7_s_floods_are_bounded_by_the_clock_too(name):
    data = fx7_floods.FLOODS[name][0](MIB4)
    _, spent, seconds = _state(data)
    assert spent <= PDF.walk_limit(len(data)) and seconds < WALL, (name, seconds)


@pytest.mark.parametrize("name", F.REVIEW)
def test_the_reviews_shapes_are_refused_by_name_through_the_product_quickly(name):
    data = F.FLOODS[name][0](1 << 20)
    start = time.perf_counter()
    with pytest.raises(Refused) as err:
        adapters.decode(data, name="f.pdf")
    assert err.value.rule == "xref_unreadable"
    assert time.perf_counter() - start < WALL                    # before lane FX8: 26.7 s (the review, 1 MiB)


def test_a_search_that_finds_nothing_is_charged_the_window_it_scanned():
    """One start, one dictionary that never closes: the miss alone costs about the bytes after the dictionary."""
    tail = 1 << 20
    line = b"startxref\n%010d\n%%%%EOF\n"                       # before the section: no token after the run
    data = F.HEAD + line % (len(F.HEAD) + len(line % 0)) + b"xref trailer<<" + b"A" * tail
    state, spent, _ = _state(data)
    assert state == PDF.UNREADABLE
    assert spent >= tail                                         # before lane FX8: a few hundred bytes


def test_the_work_does_not_multiply_by_the_number_of_starts():
    one = F._fanout(MIB4, b"xref trailer<<", b"A", n_leaves=1, n_starts=1)
    many = F._fanout(MIB4, b"xref trailer<<", b"A", n_leaves=1, n_starts=64)
    _, spent_one, _ = _state(one)
    _, spent_many, _ = _state(many)
    assert spent_many <= spent_one * 1.01                       # the leaf is scanned once, not 64 times
    long_chain = fx7_floods.many_starts_long_chain(1 << 20)     # 64 starts along one chain of 4000 sections
    assert _state(long_chain)[1] < 4 * 4000 * 4 * PDF.STEP      # one walk of the chain, not 64


# ---- loop detection is exactly as it was: the review's 18 loops (rebuilt), its controls, its malformed files ------

def _base() -> tuple[bytearray, int]:
    """A small readable PDF (catalog, pages, page, content, font) and the offset of its cross-reference section."""
    stream = b"BT /F1 12 Tf 20 100 Td (Loop check) Tj ET"
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    at = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<</Size 6/Root 1 0 R>>\n"
    return out, at


def _update(keys: bytes) -> bytes:
    """The base file plus one update section whose trailer holds `keys` ({SELF}: the update's own offset)."""
    out, _ = _base()
    at = len(out)
    out += b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R" + keys.replace(b"{SELF}", b"%d" % at) + b">>\n"
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % at)


_XSTREAM = b"7 0 obj\n<<%s/Size 8/W[1 4 2]/Index[7 1]/Prev %010d/Length 7>>stream\n" \
           b"\x01\x00\x00\x00\x00\x00\x00\nendstream\nendobj\n"


def _two_cycle() -> bytes:
    out, _ = _base()
    tmpl = b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %010d>>\n"
    b_at = len(out)
    c_at = b_at + len(tmpl % 0)
    out += tmpl % c_at + tmpl % b_at
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % b_at)


def _alias_into_white_space() -> bytes:
    out, _ = _base()
    out += b"     "
    at = len(out)
    out += b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %d>>\n" % (at - 5)
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % at)


def _earlier_start(section) -> bytes:
    """A loop reachable only from an earlier `startxref`; the last one names the base section (which reads)."""
    out, base_at = _base()
    at = section(out)
    out += b"startxref\n%d\n%%%%EOF\n" % at
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % base_at)


def _self_update(out: bytearray) -> int:
    at = len(out)
    out += b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %d>>\n" % at
    return at


def _xstream_self(typ: bytes) -> bytes:
    out, _ = _base()
    at = len(out)
    out += _XSTREAM % (typ, at)
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % at)


def _hybrid_cycle() -> bytes:
    out, _ = _base()
    classic = len(out)
    tmpl = b"xref\n0 0\ntrailer\n<</Size 8/Root 1 0 R/XRefStm %010d>>\n"
    out += tmpl % (classic + len(tmpl % 0))
    out += _XSTREAM % (b"/Type/XRef", classic)
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % classic)


def _long_cycle(k: int = 300) -> bytes:
    out, _ = _base()
    tmpl = b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %010d>>\n"
    first, width = len(out), len(tmpl % 0)
    for i in range(k):
        out += tmpl % (first + (i + 1) * width if i < k - 1 else first)
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % first)


def _cr_only() -> bytes:
    out, _ = _base()
    out = bytearray(out.replace(b"\n", b"\r"))
    at = len(out)
    out += b"xref\r0 0\rtrailer\r<</Size 6/Root 1 0 R/Prev %d>>\r" % at
    return bytes(out + b"startxref\r%d\r%%%%EOF\r" % at)


LOOPS = {
    "self": _update(b"/Prev {SELF}"),
    "leading_zeros": _update(b"/Prev 0000000{SELF}"),
    "plus_sign": _update(b"/Prev +{SELF}"),
    "comment_between": _update(b"/Prev %note\r\n{SELF}"),
    "escaped_name": _update(b"/P#72#65v {SELF}"),
    "tab_ff_nul": _update(b"/Prev\t\x0c\x00{SELF}"),
    "nested_dictionary": _update(b"/Info<</Prev {SELF}>>"),
    "xrefstm_self": _update(b"/XRefStm {SELF}"),
    "eight_keys": _update(b"/Prev 1/Prev 2/Prev 3/Prev 4/Prev 5/Prev 6/Prev 7/Prev {SELF}"),
    "forty_zeros": _update(b"/Prev " + b"0" * 40 + b"{SELF}"),
    "two_cycle": _two_cycle(),
    "alias_into_white_space": _alias_into_white_space(),
    "earlier_start": _earlier_start(_self_update),
    "xref_stream_self": _xstream_self(b"/Type/XRef"),
    "hybrid_cycle": _hybrid_cycle(),
    "long_cycle_300": _long_cycle(),
    "cr_only": _cr_only(),
    "xref_type_escaped": _xstream_self(b"/Type/X#52ef"),
}
CONTROLS = {"plain": (lambda o: bytes(o[0] + b"startxref\n%d\n%%%%EOF\n" % o[1]))(_base()),
            "update": None, "prev_in_string": _update(b"/Title(/Prev {SELF})"),
            "lowercase_prev": _update(b"/prev {SELF}")}


def _control_update() -> bytes:
    out, at = _base()
    upd = len(out)
    out += b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %d>>\n" % at
    return bytes(out + b"startxref\n%d\n%%%%EOF\n" % upd)


CONTROLS["update"] = _control_update()
MALFORMED = {"nine_keys": _update(b"/Prev 1/Prev 2/Prev 3/Prev 4/Prev 5/Prev 6/Prev 7/Prev 8/Prev {SELF}"),
             "prev_25_digits": _update(b"/Prev " + b"9" * 25)}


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
def test_the_reviews_malformed_files_are_still_refused(name):
    assert _state(MALFORMED[name])[0] == PDF.UNREADABLE, name


def test_a_loop_only_from_an_earlier_start_behind_a_cap_is_not_followed():
    """The review's L1, recorded as it is: a loop reachable only from an earlier, unused `startxref` through a
    section a cap stops reading (behind 300 white-space bytes; a trailer with 9 chain keys) is not followed: the
    reader starts at the last `startxref` and never reaches it; such a file is read, not refused."""
    def behind_300(out):
        at = len(out)
        out += b" " * 300 + b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev %d>>\n" % at
        return at

    def nine(out):
        at = len(out)
        out += b"xref\n0 0\ntrailer\n<</Size 6/Root 1 0 R/Prev 1/Prev 2/Prev 3/Prev 4/Prev 5/Prev 6/Prev 7/Prev 8" \
               b"/Prev %d>>\n" % at
        return at
    for section in (behind_300, nine):
        assert _state(_earlier_start(section))[0] is None


# ---- the shared state: what an earlier start still finds --------------------------------------------------------

def _chain(k: int, tail_to: int | None = None) -> tuple[bytes, list[int]]:
    """A chain of `k` sections, section i naming section i+1; the last names section `tail_to` (a loop) or none."""
    out = bytearray(b"%PDF-1.4\n")
    tmpl = b"xref\n0 0\ntrailer\n<</Size 1/Prev %010d>>\n"
    width, first = len(tmpl % 0), len(out)
    offs = [first + i * width for i in range(k)]
    for i in range(k):
        nxt = offs[i + 1] if i + 1 < k else (offs[tail_to] if tail_to is not None else None)
        out += tmpl % nxt if nxt is not None else b"xref\n0 0\ntrailer\n<</Size 1>>".ljust(width - 1) + b"\n"
    return bytes(out), offs


def test_a_loop_behind_sections_a_later_start_walked_is_still_found():
    """The last start reads a chain to its end; an earlier start reaches a section of it and also a loop: done
    sections are skipped, the loop is still a loop."""
    body, offs = _chain(50)
    out = bytearray(body)
    at = len(out)
    out += b"xref\n0 0\ntrailer\n<</Size 1/Prev %d/Prev %d>>\n" % (offs[10], at)
    data = bytes(out + b"startxref\n%d\n%%%%EOF\nstartxref\n%d\n%%%%EOF\n" % (at, offs[0]))
    assert _state(data)[0] == PDF.LOOP


def test_sections_left_on_a_stopped_walk_s_path_are_walked_again_from_an_earlier_start():
    """The last start's walk stops at MAX_XREF_SECTIONS on a chain of 5000 (unreadable); an earlier start nearer the
    tail reaches a loop there. Were the stopped walk's sections kept as done, the loop would be missed; were they
    kept as on the path, a chain with no loop would be called one."""
    looped, offs = _chain(5000, tail_to=4990)
    plain, offs2 = _chain(5000)
    for body, o, expect in ((looped, offs, PDF.LOOP), (plain, offs2, PDF.UNREADABLE)):
        data = body + b"startxref\n%d\n%%%%EOF\nstartxref\n%d\n%%%%EOF\n" % (o[4500], o[0])
        data += b"\n" * MIB4                                     # a budget that pays for both walks
        assert _state(data)[0] == expect


# ---- header_facts: the page count, one linear pass -----------------------------------------------------------------

# the two searches header_facts made before lane FX8, kept here as the reference the new pass must equal
OLD_PAGES = re.compile(rb"/Type\s*/Pages\b(?:(?!endobj).){0,2048}?/Count\s+(\d{1,9})", re.S)
OLD_PAGES_REV = re.compile(rb"/Count\s+(\d{1,9})(?:(?!endobj|obj).){0,2048}?/Type\s*/Pages\b", re.S)
PIECES = [b"/Type/Pages", b"/Type /Pages", b"/Type\n/Pages", b"/Type/PagesX", b"/Type/Pages_", b"/Count 3",
          b"/Count  12", b"/Count\n7", b"/Count 1234567890123", b"/Count x", b"/Count", b"endobj", b"obj", b"end",
          b"ob", b"j", b" ", b"\r\n", b"\x0b", b"5", b"/Type", b"/Pages", b"/Kids[1 0 R]", b"x" * 300, b"y" * 1500,
          b"z" * 2040, b"w" * 2048]


def _old_counts(data: bytes) -> list[int]:
    return [int(x) for x in OLD_PAGES.findall(data)] + [int(x) for x in OLD_PAGES_REV.findall(data)]


def test_the_page_count_pass_finds_what_the_two_searches_found():
    rng = random.Random(81)
    for _ in range(20000):
        data = b"".join(rng.choice(PIECES) for _ in range(rng.randint(0, 30)))
        assert PDF._page_counts(data) == _old_counts(data), data[:200]


@pytest.mark.parametrize("gap", [0, 1, 2047, 2048, 2049])
def test_the_page_count_gap_bound_at_its_edge(gap):
    forward = b"/Type/Pages" + b" " * gap + b"/Count 4"
    backward = b"/Count 4" + b" " * gap + b"/Type/Pages"
    for data in (forward, backward):
        assert PDF._page_counts(data) == _old_counts(data)
        assert (PDF._page_counts(data) == [4]) == (gap <= PDF.PAGES_GAP)


def test_the_page_count_of_ordinary_objects():
    data = b"%PDF-1.4\n2 0 obj\n<</Type /Pages /Kids [3 0 R 4 0 R] /Count 2>>\nendobj\n" \
           b"9 0 obj\n<</Count 5 /Type/Pages>>\nendobj\n1 0 obj<</Type/Pages>>endobj 2 0 obj<</Count 9>>endobj\n"
    assert PDF.header_facts(data)["pages"] == 5
    assert PDF._page_counts(data) == _old_counts(data) == [2, 5]


@pytest.mark.parametrize("unit", [b"/Type/Pages ", b"/Type/Pages /Count 1 endobj ", b"/Count 1 obj /Type/Pages ",
                                  b"/Type/Pages " + b" " * 2040 + b"/Count 7 "])
def test_a_page_count_flood_is_linear(unit):
    data = b"%PDF-1.7\n" + unit * ((8 << 20) // len(unit))
    start = time.perf_counter()
    PDF.header_facts(data)
    assert time.perf_counter() - start < WALL                    # before lane FX8: 20.5 s at 8 MiB (the review)
