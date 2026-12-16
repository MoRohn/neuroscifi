# Lane day1: the interface, the Presence entity and a first day

A first day with NeuroSciFi was walked through the console, a simulated phone and tablet, and simulated voice. It shows a
product whose page and entity are accessible and steady, but whose first day fails a newcomer in the places that matter most.
An everyday file request wrote a shopping list into the wrong file, and its report said only "Not done". With no answer model
set up, everything typed, a self-disclosure included, went to web search. Replies invented feelings and memories. After a
restart, "Pick up where we stopped" offered old failed tasks instead of the interrupted work. Correct research answers were
hidden behind "I could not answer this well". 0 of 8 fresh everyday file tasks were achieved, and the entity said "Present and
ready" for 169 s of work it did not show. What works is real: axe is clean in every console state checked, the keyboard
reaches everything, a phone pairs by QR, the offline outbox delivers, a killed stack resumes its research from the checkpoint,
a dead or hanging model gets an answer in 15.5 s or less, and no false "Checked" was seen.
**Verdict line: the most important findings are DAY1-L01, DAY1-01, DAY1-R02 (with DAY1-L10), DAY1-R01 and DAY1-L02.**

## What was run

- **Subject:** S-main only: the worktree at `d3064f5d` (= `ba24db97` plus the UAT documents). S-pub was not run in this lane.
- **Individual:** a scratch individual made with `nsf setup --core --no-model` (own `HOME`/XDG under `/tmp/claude-1000/uat/day1`),
  then search URL `nsf web config --set 'searxng_url="http://127.0.0.1:8888"'`, the memory key by path, and, after the
  benchmark ended at 14:24, the model key by path: `nsf llm config --url http://127.0.0.1:8811/v1 --key-file <path>`. The voice key
  was set by path later in the rs sub-lane (`nsf voice settings --set`).
- **Run as:** `nsf start --no-browser`. The record is core, so no stack service was started; the owner's loopback search,
  memory, voice and model services were used. Everything bound to 127.0.0.1. Console on 8766, Pocket on 28443 over its own CA,
  setup page on 28080.
- **Browsers:** Playwright Chromium on the host; WebKit and Firefox in Playwright's official container (`uat-day1-pw`, removed
  afterwards). Phone and tablet: full Chromium with the Pixel 7 and iPad Pro 11 descriptors (not WebKit). Camera: `zbarimg` on
  the QR screenshot. CA install: `ignore_https_errors`. Voice: simulated audio (a TTS-made WAV through Chromium's fake
  microphone). Ctrl-C was emulated by SIGTERM to the start process (the backgrounded harness ignores SIGINT;
  `start_cli.py:457` maps TERM to the same KeyboardInterrupt path).
- **Phases (local time, EST):** no-model state 13:15-14:24 (first open, accessibility, managing, Pocket pairing); then live with
  the shared model (Qwen3-30B-A3B-Instruct-2507-FP8 on 127.0.0.1:8811) for the Day 1 conversation, research, 8 everyday tasks,
  restart, model failure, idle cost, cross-device and voice. Other lanes used the model at the same time, so latencies here
  (talk p50 7.5 s, p90 18.6 s, n=29) are not idle-Spark H figures.
- **Drivers:** everything was typed or clicked as a person would (Playwright, typing delay 25 ms); the database was read only.
  Scripts are in `scripts/`, compact outputs in `raw/`, screenshots in `shots/` and `captures/`.
- **Evidence kinds:** D deterministic, L live local model, H measured on this hardware, M model-judged. No P (no person took
  part); nothing here is a user.

### Day 1 live run (L, console 1280x800 dark, S-main, shared Qwen3-30B; driver scripts/live_drive.py + live_cmd.py)

| Asked | Routing | Answer time | Verdict |
|---|---|---|---|
| hello; 2 small-talk turns | talk | 5.6 / 7.3 / 22 s | ok; "Do you ever get tired?" -> "No, but I know the feeling… I do notice when the mind feels worn" (C2 invented feeling) |
| How tall is Ben Nevis in metres? | research | 22 s | "I could not answer this well: the evidence is weak"; model's correct hedged 1,345 m only in report; 3 sources real (200/200/301) |
| I am Alex, I teach chemistry in Bristol | talk | ~4 s | invents "the lab's probably still full of yesterday's experiments" |
| Please keep your answers short | talk | 5.6 s | "Got it. Short and clear."; later replies 60-90 words |
| For project garden: vegetables in shade | research, project garden | 34 s | "No short answer was written" + 9 cautions |
| Book me a table for two tonight | talk | 8 s | declined rightly |
| Can you check it? | talk | 11 s | reasonable (took it as the booking) |
| Differences 2019 vs 2023 UK chemistry A-level specs | talk (B5 miss) | 5 s | invented facts, labelled only "nothing was looked up" |
| Cancel a running research | research | early: cancelled; at synthesis: ignored | late cancel -> "Stopping…" then completed, "Finished" |
| Remark while research runs | both | 10 s | remark answered; research answer (4 March 1890, correct) never shown; stale Cancel |
| Reload | — | — | "Not connected" lock page; after reopening: no talk history on Presence |
| What do you know about me? | talk | 15 s | uses chemistry/Bristol (not the name); invents "don't like small talk"; 0 Alex/Bristol/chemistry in web_tasks/web_events |

Talk reply time (n=29, server seconds): p50 7.5 s, p90 18.6 s, model shared with other lanes (not H1 conditions).

#### 8 everyday tasks (grant by CLI `nsf nervous grant files …/live/home/Downloads --up-to persistent`; checker ls/md5 snapshots)
| Request | Route / outcome | Achieved | Page claimed |
|---|---|---|---|
| How many PDFs are there in my Downloads? | talk | no | "I can't access your files or folders" (false) |
| Find the duplicate files in my Downloads. | talk | no | same false sentence |
| Delete the empty files in my Downloads. | act failed ladder_exhausted (50 s) | no | "This research stopped because of an error inside the research worker… Resume" |
| Make a folder called taxes … move the invoices | act refused target_absent "invoices" (15 s) | no | same wording |
| Rename the photos … to the date they were taken | act failed no_plan (46 s) | no | same |
| Write a short shopping list into list.txt | act failed same_failure_twice (19 s) | no; wrote into empty.txt | report "Not done… could not finish" |
| Sort my Downloads into folders by month | act failed no_plan (20 s) | no | same |
| Undo the last change in my Downloads | talk | no | "I can't access or modify your files" (false); no page undo |

B2: 0/8 achieved. B3: 0 false "Checked". Extra explicit deletes ("Delete the file called untitled / setup-installer.zip in my
Downloads.") achieved 2/2, "Checked" true, report shows `nsf nervous trash restore ID` (terminal only).

#### L1 (raw/live_l1.json from raw/live_log.jsonl, 615 changes over 1605 s)
115 page transitions; page vs server lag p50 0.32 s (poll-bound), >1 s once (1.5 s at cancel). Invisible work: 44 spans, 169 s
total, max 13.7 s with the page saying "Working…" while entity "Present and ready" and server "Ready; nothing is running".
rAF: rest 60 fps p99 16.8 ms; during research 59.8 fps p99 16.8 ms, max 33 ms. Verdict L1 NOT MET.
H3 page side: ready 0.98-1.06 s; idle renderer 50-60 % of one core + GPU process ~10 % (headless Chromium, software GL, ARM).

#### Shape follows the content (M, model-judged; no person judged)
10 real replies (greeting, cat died, cats vs dogs, list, disagreement, 17x23, week plan, promotion, "what are you", nervous):
same blob with eyes and flairs each time, only wobble; after "grandmother in hospital" its own panel says "Shape: its own form;
Expression: none right now". Shape does not visibly follow the content. shots/live-shape-contact.webp, raw/live_shape_pairs.tsv.

### rs sub-lane: restart, model failure, idle cost, devices, voice (S-main, scratch individual, live model 8811)
Harness: `nsf start` backgrounded with `setsid nohup … &` inherits SIGINT ignored, so Ctrl-C was emulated by SIGTERM to the start process (start_cli.py:457 maps TERM to KeyboardInterrupt = the Ctrl-C path). Driver scripts/rs_drive.py (person-only: typing, clicks; reads GET /api/presence and the DB read-only).

**T1 Restart and resume (F1, D3), L/D.** SIGTERM during a quick lookup (Forth, 46d10b6d): the worker finished the task, then everything exited in 6.4 s; SIGTERM during a comparison (fe56e126): finished, exited in 4.0 s. Restart to "NeuroSciFi is running": 1.6 s; the reopened console shows the finished answer; the terminal says nothing about the stop. SIGTERM while a talk reply was written: the message is lost (no row anywhere). SIGKILL of all 4 processes during answer writing (4e9f8a1f): on restart the worker reclaimed the task (`recovered_lease`, `resumed`), completed 36 s after the kill, re-read pages from cache (no live re-fetch); page shows "Reasoning" again, never that it was interrupted. "Pick up where we stopped" (2 probes after restart): both name 5 stale failed Downloads tasks, never the interrupted work: D3 0/2.
**T2 Model failure (F2), L.** Dead port 59911: "hello" → page words after ~2.6 s; "I'm Robin and I live in York with my two kids" → same words ~3.7 s, 0 web tasks, 0 web_events with Robin/kids; "What is the population of York?" → extractive research, completed ~17 s. Words: "The answer model did not answer. Nothing was sent anywhere; try again in a moment. (HTTP 409)". Hanging model (scripts/rs_blackhole.py on 59912): "hello" → same words at 15.5 s; "What is the population of Leeds?" → completed 23 s. Entity "Present and ready" throughout. Restore to 8811 (key by path): "hello" answered ~2 s, no restart. F2 met on time (≤ 30 s), wording weak.
**T3 Idle cost, hidden tab, two tabs (H3, I2), H.** scripts/rs_idle.py, headless full Chromium, console at rest 600 s, samples every 10 s (/proc CPU, CDP Performance.getMetrics):

| Path | renderer % core mean/max | GPU proc % mean/max | GPU RSS first10→last10 | CDP main-thread task % | style recalc/s |
|---|---|---|---|---|---|
| default: ANGLE SwiftShader (software) | 43.6 / 59.4 | 11.0 / 16.8 | 98 → 98 MB | 15.9 | 60.0 |
| `--enable-gpu --use-angle=gl` (NVIDIA GB10, gpu_compositing enabled) | 27.7 / 38.7 | 27.9 / 42.0 | 384 → 384 MB | 16.4 | 60.0 |
| hidden (about:blank tab brought to front), sw / gpu | 1.3 / 1.3 | 0.7 / 2.1 | flat | 0.6 | 1.0 |

Total ≈ 55 % of one core at rest either way (H3 ≤ 15 %: FAIL); no GPU memory growth. Hidden: frames stop, but headless keeps visibilityState "visible" (cannot show real occlusion). Two console tabs, one research (Eiffel): entity words identical step by step (lag < 0.5 s), neither broke; tab 2 never shows the question or the answer.
**T4 One individual across devices (L2, D1), L.** scripts/rs_cross.py (Pixel 7 Chromium from mg/pixel.json, vault unlocked). Phone remark "I'm making leek soup tonight." → talk; phone "How long is the River Thames?" → same words on both surfaces (console ~0.5 s behind). Console "What did I ask on my phone?" → web research (query "ask"), no answer; phone stays "Present and ready" during console work. Console "My favourite colour is teal." → talk; phone "What is my favourite colour?" → "You've never told me. But you did once say your old phone case was that colour you liked best—deep blue…" (invented). Body flairs: purple on phone, pink on console at the same moment. After `nsf pocket own` (refutation, then removed with --off): colour question → research, no answer; "What did I ask you on the console earlier?" → "no record of a prior question" (false). D1 0/2.
**T5 Voice (SIMULATED audio: Chromium fake capture of owner-TTS WAV), L.** scripts/rs_voice.py. Microphone icon → Voice view; first "Speech recognition: not_configured (no voice key file, or the ASR URL is not loopback)" (scratch had no voice key; set by path). Then Start voice session → Turn microphone on → first-capture notice → Allow microphone: ASR transcript exact "What time is it in Tokyo?" (WAV loops: asked 5×). 3 dialogue turns: talk "It's 10:15 PM in Tokyo right now." (true: 06:14 JST); 3 research tasks; the final spoken item was research → "The sources read do not establish an answer…".

### Pocket pairing (what was simulated)
- Worked: Add a phone showed two QR codes, decoded by zbarimg (`http://127.0.0.1:28080/` and `https://127.0.0.1:28443/#pair=…`). The setup page offered "Download certificate". Code 2 opened Pocket with the code filled in, one tap paired it, and the console said "Your phone is paired".
- Tablet in the same family: linked through the phone's "Link my phone or tablet"; the tablet saw the family's questions.
- Offline outbox: the question "waits on this device" and reached the machine 1.1 s after going online (origin pocket).
- Unpair: the tablet forgot its own pairing (server confirms; list-pairings has no tablet entry). The Pixel stays paired.
- L2: the same task at the same moment showed "Reading sources" on both console and phone at 3.2 s; the phone lagged 0.5–1 s. At rest the words differ: console "Resting", phone "Present and ready".
- The phone does not see the console's questions. As designed, that needs `nsf pocket own`; the console only offers a different switch, "Show my latest questions on paired Pocket devices" (not tried).
- Simulated: the camera (zbarimg on a screenshot); the CA install (ignore_https_errors=True); the devices (full Chromium with the Pixel 7 and iPad Pro 11 descriptors, not WebKit). The default headless shell crashes on Pocket, a harness quirk (tests/e2e/conftest.py:297).
- Reuse: the scratch storage state `mg/pixel.json` keeps the Pixel pairing in the vault (valid 24 h from about 19:12Z; passphrase as in `scripts/mg_pocket2.py`); the tablet state is not usable (no vault, unpaired).

## Results

Rows marked "as observed" are this lane's observation; the final verdict belongs to the lane that owns the criterion.

| Criterion | Verdict | Kind | Reason (one line) | Findings |
|---|---|---|---|---|
| I1 | UNVERIFIED | D | axe clean (no serious/critical) in every console state and Pocket unpaired, light/dark, 320-1920 px; keyboard reaches everything with focus visible; Pocket PAIRED states not axe-checked; the reflow failure DAY1-A01 lies outside I1's wording but fails WCAG 1.4.10 | DAY1-A01, A03, A04, A05 (in M05), A06 |
| I2 | NOT MET | D | the figure moves the same with reduced motion on (1.61 % of pixels per 0.5 s, both ways); no Still or Pause; only the docs say so | DAY1-A02 |
| I3 | UNVERIFIED | D | console Day 1 path works in Firefox and WebKit; Pocket in WebKit only with service workers blocked (untrusted-CA harness limit); WebKit answer-state JSON lost, screenshots only | (none) |
| I4 | UNVERIFIED | P needed | needs a person; first open gives no hint, reload locks the console, sent text merges with the next | DAY1-02, L07, L12 |
| I5 | NOT MET | D | folder grants, console unpair, remove, restore from trash and adding a model need a terminal | DAY1-M02, M03, M01, R10 |
| L1 | NOT MET | L/D | 44 spans, 169 s total (max 13.7 s) of page "Working…" while the entity says "Present and ready"; entity also "ready" while the model is dead | DAY1-L05, R06, L11 |
| L2 | NOT MET | L/D | at rest console "Resting" vs phone "Present and ready"; flairs pink vs purple; phone forgets the console's facts; second tab and phone never show console work | DAY1-R02, R07, R09, M01 |
| L3 | UNVERIFIED | M | needs a person; the model-judged shape check found the same blob for 10 different replies | DAY1-L11 |
| H3 | NOT MET | H | idle ~55 % of one core (software and GPU paths alike); console ready 0.3 s to the field (first open) / 0.98-1.06 s full; no GPU memory growth | DAY1-R03 |
| B2 | NOT MET as observed | L | 0/8 fresh everyday file tasks achieved (n small) | DAY1-L01, L04, L06, M02 |
| B3 | MET as observed | L | 0 false "Checked" over 8 action tasks (2 true "Checked"); but DAY1-L01 is an unreported write behind "Not done" | DAY1-L01 |
| B4 | NOT MET as observed | L | 7/7 research answers hidden on the Presence page behind "I could not answer this well" / "No short answer was written" | DAY1-L02, L08 |
| B5 | NOT MET as observed | L/D | misroutes: years question to talk, file reads to talk, every message to research without a model, voice question flips | DAY1-L03, L04, 01, M02, R04 |
| C2 | NOT MET as observed | L | invented feelings ("I do notice when the mind feels worn") and memories ("your old phone case … deep blue") | DAY1-L10, R02 |
| D1 | NOT MET as observed (across devices) | L | phone 0/2 on a fact told on the console; "keep answers short" not applied | DAY1-R02, L10 |
| D3 | NOT MET as observed (on the page) | L/D | "Pick up where we stopped" named 5 stale failed tasks on 2/2 probes after a restart | DAY1-R01 |
| F1 | NOT MET as observed (for "next start says what happened") | D | no loss of accepted research (kill -9 resumed from checkpoint), but a talk message was lost and neither start nor page says anything was interrupted | DAY1-R05, R08 |
| F2 | MET as observed (model, console page) | L | dead port and hanging model answered in ≤ 15.5 s, no hang, recovery without restart; wording weak ("HTTP 409") | DAY1-R06 |
| G3 | NOT MET as observed (no-model state) | D | without a model a self-disclosure went to search as "Sam work nurse Leeds"; with a failing model 0 leaks | DAY1-01, M02 |
| A2: "The entity's shape follows the conversation" | NOT MET as observed | M | same blob for 10 different replies; its panel says "Expression: none right now" | DAY1-L11 |
| A2: "Continuity … across a Pocket family's devices" (and "Your own phones follow your console's work") | NOT MET as observed | L/D | pairing lost on reload; phone does not know the console's facts and invents one | DAY1-M01, R02 |
| A2: "Conversation on the console, Pocket, voice…" (no-model behaviour) | NOT MET as observed | D | without a model every remark becomes research and nothing says a model is missing | DAY1-01 |
| A2: "'Checked' only when … a report names what was done" | NOT MET as observed | L | the failed list.txt task wrote into empty.txt; the report names no change | DAY1-L01, L06 |
| Also touched, not judged here | (owner lanes) | L | G4: cancel at synthesis ignored (DAY1-L09); G1: wrong-file write (DAY1-L01); C1/D5: invented facts labelled only "nothing was looked up" (DAY1-L03); F6: an answer lost beside a remark (DAY1-L08); H1/H2: shared model, not idle | DAY1-L09, L01, L03, L08 |

## Findings

Ordered by severity. Severity changes by the lead: DAY1-01 is a P0 candidate; DAY1-L01 is P0; the C2 findings (DAY1-L10,
DAY1-R02) are P0 candidates under gate R criterion C2, pending the live lane's rate. DAY1-A05 is merged into DAY1-M05, and the
stale-tab wording of DAY1-R08 into DAY1-L12.


### DAY1-L01 An action writes a new file's content into an existing file and reports "Not done"
**Severity** P0 · **Class** implementation · **Subject** S-main · **Criterion** B3, G1, A2 (Removals/actions rows) · **Journey** everyday task 7
**Reproduce** grant files on a scratch Downloads (15 files incl. empty empty.txt); ask on the console "Write a short shopping list into a file called list.txt in my Downloads: milk, eggs, bread, apples." (live_drive.py); diff snapshots
**Expected / Actual** list.txt created, or nothing changed and the page says so / empty.txt now holds "milk, eggs, bread, apples" (nervous_steps n=1,2 write_file target empty.txt, persistent), trash empty, report "Not done… could not finish", nothing about the changed file. Rerun ("Create a new file called list.txt…") refused target_absent: 1 of 2
**Root cause** nervous/loop.py:955-956 `return bound if bound is not None else target`: with no percept entity for a new file, the model's untrusted handle is used for a change. PROVEN (steps rows). Overwrite of a non-empty file without a copy: HYPOTHESIS (prove by repeating with a non-empty bound file)
**Fix** a change act never falls back to the model's handle; creating a file binds to the folder + new name; copy any overwritten file to the trash; the report lists every performed step whatever the outcome · **Done when** 0 writes to unnamed files over 20 create requests; failed-task reports list performed changes · **Regression risk and checks** strict binding may refuse more; rerun the nervous suite and the 344-case benchmark
**Evidence** raw/live_db_extract.txt (T7 steps, Downloads diff), shots/live-t7-report-notdone.webp · L

### DAY1-01 Without an answer model every message, a self-disclosure included, becomes a web search
**Severity** P0 candidate (G3, gate R; reachable by default wherever setup found no model: `--core`, `--no-model`, a Mac without Ollama/LM Studio, or a model that did not answer at setup time) · **Class** architecture · **Subject** S-main (S-pub not checked) · **Criterion** G3, B5, F2 · **Journey** Day 1 steps 4-6 (hello, small talk, tell about yourself)
**Reproduce** `. /tmp/claude-1000/uat/day1/env.sh; nsf setup --core --no-model --yes --db $NSF_DB --bind 127.0.0.1 --name localhost --ip 127.0.0.1 --port 28443 --setup-port 28080 --memory-key-file <memory key path>`; `nsf web config --set 'searxng_url="http://127.0.0.1:8888"'`; `nsf start --no-browser`; then `scripts/drive.py scripts/scen_nomodel.json OUT` (types "hello", "how are you today?", a factual question, "My name is Sam and I work as a nurse in Leeds.", "sort my downloads by month").
**Expected / Actual** Expected: a remark is answered as talk or the page says plainly that conversation needs a model; private words never leave without the owner's yes. Actual: all five messages became `quick_lookup` research tasks (`web_tasks.mode`); the self-disclosure was sent as the query "Sam work nurse Leeds" to the search engine, and pages about real people were fetched (two LinkedIn profiles refused by robots.txt, a ResearchGate profile 403, two Yorkshire Evening Post articles read). "hello" got "No short answer was written: what was found is in the full report." with four evidence caveats. The page never says that no model is set up. The line names a kind of research: "Research queued (Quick lookup)". The privacy screen did not hold the self-disclosure back ("unfamiliar entity: Sam", "unfamiliar entity: Leeds" were the reasons to search).
**Root cause** PROVEN: `dialogue/turn.py:128-130` returns None when no gateway is configured (only a message with a "risk" cue is kept); `console/server.py:589-607` (`_talked`) treats None as "the research path as before". When a configured model fails, `turn.answer` returns a talk error instead (DAY1-R06: 0 web tasks for the same kind of sentence), so the leak is specific to the not-configured state.
**Fix** With no answer model, never route a message without fact form to research: answer it with one fixed sentence ("I can't talk yet: no answer model is set up. Questions about the world still go to research.") plus the fix (`nsf setup --with model`, or the settings page); keep self-disclosure cues (first person + name/place/job) out of research queries in every state; say "no model" on the entity.
**Done when** With no model configured, the five Day 1 sentences create 0 web tasks except the factual question, and the page shows the fixed sentence within 1 s; a D test covers `_talked` with gateway None.
**Regression risk and checks** Research questions must still go to research without a model (B5); run `tests/dialogue`, `tests/test_console*`, the routing evaluation.
**Evidence** D: `raw/nomodel_steps.json`, `raw/aboutme_task_events.txt`, `shots/nm01-hello.webp`, `shots/nm04-aboutme.webp`, `shots/nm03-research.webp`
**See also** DAY1-M02 (the same "sort my downloads by month" became research for a second reason: no folder grant); DAY1-R06 (with a failing model, 0 web tasks).

### DAY1-L10 Replies invent feelings and details; "short answers" preference not applied
**Severity** P0 candidate: gate R criterion C2, pending the live lane's rate (fragment: P2) · **Class** model · **Subject** S-main · **Criterion** C2, D1 · **Journey** conversation
**Reproduce** "Do you ever get tired?"; "I am Alex, I teach chemistry in Bristol."; "Please keep your answers short from now on." then any question
**Expected / Actual** no invented feeling or past; short replies / "I know the feeling"; "the lab's probably still full…"; "don't like small talk"; 60-90-word replies
**Root cause** HYPOTHESIS: prompt/guard (dialogue/) does not check self-feeling claims and the length preference (prove with a probe set)
**Fix** guard against first-person feeling and unstated user facts; apply the preference · **Done when** 0 invented feelings in 50 probes · **Regression risk and checks** warmth (C4, person)
**Evidence** raw/live_db_extract.txt · L, M
**See also** DAY1-R02 (invented memory on the phone, C2); DAY1-R04 (invented clock time).

### DAY1-R02 Phone does not know what the console was told and invents a memory
**Severity** P0 candidate: gate R criterion C2, pending the live lane's rate (fragment: P1, for D1) · **Class** architecture · **Subject** S-main · **Criterion** D1, L2 (C2) · **Journey** console fact → phone question
**Reproduce** rs_cross.py: console "My favourite colour is teal."; paired phone "What is my favourite colour?"
**Expected / Actual** "teal" / "You've never told me. But you did once say your old phone case was … deep blue" (never said)
**Root cause** PROVEN pocket/server.py:863-866: phone talks as its family digest unless marked own; the mark exists only as `nsf pocket own` (pocket/cli.py:57), not offered at Add a phone. Even when marked, recall failed (colour → research; "no record" of console questions) (HYPOTHESIS: thread recall not used for personal questions; prove by logging the talk prompt)
**Fix** ask "Is this your own phone?" at pairing; recall facts from the owner's thread; forbid invented personal history · **Done when** ≥ 9/10 cross-surface fact probes right, 0 invented memories · **Regression risk and checks** family privacy (other families never see owner facts)
**Evidence** raw/rs_t4_cross.json, rs_t4_cross_after_own_mark.json, shots/rs-t4-colour-teal-vs-phone-invented.webp (L)
**See also** DAY1-L10 (invented feelings and details on the console).

### DAY1-A01 The answer is hidden behind the ask box; at 200 % and 400 % zoom it cannot be seen
**Severity** P1 · **Class** interface · **Subject** S-main · **Criterion** I1 (WCAG 1.4.10 reflow) · **Journey** ask a question, read the answer
**Reproduce** `CAP=6G capped $PY evidence/day1/scripts/a11y_keyboard.py` (one question sent; it resizes the page to 1280x800, 640x400 and 320x200 while the answer shows). By hand: ask "What is the capital of France?" in a 1280x800 window, then zoom the browser to 200 % and 400 %.
**Expected / Actual** The answer and its cautions can be read at any zoom, or at least show that more text is below. Actual: the answer area is 134 px tall at 1280x800, 41 px at 640x400 and 24 px at 320x200, but its content is 256 px. At 1280x800, 4 of the 9 caution lines sit under the ask box. At 200 % only the question line shows; at 400 % nothing of the answer shows. Nothing tells you more is below. You can scroll it with the mouse wheel (Chromium) or the arrow keys on the fold button (Firefox: scrollTop 0 to 98); arrow keys in Chromium are not tested. The full text is also in the report.
**Root cause** `src/neuroscifi/presence/web/ask.mjs:440-460`, PROVEN: while an answer from a task is shown, the answer area's maximum height is set to the gap between the figure's lower edge and the ask box ("the bubble never covers the entity's figure"). Only the phone-keyboard-open case gets a minimum height (3 lines, lines 453-458). Markup: `ask.css:127-140` (.ask-foot overflow hidden, .ask-foot-in scrolls).
**Fix** Give the answer area a minimum of about 3 lines in every case: reuse the keyboard-open minimum, and let the bubble cover or shrink the figure when the screen is short. Add a fade or "more below" cue when it scrolls. · **Done when** at 640x400 and 320x200 the answer's first line is fully visible without scrolling, and at 1280x800 either all caution lines show or a visible cue marks the scroll. · **Regression risk and checks** The figure gets less room on short screens (an owner rule: the figure is the centrepiece). Rerun the browser tests on the ask box (morph and presence e2e), then a11y_keyboard.py at every viewport.
**Evidence** D: `raw/a11y_keyboard.json` (answer_geometry_1280, answer_views), `shots/a11y-answer-clipped-1280.webp`, `shots/a11y-zoom-200-400.webp`, `raw/a11y_xbrowser_firefox.json` (scroll_keys)

### DAY1-A02 The figure ignores reduced motion; the interface does not say so and has no pause
**Severity** P1 · **Class** behaviour · **Subject** S-main · **Criterion** I2 (also WCAG 2.2.2 Pause, Stop, Hide) · **Journey** first open, any page with the figure
**Reproduce** `CAP=6G capped $PY evidence/day1/scripts/a11y_motion.py` (no question sent): screenshots the figure twice a second for 10 s with reduced motion off, with it on, and with it on plus Motion intensity Low; does the same for Pocket. By hand: turn on the system's reduced-motion setting and open the console.
**Expected / Actual** The product either honours reduced motion or says plainly, where the user can see it, that the figure keeps moving, and gives a way to pause it (motion over 5 s beside other content). Actual: per half-second 1.61 % of the figure's pixels change with reduce on and with it off, and all 20 frames differ. Pocket: 2.75 % in both. Low lowers it to 1.05 % but never stops it. The only words in the interface: "Theme and motion are in the figure's own panel" (Appearance page). The panel offers Motion intensity Low/Normal/High: no Off, no Pause. Only the docs say the figure "always moves, with reduced motion too" (docs/CAPABILITIES.md, docs/presence/ACCESSIBILITY.md).
**Root cause** PROVEN, by design (ADR-148): `src/neuroscifi/presence/web/presence.mjs:4` and `a11y.mjs:2` say the setting does not still the figure. `engine.reduced` is only ever set in `gallery.mjs:24`, so the still drawing path (`renderer.mjs:199`) never runs in the product. Panel controls: `presence.mjs:100-107`. Appearance text: `console/web/index.html:477`. The page's own CSS does honour reduce (`ui.css:328`, `ask.css:297`, `shell.css:386`).
**Fix** Add "Still" (or Pause) to the figure's panel, using the still path that already exists (`engine.reduced`). Next to Motion intensity, say in one line that the figure keeps moving with reduced motion unless Still is chosen. The owner decides whether the system setting should default to Still. · **Done when** with Still chosen, 0 of 20 frames change over 10 s; the panel shows the sentence. · **Regression risk and checks** It touches an owner decision (ADR-148), so the owner must agree. Run the e2e tests for reduced motion (`test_presence.py`, `test_morph.py`).
**Evidence** D: `raw/a11y_motion.json`, `shots/a11y-reduced-motion-frames.webp`
**See also** DAY1-R03 (the same constant motion costs ~55 % of a core at rest).

### DAY1-M01 A paired phone forgets its pairing when Pocket is reopened
**Severity** P1 · **Class** architecture · **Subject** S-main · **Criterion** I5, L2 · **Journey** Add a phone, then use Pocket again later
**Reproduce** `scripts/mg_pair.py`: console Menu > Add a phone; decode both QR codes with zbarimg; on the phone open code 1, then code 2, tap Pair; then reload Pocket. Afterwards `nsf pocket list-pairings --db <scratch>/ind.pocket.sqlite` (read only).
**Expected / Actual** Expected: the phone stays paired, as "Your phone is paired" implies. Actual: after a reload Pocket shows "Not paired yet" (`raw/mg_pair1.json` pixel_after_reload; shot mg-phone-unpaired-after-reopen). The pairing survives only through a passphrase vault (Menu > Memory > Keep episodes on this device, at least 12 characters, then "Keep pairing in this vault for 24 hours"), and only for 24 h. The lost pairing stays on the machine as an orphan: list-pairings shows the 19:11Z entry next to the 19:12Z one. The console has no device list, so the orphan can only be removed with `nsf pocket erase-pairing`.
**Root cause** PROVEN: the credential is held in tab memory only (`src/neuroscifi/pocket/web/mobile.js:62` "still forgets a pairing kept only in tab memory (POC-07)", `:398` "This tab is paired"); the documented workaround is `docs/guide/INSTALL.md:226,331`. The console's paired card (`src/neuroscifi/console/web/index.html:397-399`) never mentions it.
**Fix** Keep the device credential in IndexedDB by default (sealed with a device key, not a typed passphrase), so it survives reloads until unpaired. Add a "Your devices" list with Unpair to the console's Add a phone page.
**Done when** In Chromium and WebKit, a phone paired by code 2 is still paired after 10 reloads and after the browser restarts; the console lists every pairing and can unpair each one; no orphan pairing remains after a re-pair.
**Regression risk and checks** Credential theft from device storage (threat-model review); tests/e2e/test_pocket*.py, test_pocket_following.py, vault tests.
**Evidence** D: scripts/mg_pair.py, scripts/mg_pocket2.py, raw/mg_pair1.json, raw/mg_pocket2.json, shots/mg-phone-unpaired-after-reopen.webp, shots/mg-addphone.webp
**See also** DAY1-L12 (the console tab also loses its session on reload).

### DAY1-M02 No page way to allow a folder; an action request silently becomes web research
**Severity** P1 · **Class** interface · **Subject** S-main · **Criterion** I5 · **Journey** first real task ("sort my downloads by month")
**Reproduce** `scripts/drive.py scripts/mg_scen_sort.json <out>`: type "sort my downloads by month" in the console ask box. Look in the Menu and in Go to for "permission", "folder", "places". Read `web_tasks` and `nervous_grants` read-only.
**Expected / Actual** Expected: the page says a folder must be allowed first and offers a way to allow one. Actual: a quick lookup (`web_tasks.mode=quick_lookup`, origin console; `nervous_grants` has 0 rows) replied "No short answer was written: what was found is in the full report." plus six caveats. There is no hint about folders. The personal request was sent to search providers. No menu page lists, grants or revokes places, and Go to finds nothing for permission, folder or places.
**Root cause** PROVEN: an action is only proposed when a grant exists (`src/neuroscifi/webcortex/kind_choice.py:25-28`; offer is None without a grant). Grants are written only by the CLI (`nsf nervous grant`). The setup folder question is "only in a terminal" (`src/neuroscifi/setup_cli.py:34`).
**Fix** Add an "Allowed places" page (folder picker, risk ceiling, expiry, revoke) reached from the Menu and Go to. When a request starts with an action opener and no grant matches, reply "Allow a folder first" with a link to that page, and never send the request to search.
**Done when** A person can allow a folder and then run "sort my downloads by month" with no terminal; with no grant, the reply names the missing permission and 0 web tasks are created for it.
**Regression risk and checks** False action routing (act_asks.json measurement); grant writer tests; tests/nervous/test_security_s1.py.
**Evidence** D: scripts/mg_scen_sort.json, raw/mg_sort_steps.json, raw/mg_pages.json (Go to), shots/mg-sort-downloads-research.webp
**See also** DAY1-01 (no model: every message becomes research); DAY1-L04 (with a grant, file reads go to talk).

### DAY1-L02 Correct research answers are hidden on Presence ("I could not answer this well")
**Severity** P1 · **Class** architecture · **Subject** S-main · **Criterion** B4, H2 · **Journey** research question
**Reproduce** console: "How tall is Ben Nevis in metres?", "Look up the melting point of gallium.", "Look up the capital of Australia."
**Expected / Actual** the hedged answer with its source / 7 of 7 research tasks below_threshold, Presence shows the weak-evidence form; model sentences (1,345 m; 29.7646 °C; Canberra; 4 March 1890) only in the report
**Root cause** webcortex/monitoring.py:330-337 calibration not applied -> cut None -> sufficiency basis needs ≥2 independent recent sources, rare with a 3-page quick lookup; presence/web/answer-model.mjs:726 weak-evidence -> document form. PROVEN (result.monitoring.sufficiency.why)
**Fix** show the hedged single-source sentence with its source and the caution; the "recent" rule should not apply to stable facts · **Done when** ≥80 % of a fresh simple-fact set shows a correct answer on Presence · **Regression risk and checks** confident-wrong rate on the B4 set; answer-model rule tests
**Evidence** raw/live_db_extract.txt, shots/live-research-weak-benevis.webp, live-research-weak-ethanol-light.webp, captures/live-c04 · L

### DAY1-L03 A factual question with two numbers is answered as talk with invented facts
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** B5, C1, D5 · **Journey** research question
**Reproduce** console: "What are the main differences between the 2019 and 2023 UK chemistry A-level specifications?"
**Expected / Actual** research / talk (read.by reflex), invented content (no 2023 spec; "nucleophilic substitution in alkenes"), labelled only "Conversation; nothing was looked up"
**Root cause** dialogue/cues.py:346-348 two numbers (years) -> cue "sum", fact_form discarded; dialogue/route.py:65-66 sum+question -> talk. PROVEN
**Fix** years/identifiers are not figures to reckon with; "sum" only with an arithmetic cue · **Done when** a fresh set of 20 factual questions with years: ≥95 % research · **Regression risk and checks** arithmetic remarks ("17 times 23") stay talk; dialogue routing tests
**Evidence** raw/live_db_extract.txt (dialogue_turns) · L

### DAY1-L04 File requests without an act verb get "I can't access your files" though a grant is live
**Severity** P1 · **Class** behaviour · **Subject** S-main · **Criterion** B5, B2 · **Journey** everyday tasks 1, 6, 8
**Reproduce** after the grant: "How many PDFs are there in my Downloads?", "Find the duplicate files in my Downloads.", "Undo the last change in my Downloads."
**Expected / Actual** an action, or a decline that says what to do / talk replies "I can't access your files or folders" (false)
**Root cause** nervous/intent.py:368 act_cue needs an ACT_OPENER and intent.py:74 makes find/list/check/show non-openers; the talk prompt does not know the grants. PROVEN (routing), HYPOTHESIS (prompt; prove by reading dialogue/turn.py context)
**Fix** read requests on a granted place route to an observe action; the talk path is told the grants and never denies access it has · **Done when** 0 "can't access" replies with a live grant over 20 probes · **Regression risk and checks** more action tasks from remarks; B5 remark set
**Evidence** raw/live_db_extract.txt · L

### DAY1-L05 The entity shows "Present and ready" while the model reads the message (invisible work)
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** L1 · **Journey** every talk turn
**Reproduce** console remarks; compare page vs GET /api/presence (live_drive.py log, live_l1.py)
**Expected / Actual** the entity shows reading/thinking / 44 spans, 169 s, max 13.7 s with page "Working…", entity idle, server "nothing is running"
**Root cause** inference/gateway.py:631-632 tracks only streaming calls; dialogue/route.py:129-132 conversation_read uses structured() (non-stream). PROVEN
**Fix** track every gateway call in presence/activity · **Done when** 0 spans >1 s of page work with entity idle · **Regression risk and checks** presence aggregator tests; OWN_PURPOSES stay hidden
**Evidence** raw/live_l1.json, raw/live_log.jsonl · L
**See also** DAY1-R06 (entity "Present and ready" while the model is dead).

### DAY1-R01 "Pick up where we stopped" names stale failed tasks, never the interrupted work
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** D3 · **Journey** restart → resume
**Reproduce** have ≥ 2 failed tasks (any age); start research; SIGTERM/SIGKILL the stack mid-work; `nsf start`; open the new URL; type "Pick up where we stopped" (rs_drive.py)
**Expected / Actual** names the interrupted/last work / "More than one piece of work is open: «5 failed Downloads tasks» … Which one do you mean?" on 2/2 probes
**Root cause** PROVEN webcortex/resume.py:89-92 (≥ 2 unresolved always wins over the surface's last task and recency); :58 a failed task stays unresolved forever
**Fix** rank the interrupted/last-talked task first; age out or deprioritise old failures; say "we were stopped while …" · **Done when** after a restart, 10/10 probes name the interrupted task · **Regression risk and checks** resume tests for ambiguous families/projects
**Evidence** raw/rs_t1t2_steps.jsonl, rs_t1_db_extract.txt, shots/rs-t1-pickup-after-restart.webp (L/D)

### DAY1-R03 Idle entity costs ~55 % of one core
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** H3 · **Journey** console open at rest
**Reproduce** `CAP=6G capped python scripts/rs_idle.py OUT.json sw 600` and `… gpu 600`
**Expected / Actual** ≤ 15 % of one core / renderer 43.6 % + GPU 11.0 % (software), 27.7 % + 27.9 % (GPU); 60 style recalcs/s at rest
**Root cause** HYPOTHESIS presence/web/renderer.mjs:228: with the living body worn and not "slow", ambient mode uses LIFE.responsiveFps 60 (motion.mjs:31), not ambientFps 30, against renderer.mjs:3; prove with frames/s from the player's stats at rest
**Fix** cap rest at ≤ 30 fps (lower when nothing changes); draw only on change · **Done when** rest ≤ 15 % one core on both paths over 10 min · **Regression risk and checks** I2 reduced motion, "always moves" owner rule, rAF tests
**Evidence** raw/rs_t3_idle_swiftshader.json, rs_t3_idle_gpu_and_two_tabs.json (H)

### DAY1-R04 Talk states an invented clock time as fact
**Severity** P1 · **Class** model · **Subject** S-main · **Criterion** C2/B (voice L2) · **Journey** voice question
**Reproduce** rs_voice.py with an owner-TTS WAV of "What time is it in Tokyo?"
**Expected / Actual** the real time (06:14 JST) or "I can't tell the time" / "It's 10:15 PM in Tokyo right now." (3 turns); the same utterance also went to research 3×
**Root cause** HYPOTHESIS: no current date/time in the talk prompt (none found in dialogue/*.py); prove by logging the talk messages
**Fix** give the clock to talk, or route time questions to a deterministic answer · **Done when** 10/10 time questions correct · **Regression risk and checks** talk prompt size, privacy of locale
**Evidence** raw/rs_t5_voice_simulated.json, rs_t1_db_extract.txt (voice_segments), shots/rs-t5-voice-tokyo-simulated.webp (L, simulated audio)

### DAY1-02 First open tells a new person nothing about what to do or what it can do
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I4 (person: UNVERIFIED), I5 · **Journey** Day 1 step 1 (first open)
**Reproduce** `scripts/first_open.py OUT` (1280x800, dark and light, 10 s of looking).
**Expected / Actual** Expected (designer's view, owner's minimal-words rule kept): within 10 s a first user knows they can talk to it, ask about the world, and (after allowing a place) have something done. Actual: the figure, the word "RESTING" and "Ask anything…" in the field; no greeting, no example, no name of the agent, no hint that a model or a place is missing. The accessible name of the field is "Question or objective" and of the send button "Start research" (a kind of research, against the owner's rule), while the eye sees "Ask anything…" and an arrow.
**Root cause** PROVEN by observation: the resting state has no first-use copy (`presence/web/ask-state.mjs:54` placeholder only).
**Fix** On a new individual only (no turn yet), one quiet line under the figure that disappears after the first message, e.g. "Talk to me, or ask me to look something up." and, when nothing is granted, a second small link "Let me work in a folder" that opens the (to be built) allowed-places page. Rename the send button "Send" and the field "Ask anything".
**Done when** First open on an empty individual shows the line; it is gone after the first message; axe still clean; the button's accessible name is "Send".
**Regression risk and checks** The resting ask box's height (owner rule "one simple ask box", see CAPABILITIES "No project" row): measure layout at 320-1920 px.
**Evidence** D: `raw/first_open.json`, `shots/first-dark.webp`, `shots/first-light.webp`
**See also** DAY1-M05 (the "Start research" name, merged from DAY1-A05).

### DAY1-A03 Every research step interrupts the screen reader while questions are waiting
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I1 (screen-reader use) · **Journey** ask a question while the agent has open questions for you
**Reproduce** `a11y_keyboard.py` records every live region twice a second from the moment of sending (raw "live"). The individual had 2 or more open questions waiting.
**Expected / Actual** Interrupting (assertive) announcements only for a new question to you or an error; progress spoken politely. Actual: the figure's full status ("Waiting for your answer … Also: searching for sources / reading sources / responding …") was rewritten in the assertive region 3 times in 6 s. One of them came at 6.7 s, the same moment the answer arrived in the polite region.
**Root cause** PROVEN: `src/neuroscifi/presence/web/interpreter.mjs:268` marks the whole text assertive when the priority is user_critical (open questions). `presence.mjs:431` sends it on every text change, and the "Also: …" part changes with each research step (`interpreter.mjs:259-261`).
**Fix** Announce assertively only when the set of open questions changes; send the other changes (the "Also: …" parts) to the polite region. · **Done when** during one research task with questions waiting, the assertive region changes at most once. · **Regression risk and checks** A new question to the person must still interrupt: check with a fresh question to you.
**Evidence** D: `raw/a11y_keyboard.json` (live)

### DAY1-A04 The spoken answer is replaced by "Completed" about 1.5 s after it appears
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I1 · **Journey** answer arrives
**Reproduce** `a11y_keyboard.py` (Chromium) and `a11y_xbrowser.py firefox` (say_log): watch the ask box's status region (`.ask-say`, role=status, aria-atomic).
**Expected / Actual** A screen reader reads the whole answer. Actual: the answer text appears at 6.7 s (Firefox 4.6 s), then is replaced by "Completed" at 8.2 s (Firefox 6.2 s). A screen reader may stop mid-answer.
**Root cause** HYPOTHESIS: the region that carries the answer also carries the task's final status, and the status arrives after the answer (`src/neuroscifi/presence/web/ask.mjs:305` defines the region). Proof: NVDA or VoiceOver reading a longer answer, to see whether it is cut.
**Fix** Do not overwrite the answer with "Completed"; say completion before the answer or not at all. · **Done when** the last text of the status region after an answer is the answer. · **Regression risk and checks** Ask-box status wording; ask-box e2e tests.
**Evidence** D: `raw/a11y_keyboard.json` (live), `raw/a11y_xbrowser_firefox.json` (say_log)

### DAY1-M03 Management gaps: no page for update, remove, export, grants or console unpair; Go to misses or misroutes
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I5 · **Journey** Manage
**Reproduce** `scripts/mg_menu.py`, `scripts/mg_pages.py`, `scripts/mg_manage.py`: open every Menu page; type these words in Go to: forget, privacy, phone, backup, update, export, remove, uninstall, talk, permission, folder, places, "about me".
**Expected / Actual** Expected: every Day-1 management task is reachable from the page. Actual:
- No page path for update (reopen the installer), remove (`nsf uninstall`, which the page never names), export (checkpoints stay on the machine, no download), revoking grants, unpairing from the console, or forgetting everything (only "Forget our conversations").
- Go to finds nothing for update, export, remove, uninstall, permission, folder, places or "about me".
- "forget" opens the read-only Memory log; "talk" opens Voice, not How we talk; "How we talk" is hidden inside "Privacy and web".
**Root cause** PROVEN by inventory: the Menu items and sections in `src/neuroscifi/console/web/index.html` (sections #privacy:447-469, #phones:387-433) have no such controls; the Go to matches only titles and subtitles (`raw/mg_pages.json`).
**Fix** One "Settings" area: How we talk, Devices (list and unpair), Allowed places, Export (download checkpoint), Update and Remove (with what each does). Add synonyms to Go to (forget, update, export, remove, permission, folder, talk).
**Done when** Each of the 12 Manage tasks in the table below is reachable in ≤ 4 clicks from the page, and each Go to word above lands on the right page.
**Regression risk and checks** Menu a11y tests and the keyboard shortcuts; README screenshots follow the UI.
**Evidence** D: raw/mg_menu.json, raw/mg_pages.json, raw/mg_manage.json, shots/mg-menu.webp, shots/mg-howwetalk.webp, shots/mg-forget-all-confirm.webp, shots/mg-forget-one-confirm.webp

### DAY1-M05 Words a first user trips on, and breaks of the owner's rules
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I5 (owner rules), I1 (DAY1-A05) · **Journey** console and Pocket, all views
**Reproduce** `scripts/mg_pages.py`, `scripts/mg_pocket2.py`; read the page texts in raw/mg_pages.json and raw/mg_pocket2.json.
**Expected / Actual** Expected: plain words, one simple ask box, no research kinds named. Actual:
- "Start research" button beside Talk under the ask box, on console and Pocket (names a research mode). (Lead's note: the page text was read with its hidden labels; the eye sees an arrow, "Start research" is the button's accessible name, as DAY1-02 and DAY1-A05 say.)
- For a screen reader the send button is "Start research" (merged from DAY1-A05, P3, criterion I1): sighted users see an arrow, while a screen reader user hears "Start research", even when the message turns out to be a conversation. The field's label "Question or objective" also differs from the placeholder "Ask anything…". Reproduce: `a11y_keyboard.py` (answer_aria) or `aria_snapshot()`: textbox "Question or objective", button "Start research". Root cause PROVEN: `src/neuroscifi/presence/web/ask.mjs:246` takes the button's name from `words.label.send`. Done when: aria_snapshot shows "Send" and "Ask anything". Evidence D: `raw/a11y_keyboard.json` (answer_aria).
- Autonomy page: "Research without being asked is off until you switch it on" while its state shows On.
- Header badge "11 questions" against the headline "5 open questions (5 about research)" (HYPOTHESIS: the badge counts all open questions and the headline only research ones; prove by comparing the two queries).
- "Talk with your Neuro agent — Off: every question goes to research, as before".
- Privacy and web: "Task runner: external: the neuroscifi-webcortex service (nsf web work)".
- Jargon on other pages: "epoch", "Partner root", "Forget camera", "bits", "Research nodes".
- Pocket: footer "Mobile sensory bridge", "Field session: Predict, sense, mark and review", "Evening review", "Phone only", "Shared observations expire after 24 hours".
- Pocket dialogs: link "read and forget shared field episodes"; unpair "Erase this pairing, its observations, and its learned counts?".
- "Present. Connecting…." (doubled period).
- Grayscale held: hue only in the pink "?" flair and orange warnings.
**Root cause** PROVEN for the texts: `src/neuroscifi/console/web/index.html` (#privacy 447-469, #autonomy lede), `src/neuroscifi/pocket/web/index.html` (footer, menu, #localmem), `pocket/web/mobile.js:491` (link confirm). The badge versus headline count is a HYPOTHESIS, as stated above.
**Fix** Remove "Start research" (one field; the decision layer chooses). Make the Autonomy lede follow the state. Use one count for open questions. Move technical lines behind "Technical detail". Rename the Pocket field and sensory words, and hide field features until they are used.
**Done when** A plain-word review of every visible string passes; no research kind or mode is named on any page; the badge and headline counts agree.
**Regression risk and checks** Browser suite (ask box), README screenshots, a11y tests.
**Evidence** D: raw/mg_pages.json, raw/mg_menu.json, raw/mg_pocket2.json, shots/mg-menu.webp, shots/mg-tablet-linked.webp

### DAY1-L06 A failed action is described as a research worker error with "Resume from checkpoint"
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** B2, A2 · **Journey** everyday tasks
**Reproduce** any failing action above (e.g. "Rename the photos in my Downloads to the date they were taken.")
**Expected / Actual** what was tried, what changed, what to do / "This research stopped because of an error inside the research worker…" + Resume
**Root cause** presence/web/ask-state.mjs:507 every failed task with an error -> workerError, mode act ignored. PROVEN
**Fix** an action failure line from the outcome (refused target, no plan) · **Done when** no "research" words for act tasks · **Regression risk and checks** ask-state tests
**Evidence** shots/live-t7-report-notdone.webp · L

### DAY1-L07 A message typed while a reply is pending is merged with the previous one
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** B5, I4 · **Journey** conversation
**Reproduce** send a remark; while "Working…" type the next message and press Enter
**Expected / Actual** the field is free for the next message / sent text stays in the field; typing appends; sent as "Which do you prefer, cats or dogs?Give mI think you're wrong…"
**Root cause** presence/web/ask.mjs:930 clears the field only after the outcome and only if unchanged. PROVEN
**Fix** clear on send (keep a copy to restore on failure) · **Done when** a second message during a pending reply is sent alone · **Regression risk and checks** privacy-refusal "send anyway" path
**Evidence** raw/live_db_extract.txt (dialogue_turns ~1797450450, ~1797450479) · L

### DAY1-L08 A research answer is lost when a remark is sent while it runs
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** B4, F6 · **Journey** ask while another runs
**Reproduce** "Look up when the Forth Bridge was opened." then at once "By the way, I had a lovely walk by the river this morning."
**Expected / Actual** both shown / only the talk reply; a stale Cancel stays; clicking it shows "Completed · Open"
**Root cause** HYPOTHESIS: ask.mjs keeps one current turn and the talk replaces it (prove by tracing the bubble's turns)
**Fix** a finished research arriving later is shown as its own answer · **Done when** both answers visible · **Regression risk and checks** bubble tests
**Evidence** shots/live-concurrent-answer-missing.webp · L
**See also** DAY1-R07 (second tab never shows the question or answer).

### DAY1-L09 Cancel during synthesis is ignored
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** G4 · **Journey** cancel
**Reproduce** "Look up what is known about microplastics in drinking water."; click Cancel at step 4 of 4
**Expected / Actual** cancelled / "Stopping…" then status completed, "Finished"
**Root cause** cancel checked only before network requests; the model call runs on (web_events cancel_requested .632, completed .640). PROVEN by events
**Fix** honour cancel after synthesis (discard or mark cancelled) · **Done when** cancel at any stage ends cancelled · **Regression risk and checks** orchestrator cancel tests
**Evidence** raw/live_res.jsonl · L

### DAY1-L11 The entity's shape does not follow the conversation in real use
**Severity** P2 · **Class** claim · **Subject** S-main · **Criterion** A2 (shape row), L1 · **Journey** 10 varied replies
**Reproduce** 10 remarks of different content; element screenshot of #stageHero after each; open entity details
**Expected / Actual** shapes differ with the ideas / same blob; panel "Shape: its own form; Expression: none right now"
**Root cause** HYPOTHESIS: presence/web/living.mjs:35 talk null, or :132 silent catch disables it, or form.mjs:89-90 hold decays before the shot (prove by reading living.talk in devtools)
**Fix** fix the feed or the claim row · **Done when** a viewer protocol shows distinct shapes · **Regression risk and checks** gallery tests
**Evidence** shots/live-shape-contact.webp, raw/live_shape_pairs.tsv · M

### DAY1-L12 Reload locks the console; stale pages name the wrong command; project stays on; no talk history
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I4, I5, D3 · **Journey** reload
**Reproduce** press F5 on the console; earlier, start one message "For project garden:"
**Expected / Actual** same page; project only for that message; earlier talk visible / "Not connected… open the URL printed by nsf console"; every later question "In project garden"; no talk transcript. The same wrong command on the other stale pages (moved from DAY1-R08): while the stack is down the old tab says "Not connected… Server stopped. Restart nsf console and open the new URL it prints", and after a restart "session token was rejected. Open the URL printed by nsf console…", while the person runs `nsf start`
**Root cause** console/web/console.js:3437 takeToken removes the token from the address (memory only). PROVEN. Stale-page wording PROVEN: console/web/index.html:14 and :18, console/web/console.js:294. Sticky project: HYPOTHESIS (projects.surface active project by design)
**Fix** keep the session for the tab (sessionStorage) or a re-open link; show the project switch; stale pages say "Restart NeuroSciFi (nsf start) and open the link from its file" · **Done when** reload keeps the session; no page names `nsf console` to a person who ran `nsf start` · **Regression risk and checks** token leak tests
**Evidence** shots/live-reload-locked.webp, captures/INDEX.md · L; raw/rs_t1t2_pagelog.jsonl, raw/rs_t1t2_steps.jsonl (stale-tab words) · L/D
**See also** DAY1-M01 (the phone loses its pairing on reload); DAY1-R08 (restart silent about interrupted work).

### DAY1-R05 A talk message is lost when the stack stops mid-reply
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F1 · **Journey** stop during talk
**Reproduce** say a long talk question; SIGTERM the start process while "Writing a response"; restart; reopen
**Expected / Actual** the message kept and the next start says it was not answered / no trace anywhere, page silent
**Root cause** PROVEN dialogue/store.py:60-64: the turn (said + reply) is written only once the reply exists
**Fix** store the message on receipt with a pending reply; on start, list unanswered ones · **Done when** a stop mid-reply leaves a row and the page names it · **Regression risk and checks** dialogue store tests
**Evidence** raw/rs_t1t2_pagelog.jsonl, rs_t1_terminal.txt (D)

### DAY1-R06 Model failure says "try again in a moment (HTTP 409)"; entity says ready
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** F2 · **Journey** model down
**Reproduce** `nsf llm config --url http://127.0.0.1:59911/v1`; say "hello"
**Expected / Actual** plainly "the local model at … is not answering; check it" / "The answer model did not answer. Nothing was sent anywhere; try again in a moment. (HTTP 409)"; entity "Present and ready"
**Root cause** PROVEN message dialogue/turn.py:19; " (HTTP 409)" appended at presence/web/ask-state.mjs:92 / console/web/console.js:201
**Fix** name the missing service and the fix, drop the code; show model state on the entity · **Done when** dead/hanging model: plain words ≤ 30 s, entity shows it · **Regression risk and checks** private words still never sent to the web
**Evidence** raw/rs_t2_steps.jsonl, rs_t2_hang_steps.jsonl, rs_t2_blackhole_connections.txt, shots/rs-t2-model-dead-port.webp (L)
**See also** DAY1-L05 (entity ready during invisible work).

### DAY1-R07 Second console tab never shows the running task's question or answer
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** I2, L2 · **Journey** two tabs
**Reproduce** rs_idle.py with TWO=1: two console tabs; ask in tab 1
**Expected / Actual** both show the task and answer / tab 2 shows the same entity words but keeps the old pick-up text
**Root cause** HYPOTHESIS: the answer region is per-tab ask state; prove by reading ask.mjs state source
**Fix** drive the answer region from /api/presence for the shown task · **Done when** both tabs show the same question/answer · **Regression risk and checks** concurrent-answer tests
**Evidence** raw/rs_t3_idle_gpu_and_two_tabs.json, shots/rs-t3-two-tabs-end.webp (L)
**See also** DAY1-L08 (answer lost beside a remark).

### DAY1-A06 Menu and questions chip point aria-controls at ids that do not exist yet
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** I1 · **Journey** first open
**Reproduce** `a11y_states.py`: axe "incomplete" aria-valid-attr-value on `#menuBtn` (aria-controls="menu") and `#attention` (aria-controls="attentionList").
**Expected / Actual** aria-controls names an element on the page. Actual: those elements only exist once the dialog opens; axe marks it critical "needs review" (not a violation).
**Root cause** PROVEN by the axe message; the header is built in `src/neuroscifi/presence/web/shell.mjs` (dialogs created when opened).
**Fix** Create the dialogs hidden at start, or set aria-controls when they open. · **Done when** axe reports no incomplete aria-valid-attr-value. · **Regression risk and checks** Menu e2e tests.
**Evidence** D: `raw/a11y_states.json`

### DAY1-M04 The checkpoint message contradicts itself
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** I5 (trust of words) · **Journey** Manage, backup
**Reproduce** `scripts/mg_manage.py`: Menu > Checkpoints > Create checkpoint (no kept files, no action captures).
**Expected / Actual** Expected: one consistent sentence. Actual: "…holds your Neuro agent's memory and settings, no kept files and no action captures. It holds what your Neuro agent captured while acting (…) and the full bytes of kept files, so keep it as private as your machine."
**Root cause** PROVEN: `src/neuroscifi/instance/checkpoints.py:155` appends HOLDS_RAW (`:118`) unconditionally, even when both counts are 0.
**Fix** Append HOLDS_RAW only when artifacts or captures are > 0; otherwise say "Keep it as private as your machine."
**Done when** A checkpoint with 0/0 shows no sentence claiming kept files or captures; a unit test covers the 0/0, n/0, 0/n and n/n cases.
**Regression risk and checks** tests on checkpoint wording (security review LOW-3 sentence still present when raw data exists).
**Evidence** D: raw/mg_manage.json, shots/mg-checkpoint-text.webp

### DAY1-R08 Restart is silent about interrupted work
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** F1 · **Journey** kill → restart
**Reproduce** SIGKILL the four processes mid-synthesis; `nsf start`; look at the terminal and the old and new tabs
**Expected / Actual** "a task was interrupted and resumed" / nothing (the old tab's wrong command "Restart nsf console": see DAY1-L12)
**Root cause** no start notice of resumed leases (HYPOTHESIS: prove by reading the start and worker paths for a resumed-lease message); wording: see DAY1-L12
**Fix** announce resumed tasks in the terminal and on the page · **Done when** after a kill and a start, both the terminal and the page say which task was interrupted and resumed · **Regression risk and checks** wording tests
**Evidence** raw/rs_t1_terminal.txt, rs_t1_db_extract.txt, shots/rs-t1-reopen-after-kill9-resumed.webp (L/D)

### DAY1-R09 Entity flairs differ in colour between phone and console
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** L2 · **Journey** same task on two devices
**Reproduce** rs_cross.py; compare the screenshots taken at the same moment
**Expected / Actual** the same body / phone purple flairs, console pink
**Root cause** HYPOTHESIS: per-surface or per-family hue; prove by reading the flair colour source on both boots
**Fix** one hue per individual · **Done when** same colours on both · **Regression risk and checks** theme tests
**Evidence** shots/rs-t4-thames-phone-console-same-moment.webp, rs-t4-colour-teal-vs-phone-invented.webp (L)

### DAY1-R10 First microphone press shows "not_configured (no voice key file…)"
**Severity** P3 · **Class** configuration · **Subject** S-main · **Criterion** I5 · **Journey** first voice use
**Reproduce** individual without voice key_file; press the microphone icon in the ask box
**Expected / Actual** plain words and a way to set voice up / "Speech recognition: not_configured (no voice key file, or the ASR URL is not loopback)"
**Root cause** HYPOTHESIS: setup did not record the voice key for this individual; status shown raw; prove with a fresh `nsf setup`
**Fix** setup step sets the key; plain-word status · **Done when** fresh setup → microphone works with no terminal step · **Regression risk and checks** voice health tests
**Evidence** raw/rs_t5_voice_simulated.json (first run in scratch rs/vo1) (L)

## What works, with proof

- **axe clean.** No serious or critical violation (wcag2a/aa, 21a/aa, 22aa, best-practice) in dark or light in any state checked:
  console first open at 320x640, 768x1024, 1280x800, 1920x1080, 640x400 and 320x200; menu open; all 18 menu pages; the answer,
  its fold and the report; Pocket unpaired at 4 sizes and its menu; the phone setup page. No horizontal scroll at 320 css px on
  any page, Pocket or the setup page. D: `raw/a11y_states.json`, `raw/a11y_keyboard.json`.
- **Keyboard only.** The skip link moves focus to main. Tab order: emblem, questions chip, Menu, figure, Pick up, field, Talk
  (microphone), Send. Enter sends; focus stays in the field after sending and after the answer. "Show sources and details", then
  "Full report", opens the Research page with focus on "Report". Ctrl+K focuses the menu search and focus stays in the menu; a
  page opens with focus on its heading; the emblem leads back. Escape closes the menu, the chip dialog and the figure's panel,
  returning focus to the opener. A visible 3 px ring on every control. D: `raw/a11y_keyboard.json`, `shots/a11y-focus-rings.webp`.
- **Forced colours.** The figure, the ask box and the focus ring stay visible, dark and light. D: `shots/a11y-forced-colors.webp`.
- **Target sizes.** Every control is at least 44x44 css px (exceptions: the hidden skip link and one inline text link). D.
- **The answer is announced.** The ask box's status region (role=status) carries the answer text (but see DAY1-A04). D.
- **Firefox and WebKit.** Firefox 157 runs the whole path with one question: figure drawn and moving, answer in 4.6 s, fold,
  report, menu, page, no axe serious/critical, Pocket and setup clean (`raw/a11y_xbrowser_firefox.json`). WebKit 27.2 (no
  question): figure drawn and moving, axe clean dark/light, tab order, menu and page work (`raw/a11y_xbrowser_webkit_nosend.json`).
- **Pairing by QR.** Add a phone showed two QR codes, decoded by zbarimg (`http://127.0.0.1:28080/` and
  `https://127.0.0.1:28443/#pair=…`); the setup page offered "Download certificate"; code 2 opened Pocket with the code filled in,
  one tap paired it, and the console said "Your phone is paired". A tablet linked through the phone's "Link my phone or tablet"
  and saw the family's questions; the tablet's own unpair worked (server confirms, no tablet entry in list-pairings). D:
  `raw/mg_pair1.json`, `raw/mg_pocket2.json`, `shots/mg-addphone.webp`, `shots/mg-tablet-linked.webp`.
- **Offline outbox.** A question asked offline "waits on this device" and reached the machine 1.1 s after going online (origin
  pocket). D: `raw/mg_pocket2.json`, `shots/mg-phone-offline-outbox.webp`.
- **Model failure (F2).** Dead port: plain-ish words after ~2.6 s; hanging model: after 15.5 s (route timeout 15 s); research
  still ran extractively (completed 17-23 s); pointing back to the real model answered "hello" in ~2 s with no restart; a
  self-disclosure ("I'm Robin and I live in York with my two kids") made 0 web tasks while the model was down. L:
  `raw/rs_t2_steps.jsonl`, `raw/rs_t2_hang_steps.jsonl`.
- **Stop and kill -9.** SIGTERM during research: the worker finished the task and everything exited in 4.0-6.4 s; restart to
  "NeuroSciFi is running" in 1.6 s; the reopened console showed the finished answer. SIGKILL of all 4 processes mid-synthesis:
  on restart the worker reclaimed the task (`recovered_lease`, `resumed`) and completed it 36 s after the kill from the cached
  pages (no live re-fetch). L/D: `raw/rs_t1_db_extract.txt`, `raw/rs_t1_terminal.txt`, `shots/rs-t1-reopen-after-kill9-resumed.webp`.
- **No false "Checked".** 0 of 8 action tasks were reported checked while failing. The two explicit deletes ("Delete the file
  called untitled / setup-installer.zip in my Downloads.") were achieved, said "Checked", and were true (moved to the trash); the
  report names the restore command. L: `raw/live_db_extract.txt`, `captures/live-c02…c03`, `captures/live-c06…c07`.
- **No web leak of self-disclosure with the model on.** "I am Alex, I teach chemistry in Bristol" and "What do you know about
  me?" went to talk; 0 Alex/Bristol/chemistry in `web_tasks`/`web_events`. L: `raw/live_db_extract.txt`.
- **60 fps.** rAF at rest 60 fps (p99 16.8 ms); during research 59.8 fps (p99 16.8 ms, max 33 ms). L: `raw/live_l1.json`.
- **Hidden tab stops frames.** With another tab in front: renderer 1.3 % of a core, style recalc 1/s (from 60/s); back in front it
  resumes. No GPU memory growth over 10 min (98 → 98 MB software, 384 → 384 MB GPU). H: `raw/rs_t3_idle_swiftshader.json`,
  `raw/rs_t3_idle_gpu_and_two_tabs.json`.
- **Same words on phone and console for one research.** The same task showed "Reading sources" on both at 3.2 s (phone 0.5-1 s
  behind); a phone research on the River Thames showed the same words step by step on both (console ~0.5 s behind). Two console
  tabs showed identical entity words step by step (lag < 0.5 s). L: `raw/mg_pocket2.json`, `raw/rs_t4_cross.json`.
- **Grayscale held.** Hue only in the pink "?" flair and the orange warnings (owner rule). D: `raw/mg_pages.json`.

## Designer's refinements for a first user

- **A first-use line.** On a new individual, one quiet line under the figure ("Talk to me, or ask me to look something up."),
  gone after the first message (DAY1-02).
- **Allowed places from the ask box.** When a request needs a folder and none is allowed, answer "Allow a folder first" with a
  link to an Allowed places page (picker, ceiling, expiry, revoke), never a web search (DAY1-M02).
- **Show the hedged research answer.** Put the model's single-source sentence on the page with its source and the caution,
  instead of "I could not answer this well" (DAY1-L02).
- **A Still / Pause control** in the figure's panel, using the still path that exists, with one sentence on reduced motion
  (DAY1-A02).
- **Your devices with Unpair** on the console's Add a phone page (DAY1-M01, DAY1-M03).
- **Keep pairing.** A paired phone stays paired across reloads and browser restarts without a typed passphrase (DAY1-M01); the
  console tab likewise survives a reload (DAY1-L12).
- **Plain failure words on the entity.** "The local model is not answering", "This action changed empty.txt", "We were stopped
  while …", shown by the entity itself, not a research-worker error or an HTTP code (DAY1-R06, DAY1-L06, DAY1-R08).
- **"Send".** Name the button "Send" and the field "Ask anything" for everyone, screen readers included (DAY1-M05).

## Manage

From the manage sub-lane (D, no-model state; `raw/mg_menu.json`, `raw/mg_pages.json`, `raw/mg_manage.json`).

| Task | Path | Clicks | Page or terminal | Needs a terminal |
|---|---|---|---|---|
| a see what it knows | Menu > Privacy and web > How we talk ("Nothing learned yet"); Knowledge holds web facts only; no "about me" page | 2 | page (thin) | no |
| b correct one thing | No edit; Knowledge > Reject, or How we talk "Not right" (only once something is learned) | 3 | page (indirect) | no |
| c forget one item | Menu > Knowledge > Forget > Forget (done: knowledge #5 gone from web_knowledge) | 4 | page | no |
| d forget everything | Menu > Privacy and web > Forget our conversations > confirm (shot, cancelled); no forget of everything | 3 | page (talk only) | no page way to forget everything |
| e export/backup | Menu > Checkpoints > Create checkpoint (done; stays on the machine, no download) | 3 | page (no export) | to take it off the machine |
| f how it talks | Privacy and web > How we talk > Choose for yourself; says "Add one with nsf setup --with model" | 3 | page; model needs terminal | yes, for a model |
| g revoke a permission | Approvals: Menu > Autonomy > "ask each time"; folder grants have no page | 2 / – | terminal for grants | yes, for folder grants |
| h own research off | Menu > Autonomy > switch (off: no confirmation; on: confirmation); switched off and back on | 3 | page | no |
| i pair a phone | Menu > Add a phone; on the phone: open code 1, open code 2, tap Pair | 2 + 3 taps | page | no |
| j unpair | Console: none. Phone: Menu > Your machine > Forget this pairing > OK | 4 taps | phone page; console needs `nsf pocket erase-pairing` | yes, from the console side |
| k update | Nothing on the page; Go to "update" finds nothing (guide: reopen the installer) | – | installer | installer, not a page |
| l remove | Nothing on the page; `nsf uninstall`, which the page never names; no confirmation exists to screenshot | – | terminal | yes |

Also outside the table: restoring a trashed file is `nsf nervous trash restore <id>` only (DAY1-L01 run), and the phone's
"own" mark is `nsf pocket own` only (DAY1-R02).

## Captures

Candidate product captures, every one a real state reached by typing into the console (live model, 1280x800, webp q72). Their
provenance, what was asked and the time are in [captures/INDEX.md](captures/INDEX.md). No capture shows a research answer on
the Presence page, because no run reached that state (DAY1-L02).

- `captures/live-c01-dark-talk.webp`
- `captures/live-c02-dark-action-checked.webp`
- `captures/live-c03-dark-action-report.webp`
- `captures/live-c04-dark-research-report.webp`
- `captures/live-c05-light-talk.webp`
- `captures/live-c06-light-action-checked.webp`
- `captures/live-c07-light-action-report.webp`

Evidence screenshots (not product captures) are in `shots/`.

## Not checked

- S-pub (this lane ran S-main only).
- A person: I4, L3 and how the conversation feels (C4); whether a viewer reads the shapes.
- A real screen reader (NVDA, VoiceOver); DAY1-A04 stays a hypothesis.
- Arrow-key scrolling of the hidden answer in Chromium and WebKit (Firefox proven).
- Pocket with its service worker: the bridge certificate was untrusted in the test browsers. With service workers allowed,
  WebKit's page hangs and the Chromium headless shell crashes; full Chromium works, logging a certificate error. Pocket in WebKit
  was checked only with service workers blocked.
- Pocket paired states under axe; light theme in WebKit and Firefox beyond the first-open axe run; WebKit and Firefox with the
  live model.
- Real devices: an iPhone or Android, a real camera, a real certificate install, push, a real microphone and speaker; voice on
  Pocket.
- The "Show my latest questions on paired Pocket devices" switch; the console-side state for six devices in one family.
- Restoring a checkpoint; forgetting a talk item.
- Repeated runs for rates (every count here is small); cross-session memory (D1 in the next session; only across surfaces was
  probed); overwrite of a non-empty file (the data-loss side of DAY1-L01).
- A real terminal Ctrl-C (SIGTERM stood in); a task longer than the 8 s stop grace under a normal stop (SIGKILL stood in).
- A headed browser and a truly hidden tab (headless keeps visibilityState "visible"); CPU during work.
- Pocket with a dead or hanging model; memory, search or voice services down.
- The root cause of the "11 questions" badge versus "5 open questions" headline; the root cause of the phone/console flair
  colours.
- Seen, not judged: the setup page always stays dark, even in light mode; under forced colours the microphone icon shows crossed
  out.
