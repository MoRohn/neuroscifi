"""Build the NeuroSciFi product website (GitHub Pages) into one static folder.

    python scripts/site/build_site.py [--out _site] [--base-url https://morohn.github.io/neuroscifi/]

The site is the files under site/ plus what it borrows from the product itself, copied here so that the two never
drift apart:

- the Presence entity: the production ES modules of src/neuroscifi/presence/web (planner, motion engine, renderer and
  every module they import), copied unchanged into app/; the page drives them with illustrative states;
- the design system: ui.css (tokens, type, controls), theme.css (the entity's colours and the emblem) and
  theme-boot.js (light or dark before first paint), copied unchanged into app/;
- the brand: the brain emblem and favicons from docs/assets/brand;
- the screenshots: the README's own pictures from docs/assets/screenshots (taken from the real console and Pocket);
- the recorded replays the walkthrough plays (replay_files()): Presence readings of one research run
  (tests/presence/fixtures/sequences.json, run_to_finish) and the two journeys tests/site_replays.py records into
  docs/release/evidence/site/replays/, each served as app/replays/<name>.<12 hex of its sha256>.json, loaded only on
  request; the page gets their addresses in {{REPLAY_<NAME>}} and the same recordings written out as text, for a
  visitor without script, in {{REPLAY_TEXT_<PART>}} (replay_text()); the two journeys' stage, three moments each,
  is built here too ({{REPLAY_JOURNEYS}}, journeys_html()), so it holds its height before any script runs;
- the installer: scripts/install/install.sh, stamped (stamped()), served at the site root as install.sh beside
  install.sh.sha256 (the terminal way), and as the two downloads the guided page (get/) offers:
  NeuroSF-Installer-Linux.zip holding "Install-NeuroSF.sh" and NeuroSF-Installer-Mac.zip holding
  "Install-NeuroSF.command". Each is the served install.sh with one line changed, FROM_DOWNLOAD=0 to FROM_DOWNLOAD=1
  (opened with a double-click, it finds itself a terminal window). The stamp: INSTALLER_VERSION, the first 12 hex
  digits of the sha256 of install.sh as committed, and the qualified build of release/QUALIFIED.json
  (scripts/release/qualify.py) in RELEASE_VERSION, APP_COMMIT and APP_ARCHIVE_SHA256; before a build is qualified
  those three are empty and the installer is a development build. The zips are byte-reproducible (the date the build
  was qualified, or 1980-01-01 before that, stored, mode 0755 recorded for Unix so Archive Utility and GNOME's
  extractor keep the file runnable), each with a <zip>.sha256 beside it. The guided page gets every sha256 and the
  zips' sizes in place of {{INSTALL_SHA256}}, {{LINUX_ZIP_SHA256}}, {{MAC_ZIP_SHA256}}, {{LINUX_ZIP_SIZE}} and
  {{MAC_ZIP_SIZE}}. The page's main action is a download, so a build without the installer fails.
- the release: the Download buttons do not point at the site's copies but at the same zips on the repository's GitHub
  release for this installer, https://github.com/<repo>/releases/download/<tag>/<zip>, where GitHub counts each
  download. The tag is release_tag(): "installer-" and the first 12 hex digits of the sha256 of the two .sha256 files,
  Linux then Mac (`cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum`), so a change
  to the zips' bytes makes a new release and an old one is never replaced. scripts/site/releases.py makes and checks the
  release and counts the downloads (.github/workflows/pages.yml).
- the count (--downloads PATH, the JSON releases.py count writes): one line under the download, "N downloads of the
  installer since DATE", and a sentence in the terminal way; the same numbers, with the tag and the build's inputs
  digest, go to downloads.json at the site root. Without --downloads neither the line nor the sentence nor
  downloads.json is there. The inputs digest (inputs_digest()) covers every file the site is made from, this script,
  the address and the repository, but not the count: a scheduled run compares it with the live site's to tell whether
  the site itself would change. --release-tag names the tag the workflow's release job made and checked; the build
  fails if this build's own tag is another.

Standard library only. Every reference in the output is relative, so the site works under the repository's
/neuroscifi/ path on GitHub Pages and from any local folder; --base-url is used only for the absolute addresses that
social cards and the sitemap need."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "release"))
import qualify  # noqa: E402  (scripts/release/qualify.py: QUALIFIED.json's one reader)

SITE = ROOT / "site"
WEB = ROOT / "src" / "neuroscifi" / "presence" / "web"
BRAND = ROOT / "docs" / "assets" / "brand"
SHOTS = ROOT / "docs" / "assets" / "screenshots"
INSTALLER = ROOT / "scripts" / "install" / "install.sh"
QUALIFIED = ROOT / "release" / "QUALIFIED.json"
DEFAULT_BASE = "https://morohn.github.io/neuroscifi/"
DEFAULT_REPO = "MoRohn/neuroscifi"
TAG_PREFIX = "installer-"

# The entity modules the page imports; their own imports are followed (import_closure).
ENTRY_MODULES = ("planner.mjs", "motion.mjs", "renderer.mjs", "living.mjs", "behavior.mjs", "contracts.mjs", "theme.mjs",
                 "presence.mjs", "answer-frame.mjs")
APP_FILES = ("ui.css", "theme.css", "theme-boot.js")
BRAND_FILES = {
    "neuroscifi-emblem-light.svg": "emblem-light.svg",
    "neuroscifi-emblem-dark.svg": "emblem-dark.svg",
    "raster/favicon-32.png": "favicon-32.png",
    "raster/apple-touch-icon-180.png": "apple-touch-icon-180.png",
    "neuroscifi-icon.svg": "icon.svg",
    "raster/social-preview-1280x640.png": "social-preview.png",
}
# The README's pictures the site shows (webp: the smaller of the two encodings the screenshot script writes).
SHOT_NAMES = ("hero", "console-talk", "console-research", "voice", "pocket-phone", "pocket-tablet", "setup-console",
              "console-sleep-report", "console-sleep-on", "omnimind-chart", "console-continuation",
              "console-approval-question", "omnimind-table", "omnimind-kept")
# The downloads: (zip, the file inside it). One line of install.sh differs in each.
DOWNLOADS = {"LINUX": ("NeuroSF-Installer-Linux.zip", "Install-NeuroSF.sh"),
             "MAC": ("NeuroSF-Installer-Mac.zip", "Install-NeuroSF.command")}
MARKER, MARKER_ON = b"\nFROM_DOWNLOAD=0\n", b"\nFROM_DOWNLOAD=1\n"
# the installer's lines the build stamps (stamped()); the last three name the qualified build
STAMPS = ("INSTALLER_VERSION", "RELEASE_VERSION", "APP_COMMIT", "APP_ARCHIVE_SHA256")
ZIP_EPOCH = (1980, 1, 1)          # the zips' date before a build is qualified: the earliest a zip can carry
# The walkthrough's recordings: one research run's Presence readings and the two journeys of tests/site_replays.py
SEQUENCES = ROOT / "tests" / "presence" / "fixtures" / "sequences.json"
REPLAY_DIR = ROOT / "docs" / "release" / "evidence" / "site" / "replays"
REPLAY_LABEL = "Recorded replay (simulated: stand-in model)"     # in the recordings themselves (JSON)
PAGE_LABEL = "Recorded example"                                     # on the page; its How it works says the model was scripted
IMPORT = re.compile(r"""^\s*(?:import|export)\s[^;]*?\sfrom\s+['"](\./[^'"]+)['"]""", re.M)


def import_closure(entries: tuple[str, ...]) -> list[str]:
    """Every module under WEB that the entries import, directly or not (relative imports only), sorted."""
    seen: set[str] = set()
    todo = list(entries)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        path = WEB / name
        if not path.is_file():
            raise SystemExit(f"build_site: {path} is missing (imported by the entity)")
        seen.add(name)
        for spec in IMPORT.findall(path.read_text(encoding="utf-8")):
            todo.append(spec[2:])
    return sorted(seen)


def load_qualified(path: Path = QUALIFIED) -> dict:
    """release/QUALIFIED.json: all four values None before a build is qualified."""
    try:
        return qualify.read_qualified(path)
    except qualify.NotQualified as error:
        raise SystemExit(f"build_site: {error}") from error


def stamped(script: bytes, qualified: dict) -> bytes:
    """install.sh as the site serves it: each STAMPS line, where the installer has it once, set by the build. The
    stand-in installer of the site's tests has none and is served as it is; a qualified build needs every line but
    INSTALLER_VERSION, so an installer that could not pin the commit is never handed out as the qualified one."""
    values = {"INSTALLER_VERSION": hashlib.sha256(script).hexdigest()[:12],
              "RELEASE_VERSION": qualified["version"] or "", "APP_COMMIT": qualified["commit"] or "",
              "APP_ARCHIVE_SHA256": qualified["archive_sha256"] or ""}
    for key in STAMPS:
        value = values[key]
        line = re.compile(rb"^" + key.encode() + rb"=.*$", re.M)
        found = len(line.findall(script))
        if found > 1 or (found == 0 and qualified["commit"] and key != "INSTALLER_VERSION"):
            raise SystemExit(f"build_site: the installer must hold one line {key}=... to be stamped (it has {found})")
        script = line.sub(f"{key}={value}".encode(), script, count=1)
    return script


def zip_date(qualified: dict) -> tuple[int, int, int]:
    """The zips' date: the day the build was qualified, or ZIP_EPOCH (an input of the build, never the clock)."""
    if qualified["qualified_on"] is None:
        return ZIP_EPOCH
    return tuple(int(x) for x in qualified["qualified_on"].split("-"))


def downloadable(script: bytes) -> bytes:
    """install.sh as the downloads carry it: its one FROM_DOWNLOAD=0 line set to 1, nothing else changed."""
    if script.count(MARKER) != 1:
        raise SystemExit("build_site: the installer must hold exactly one line FROM_DOWNLOAD=0 (the downloads set it to 1)")
    return script.replace(MARKER, MARKER_ON)


def zip_one(name: str, data: bytes, date: tuple[int, int, int]) -> bytes:
    """A zip holding one runnable file, the same bytes on every build: a fixed date, stored (no compressor whose output
    could change between zlib versions), and mode 0755 recorded for Unix (create_system 3)."""
    info = zipfile.ZipInfo(name, date_time=(*date, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (0o100755 << 16)        # a regular file, rwxr-xr-x
    info.compress_type = zipfile.ZIP_STORED
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(info, data)
    return buf.getvalue()


def installer_files(script: bytes, date: tuple[int, int, int] = ZIP_EPOCH) -> dict[str, bytes]:
    """The two downloads made from the served install.sh, each with its .sha256 (the form sha256sum -c reads): the
    four files the site serves beside install.sh and the installer's GitHub release carries, byte for byte."""
    copy = downloadable(script)
    files: dict[str, bytes] = {}
    for zip_name, inner in DOWNLOADS.values():
        data = zip_one(inner, copy, date)
        files[zip_name] = data
        files[f"{zip_name}.sha256"] = f"{hashlib.sha256(data).hexdigest()}  {zip_name}\n".encode()
    return files


def release_tag(files: dict[str, bytes]) -> str:
    """The release's tag: "installer-" and the first 12 hex digits of the sha256 of the two .sha256 files, Linux then
    Mac. Anyone can check it: cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum."""
    sums = b"".join(files[f"{zip_name}.sha256"] for zip_name, _ in DOWNLOADS.values())
    return TAG_PREFIX + hashlib.sha256(sums).hexdigest()[:12]


def replay_files() -> dict[str, bytes]:
    """The recordings the walkthrough plays, by name: the bytes served (deterministic, so the build stays
    byte-reproducible). first-work wraps the run_to_finish readings with the label and where they come from."""
    readings = json.loads(SEQUENCES.read_text(encoding="utf-8"))["run_to_finish"]
    first = {"label": REPLAY_LABEL, "source": "tests/presence/fixtures/sequences.json run_to_finish", "readings": readings}
    out = {"first-work": (json.dumps(first, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()}
    for name in ("journey-a", "permission"):
        out[name] = (REPLAY_DIR / f"{name}.json").read_bytes()
    return out


def _steps(readings: list[dict]) -> list[tuple[int, str, str]]:
    """(the first reading's index, its words, its stage or "") for each change of what the readings' primary activity
    says."""
    out, last = [], None
    for i, r in enumerate(readings):
        p = r["state"]["primary"]
        stage = f"stage {p['step']['index']} of {p['step']['of']}" if p.get("step") else ""
        if (p["detail"], stage) != last:
            out.append((i, p["detail"], stage))
            last = (p["detail"], stage)
    return out


def _items(items) -> str:
    return "".join(f"<li>{html.escape(x)}</li>" for x in items)


def _e(text: str) -> str:
    return html.escape(text, quote=False)


def _changed_words(before: str, after: str) -> tuple[str, str, str]:
    """(the words both share at the start, the old rest, the new rest): "The Atlas report deadline is ", "14 March
    2027.", "21 March 2027.". Whole words only, so a struck value is never half a word."""
    a, b = before.split(" "), after.split(" ")
    n = 0
    while n < min(len(a), len(b)) - 1 and a[n] == b[n]:
        n += 1
    head = " ".join(a[:n]) + (" " if n else "")
    return head, " ".join(a[n:]), " ".join(b[n:])


def _fact(item: dict, mark: str = "", tag: str = "", body: str | None = None) -> str:
    """One held fact as the journey's board draws it: its project, its statement and, after a change, what became of
    it (`mark`: "changed", "remained" or "touched")."""
    attrs = f' data-mark="{mark}"' if mark else ""
    tag_html = f'<span class="fact-tag">{_e(tag)}</span>' if tag else ""
    return (f'<li class="fact"{attrs}><span class="fact-p">project {_e(item["project"])}</span>'
            f'<span class="fact-s">{body if body is not None else _e(item["statement"])}</span>{tag_html}</li>')


def _files(files: list[str], marks: dict[str, str] | None = None, replaced: tuple[str, str] | None = None) -> str:
    """A folder's files, in order; `replaced` (old, new) draws the old name struck and the new one beside it."""
    out = []
    for f in files:
        if replaced and f == replaced[0]:
            out.append(f'<li class="file" data-mark="changed"><span><del>{_e(f)}</del> <ins>{_e(replaced[1])}</ins></span>'
                       '<span class="fact-tag">Renamed</span></li>')
            continue
        if (marks or {}).get(f) == "remained":
            out.append(f'<li class="file" data-mark="remained">{_e(f)}<span class="fact-tag">Remained</span></li>')
        else:
            out.append(f'<li class="file">{_e(f)}</li>')
    return f'<ul class="files" aria-label="The folder">{"".join(out)}</ul>'


def _phase(journey: str, n: int, state: str, what: str, board: str, extra: str, on: bool = False) -> str:
    label = ("Before", "Update received", "Correction accepted") if journey == "correction" else (
        "Access granted", "Permission withdrawn", "Action stopped")
    return (f'<div class="jphase{" on" if on else ""}" data-journey="{journey}" data-phase="{n}" data-state="{state}"'
            f'{"" if on else " inert"}><p class="report-context">{n + 1} of 3 · {label[n]}</p>'
            f'{board}<details class="inspect"><summary>View details</summary>'
            f'<p class="phase-what">{_e(what)}</p>{extra}</details></div>')


def journeys_html(files: dict[str, bytes]) -> str:
    """The two journeys as the page's stage draws them, three moments each (before, the change arriving, after), every
    word a recorded value or a plain restatement of one: what each state says it is, the held facts or the folder, the
    update that arrived and its test address, the answer's own sentence. Built here, so the stage holds its height
    before any script runs; walk.mjs only moves between the moments. The last moment of the correction is the one
    shown until then (the complete end state)."""
    a = {s["id"]: s for s in json.loads(files["journey-a"])["states"]}
    question = json.loads(files["journey-a"])["question"]
    left, arrives, accepted = a["left"], a["arrives"], a["accepted"]
    wc_in, wc_done = arrives["what_changed"], accepted["what_changed"]
    source = wc_in["source"]["value"]
    host = urlsplit(source["url"]).hostname
    prior, now = wc_done["prior_conclusion"]["value"], wc_done["current_recommendation"]["value"]
    held = {i["id"]: i for i in accepted["held"]}
    ask = f'<h3>{_e(question)}</h3>'
    facts_left = "".join(_fact(i) for i in left["held"])
    facts_in = "".join(_fact(i, "touched", "The answer used this") if i["id"] == prior["knowledge_id"] else _fact(i)
                       for i in arrives["held"])
    head, old, new = _changed_words(prior["statement"], now["statement"])
    facts_done = _fact(held[prior["knowledge_id"]], "changed", "Changed",
                       f"{_e(head)}<del>{_e(old)}</del> <ins>{_e(new)}</ins>")
    facts_done += "".join(_fact(held[k], "remained", "Remained") for k in accepted["remained"])
    by = wc_in["updates"]
    incoming = (f'<div class="incoming"><p class="incoming-k">A dated update from {_e(host)} (a test address)</p>'
                f'<p class="incoming-s">{_e(source["passage"])}</p>'
                f'<p class="incoming-n">{by["by_class"]["changes"]} of {by["sources"]} dated updates changes what is '
                "held.</p></div>")
    rests = len(wc_done["affected"])

    def dates(label: str) -> str:
        return (f'<dl class="comparison"><div><dt>{"Before" if label == "Now" else "Current"}</dt>'
                f'<dd>{_e(old.rstrip("."))}</dd></div><div><dt>{label}</dt><dd>{_e(new.rstrip("."))}</dd></div></dl>')

    after_note = '<p>One earlier answer used the previous date.</p>' if rests == 1 else (
        f'<p>{rests} earlier answers used the previous date.</p>')
    correction = [
        _phase("correction", 0, "left", left["what"],
               f'{ask}<p class="report-answer">{_e(prior["statement"])}</p>', f'<ul class="facts">{facts_left}</ul>'),
        _phase("correction", 1, "arrives", arrives["what"],
               f'{ask}{dates("Proposed")}<p>A new source gives a later date. The saved answer is unchanged.</p>',
               f'{incoming}<ul class="facts">{facts_in}</ul>'),
        _phase("correction", 2, "accepted", accepted["what"],
               f'{ask}{dates("Now")}{after_note}',
               f'<p>Update from {_e(host)} (a test address)</p><ul class="facts">{facts_done}</ul>', True),
    ]
    b = {s["id"]: s for s in json.loads(files["permission"])["states"]}
    done, stopped = b["permitted"], b["withdrawn"]

    def request(state: dict, withdrawn: bool) -> str:
        place = f"<code>{_e(state['place'])}</code>"
        access = f"<del>{place}</del> · Withdrawn" if withdrawn else f"{place} · Allowed"
        return (f'<h3>{_e(state["task"]["objective"])}</h3>'
                f'<p class="grant">Folder access · {access}</p>')

    gone = [f for f in done["files_before"] if f not in done["files_after"]]
    added = [f for f in done["files_after"] if f not in done["files_before"]]
    replaced = (gone[0], added[0]) if len(gone) == 1 and len(added) == 1 else None
    kept = {f: "remained" for f in stopped["files_after"] if f in stopped["files_before"]}
    permission = [
        _phase("permission", 0, "permitted", done["what"],
               request(done, False) + '<p><strong>Checked.</strong> Neuro renamed the file and verified the result.</p>',
               _files(done["files_before"], replaced=replaced)),
        _phase("permission", 1, "withdrawn", stopped["what"],
               request(stopped, True) + '<p>You repeat the request and revoke access before the file moves.</p>',
               _files(stopped["files_before"])),
        _phase("permission", 2, "withdrawn-after", stopped["task"]["result"]["answer"][0]["text"],
               request(stopped, True) + '<p><strong>Not done.</strong> The file kept its name. No files changed.</p>',
               _files(stopped["files_after"], kept)),
    ]
    return ('<div class="journey on" id="journey-correction" role="tabpanel" aria-labelledby="jtab-correction" '
            f'data-journey="correction">{"".join(correction)}</div>'
            '<div class="journey" id="journey-permission" role="tabpanel" aria-labelledby="jtab-permission" '
            f'data-journey="permission" inert>{"".join(permission)}</div>')


# triage's classes (webcortex/triage.py CLASSES) in words, for the counts a visitor without script reads
CLASS_WORDS = {"repeat": "copies", "other_project": "for another project", "older_period": "about an older period",
               "new": "new", "irrelevant": "unrelated"}


def _counted(updates: dict) -> str:
    """"Of 10 dated updates (7 distinct), 1 changed what was held and 1 confirmed it; the rest: 3 copies, ..."."""
    by = updates["by_class"]
    rest = ", ".join(f"{by[k]} {w}" for k, w in CLASS_WORDS.items() if by.get(k))
    return (f"Of {updates['sources']} dated updates ({updates['distinct']} distinct), {by['changes']} changed what was "
            f"held and {by['confirms']} confirmed it{'; the rest: ' + rest if rest else ''}.")


def replay_text(files: dict[str, bytes]) -> dict[str, str]:
    """The recordings written out as HTML, the content a visitor without script reads (and the tests compare with the
    recordings): the run's readings in order, and each journey's before, after, what remained and why."""
    readings = json.loads(files["first-work"])["readings"]
    work = "".join(f'<li data-reading="{i}"><span class="rail-word">{html.escape(words)}</span>'
                   + (f'<span class="rail-step"><span class="vh">, </span>{stage}</span>' if stage else "") + "</li>"
                   for i, words, stage in _steps(readings))
    a = {s["id"]: s for s in json.loads(files["journey-a"])["states"]}
    held = {i["id"]: i for i in a["accepted"]["held"]}
    accepted, arrives = a["accepted"]["what_changed"], a["arrives"]["what_changed"]
    source = arrives["source"]["value"]
    remained = [f"{held[k]['statement']} (project {held[k]['project']})" for k in a["accepted"]["remained"]]
    text_a = (f'<p class="replay-label">{PAGE_LABEL}</p><dl class="change-dl">'
              f"<dt>Before</dt><dd><del>{html.escape(accepted['prior_conclusion']['value']['statement'])}</del></dd>"
              f"<dt>Now</dt><dd><ins>{html.escape(accepted['current_recommendation']['value']['statement'])}</ins></dd>"
              f"<dt>What remained</dt><dd><ul>{_items(remained)}</ul></dd>"
              f"<dt>Why</dt><dd>{html.escape(_counted(arrives['updates']))} The decisive passage: "
              f"<q>{html.escape(source['passage'])}</q> ({html.escape(urlsplit(source['url']).hostname)}, a test address). "
              "You accepted the correction, and the earlier answer that used the old deadline is named as resting on "
              "the replaced version.</dd></dl>")
    b = {s["id"]: s for s in json.loads(files["permission"])["states"]}

    def said(state: dict) -> str:
        return state["task"]["result"]["answer"][0]["text"]
    text_b = (f'<p class="replay-label">{PAGE_LABEL}</p><dl class="change-dl">'
              f"<dt>With the permission</dt><dd>{html.escape(said(b['permitted']))} The folder held "
              f"{html.escape(', '.join(b['permitted']['files_before']))}; afterwards "
              f"{html.escape(', '.join(b['permitted']['files_after']))}.<ul>"
              f"{_items(b['permitted']['task']['result']['limitations'])}</ul></dd>"
              f"<dt>Permission withdrawn</dt><dd>{html.escape(said(b['withdrawn']))} The folder still holds "
              f"{html.escape(', '.join(b['withdrawn']['files_after']))}: nothing was changed.</dd></dl>")
    memory = "".join(_fact(i, tag=i["status"].capitalize()) for i in a["left"]["held"])
    done = b["permitted"]
    gone = [f for f in done["files_before"] if f not in done["files_after"]]
    added = [f for f in done["files_after"] if f not in done["files_before"]]
    replaced = (gone[0], added[0]) if len(gone) == 1 and len(added) == 1 else None
    label = f'<p class="replay-label">{PAGE_LABEL}</p>'
    asked = (f'<p class="board-ask"><span class="board-k">Asked in the console</span> '
             f'{html.escape(done["task"]["objective"])}</p>')
    action = ('<figure class="seq-frame"><div class="frame frame-rec">'
              f'{label}{asked}<p class="grant"><span class="board-k">Allowed place</span> <code>{html.escape(done["place"])}</code></p>'
              f'{_files(done["files_before"])}</div><figcaption>The request, and the folder before it.</figcaption></figure>'
              '<figure class="seq-frame"><div class="frame frame-rec">'
              f'{label}{_files(done["files_before"], replaced=replaced)}'
              f'<p class="outcome" data-outcome="done">{html.escape(said(done))}</p>'
              f'<p class="board-note">{html.escape(done["task"]["result"]["limitations"][0])}</p></div>'
              '<figcaption>The folder after, read back another way.</figcaption></figure>')
    question = next(r["state"]["primary"]["label"] for r in readings if r["state"]["primary"].get("label"))
    return {"{{REPLAY_TEXT_WORK}}": work, "{{REPLAY_TEXT_CORRECTION}}": text_a, "{{REPLAY_TEXT_PERMISSION}}": text_b,
            "{{REPLAY_TEXT_MEMORY}}": memory, "{{REPLAY_TEXT_ACTION}}": action, "{{REPLAY_WORK_QUESTION}}": html.escape(question),
            "{{REPLAY_JOURNEYS}}": journeys_html(files)}


def load_counts(path: Path) -> dict:
    """The count releases.py wrote: whole numbers total >= linux + mac, the first release's and the count's times."""
    try:
        counts = json.loads(path.read_text(encoding="utf-8"))
        numbers = [counts[k] for k in ("total", "linux", "mac", "releases")]
        for key in ("since", "counted_at"):
            _when(counts[key])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"build_site: {path} is not a downloads count ({error})") from error
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in numbers) or \
            counts["linux"] + counts["mac"] > counts["total"] or counts["releases"] < 1:
        raise SystemExit(f"build_site: {path} holds impossible numbers")
    return counts


def _when(stamp: str) -> dt.datetime:
    """A GitHub time (2026-12-12T14:07:31Z) as an aware UTC datetime."""
    if not isinstance(stamp, str) or not stamp.endswith("Z"):
        raise ValueError(f"not a UTC time: {stamp!r}")
    return dt.datetime.fromisoformat(stamp[:-1]).replace(tzinfo=dt.timezone.utc)


def _day(when: dt.datetime) -> str:
    return f"{when.day}\u00a0{when:%b}\u00a0{when:%Y}"


def downloads_words(n: int) -> str:
    """1 download, 2 downloads, 1,284 downloads (a comma between thousands)."""
    return f"{n:,} download{'' if n == 1 else 's'}"


def downloads_html(counts: dict | None) -> tuple[str, str]:
    """The line under the download and the sentence in the terminal way; both empty without a count."""
    if counts is None:
        return "", ""
    since, at = _when(counts["since"]), _when(counts["counted_at"])
    total = downloads_words(counts["total"])
    number, words = total.split(" ", 1)
    line = (f'<p class="dl-count" id="dl-count"><span class="dl-n">{number}</span> {words} of the installer since '
            f'<time datetime="{since:%Y-%m-%d}">{_day(since)}</time>'
            f' <span class="dl-at">Counted <time datetime="{at:%Y-%m-%dT%H:%MZ}">{_day(at)}, {at:%H:%M}\u00a0UTC</time>'
            f'</span></p>')
    note = (" The count under the button adds up GitHub's download count of every installer release, from the first one, "
            f"published on {_day(since)}. It is checked about every 15&nbsp;minutes (sometimes later), and the page "
            "is updated when it changes and at least once a day, so a <q>Counted</q> time more than a day old means "
            "counting has stopped. It counts downloads, not people or installs: repeated and automated downloads are "
            "in it, and downloads from this site before that first release are not.")
    return line, note


def size_words(n: int) -> str:
    """A download's size as the page says it: kB, rounded up (1 kB = 1000 bytes)."""
    return f"{-(-n // 1000)}\u00a0kB"


def inputs_digest(sources: dict[str, str], base_url: str, repo: str, tag: str) -> str:
    """One sha256 for what the site is made from: each output path with the sha256 of the bytes it was made from, this
    script's own bytes, the address, the repository and the release tag. The count is not part of it."""
    record = {"files": dict(sorted(sources.items())), "build_site.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_url": base_url, "repo": repo, "tag": tag}
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def build(out: Path, base_url: str, installer: Path = INSTALLER, downloads: Path | None = None,
          repo: str = DEFAULT_REPO, release: str | None = None, qualified: Path = QUALIFIED) -> list[str]:
    """Build the site into `out` (emptied first). `installer`: the install script to serve, stamped, as install.sh
    and, with its FROM_DOWNLOAD line set to 1, as the two downloads; the build fails without it. `downloads`: the count
    to show (none: no counter); `repo`: the GitHub repository whose release the Download buttons point at; `release`:
    the tag that release was checked under, which must be this build's own; `qualified`: the QUALIFIED.json stamped
    into the installer."""
    if not base_url.endswith("/"):
        base_url += "/"
    if not installer.is_file():
        raise SystemExit(f"build_site: {installer} is missing (the guided page's downloads are made from it)")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise SystemExit(f"build_site: {repo!r} is not a GitHub repository (OWNER/NAME)")
    chosen = load_qualified(qualified)
    script = stamped(installer.read_bytes(), chosen)
    files = installer_files(script, zip_date(chosen))
    tag = release_tag(files)
    if release is not None and release != tag:
        raise SystemExit(f"build_site: the release checked is {release}, but this build's downloads are {tag}")
    counts = load_counts(downloads) if downloads is not None else None
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written: list[str] = []
    sources: dict[str, str] = {}      # output path -> sha256 of what it was made from (inputs_digest)

    def put(src: Path, rel: str, text_sub: dict[str, str] | None = None) -> None:
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if text_sub is not None:
            text = src.read_text(encoding="utf-8")
            for key, value in text_sub.items():
                text = text.replace(key, value)
            dst.write_text(text, encoding="utf-8")
        else:
            shutil.copyfile(src, dst)
        written.append(rel)
        sources[rel] = hashlib.sha256(src.read_bytes()).hexdigest()

    def served(rel: str, data: bytes) -> str:
        """`data` at `rel`, with `rel`.sha256 beside it in the form sha256sum -c and shasum -a 256 -c read."""
        sha = hashlib.sha256(data).hexdigest()
        (out / rel).write_bytes(data)
        (out / f"{rel}.sha256").write_text(f"{sha}  {rel}\n", encoding="utf-8")
        written.extend([rel, f"{rel}.sha256"])
        sources[rel] = sha
        return sha

    line, note = downloads_html(counts)
    recorded = replay_files()
    subs = {**replay_text(recorded), "{{BASE_URL}}": base_url, "{{INSTALL_SHA256}}": served("install.sh", script),
            "{{RELEASE_DOWNLOAD}}": f"https://github.com/{repo}/releases/download/{tag}/",
            "{{RELEASE_PAGE}}": f"https://github.com/{repo}/releases/tag/{tag}",
            "{{DOWNLOADS_LINE}}": line, "{{DOWNLOADS_NOTE}}": note}
    for key, (zip_name, _inner) in DOWNLOADS.items():
        data = files[zip_name]
        subs[f"{{{{{key}_ZIP_SHA256}}}}"] = served(zip_name, data)
        subs[f"{{{{{key}_ZIP_SIZE}}}}"] = size_words(len(data))
    for name, data in recorded.items():           # versioned: a new recording is a new address
        sha = hashlib.sha256(data).hexdigest()
        rel = f"app/replays/{name}.{sha[:12]}.json"
        (out / "app" / "replays").mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
        written.append(rel)
        sources[rel] = sha
        subs[f"{{{{REPLAY_{name.upper().replace('-', '_')}}}}}"] = rel
    for src in sorted(SITE.rglob("*")):
        if src.is_file():
            rel = src.relative_to(SITE).as_posix()
            textual = src.suffix in {".html", ".xml", ".txt", ".webmanifest", ".css", ".mjs", ".js", ".json"}
            put(src, rel, subs if textual else None)
    for name in import_closure(ENTRY_MODULES):
        put(WEB / name, f"app/{name}")
    for name in APP_FILES:
        put(WEB / name, f"app/{name}")
    for src_name, dst_name in BRAND_FILES.items():
        put(BRAND / src_name, f"brand/{dst_name}")
    for stem in SHOT_NAMES:
        for theme in ("light", "dark"):
            put(SHOTS / f"{stem}-{theme}.webp", f"img/{stem}-{theme}.webp")
    (out / ".nojekyll").write_text("", encoding="utf-8")   # serve app/ and every file as is
    written.append(".nojekyll")
    if counts is not None:
        record = {**counts, "tag": tag, "inputs": inputs_digest(sources, base_url, repo, tag)}
        (out / "downloads.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        written.append("downloads.json")
    return sorted(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--downloads", type=Path, help="the downloads count (scripts/site/releases.py count)")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="OWNER/NAME of the repository with the releases")
    parser.add_argument("--release-tag", help="the tag of the release checked for this build (must be its own)")
    args = parser.parse_args(argv)
    files = build(args.out.resolve(), args.base_url, downloads=args.downloads, repo=args.repo, release=args.release_tag)
    print(f"built {len(files)} files into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
