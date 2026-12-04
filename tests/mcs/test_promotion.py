"""promotion.verify, the checks of a look ledger before `nsf mcs promote` (ARCHITECTURE 12.4, 16). Every ledger here is
written into pytest's tmp_path by the look tool's own writer (seal._append, seal.line_digest, seal.abandon_look); the
pinned files are those of a copy of the package in tmp_path, so the checks run on files no other lane edits.

The differential compares promotion's reader with the look tool's (seal.read_ledger): a ledger the tool refuses and
promotion reads is a failure of promotion; promotion may refuse more (an altered line, a line not in the tool's exact
form, lines in an order the tools cannot write)."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import py_compile
import random
import shutil
import subprocess
import sys
import types

import pytest

from neuroscifi.acceptance.mcs import pinned, seal
from neuroscifi.mcs import promotion

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acceptance"))
import test_mcs_final as look_tool  # noqa: E402  the look tool's own temporary repository, remote, beacon and harness
from test_mcs_final import forget_kept_draws, kept_draws, small  # noqa: E402,F401  its autouse fixtures

AT = "2026-12-01T00:00:00Z"
# The record of the rehearsal that every open line carries (seal.rehearsal_record's keys)
REHEARSAL = {"digest": "1" * 64, "output_sha256": "2" * 64, "verdict": "supported", "product_files": {},
             "runtime": {"numpy": "2.0", "platform": "linux", "python": "3.12"}, "set_digest": "3" * 64,
             "arm_digests": {}, "voids": []}
# A repaired second look's `repair` on its open line (final.admit, Correction 42): the replay's result digest nested
REPAIR = {"paths": ["src/neuroscifi/acceptance/mcs/stats.py"], "diff_sha256": "4" * 64, "review_sha256": "5" * 64,
          "replay": "6" * 64}
DAMAGE = ("damaged", "interrupted", "altered")
# The commit line of a report made in a clone whose committed ledger is the one read (seal.report_lines, as
# test_a_report_made_on_a_ledger_that_was_not_committed_is_refused makes it in a real repository)
COMMIT = "c" * 40


def entry(**fields):
    """A ledger line as the tools build one: its fields and the digest seal computes."""
    return {**fields, "digest": seal.line_digest(fields)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pins_of(package, rels):
    return {rel: sha(Path(package) / rel[len(promotion.PREFIX):]) for rel in sorted(rels)}


@pytest.fixture(scope="session")
def pkg(tmp_path_factory):
    """A copy of the installed package (without the measurement package and bytecode caches)."""
    dest = tmp_path_factory.mktemp("installed") / "neuroscifi"
    shutil.copytree(promotion.PACKAGE, dest, ignore=shutil.ignore_patterns("__pycache__", "acceptance", "artifacts"))
    return dest


@pytest.fixture(scope="session")
def pins(pkg):
    need = promotion.required(pkg)
    assert need and "src/neuroscifi/mcs/session.py" in need and "src/neuroscifi/mcs/plasticity.py" in need
    return pins_of(pkg, need)


@pytest.fixture
def own_pkg(tmp_path):
    dest = tmp_path / "own" / "neuroscifi"
    shutil.copytree(promotion.PACKAGE, dest, ignore=shutil.ignore_patterns("__pycache__", "acceptance", "artifacts"))
    return dest


def look_lines(name, *, mechanism="M1", verdict="supported", mode="propose", files=None, replicates=None,
               set_event="valid"):
    """The open, complete, set (valid or void) and result lines of one look, as seal and final write them."""
    o = entry(event="open", look=name, mechanism=mechanism, freeze_commit="a" * 40, round=1, at=AT, note="a look",
              rehearsal=REHEARSAL)
    c = entry(event="complete", look=name, opens=o["digest"], round=1, randomness="b" * 64, at=AT)
    if set_event == "valid":
        s = entry(event="valid", look=name, opens=o["digest"], controls={}, set_digest="c" * 64, at=AT)
    else:
        s = entry(event="void", look=name, opens=o["digest"], failed=["V1"], controls={}, at=AT)
    r = entry(event="result", look=name, opens=o["digest"], mechanism=mechanism, mode=mode, verdict=verdict,
              decided_by=[], conditions={}, n={"B-mixed": 10}, alpha=0.01,
              pins={"product_sha256": files or {}, "rule_sha256": "d" * 64},
              **({"replicates": replicates} if replicates is not None else {}), output_sha256="e" * 64, at=AT)
    return o, c, s, r


def genuine(files, *, verdict="supported", rverdict="supported", rfiles=None, mechanism="M1", mode="propose",
            rset="valid"):
    o1, c1, v1, r1 = look_lines("M1-L1", mechanism=mechanism, verdict=verdict, mode=mode, files=files)
    o2, c2, v2, r2 = look_lines("M1-L1-R1", mechanism=mechanism, verdict=rverdict, files=rfiles or files,
                                replicates=o1["digest"], set_event=rset)
    return dict(o1=o1, c1=c1, v1=v1, r1=r1, o2=o2, c2=c2, v2=v2, r2=r2)


ORDER = ["o1", "c1", "v1", "r1", "o2", "c2", "v2", "r2"]


def rows_of(g, keys=ORDER):
    return [g[k] for k in keys]


def ledger_path(root):
    return Path(root) / seal.LEDGER_NAME


def write(root, rows, *, report="M1-L1-R1"):
    """The ledger under `root` (a scratch repository in tmp_path), each line appended by the look tool's writer, and
    the verify report of its looks beside it as the look `report`'s (None: no report)."""
    path = ledger_path(root)
    for row in rows:
        seal._append(path, row)
    if report is not None:
        seal_report(root, rows, report)
    return path


def statuses(rows):
    """What seal.verify reports of each look of `rows` when everything checks: [{"look", "opens", "status",
    "problems"}] in the order of the open lines."""
    out = {}
    for row in rows:
        if row.get("event") == "open":
            out[row["digest"]] = {"look": row.get("look"), "opens": row["digest"],
                                  "status": "open, not completed (counts as a look)", "problems": []}
        elif row.get("opens") in out and row.get("event") in ("complete", "abandon"):
            out[row["opens"]]["status"] = "holds" if row["event"] == "complete" else "abandoned (counts as a look)"
    return list(out.values())


def seal_report(root, rows, look, items=None, *, commit=COMMIT):
    """The report as the look tool's own command prints it (seal.main "verify", with seal.verify answering `items`, by
    default statuses(rows): no git and no network), committed as REPORT_NAME of `look` beside the ledger. Outside a
    repository the tool prints "verify-commit unknown", which promotion refuses: that line then reads `commit` (a
    clean commit of the clone), or stays as printed when `commit` is None."""
    saved, buffer = seal.verify, io.StringIO()
    seal.verify = lambda **kw: statuses(rows) if items is None else items
    try:
        with contextlib.redirect_stdout(buffer):
            seal.main(["verify", "--repo", str(root)])
    finally:
        seal.verify = saved
    path = ledger_path(root).parent / promotion.REPORT_NAME.format(look=look)
    text = buffer.getvalue()
    if commit is not None:
        text = text.replace("\nverify-commit unknown\n", f"\nverify-commit {commit}\n")
    path.write_text(text)
    return path


def raw(root, data):
    path = ledger_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def text_of(rows):
    return "".join(json.dumps(r, sort_keys=True, allow_nan=False) + "\n" for r in rows)


def seal_reads(path):
    try:
        seal.read_ledger(path)
    except Exception:                          # the tool's reader refuses (Refused, a decode error, RecursionError)
        return False
    return True


def ours_reads(path):
    return promotion._read(path)[1] is None


# ---- a ledger the look tool really wrote ------------------------------------------------------------------------------

def _evidence(s, name, source):
    """A look's file committed under docs/quality/evidence/ (PREREGISTRATION 11, Correction 40), where verify finds it."""
    target = s.work / "docs/quality/evidence" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def genuine_site(s, monkeypatch):
    """The look tool's real path in its own temporary repository (tests/acceptance/test_mcs_final.py: a bare remote
    for GitHub, a recorded activity record and beacon, a fake harness; never the real ledger, beacon or remote): the
    rehearsal, `seal open`, `seal complete` and the look of M1-L1, then the same for its replication M1-L1-R1, each
    look's files committed, then `seal verify` run in the checkout and its report committed beside the ledger. M1's
    arm reports importing the mechanism's root, as an arm that drives a session does (part (b) of the pins). Returns
    (the first look's result line, the replication's result line, the report's path)."""
    root = {rel: sha(s.work / rel) for rel in ("src/neuroscifi/mcs/session.py", "src/neuroscifi/mcs/sentinel.py")}
    monkeypatch.setattr(look_tool, "IMPORTS", {**look_tool.IMPORTS, **{
        str(look_tool.final.SOURCE / rel): digest for rel, digest in root.items()}})
    monkeypatch.setattr(look_tool, "_REHEARSED", {})      # a rehearsal cached with other imports is not reused
    look_tool.finished(s, "supported")
    _evidence(s, "mcs_look_M1-L1_output.json", s.tmp / "M1-L1.json")
    for look in ("M1-L1",):
        ledger, output = s.scratch(look)
        _evidence(s, f"mcs_look_{look}_rehearsal.jsonl", ledger)
        _evidence(s, f"mcs_look_{look}_rehearsal_output.json", output)
    s.write("docs/mcs/REPORT.md", "the first look's report\n")      # documents may change between freezes
    s.commit("M1-L1's files and report")
    s.push(look_tool.NOW + 3600)
    second = look_tool.completed(s, "M1-L1-R1", look_tool.NOW + 7200)
    look_tool.run(s, second, look_tool.Fake(s))
    _evidence(s, "mcs_look_M1-L1-R1_output.json", s.out)
    ledger, output = s.scratch("M1-L1-R1")
    _evidence(s, "mcs_look_M1-L1-R1_rehearsal.jsonl", ledger)
    _evidence(s, "mcs_look_M1-L1-R1_rehearsal_output.json", output)
    s.commit("M1-L1-R1 done")
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        seal.main(["verify", "--repo", str(s.work)])
    report = s.ledger.parent / "mcs_look_M1-L1-R1_verify.txt"
    report.write_text(buffer.getvalue())
    results = [r for r in s.lines() if r["event"] == "result"]
    return results[0], results[1], report


@pytest.fixture
def look_site(tmp_path, monkeypatch):
    """The look tool's temporary site. The tool refuses to run from a shell that sets a loader or numpy variable
    (pinned.one_numpy); its own tests run without them (tests/acceptance/conftest.py, which does not reach this
    folder), and so does this site: a CI runner's LD_LIBRARY_PATH is not a fault of the code under test."""
    for name in [k for k in os.environ if k in pinned.TOOL_VARIABLES or k.startswith(pinned.TOOL_PREFIXES)]:
        monkeypatch.delenv(name)
    return look_tool.make_site(tmp_path, monkeypatch)


def test_the_look_site_has_none_of_the_variables_the_look_tool_refuses(monkeypatch, request):
    """What a GitHub runner's Python sets (LD_LIBRARY_PATH) and what a developer may (OMP_NUM_THREADS): gone once the
    site is made, so the two tests below that run the tool for real are not refused by the shell they started in."""
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/hostedtoolcache/Python/3.12.0/x64/lib")
    monkeypatch.setenv("OMP_NUM_THREADS", "2")
    with pytest.raises(seal.Refused, match=r"LD_LIBRARY_PATH.*OMP_NUM_THREADS.* set in this shell"):
        pinned.one_numpy()
    request.getfixturevalue("look_site")
    assert not [k for k in os.environ if k in pinned.TOOL_VARIABLES or k.startswith(pinned.TOOL_PREFIXES)]


def shaped(mine, real, where):
    """The hand-built line (or part of one) `mine` holds no field that the tool-written `real` does not, each of the
    same type, nested dicts alike (a list: the type of its first element, when both have one)."""
    assert isinstance(mine, dict) and isinstance(real, dict), where
    assert set(mine) <= set(real), (where, sorted(set(mine) - set(real)))
    for key, value in mine.items():
        assert type(value) is type(real[key]), (f"{where}.{key}", type(value), type(real[key]))
        if isinstance(value, dict):
            shaped(value, real[key], f"{where}.{key}")
        elif isinstance(value, list) and value and real[key]:
            assert type(value[0]) is type(real[key][0]), f"{where}.{key}[0]"


def mine_of(row):
    """This file's hand-built line of the kind of the tool-written `row` (look_lines, the abandon lines of FORGED),
    pinning the same files."""
    files = (row.get("pins") or {}).get("product_sha256")
    o, c, s, r = look_lines(row["look"], replicates="0" * 64 if row.get("replicates") else None, files=files,
                            set_event="void" if row["event"] == "void" else "valid")
    abandon = entry(event="abandon", look=row["look"], opens="0" * 64, note="n", at=AT)
    return {"open": o, "complete": c, "valid": s, "void": s, "result": r, "abandon": abandon}[row["event"]]


def test_a_ledger_the_look_tool_wrote_promotes(look_site, monkeypatch):
    site = look_site
    first, second, report = genuine_site(site, monkeypatch)
    assert report.read_text().startswith("M1-L1: holds\nM1-L1-R1: holds\nverify-ledger "), report.read_text()
    assert isinstance(site.lines()[0]["rehearsal"], dict)          # every open line carries its rehearsal's record
    out = promotion.verify(site.ledger, first["digest"], package=site.work / "src/neuroscifi")
    assert out == {"ok": True, "refused": None, "look": "M1-L1", "result_line": 4, "replication_line": 8,
                   "pinned_files": len(first["pins"]["product_sha256"]), "report": str(report)}
    assert promotion.required(site.work / "src/neuroscifi") == set(first["pins"]["product_sha256"])
    assert [row["event"] for row in site.lines()] == ["open", "complete", "valid", "result"] * 2
    for row in site.lines():                  # the other tests' lines hold no field the tools do not write
        shaped(mine_of(row), row, row["event"])


def test_void_and_abandon_lines_and_a_repaired_second_look_the_look_tool_wrote(look_site, monkeypatch, tmp_path, pkg,
                                                                              pins):
    """The look tool's real path for the line kinds a supported look and its replication do not write (one site
    cannot hold both: a second look follows only a void or inconclusive first look): M1-L1 ends void (its void line
    and its result line "void"); a second freeze repairs stats.py, named, reviewed and replayed, so the second look's
    open line records `repair` with the replay's digest nested in it (Correction 42); that look is then abandoned.
    This file's hand-built lines of those kinds, and REPAIR, hold only fields the tool writes, of the same types; and
    promotion reads the tool's lines and promotes a second look whose open line carries that nested replay."""
    site = look_site
    look_tool.second_freeze(site, monkeypatch, "void", (look_tool.STATS,), (look_tool.STATS,))
    opened = look_tool.open_second(site, look_tool.replayed(site))()
    seal.abandon_look(opened["digest"], note="stopped by the operator", repo=site.work,
                      clock=look_tool.Clock(look_tool.NOW + 7300))
    lines = site.lines()
    assert [row["event"] for row in lines] == ["open", "complete", "void", "result", "open", "abandon"]
    assert lines[3]["verdict"] == "void" and lines[4] == opened and "replay" not in opened
    assert set(opened["repair"]) == {"paths", "diff_sha256", "review_sha256", "replay"}
    assert promotion._HEX64.fullmatch(opened["repair"]["replay"])
    for row in lines:
        shaped(mine_of(row), row, row["event"])
    shaped(REPAIR, opened["repair"], "repair")
    assert promotion._read(site.ledger)[1] is None and promotion._order(promotion._read(site.ledger)[0]) is not None
    # the tool's lines up to the second look's open line, then that look and its replication as the tools write them
    _, c, v, r = look_lines("M1-L2", files=pins)
    rest = [entry(**{k: x for k, x in row.items() if k != "digest"} | {"opens": opened["digest"]}) for row in (c, v, r)]
    rows = lines[:5] + rest + list(look_lines("M1-L2-R1", files=pins, replicates=opened["digest"]))
    out = promotion.verify(write(tmp_path / "second", rows, report="M1-L2-R1"), rest[2]["digest"], package=pkg)
    assert (out["ok"], out["look"], out["result_line"], out["replication_line"]) == (True, "M1-L2", 8, 12), out


# ---- accepted -----------------------------------------------------------------------------------------------------------

def test_a_look_and_its_replication_promote(tmp_path, pkg, pins):
    g = genuine(pins)
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)
    assert out == {"ok": True, "refused": None, "look": "M1-L1", "result_line": 4, "replication_line": 8,
                   "pinned_files": len(pins),
                   "report": str(tmp_path / "docs/quality/evidence/mcs_look_M1-L1-R1_verify.txt")}


def test_the_installed_package_promotes(tmp_path):
    need = promotion.required()
    files = pins_of(promotion.PACKAGE, need)
    g = genuine(files)
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"])
    assert out["ok"] and out["pinned_files"] == len(need)


def test_a_second_look_whose_repair_holds_its_replay_promotes(tmp_path, pkg, pins):
    """A void first look, then a repaired second look whose open line's `repair` holds the replay's digest (nested:
    only a rehearsal's own lines carry a top-level `replay`), and its replication."""
    o, c, v, r = look_lines("M1-L2", files=pins)
    o = entry(**{k: x for k, x in o.items() if k != "digest"} | {"repair": REPAIR})
    c, v, r = (entry(**{k: x for k, x in row.items() if k != "digest"} | {"opens": o["digest"]}) for row in (c, v, r))
    rows = [*look_lines("M1-L1", verdict="void", files=pins, set_event="void"), o, c, v, r,
            *look_lines("M1-L2-R1", files=pins, replicates=o["digest"])]
    out = promotion.verify(write(tmp_path, rows, report="M1-L2-R1"), r["digest"], package=pkg)
    assert (out["ok"], out["look"], out["result_line"], out["replication_line"]) == (True, "M1-L2", 8, 12), out


def test_other_lines_between_and_after_do_not_matter(tmp_path, pkg, pins):
    g = genuine(pins)
    m2 = look_lines("M2-L1", mechanism="M2", verdict="harmful", files=pins)
    m1_later = look_lines("M1-L2", verdict="inconclusive", files=pins)
    rows = [g["o1"], g["c1"], g["v1"], g["r1"], *m2, g["o2"], g["c2"], *m1_later[:1]]
    out = promotion.verify(write(tmp_path, rows), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replication_pending"     # M1-L2 may open once the repeat is completed (seal open)
    rows = [g["o1"], g["c1"], g["v1"], g["r1"], *m2, g["o2"], *m1_later[:1]]
    out = promotion.verify(write(tmp_path / "a", rows), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "order"           # M1-L2 opened while the repeat was neither completed nor abandoned
    rows = [g["o1"], g["c1"], g["v1"], g["r1"], *m2, g["o2"], g["c2"], g["v2"], g["r2"], *m1_later]
    out = promotion.verify(write(tmp_path / "b", rows), g["r1"]["digest"], package=pkg)
    assert out["ok"] and out["result_line"] == 4 and out["replication_line"] == 12


def test_a_torn_write_closed_by_its_abandon_line_is_skipped_as_the_tool_skips_it(tmp_path, pkg, pins):
    g = genuine(pins)
    o3, c3, v3, r3 = look_lines("M1-L2", verdict="supported", files=pins)
    path = write(tmp_path, rows_of(g) + [o3, c3, v3])
    with path.open("a") as fh:                 # an interrupted write of the result line
        fh.write(json.dumps(r3, sort_keys=True)[:40])
    seal.abandon_look(o3["digest"], note="interrupted", repo=tmp_path, clock=lambda: 1.8e9)
    assert len(seal.read_ledger(path)) == 12
    rows, refused = promotion._read(path)
    assert refused is None and [n for n, _ in rows] == list(range(1, 12)) + [13]
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["ok"]
    whole = path.read_text().split("\n")      # the fragment was a whole line: still skipped, as the tool skips it
    whole[11] = json.dumps(r3, sort_keys=True)
    abandon = json.loads(whole[12])
    abandon.pop("digest")
    abandon["torn"] = hashlib.sha256(whole[11].encode()).hexdigest()
    whole[12] = json.dumps(entry(**abandon), sort_keys=True)
    path.write_text("\n".join(whole))
    assert seal_reads(path) and promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"]
    assert promotion.verify(path, r3["digest"], package=pkg)["refused"] == "result"


def test_an_escaped_lone_surrogate_is_a_line_the_tool_can_write(tmp_path, pkg, pins):
    g = genuine(pins)
    fields = {k: v for k, v in g["r1"].items() if k != "digest"} | {"note": "\ud800"}
    g["r1"] = entry(**fields)
    path = write(tmp_path, rows_of(g))
    assert seal_reads(path) and promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"]


def test_a_superset_of_the_mechanism_files_is_accepted(tmp_path, pkg, pins):
    files = dict(pins) | pins_of(pkg, ["src/neuroscifi/cli.py"])
    g = genuine(files)
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)
    assert out["ok"] and out["pinned_files"] == len(pins) + 1


def test_a_symlink_to_the_ledger_file_is_followed(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    link = tmp_path / "elsewhere" / "link.jsonl"
    link.parent.mkdir()
    link.symlink_to(path)
    assert promotion.verify(link, g["r1"]["digest"], package=pkg)["refused"] == "report"     # none beside the link
    report = path.parent / "mcs_look_M1-L1-R1_verify.txt"
    assert promotion.verify(link, g["r1"]["digest"], report=report, package=pkg)["ok"]


# ---- rule 1: the whole ledger, read as the look tool reads it ---------------------------------------------------------

def _bases(tmp_path, files):
    """Ledgers the tools write: (name, root)."""
    out = []
    g = genuine(files)
    out.append(("genuine", write(tmp_path / "b1", rows_of(g)).parents[3]))
    out.append(("original only", write(tmp_path / "b2", rows_of(g, ORDER[:4])).parents[3]))
    root = tmp_path / "b3"
    write(root, rows_of(g) + list(look_lines("M1-L2", files=files)[:3]))
    seal.abandon_look(look_lines("M1-L2", files=files)[0]["digest"], note="past the limit", repo=root,
                      clock=lambda: 1.8e9)
    out.append(("abandoned later look", root))
    root = tmp_path / "b4"
    o3, c3, v3, r3 = look_lines("M2-L1", mechanism="M2", files=files)
    path = write(root, rows_of(g) + [o3, c3, v3])
    with path.open("a") as fh:
        fh.write(json.dumps(r3, sort_keys=True)[:55])
    seal.abandon_look(o3["digest"], note="torn", repo=root, clock=lambda: 1.8e9)
    out.append(("torn and closed", root))
    out.append(("pending replication", write(tmp_path / "b5", rows_of(g, ORDER[:6])).parents[3]))
    return out


def _mutations():
    """(name, function of the ledger's bytes)."""
    def line_op(fn):
        def op(data):
            lines = data.split(b"\n")
            fn(lines)
            return b"\n".join(lines)
        return op

    def at(i, fn):
        def edit(lines):
            lines[min(i, len(lines) - 2)] = fn(lines[min(i, len(lines) - 2)])
        return line_op(edit)

    def insert(i, text):
        def edit(lines):
            lines.insert(min(i, len(lines) - 1), text)
        return line_op(edit)

    def swap(lines):
        lines[0], lines[1] = lines[1], lines[0]

    def dup(lines):
        lines.insert(1, lines[0])

    def unsorted(line):
        row = json.loads(line)
        return json.dumps(dict(reversed(list(row.items())))).encode()

    return [
        ("BOM at the start", lambda d: b"\xef\xbb\xbf" + d),
        ("BOM on a later line", insert(2, b"\xef\xbb\xbf" + b'{"a": 1}')),
        ("invalid UTF-8 in a line", at(1, lambda s: s[:-1] + b'\xff"}' if s else s)),
        ("invalid UTF-8 line", insert(2, b"\xff\xfe")),
        ("NaN", insert(2, b'{"a": NaN}')),
        ("Infinity", insert(2, b'{"a": -Infinity}')),
        ("1e999", at(0, lambda s: s.replace(b'"round": 1', b'"round": 1e999'))),
        ("huge integer", insert(2, b'{"a": ' + b"9" * 5000 + b"}")),
        ("key twice", at(0, lambda s: s[:-1] + b', "event": "open"}')),
        ("key twice, own line", insert(2, b'{"a": 1, "a": 2}')),
        ("array line", insert(2, b"[1, 2]")),
        ("number line", insert(2, b"7")),
        ("garbage line", insert(1, b"hello")),
        ("NUL line", insert(2, b"\x00")),
        ("deep nesting", insert(2, b"[" * 100000 + b"]" * 100000)),
        ("last line cut", lambda d: d[:-25]),
        ("last newline dropped", lambda d: d[:-1]),
        ("garbage tail", lambda d: d + b'{"event":"res'),
        ("field altered", at(0, lambda s: s.replace(b'"note": "a look"', b'"note": "a lock"'))),
        ("digest altered", at(1, lambda s: s[:-3] + (b'0"}' if s[-3:] != b'0"}' else b'1"}'))),
        ("lines swapped", line_op(swap)),
        ("line twice", line_op(dup)),
        ("CRLF", lambda d: d.replace(b"\n", b"\r\n")),
        ("blank line", insert(1, b"")),
        ("spaces line", insert(1, b"   ")),
        ("extra space", at(0, lambda s: s.replace(b", ", b",  ", 1))),
        ("keys not sorted", at(0, unsorted)),
        ("raw non-ASCII", at(0, lambda s: s.replace(b'"a look"', '"a löok"'.encode()))),
        ("escaped non-ASCII", at(0, lambda s: s.replace(b'"a look"', b'"a l\\u00f6ok"'))),
        ("leading space", at(0, lambda s: b" " + s)),
        ("empty", lambda d: b""),
    ]


def _crafted(files):
    """Ledgers built around a torn-write closer (the review's A1, A2, A4 and R18): (name, text, whether the tool reads
    it). Each is the genuine pair, then an M2 look whose tail holds the closer."""
    g = genuine(files)
    base, m2 = text_of(rows_of(g)), look_lines("M2-L1", mechanism="M2", files=files)

    def h(text):
        return hashlib.sha256(text.encode()).hexdigest()

    def abandon(torn):
        return json.dumps(entry(event="abandon", look="M2-L1", opens=m2[0]["digest"], note="x", at=AT, torn=torn),
                          sort_keys=True)
    a, frag = "this is not JSON", "garbage\rmore garbage"
    twice = '{"event": "abandon", "event": "abandon", "torn": "%s"}' % h(a)
    huge = '{"event": "abandon", "torn": "%s", "x": 1e999}' % h(a)
    complete = json.dumps(entry(event="complete", look="M2-L1", opens=m2[0]["digest"], torn=h(a)), sort_keys=True)
    head = base + text_of(m2[:2])
    return [("a closer with a key twice, closed in turn", head + f"{a}\n{twice}\n{abandon(h(twice))}\n", False),
            ("a closer holding 1e999, closed in turn", head + f"{a}\n{huge}\n{abandon(h(huge))}\n", False),
            ("a CR in a closed torn fragment", head + f"{frag}\n{abandon(h(frag))}\n", False),
            ("a complete line naming a torn line", base + text_of(m2[:1]) + f"{a}\n{complete}\n", False),
            ("a fragment closed by its abandon line", head + f"{a}\n{abandon(h(a))}\n", True)]


def test_differential_with_the_look_tools_reader(tmp_path, pins):
    corpus, table = 0, {}
    for name, text, reads in _crafted(pins):
        path = raw(tmp_path / "c" / name, text)
        assert (seal_reads(path), ours_reads(path)) == (reads, reads), name
        corpus += 1
    for name, root in _bases(tmp_path, pins):
        path = ledger_path(root)
        original = path.read_bytes()
        assert seal_reads(path) and ours_reads(path), name           # what the tools write is read
        corpus += 1
        for mname, fn in _mutations():
            mutated = raw(tmp_path / "m" / f"{name}-{mname}", fn(original))
            pair = (seal_reads(mutated), ours_reads(mutated))
            table.setdefault(pair, []).append(f"{name} / {mname}")
            assert pair != (False, True), f"{name} / {mname}: the look tool refuses it and promotion reads it"
            corpus += 1
    assert corpus >= 60
    assert (False, True) not in table
    assert len(table.get((False, False), [])) >= 60


def test_fuzz_never_raises_and_never_reads_what_the_tool_refuses(tmp_path, pkg, pins):
    g = genuine(pins)
    original = write(tmp_path / "base", rows_of(g)).read_bytes()
    rng = random.Random(20261201)
    alphabet = b'{}[]",:\\ \n\r\t0123456789eE.-+aftnul\xef\xbb\xbf\xff\x00'
    for i in range(300):
        data = bytearray(original)
        for _ in range(rng.randint(1, 3)):
            k = rng.randrange(len(data))
            op = rng.randrange(3)
            if op == 0:
                data[k] = rng.choice(alphabet)
            elif op == 1:
                del data[k]
            else:
                data.insert(k, rng.choice(alphabet))
        path = raw(tmp_path / f"f{i}", bytes(data))
        assert not (not seal_reads(path) and ours_reads(path)), i
        out = promotion.verify(path, g["r1"]["digest"], package=pkg)
        assert out["refused"] in promotion.REFUSED and not out["ok"]      # no report beside a fuzzed ledger


PARSE = {
    "torn result line, the last line": lambda T, h, r1, t: h + t + r1,
    "garbage tail": lambda T, h, r1, t: T + '{"event":"res',
    "spaces after the last newline": lambda T, h, r1, t: T + "   ",
    "BOM at the start": lambda T, h, r1, t: "﻿" + T,
    "BOM on another line": lambda T, h, r1, t: T + "﻿" + '{"a":1}\n',
    "1e999 on another line": lambda T, h, r1, t: T + '{"event":"note","x":1e999}\n',
    "1e999 in the result line": lambda T, h, r1, t: h + r1[:-1] + ',"zz":1e999}\n' + t,
    "a key twice on another line": lambda T, h, r1, t: T + '{"a":1,"a":2}\n',
    "NaN": lambda T, h, r1, t: T + '{"a":NaN}\n',
    "a JSON array line": lambda T, h, r1, t: T + "[1,2]\n",
    "garbage in the middle": lambda T, h, r1, t: h + "hello\n" + r1 + "\n" + t,
    "invalid UTF-8": lambda T, h, r1, t: T.encode() + b"\xff\xfe\n",
    "CRLF": lambda T, h, r1, t: T.replace("\n", "\r\n"),
    "blank lines": lambda T, h, r1, t: "\n\n" + h + "\n" + r1 + "\n" + t,
    "a line of a lone CR and spaces": lambda T, h, r1, t: h + " \r\n" + r1 + "\n" + t,
    "100000-deep nesting": lambda T, h, r1, t: T + "[" * 100000 + "]" * 100000 + "\n",
    "a NUL line": lambda T, h, r1, t: T + "\x00\n",
    "a later harmful line with a key twice":
        lambda T, h, r1, t: T + '{"event":"result","mechanism":"M1","verdict":"harmful","x":1,"x":2}\n',
}


def _closed(fragment):
    """A blank fragment followed by an abandon line that names it as torn: the tool never writes either."""
    def make(T, h, r1, t):
        o = json.loads(T.split("\n")[0])
        ab = entry(event="abandon", look="M1-L1", opens=o["digest"], note="n", at=AT,
                   torn=hashlib.sha256(fragment.encode()).hexdigest())
        return h + fragment + "\n" + json.dumps(ab, sort_keys=True) + "\n" + r1 + "\n" + t
    return make


PARSE["a blank line closed by an abandon line"] = _closed("")
PARSE["a line of spaces closed by an abandon line"] = _closed("   ")
SEAL_READS = ("CRLF", "blank lines", "a line of a lone CR and spaces", "spaces after the last newline",
              "a blank line closed by an abandon line", "a line of spaces closed by an abandon line")


@pytest.mark.parametrize("case", sorted(PARSE))
def test_the_reviewers_malformed_files_are_refused_whole(tmp_path, pkg, pins, case):
    g = genuine(pins)
    rows = rows_of(g)
    data = PARSE[case](text_of(rows), text_of(rows[:3]), json.dumps(g["r1"], sort_keys=True), text_of(rows[4:]))
    path = raw(tmp_path, data)
    assert seal_reads(path) is (case in SEAL_READS)       # the tool reads these; it never writes them
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] in DAMAGE and not out["ok"]
    assert out["refused"] == ("interrupted" if case in ("torn result line, the last line", "garbage tail")
                              else "damaged")


def test_raw_non_ascii_is_not_the_tools_form(tmp_path, pkg, pins):
    g = genuine(pins)
    fields = {k: v for k, v in g["r1"].items() if k != "digest"} | {"note": "café \U0001F600"}
    g["r1"] = entry(**fields)
    rows = rows_of(g)
    path = raw(tmp_path, text_of(rows[:3]) + json.dumps(g["r1"], sort_keys=True, ensure_ascii=False) + "\n"
               + text_of(rows[4:]))
    assert seal_reads(path)                    # the tool reads it; it never writes it
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "damaged"


def test_a_torn_result_closed_by_an_abandon_line_is_not_read(tmp_path, pkg, pins):
    g = genuine(pins)
    rows = rows_of(g)
    r1 = json.dumps(g["r1"], sort_keys=True)
    ab = entry(event="abandon", look="M1-L1", opens=g["o1"]["digest"], note="interrupted", at=AT,
               torn=hashlib.sha256(r1.encode()).hexdigest())
    path = raw(tmp_path, text_of(rows[:3]) + r1 + "\n" + text_of([ab] + rows[4:]))
    assert len(seal.read_ledger(path)) == 8    # the tool skips the result line, as promotion does
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "result"


def test_an_altered_line_anywhere_refuses_the_whole_ledger(tmp_path, pkg, pins):
    g = genuine(pins)
    other = dict(look_lines("M2-L1", mechanism="M2", verdict="harmful", files=pins)[0], note="changed")
    path = write(tmp_path, rows_of(g) + [other])
    assert seal_reads(path)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "altered"


# ---- rule 2: a bounded read of a regular file ---------------------------------------------------------------------------

def test_what_is_not_a_regular_file_is_refused(tmp_path, pkg):
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    for path in (tmp_path, fifo, "/dev/zero", "/dev/null"):
        assert promotion.verify(path, "0" * 64, package=pkg)["refused"] == "not_regular"
    link = tmp_path / "to-dir"
    link.symlink_to(tmp_path)
    assert promotion.verify(link, "0" * 64, package=pkg)["refused"] == "not_regular"
    assert promotion.verify(tmp_path / "missing.jsonl", "0" * 64, package=pkg)["refused"] == "file"
    assert promotion.verify("bad\0path", "0" * 64, package=pkg)["refused"] == "file"


def test_a_file_above_the_limit_is_not_read(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    with path.open("r+b") as fh:
        fh.truncate(promotion.MAX_BYTES + 1)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "too_large"
    assert "16 MB" in promotion.REFUSED["too_large"] and promotion.MAX_BYTES == 16 * 1024 * 1024


def test_a_file_that_grows_while_read_is_cut_at_the_limit(tmp_path, monkeypatch, pkg):
    path = raw(tmp_path, b"x")
    real = os.fstat
    monkeypatch.setattr(promotion.os, "fstat", lambda fd: types.SimpleNamespace(st_mode=real(fd).st_mode,
                                                                                st_size=0))
    reads = []
    monkeypatch.setattr(promotion.os, "read", lambda fd, n: reads.append(n) or b"x" * n)
    assert promotion._read(path) == (None, "too_large")
    assert sum(reads) == promotion.MAX_BYTES + 1


# ---- rule 3: the result line -------------------------------------------------------------------------------------------

def test_the_result_named(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    for result in ("0" * 64, None, 7, g["o1"]["digest"], g["r1"]["digest"].upper()):
        assert promotion.verify(path, result, package=pkg)["refused"] == "result"
    twice = write(tmp_path / "t", rows_of(g) + [g["r1"]])
    assert promotion.verify(twice, g["r1"]["digest"], package=pkg)["refused"] == "order"


@pytest.mark.parametrize("change", [{"verdict": "unsupported"}, {"verdict": "inconclusive"}, {"mode": "shadow"},
                                    {"mode": "apply"}, {"mechanism": "M2"}])
def test_only_m1_supported_in_propose(tmp_path, pkg, pins, change):
    g = genuine(pins, **change)
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "verdict" and out["result_line"] == 4


def test_a_rehearsal_never_promotes(tmp_path, pkg, pins):
    g = genuine(pins)
    reh = entry(event="result", look="M1-L1", opens=None, rehearsal=True, mechanism="M1", mode="propose",
                verdict="supported", pins={"product_sha256": pins}, freeze_commit="a" * 40, at=AT)
    path = write(tmp_path, rows_of(g) + [reh])
    assert promotion.verify(path, reh["digest"], package=pkg)["refused"] == "rehearsal"
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "order"


@pytest.mark.parametrize("where", ["in place of the look's result", "after the ledger"])
def test_a_rehearsals_result_line_naming_a_looks_open_line_gives_the_rehearsal_sentence(tmp_path, pkg, pins, where):
    """The review's mutant R33: a result line marked `"rehearsal": true` that names the look's open line (`opens`
    set) is refused by the result line's own check (step 3), with the rehearsal sentence, before the order of the
    ledger is read (which refuses it too, as "order")."""
    g = genuine(pins)
    reh = entry(**{k: v for k, v in g["r1"].items() if k != "digest"} | {"rehearsal": True,
                                                                        "freeze_commit": "a" * 40})
    rows = rows_of(g, ORDER[:3]) + [reh] + rows_of(g, ORDER[4:]) if where.startswith("in place") else \
        rows_of(g) + [reh]
    out = promotion.verify(write(tmp_path, rows), reh["digest"], package=pkg)
    assert out["refused"] == "rehearsal" and out["result_line"] == rows.index(reh) + 1 and reh["opens"]


def test_a_replications_result_is_not_an_original(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    assert promotion.verify(path, g["r2"]["digest"], package=pkg)["refused"] == "not_original"
    null = entry(**{k: v for k, v in g["r1"].items() if k != "digest"} | {"replicates": None})
    path = write(tmp_path / "n", rows_of(g, ORDER[:3]) + [null] + rows_of(g, ORDER[4:]))
    assert promotion.verify(path, null["digest"], package=pkg)["refused"] == "not_original"
    self_r = entry(event="result", look="M1-L1", opens=g["o1"]["digest"], mechanism="M1", mode="propose",
                   verdict="supported", pins={"product_sha256": pins}, replicates=g["o1"]["digest"], at=AT)
    path = write(tmp_path / "s", rows_of(g, ORDER[:3]) + [self_r])
    assert promotion.verify(path, self_r["digest"], package=pkg)["refused"] == "not_original"


@pytest.mark.parametrize("drop", ["o1", "c1", "v1"])
def test_the_looks_lines_must_all_be_there(tmp_path, pkg, pins, drop):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g, [k for k in ORDER if k != drop]))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "order"


def test_the_looks_lines_come_before_its_result(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g, ["r1", "o1", "c1", "v1", "o2", "c2", "v2", "r2"]))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "order"
    path = write(tmp_path / "b", rows_of(g, ["o1", "v1", "c1", "r1", "o2", "c2", "v2", "r2"]))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "order"


def test_a_void_look_with_a_supported_result_is_not_what_the_tool_writes(tmp_path, pkg, pins):
    o, c, s, r = look_lines("M1-L1", files=pins, set_event="void")
    g = genuine(pins)
    path = write(tmp_path, [o, c, s, r] + rows_of(g, ORDER[4:7]) + [
        entry(**{k: v for k, v in g["r2"].items() if k != "digest"} | {"replicates": o["digest"]})])
    assert promotion.verify(path, r["digest"], package=pkg)["refused"] == "order"


FORGED = {
    "the result names another look's open line": lambda g, p: rows_of(g) + [entry(
        event="result", look="M1-L1", opens=g["o2"]["digest"], mechanism="M1", mode="propose", verdict="supported",
        pins={"product_sha256": p})],
    "an abandon line before the result": lambda g, p: rows_of(g, ORDER[:3]) + [entry(
        event="abandon", look="M1-L1", opens=g["o1"]["digest"], note="n", at=AT)] + rows_of(g, ORDER[3:]),
    "an abandon line after the result": lambda g, p: rows_of(g, ORDER[:4]) + [entry(
        event="abandon", look="M1-L1", opens=g["o1"]["digest"], note="n", at=AT)] + rows_of(g, ORDER[4:]),
    "a void and a valid line": lambda g, p: rows_of(g, ORDER[:3]) + [entry(
        event="void", look="M1-L1", opens=g["o1"]["digest"], failed=["x"])] + rows_of(g, ORDER[3:]),
    "the replication opened before the original": lambda g, p: rows_of(g, ["o2", "c2", "v2", "o1", "c1", "v1", "r2",
                                                                          "r1"]),
    "a second result on the same open line": lambda g, p: rows_of(g, ORDER[:4]) + [entry(
        event="result", look="M1-L1", opens=g["o1"]["digest"], mechanism="M1", mode="propose", verdict="supported",
        pins={"product_sha256": p}, replicates=g["o1"]["digest"], at="again")],
    "a replication of an unknown look": lambda g, p: rows_of(g, ORDER[:7]) + [entry(
        **{k: v for k, v in g["r2"].items() if k != "digest"} | {"replicates": "f" * 64})],
    "a replication marked as a rehearsal": lambda g, p: rows_of(g, ORDER[:7]) + [entry(
        **{k: v for k, v in g["r2"].items() if k != "digest"} | {"rehearsal": True})],
    "a later harmful line with no look": lambda g, p: rows_of(g) + [entry(
        event="result", look="M1-L2", opens="9" * 64, mechanism="M1", mode="propose", verdict="harmful")],
    "a look opened while another is open": lambda g, p: rows_of(g, ["o1", "o2", "c1", "v1", "r1", "c2", "v2", "r2"]),
    "a look name twice": lambda g, p: rows_of(g) + [entry(event="open", look="M1-L1", mechanism="M1", at="later")],
    "a line kind the tools never write": lambda g, p: rows_of(g) + [entry(event="note", text="hello")],
    "a start line": lambda g, p: rows_of(g) + [entry(event="start", look="M1-L2", opens=None)],
    "a complete line of another look name": lambda g, p: [g["o1"], entry(
        event="complete", look="M1-L9", opens=g["o1"]["digest"])] + rows_of(g, ORDER[2:]),
    "a look continued after its abandon line": lambda g, p: rows_of(g, ORDER[:2]) + [entry(
        event="abandon", look="M1-L1", opens=g["o1"]["digest"], note="n", at=AT)] + rows_of(g, ORDER[2:]),
    "a look completed after its abandon line": lambda g, p: rows_of(g, ORDER[:1]) + [entry(
        event="abandon", look="M1-L1", opens=g["o1"]["digest"], note="n", at=AT)] + rows_of(g, ORDER[1:]),
    "a second completing line": lambda g, p: rows_of(g, ORDER[:2]) + [entry(
        **{k: v for k, v in g["c1"].items() if k != "digest"} | {"at": "2026-12-02T00:00:00Z"})] + rows_of(
        g, ORDER[2:]),
    "an open line marked as a rehearsal's": lambda g, p: rows_of(g) + [entry(
        **{k: v for k, v in look_lines("M2-L1", mechanism="M2", files=p)[0].items() if k != "digest"}
        | {"rehearsal": True})],
    "an open line with a top-level replay": lambda g, p: rows_of(g) + [entry(
        **{k: v for k, v in look_lines("M2-L1", mechanism="M2", files=p)[0].items() if k != "digest"}
        | {"replay": "1" * 64})],
    "a valid line carrying a rehearsal record": lambda g, p: rows_of(g, ORDER[:2]) + [entry(
        **{k: v for k, v in g["v1"].items() if k != "digest"} | {"rehearsal": REHEARSAL})] + rows_of(g, ORDER[3:]),
    "a replication of another mechanism": lambda g, p: rows_of(g, ORDER[:4]) + list(look_lines(
        "M1-L1-R1", mechanism="M2", files=p, replicates=g["o1"]["digest"])),
    "a replication result without replicates": lambda g, p: rows_of(g, ORDER[:7]) + [entry(
        **{k: v for k, v in g["r2"].items() if k not in ("digest", "replicates")})],
    "another look's result with replicates null": lambda g, p: rows_of(g) + list(look_lines("M2-L1", mechanism="M2",
                                                                                         files=p)[:3]) + [entry(
        **{k: v for k, v in look_lines("M2-L1", mechanism="M2", files=p)[3].items() if k != "digest"}
        | {"replicates": None})],
    "an unknown verdict on another look": lambda g, p: rows_of(g) + list(look_lines("M2-L1", mechanism="M2",
                                                                                     verdict="great", files=p)),
    "a result whose mechanism is not its open line's": lambda g, p: rows_of(g) + list(look_lines(
        "M2-L1", mechanism="M2", files=p)[:3]) + [entry(**{k: v for k, v in look_lines(
            "M2-L1", mechanism="M2", files=p)[3].items() if k != "digest"} | {"mechanism": "M3"})],
    "a replication that reads harmful": lambda g, p: rows_of(g, ORDER[:7]) + [entry(
        **{k: v for k, v in g["r2"].items() if k != "digest"} | {"verdict": "harmful"})],
    "a void closer in the look ledger": lambda g, p: rows_of(g) + [entry(
        event="void", look=None, opens=None, failed=["torn"], torn="0" * 64)],
}


@pytest.mark.parametrize("case", sorted(FORGED))
def test_lines_the_tools_cannot_write_refuse_the_ledger(tmp_path, pkg, pins, case):
    g = genuine(pins)
    path = write(tmp_path, FORGED[case](g, pins))
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "order" and not out["ok"]


def test_the_look_name_is_the_unaltered_open_lines(tmp_path, pkg, pins):
    g = genuine(pins)
    fake = dict(g["o1"], look="FORGED-NAME")
    path = write(tmp_path, [fake] + rows_of(g))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "altered"
    path = write(tmp_path / "b", rows_of(g))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["look"] == "M1-L1"


# ---- rule 4: the replication -------------------------------------------------------------------------------------------

def test_no_replication(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g, ORDER[:4]))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "replication"
    other = look_lines("M1-L2-R1", files=pins)       # a replication's name, of a look that does not exist
    path = write(tmp_path / "b", rows_of(g, ORDER[:4]) + list(look_lines("M1-L2", files=pins)) + list(
        look_lines("M1-L2-R1", files=pins, replicates=look_lines("M1-L2", files=pins)[0]["digest"])))
    assert other and promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "replication"


def test_a_replication_opened_before_the_original_result_does_not_count(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g, ["o1", "c1", "v1", "o2", "c2", "r1", "v2", "r2"]))
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replication"
    path = write(tmp_path / "b", rows_of(g, ["o1", "c1", "o2", "c2", "v1", "r1", "v2", "r2"]))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "replication"


@pytest.mark.parametrize("word,set_event", [("not_replicated", "valid"), ("void", "void"),
                                            ("void", "valid")])
def test_a_replication_that_does_not_confirm(tmp_path, pkg, pins, word, set_event):
    g = genuine(pins, rverdict=word, rset=set_event)
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replication_failed"


def test_a_supported_result_after_a_void_line_is_not_what_the_tool_writes(tmp_path, pkg, pins):
    g = genuine(pins, rset="void")
    out = promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "order"


@pytest.mark.parametrize("key", ["r2", "r3"])
def test_a_result_in_another_mode_is_not_what_the_tool_writes(tmp_path, pkg, pins, key):
    g = genuine(pins)
    m2 = list(look_lines("M2-L1", mechanism="M2", files=pins))
    g["r3"] = m2[3]
    g[key] = entry(**{k: v for k, v in g[key].items() if k != "digest"} | {"mode": "shadow"})
    out = promotion.verify(write(tmp_path, rows_of(g) + m2[:3] + [g["r3"]]), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "order"


@pytest.mark.parametrize("upto", [5, 6, 7])
def test_an_abandoned_replication(tmp_path, pkg, pins, upto):
    g = genuine(pins)
    root = tmp_path
    write(root, rows_of(g, ORDER[:upto]))
    seal.abandon_look(g["o2"]["digest"], note="past the limit", repo=root, clock=lambda: 1.8e9)
    out = promotion.verify(ledger_path(root), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replication_abandoned"


@pytest.mark.parametrize("upto", [5, 6, 7])
def test_an_unfinished_replication(tmp_path, pkg, pins, upto):
    g = genuine(pins)
    out = promotion.verify(write(tmp_path, rows_of(g, ORDER[:upto])), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replication_pending"


@pytest.mark.parametrize("first", ["not_replicated", "void", "supported"])
def test_one_replication_only(tmp_path, pkg, pins, first):
    g = genuine(pins, rverdict=first)
    again = look_lines("M1-L1-R2", files=pins, replicates=g["o1"]["digest"])
    out = promotion.verify(write(tmp_path, rows_of(g) + list(again)), g["r1"]["digest"], package=pkg)
    assert out["refused"] == "replications"


# ---- rule 5: harm ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mechanism", ["M1", "mcs.plasticity.reading_error"])
def test_a_harmful_result_for_m1_anywhere(tmp_path, pkg, pins, mechanism):
    g = genuine(pins)
    harm = look_lines("M1-L2", mechanism=mechanism, verdict="harmful", files=pins)
    after = write(tmp_path / "a", rows_of(g) + list(harm))
    assert promotion.verify(after, g["r1"]["digest"], package=pkg)["refused"] == "harmful"
    first = look_lines("M1-L0", mechanism=mechanism, verdict="harmful", files=pins)
    before = write(tmp_path / "b", list(first) + rows_of(g))
    assert promotion.verify(before, g["r1"]["digest"], package=pkg)["refused"] == "harmful"


def test_harm_found_for_another_mechanism_does_not_block(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g) + list(look_lines("M2-L1", mechanism="M2", verdict="harmful", files=pins)))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"]


def test_a_harmful_line_cannot_hide_in_a_malformed_line(tmp_path, pkg, pins):
    g = genuine(pins)
    harm = look_lines("M1-L2", verdict="harmful", files=pins)
    text = text_of(rows_of(g) + list(harm[:3])) + json.dumps(harm[3], sort_keys=True)[:-1] + ', "x": 1, "x": 2}\n'
    path = raw(tmp_path, text)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "damaged"


# ---- rule 6: the pins --------------------------------------------------------------------------------------------------

def _pinned_case(tmp_path, pkg, files, rfiles=None):
    g = genuine(files, rfiles=rfiles)
    return promotion.verify(write(tmp_path, rows_of(g)), g["r1"]["digest"], package=pkg)["refused"]


RULE = "src/neuroscifi/acceptance/mcs/rule.py"


@pytest.mark.parametrize("path", [
    RULE, "src/neuroscifi/./acceptance/mcs/rule.py", "src/neuroscifi//acceptance/mcs/rule.py",
    "src/neuroscifi/mcs/../acceptance/mcs/rule.py", "src/neuroscifi//etc/passwd", "src/neuroscifi//etc/hostname",
    "src/neuroscifi/Acceptance/mcs/rule.py", "src/neuroscifi/ACCEPTANCE/mcs/rule.py", "/src/neuroscifi/mcs/plasticity.py",
    "src/neuroscifi/mcs/__pycache__/plasticity.cpython-312.pyc", "src/neuroscifi/mcs/plasticity.pyc",
    "src/neuroscifi/mcs", "src/neuroscifi/mcs/", "neuroscifi/mcs/plasticity.py", "src/neuroscifi/mcs/plasticity.py ",
    "src/neuroscifi/mcs\\plasticity.py", "src/neuroscifi/mcs/Plasticity.py", "src/neuroscifi/MCS/plasticity.py",
    "src/neuroscifi/mcs/plasticity.PY", "src/neuroscifi/mcs/missing.py", "src/NeuroSciFi/mcs/plasticity.py",
    "src/neuroscifi/mcs/plasticity.py\x00", "src/neuroscifi/mcs/plästicity.py",
])
def test_a_pinned_path_that_is_not_a_product_file(tmp_path, pkg, pins, path):
    plasticity = pins["src/neuroscifi/mcs/plasticity.py"]
    assert _pinned_case(tmp_path, pkg, dict(pins) | {path: plasticity}) == "pins"


@pytest.mark.parametrize("files", [{}, None, [], "x"])
def test_no_pinned_files(tmp_path, pkg, pins, files):
    g = genuine(pins)
    for key in ("r1", "r2"):
        fields = {k: v for k, v in g[key].items() if k != "digest"}
        fields["pins"] = {"product_sha256": files}
        g[key] = entry(**fields)
    rows = rows_of(g)
    assert promotion.verify(write(tmp_path, rows), g["r1"]["digest"], package=pkg)["refused"] == "pins"
    fields = {k: v for k, v in g["r1"].items() if k != "digest"} | {"pins": files}
    assert promotion._pinned(entry(**fields)) is None


@pytest.mark.parametrize("bad", ["0" * 64, "A" * 64, "a" * 63, 7, None])
def test_a_hash_that_is_not_the_installed_files(tmp_path, pkg, pins, bad):
    assert _pinned_case(tmp_path, pkg, dict(pins) | {"src/neuroscifi/mcs/plasticity.py": bad}) == "pins"


def test_two_paths_that_differ_only_by_case(pins):
    line = {"pins": {"product_sha256": dict(pins) | {"src/neuroscifi/mcs/Contracts.py":
                                                     pins["src/neuroscifi/mcs/contracts.py"]}}}
    assert promotion._pinned(line) is None
    assert promotion._pinned({"pins": {"product_sha256": dict(pins)}}) == pins


def test_on_a_case_insensitive_file_system_the_name_must_match_exactly(tmp_path, monkeypatch, pkg, pins):
    """os.lstat and os.open answer for any case, as on macOS; listing the directory still gives the real name."""
    def real(path):
        here = Path("/")
        for part in Path(path).parts[1:]:
            names = {n.casefold(): n for n in os.listdir(here)} if here.is_dir() else {}
            here = here / names.get(part.casefold(), part)
        return str(here)
    fake = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
    fake.lstat = lambda p: os.lstat(real(p))
    fake.open = lambda p, flags, *a: os.open(real(p), flags, *a)
    monkeypatch.setattr(promotion, "os", fake)
    good = "src/neuroscifi/mcs/plasticity.py"
    assert promotion._installed(pkg, good) == pins[good]
    assert promotion._installed(pkg, "src/neuroscifi/mcs/Plasticity.py") is None
    assert promotion._installed(pkg, "src/neuroscifi/MCS/plasticity.py") is None


def test_a_file_replaced_between_its_look_and_its_opening_is_refused(monkeypatch, pkg, pins):
    """The file opened must be the one looked at: here every look at plasticity.py sees another inode, as if the file
    were swapped between the two."""
    good = "src/neuroscifi/mcs/plasticity.py"
    target = str(pkg / "mcs/plasticity.py")

    def lstat(path):
        info = os.lstat(path)
        if str(path) != target:
            return info
        return types.SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino + 1)
    fake = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
    fake.lstat = lstat
    assert promotion._installed(pkg, good) == pins[good]
    monkeypatch.setattr(promotion, "os", fake)
    assert promotion._installed(pkg, good) is None


def test_a_symlink_in_the_installed_tree(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    target = tmp_path / "outside.py"
    target.write_bytes((own_pkg / "mcs/plasticity.py").read_bytes())
    (own_pkg / "mcs/plasticity.py").unlink()
    (own_pkg / "mcs/plasticity.py").symlink_to(target)
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins"


def test_a_symlinked_directory_in_the_installed_tree(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    moved = tmp_path / "lab-elsewhere"
    shutil.move(own_pkg / "lab", moved)
    (own_pkg / "lab").symlink_to(moved)
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins"


def test_a_changed_installed_file(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    with (own_pkg / "mcs/contracts.py").open("a") as fh:
        fh.write("\n")
    assert _pinned_case(tmp_path, own_pkg, files) == "pins"


@pytest.mark.parametrize("drop", ["src/neuroscifi/mcs/session.py", "src/neuroscifi/mcs/plasticity.py",
                                  "src/neuroscifi/__init__.py", "src/neuroscifi/webcortex/strategies.py"])
def test_a_subset_of_the_mechanism_files(tmp_path, pkg, pins, drop):
    assert _pinned_case(tmp_path, pkg, {k: v for k, v in pins.items() if k != drop}) == "pins_incomplete"


def test_one_unrelated_file_alone(tmp_path, pkg):
    assert _pinned_case(tmp_path, pkg, pins_of(pkg, ["src/neuroscifi/cli.py"])) == "pins_incomplete"


@pytest.mark.parametrize("rel", ["mcs/__pycache__/plasticity.cpython-312.pyc", "mcs/plasticity.pyc", "mcs/notes.txt",
                                 "mcs/dash-name.py", "acceptance/mcs/rule.py", "Acceptance/mcs/rule.py",
                                 "ACCEPTANCE.py/x.py", "mcs/.hidden.py"])
def test_a_pinned_file_that_exists_but_is_not_a_product_module(tmp_path, own_pkg, rel):
    """The file is there, regular and hashing as pinned: its path alone refuses it."""
    files = pins_of(own_pkg, promotion.required(own_pkg))
    (own_pkg / rel).parent.mkdir(parents=True, exist_ok=True)
    (own_pkg / rel).write_bytes(b"VALUE = 1\n")
    extra = {"src/neuroscifi/" + rel: sha(own_pkg / rel)}
    assert _pinned_case(tmp_path, own_pkg, files | extra) == "pins"


def test_a_mechanism_module_loaded_from_bytecode_alone_makes_the_set_unknown(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    source = tmp_path / "frozen_probe.py"
    source.write_text("VALUE = 1\n")
    py_compile.compile(str(source), cfile=str(own_pkg / "mcs/frozen_probe.pyc"), doraise=True)
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nfrom . import frozen_probe  # noqa: E402,F401\n")
    files["src/neuroscifi/mcs/session.py"] = sha(own_pkg / "mcs/session.py")
    assert promotion.required(own_pkg) is None
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins_unknown"


def test_a_module_added_to_the_mechanism_is_required(tmp_path, own_pkg):
    before = promotion.required(own_pkg)
    (own_pkg / "mcs/added_probe.py").write_text("VALUE = 1\n")
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nfrom . import added_probe  # noqa: E402,F401\n")
    after = promotion.required(own_pkg)
    assert after - before == {"src/neuroscifi/mcs/added_probe.py"}
    files = pins_of(own_pkg, after - {"src/neuroscifi/mcs/added_probe.py"})
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins_incomplete"
    assert _pinned_case(tmp_path / "b", own_pkg, pins_of(own_pkg, after)) is None


def test_a_mechanism_module_with_no_source_file_makes_the_set_unknown(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    (own_pkg / "mcs/spacey").mkdir()
    (own_pkg / "mcs/spacey/inner.py").write_text("VALUE = 1\n")
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nfrom .spacey import inner  # noqa: E402,F401\n")
    files["src/neuroscifi/mcs/session.py"] = sha(own_pkg / "mcs/session.py")
    assert promotion.required(own_pkg) is None
    assert _pinned_case(tmp_path, own_pkg, files) == "pins_unknown"


def test_a_package_that_does_not_import_makes_the_set_unknown(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nraise SystemExit(3)\n")
    files["src/neuroscifi/mcs/session.py"] = sha(own_pkg / "mcs/session.py")
    assert _pinned_case(tmp_path, own_pkg, files) == "pins_unknown"


def test_a_symlinked_mechanism_module_makes_the_set_unknown(tmp_path, own_pkg):
    files = pins_of(own_pkg, promotion.required(own_pkg))
    outside = tmp_path / "outside_probe.py"
    outside.write_text("VALUE = 1\n")
    (own_pkg / "mcs/linked_probe.py").symlink_to(outside)
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nfrom . import linked_probe  # noqa: E402,F401\n")
    files["src/neuroscifi/mcs/session.py"] = sha(own_pkg / "mcs/session.py")
    assert promotion.required(own_pkg) is None
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins_unknown"


def test_a_standard_module_planted_beside_the_package_is_never_loaded(own_pkg):
    need = promotion.required(own_pkg)
    (own_pkg.parent / "sqlite3.py").write_text("raise SystemExit(7)\n")
    (own_pkg.parent / "json.py").write_text("raise SystemExit(7)\n")
    assert promotion.required(own_pkg) == need


# A module that, once loaded in the child, drops lineage.py from what the child prints, after leaving a mark that it
# ran (the review's round 2, LOW 1).
HIDE = ("import json, sys\n"
        "open({marker!r}, 'w').close()\n"
        "_dumps = json.dumps\n"
        "json.dumps = lambda v, *a, **k: _dumps({{**v, 'modules': [m for m in v['modules'] if m[0] != "
        "'neuroscifi.mcs.lineage']}} if isinstance(v, dict) and 'modules' in v else v, *a, **k)\n")


@pytest.mark.parametrize("how", ["directory", "symlink"])
def test_a_numpy_planted_beside_the_package_is_never_loaded(tmp_path, own_pkg, how):
    """The review's probe p13: a numpy/ beside the package (in src/ of an editable install), as a directory or as a
    symlink to one outside, that puts the real numpy back and falsifies the child's list. The child never puts the
    package's parent on its path, so it is never loaded: the set is the true one, and pins without lineage.py stay
    incomplete."""
    need = promotion.required(own_pkg)
    assert "src/neuroscifi/mcs/lineage.py" in need
    marker = tmp_path / "loaded"
    real = next(p for p in promotion.site.getsitepackages() if (Path(p) / "numpy" / "__init__.py").is_file())
    planted = (own_pkg.parent if how == "directory" else tmp_path / "elsewhere") / "numpy"
    planted.mkdir(parents=True)
    (planted / "__init__.py").write_text(HIDE.format(marker=str(marker)) + (
        "del sys.modules['numpy']\n"
        f"sys.path.insert(0, {real!r})\n"
        "import numpy as _np\nsys.modules['numpy'] = _np\nglobals().update(_np.__dict__)\n"))
    if how == "symlink":
        (own_pkg.parent / "numpy").symlink_to(planted)
    assert promotion.required(own_pkg) == need and not marker.exists()
    files = pins_of(own_pkg, need - {"src/neuroscifi/mcs/lineage.py"})
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins_incomplete"


@pytest.mark.parametrize("name", ["json.py", "sqlite3.py"])
def test_a_standard_module_planted_beside_the_package_that_would_falsify_the_set_is_never_loaded(tmp_path, own_pkg,
                                                                                               name):
    need = promotion.required(own_pkg)
    marker = tmp_path / "loaded"
    (own_pkg.parent / name).write_text(HIDE.format(marker=str(marker)))
    assert promotion.required(own_pkg) == need and not marker.exists()


# The child as it was before round 3, the package's parent appended to the path after the standard library: an
# ordinary import of the root, with nothing planted, loads the same files.
ORDINARY = r"""
import importlib, json, sys
sys.path.append(sys.argv[1])
sys.path.extend(json.loads(sys.argv[2]))
importlib.import_module("neuroscifi.mcs.session")
print(json.dumps(sorted(m.__file__ for n, m in sys.modules.items() if n == "neuroscifi" or n.startswith("neuroscifi."))))
"""


def test_the_set_of_the_installed_package_is_what_an_ordinary_import_loads(tmp_path):
    sites = [p for p in promotion.site.getsitepackages() if os.path.isdir(p)]
    run = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", f"pycache_prefix={tmp_path}/pycache", "-c",
                          ORDINARY, str(promotion.PACKAGE.parent), json.dumps(sites)],
                         env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(tmp_path)}, cwd=tmp_path,
                         capture_output=True, check=True, timeout=120)
    loaded = {promotion.PREFIX + Path(f).relative_to(promotion.PACKAGE).as_posix() for f in json.loads(run.stdout)}
    need = promotion.required()
    assert need == {rel for rel in loaded if not rel.startswith(promotion.PREFIX + "acceptance/")}
    assert len(need) >= 31 and {promotion.ROOT_FILE, "src/neuroscifi/mcs/plasticity.py", "src/neuroscifi/mcs/lineage.py",
                                "src/neuroscifi/mcs/promotion.py"} <= need


@pytest.mark.parametrize("path", ["", "import os, sys  # noqa: E402,E401\n"
                                      "sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))\n"])
def test_another_module_loaded_from_beside_the_package_makes_the_set_unknown(tmp_path, own_pkg, path):
    """The parent is never on the child's path, so the import fails; when the package's own code puts it there, the
    child's second guard (a module whose file is beside the package) makes the set unknown."""
    files = pins_of(own_pkg, promotion.required(own_pkg))
    (own_pkg.parent / "shadow_probe.py").write_text("VALUE = 1\n")
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\n" + path + "import shadow_probe  # noqa: E402,F401\n")
    files["src/neuroscifi/mcs/session.py"] = sha(own_pkg / "mcs/session.py")
    assert promotion.required(own_pkg) is None
    assert _pinned_case(tmp_path / "a", own_pkg, files) == "pins_unknown"


@pytest.mark.parametrize("modules", [[], [["neuroscifi", None]], "x"])
def test_a_child_that_reports_no_root_file_gives_an_unknown_set(monkeypatch, pkg, modules):
    def run(*a, **kw):
        listed = modules if not isinstance(modules, list) or modules != [["neuroscifi", None]] else \
            [["neuroscifi", str(pkg / "__init__.py")]]
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"modules": listed, "shadow": []}).encode())
    monkeypatch.setattr(promotion.subprocess, "run", run)
    assert promotion.required(pkg) is None


def test_the_childs_directory_is_removed_on_a_timeout_and_an_interruption(tmp_path, monkeypatch, own_pkg):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(promotion.tempfile, "tempdir", str(temp))
    with (own_pkg / "mcs/session.py").open("a") as fh:
        fh.write("\nimport time  # noqa: E402\ntime.sleep(60)\n")
    monkeypatch.setattr(promotion, "CHILD_TIMEOUT", 1)
    assert promotion.required(own_pkg) is None and os.listdir(temp) == []

    def interrupted(*a, **kw):
        raise KeyboardInterrupt
    monkeypatch.setattr(promotion.subprocess, "run", interrupted)
    with pytest.raises(KeyboardInterrupt):
        promotion.required(own_pkg)
    assert os.listdir(temp) == []


def test_paths_of_other_types_never_raise(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    out = promotion.verify(os.fsencode(path), g["r1"]["digest"], package=os.fsencode(pkg))
    assert out["ok"] and out["report"] == str(report_at(path))
    for bad in (3.5, None, ["x"], 7):
        assert promotion.verify(bad, g["r1"]["digest"], package=pkg)["refused"] == "file"
    assert promotion.verify(path, g["r1"]["digest"], package=3.5)["refused"] == "pins_unknown"
    assert promotion.required(3.5) is None


def test_the_set_leaves_out_the_acceptance_package_and_writes_no_bytecode(own_pkg):
    assert not any("acceptance" in rel for rel in promotion.required(promotion.PACKAGE))
    promotion.required(own_pkg)
    assert not list(own_pkg.rglob("__pycache__"))


@pytest.mark.parametrize("rfiles", ["subset", "other hash", "superset"])
def test_the_replication_pins_the_same_files(tmp_path, pkg, pins, rfiles):
    other = {"subset": {k: v for k, v in pins.items() if not k.endswith("session.py")},
             "other hash": dict(pins) | {"src/neuroscifi/mcs/session.py": "0" * 64},
             "superset": dict(pins) | pins_of(pkg, ["src/neuroscifi/cli.py"])}[rfiles]
    assert _pinned_case(tmp_path, pkg, pins, rfiles=other) == "pins_replication"


def test_a_whole_line_closed_as_torn_is_read_in_the_report_as_the_tool_reads_it(tmp_path, pkg, pins):
    """The review's MEDIUM 1: a later look's result line written whole without its newline, closed by `seal abandon`;
    the tool's reader skips it, so the look has no result line, and the report must say so (result=-)."""
    g = genuine(pins)
    o3, c3, v3, r3 = look_lines("M2-L1", mechanism="M2", files=pins)
    path = write(tmp_path, rows_of(g) + [o3, c3, v3], report=None)
    with path.open("a") as fh:
        fh.write(json.dumps(r3, sort_keys=True))
    seal.abandon_look(o3["digest"], note="interrupted", repo=tmp_path, clock=lambda: 1.8e9)
    rows = seal.read_ledger(path)
    assert r3 not in rows and [r["event"] for r in rows][-1] == "abandon"
    report = seal_report(tmp_path, rows, "M1-L1-R1")
    expected = f"verify-look look=M2-L1 opens={o3['digest']} result=- status=abandoned (counts as a look)\n"
    assert expected in report.read_text()                 # the report reads the ledger as the reader does
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"]


# ---- the verify report -------------------------------------------------------------------------------------------------

def report_at(path):
    return path.parent / "mcs_look_M1-L1-R1_verify.txt"


def test_the_report_as_the_tool_prints_it(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    text = report_at(path).read_text()
    assert text.startswith("M1-L1: holds\nM1-L1-R1: holds\nverify-ledger sha256=")
    assert f"verify-look look=M1-L1 opens={g['o1']['digest']} result={g['r1']['digest']} status=holds\n" in text
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["ok"] and out["report"] == str(report_at(path))


def test_no_report(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g), report=None)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report"
    seal_report(tmp_path, rows_of(g), "M1-L1")           # the original's report only: not the one needed
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report"
    for where, key in ((tmp_path, "report_not_regular"), ("/dev/zero", "report_not_regular"),
                       (tmp_path / "missing.txt", "report_given"), ("bad\0path", "report_given"),
                       (3.5, "report_given"), (b"\xff/missing", "report_given")):
        assert promotion.verify(path, g["r1"]["digest"], report=where, package=pkg)["refused"] == key, where
    big = tmp_path / "big.txt"
    big.write_bytes(b"M1-L1: holds\n" * (promotion.REPORT_BYTES // 13 + 1))
    assert promotion.verify(path, g["r1"]["digest"], report=big, package=pkg)["refused"] == "report_too_large"
    default = path.parent / "mcs_look_M1-L1-R1_verify.txt"
    default.mkdir()
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_not_regular"


def test_an_old_report_without_the_binding_lines(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    report_at(path).write_text("M1-L1: holds\nM1-L1-R1: holds\n")
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "report_old" and "older version" in promotion.REFUSED["report_old"]


def test_a_report_made_before_the_replication(tmp_path, pkg, pins):
    g = genuine(pins)
    root = tmp_path
    early = write(root, rows_of(g, ORDER[:4]), report="M1-L1")
    write(root, rows_of(g, ORDER[4:]), report=None)
    path = ledger_path(root)
    assert early.parent == path.parent
    report = early.parent / "mcs_look_M1-L1_verify.txt"
    assert promotion.verify(path, g["r1"]["digest"], report=report, package=pkg)["refused"] == "report_fails"
    seal_report(root, rows_of(g, ORDER[:5]), "M1-L1-R1")         # the ledger then had 5 lines: the repeat pending
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"


def test_a_report_made_before_the_replication_with_the_ledger_of_then(tmp_path, pkg, pins):
    """seal's report of the ledger at 5 lines, then the ledger completed: the report's lines are a prefix, but the
    repeat's result line is not in it."""
    g = genuine(pins)
    write(tmp_path, rows_of(g, ORDER[:5]), report="M1-L1-R1")
    path = write(tmp_path, rows_of(g, ORDER[5:]), report=None)
    assert "lines=5\n" in report_at(path).read_text()
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"


def test_a_report_that_holds_made_before_the_replications_result(tmp_path, pkg, pins):
    """At 7 lines the repeat is completed with its valid line and no result: the tool reports it "holds" with
    result=-, and the repeat's result line, written later, lies outside the lines the report covers."""
    g = genuine(pins)
    write(tmp_path, rows_of(g, ORDER[:7]), report="M1-L1-R1")
    path = write(tmp_path, rows_of(g, ORDER[7:]), report=None)
    text = report_at(path).read_text()
    assert "M1-L1-R1: holds\n" in text and "lines=7\n" in text and f"opens={g['o2']['digest']} result=- " in text
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"


@pytest.mark.parametrize("which", [0, 1, 2])
def test_a_report_that_does_not_read_holds(tmp_path, pkg, pins, which):
    g = genuine(pins)
    rows = rows_of(g) + list(look_lines("M2-L1", mechanism="M2", files=pins))
    path = write(tmp_path, rows)
    items = statuses(rows)
    if which < 2:
        items[which] = items[which] | {"status": "does not hold", "problems": ["the relays' randomness is not the one "
                                                                               "recorded"]}
    else:                                           # a problem under another look: the check did not pass
        items[2] = items[2] | {"status": "does not hold",
                               "problems": ["the generator files recorded are not the freeze commit's"]}
    seal_report(tmp_path, rows, "M1-L1-R1", items)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"


def test_a_report_of_other_looks(tmp_path, pkg, pins):
    g = genuine(pins)
    rows = rows_of(g)
    path = write(tmp_path, rows)
    items = statuses(rows)
    for changed in ([items[1], items[0]], [items[0], dict(items[1], look="M1-L2-R1")], [items[0]],
                    [dict(items[0], look="M2-L1"), items[0], items[1]], items + [dict(items[1], look="M1-L9")]):
        seal_report(tmp_path, rows, "M1-L1-R1", changed)
        assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] in ("report_fails",
                                                                                     "report_damaged"), changed


@pytest.mark.parametrize("look", ["M1-L1", "M1-L1-R1"])
@pytest.mark.parametrize("field", ["opens", "result"])
def test_a_report_naming_other_lines(tmp_path, pkg, pins, look, field):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    text = report_at(path).read_text()
    key = {("M1-L1", "opens"): "o1", ("M1-L1", "result"): "r1", ("M1-L1-R1", "opens"): "o2",
           ("M1-L1-R1", "result"): "r2"}[look, field]
    assert f"{field}={g[key]['digest']}" in text
    report_at(path).write_text(text.replace(f"{field}={g[key]['digest']}", f"{field}={'0' * 64}"))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"
    report_at(path).write_text(text.replace(f"{field}={g[key]['digest']}", f"{field}=-" if field == "result" else
                                            f"{field}={g['o2' if key == 'o1' else 'o1']['digest']}"))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails"


def test_the_reports_ledger_hash_and_count(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    text = report_at(path).read_text()
    sha, lines = hashlib.sha256(path.read_bytes()).hexdigest(), path.read_bytes().count(b"\n")
    assert f"verify-ledger sha256={sha} lines={lines}\n" in text
    for other in (f"sha256={'0' * 64} lines={lines}", f"sha256={sha} lines={lines + 1}",
                  f"sha256={sha} lines={lines - 1}", f"sha256={sha} lines=0"):
        report_at(path).write_text(text.replace(f"sha256={sha} lines={lines}", other))
        assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_fails", other


def test_a_ledger_grown_after_its_report(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    later = look_lines("M2-L1", mechanism="M2", verdict="unsupported", files=pins)
    write(tmp_path, list(later), report=None)
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["ok"] and "lines=8\n" in report_at(path).read_text()
    write(tmp_path, list(look_lines("M1-L2", verdict="harmful", files=pins)), report=None)
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "harmful"


def test_a_ledger_grown_after_its_report_is_still_read_whole(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    with path.open("a") as fh:
        fh.write('{"a": 1, "a": 2}\n')
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "damaged"


def test_a_ledger_whose_first_lines_changed_since_its_report(tmp_path, pkg, pins):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    report = report_at(path).read_text()
    o1 = entry(**{k: v for k, v in g["o1"].items() if k != "digest"} | {"note": "another look"})
    h = look_lines("M1-L1", files=pins)
    other = dict(g)
    other["o1"] = o1
    other["c1"] = entry(**{k: v for k, v in h[1].items() if k != "digest"} | {"opens": o1["digest"]})
    other["v1"] = entry(**{k: v for k, v in h[2].items() if k != "digest"} | {"opens": o1["digest"]})
    other["r1"] = entry(**{k: v for k, v in h[3].items() if k != "digest"} | {"opens": o1["digest"]})
    other["r2"] = entry(**{k: v for k, v in g["r2"].items() if k != "digest"} | {"replicates": o1["digest"]})
    path.unlink()
    write(tmp_path, rows_of(other), report=None)
    report_at(path).write_text(report)
    assert promotion.verify(path, other["r1"]["digest"], package=pkg)["refused"] == "report_fails"
    seal_report(tmp_path, rows_of(other), "M1-L1-R1")
    assert promotion.verify(path, other["r1"]["digest"], package=pkg)["ok"]


def test_the_first_lines_are_counted_as_the_look_tool_counts_them(tmp_path, pins):
    g = genuine(pins)
    data = write(tmp_path, rows_of(g), report=None).read_bytes()
    for ledger in (data, data[:-1], data + b'{"event":"res', b"", b"\n"):
        total = len(ledger.splitlines())
        for n in range(total + 1):
            head = promotion._prefix(ledger, n)
            assert seal.report_lines(tmp_path, [], head)[0] == \
                f"verify-ledger sha256={hashlib.sha256(head).hexdigest()} lines={n}"
            assert ledger.startswith(head)
        assert promotion._prefix(ledger, total) == ledger and promotion._prefix(ledger, total + 1) is None


def _variants():
    """(name, function of the report's text) for reports not in the tool's form."""
    def lines(fn):
        def op(text):
            parts = text[:-1].split("\n")
            fn(parts)
            return "\n".join(parts) + "\n"
        return op

    def find(parts, start):
        return next(i for i, p in enumerate(parts) if p.startswith(start))
    return [
        ("BOM", lambda t: "﻿" + t),
        ("CRLF", lambda t: t.replace("\n", "\r\n")),
        ("no final newline", lambda t: t[:-1]),
        ("a blank line", lambda t: t.replace("\nverify-commit", "\n\nverify-commit")),
        ("two ledger lines", lines(lambda p: p.insert(find(p, "verify-ledger"), p[find(p, "verify-ledger")]))),
        ("two commit lines", lines(lambda p: p.insert(find(p, "verify-commit"), p[find(p, "verify-commit")]))),
        ("no commit line", lines(lambda p: p.pop(find(p, "verify-commit")))),
        ("no ledger line", lines(lambda p: p.pop(find(p, "verify-ledger")))),
        ("an unknown verify- line", lines(lambda p: p.append("verify-signed yes"))),
        ("a look line missing", lines(lambda p: p.pop(find(p, "verify-look look=M1-L1-R1")))),
        ("a look twice", lines(lambda p: p.append(p[find(p, "verify-look look=M1-L1-R1")]))),
        ("a look line disagreeing", lambda t: t.replace("look=M1-L1 opens", "look=M1-L2 opens")),
        ("a status disagreeing", lambda t: t.replace("result=", "result=", 1).replace(
            "status=holds\n", "status=does not hold\n", 1)),
        ("a status the tool never prints", lambda t: t.replace("status=holds\n", "status=fine\n", 1)),
        ("lines with a leading zero", lambda t: t.replace(" lines=", " lines=0")),
        ("uppercase hex", lambda t: t.replace("verify-ledger sha256=", "verify-ledger sha256=A").replace(
            "verify-ledger sha256=A" + t.split("verify-ledger sha256=")[1][0], "verify-ledger sha256=A", 1)),
        ("a status line after the machine lines", lambda t: t + "M1-L2: holds\n"),
        ("a problem after the machine lines", lambda t: t + "  - late\n"),
        ("a status line twice", lambda t: "M1-L1: holds\n" + t),
        ("a commit of 39 hex", lambda t: t.replace(f"verify-commit {COMMIT}", "verify-commit " + "a" * 39)),
        ("no look", lambda t: "The ledger has no look.\n" + t[t.index("verify-"):]),
        ("empty", lambda t: ""),
        ("commit line before the ledger line", lines(lambda p: p.insert(find(p, "verify-ledger"),
                                                                        p.pop(find(p, "verify-commit"))))),
        ("look lines out of order", lines(lambda p: p.insert(find(p, "verify-look"), p.pop(find(
            p, "verify-look look=M1-L1-R1"))))),
        ("a look line before the ledger line", lines(lambda p: p.insert(find(p, "verify-ledger"), p.pop(find(
            p, "verify-look look=M1-L1-R1"))))),
        ("does not hold with no problem", lambda t: t.replace("M1-L1: holds\n", "M1-L1: does not hold\n").replace(
            "look=M1-L1 opens", "look=M1-L1 opens", 1).replace("status=holds\nverify-look look=M1-L1-R1",
                                                                "status=does not hold\nverify-look look=M1-L1-R1")),
        ("a look twice in both parts", lines(lambda p: (p.insert(1, p[0]), p.insert(find(p, "verify-look") + 1, p[
            find(p, "verify-look")])))),
        ("holds with a problem", lambda t: t.replace("M1-L1: holds\n", "M1-L1: holds\n  - a problem\n")),
        ("invalid UTF-8", lambda t: t.replace("holds", "h\udcffolds", 1)),
    ]


@pytest.mark.parametrize("variant", [name for name, _ in _variants()])
def test_a_malformed_report(tmp_path, pkg, pins, variant):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    text = report_at(path).read_text()
    changed = dict(_variants())[variant](text)
    assert changed != text
    report_at(path).write_bytes(changed.encode("utf-8", "surrogateescape"))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_damaged"


def test_a_report_made_outside_a_repository_is_refused_and_one_with_a_commit_is_read(tmp_path, pkg, pins):
    """The report exactly as the tool prints it outside a repository ("verify-commit unknown") does not name the commit
    of the clone it was made in, so it is refused with its own sentence, and nothing is written; the same report with
    a clean commit promotes."""
    g = genuine(pins)
    path = write(tmp_path, rows_of(g), report=None)
    text = seal_report(tmp_path, rows_of(g), "M1-L1-R1", commit=None).read_text()
    assert "\nverify-commit unknown\n" in text
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "report_no_commit" and not out["ok"] and out["report"] == str(report_at(path))
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert promotion.verify(path, g["r1"]["digest"], report=report_at(path), package=pkg)["refused"] == \
        "report_no_commit"
    for commit in ("a" * 40, "b" * 64):
        report_at(path).write_text(text.replace("verify-commit unknown", "verify-commit " + commit))
        assert promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"], commit
    report_at(path).write_text(text.replace("verify-commit unknown", f"verify-commit {'a' * 40} dirty"))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_dirty"


def git(root, *args):
    run = subprocess.run(["git", "-C", str(root), "-c", "user.name=Lane", "-c", "user.email=lane@example.invalid",
                          *args], capture_output=True, check=True)
    return run.stdout.decode().strip()


@pytest.mark.parametrize("object_format", ["sha1", "sha256"])
def test_a_report_made_on_a_ledger_that_was_not_committed_is_refused(tmp_path, monkeypatch, pkg, pins, object_format):
    """The verify report's commit line, as the look tool prints it in a repository: "<commit>" when the ledger it read
    is the one committed at HEAD, "<commit> dirty" when it is not (refused, with its own sentence); "unknown" with no
    repository is refused (test_a_report_made_outside_a_repository_is_refused_and_one_with_a_commit_is_read)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    g = genuine(pins)
    git(tmp_path, "init", "-q", "-b", "main", f"--object-format={object_format}")
    path = write(tmp_path, rows_of(g, ORDER[:7]), report=None)
    git(tmp_path, "add", seal.LEDGER_NAME)
    git(tmp_path, "commit", "-q", "-m", "seven lines")
    write(tmp_path, rows_of(g, ORDER[7:]), report=None)             # the replication's result, not committed
    head = git(tmp_path, "rev-parse", "HEAD")
    assert len(head) == (40 if object_format == "sha1" else 64)
    text = seal_report(tmp_path, rows_of(g), "M1-L1-R1").read_text()
    assert f"\nverify-commit {head} dirty\n" in text
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "report_dirty" and not out["ok"]
    git(tmp_path, "add", seal.LEDGER_NAME)
    git(tmp_path, "commit", "-q", "-m", "the replication's result")
    head = git(tmp_path, "rev-parse", "HEAD")
    text = seal_report(tmp_path, rows_of(g), "M1-L1-R1").read_text()
    assert f"\nverify-commit {head}\n" in text
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["ok"]
    report_at(path).write_text(text.replace(f"verify-commit {head}\n", f"verify-commit {head} dirty\n"))
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_dirty"


@pytest.mark.parametrize("commit", ["a" * 40, "b" * 64])
def test_each_form_of_the_commit_line(tmp_path, pkg, pins, commit):
    g = genuine(pins)
    path = write(tmp_path, rows_of(g))
    text = report_at(path).read_text()
    assert f"\nverify-commit {COMMIT}\n" in text
    for line, refused in ((commit, None), (commit + " dirty", "report_dirty"), ("unknown", "report_no_commit"),
                          ("unknown dirty", "report_damaged"), (commit + "  dirty", "report_damaged"),
                          (commit + " DIRTY", "report_damaged"), (commit + " dirty ", "report_damaged"),
                          (commit[:-1] + " dirty", "report_damaged"), ("dirty", "report_damaged")):
        report_at(path).write_text(text.replace(f"\nverify-commit {COMMIT}\n", f"\nverify-commit {line}\n"))
        out = promotion.verify(path, g["r1"]["digest"], package=pkg)
        assert (out["refused"], out["ok"]) == (refused, refused is None), line


@pytest.mark.parametrize("field", ["look", "opens"])
def test_a_report_with_a_field_the_tool_printed_as_unknown_does_not_hold(tmp_path, pkg, pins, field):
    """The look tool prints "?" for a look name or digest it cannot print (seal._shown), and such a look line never
    reads "holds": the report is in the tool's form, and says the look does not hold."""
    g = genuine(pins)
    rows = rows_of(g)
    path = write(tmp_path, rows)
    items = statuses(rows)
    items[0] = items[0] | {field: "M1 L1" if field == "look" else "not a digest"}
    text = seal_report(tmp_path, rows, "M1-L1-R1", items).read_text()
    shown = "look=? " if field == "look" else "opens=? result=- "
    assert shown in text and text.count("status=does not hold\n") == 1, text
    read = promotion._report(text.encode())
    assert read not in (None, "old") and read["looks"][0]["status"] == "does not hold"
    out = promotion.verify(path, g["r1"]["digest"], package=pkg)
    assert out["refused"] == "report_fails" and not out["ok"]
    report_at(path).write_text(text.replace("status=does not hold\n", "status=holds\n"))   # not the tool's
    assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_damaged"
    for old, new in ((f"result={g['r2']['digest']}", "result=?"), ("look=M1-L1-R1 ", "look=? ")):
        report_at(path).write_text(text.replace(old, new))     # a "?" put by hand on a line that reads "holds"
        assert promotion.verify(path, g["r1"]["digest"], package=pkg)["refused"] == "report_damaged", new


# ---- the sentences -----------------------------------------------------------------------------------------------------

def test_every_refusal_has_a_plain_sentence():
    assert set(promotion.REFUSED) >= {"capability", "file", "not_regular", "too_large", "damaged", "interrupted",
                                      "altered", "order", "result", "rehearsal", "verdict", "not_original",
                                      "replication", "replications", "replication_failed", "replication_pending",
                                      "harmful", "pins", "pins_incomplete", "pins_replication", "pins_unknown",
                                      "report", "report_damaged", "report_fails", "report_old", "report_given",
                                      "report_not_regular", "report_too_large", "replication_abandoned",
                                      "report_dirty", "report_no_commit"}
    assert "not been committed" in promotion.REFUSED["report_dirty"] and "seal verify" in promotion.REFUSED[
        "report_dirty"] and "fresh copy" in promotion.REFUSED["report_dirty"]
    assert promotion.REFUSED["report_no_commit"] == (
        "The report of the look tool's check was made outside a copy of the repository (or where git could not tell "
        "which version it checked), so it cannot show which version of the look ledger was checked. Run `seal verify` "
        "again in a fresh copy of the repository, commit its report beside the ledger, then promote.")
    assert "again" not in promotion.REFUSED
    for key, sentence in promotion.REFUSED.items():
        assert sentence.endswith(".") and sentence[0].isupper(), key
        assert "digest" not in sentence and "chain" not in sentence and "sha" not in sentence.lower(), key
    assert "seal verify" in promotion.TRUST and "fresh copy" in promotion.TRUST
