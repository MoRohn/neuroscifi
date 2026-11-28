"""Lane FX7 (the fourth security review's M1): flood files for the PDF cross-reference chain walk, built here.

Each builder takes a target size in bytes and returns a file of about that size whose bytes make some scan of the
walk long: the review's four (a /Prev flood into a run of digits and into a run of spaces, a `startxref` flood with and
without a binary header line) rebuilt from their description, and this lane's own, written by asking what else the
walk looks at once per section, per key or per byte. None of them is a readable PDF; every one must cost little.
`FLOODS` maps a name to (builder, what it attacks)."""
from __future__ import annotations

HEAD = b"%PDF-1.4\n"
BIN_HEAD = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
EMPTY = b"xref\n0 1\n0000000000 65535 f \n"


def _tail(at: int) -> bytes:
    return b"\nstartxref\n%d\n%%%%EOF\n" % at


def _prev_flood(n: int, fill: bytes) -> bytes:
    """One section first, its trailer naming 4000 /Prev offsets into a run of `fill` that ends in a byte no section
    starts with (the review's b2 and c2 files)."""
    sec_at = len(HEAD)

    def section(prevs: bytes) -> bytes:
        return EMPTY + b"trailer\n<< /Size 1 " + prevs + b">>\n"
    width = len(section(b"".join(b"/Prev %010d " % 0 for _ in range(4000))))
    region = sec_at + width
    sec = section(b"".join(b"/Prev %010d " % (region + k) for k in range(4000)))
    assert len(sec) == width
    return HEAD + sec + fill * max(0, n - width) + b"Z" + _tail(sec_at)


def prev_into_digits(n: int) -> bytes:
    return _prev_flood(n, b"7")


def prev_into_spaces(n: int) -> bytes:
    return _prev_flood(n, b" ")


def startxref_flood(n: int) -> bytes:
    """`startxref 1 ` repeated with no line break after the header line (all on the header's comment line)."""
    unit = b"startxref 1 "
    return b"%PDF-1.4 " + unit * (n // len(unit))


def startxref_flood_binary(n: int) -> bytes:
    """The same behind a binary comment line, so the repeats are not inside a comment."""
    unit = b"startxref 1 "
    return BIN_HEAD + unit * (n // len(unit))


def _one_trailer(body: bytes) -> bytes:
    """A file whose one section's trailer is `body` (which supplies its own `<<`)."""
    at = len(HEAD)
    return HEAD + EMPTY + b"trailer\n" + body + _tail(at)


def nested_dictionaries(n: int) -> bytes:
    """A trailer that opens `<<` without end: one token per two bytes."""
    return _one_trailer(b"<<" * (n // 2))


def nested_closed(n: int) -> bytes:
    """A trailer of nested dictionaries that does close (every pass over a dictionary runs on it)."""
    k = n // 4
    return _one_trailer(b"<<" * k + b">>" * k)


def escaped_names(n: int) -> bytes:
    """A closed trailer full of names written with #xx escapes (every escape is decoded once)."""
    unit = b"/#41#42#43 "
    return _one_trailer(b"<< /Size 1 " + unit * (n // len(unit)) + b">>")


def string_escapes(n: int) -> bytes:
    """A closed trailer holding one literal string of backslash escapes (one step per escape)."""
    return _one_trailer(b"<< /Size 1 /Info (" + b"\\(" * (n // 2) + b") >>")


def string_parentheses(n: int) -> bytes:
    """A literal string of balanced nested parentheses inside a closed trailer."""
    k = n // 2
    return _one_trailer(b"<< /Size 1 /Info " + b"(" * k + b")" * k + b" >>")


def comments(n: int) -> bytes:
    """A closed trailer of one-byte comment lines (one step per line)."""
    return _one_trailer(b"<< /Size 1 " + b"%\n" * (n // 2) + b">>")


def hex_strings(n: int) -> bytes:
    """A closed trailer of short hex strings (each blanked on its own)."""
    return _one_trailer(b"<< /Size 1 /ID [" + b"<a>" * (n // 3) + b"] >>")


def long_run_before_trailer(n: int) -> bytes:
    """64 `xref` keywords, then a long run, then one trailer with no /Prev; 64 `startxref` lines name the 64
    keywords: every start finds its section there and scans the whole run to reach the one trailer."""
    keys = [len(HEAD) + 5 * k for k in range(64)]
    out = bytearray(HEAD + b"xref\n" * 64)
    out += b" " * max(0, n - len(out))
    out += b"trailer\n<< /Size 1 >>\n"
    for k in range(64):
        out += b"startxref\n%d\n%%%%EOF\n" % keys[k]
    return bytes(out)


def many_startxref_lines(n: int) -> bytes:
    """`startxref` on its own line over and over (none in a comment), each naming the header."""
    unit = b"startxref\n9\n"
    return HEAD + unit * (n // len(unit))


def many_starts_long_chain(n: int) -> bytes:
    """A valid chain of 4000 sections, and 64 `startxref` lines naming 64 sections along it (each start walks the
    chain again); padded to size with comment lines."""
    out = bytearray(HEAD)
    pad = max(0, n - 4000 * 70)
    out += (b"%" + b" " * 62 + b"\n") * (pad // 64)
    prev = None
    heads = []
    for _ in range(4000):
        heads.append(len(out))
        out += EMPTY + b"trailer\n<< /Size 1 " + (b"/Prev %d " % prev if prev is not None else b"") + b">>\n"
        prev = heads[-1]
    for k in range(64):
        out += b"startxref\n%d\n%%%%EOF\n" % heads[-1 - k * 60]
    return bytes(out)


def prev_long_number(n: int) -> bytes:
    """A /Prev whose number is n digits long."""
    return _one_trailer(b"<< /Size 1 /Prev " + b"7" * n + b" >>")


def startxref_long_number(n: int) -> bytes:
    """The last `startxref` followed by n digits."""
    return HEAD + EMPTY + b"trailer\n<< /Size 1 >>\nstartxref\n" + b"7" * n + b"\n%%EOF\n"


def object_head_digits(n: int) -> bytes:
    """The section named by `startxref` is an object head whose number is a run of n digits."""
    at = len(HEAD)
    return HEAD + b"1" * n + b" 0 obj\n<< /Type /XRef /Size 1 >>\nstream\n\nendstream\nendobj" + _tail(at)


def spaces_before_section(n: int) -> bytes:
    """`startxref` names the start of a run of n spaces that ends in a real section."""
    at = len(HEAD)
    return HEAD + b" " * n + EMPTY + b"trailer\n<< /Size 1 >>" + _tail(at)


def long_trailer_search(n: int) -> bytes:
    """A section with no `trailer` keyword after it: the search for it runs to the end of the file."""
    at = len(HEAD)
    return HEAD + EMPTY + b"0000000000 65535 f \n" * (n // 20) + _tail(at)


REVIEW = ("prev_into_digits", "prev_into_spaces", "startxref_flood", "startxref_flood_binary")
FLOODS = {
    "prev_into_digits": (prev_into_digits, "review M1: 4000 /Prev into a run of digits"),
    "prev_into_spaces": (prev_into_spaces, "review M1: 4000 /Prev into a run of spaces"),
    "startxref_flood": (startxref_flood, "review M1: 'startxref 1 ' repeated, on the header's comment line"),
    "startxref_flood_binary": (startxref_flood_binary, "review M1: the same behind a binary header line"),
    "nested_dictionaries": (nested_dictionaries, "own: a trailer of '<<' that never closes"),
    "nested_closed": (nested_closed, "own: nested dictionaries that close"),
    "escaped_names": (escaped_names, "own: names with #xx escapes filling a closed trailer"),
    "string_escapes": (string_escapes, "own: a string of backslash escapes in a closed trailer"),
    "string_parentheses": (string_parentheses, "own: a string of nested parentheses in a closed trailer"),
    "comments": (comments, "own: a closed trailer of one-byte comment lines"),
    "hex_strings": (hex_strings, "own: a closed trailer of short hex strings"),
    "long_run_before_trailer": (long_run_before_trailer, "own: 64 starts whose sections share one far trailer"),
    "many_startxref_lines": (many_startxref_lines, "own: 'startxref' on its own line, over and over"),
    "many_starts_long_chain": (many_starts_long_chain, "own: 64 starts along one chain of 4000 sections"),
    "prev_long_number": (prev_long_number, "own: a /Prev number as long as the file"),
    "startxref_long_number": (startxref_long_number, "own: a startxref number as long as the file"),
    "object_head_digits": (object_head_digits, "own: an object head whose number is a long run of digits"),
    "spaces_before_section": (spaces_before_section, "own: a long run of spaces before the section named"),
    "long_trailer_search": (long_trailer_search, "own: a section whose trailer keyword never comes"),
}
