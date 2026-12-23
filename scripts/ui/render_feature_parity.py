"""Write docs/ui/FEATURE_PARITY.md from docs/ui/feature-parity.json (the JSON is the source of truth).

    python scripts/ui/render_feature_parity.py            rewrite the Markdown from the JSON
    python scripts/ui/render_feature_parity.py --check    exit 1 if the Markdown is not what the JSON gives

A work package that changes the inventory edits the JSON and runs this; nobody edits the Markdown by hand
(tests/console/test_feature_parity_inventory.py runs the check)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
doc = json.loads((ROOT / "docs/ui/feature-parity.json").read_text())
rows = doc["destinations"]
approvals = doc["owner_approved_changes"]
APPS = ("console", "pocket", "setup", "gallery")
AUTH_WORDS = {"owner-loopback": "Owner", "family": "Paired device", "none": "Anyone"}
PRIV_WORDS = {"mic": "microphone", "camera": "camera", "sensing": "sensors", "network": "reaches the web",
              "push": "push notices", "memory-write": "writes memory", "forget": "deletes"}
VIEW_WORDS = {"overview": "Overview", "teach": "Teach & beliefs", "evidence": "Evidence", "questions": "Questions",
              "research": "Research", "autonomy": "Autonomy", "knowledge": "Knowledge", "artifacts": "Made and kept",
              "graphs": "Graphs", "checkpoints": "Checkpoints", "memory": "Memory log", "voice": "Voice",
              "phones": "Add a device", "workspace": "Field session", "localmem": "Memory", "sensor": "Sense",
              "evening": "Evening review", "spark": "Your machine", "presence": "Presence", "growth": "Growth",
              "privacy": "Privacy and web", "appearance": "Appearance", "monitors": "Monitors"}
MODE_WORDS = {"control": "Control mode", "workspace": "Workspace mode", "presence": "Presence mode", "all": "every mode"}
NEW_ROUTES = {"#growth", "#presence", "#privacy", "#monitors"}
ROLE_WORDS = {"button": "button", "link": "link", "checkbox": "tick box", "radio": "choice", "combobox": "list",
              "textbox": "text field", "searchbox": "search field", "slider": "slider", "spinbutton": "number field",
              "disclosure": "fold", "dialog": "dialog", "alertdialog": "dialog", "key": "key",
              "notification": "notification", "shortcut": "app shortcut"}
TITLES = {"console": "Owner console", "pocket": "Pocket (phones, tablets and computers)", "setup": "Device setup page",
          "gallery": "Presence gallery (development page)"}
INTRO = {
    "console": "The owner's console on the machine (`nsf console`, neurosf.localhost on loopback only). Thirteen sections behind one "
               "menu, plus the header and dialogs that every section shares.",
    "pocket": "The app for phones, tablets and computers, served by the machine over HTTPS on the home network. One long page: the links "
              "scroll to sections rather than open pages. 'Anyone' rows work on the device before pairing.",
    "setup": "The setup link in Add a device opens a guide to trusting the computer’s certificate. "
             "Pairing happens in Pocket.",
    "gallery": "A page for developers, opened from the console with its session key. It shows the Presence drawings; it "
               "is not part of everyday use.",
}


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def readable(words):
    return re.sub(r"\$\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "…", words)


def where(d):
    c = d["current"]
    page = VIEW_WORDS.get(c["view"], "every page" if d["app"] == "console" else "the page")
    return f"{page} · `{c['file'].removeprefix('src/neuroscifi/')}:{c['line']}`"


def goes(d):
    t = d["target"]
    route = t["route"]
    if route == "*":
        place = "every page (`*`)"
    elif route is None:
        place = ("no address: command line" if d["cli_only"] else "its own page, no address in the apps"
                 if d["app"] in ("setup", "gallery") else "no address: the browser offers it")
    else:
        place = f"`{route}`" + (" (new)" if route in NEW_ROUTES else "")
    return f"{t['group']} · {MODE_WORDS[t['mode']]} · {place}"


def built(d):
    if not d["scripted"]:
        return ""
    return "Without an id: " + "; ".join(f"“{s['name']}” ({ROLE_WORDS[s['role']]})" for s in d["scripted"]) + "."


def note(d):
    parts = [p for p in (d["note"], built(d)) if p]
    return cell(" ".join(parts)) or "—"


def table(items):
    out = ["| Destination | Where it is today | What a person can do there | Who | Privacy | Note | Goes to |",
           "|---|---|---|---|---|---|---|"]
    for d in items:
        priv = ", ".join(PRIV_WORDS[p] for p in d["privacy"]) or "—"
        out.append(f"| **{cell(d['label'])}**<br>`{d['id']}` | {where(d)} | {cell(d['capability'])} | "
                   f"{AUTH_WORDS[d['auth']]} | {priv} | {note(d)} | {goes(d)} |")
    return "\n".join(out)


def beside(b):
    return f"`{b['id']}`" if "id" in b else f"the {ROLE_WORDS[b['role']]} “{cell(b['name'])}”"


def focus(b):
    return "does not move" if b is None else beside(b)


dest = [d for d in rows if d["kind"] == "destination" and not d["cli_only"]]
cli = [d for d in rows if d["cli_only"]]
disc = [d for d in rows if d["kind"] == "disclosure"]
lims = [d for d in rows if d["kind"] == "limit"]
recs = [d for d in rows if d["kind"] == "recovery"]
count = {(app, k): sum(1 for d in rows if d["app"] == app and d["kind"] == k and not d["cli_only"])
         for app in APPS for k in ("destination", "disclosure", "limit", "recovery")}
live = {}   # (file, region) -> the rows that record it, and what it says
for d in rows:
    for a in d.get("announces", []):
        live.setdefault((a["in"], a["region"]), {"rows": [], "says": a["says"], "app": d["app"]})["rows"].append(d["id"])
live_count = {app: sum(1 for x in live.values() if x["app"] == app) for app in APPS}

md = [
    "# Feature-parity inventory",
    "",
    "Everything NeuroSciFi's web pages let a person do, tell a person, or hold a person to today, before Project "
    "PRESENCE changes how they look. The redesign must keep every row below, so this list is the check that nothing was "
    "lost (directive §1, §8 \"map every existing Console and Pocket destination\", §18 \"complete capability mapping\" "
    "and \"do not achieve simplification targets through feature removal, inaccessible controls, suppressed warnings\").",
    "",
    "- The full data is [`feature-parity.json`](feature-parity.json): for each row, the element ids it is made of, the "
    "controls the page builds without an id (by their role and name), and the server addresses it uses. This page is "
    "the readable copy.",
    "- The record as it was at the start of the redesign (commit `dc64085`) is frozen in "
    "[`feature-parity.baseline.json`](feature-parity.baseline.json).",
    "- `tests/console/test_feature_parity_inventory.py` fails when a page gains an element or a server gains an "
    "address that no row accounts for, and when anything in the frozen record leaves without the owner's approval "
    "(see the next section).",
    "- Where each row goes in the redesign is the \"Goes to\" column: its group (Presence, Workspace, Mind or System), "
    "its mode and its address. These are proposals on branch `presence` ([PRESENCE_ARCHITECTURE.md]"
    "(PRESENCE_ARCHITECTURE.md)); nothing of the redesign is built yet.",
    "",
    "**Four kinds of row.** A *destination* is something a person can do or see: a part of a page, a control, a "
    "state such as \"Paired · machine unreachable\", a key the page answers, or a link from one view to another. A *disclosure* "
    "is a sentence that tells a person what leaves the device, what is recorded, what is switched on or what cannot be "
    "undone; it must stay visible next to its control. A *limit* is a number a person runs into, such as 10 questions "
    "an hour, or a timed refresh a person relies on, such as Autonomy updating itself every 15 seconds. A *recovery* "
    "sentence tells a person what to do after a failure, and where the page puts focus then. Rows also list their "
    "*live regions*: the places through which a screen reader is told what happened.",
    "",
    "**Who:** *Owner*: you, at the machine, using the link `nsf console` prints. *Paired device*: a phone or tablet you "
    "paired; it sees only what its own family of linked devices shared. *Anyone*: anyone who opens the page; nothing "
    "private is on it.",
    "",
    "**Privacy:** *microphone*, *camera* and *sensors* mean the row can switch those on (always only when you ask). "
    "*Reaches the web* means it can make NeuroSciFi contact the public internet. *Push notices* go through the browser "
    "maker's service. *Writes memory* adds to what NeuroSciFi remembers. *Deletes* removes something for good.",
    "",
    "**Without an id** (in the Note column) lists the controls the page builds by script, or writes without an id, "
    "by what a screen reader calls them; `{…}` is filled in by the page, for example the question's text.",
    "",
    "## What this inventory proves and what it does not",
    "",
    "**It proves** that nothing in the frozen record left it without a scoped, pinned owner decision. The test "
    "compares this inventory with the baseline and fails, naming the row, when:",
    "",
    "- a row is gone, or its kind, app, capability sentence, who may use it, privacy tags, disclosure or recovery words, "
    "limit value or where focus goes after a failure changed;",
    "- a control, with or without an id, is gone from its row;",
    "- a row no longer uses one of its server addresses;",
    "- a live region is gone from its row;",
    "- an element that was a control is now listed as mere structure;",
    "- a disclosure is listed as structure, or names no control to stay beside;",
    "- when a disclosure shows (`shows`) differs from its value at `dc64085`.",
    "",
    "**Approvals are narrow.** The only way past is an entry in `owner_approved_changes` in the JSON, and one entry "
    "excuses one difference: `{row, field, item, reason, decision, approved_by_owner_on}`. `field` is one of "
    "capability, words, value, focus, control, scripted, api, announce, auth, privacy, removed, structural or shows; "
    "`item` names the single control, scripted name, address, live region or new structural id (it is null for a whole "
    "sentence, value or tag set); `decision` is the id of an owner decision recorded in `owner_decisions` in the same "
    "JSON; the date is a real date from 2026-12-02 to today. Every other check on that row still runs. "
    + (f"There {'is one approval' if len(approvals) == 1 else f'are {len(approvals)} approvals'} today, listed "
       "under \"Owner decisions an approval may cite\"." if approvals else "There is no approval today."),
    "",
    "**Decisions are scoped and pinned.** Each owner decision lists the approval fields it may excuse (`fields`) and "
    "the rows it may excuse them on (`rows`: row ids, or prefixes ending in `*`). An approval whose field or row is "
    "outside its decision's scope does not count. The test file pins every decision's id together with a digest of its "
    "whole entry (`OWNER_DECISIONS_PINNED`), so adding or widening a decision fails until the test itself changes in the "
    "same commit, where a reviewer sees it. That pin is the check on a fresh clone, where the owner's own files "
    "(`.omc/`, not committed) are absent; where they are present, each id is also confirmed there. The identity "
    "decision may excuse changes of words, capability sentences and control names only, on the rows that named the "
    "product at `dc64085` or that the brand audit lists, plus the three structural ids of the header's brain icon; "
    "never a removal, an address, who may use a row, privacy tags, a limit, where focus goes or when a disclosure shows. "
    "A decision narrower than a row also names, in the test (`DECISION_ITEMS`), the only items its approvals may name: "
    "`PRESENCE-NAV`, the owner's directive of 2026-11-30, may excuse the sidebar list `nav` leaving `console.nav` and "
    "nothing else, never a link, a count, an address or the capability sentence. It is the one decision that may carry "
    "the directive's own date (2026-11-30), before the project's first day (2026-12-02).",
    "",
    "**Growth is visible.** An id newly listed in `structural_ids` needs an approval of field `structural` naming it, "
    "so a new element cannot be declared structure to escape needing a row. The visible words of each application page "
    "(its text, the `title`, `alt`, `aria-label` and `placeholder` attributes and the naming metas; scripts, styles and "
    "SVG drawings left out) are pinned as a digest in `page_words`, with the sentences kept in "
    "[`feature-parity.pages.json`](feature-parity.pages.json). When a page's words differ, the test fails and prints the "
    "sentences added and removed, until the digest is updated in the same commit. This does not prove that a new "
    "sentence got a row of its own: it makes every new or changed sentence on a page appear in the inventory's diff.",
    "",
    "**When a disclosure shows.** Each disclosure row says in `shows` when its sentence is visible: \"always\" "
    "(whenever its page section is shown), or while a state holds, when something is shown, after an action, inside a "
    "named fold, or in the confirmation that asks before an action (the \"When it shows\" column below). The values at "
    "`dc64085` are recorded in `feature-parity.pages.json` and pinned by digest in the test, because the baseline does "
    "not hold them. A change needs an approval of field `shows`, citing a decision that covers it on that row"
    + ("; " + "; ".join(f"`{x['id']}` covers it on " + ", ".join(f"`{r}`" for r in x["rows"])
                        for x in doc["owner_decisions"] if "shows" in x["fields"]) + "." if any(
        "shows" in x["fields"] for x in doc["owner_decisions"]) else "; no decision covers it yet."),
    "",
    "**The product's name.** A disclosure's or recovery sentence's words, a capability sentence, and the name of a "
    "control may differ from the baseline by the product's name alone without an approval: the test puts every whole "
    "word \"NeuroSF\" back to \"NeuroSciFi\" (same case; nothing else changed) and compares again (the owner's identity "
    "directive of 2026-12-02). A change of any other character still fails, so does \"NeuroSF\" where the baseline had "
    "no name, and so does removing the name (\"Let NeuroSciFi choose\" becoming \"Choose for me\"), which needs an "
    "approval citing `IDENTITY-2026-12-02` on a row in its scope. The test prints on every run how many rows use this "
    "rule.",
    "",
    "**It checks the record against the product.** Every file a row cites is under `src/neuroscifi/`. Each disclosure "
    "and recovery sentence is in its file today, word for word. Each limit's value is written on the code line the row "
    "cites, as the fragment the row records (`match`), not as any number on that line. Each control without an id is "
    "built by a source file of its app (`in`); where the code puts its name together, the pieces it is made from "
    "(`parts`) are in that file. Every live region in the five web folders is recorded by a row.",
    "",
    "**The baseline itself** is sealed by a digest of its content, and the test pins that digest; every baseline row "
    "must still be a row or be approved as removed. What the test cannot do is tell a new baseline from an honest one: "
    "the remaining protection is review of the diff, where the pinned digest changes in the same commit. So the "
    "baseline is committed alone, before any product change of the redesign. Every failure above is tried in the test "
    "file on a broken copy of the inventory, so the gate is tested too.",
    "",
    "**It does not prove:**",
    "",
    "- that a control still works, or that a person can still see it. A row can keep its id while its button does "
    "nothing, or while CSS hides it, and a live region can stay while nothing is written into it. For that, each row "
    "has a `check` field naming the browser test that uses it. It is empty (`null`) on every row today. Later packages "
    "fill it in, and the final validation (work package 7A) fails while any row has no `check`. Already now, the test "
    "refuses a `check` that names a test which does not exist, so a typo cannot fake coverage, and it counts the rows "
    "still without one;",
    "- that words built only by scripts did not grow. The page digests read the HTML files; a sentence a script writes "
    "is not in them, and the scripted names of the rows are checked for presence in the code, not for completeness;",
    "- that a new sentence on a page got a row: the digest only makes it show in the diff;",
    "- that a reviewer actually reads the diff. Every pin (the baseline, the owner decisions, the page words, when "
    "disclosures show) turns a quiet change into a visible one in the same commit; whether a new decision is an answer "
    "the owner really gave is for the reviewer to confirm.",
    "",
    "## Count",
    "",
    "| Where | Destinations | Disclosures | Limits | After a failure | Live regions |",
    "|---|---|---|---|---|---|",
    *[f"| {TITLES[app]} | {count[(app, 'destination')]} | {count[(app, 'disclosure')]} | {count[(app, 'limit')]} | "
      f"{count[(app, 'recovery')]} | {live_count[app]} |" for app in APPS],
    f"| Only on the command line | {len(cli)} | — | — | — | — |",
    f"| **All {len(rows)} rows** | **{len(dest) + len(cli)}** | **{len(disc)}** | **{len(lims)}** | **{len(recs)}** | "
    f"**{len(live)}** |",
    "",
    "Live regions are counted once each, under the app whose row records them first; the voice panel's and the "
    "Presence figure's regions belong to rows of both the console and Pocket.",
    "",
]
for app in APPS:
    md += [f"## {TITLES[app]}", "", INTRO[app], "", table([d for d in dest if d["app"] == app]), ""]
md += [
    "## Disclosures",
    "",
    "Sentences that tell a person what leaves the device, what is recorded, what is switched on or what cannot be "
    "undone. Each must stay visible next to the control in the \"Must stay beside\" column: the redesign may move it "
    "with its control, never fold it away from it or hide it. Where a confirmation asks before acting, the words are "
    "the dialog's. \"When it shows\" says when the sentence is visible today: \"always\" means whenever its page "
    "section is shown. \"…\" is filled in by the page; the JSON holds the exact text.",
    "",
    "| Disclosure | Where it is today | The words today | When it shows | Must stay beside | Who | Goes to |",
    "|---|---|---|---|---|---|---|",
    *[f"| **{cell(d['label'])}**<br>`{d['id']}` | {where(d)} | “{cell(readable(d['words']))}” | {cell(d['shows'])} | "
      f"{beside(d['beside'])} | {AUTH_WORDS[d['auth']]} | {goes(d)} |" for d in disc],
    "",
    "## Limits",
    "",
    "Numbers a person runs into, and the timed refreshes a person relies on. The value is the one written in the code "
    "at the place cited, as the code writes it (\"Written as\"; the test checks both).",
    "",
    "| Limit | Set at | What a person meets | Value | Written as | Goes to |",
    "|---|---|---|---|---|---|",
    *[f"| **{cell(d['label'])}**<br>`{d['id']}` | `{d['current']['file'].removeprefix('src/neuroscifi/')}:"
      f"{d['current']['line']}` | {cell(d['capability'])}{(' ' + cell(d['note'])) if d['note'] else ''} | "
      f"{d['value']} {cell(d['unit'])} | `{cell(d['current']['match'])}` | {goes(d)} |" for d in lims],
    "",
    "## After a failure",
    "",
    "Sentences that tell a person what to do after something failed: the server stopped, a request was refused, a "
    "limit was reached, storage is paused, a pairing is no longer accepted. The redesign keeps their words and, where "
    "the page moves focus afterwards, where focus goes. \"…\" is filled in by the page; the JSON holds the exact text.",
    "",
    "| After | Where it is today | The words today | Focus moves to | Who | Goes to |",
    "|---|---|---|---|---|---|",
    *[f"| **{cell(d['label'])}**<br>`{d['id']}` | {where(d)} | “{cell(readable(d['words']))}” | "
      f"{focus(d['focus_after'])} | {AUTH_WORDS[d['auth']]} | {goes(d)} |" for d in recs],
    "",
    "## Live regions",
    "",
    "The elements through which a screen reader is told what happened without moving focus (`aria-live`, or role "
    "status or alert). A region with an id is named by its id; one a script builds without an id has a name of the "
    "form `file:what`. Each belongs to the rows listed.",
    "",
    "| Region | Made in | What a screen reader is told | Rows |",
    "|---|---|---|---|",
    *[f"| `{region}` | `{file.removeprefix('src/neuroscifi/')}` | {cell(x['says'])} | "
      + ", ".join(f"`{r}`" for r in x["rows"]) + " |" for (file, region), x in live.items()],
    "",
    "## Owner decisions an approval may cite",
    "",
    "Recorded in `owner_decisions` in the JSON (the owner's own files are not committed) and pinned, entry for entry, "
    "in the test. Each may excuse only the fields it lists, on the rows it lists.",
    "",
    *[f"- `{x['id']}` ({x['date']}): {cell(x['summary'])}. May excuse: {', '.join(x['fields'])}. On: "
      + ", ".join(f"`{r}`" for r in x["rows"]) + "." for x in doc["owner_decisions"]],
    "",
    "Approvals recorded (`owner_approved_changes`):" if approvals else "No approval is recorded.",
    "",
    *[f"- `{a['row']}` · {a['field']}" + (f" · `{a['item']}`" if a["item"] is not None else "")
      + f": {cell(a['reason'])} (`{a['decision']}`, {a['approved_by_owner_on']})" for a in approvals],
    *([""] if approvals else []),
    "## The words on each page",
    "",
    "The visible words of each application page, pinned as a digest in `page_words` (the sentences are in "
    "[`feature-parity.pages.json`](feature-parity.pages.json)). Any change of a page's words fails the test until this "
    "digest changes in the same commit, so every new sentence shows in the inventory's diff.",
    "",
    "| Page | Words | Digest (first 16 characters) |",
    "|---|---|---|",
    *[f"| `{path.removeprefix('src/neuroscifi/')}` | {x['words']} | `{x['words_sha256'][:16]}` |"
      for path, x in doc["page_words"].items()],
    "",
    "## Server addresses that no page uses",
    "",
    "The server answers these, but no page calls them today. They are listed in the rows above so that nothing is "
    "dropped by accident.",
    "",
    "- `GET /api/epochs/{epoch}/explain` gives the same answer as the beliefs address the Teach page uses "
    "(`console.teach.explain`).",
    "- `POST /api/web/knowledge/{id}/reject`: the Knowledge page rejects through the review address instead "
    "(`console.knowledge`).",
    "- `POST /api/voice/forget` and `POST /api/voice_forget`: the voice panel forgets a conversation by a spoken or "
    "typed command instead (`console.voice`, `pocket.voice`).",
    "",
    "## Only on the command line",
    "",
    "No page offers these; they need the `nsf` command on the machine. The first three are the ones the Memory log page "
    "itself lists under \"Only from the command line\". The rest were found by comparing every `nsf` command with what "
    "the pages can reach.",
    "",
    "| Capability | What it lets the owner do | Command | Goes to |",
    "|---|---|---|---|",
    *[f"| **{cell(d['label'])}**<br>`{d['id']}` | {cell(d['capability'])} | {cell(d['note'])} | {goes(d)} |" for d in cli],
    "",
    "## Element ids that are only structure",
    "",
    "These ids hold headings, plain help text, the page's main area, or the parts of the header's brain icon that are "
    "not the control: its hidden hint (the link's description) and its drawing's gradients. The icon's link itself is "
    "a control, with a row of its own (`console.header.home`, `pocket.header.home`). "
    "They are not destinations, so they are listed apart in `structural_ids` in the JSON. A disclosure is never among "
    "them, and an id that was not structure at `dc64085` is listed only with an owner approval (the icon's three).",
    "",
    *[f"- **{TITLES[app]}:** " + ", ".join(f"`{i}`" for i in doc["structural_ids"][app]) for app in APPS],
    "",
    "## Not listed one by one",
    "",
    "- The \"Technical detail\" folds that many cards and tables open (they show the record behind a value, not a "
    "separate capability).",
    "- Sentences that say a list is empty or still loading (\"No open questions\", \"Loading…\"): each belongs to the row "
    "of its list.",
    "- The maximum lengths of plain text fields that the page does not mention (names, roots and notes of 64 to 1024 "
    "characters); the limits a person is told of are in the Limits table.",
    "- Short status sentences after an action that worked (\"Shared.\", \"Paired.\", \"Monitor … is paused.\"): they "
    "report the action of their row. What a person is told to do after a failure is listed under \"After a failure\".",
    "- Error sentences that tell nothing to do (\"Unexpected error in the console page.\", the server's own error text "
    "passed on with its HTTP status, \"The browser blocked the microphone.\").",
    "",
]
TARGET = ROOT / "docs/ui/FEATURE_PARITY.md"
if "--check" in sys.argv[1:]:
    if TARGET.read_text() != "\n".join(md):
        sys.exit("docs/ui/FEATURE_PARITY.md is not what docs/ui/feature-parity.json gives: run "
                 "scripts/ui/render_feature_parity.py")
else:
    TARGET.write_text("\n".join(md))
    print({f"{app} {kind}": n for (app, kind), n in count.items() if n}, "command line only", len(cli), "all", len(rows),
          "live regions", len(live))
