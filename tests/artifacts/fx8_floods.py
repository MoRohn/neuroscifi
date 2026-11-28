"""Lane FX8 (the fifth security review's M1): flood files that multiply the PDF chain walk's searches by starts,
leaves and offsets, built here.

The review's shape: hub sections fan out (8 chain keys each) to many offsets inside one leaf's white-space prefix;
the leaf's dictionary search finds nothing until the end of the file; 64 `startxref` lines name the first hub. Each
miss scanned to the end of the file and was charged almost nothing, and every start walked the same leaves again.
The four review shapes are rebuilt from that description; the others are this lane's, each multiplying starts x
leaves x offsets another way. None is a readable PDF. `FLOODS` maps a name to (builder, what it attacks); each
builder takes a target size in bytes."""
from __future__ import annotations

HEAD = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"
EDGES = 8                                    # the walk's MAX_CHAIN_EDGES: a hub uses all of them
_KEY = b"/Prev %010d"
HUB_LEN = len(b"xref\ntrailer<<" + _KEY % 0 * EDGES + b">>\n")


def _hubs(base: int, targets: list[int]) -> bytes:
    """Hub sections from `base`, each naming the next hub and up to 7 targets (the last hub: up to 8)."""
    groups, rest = [], list(targets)
    while rest:
        take = EDGES if len(rest) <= EDGES else EDGES - 1
        groups.append(rest[:take])
        rest = rest[take:]
    out = bytearray()
    for i, group in enumerate(groups):
        edges = ([base + (i + 1) * HUB_LEN] if i + 1 < len(groups) else []) + group
        body = b"xref\ntrailer<<" + b"".join(_KEY % t for t in edges)
        out += body.ljust(HUB_LEN - 3, b" ") + b">>\n"
    return bytes(out)


def _n_hubs(n_targets: int) -> int:
    k, rest = 0, n_targets
    while rest > 0:
        rest -= EDGES if rest <= EDGES else EDGES - 1
        k += 1
    return k


def _startxref_lines(targets: list[int]) -> bytes:
    return b"".join(b"startxref\n%d\n%%%%EOF\n" % t for t in targets)


def _fanout(size: int, leaf: bytes, fill: bytes, n_leaves: int = 256, n_starts: int = 64, gap: int = 1) -> bytes:
    """Hubs fanning out to `n_leaves` offsets (`gap` bytes apart) inside a 256-byte white-space run that ends in
    `leaf`; `n_starts` startxref lines name the first hub; `fill` to the end of the file."""
    base = len(HEAD)
    hubs_len = _n_hubs(n_leaves) * HUB_LEN
    sx_len = len(_startxref_lines([base] * n_starts))
    leaf_at = base + hubs_len + sx_len
    offsets = [leaf_at + (k * gap) % 256 for k in range(n_leaves)]
    body = HEAD + _hubs(base, offsets) + _startxref_lines([base] * n_starts) + b" " * 256 + leaf
    return body + fill * max(0, (size - len(body)) // len(fill))


# ---- the review's four shapes, rebuilt ----------------------------------------------------------------------------

def dict_run_256x64(size: int) -> bytes:
    return _fanout(size, b"xref trailer<<", b"A")


def string_run_256x64(size: int) -> bytes:
    return _fanout(size, b"xref trailer<<(", b"A")


def comment_run_256x64(size: int) -> bytes:
    return _fanout(size, b"xref trailer<<%", b"A")


def dict_run_1x64(size: int) -> bytes:
    return _fanout(size, b"xref trailer<<", b"A", n_leaves=1)


# ---- this lane's own --------------------------------------------------------------------------------------------------

def look_miss_fanout(size: int) -> bytes:
    """3584 leaves (14 blocks of 256 offsets) whose `<<` never comes within the 4096-byte look; 64 starts."""
    base = len(HEAD)
    block = b" " * 256 + b"xref trailer" + b"<A" * 2100
    n = 14 * 256
    sx = _startxref_lines([base] * 64)
    first = base + _n_hubs(n) * HUB_LEN + len(sx)
    offsets = [first + (k // 256) * len(block) + k % 256 for k in range(n)]
    body = HEAD + _hubs(base, offsets) + sx + block * 14
    return body + b"\n" * max(0, size - len(body))


def trailer_miss_fanout(size: int) -> bytes:
    """256 offsets in front of one `xref` keyword whose `trailer` never comes; 64 starts."""
    return _fanout(size, b"xref\n", b"0000000000 65535 f \n")


def object_run_fanout(size: int) -> bytes:
    """256 offsets in front of an object head (the cross-reference stream path) whose dictionary never closes."""
    return _fanout(size, b"1 0 obj<<", b"A")


def escape_run_fanout(size: int) -> bytes:
    """256 offsets in front of a dictionary holding one string of backslash escapes that never closes."""
    return _fanout(size, b"xref trailer<<(", b"\\A")


def nested_open_fanout(size: int) -> bytes:
    """256 offsets in front of a dictionary that opens `<<` without end (one token per two bytes)."""
    return _fanout(size, b"xref trailer", b"<<")


def comment_lines_fanout(size: int) -> bytes:
    """256 offsets in front of a dictionary of one-byte comment lines that never closes (a step per line)."""
    return _fanout(size, b"xref trailer<<", b"%\n")


def startxrefs_into_run(size: int) -> bytes:
    """4096 `startxref` lines (the most the walk examines before it refuses the file), the last 64 each naming its
    own offset in front of one leaf whose dictionary search runs to the end: 64 distinct starts, no hub."""
    line = b"startxref\n%010d\n%%%%EOF\n"                  # fixed width: the offsets are known before writing
    first = len(HEAD) + 4096 * len(line % 0)
    lines = b"".join(line % (first + k * 4) for k in range(4096))
    body = HEAD + lines + b" " * (4 * 4096) + b"xref trailer<<"
    return body + b"A" * max(0, size - len(body))


def _chain(base: int, k: int, prev_of) -> tuple[bytes, list[int]]:
    """`k` fixed-width sections from `base`; section i names prev_of(i, offsets) (None: no key)."""
    unit = len(b"xref\ntrailer<<" + _KEY % 0 + b">>\n")
    offs = [base + i * unit for i in range(k)]
    out = bytearray()
    for i in range(k):
        t = prev_of(i, offs)
        out += b"xref\ntrailer<<" + (_KEY % t if t is not None else b" " * len(_KEY % 0)) + b">>\n"
    return bytes(out), offs


def chain_over_cap_64(size: int) -> bytes:
    """One chain longer than the walk's section bound (4200 sections), 64 starts along it: each start's walk stops
    at the bound and the next one walks the sections left on that path again."""
    base = len(HEAD)
    body, offs = _chain(base, 4200, lambda i, o: o[i + 1] if i + 1 < len(o) else None)
    sx = _startxref_lines([offs[k] for k in range(63, -1, -1)])
    out = HEAD + body + sx
    return out + b"\n" * max(0, size - len(out))


def disjoint_chains_64(size: int) -> bytes:
    """64 starts, each at the head of its own chain (as many sections as the size allows, at most 4096 each):
    nothing is shared, so nothing is saved by remembering; only the budget bounds the work."""
    base = len(HEAD)
    unit = len(b"xref\ntrailer<<" + _KEY % 0 + b">>\n")
    per = max(1, min(4096, (size - base) // (64 * unit) - 1))
    out, heads, at = bytearray(HEAD), [], base
    for _ in range(64):
        body, offs = _chain(at, per, lambda i, o: o[i + 1] if i + 1 < len(o) else None)
        out += body
        heads.append(offs[0])
        at += len(body)
    out += _startxref_lines(heads)
    return bytes(out) + b"\n" * max(0, size - len(out))


def dense_dag_64(size: int) -> bytes:
    """4096 sections, each naming the next 8 (every path through them is a different order), 64 starts at the first."""
    base = len(HEAD)
    n = 4096
    offs = [base + i * HUB_LEN for i in range(n)]
    out = bytearray(HEAD)
    for i in range(n):
        body = b"xref\ntrailer<<" + b"".join(_KEY % offs[j] for j in range(i + 1, min(n, i + 1 + EDGES)))
        out += body.ljust(HUB_LEN - 3, b" ") + b">>\n"
    out += _startxref_lines([base] * 64)
    return bytes(out) + b"\n" * max(0, size - len(out))


def spread_offsets_fanout(size: int) -> bytes:
    """256 leaves 251 bytes apart (each its own white-space run and run of `A`), so no two leaves share an offset or
    a tail; 64 starts. Each miss scans from its own leaf to the end."""
    base = len(HEAD)
    n = 256
    sx = _startxref_lines([base] * 64)
    first = base + _n_hubs(n) * HUB_LEN + len(sx)
    unit = b" " * 237 + b"xref trailer<<"
    offsets = [first + k * len(unit) for k in range(n)]
    body = HEAD + _hubs(base, offsets) + sx + unit * n
    return body + b"A" * max(0, size - len(body))


REVIEW = ("dict_run_256x64", "string_run_256x64", "comment_run_256x64", "dict_run_1x64")
FLOODS = {
    "dict_run_256x64": (dict_run_256x64, "review M1: 256 leaf offsets x 64 starts, a dictionary search that finds "
                                         "nothing to the end"),
    "string_run_256x64": (string_run_256x64, "review M1: the same inside a string"),
    "comment_run_256x64": (comment_run_256x64, "review M1: the same inside a comment with no line end"),
    "dict_run_1x64": (dict_run_1x64, "review M1: one leaf x 64 starts"),
    "look_miss_fanout": (look_miss_fanout, "own: 3584 leaves whose '<<' never comes in the 4096-byte look, 64 starts"),
    "trailer_miss_fanout": (trailer_miss_fanout, "own: 256 offsets x 64 starts, the 'trailer' search finds nothing"),
    "object_run_fanout": (object_run_fanout, "own: 256 offsets x 64 starts, an object head whose dictionary never "
                                             "closes"),
    "escape_run_fanout": (escape_run_fanout, "own: 256 offsets x 64 starts, a string of escapes that never closes"),
    "nested_open_fanout": (nested_open_fanout, "own: 256 offsets x 64 starts, '<<' without end"),
    "comment_lines_fanout": (comment_lines_fanout, "own: 256 offsets x 64 starts, comment lines without end"),
    "startxrefs_into_run": (startxrefs_into_run, "own: 4096 startxref lines, 64 distinct starts into one run"),
    "chain_over_cap_64": (chain_over_cap_64, "own: a chain longer than the section bound, 64 starts along it"),
    "disjoint_chains_64": (disjoint_chains_64, "own: 64 starts, each its own long chain (nothing shared)"),
    "dense_dag_64": (dense_dag_64, "own: 4096 sections each naming the next 8, 64 starts"),
    "spread_offsets_fanout": (spread_offsets_fanout, "own: 256 leaves each with its own run to the end, 64 starts"),
}
