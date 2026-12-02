"""The feature-parity inventory (Project PRESENCE, work package 1A, hardened after the critics' findings F1 and the
re-check): docs/ui/feature-parity.json lists everything the console, Pocket, the phone setup page and the Presence
gallery let a person do, tell a person, hold a person to, or tell a person to do after a failure, as they were before
the redesign, and the live regions through which a screen reader is told what happened.

Two kinds of check keep it honest. The completeness checks fail when a page gains an element id, a live region, or a
server gains an address, that no row accounts for; every file a row cites is product code under src/neuroscifi/, and
what a row says the code writes (words, a limit's value, a scripted control's name) is checked against that file. The
parity gate compares the inventory with docs/ui/feature-parity.baseline.json, frozen from commit dc64085: it fails when
a row, a control (with or without an id), an address, a live region, the words of a disclosure or recovery sentence,
where focus goes after a failure, or the value of a limit leaves the record. One entry in `owner_approved_changes`
excuses exactly one such difference (a row, a field and, for controls, scripted controls, addresses and live regions,
the one item), and only when it cites a decision recorded in `owner_decisions`. Words, capability sentences and
control names that changed by the product's name only ("NeuroSF" where the baseline says "NeuroSciFi") pass without
an entry: allowed by the owner's identity directive of 2026-12-02. The gate is itself tested: each `test_gate_*`
breaks a copy of the inventory in one way and checks that the gate reports it. Pure Python; no browser and no server.

What this cannot prove (FEATURE_PARITY.md says so): that a control still works or is still visible. Each row's
`check` names the browser test that will exercise it; the final validation (work package 7A) fails while one is null."""
import ast
import copy
import datetime
import functools
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from neuroscifi.console import server as console_server
from neuroscifi.pocket import server as pocket_server
from neuroscifi.voice import http as voice_http

ROOT = Path(__file__).resolve().parents[2]
INVENTORY_FILE = ROOT / "docs" / "ui" / "feature-parity.json"
BASELINE_FILE = ROOT / "docs" / "ui" / "feature-parity.baseline.json"
INVENTORY = json.loads(INVENTORY_FILE.read_text())
BASELINE = json.loads(BASELINE_FILE.read_text())
MARKDOWN = (ROOT / "docs" / "ui" / "FEATURE_PARITY.md").read_text()
ROWS = INVENTORY["destinations"]
APPS = ("console", "pocket", "setup", "gallery")
AUTH = {"owner-loopback", "family", "none"}
PRIVACY = {"mic", "camera", "sensing", "network", "push", "memory-write", "forget"}
KINDS = {"destination", "disclosure", "limit", "recovery"}
WORDED = {"disclosure", "recovery"}   # kinds whose `words` are checked against the code and frozen
FIELDS = {"id", "app", "kind", "current", "label", "capability", "note", "controls", "scripted", "api", "auth", "privacy",
          "cli_only", "target", "check"}
EXTRA = {"destination": set(), "disclosure": {"words", "beside"}, "limit": {"value", "unit"},
         "recovery": {"words", "focus_after"}}
SRC = "src/neuroscifi/"
# The source folders of each app: its own web folder and the voice, Presence and made-things folders its pages load.
APP_SOURCES = {"console": ("console/web", "voice/web", "presence/web", "artifacts/web"),
               "pocket": ("pocket/web", "voice/web", "presence/web"), "setup": ("pocket/web",),
               "gallery": ("presence/web",)}
LIVE_FOLDERS = ("console/web", "pocket/web", "voice/web", "presence/web", "artifacts/web")
BRANCH_POINT = "dc64085"
# The baseline's own digest, pinned here too: regenerating the baseline means changing this line, in review.
BASELINE_DIGEST = "2e3ace9564432a6c490a73e56bbc994776930fb2fd3a5590c33092638c899a6d"
IDENTITY = "IDENTITY-2026-12-02"
FIRST_DAY = datetime.date(2026, 12, 2)     # no owner decision about the redesign predates the project
APPROVAL_KEYS = {"row", "field", "item", "reason", "decision", "approved_by_owner_on"}
APPROVABLE = {"capability", "words", "value", "control", "scripted", "api", "auth", "privacy", "removed", "focus",
              "announce"}
ITEMIZED = {"control", "scripted", "api", "announce"}   # these name the one item they excuse; the rest name none
PRODUCT_NAME = re.compile(r"\bNeuroSF\b")
NAME_ONLY = "changed by the product's name only: allowed by the owner's identity directive of 2026-12-02"
ID = re.compile(r'(?<![\w:-])id="([^"]+)"')
GROUP = re.compile(r"\([^()]*\)")          # one capture group of a route pattern: a path segment
PLACEHOLDER = re.compile(r"\{[^{}/]*\}")   # one {name} of an inventory address: the same segment
FILLED = re.compile(r"\$?\{[^{}]*\}")      # one {…} or ${…} of a name or words: filled in by the page
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIVE_HTML = re.compile(r'role="(?:status|alert)"|aria-live=')
LIVE_JS = re.compile(r"""role:\s*['"](?:status|alert)['"]|['"]aria-live['"]\s*:|\.ariaLive\s*=|"""
                     r"""setAttribute\(\s*['"]aria-live['"]|setAttribute\(\s*['"]role['"]\s*,\s*['"](?:status|alert)""")


def page_ids(app):
    return ID.findall((ROOT / INVENTORY["pages"][app]).read_text())


def addresses(apps):
    """Every inventory address of these apps, its {placeholders} reduced to {}."""
    return {PLACEHOLDER.sub("{}", a) for r in ROWS if r["app"] in apps for a in r["api"]}


def console_routes():
    """"METHOD /api/path" of every console route, its capture groups reduced to {}, and every console voice op."""
    routes = {f"{method} " + GROUP.sub("{}", pattern.pattern.removeprefix("^").removesuffix("$"))
              for method, pattern, _ in console_server.ROUTES}
    routes |= {f"GET /api/voice/{op}" for op in voice_http.CONSOLE_GET}
    routes |= {f"POST /api/voice/{op}" for op in voice_http.CONSOLE_POST}
    return routes


def pocket_routes():
    """Every route the Pocket bridge accepts (pocket/server.py do_POST): all POST /api/<name>."""
    names = pocket_server.ROUTES | pocket_server.RESEARCH | voice_http.POCKET_ROUTES | {"presence", pocket_server.PUSH}
    return {f"POST /api/{name}" for name in names}


# ---- what the product code says ----------------------------------------------------------------------------------
JOIN_NAME = re.compile(r"""["'`]\s*\+\s*([A-Za-z_$][\w.$()?]*)\s*\+\s*["'`]""")   # "a "+name+" b" -> a ${name} b
JOIN = re.compile(r"""["'`]\s*\+\s*["'`]""")                                    # "a " + "b"    -> a b


def product_file(path):
    """A file of the product itself: under src/neuroscifi/ and there. Never a document, a test or generated text."""
    return isinstance(path, str) and path.startswith(SRC) and ".." not in Path(path).parts and (ROOT / path).is_file()


def app_source(path, row):
    """A source file of the row's app (its web folders) or the file the row itself cites."""
    return product_file(path) and (path == row["current"]["file"]
                                   or any(path.startswith(f"{SRC}{folder}/") for folder in APP_SOURCES[row["app"]]))


@functools.cache
def said(path):
    """The text of a page or script as a person reads it: an HTML file without its tags, a script with its string
    pieces joined ("a" + "b", "a "+x+" b" as "a ${x} b") and its escaped quotes plain; white space collapsed."""
    text = (ROOT / path).read_text()
    if path.endswith(".html"):
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    else:
        text = re.sub(r"""\\(['"])""", r"\1", JOIN.sub("", JOIN_NAME.sub(r"${\1}", text)))
    return " ".join(text.split())


@functools.cache
def written(path):
    """The file as written (attributes included), entities decoded and white space collapsed."""
    return " ".join(html.unescape((ROOT / path).read_text()).split())


def fixed(name):
    """The fixed pieces of a name: what is left between the parts the page fills in."""
    return [piece.strip() for piece in FILLED.split(name) if piece.strip()]


def words_of(text):
    return set(re.findall(r"[^\W_]+", FILLED.sub(" ", text).casefold()))


def holds(text, piece):
    """`piece` is in `text` as written, not as the inside of a longer word ("Play" is not in "Display")."""
    left = r"(?<!\w)" if piece[0].isalnum() else ""
    right = r"(?!\w)" if piece[-1].isalnum() else ""
    return re.search(left + re.escape(piece) + right, text) is not None


def scripted_pairs(row):
    return {(s["role"], s["name"]) for s in row["scripted"]}


def scripted_problems(rows):
    """Each scripted control is built by the code: its name's fixed text is written in its file (`in`), or, where the
    code puts the name together, every word of it is in `parts`, pieces of that file. A name that is all filled in by
    the page, or a key the browser itself answers, has `parts` that are the code that builds or handles it."""
    problems = []
    for r in rows:
        for s in r["scripted"]:
            what = f"{r['id']}: the {s['role']} '{s['name']}'"
            where = s.get("in")
            if not app_source(where, r):
                problems.append(f"{what}: 'in' {where!r} is not a source file of the {r['app']} app under {SRC}")
                continue
            texts = (said(where), written(where))
            pieces = fixed(s["name"])
            whole = bool(pieces) and all(any(holds(t, p) for t in texts) for p in pieces)
            parts = s.get("parts")
            if parts is None:
                if not whole:
                    problems.append(f"{what} is not built by {where}: it never writes "
                                    + " … ".join(f"“{p}”" for p in pieces or [s["name"]]))
                continue
            if whole:
                problems.append(f"{what} is written whole in {where}, so it lists no parts")
                continue
            if not isinstance(parts, list) or not parts or not all(isinstance(p, str) and p.strip() for p in parts):
                problems.append(f"{what}: parts must be a list of pieces of {where}")
                continue
            for part in parts:
                if not any(part.casefold() in t.casefold() for t in texts):
                    problems.append(f"{what}: {where} has no piece “{part}”")
            missing = set() if s["role"] == "key" else words_of(s["name"]) - words_of(" ".join(parts))
            if missing:
                problems.append(f"{what}: no part of {where} gives the words {sorted(missing)}")
    return problems


def live_units(path):
    """The live regions of a source file: each HTML tag, or each script line, that makes an element aria-live or
    role status or alert (script comments aside)."""
    text = (ROOT / path).read_text()
    if path.endswith(".html"):
        return [tag for tag in re.findall(r"<[a-zA-Z][^>]*>", text) if LIVE_HTML.search(tag)]
    return [line for line in text.splitlines() if not line.strip().startswith("//") and LIVE_JS.search(line)]


def live_files():
    return sorted(str(p.relative_to(ROOT)) for folder in LIVE_FOLDERS for p in (ROOT / SRC / folder).iterdir()
                  if p.suffix in (".html", ".js", ".mjs"))


def names_control(app, ref, rows):
    """`ref` is {id} of an element on the app's page, or {role, name} of a control a row of the app records."""
    if not isinstance(ref, dict):
        return False
    if set(ref) == {"id"}:
        return ref["id"] in page_ids(app)
    if set(ref) == {"role", "name"}:
        return (ref["role"], ref["name"]) in {p for x in rows if x["app"] == app for p in scripted_pairs(x)}
    return False


# ---- the frozen baseline --------------------------------------------------------------------------------------------
def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def seal(baseline):
    """The digest of a baseline's content, everything but its own `digest` field."""
    body = {k: v for k, v in baseline.items() if k != "digest"}
    return digest(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def baseline_row(r):
    out = {"id": r["id"], "app": r["app"], "kind": r["kind"], "capability_sha256": digest(r["capability"]),
           "controls": sorted(r["controls"]), "scripted": sorted([s["role"], s["name"]] for s in r["scripted"]),
           "api": sorted(r["api"]), "auth": r["auth"], "privacy": sorted(r["privacy"]),
           "announces": sorted({a["region"] for a in r.get("announces", [])})}
    if r["kind"] in WORDED:
        out["words_sha256"] = digest(r.get("words") or "")
    if r["kind"] == "recovery":
        out["focus_after"] = r.get("focus_after")
    if r["kind"] == "limit":
        out["value"], out["unit"] = r.get("value"), r.get("unit")
    return out


def baseline_from(inventory):
    """The baseline record of an inventory: written once, from the branch point, by write_baseline() below."""
    baseline = {
        "about": ("Frozen record of docs/ui/feature-parity.json as it describes the product at commit "
                  f"{BRANCH_POINT} ('frozen_from'), the code Project PRESENCE starts from. Written by baseline_from() "
                  "in tests/console/test_feature_parity_inventory.py; never regenerated to make a test pass. 'digest' "
                  "seals this file's content and is pinned in that test, so a new baseline shows in review."),
        "frozen_from": BRANCH_POINT,
        "rows": [baseline_row(r) for r in inventory["destinations"]],
        "structural_ids": {app: sorted(ids) for app, ids in inventory["structural_ids"].items()},
    }
    baseline["digest"] = seal(baseline)
    return baseline


def write_baseline():   # pragma: no cover - run by hand, once, while src/ is the code at the branch point
    BASELINE_FILE.write_text(json.dumps(baseline_from(INVENTORY), indent=1, ensure_ascii=False) + "\n")


# ---- the parity gate ------------------------------------------------------------------------------------------------
def real_day(value):
    """A real date (YYYY-MM-DD), not before the project's first day and not in the future."""
    try:
        day = datetime.date.fromisoformat(value) if isinstance(value, str) and DATE.match(value) else None
    except ValueError:
        day = None
    return day is not None and FIRST_DAY <= day <= datetime.date.today()


def items_of(b, field):
    return {"control": b["controls"], "scripted": [name for _, name in b["scripted"]], "api": b["api"],
            "announce": b.get("announces", [])}[field]


def approval_problems(inventory, baseline):
    """An owner approval names one baseline row, one field, the one item it excuses (or none, for a change of a whole
    sentence or value), a reason, a recorded owner decision and the day the owner approved; anything less is refused."""
    known = {b["id"]: b for b in baseline["rows"]}
    decisions = {x.get("id") for x in inventory.get("owner_decisions", []) if isinstance(x, dict)}
    problems = []
    for n, entry in enumerate(inventory.get("owner_approved_changes", [])):
        if not isinstance(entry, dict) or set(entry) != APPROVAL_KEYS:
            problems.append(f"owner_approved_changes entry {n}: needs exactly row, field, item, reason, decision and "
                            "approved_by_owner_on.")
            continue
        what = f"owner_approved_changes entry {n} ({entry['row']}, {entry['field']}, {entry['item']})"
        b = known.get(entry["row"])
        if b is None:
            problems.append(f"{what}: no baseline row has this id.")
        field, item = entry["field"], entry["item"]
        if field not in APPROVABLE:
            problems.append(f"{what}: field must be one of {sorted(APPROVABLE)}.")
        elif field in ITEMIZED:
            if not isinstance(item, str) or not item:
                problems.append(f"{what}: a {field} approval names the one {field} it excuses in 'item'.")
            elif b is not None and item not in items_of(b, field):
                problems.append(f"{what}: the baseline row has no {field} {item!r}.")
        elif item is not None:
            problems.append(f"{what}: 'item' is null for a change of the whole {field}.")
        if not isinstance(entry["reason"], str) or not entry["reason"].strip():
            problems.append(f"{what}: the reason is empty, so the approval does not count.")
        if entry["decision"] not in decisions:
            problems.append(f"{what}: decision {entry['decision']!r} is not in owner_decisions, so the approval does "
                            "not count.")
        if not real_day(entry["approved_by_owner_on"]):
            problems.append(f"{what}: approved_by_owner_on is not a real date (YYYY-MM-DD) from {FIRST_DAY} to today, "
                            "so the approval does not count.")
    return problems


def excused(inventory, baseline):
    """(row, field, item) of each complete, valid owner approval: the one difference each lets through."""
    out = set()
    for entry in inventory.get("owner_approved_changes", []):
        if isinstance(entry, dict) and not approval_problems({**inventory, "owner_approved_changes": [entry]}, baseline):
            out.add((entry["row"], entry["field"], entry["item"]))
    return out


def by_name(text):
    """The text with the product's short name put back to the official one ("NeuroSF" -> "NeuroSciFi")."""
    return PRODUCT_NAME.sub("NeuroSciFi", text)


def compare(inventory, baseline):
    """Everything the baseline holds that the inventory lost without the owner's approval, one plain sentence each,
    and the ids of rows that differ from the baseline by the product's name only."""
    rows = {r["id"]: r for r in inventory["destinations"]}
    approved = excused(inventory, baseline)
    problems, name_only = [], set()

    def differs(rid, text, frozen):
        if digest(text) == frozen:
            return False
        if digest(by_name(text)) == frozen:
            name_only.add(rid)
            return False
        return True

    for b in baseline["rows"]:
        rid = b["id"]

        def unexcused(field, item=None, rid=rid):
            return (rid, field, item) not in approved

        r = rows.get(rid)
        if r is None:
            if unexcused("removed"):
                problems.append(f"{rid}: the row is gone from feature-parity.json, so what it records is no longer kept.")
            continue
        now = baseline_row(r)
        if now["kind"] != b["kind"]:
            problems.append(f"{rid}: its kind changed from {b['kind']} to {now['kind']}.")
        if now["app"] != b["app"]:
            problems.append(f"{rid}: it moved from {b['app']} to {now['app']}.")
        if differs(rid, r["capability"], b["capability_sha256"]) and unexcused("capability"):
            problems.append(f"{rid}: its capability sentence changed by more than the product's name, so what a person "
                            "could do may be lost.")
        if now["auth"] != b["auth"] and unexcused("auth"):
            problems.append(f"{rid}: who may use it changed from {b['auth']} to {now['auth']}.")
        if now["privacy"] != b["privacy"] and unexcused("privacy"):
            problems.append(f"{rid}: its privacy tags changed from {b['privacy']} to {now['privacy']}.")
        if "words_sha256" in b and differs(rid, r.get("words") or "", b["words_sha256"]) and unexcused("words"):
            problems.append(f"{rid}: the words a person is told changed by more than the product's name (only a change "
                            f"{NAME_ONLY}).")
        if "value" in b and (now.get("value"), now.get("unit")) != (b["value"], b["unit"]) and unexcused("value"):
            problems.append(f"{rid}: the limit changed from {b['value']} {b['unit']} to "
                            f"{now.get('value')} {now.get('unit')}.")
        if "focus_after" in b and now.get("focus_after") != b["focus_after"] and unexcused("focus"):
            problems.append(f"{rid}: where focus goes after the failure changed from {b['focus_after']} to "
                            f"{now.get('focus_after')}.")
        controls = set(now["controls"])
        for control in b["controls"]:
            if control in controls:
                continue
            if control in {by_name(c) for c in controls}:
                name_only.add(rid)
            elif unexcused("control", control):
                problems.append(f"{rid}: the control {control} is gone from the row.")
        pairs = {tuple(p) for p in now["scripted"]}
        for role, name in sorted({tuple(p) for p in b["scripted"]} - pairs):
            if (role, name) in {(x, by_name(y)) for x, y in pairs}:
                name_only.add(rid)
            elif unexcused("scripted", name):
                problems.append(f"{rid}: the {role} '{name}' that the page builds is gone from the row.")
        for address in sorted(set(b["api"]) - set(now["api"])):
            if unexcused("api", address):
                problems.append(f"{rid}: it no longer uses the address {address}.")
        for region in sorted(set(b.get("announces", [])) - set(now["announces"])):
            if unexcused("announce", region):
                problems.append(f"{rid}: the live region {region} that tells a screen reader what happened is gone.")
    for b in baseline["rows"]:
        for control in b["controls"]:
            if control in inventory["structural_ids"].get(b["app"], []) and (b["id"], "control", control) not in approved:
                problems.append(f"{b['id']}: its control {control} is now listed as structure, so nothing checks it.")
    for r in inventory["destinations"]:
        if r["kind"] != "disclosure":
            continue
        for control in r["controls"]:
            if control in inventory["structural_ids"].get(r["app"], []):
                problems.append(f"{r['id']}: the disclosure {control} is listed as structure, so its words could vanish.")
        if not r.get("beside"):
            problems.append(f"{r['id']}: the disclosure names no control it must stay beside.")
    return problems, name_only


def parity_problems(inventory, baseline):
    return compare(inventory, baseline)[0]


# ---- the record is complete and well formed -------------------------------------------------------------------------
def test_rows_are_complete_and_well_formed():
    assert ROWS, "the inventory has no rows"
    assert set(INVENTORY["pages"]) == set(APPS)
    roles = set(INVENTORY["vocabulary"]["role"])
    seen = set()
    for r in ROWS:
        where = r.get("id", r)
        kind = r.get("kind")
        assert kind in KINDS, f"{where}: kind {kind!r} is not one of {sorted(KINDS)}"
        fields = FIELDS | EXTRA[kind]
        assert set(r) - {"announces"} == fields, f"{where}: fields {sorted((set(r) - {'announces'}) ^ fields)} missing " \
                                                 "or unknown"
        assert r["id"] not in seen, f"{where}: id used twice"
        seen.add(r["id"])
        assert r["app"] in APPS, f"{where}: unknown app {r['app']!r}"
        assert isinstance(r["label"], str) and r["label"].strip(), f"{where}: no label"
        assert isinstance(r["capability"], str) and r["capability"].strip(), f"{where}: no capability"
        assert r["auth"] in AUTH, f"{where}: auth {r['auth']!r} is not one of {sorted(AUTH)}"
        assert set(r["privacy"]) <= PRIVACY, f"{where}: unknown privacy tag in {r['privacy']}"
        assert isinstance(r["cli_only"], bool), f"{where}: cli_only is not true or false"
        assert set(r["target"]) == {"group", "mode", "route"}, f"{where}: target needs group, mode and route"
        assert r["check"] is None or (isinstance(r["check"], str) and r["check"]), f"{where}: check is not a test name"
        for s in r["scripted"]:
            assert set(s) in ({"role", "name", "in"}, {"role", "name", "in", "parts"}) and s["role"] in roles \
                and isinstance(s["name"], str) and s["name"].strip(), \
                f"{where}: scripted control {s} needs a role from the vocabulary, a name, 'in' and maybe 'parts'"
        for a in r.get("announces", []):
            assert set(a) == {"region", "in", "match", "says"} and all(isinstance(a[k], str) and a[k].strip() for k in a), \
                f"{where}: live region {a} needs region, in, match and says"
        current = r["current"]
        keys = {"view", "section", "file", "line"} | ({"match"} if kind == "limit" else set())
        assert set(current) == keys, f"{where}: current needs {sorted(keys)}"
        source = ROOT / current["file"]
        assert source.is_file(), f"{where}: {current['file']} does not exist"
        assert isinstance(current["line"], int) and 1 <= current["line"] <= len(source.read_text().splitlines()), \
            f"{where}: line {current['line']} is outside {current['file']}"
        if kind in WORDED:
            assert isinstance(r["words"], str) and r["words"].strip(), f"{where}: a {kind} without words"
        if kind == "limit":
            assert isinstance(r["value"], (int, float)) and not isinstance(r["value"], bool), f"{where}: value not a number"
            assert isinstance(r["unit"], str) and r["unit"].strip(), f"{where}: a limit without a unit"
            assert isinstance(current["match"], str) and current["match"].strip(), f"{where}: a limit without match"


def test_every_cited_file_is_product_code():
    """Every page, every row's `current.file`, and every file a scripted name or live region is found in lies under
    src/neuroscifi/ and exists: words, values and controls are checked against the product, never against a document,
    the generated FEATURE_PARITY.md or a test."""
    outside = [f"pages.{app}: {path}" for app, path in INVENTORY["pages"].items() if not product_file(path)]
    for r in ROWS:
        if not product_file(r["current"]["file"]):
            outside.append(f"{r['id']}: current.file {r['current']['file']}")
        outside += [f"{r['id']}: scripted '{s['name']}' in {s.get('in')}" for s in r["scripted"]
                    if not product_file(s.get("in"))]
        outside += [f"{r['id']}: live region {a['region']} in {a['in']}" for a in r.get("announces", [])
                    if not product_file(a["in"])]
    assert not outside, f"these point outside the product code ({SRC}) or at no file:\n" + "\n".join(outside)


@pytest.mark.parametrize("app", APPS)
def test_every_element_id_is_in_exactly_one_row_or_structural(app):
    ids = page_ids(app)
    structural = set(INVENTORY["structural_ids"][app])
    owners = {}
    for r in ROWS:
        if r["app"] == app:
            for control in r["controls"]:
                owners.setdefault(control, []).append(r["id"])
    problems = []
    for element in ids:
        rows = owners.get(element, [])
        if element in structural and rows:
            problems.append(f"{element}: structural and also a control of {rows}")
        elif element not in structural and len(rows) != 1:
            problems.append(f"{element}: a control of {len(rows)} rows {rows}, needs exactly one or structural_ids")
    assert not problems, f"{INVENTORY['pages'][app]}:\n" + "\n".join(problems)


@pytest.mark.parametrize("app", APPS)
def test_every_inventoried_id_is_on_its_page(app):
    ids = set(page_ids(app))
    stale = sorted({c for r in ROWS if r["app"] == app for c in r["controls"]} - ids)
    stale += sorted(f"{s} (structural)" for s in set(INVENTORY["structural_ids"][app]) - ids)
    assert not stale, f"ids no longer on {INVENTORY['pages'][app]}: {stale}"


def test_every_console_route_is_in_some_row():
    missing = sorted(console_routes() - addresses({"console", "gallery"}))
    assert not missing, f"console server routes no inventory row lists: {missing}"


def test_every_pocket_route_is_in_some_row():
    missing = sorted(pocket_routes() - addresses({"pocket"}))
    assert not missing, f"Pocket bridge routes no inventory row lists: {missing}"


def test_every_listed_server_address_exists():
    """An /api/ address in a row is a real route of the server that serves that page (no typos, nothing removed)."""
    unknown = sorted(a for a in addresses({"console", "gallery"}) if "/api/" in a and a not in console_routes())
    unknown += sorted(a for a in addresses({"pocket"}) if "/api/" in a and a not in pocket_routes())
    assert not unknown, f"addresses no server answers: {unknown}"


def test_command_line_only_rows_name_what_the_console_lists():
    """The console's own "Only from the command line" card is covered, and a command line row has no page parts."""
    page = (ROOT / INVENTORY["pages"]["console"]).read_text()
    card = page[page.index('id="h-cli"'):]
    card = card[:card.index("</article>")]
    commands = re.findall(r"<code>(nsf [^<]+)</code>", card)
    assert commands, "the console's command-line card lists no commands"
    cli_rows = [r for r in ROWS if r["cli_only"]]
    for command in commands:
        assert any(command in r["note"] for r in cli_rows), f"no command-line row names {command!r}"
    for r in cli_rows:
        assert not r["controls"] and not r["scripted"] and not r["api"], \
            f"{r['id']}: a command-line row has no controls or addresses"


def test_disclosure_and_recovery_words_are_what_the_code_says_today():
    """The `words` of a disclosure or recovery sentence are in its product file now, word for word ("${…}" is what the
    page fills in)."""
    wrong = [f"{r['id']}: {r['current']['file']} does not say: {r['words']}" for r in ROWS
             if r["kind"] in WORDED and (not product_file(r["current"]["file"])
                                         or " ".join(r["words"].split()) not in said(r["current"]["file"]))]
    assert not wrong, "\n".join(wrong)


def test_disclosures_name_a_control_that_exists():
    """`beside` is an element id of the row's page, or a control (role and name) a row of the same app records."""
    wrong = [f"{r['id']}: beside {r['beside']}, which is not on {INVENTORY['pages'][r['app']]} or recorded by any row"
             for r in ROWS if r["kind"] == "disclosure" and not names_control(r["app"], r["beside"], ROWS)]
    assert not wrong, "\n".join(wrong)


def test_recovery_focus_names_a_control_that_exists():
    """`focus_after` is null (focus does not move), an element id of the row's page, or a recorded scripted control."""
    wrong = [f"{r['id']}: focus_after {r['focus_after']}, which is not on {INVENTORY['pages'][r['app']]} or recorded"
             for r in ROWS if r["kind"] == "recovery" and r["focus_after"] is not None
             and not names_control(r["app"], r["focus_after"], ROWS)]
    assert not wrong, "\n".join(wrong)


def test_limit_values_are_written_on_the_line_they_cite():
    """A limit's `current.match` is how the code writes it, exactly, on the line `current` cites, and that fragment
    holds the limit's `value` as a number: another number elsewhere on the line does not count."""
    wrong = []
    for r in ROWS:
        if r["kind"] != "limit":
            continue
        file, line, match = r["current"]["file"], r["current"]["line"], r["current"]["match"]
        text = (ROOT / file).read_text().splitlines()[line - 1] if product_file(file) else ""
        if match not in text:
            wrong.append(f"{r['id']}: {file}:{line} does not write {match!r}")
        elif not re.search(rf"(?<![\w.]){re.escape(str(r['value']))}(?![\d_])", match):
            wrong.append(f"{r['id']}: {match!r} does not hold the value {r['value']}")
    assert not wrong, "\n".join(wrong)


def test_scripted_names_are_built_by_the_code():
    problems = scripted_problems(ROWS)
    assert not problems, "\n".join(problems)


def test_every_live_region_is_in_some_row():
    """Every element that is aria-live or role status or alert, in the five web folders, is recorded by a row's
    `announces` (each recorded region is such an element of its file), so none can go without the gate noticing."""
    problems, regions = [], {}
    for r in ROWS:
        for a in r.get("announces", []):
            if not app_source(a["in"], r):
                problems.append(f"{r['id']}: live region {a['region']} is in {a['in']}, not a source file of the app")
            if regions.setdefault((a["in"], a["region"]), a["match"]) != a["match"]:
                problems.append(f"{r['id']}: live region {a['region']} is recorded with two different matches")
    by_file = {}
    for (file, _), match in regions.items():
        by_file.setdefault(file, []).append(match)
    scanned = live_files()
    problems += [f"{file}: holds a recorded live region but is not in the web folders" for file in by_file
                 if file not in scanned]
    for file in scanned:
        units, matches = live_units(file), by_file.get(file, [])
        problems += [f"{file}: a live region no row records: {unit.strip()[:120]}" for unit in units
                     if not any(m in unit for m in matches)]
        for match in sorted(set(matches)):
            have = sum(match in unit for unit in units)
            if have < matches.count(match):
                problems.append(f"{file}: {matches.count(match)} recorded live regions are made by {match!r}, but "
                                f"{have} live element(s) of the file are")
    assert not problems, "\n".join(problems)


def test_readable_copy_lists_every_row():
    missing = [r["id"] for r in ROWS if f"`{r['id']}`" not in MARKDOWN]
    assert not missing, f"FEATURE_PARITY.md does not list: {missing}"

    def section(title):
        text = MARKDOWN[MARKDOWN.index(f"\n## {title}"):]
        return text[:text.index("\n## ", 1)]
    tables = {"disclosure": section("Disclosures"), "limit": section("Limits"), "recovery": section("After a failure")}
    misplaced = [r["id"] for r in ROWS if r["kind"] in tables and f"`{r['id']}`" not in tables[r["kind"]]]
    live = section("Live regions")
    misplaced += [f"{r['id']} {a['region']}" for r in ROWS for a in r.get("announces", [])
                  if f"`{a['region']}`" not in live]
    assert not misplaced, f"FEATURE_PARITY.md does not list these in their own table: {misplaced}"


# ---- the frozen baseline, the owner's decisions and the parity gate ------------------------------------------------
def test_the_baseline_is_sealed_and_pinned():
    """The baseline says what it holds (its digest) and this file pins that digest, so it cannot be redone quietly."""
    assert BASELINE["frozen_from"] == BRANCH_POINT
    assert BASELINE["digest"] == seal(BASELINE), "feature-parity.baseline.json was changed after it was sealed"
    assert BASELINE["digest"] == BASELINE_DIGEST, "feature-parity.baseline.json is not the baseline this test pins"


def test_every_baseline_row_still_resolves():
    """Each row of the baseline is still a row of the inventory, or the owner approved its removal."""
    removed = {rid for rid, field, _ in excused(INVENTORY, BASELINE) if field == "removed"}
    now = {r["id"] for r in ROWS}
    lost = [b["id"] for b in BASELINE["rows"] if b["id"] not in now and b["id"] not in removed]
    assert not lost, f"baseline rows that are neither in the inventory nor approved as removed: {lost}"


def test_owner_decisions_are_recorded():
    """`owner_decisions` (committed) holds each decision an approval may cite: an id, a real date, a summary. Where
    this checkout has the owner's own files (.omc/ is not committed), each id is confirmed there too."""
    decisions = INVENTORY["owner_decisions"]
    problems = []
    ids = [x.get("id") if isinstance(x, dict) else None for x in decisions]
    if IDENTITY not in ids:
        problems.append(f"{IDENTITY}, the owner's identity directive, is not recorded")
    problems += [f"{i}: recorded twice" for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    for x in decisions:
        if not isinstance(x, dict) or set(x) != {"id", "date", "summary"}:
            problems.append(f"{x}: needs exactly id, date and summary")
            continue
        if not real_day(x["date"]):
            problems.append(f"{x['id']}: date {x['date']!r} is not a real date from {FIRST_DAY} to today")
        if not isinstance(x["summary"], str) or not x["summary"].strip():
            problems.append(f"{x['id']}: no summary")
    owner = ROOT / ".omc" / "handoffs" / "presence"
    if owner.is_dir():
        for x in decisions:
            if not isinstance(x, dict):
                continue
            if x.get("id") == IDENTITY:
                if not (owner / "IDENTITY_DIRECTIVE.md").is_file():
                    problems.append(f"{IDENTITY}: .omc/handoffs/presence/IDENTITY_DIRECTIVE.md is missing")
                continue
            listed = owner / "OWNER_DECISIONS.md"
            if not listed.is_file():
                problems.append(f"{x.get('id')}: .omc/handoffs/presence/OWNER_DECISIONS.md is missing, so the "
                                "decision cannot be confirmed")
            elif not re.search(rf"^(?:#+\s+|\|\s*|[-*]\s+)?(?:\*\*)?{re.escape(str(x.get('id')))}\b",
                               listed.read_text(), re.M):
                problems.append(f"{x.get('id')}: no heading or list id in .omc/handoffs/presence/OWNER_DECISIONS.md")
    assert not problems, "\n".join(problems)


def test_owner_approvals_are_complete():
    problems = approval_problems(INVENTORY, BASELINE)
    assert not problems, "\n".join(problems)


def test_nothing_left_the_record_without_the_owner():
    problems = parity_problems(INVENTORY, BASELINE)
    assert not problems, "\n".join(problems)


def test_rows_changed_by_the_name_only_are_counted(capsys):
    """Shown on every run, so a reviewer sees how many rows rely on the name-only rule."""
    name_only = sorted(compare(INVENTORY, BASELINE)[1])
    with capsys.disabled():
        print(f"\n[feature parity] {len(name_only)} row(s) {NAME_ONLY}" + (f": {', '.join(name_only)}" if name_only else ""))
    assert len(name_only) <= len(BASELINE["rows"])


def test_every_check_names_an_existing_test():
    """`check` is "path/to/test_file.py::test_name" (or ::Class::test_name) of a real test. A misspelt name cannot fake
    coverage. Rows still without one are counted here; the final validation (7A) fails while any is left."""
    bad = []
    for r in ROWS:
        if r["check"] is None:
            continue
        path, _, name = r["check"].partition("::")
        file = ROOT / path
        if not path.endswith(".py") or not file.is_file() or not name:
            bad.append(f"{r['id']}: {r['check']}")
            continue
        names = set()
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.ClassDef):
                names |= {f"{node.name}::{f.name}" for f in node.body if isinstance(f, ast.FunctionDef)}
            elif isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                names.add(node.name)
        if name not in names:
            bad.append(f"{r['id']}: {r['check']}")
    missing = sum(1 for r in ROWS if r["check"] is None)
    assert not bad, f"{missing} of {len(ROWS)} rows have no check yet; these checks name no existing test: {bad}"


# ---- the gate is tested: each case breaks a copy of the inventory in one way --------------------------------------
def tampered(change):
    inventory = copy.deepcopy(INVENTORY)
    change(inventory)
    return inventory


def row_of(inventory, rid):
    return next(r for r in inventory["destinations"] if r["id"] == rid)


def first(kind, test=lambda r: True):
    return next(r["id"] for r in ROWS if r["kind"] == kind and test(r))


def gate_says(inventory, rid, words, baseline=BASELINE):
    problems = [p for p in parity_problems(inventory, baseline) if p.startswith(f"{rid}:")]
    assert any(words in p for p in problems), f"the gate did not report '{words}' for {rid}: {problems}"


def gate_passes(inventory, rid, baseline=BASELINE):
    problems = [p for p in parity_problems(inventory, baseline) if p.startswith(f"{rid}:")]
    assert not problems, problems


def approval(row, field, item=None, decision=IDENTITY, day="2026-12-02"):
    return {"row": row, "field": field, "item": item, "reason": "test", "decision": decision,
            "approved_by_owner_on": day}


def test_gate_catches_a_removed_row():
    rid = "console.research.ask"
    inventory = tampered(lambda i: i["destinations"].remove(row_of(i, rid)))
    gate_says(inventory, rid, "the row is gone")


@pytest.mark.parametrize("field, value, words", [
    ("capability", "Something else.", "capability sentence changed"),
    ("kind", "limit", "kind changed"),
    ("auth", "none", "who may use it changed"),
    ("privacy", [], "privacy tags changed"),
])
def test_gate_catches_a_changed_row(field, value, words):
    rid = "console.research.ask"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(field, value)), rid, words)


def test_gate_catches_changed_disclosure_words():
    rid = "pocket.disclose.push"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("words", "Off by default.")), rid, "words a person is told")


def test_gate_catches_changed_recovery_words():
    rid = "console.recover.web-off"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("words", "Web access is off.")), rid, "words a person is told")


def test_gate_catches_a_moved_focus():
    rid = "console.recover.web-off"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("focus_after", None)), rid, "where focus goes")


def test_gate_catches_a_changed_limit():
    rid = "pocket.limit.questions-per-hour"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("value", 1000)), rid, "the limit changed from 10")


def test_gate_catches_a_control_moved_into_structure():
    rid, control = "console.research.ask", "askBtn"

    def move(i):
        row_of(i, rid)["controls"].remove(control)
        i["structural_ids"]["console"].append(control)
    gate_says(tampered(move), rid, f"its control {control} is now listed as structure")


def test_gate_catches_a_lost_control():
    rid = "pocket.spark.paired"
    gate_says(tampered(lambda i: row_of(i, rid)["controls"].remove("unpairall")), rid, "the control unpairall is gone")


def test_gate_catches_a_lost_scripted_control():
    rid = "console.autonomy.nodes"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(
        "scripted", [s for s in row_of(i, rid)["scripted"] if s["name"] != "Revoke {label}"])),
        rid, "the button 'Revoke {label}' that the page builds is gone")


def test_gate_catches_a_lost_address():
    rid = "console.research.monitors"
    gate_says(tampered(lambda i: row_of(i, rid)["api"].remove("POST /api/web/monitors/{id}/stop")),
              rid, "no longer uses the address POST /api/web/monitors/{id}/stop")


def test_gate_catches_a_lost_live_region():
    rid = "console.research.ask"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(
        "announces", [a for a in row_of(i, rid)["announces"] if a["region"] != "askStatus"])),
        rid, "the live region askStatus")


def test_gate_catches_a_disclosure_hidden_as_structure():
    rid = "console.disclose.ask"
    gate_says(tampered(lambda i: i["structural_ids"]["console"].append("askHelp")), rid,
              "the disclosure askHelp is listed as structure")


def test_gate_catches_a_disclosure_without_beside():
    rid = first("disclosure")
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("beside", None)), rid, "names no control it must stay beside")


# ---- the critic's three ways round the gate, each now refused -------------------------------------------------------
def test_a_row_citing_a_document_is_refused(monkeypatch):
    """(a) A row whose words or value are "found" in FEATURE_PARITY.md (or any file outside src/neuroscifi/)."""
    inventory = tampered(lambda i: row_of(i, "console.disclose.ask")["current"].__setitem__(
        "file", "docs/ui/FEATURE_PARITY.md"))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="point outside the product code"):
        test_every_cited_file_is_product_code()
    with pytest.raises(AssertionError, match="console.disclose.ask"):
        test_disclosure_and_recovery_words_are_what_the_code_says_today()


def test_a_made_up_scripted_control_is_refused():
    """(b) A scripted control no code builds."""
    inventory = tampered(lambda i: row_of(i, "console.research.ask")["scripted"].append(
        {"role": "button", "name": "Zzz no code builds this", "in": "src/neuroscifi/console/web/console.js"}))
    problems = scripted_problems(inventory["destinations"])
    assert any("Zzz no code builds this" in p and "is not built by" in p for p in problems), problems


def test_a_scripted_control_found_outside_its_app_is_refused():
    inventory = tampered(lambda i: row_of(i, "pocket.research.view")["scripted"][0].__setitem__(
        "in", "src/neuroscifi/console/web/console.js"))
    assert any("not a source file of the pocket app" in p for p in scripted_problems(inventory["destinations"]))


def test_a_limit_matched_by_another_number_on_its_line_is_refused(monkeypatch):
    """pocket/web/research-ui.mjs:17 writes MAX=300 and MAX_BYTES=1024 on one line: 1024 is not the character limit."""
    inventory = tampered(lambda i: row_of(i, "pocket.limit.question-chars").__setitem__("value", 1024))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="'MAX=300' does not hold the value 1024"):
        test_limit_values_are_written_on_the_line_they_cite()


def test_an_unrecorded_live_region_is_refused(monkeypatch):
    rid = "console.research.ask"
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "announces", [a for a in row_of(i, rid)["announces"] if a["region"] != "askStatus"]))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match='a live region no row records: <p id="askStatus"'):
        test_every_live_region_is_in_some_row()


def test_parts_that_do_not_give_the_name_are_refused():
    def change(i):
        s = next(s for s in row_of(i, "console.research.monitors")["scripted"] if s["name"] == "Pause monitor: {topic}")
        s["name"] = "Delete monitor: {topic}"
    assert any("gives the words ['delete']" in p for p in scripted_problems(tampered(change)["destinations"]))


# (c) one approval let a whole row through: approvals are now narrow --------------------------------------------------
@pytest.mark.parametrize("entry, words", [
    ({"row": "console.research.ask", "field": "removed", "item": None, "reason": "r", "approved_by_owner_on": "2026-12-02"},
     "needs exactly"),
    ({"id": "console.research.ask", "reason": "r", "approved_by_owner_on": "2026-12-02"}, "needs exactly"),
    (approval("console.research.ask", "removed") | {"reason": " "}, "reason is empty"),
    (approval("console.research.ask", "removed", day="yesterday"), "not a real date"),
    (approval("console.research.ask", "removed", day="2026-02-30"), "not a real date"),
    (approval("console.research.ask", "removed", day="2026-12-01"), "not a real date"),
    (approval("console.research.ask", "removed", day="2999-01-01"), "not a real date"),
    (approval("console.research.ask", "removed", decision="O99"), "not in owner_decisions"),
    (approval("console.research.ask", "everything"), "field must be one of"),
    (approval("console.research.ask", "removed", item="askBtn"), "'item' is null"),
    (approval("console.research.ask", "control"), "names the one control"),
    (approval("console.research.ask", "control", item="noSuchId"), "has no control 'noSuchId'"),
    (approval("console.no.such.row", "removed"), "no baseline row"),
])
def test_an_incomplete_approval_is_refused(entry, words):
    rid = "console.research.ask"

    def drop(i):
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(entry)
    inventory = tampered(drop)
    problems = approval_problems(inventory, BASELINE)
    assert any(words in p for p in problems), f"expected '{words}' in {problems}"
    gate_says(inventory, rid, "the row is gone")


def test_an_approval_of_one_control_excuses_that_control_only():
    rid, approved, other, moved = "console.research.ask", "askBtn", "askObjective", "askMode"

    def change(i):
        r = row_of(i, rid)
        r["controls"].remove(approved)
        r["controls"].remove(other)
        r["controls"].remove(moved)
        i["structural_ids"]["console"].append(moved)
        r["capability"] = "Something else."
        i["owner_approved_changes"].append(approval(rid, "control", approved))
    inventory = tampered(change)
    assert not approval_problems(inventory, BASELINE)
    problems = [p for p in parity_problems(inventory, BASELINE) if p.startswith(f"{rid}:")]
    assert not [p for p in problems if f" {approved} " in p], problems
    assert any(f"the control {other} is gone" in p for p in problems), problems
    assert any(f"its control {moved} is now listed as structure" in p for p in problems), problems
    assert any("capability sentence changed" in p for p in problems), problems


def test_an_approval_of_one_control_does_not_excuse_the_words():
    rid = "console.disclose.ask"

    def change(i):
        row_of(i, rid)["words"] = "Anything goes."
        i["owner_approved_changes"].append(approval(rid, "control", "askHelp"))
    gate_says(tampered(change), rid, "words a person is told changed")


def test_an_approval_of_a_removal_lets_that_row_go_and_no_other():
    rid = "console.research.ask"

    def drop(i):
        i["destinations"].remove(row_of(i, rid))
        row_of(i, "console.research.monitors")["api"].remove("POST /api/web/monitors/{id}/stop")
        i["owner_approved_changes"].append(approval(rid, "removed"))
    inventory = tampered(drop)
    assert not approval_problems(inventory, BASELINE)
    problems = parity_problems(inventory, BASELINE)
    assert not [p for p in problems if p.startswith(f"{rid}:")], problems
    assert [p for p in problems if p.startswith("console.research.monitors:")], problems


# ---- the name-only rule -------------------------------------------------------------------------------------------
VOICE_CONSENT = "console.disclose.voice-consent"


def renamed(text):
    return text.replace("NeuroSciFi", "NeuroSF")


def test_name_only_words_pass_and_are_counted():
    """The identity refinement (package 2D) renamed this disclosure in the inventory itself: "NeuroSF" where the
    baseline says "NeuroSciFi", and nothing else."""
    assert "NeuroSF" in row_of(INVENTORY, VOICE_CONSENT)["words"]
    assert "NeuroSciFi" not in row_of(INVENTORY, VOICE_CONSENT)["words"]
    inventory = tampered(lambda i: row_of(i, VOICE_CONSENT).__setitem__("words", renamed(row_of(i, VOICE_CONSENT)["words"])))
    gate_passes(inventory, VOICE_CONSENT)
    assert VOICE_CONSENT in compare(inventory, BASELINE)[1]


def test_name_only_capability_passes():
    rid = first("destination", lambda r: re.search(r"\bNeuroSciFi\b", r["capability"]))
    gate_passes(tampered(lambda i: row_of(i, rid).__setitem__("capability", renamed(row_of(i, rid)["capability"]))), rid)


def test_the_name_and_one_more_word_fail():
    words = renamed(row_of(INVENTORY, VOICE_CONSENT)["words"]).replace("never to an outside service", "rarely to an "
                                                                                                    "outside service")
    gate_says(tampered(lambda i: row_of(i, VOICE_CONSENT).__setitem__("words", words)), VOICE_CONSENT,
              "words a person is told changed")


def test_the_name_brought_in_where_there_was_none_fails():
    rid = "console.disclose.web-off"
    assert "This individual" in row_of(INVENTORY, rid)["words"]
    words = row_of(INVENTORY, rid)["words"].replace("This individual", "NeuroSF")
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("words", words)), rid, "words a person is told changed")


def test_other_spellings_of_the_name_are_not_the_name():
    for other in ("neurosf", "NeuroSFs", "Neuro SF"):
        words = row_of(INVENTORY, VOICE_CONSENT)["words"].replace("NeuroSF", other)
        assert words != row_of(INVENTORY, VOICE_CONSENT)["words"]
        gate_says(tampered(lambda i, w=words: row_of(i, VOICE_CONSENT).__setitem__("words", w)), VOICE_CONSENT,
                  "words a person is told changed")


def test_removing_the_name_from_words_needs_the_identity_approval():
    rid = "console.disclose.voice"
    assert row_of(INVENTORY, rid)["words"].startswith("Talk to NeuroSF.")
    words = row_of(INVENTORY, rid)["words"].replace("Talk to NeuroSF.", "Talk to me.")
    inventory = tampered(lambda i: row_of(i, rid).__setitem__("words", words))
    gate_says(inventory, rid, "words a person is told changed")
    inventory["owner_approved_changes"].append(approval(rid, "words"))
    assert not approval_problems(inventory, BASELINE)
    gate_passes(inventory, rid)


SCRIPTED_ROW = "console.research.ask"


def with_scripted_name(name):
    """The baseline and inventory as if the research form built an option named `name` (the brand audit's
    "Let NeuroSciFi choose" is an <option> of an id'd list, so it has no scripted entry of its own)."""
    baseline = copy.deepcopy(BASELINE)
    b = next(b for b in baseline["rows"] if b["id"] == SCRIPTED_ROW)
    b["scripted"] = sorted(b["scripted"] + [["button", name]])
    inventory = tampered(lambda i: row_of(i, SCRIPTED_ROW)["scripted"].append(
        {"role": "button", "name": name, "in": "src/neuroscifi/console/web/index.html"}))
    return baseline, inventory


def scripted_renamed(inventory, old, new):
    s = next(s for s in row_of(inventory, SCRIPTED_ROW)["scripted"] if s["name"] == old)
    s["name"] = new


def test_name_only_scripted_name_passes():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Let NeuroSF choose")
    gate_passes(inventory, SCRIPTED_ROW, baseline)
    assert SCRIPTED_ROW in compare(inventory, baseline)[1]


def test_scripted_name_plus_a_word_fails():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Let NeuroSF choose for you")
    gate_says(inventory, SCRIPTED_ROW, "the button 'Let NeuroSciFi choose' that the page builds is gone", baseline)


def test_removing_the_name_from_a_scripted_control_needs_the_identity_approval():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Choose for me")
    gate_says(inventory, SCRIPTED_ROW, "the button 'Let NeuroSciFi choose' that the page builds is gone", baseline)
    inventory["owner_approved_changes"].append(approval(SCRIPTED_ROW, "scripted", "Let NeuroSciFi choose"))
    assert not approval_problems(inventory, baseline)
    gate_passes(inventory, SCRIPTED_ROW, baseline)


def test_the_seal_catches_an_edited_baseline():
    edited = copy.deepcopy(BASELINE)
    edited["rows"] = [b for b in edited["rows"] if b["id"] != "console.research.ask"]
    assert seal(edited) != edited["digest"]


def test_a_misspelt_check_is_refused(monkeypatch):
    rid = first("destination")
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "check", "tests/console/test_feature_parity_inventory.py::test_nothing_left_the_record_without_the_ownr"))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="name no existing test"):
        test_every_check_names_an_existing_test()


def test_the_readable_copy_is_what_the_json_gives():
    """FEATURE_PARITY.md is written from the JSON by scripts/ui/render_feature_parity.py and never edited by hand."""
    done = subprocess.run([sys.executable, str(ROOT / "scripts/ui/render_feature_parity.py"), "--check"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr or done.stdout
