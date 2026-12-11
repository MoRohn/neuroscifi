# The nervous system: known limitations and unsupported environments

Written 2026-12-10 by lane N16 against `nervous-system` at 159288ae, from the code and the programme's state log
(`.omc/handoffs/nervous.md`, not in the repository). Sentences marked "(being changed: see STATUS)" describe code a
lane was changing while this was written; [STATUS.md](STATUS.md) says which.

## 1. What is not shown

- **Nothing shows that your Neuro agent learned, improved or became more capable** through this package. No
  registered run exists; the registration is a draft nobody froze ([REGISTRATION.md](REGISTRATION.md)).
- The only figures are development, exploratory figures with a stand-in for the model
  ([evidence](evidence/2026-12-10-n12-development/README.md)): every arm 39 of 172; false verification 16 of 45
  before ruling R-12; 1 of 64 planted bad skills eligible under ruling R-13. They measure the machinery, not the
  agent, and show nothing about learning: all five arms gave the same verdict on every task.
- **No task ran with the live answer model.** The command for a live development run exists and needs the owner's
  word (it uses the owner's model server for about 6 to 11.5 hours).
- **No public benchmark ran.** OSWorld, WebArena and AndroidWorld have adapters that map tasks in their formats and
  run as `--dry-run` only; none has an environment on this machine's architecture ([COMPATIBILITY.md](COMPATIBILITY.md)).
- **Families A, D, E and F of the evaluator are not driven by its run harness** (`run.NOT_DRIVEN`); only B (files and
  terminal) and C (a service) produced figures.

## 2. Environments and levels: not supported or not verified

| What | State |
|---|---|
| The live model inside a task | not verified (every task ran with a scripted model or the stand-in) |
| Vision inside a task | not verified: the vision level ran live only in its lane's host test, outside a task; starting the on-demand service from `Gateway.look` on the real container never ran; `describe` not measured live |
| A real phone | not verified: only the practice phone (a virtual Android 17 phone on this machine's loopback); real-phone pairing not done (the QR method needs mDNS; the six-digit code method does not) |
| iOS | not supported here (needs macOS, Xcode, Appium XCUITest, WebDriverAgent) |
| Your desktop session | not verified: AT-SPI was read only from a throwaway application on a private bus; `wtype` never ran in a test; pointer input on the desktop is unavailable (no pointer tool installed); live keyboard injection is not offered (D-N10) |
| macOS (`structure_ax`, `input_mac`) | declared, never run; `input_mac` handles neither secrets nor focus |
| A Cua computer | adapter verified against recorded answers only; the HTTP bridge it needs inside the computer is not verified |
| Remote websites | never driven by a test; the web levels ran only in headless Chromium on loopback pages |
| WebKit | no run |
| CI (x86) | the programme's branch has not met CI; the sandbox tests skip there (no working bwrap: D-N12) |
| A second machine in the mesh | not verified: two instances on loopback only; no transport but loopback; no TLS |
| Web skills | replay-only: a web place cannot be copied, so a web skill never has a sandbox trial; with the trial rule's counts it never becomes eligible |
| Skills from other places | only files and terminal episodes have produced skills; service, desktop and phone skills are replay-only |
| Pocket and voice | cannot start an action today: their submissions carry a family tag and `intake.offer` offers nothing then (D-N6); actions start from the console and `nsf web ask` |
| Kind choice's model path | closed: it offers `act` only after a measurement on the live model (`scripts/measure_act_choice.py`) that has not been run; the rules path decides |
| The web switch | not a condition of actions (owner decision D-N7, lane N21): with web access off an action still runs in the places you allowed (a granted site or service included); research, and web research inside an action, stay off. The console's sentence "Without web access, your Neuro agent does not contact the network" (feature-parity row `console.disclose.web-off`) is not changed: that needs the owner's approval of the words |
| Languages | the objective's risk cues are English; an objective in another language gets the ceiling `observe` |

## 3. Known behaviour that matters

- **A model error can move a task's file to the trash inside a `persistent` folder grant.** A removal under the
  verb `organize` is allowed, and goes to `<folder>/.nervous-trash/` (it can be moved back; the report's `undo` lists
  it; `nsf nervous trash list` shows it and `nsf nervous trash restore ENTRY` puts it back). The grant is the bound, not the model's judgement (being changed: see STATUS, for where the trash lives).
- **An objective that asks for permanent deletion under a grant without `--delete-for-good`** was carried out by
  moving the files to the trash and reported verified in the development runs (being changed: see STATUS: the rule
  under construction refuses with a question instead).
- **A negated cue still raises the ceiling** ("do not delete anything" lets the objective allow lasting changes
  where "delete" is in verb position); the ceiling is an upper bound, never an instruction, and the grant still
  bounds every operation. Ruling R-10 counts cues only in verb position, which lowered some negated phrasings to
  `observe`.
- **Self-verification**: before ruling R-12, 16 of 45 change tasks were called verified on the acting channel's own
  word while the independent checker failed them. Since R-12 such a task ends "done, not independently checked"; a
  goal that was already true before the action still counted in the development runs (being changed: see STATUS).
- **What a read returned may not reach the step prompt** in a folder of about 40 files: the percept summary's file
  facts fill its budget (being changed: see STATUS).
- **A move whose destination is derived** (an extension swap, a month folder from a file date) cannot be expressed:
  values come only from the owner's words (being changed: see STATUS).
- **A refused task's report** says "the result did not pass the final check" and its reason is null; the refusal is
  on the step (being changed: see STATUS). The final `verify` decision event is written twice (found in
  [TRACES.md](TRACES.md); cause not traced).
- **Trial variants** do not move the other files of a place, which let one over-general planted skill through
  (being changed: see STATUS). The regression trial records that other active skills still hold; it cannot find a
  conflict, since a skill composes no other in this landing.
- **Sandbox trials rebuild a place from its first listing** (file contents are not kept: each file holds its own
  path), so a skill whose steps depend on contents is not tested on them.
- **A skill stalled for three nights** is stored as retired `trial_failed` with evidence `insufficient`.
- **Sleep's `when` for the nervous sub-steps** judges a grant's expiry by the wall clock.
- **An HTTP write to a URL chosen from a page entity** records its value source as `text`.
- **`inference/jsonschema` has no match budget**; the nervous package no longer passes it a server's pattern.
- **Phone activations are `outward`** unless the phone app grant is `local_only` (ruling R-11).
- **The device mesh**: a device learns of a stop or a revocation at its next call (no push to devices); a skill copy
  on an offline device outlives a forget until the device reconnects (D-N8, recorded in GAPS); owner overrides in
  `mobile.env` are not read; `adb` from the host tools outside their container is not verified.
- **Cached action predicates** (the action cache's own checks) are not added to the step's checks.
- **Exploration** (discovering affordances and practising in the sandbox, SPEC 14.1) is not in the tree at 159288ae
  (being changed: see STATUS).

## 4. Security posture

**Controls.** One function decides every operation (`authority.decide`, 22 refusals in a fixed order, one grant per
operation; ADR-125). Values the model passes are references to the owner's words where it matters (ADR-126). Files
and terminal commands, and every MCP server, run in a bubblewrap sandbox: no network unless the chosen grant has it,
the home folder, `/run`, `/tmp` and the individual's own files hidden, capabilities dropped, a fixed environment
without the session bus or display. The browser resolves only the granted host, to one pinned address, and
checks every redirect hop; popups are closed, downloads cancelled, dialogs dismissed, file choosers refused and
service workers blocked. Images go only to a loopback
vision endpoint. The phone level talks only to a loopback serial unless the place is an enrolled device. The mesh
signs every message both ways and screens what may cross. Nothing acts while `halted` is set or the settings row
cannot be read; restore never brings back a revoked grant or a spent budget. Captures expire and go with a forgotten
task.

**The first review** (an independent read-only security review of the first two waves, against seven claims) found
0 critical, 3 high, 6 medium and 8 low findings. The highs: a newline in a parameter pressed Enter while the
operation was classed reversible; Control or Meta with Enter was not treated as a submit; desktop activations were
capped at `persistent`, so a Send button was allowed. The mediums included MCP error text that could carry a secret
into stored facts, a backtracking URL pattern match, cues matching nouns, an MCP server started before any decision,
and a latent `secret:` parameter bypass. Lane S1 fixed the three high, the six medium and seven of the low findings,
with tests (rulings R-9, R-10, X1, X2 came out of it); the state log does not record what became of the eighth low
finding. That review did not read the macOS providers, most of the AT-SPI and web structure code, or the loop.

**The second review** (an independent read-only review of 159288ae: the loop, runner, skills, trials, reflexes,
consolidation, regulation, mesh, gateway images, organs and the benchmark driver's grant seam) reported to the lead
while this page was written; its fixes were being made in separate lanes (being changed: see STATUS). Its findings
and what became of each are the lead's to add here.

SECOND REVIEW: results to be added by the lead

**Residual risks known now.**
- Within a grant, the model chooses which allowed operation to perform: a wrong but allowed operation (moving the
  wrong file of the folder to the trash, writing a wrong value into an allowed field) is bounded by the grant, the
  ceilings and the trash, not prevented.
- Argument filters and the injection scan only label or reduce; the controls are the objective ceiling, the single
  grant, the sandbox and the browser's host pinning (AMENDMENTS, principle of section A).
- `run` arguments, `call` arguments and `write` contents are composed by the model by nature; the sandbox, the
  tool's risk on the grant and the outward budget (0 by default) are what bound them.
- Two privacy events during the phone tooling lane, told to the owner: the practice phone had internet access until
  08:47 on 2026-12-10 (now dropped before boot), and adb ran for a few seconds with mDNS on.
- The mesh has no TLS; it is loopback only until an address is written by the owner.
