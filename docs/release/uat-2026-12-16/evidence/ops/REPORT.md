# UAT 2026-12-16, ops lane: report

Subject **S-main** (worktree `ba24db97` + UAT documents; the app reports commit fc87ff52) unless a line says S-pub (v1.0.0, 7168f538).
Lane kind: NO-MODEL. Nothing here called the real local model, memory or voice services. Evidence kinds: **D** deterministic
(product code paths, files, process checks), **S** stand-in model and services (`harness/standin.py`), **H** measured on this
host (aarch64, /proc, headless Chromium). No L, M, C or P evidence in this lane.

Folder map: `crash/` (F1, D3), `faults/` (F2, logs, diagnostics), `data/` (F4, damage, disk, clock in `data/clock_spub/`,
F6 and scale in `data/f6_huge/`), `history/` (flaky tests, the soak-simulation heap check), `soak/` (F5), `idle/` (H3),
`harness/` (the shared harness). Each sub-folder has a `NOTES.md` with the full runs; this report keeps the results and findings.

## 1. What was run

**Harness** (`harness/`, see `harness/HOWTO.md`):
- `standin.py BASE`: stand-in services on 127.0.0.1 (OpenAI-style model, embed, rerank, ASR, TTS, a SearXNG-like search,
  a fixture web for `*.uat.test` hosts). Each can be switched at run time to `refuse`, `hang`, `slow`, `500`, `garbage`
  (captive-portal HTML for search/web) or `cut`. The model answers schema-shaped JSON and routes "what/when/who…?" to research.
  It is a stand-in: everything the model touches is kind S, never L.
- `hook/sitecustomize.py` (a test hook on PYTHONPATH, not product code) sends `*.uat.test` hosts to the fixture web **through
  the product's own SafeFetcher policy**, and with `UAT_NET=offline|dnsfail|portal` simulates no network, failing DNS or a
  captive portal for every other host. `data/clock_spub/clock_sitecustomize.py` shifts the wall clock of chosen processes.
- Scratch individuals under `/tmp/claude-1000/uat/ops/i/NAME`, each with its own HOME and XDG folders, made by the HOWTO
  recipe (`nsf setup --core --yes --model-url <stand-in> …`, search, memory and voice pointed at the stand-ins).
  **The console's `--port CPORT` was added by hand to the console argv in `setup.json`** (kept 0600) so lanes do not collide on 8766.
- `nsf start` ran as the product runs it (supervisor + `web work`, `console`, `pocket serve`), under `.omc/bin/capped`.

**Runs** (details and raw files in the sub-folders):

| Area | What | Size | Kind |
|---|---|---|---|
| F1 kill -9 | worker, console, Pocket, supervisor, all four at once; at queued / searching / reading / reply in flight / action step / checkpoint / forget / schema upgrade | 52 trials (`crash/trials.jsonl`, `mig.jsonl`, `fg.jsonl`) | D+S |
| D3 resume | kill everything mid-work, restart, "Pick up where we stopped" by console API and CLI, 4 wordings | 6 rounds (`crash/d3.jsonl`) | D+S |
| F2 faults | 6 fault modes x model / search / memory / voice at run time, 10 at start-up, 5 network conditions, console page under hang, diagnostics under fault | 40 cells + 11 diagnostics (`faults/m_*.jsonl`, `diag_*.txt`) | S+D |
| F4 data | checkpoint, forgets before/after, restore, damaged file (6 kinds), lost file, new machine, disk full, read-only folder, WAL deleted | `data/raw/` | D |
| Clock / older build | live clock steps -8 d .. +8 d; S-main file opened by S-pub and the reverse | `data/clock_spub/` | S+D |
| F6 mechanics, scale | 5 remarks + 3 questions at once x 10 rounds, limits up to 60 at once, three surfaces in one browser; empty vs 784 MB individual | `data/f6_huge/` | S+H |
| History | CI flaky tests, the 7-day soak simulation's heap check | `history/` | D |
| F5 soak | 2 h 37 min mixed load on one individual with a console page and a paired Pocket page open | `soak/` | H (+S model) |
| H3 idle | console page open and idle, 10 one-minute CPU windows; start-up time x3; GPU check; follow-up probe | `idle/` | H |

## 2. Results against the criteria

| Id | Criterion (short) | Verdict | Kind | Basis |
|---|---|---|---|---|
| F1 | kill mid-work: no data lost, no outward effect repeated, next start says what happened | **NOT MET** | D+S | 0 accepted items lost, 0 duplicated, integrity and doctor ok, 0 orphans in 52 trials; but a resumed action re-sends a step already performed (4/4, OPS-02), the next start never says what happened (52/52, OPS-04), and one child's death stops everything with no restart (OPS-07) |
| D3 | after a restart "Pick up where we stopped" names the right work | **UNVERIFIED** (mechanics MET) | D+S | unfinished work named 12/12 (console and CLI, one or two tasks, 4 wordings); after the work finished the CLI named an older task 3/3 (OPS-20). The criterion asks for L: no live-model run here |
| F2 | a service unreachable: each surface answers or says plainly what is missing within 30 s; nothing hangs; recovery without restart | **NOT MET** | S+D | hung or slow model: 45-54 s of silence on a remark or question (OPS-03); remark 409 only after 45 s. Search hang at start-up 35 s. Everything else answered within 21 s; recovery never needed a restart (40/40 cells); a hung model never slowed other requests (<= 0.08 s) |
| F4 | checkpoint, loss, restore: same beliefs, knowledge, tasks; forgets replayed | **NOT MET** | D | `nsf checkpoint restore` with a healthy file: core tables identical, 4/4 forgets replayed (works). After a damaged or lost file the only path (`nsf archive unpack`) brings back a forgotten remark and a forgotten epoch (OPS-01); a damaged file gives tracebacks and `nsf init` advice, never the checkpoints (OPS-05) |
| F5 | >= 2 h mixed load: process memory growth <= 20 % after warm-up, no file or thread leak, no unbounded file growth | **NOT MET** | H (+S model) | 2 h 37 min, 3 126 requests all 200, 0 page errors. Product processes max +4.7 % RSS, fds/threads flat, WAL checkpointed, files grow only with stored work. But the open Pocket page's renderer grew +69 % RSS / +120 % PSS after warm-up (~70 MB/h) and its listeners +1 every 10 s (OPS-08). No JS heap growth on either page |
| F6 | 5 conversations + 3 research at once: all finish, none mixed up, remark <= 10 s | **UNVERIFIED** (mechanics MET) | S+H | 80/80 answered, remark p95 1.48 s, 30/30 research completed, 0 cross-talk; three surfaces at once 6/6 correct. The 10 s bar needs the live model (L): not run |
| H3 | console ready <= 1 s; idle entity <= 15 % of one core; no growing GPU use | **NOT MET** (readiness MET; GPU UNVERIFIED) | H | `nsf start` -> console 200 in 0.67-0.72 s, FCP 64 ms. Idle console page 52 % of one core (renderer 43 %, GPU process 8 %), flat, 60 frames/s (OPS-09). Headless software rendering: no GPU used, so GPU growth not measurable; re-measure on a visible browser |

## 3. F5 soak (H; stand-in model behind the load)

**Set-up.** Individual `soak` (core profile, stand-in model and services on BASE 27300; console `--port` added in setup.json),
`nsf start` from 13:16; driver `harness/soak.py` from 13:21 for 9 400 s (**2 h 37 min**). Load (fixed seed): every 5-15 s one of
remark (40 %), question (18 %), question forced to research and cancelled after 0.2-2 s (8 %), or a read round of 8 GETs
(34 %). One headless Chromium (SwiftShader, no GPU) kept a console page and a **paired Pocket page** open the whole time.
Every 30 s: RSS, PSS, open files, threads of each product and browser process; sizes of every file under the scratch HOME;
JS heap, DOM nodes and listeners of both pages (CDP `Performance.getMetrics`, no forced GC). Analysis: `soak/analyse.py`
-> `soak/summary.txt`; data: `soak/samples_compact.jsonl` (313 samples), `soak/latency.jsonl` (3 126 requests).
Process and page measures are kind **H**; the model behind the load is the stand-in (**S**), so the model's own memory is not part of it.

**What the load did.** 600 submissions: 382 remarks answered as talk, 217 questions queued for research (1 question answered as
talk), 69 cancels sent (59 tasks ended `cancelled`, the rest had already finished); autonomy added 12 curiosity tasks. Tasks at the
end: 175 completed, 59 cancelled, 0 failed, 0 left running. 3 126 requests, **all HTTP 200** (0 errors, 0 timeouts). Pocket
paired at the start ("Paired with your machine") and stayed open; **0 page errors** on either page (end line).

**Product processes** (warm-up = t 20 min; slope = least squares after warm-up, % of the warm-up value per hour):

| Process | RSS warm-up -> end | change | slope | PSS change | fds (max) | threads (max) |
|---|---|---|---|---|---|---|
| `nsf start` supervisor | 73.8 -> 73.8 MB | 0.0 % | 0.0 %/h | +0.6 % | 6 -> 6 (6) | 4 -> 4 (4) |
| `web work` (research worker) | 146.1 -> 153.0 MB | +4.7 % | +1.8 %/h | +6.1 % | 12 -> 12 (15) | 21 -> 21 (24) |
| `console` | 170.2 -> 171.1 MB | +0.6 % | +0.7 %/h | +0.9 % | 8 -> 13 (17) | 22 -> 24 (26) |
| `pocket serve` | 128.0 -> 128.0 MB | 0.0 % | 0.0 %/h | +0.4 % | 6 -> 6 (15) | 24 -> 24 (26) |

The console's fds and threads move with requests in flight (8-17, 22-26) with no trend. **No product process grew beyond 20 %;
no file or thread leak.**

**Browser processes and pages** (headless Chromium, H):

| | warm-up -> end | trend |
|---|---|---|
| console page renderer (client 6) RSS | 256 -> 289 MB (+12.6 %) | rose in the first 30 min, then flat (+2.5 %/h) |
| **Pocket page renderer (client 9) RSS** | **233 -> 394 MB (+69 %)**, PSS 124 -> 272 MB (+120 %) | **linear, +31 %/h (~70 MB/h)** |
| all other browser processes | within ±3 % RSS | flat |
| console page: JS listeners / DOM nodes | 162 -> 162 / 2 547 -> 2 538 | flat |
| **Pocket page: JS listeners** | **338 -> 1 151** | **+3 every 30 s, exactly (one per 10 s), 238 of 240 intervals** |
| Pocket page: DOM nodes | 1 206 -> 1 207 | flat |
| JS heap, lowest value per 30 min (after the page's own GCs) | console 4.1-5.5 MB, Pocket 4.5-6.5 MB | flat: **no JS heap growth on either page** (the sampled values swing 4-34 MB between GCs) |

Which renderer is which: by creation order (`--renderer-client-id` 6 = the console page opened first, 9 = the Pocket page opened
after pairing); the Pocket page is also the only one whose listener count grows. HYPOTHESIS-level attribution, consistent with every sample.
Follow-up (`idle/probe.json`, Pocket page alone in its own browser, forced GC before each reading, 6 min): listeners 218 -> 254
(+6 per minute after GC), heap after GC flat 4.2-4.9 MB, renderer RSS 171.6 -> 173.9 MB in the last 5 min. The listener leak is
proven (OPS-08); the renderer's growth is not JS heap and its cause is not proven.

**Files** (bytes, slope after warm-up):

| File | warm-up -> end | slope | note |
|---|---|---|---|
| `individual.sqlite` | 3.7 -> 11.0 MB | +3.2 MB/h | grows with stored work only: `web_tasks` 5.6 MB for 234 tasks (~24 KB each, result and checkpoint in the row), `web_events` 0.8 MB / 4 542 rows, claims and sources; freelist 1 page |
| `individual.sqlite-wal` | 2.3 -> 2.7 MB (max 4.1 MB) | -0.1 MB/h | **checkpointed**: shrank 49 times (`journal_size_limit=0`, `instance/store.py:292`) |
| `individual.inference.sqlite` | 53 -> 221 KB | +73 KB/h | one ledger row per model call; grows with use |
| `individual.webcache.sqlite` (+wal) | 0.05 -> 0.1 MB (wal max 3.3 MB, shrank) | small | pruned by size (`webcortex/cache.py:217`) |
| `internal-state.jsonl` | 12 -> 76 KB | +28 KB/h | capped: 720 samples kept, trimmed at 1 440 (`internal_state.py:40,327-330`); not reached in 2.6 h |
| `individual.pocket.sqlite` | 127 KB | 0 | |

All product files: 7.7 -> 15.4 MB, +2.6 MB/h, i.e. about 40 KB per question asked and kept. **No unbounded growth found**: every
growing file grows with what the owner asked and keeps, and the bounded ones stayed bounded. There is no retention limit on kept
research tasks (by design: the owner's data); at this pace a heavy user adds ~25 MB per 10 hours of use (see OPS-19 for read cost at scale).

**Latency by path** (ms, p50 / p95 per 30-min bucket; bucket 6 holds only the last 7 min):

| Path | 0-30 min | 30-60 | 60-90 | 90-120 | 120-150 | 150-157 |
|---|---|---|---|---|---|---|
| POST /api/web/tasks (remark ~0.47 s with the stand-in) | 470 / 506 | 461 / 511 | 471 / 523 | 458 / 512 | 446 / 506 | 445 / 487 |
| GET /api/self | 99 / 118 | 115 / 159 | 135 / 191 | 132 / 160 | 88 / 150 | 80 / 141 |
| GET /api/presence | 54 / 73 | 57 / 72 | 59 / 82 | 63 / 82 | 39 / 66 | 33 / 63 |
| GET /api/web/tasks | 61 / 73 | 67 / 83 | 74 / 105 | 71 / 82 | 46 / 79 | 39 / 78 |
| GET /api/web/resume | 55 / 69 | 57 / 82 | 65 / 80 | 63 / 74 | 40 / 73 | 27 / 64 |
| GET /api/inventory?measure=1 | 34 / 45 | 36 / 53 | 38 / 56 | 35 / 44 | 31 / 38 | 29 / 44 |
| POST …/cancel | 234 / 490 | 183 / 454 | 40 / 516 | 36 / 439 | 35 / 358 | 20 / 28 |

No latency trend (the 60-120 min rise of `/api/self` fell back while the table kept growing; other lanes shared the host).
Remark p50 first vs last 30 min: 480 vs 470 ms. All paths in `soak/summary.txt`.

**Verdict F5: NOT MET (H).** The product's own processes and files pass every part of the criterion over 2 h 37 min (max +4.7 % RSS,
no fd or thread leak, WAL checkpointed, growth tracks stored work). It is not met because the **Pocket page's process grows
without bound while the page is open**: its event listeners grow by one every 10 s (proven, OPS-08) and its renderer's memory
grew 69 % (RSS) / 120 % (PSS) after warm-up at a steady ~70 MB/h. Limits: headless Chromium with software rendering on this
host, the stand-in model; a phone browser was not measured.

**The sleep baseline's "heap growth" is a different measure.** `scripts/soak_sim.py` reports Python heap per simulated day;
its failure is a proven measurement artefact of `scripts/soak_sim.py:211` (OPS-29). The live soak shows **no JS heap growth** in
either product page (lowest heap per 30 min flat at 4-6.5 MB) and no memory growth in the Python processes; the growth found
is the Pocket page's listeners and renderer, which that simulation does not measure.

## 4. H3 idle (H, headless Chromium on this host)

**Set-up.** Individual `idle` (stand-in services on BASE 27700), `nsf start`; `harness/idle.py`: one headless Chromium page
(1440x900) on the console, no activity, 30 s settle, then **10 one-minute CPU windows** per process from /proc (% of one core).
Raw: `idle/idle.json`. Follow-ups `harness/probe.py` (console vs about:blank, Pocket listeners after GC; `idle/probe.json`) and
`harness/probe2.py` (renderer main-thread split and frame rate; `idle/probe2.json`). Start-up: `harness/starttime.py`, 3 runs
(`idle/starttime.json`). All kind **H**: headless Chromium on this host (aarch64) with **SwiftShader software GL, no GPU**; not a
visible browser on a person's screen.

**Console ready.** `nsf start` -> console page answers HTTP 200: **0.67 / 0.67 / 0.72 s**; -> "NeuroSciFi is running.": 0.77 /
0.72 / 0.77 s (3 runs, launch through `setsid` + `capped` included). Page: load event 131 ms, first contentful paint 64 ms,
`goto` 0.14 s. So start to a painted console ~0.85 s: **<= 1 s met** on this host.

**Idle CPU** (% of one core, 10 windows: mean / max):

| Process | mean | max |
|---|---|---|
| browser renderer (the console page) | **43.4** | 45.3 |
| browser GPU process (software compositing) | 8.4 | 9.1 |
| browser main + others | 0.2 | 0.2 |
| **browser total** | **52.0** | 54.2 |
| `web work` | 1.6 | 1.8 |
| `console` | 1.7 | 2.0 |
| `pocket serve` | 0.04 | 0.07 |
| product processes total | 3.3 | 3.8 |

Flat across the 10 windows (no growth). Attribution (`idle/probe.json`): the same browser on `about:blank` uses 0.5 % (renderer
0.26 %, GPU 0 %); on the console page 55.5 % (renderer 43.5 %, GPU 12.0 %). So ~55 % of a core is the console page.
Main-thread split (`idle/probe2.json`, CDP): task time 10.6 % of a core (script 4.8 %, layout 1.5 %, style 0.8 %), **60 layouts
and 60 style recalculations per second**, 60 animation frames per second; the remaining ~33 % of the renderer is off the main
thread (software raster/compositing of the moving figure), which a GPU would take over on a real screen.

**GPU.** `nvidia-smi --query-compute-apps` (`idle/nvidia_smi_compute_apps.txt`) lists no process of this lane: our Chromium
runs headless with `--use-angle=swiftshader-webgl` (software). The one Chromium GPU process on the host belongs to the desktop's
own browser (running for 4 days). So "no growing GPU use" is **not measurable** here: no GPU is used at all.

**Verdict H3: NOT MET (H) for idle use**, MET for readiness. The idle console page uses ~52-55 % of one core in this headless,
software-rendered measure (criterion <= 15 %), steady, at a constant 60 frames per second (OPS-09). On a visible browser with
GPU raster the CPU part would be lower (the main thread alone is 10.6 %) and GPU use would appear instead: the criterion must
be re-measured there (L/H on a person's screen) before it can be called met; GPU growth UNVERIFIED.

## 5. Findings

Severity order. Each points to the sub-folder NOTES.md that holds the raw runs. "Reproduce" commands assume
`. harness/env.sh NAME` (scratch HOME, PYTHONPATH with the hook) and a stand-in on BASE as in `harness/HOWTO.md`.

| Id | Sev | Criterion | One line | Details |
|---|---|---|---|---|
| OPS-01 | P1 | F4 | after a damaged/lost file, `archive unpack` (the only path) brings forgotten remarks and epochs back | data/NOTES.md §1b |
| OPS-02 | P1 | F1 | a resumed action re-sends a step already performed (4/4) | crash/NOTES.md "Action trace" |
| OPS-03 | P1 | F2 | hung/slow model: 45-54 s with no plain word | faults/NOTES.md "Model" |
| OPS-04 | P1 | F1 | the next start never says what happened (52/52) | crash/NOTES.md "Results" |
| OPS-05 | P1 | F4 | damaged/missing file: tracebacks, `nsf init` advice, doctor crash, checkpoints never named | data/NOTES.md §1a |
| OPS-06 | P1 | robustness | a forward clock step uses up the day's research time | data/clock_spub/NOTES.md CLK-01 |
| OPS-07 | P2 | F1 | one child's death stops everything, no restart, false "messages above" | crash/NOTES.md |
| OPS-08 | P2 | F5 | open Pocket page: +1 listener per 10 s; renderer RSS +69 % after warm-up (~70 MB/h) | §3, soak/summary.txt, idle/probe.json |
| OPS-09 | P2 | H3 | idle console page ~52 % of one core at 60 frames/s (headless) | §4, idle/ |
| OPS-10 | P2 | F4 | a killed forget leaves archives with the record; repeat says "absent" | crash/NOTES.md "Forget" |
| OPS-11 | P2 | F1 | second `nsf start`: traceback and a false "is running" | crash/NOTES.md "Two nsf start" |
| OPS-12 | P2 | F2 | slow model + earlier remark: a world question answered as talk | faults/NOTES.md "Model" |
| OPS-13 | P2 | F2 | search outages told in engineer words or blamed on sources | faults/NOTES.md "Search", "Console page" |
| OPS-14 | P2 | F2 | no diagnostic notices a down search engine in a core install | faults/NOTES.md "Task C" |
| OPS-15 | P2 | F4 | no new-machine restore guide; a missing archive listed valid | data/NOTES.md §2 |
| OPS-16 | P2 | F4 | disk full / read-only not in plain words; doctor calls the cache corrupt | data/NOTES.md §3-4 |
| OPS-17 | P2 | robustness | clock stepped back: reads fail "rate_limited" for the step's length | data/clock_spub/NOTES.md CLK-02 |
| OPS-18 | P2 | robustness | monitor set while the clock was ahead stays silent | data/clock_spub/NOTES.md CLK-03 |
| OPS-19 | P2 | F6/scale | console reads 10-44x slower at 110k tasks (no time index) | data/f6_huge/NOTES.md F6-01 |
| OPS-20 | P3 | D3 | CLI resume names an older task once interrupted work finished | crash/NOTES.md "D3" |
| OPS-21 | P3 | F2 | `nsf web memory status` 90.7 s when memory hangs | faults/NOTES.md "Task C" |
| OPS-22 | P3 | F2 | `/api/llm/status` 15 s when the model hangs | faults/NOTES.md "Model" |
| OPS-23 | P3 | F2 | offline and captive portal never named | faults/NOTES.md "Task B" |
| OPS-24 | P3 | F4 | checkpoint/restore messages thin or mislabelled | data/NOTES.md §1, §1b |
| OPS-25 | P3 | robustness | one command with the clock +10 d expires recent evidence | data/clock_spub/NOTES.md CLK-04 |
| OPS-26 | P3 | F6 | bursts get TCP resets (listen backlog 5) | data/f6_huge/NOTES.md F6-02 |
| OPS-27 | P3 | F6 | "instance busy; retry" and empty Pocket 429s | data/f6_huge/NOTES.md F6-03 |
| OPS-28 | P3 | CI | learning kill test: test timing on a slow runner (proven) | history/NOTES.md (c) |
| OPS-29 | P3 | F5 (sim) | soak simulation heap "growth" is a measurement artefact (proven) | history/NOTES.md "7-day soak" |
| OPS-30 | P3 | CI | sleep-demo and console send-after-stop flakes: hypotheses only | history/NOTES.md (a), (b) |

### OPS-01 After a damaged or lost individual, the only restore path brings forgotten remarks and epochs back
**Severity** P1 (it breaks the promise in `docs/guide/PRIVACY.md:13`, "a restore replays them, so forgotten records do not come back"; the lead may raise it to P0 as a trust failure) · **Class** implementation · **Subject** S-main · **Criterion** F4 · **Journey** the owner forgets a remark or an epoch, later the file is damaged or lost and they restore from a checkpoint archive.
**Reproduce** `data/`: build `data1` (`bash mk.sh data1`, 5 remarks, 4 questions, 2 epochs), `nsf checkpoint create --policy cold`, then forget one turn (console `POST /api/talk {"forget": "<turn id>"}`) and an epoch (`nsf epoch forget ep2`); `bash recover.sh truncate` and `bash recover.sh deldb` (both end in `nsf archive unpack <archive> <dest>`), compare with `snap.py`/`cmp.py` (raw/rec_truncate.txt, raw/rec_deldb.txt, raw/s_unpack_*.json).
**Expected** the restored individual has no forgotten turn and no forgotten epoch. **Actual** the forgotten turn ("plumtangerine") is back (1 hit), the epoch is back (evidence 24 -> 29, belief_revisions 2 -> 3, dialogue_turns 3 -> 4). Knowledge and research forgets stay forgotten (their archives are rewritten at forget time). `nsf checkpoint list` / `restore` fail on a damaged or missing live file (they read the registry from it), so `archive unpack` is the only path.
**Root cause** PROVEN: a dialogue forget (`dialogue/cli.py:124-128` -> `store.forget_turns`, and the console's /api/talk forget) marks archives `stale` but never rewrites them and tells the owner nothing (raw/t_stale2.txt; `nsf checkpoint rewrite` afterwards does rewrite it, so the format supports it). An epoch forget says "rebuild them with `nsf checkpoint rebuild`", but under `nsf start` nothing ever rebuilds: the nightly checkpoint job exists only as a systemd timer (`background.py:227`), the `nsf start` timers are web, idle and sleep passes only (`start_cli.py:263-271`); `cli_memory.py:36-38` prints the advice only when this forget newly staled something. `nsf checkpoint restore` replays the live instance's tombstones (`instance/checkpoints.py:13-20`), which are gone with a damaged or lost live file, and `nsf archive unpack` replays nothing; so only rewriting archives at forget time protects this path (`checkpoints.py:24-27`: rewrite runs after voice-session and web forgets only).
**Fix** rewrite (or delete and recreate) every archive that holds a forgotten record in the same operation as the forget, for every forget kind, as knowledge/research forgets already do; make `archive unpack` of an individual archive apply the tombstones it can find (or refuse and point to restore); let `nsf checkpoint restore` take an archive path when the live registry is unreadable.
**Done when** after each forget kind, `grep -c <marker>` over every archive in `individual.checkpoints/` is 0 within the forget command, and `recover.sh truncate|deldb` yields 0 hits and the post-forget row counts.
**Regression risk and checks** forget becomes slower with large archives (measure with the 784 MB `huge` individual); tests of checkpoints/forget (`tests/test_checkpoints*`, `tests/*forget*`); archives must stay valid (`nsf checkpoint verify`).

### OPS-02 A resumed action sends an already-performed step to the target again
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** F1 · **Journey** an action with a files grant runs; the worker (or everything) is killed after the step was performed and before it was verified; the next start resumes it.
**Reproduce** `crash/`: individual `crash1` with the acting stand-in (`actmodel.py`), `nsf nervous grant files ~/work --up-to persistent`; `python trial.py crash1 act worker 1 --delay 1`, `… act worker 2 --delay 4.5`, `… act all 1 --delay 4.5` (`batch1.sh` lines 4-6; raw `trials.jsonl`).
**Expected** a performed step is not repeated (or the owner is asked, as the INTERRUPTED question intends). **Actual** 4/4 trials: before the kill step 1 `performed` (file already renamed), checkpoint phase `verify`; after restart `resumed {"phase":"verify","step":1}` -> `decide step 2` -> the model asked again with intention 0 open and an **empty history** -> `act move` again -> `not_found` -> replan -> `finish` -> `completed`. 2 act calls per task (expected 1). No damage here only because renaming a moved file fails; a non-idempotent action (add a record, send, run a command) would repeat its effect.
**Root cause** PROVEN by trace; lines read: resume restores `n` and `verified_steps` (`nervous/loop.py:2250-2252`) but not `history` (initialised empty at `loop.py:490`), and the step in phase `verify` is not in `verified_steps`, so the decide prompt (`loop.py:981-984`, `history[-HISTORY:]`) shows the model no performed step and the intention as still open. The `performing` guard (`loop.py:2233-2245`) only covers a kill inside the tool's own execution, which was never hit (a rename takes microseconds).
**Fix** on resume in phase `verify`, rebuild `history` from the stored steps and run the read-back verification of the performed step before any new decision; never re-decide a step that is `performed` but unverified.
**Done when** the three `trial.py … act …` lines give 1 act call per task in 10/10 trials, and a non-idempotent stand-in action (e.g. a counter service) is incremented once.
**Regression risk and checks** resume of half-planned actions; tests/nervous resume tests; the INTERRUPTED question flow.

### OPS-03 A hung or slow model leaves the person 45-54 s without a plain word
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** F2 · **Journey** the local model stops answering (hung, overloaded) and the person types a remark or a question.
**Reproduce** `faults/`: `curl -s "127.0.0.1:27500/fault?svc=model&mode=hang"` (or `mode=slow&delay=40`), then `python matrix.py m_model.jsonl model hang,slow` (raw `m_model.jsonl`, `m_startup.jsonl`, console screenshots `page_model_hang_question.png`).
**Expected** within 30 s the surface says plainly that the model is not answering. **Actual** remark: 51.1 s then HTTP 409 "The answer model did not answer. Nothing was sent anywhere; try again in a moment." (45.1 s when hung from start-up); question: research stage "synthesizing" for 44 s, the template answer after 45.6 s (8.6 s + 45.6 s); slow 40 s: the remark answered after 40.6 s, the question answered as talk after 46.6 s (OPS-12). The console page meanwhile says "Writing a response. Model call in progress (conversation; 0 tokens streamed so far)". Refuse / 500 / garbage / cut answer in 0.1-3.1 s with the same 409 words (good).
**Root cause** PROVEN (timings equal the constants): `dialogue/turn.py:13` `REPLY_SECONDS = 45.0` after `dialogue/route.py:16` `TIMEOUT = 6.0` (6 + 45 = 51 s); the research answer call (`webcortex/reasoning.py:3436-3439`) is bounded only by the task's remaining budget (quick look-up max_seconds 45).
**Fix** a first-token deadline (e.g. 10 s) separate from the total reply budget; when it passes, say "The model is not answering right now" on the surface while still waiting; the same for the research answer step.
**Done when** with `mode=hang`, the console and API show a plain sentence about the model <= 15 s after a remark or question (matrix.py cells), and the reply still arrives when the model recovers.
**Regression risk and checks** slow-but-working models on small machines (first token can take > 10 s with long prompts: make the deadline on the first token, not on the reply); dialogue turn tests; the console's live "Writing a response" line.

### OPS-04 The next start never says what happened after a crash
**Severity** P1 · **Class** behaviour · **Subject** S-main · **Criterion** F1 · **Journey** the machine or a process dies mid-work; the owner runs `nsf start` again.
**Reproduce** any line of `crash/batch1.sh` (e.g. `python trial.py crash1 searching worker 2`); compare the restart output with a clean start (raw `trials.jsonl`, field `next_start`).
**Expected** the next start says that the last run stopped unexpectedly and which work was interrupted, resumed or lost. **Actual** 52/52 trials: exactly the clean-start banner. The resumption is recorded only as task events (`decision {"claimed":true,"recovered_lease":true}`, `resumed`).
**Root cause** PROVEN (code read): the banner (`start_cli.py:470-486`) has no input about the previous run; the lease recovery is logged as an event only (`webcortex/scheduler.py:889`); nothing marks an unclean stop (stale `individual.sqlite.worker` heartbeat and `console.url` are left after a kill, `crash/NOTES.md`, but nothing reads them for this purpose).
**Fix** at start, detect an unclean previous stop (stale heartbeat file with a dead PID, or a run marker not cleared) and print and show in the console: "The last run stopped unexpectedly at HH:MM. Resumed: …; nothing was lost." using the recovered-lease events.
**Done when** after each `trial.py` kill the next start prints one plain sentence naming the resumed tasks, and a clean stop -> start prints nothing extra.
**Regression risk and checks** false "stopped unexpectedly" after a clean Ctrl-C (test both); `start_cli` tests.

### OPS-05 A damaged or missing individual gives tracebacks and `nsf init` advice, never the checkpoints
**Severity** P1 · **Class** interface · **Subject** S-main (S-pub prints the same "is running" pattern) · **Criterion** F4 · **Journey** the file is damaged (disk fault, bad copy) or deleted; the owner runs `nsf start` or `nsf doctor`.
**Reproduce** `data/`: `bash damage.sh truncate|flipmid|fliphdr|deldb|zero` (raw `dmg_*.txt`).
**Expected** one plain sentence: the file is damaged or missing, a checkpoint from <date> exists, here is the command to restore it. **Actual** truncated: console Python traceback, worker "database error", Pocket prints its usage text, then "NeuroSciFi is running." then "the research worker stopped (exit 2)". A 4 KiB flip: `nsf doctor` itself crashes with a `UnicodeDecodeError` traceback; every child prints the same traceback. Deleted: "No instance at …; create one with `nsf init --db …`" (that would make a new, empty individual beside the checkpoints) followed by "NeuroSciFi is running.". Zero length: "run `nsf init` first". No message anywhere mentions `individual.checkpoints/` or `nsf archive unpack`.
**Root cause** PROVEN for doctor: the traceback ends at `acceptance/doctor.py:272` (`PRAGMA journal_mode` on the damaged file, no exception handling for decode errors; raw/dmg_flipmid.txt). The start children fail when opening the store (`instance/store.py:289-292`, HYPOTHESIS for the exact line: the traceback in dmg_flipmid is the doctor's); "NeuroSciFi is running." is printed after `_wait_for_url` returns whatever happened (`start_cli.py:475-477`), before the loop notices the dead children (`:488-492`).
**Fix** one start-up check of the file before forking the children (open, quick_check, schema) that ends `nsf start` with a plain sentence and the restore command when checkpoints exist; never advise `nsf init` when `individual.checkpoints/` holds archives; catch decode errors in doctor; print "is running" only when the children are alive.
**Done when** each `damage.sh` scenario prints one plain paragraph naming the newest checkpoint and the restore command, exit != 0, no traceback, no "is running".
**Regression risk and checks** start-up time (quick_check on a 784 MB file took ~1.5 s via doctor: use `PRAGMA quick_check(1)` or only on error); doctor tests.

### OPS-06 A forward clock step during a question uses up the day's research time
**Severity** P1 · **Class** implementation · **Subject** S-main (S-pub same code path, not run) · **Criterion** F1/F2 (robustness; no direct criterion) · **Journey** a question runs, the machine sleeps and resumes or NTP steps the clock forward.
**Reproduce** `data/clock_spub/`: `bash mk.sh clk2; bash suspend_budget.sh clk2 3600` (1 h) or `86400` (1 d) (raw `clk_suspend_budget_1h.txt`, `clk_midtask_jump.txt`).
**Expected** active time counts only time the task ran; the answer is complete; the daily allowance is unaffected. **Actual** 1 h step: task `partial`, 0 pages read, `usage.seconds` 3601.4; 1 d step: `partial`, 86400.95 s, then every question that day: `{"error": "daily user research budget exhausted on 2026-12-16: active time: 14400 s used of 14400 s"}`. Autonomous tasks (1800 s/day) are cut off by any step over 30 min.
**Root cause** PROVEN (run + code): wall clock for durations: `webcortex/services.py:143` `clock=time.time` -> `orchestrator.py:899` `self.started = self.clock()` and `:922` `prior_seconds + max(0, clock() - started)` -> `usage.seconds` summed per day (`autonomy.py:351`) -> refusal (`autonomy.py:402-404`). HYPOTHESIS: a real suspend/resume does the same (wall clock advances across suspend; monotonic does not on Linux) — prove by suspending a machine for 10 min during a task.
**Fix** measure active time with `time.monotonic()` per run (keep wall clock for timestamps); cap one interval's charge.
**Done when** both commands end `completed` with `usage.seconds` < 60 and the next question is accepted.
**Regression risk and checks** checkpoint/resume adds `prior_seconds` across processes (monotonic is per boot: keep per-run deltas); budget tests.

### OPS-07 One child's death stops everything, with no restart and a pointer to messages that are not there
**Severity** P2 · **Class** architecture · **Subject** S-main · **Criterion** F1 · **Journey** the research worker, console or Pocket dies (crash, OOM kill) while the owner uses the console.
**Reproduce** `crash/`: `python trial.py crash1 searching worker 2` (or `console`, `pocket`); raw `trials.jsonl` (`alive_1s`).
**Expected** the supervisor restarts the dead part (with a limit) and the console says what happened. **Actual** within ~0.5 s every other process is stopped and `nsf start` exits 1 with "the research worker stopped (exit -9); stopping the others. Its messages are above, marked [research]." — after a kill -9 there are no such messages. The console vanishes (connection refused); there is no state in which the console runs and says the worker is down.
**Root cause** PROVEN: `start_cli.py:488-492` returns 1 on the first child exit; no restart policy.
**Fix** restart a dead child with back-off (e.g. 3 times in 5 min) and record it for the console; stop everything only after repeated failure; word the exit line by cause ("was killed by signal 9" vs "exited with an error; its messages are above").
**Done when** `kill -9` of the worker: worker back within 5 s, console stays up and shows a line; 3 kills in a row -> plain stop message.
**Regression risk and checks** crash loops (back-off), PDEATHSIG ordering, the systemd deployment (which has its own restarts).

### OPS-08 An open Pocket page grows without bound: one abort listener every 10 s, and its renderer's memory
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F5 · **Journey** the owner or a family member leaves Pocket open (a phone's home-screen app, a tablet on the kitchen table) for hours or days.
**Reproduce** `harness/`: an individual started as in HOWTO, then `python -I probe.py POCKET_PORT 6 out.json` (pairs a Pocket page alone in a headless Chromium, forces GC each minute, reads `JSEventListeners`) -> `idle/probe.json`; the 2.6 h soak: `python soak.py UATI 9400 OUT` + `soak/analyse.py` -> `soak/summary.txt`.
**Expected** listeners and memory flat after warm-up. **Actual** listeners +1 per 10 s, after forced GC too (218 -> 254 in 6 min; 338 -> 1 151 in the soak, 238 of 240 intervals exactly +3 per 30 s): ~8 600 per day. The Pocket page's renderer RSS 233 -> 394 MB (+69 %) and PSS +120 % after warm-up, linear ~70 MB/h, while its JS heap (lowest per 30 min, and after forced GC) stays flat at 4-6.5 MB and its DOM nodes at 1 207. The console page (long-poll, no pause between requests) stays flat on every measure.
**Root cause** listeners PROVEN (code + the exact 10 s rate): `PocketChannel.pace()` returns `idleMs` = 10 000 when idle (`presence/web/channel.mjs:206`), so the loop naps between requests (`channel.mjs:95`); each `nap()` adds `signal.addEventListener('abort', done, { once: true })` (`channel.mjs:110-116`) on the loop's long-lived AbortSignal and never removes it when the timer fires (`once` removes it only if abort fires). The console's channel has `pace() = 0` (`:146`), so it never naps: no growth. The renderer's RSS growth: cause NOT proven (not JS heap; 1 000 listeners cannot hold 160 MB); HYPOTHESIS: per-poll or per-frame native allocations of the Pocket page (Blink/Oilpan or raster memory) that a heap snapshot does not show. What would prove it: a 1 h run with `chrome://tracing` memory-infra dumps of the Pocket renderer (partition_alloc / blink_gc / skia / cc), and the same with the figure hidden.
**Fix** in `nap()`, remove the abort listener when the timer fires (`signal.removeEventListener('abort', done)` in `done`, or use `AbortSignal.any`/one listener per loop); then re-measure the renderer and fix what the memory dump shows.
**Done when** a 1 h Pocket page shows listeners flat after warm-up and renderer RSS growth < 5 % per hour after warm-up (and < 20 % over 2 h), on headless Chromium and on one real phone browser.
**Regression risk and checks** the channel's pause/resume and visibility handling (`tests/e2e` Pocket presence tests, channel unit tests); hurry() after a sent question.

### OPS-09 The idle console uses about half a core, drawing 60 frames a second
**Severity** P2 (P1 if a visible-browser measure confirms > 15 % of a core) · **Class** behaviour · **Subject** S-main · **Criterion** H3 · **Journey** the owner leaves the console open in a tab, nothing happening (a laptop on battery, a desktop all day).
**Reproduce** `harness/`: an individual started as in HOWTO; `python -I idle.py UATI 600 idle.json` (10 one-minute windows); `python -I probe.py POCKET_PORT 0 out.json` (console vs about:blank) and `python -I probe2.py out.json` (main-thread split, frame rate) -> `idle/`.
**Expected** idle use of the entity <= 15 % of one core. **Actual** browser total 52.0 % mean (renderer 43.4 %, GPU process 8.4 %), flat over 10 min; about:blank in the same browser 0.5 %. The page lays out and restyles 60 times a second (60 layouts/s, 60 style recalcs/s, 60 rAF/s); main-thread task time 10.6 % (script 4.8 %), the rest software raster and compositing. Kind H, headless with SwiftShader: on a GPU-backed visible browser the raster share moves to the GPU, so the CPU figure there is unknown (>= the 10.6 % main thread).
**Root cause** HYPOTHESIS, with evidence: while the living body is worn and not slowed, the renderer's idle ("ambient") frame cap is the responsive rate, 60 fps, not the 30 fps ambient cap its header promises: `presence/web/renderer.mjs:228` (`this.engine.skin && !this.living?.slow ? LIFE.responsiveFps : LIFE.ambientFps`; `LIFE.ambientFps: 30`, `responsiveFps: 60`, `presence/web/motion.mjs:30-31`; header `renderer.mjs:1-3`). The measured 60 layouts/s fits that line. The entity always moves by owner decision (ADR-148: reduced motion does not still it), so frames never stop. What would prove it: the same measure with `living.slow` forced true (or the cap changed in a scratch copy) showing ~30 layouts/s and about half the renderer CPU.
**Fix** cap idle frames of the living body at the ambient rate (30 fps or lower, e.g. 20) when nothing reacts, keep 60 fps only for responses; consider a lower idle rate after N minutes without input.
**Done when** on a visible browser (GPU) and in this headless measure, the idle console page uses <= 15 % of one core over 10 min and GPU use does not grow; the frame rate at rest is the ambient cap.
**Regression risk and checks** the owner's "always moves, always composes, varied" rule (motion must still read as alive at 30/20 fps: owner look); `tests/e2e` presence/motion tests that count frames; Pocket uses the same renderer (measure it too).

### OPS-10 A killed forget leaves stale archives holding the forgotten task, and repeating the forget says "absent"
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F4 · **Journey** `nsf forget research ID` is interrupted (kill, power cut).
**Reproduce** `crash/`: `python fg.py 4` (raw `fg.jsonl`).
**Expected** a repeated forget completes the archive rewrite or says that archives still hold the record. **Actual** killed at 0.74 s: the task's rows already gone, checkpoints 2 and 3 left `stale` with the task inside, a `.nsf-partial-*` file in the folder; `nsf forget research ID` again -> `{"effects": {}, "status": "absent"}`. The next forget of another task rewrote them (trial 3). Restore replays forgets, so `nsf checkpoint restore` would not bring it back; `archive unpack` would (OPS-01).
**Root cause** HYPOTHESIS: the rows are deleted before the archives are rewritten and the second call finds no rows, so it returns "absent" without looking at stale archives (`instance/governance.py:1477`, `:1652`). Proof: a forget whose rewrite is killed, then a second forget, with a trace of the archive step.
**Fix** record the pending archive rewrite in the same transaction as the row delete (a tombstone with "archives pending") and finish it at the next forget or start; "absent" should still rewrite stale archives that hold the id.
**Done when** after a killed forget, the next start or the repeated forget leaves every archive valid and without the id.
**Regression risk and checks** forget tests, checkpoint verify.

### OPS-11 A second `nsf start` prints a traceback and a false "is running"
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F1 (start/stop) · **Journey** the owner runs `nsf start` again in another terminal (forgot it was running).
**Reproduce** `crash/`: start `crash2`, then a second start 0.3 s and ~60 s later (raw `two-starts-at-once.log`, `two-starts-second-later.log`).
**Expected** "NeuroSciFi is already running (console at …)." exit 0 or 1, nothing started. **Actual** Pocket "cannot listen on 127.0.0.1:27416: Address already in use"; the console prints a 25-line traceback ending `AttributeError: 'ConsoleServer' object has no attribute 'audio_beacon'`; the second run prints "NeuroSciFi is running." then "the owner console … stopped (exit 1)". Its research worker ran a few seconds beside the first (leases kept that safe). The first run was not disturbed.
**Root cause** PROVEN (code read + traceback): the bind fails inside `super().__init__` (`console/server.py:1234`) before `self.audio_beacon` is set (`:1237`); the error path calls `server_close` (`:1261-1262`), which touches `self.audio_beacon`. The false "is running" comes from `start_cli.py:475-477` (see OPS-05).
**Fix** a single-instance check at the top of `nsf start` (a lock file next to the individual, or the live heartbeat); make `server_close` tolerate a half-built server.
**Done when** the second start prints one sentence naming the running console and starts nothing; no traceback.
**Regression risk and checks** stale lock after a crash (use flock, not a PID file).

### OPS-12 With a slow model and an earlier remark, a world question is answered as talk
**Severity** P2 · **Class** behaviour · **Subject** S-main · **Criterion** F2 · **Journey** the model is slow (> 6 s to route); the person has already said something, then asks a factual question.
**Reproduce** `faults/`: `curl -s "127.0.0.1:27500/fault?svc=model&mode=slow&delay=40"`; `python matrix.py m_model.jsonl model slow` (raw `m_model.jsonl`, slow row).
**Expected** a question that reads as a world question is researched (or the person is told it was not). **Actual** answered as talk after 46.6 s, labelled "Conversation; nothing was looked up" (the label is honest).
**Root cause** PROVEN (code + run): the model router times out at 6 s (`dialogue/route.py:16`), the fallback (`route.py:148-150`) sends a question to research only when `previous is None`.
**Fix** in the fallback, route by the cues alone (a question cue without opinion cues -> research) whatever the history; or say "I could not decide whether to look this up" with a one-tap research.
**Done when** the slow cell routes the fixture question to research.
**Regression risk and checks** follow-up questions in a conversation ("why?") going to research by mistake; route tests.

### OPS-13 Search outages are told in engineer words, or not at all
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** F2 · **Journey** the search engine is down, hung or returns garbage; the person asks a question.
**Reproduce** `faults/`: `python matrix.py m_search_memory.jsonl search refuse,hang,500,slow,garbage,cut`; console page under search hang: `python page.py` (screenshot `page_search_hang_question.png`).
**Expected** "The search engine is not answering; start it with …" within 30 s. **Actual** limitations "searxng: searxng_unreachable: … [Errno 111] …", "searxng: bad_response: unparseable JSON: Expecting value: line 1 column 1 (char 0)"; the same fault ends `completed` (refuse, garbage: "No source was read …") or `failed` (hang, 500, cut); the console card under hang says "The evidence read does not answer the question. The sources may be out of date …", which blames the sources. At start-up a hung search took 35.2 s. No fix command is named.
**Root cause** PROVEN for the words (stored limitations, `m_search_memory.jsonl`); the mapping from provider error to the person's sentence is missing (HYPOTHESIS on where: the answer card renders limitations as stored).
**Fix** map provider failures to one plain sentence per cause (not running / not answering / answering wrongly) with the command (`nsf services status searxng`, `nsf setup --with search`); one status (`failed`, "search was unavailable") for every outage.
**Done when** each search fault mode gives the same plain sentence and the command within 15 s.
**Regression risk and checks** partial outages (one provider down while others answer) must not claim "search is down".

### OPS-14 No diagnostic notices a down search engine in a core install with a search URL
**Severity** P2 · **Class** configuration · **Subject** S-main · **Criterion** F2 · **Journey** an owner with a core install and a configured `searxng_url` runs `nsf check` because answers are empty.
**Reproduce** `faults/`: `bash diag.sh search refuse` (and `hang`, `garbage`) -> `diag_search_*.txt`.
**Expected** `nsf check` (or `nsf web status`) says the configured search engine does not answer. **Actual** `nsf check`: "search left out: not part of the core install" and "NeuroSciFi is ready for its first question."; `nsf web status`: searxng health `null`, providers "unused"; `nsf services status`: "this is a core install, without the stack services".
**Root cause** HYPOTHESIS: `nsf check` takes its service list from the install profile (`check_cli.py:12`, "each service the install includes"), not from the configured endpoints. Proof: `nsf check` with `searxng_url` set and the stand-in refusing, traced through check_cli's service selection.
**Fix** check every configured endpoint (search, model, memory, voice) whatever the profile.
**Done when** `diag.sh search refuse` shows a failing search line in `nsf check` with exit != 0.
**Regression risk and checks** core installs without search must still pass.

### OPS-15 No owner guide for restoring on a new machine; a missing archive is listed as valid
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** F4 · **Journey** the machine is replaced; the owner kept the checkpoint archive.
**Reproduce** `data/`: `bash newmachine.sh` (raw `newmachine.txt`).
**Expected** a desktop guide says what to keep and one command restores it. **Actual** `nsf checkpoint restore` takes only an id from the live registry ("argument id: invalid int value" for a path); the working way, `nsf archive unpack ARCHIVE individual.sqlite` over a fresh file, is documented only in RUNBOOK §5 (systemd deployment) and `guide/ARCHIVES.md` (as a format tool). After it, `nsf checkpoint list` shows the old machine's checkpoint `valid` at a path that does not exist here. Settings of the old machine (endpoint URLs) come along silently. The restored file also brings back forgotten records (OPS-01).
**Root cause** PROVEN: `list` never checks the file; only verify/restore mark `missing` (`instance/checkpoints.py:266-269`).
**Fix** `nsf checkpoint restore PATH` (archive path) with forget replay; a guide page "Moving to a new machine"; `list` checks file existence.
**Done when** `newmachine.sh` works with `nsf checkpoint restore <archive>` and the guide; `list` shows `missing`.
**Regression risk and checks** archives from older schemas (migration on restore).

### OPS-16 Disk full and a read-only folder are not told in plain words
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** F4 · **Journey** the disk fills up, or the data folder becomes read-only (permissions, a remount).
**Reproduce** `data/`: `unshare -rm sh diskfull.sh` (raw `diskfull.txt`); `bash readonly.sh` (raw `readonly.txt`).
**Expected** "The disk is full (N MB free); free space and try again." / "The data folder is not writable." **Actual** 1 MiB free: "1015808 free bytes is below the 67108864-byte reserve" (numbers); 0 bytes: "database error: disk I/O error"; `nsf talk` dies with a traceback (dialogue turns bypass the reserve). Read-only: `nsf doctor` says "individual.webcache.sqlite is corrupt (attempt to write a readonly database); it is disposable…" (wrong: it is not corrupt); `nsf start`: console PermissionError traceback, then "NeuroSciFi is running." then "the owner console … stopped (exit 1)". No data was damaged in either case (integrity ok after space/permission returned).
**Root cause** PROVEN by the outputs; the error-to-sentence mapping for ENOSPC/EROFS/EACCES is missing (HYPOTHESIS on the single place to add it: the store's write wrapper).
**Fix** map SQLITE_FULL / ENOSPC and readonly/permission errors to plain sentences in one place; doctor checks writability before calling a file corrupt.
**Done when** both scripts produce plain sentences, no traceback, and doctor says "not writable".
**Regression risk and checks** none known beyond message tests.

### OPS-17 After the clock steps back, research reads fail "rate_limited" for as long as the step
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F2 (robustness) · **Journey** NTP corrects a fast clock (any step back > 15 s) while `nsf start` runs.
**Reproduce** `data/clock_spub/`: `bash mk.sh clk3; bash ratelimit_step_back.sh clk3 -60` (raw `clk_ratelimit_step_back_60s.txt`).
**Expected** the next question reads its sources. **Actual** `failed`, "Nothing could be read: every source tried failed (site1.uat.test: rate_limited, …)" for each question until the worker restarts or real time passes the step (-8 d: 8 days). Control without a step: 3/3 completed.
**Root cause** PROVEN: per-host pacing on the wall clock: `webcortex/net.py:1090` `clock=time.time`; `net.py:1602-1610` `slot = max(now, last + interval)`, `wait > policy.timeout` -> `FetchError("rate_limited")`. Same pattern HYPOTHESIS for stored back-off (`net.py:1586-1592`, `cache.py:203-206`).
**Fix** pace with `time.monotonic()`; clamp stored back-offs to their original length from now.
**Done when** the reproduce script prints `completed` for both questions.
**Regression risk and checks** pacing tests; politeness to real hosts must not change.

### OPS-18 An hourly monitor set while the clock was ahead stays silent until the clock catches up
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** (robustness) · **Journey** the clock is days ahead, a monitor is added, the clock is corrected.
**Reproduce** `data/clock_spub/clk_monitor_tick.txt`: `UAT_CLOCK_OFFSET=691200 nsf web monitor add --db DB --interval-hours 1 "price of tomatoes"`; `UAT_CLOCK_OFFSET=698400 nsf web tick --queue --db DB`; `UAT_CLOCK_OFFSET=7200 nsf web tick --queue --db DB`.
**Expected** the monitor runs within an hour of the correction. **Actual** `queued: []`; `next_run_at` stays true + 8 d.
**Root cause** PROVEN: due test `next_run_at<=now` (`webcortex/scheduler.py:642`); `next_run_at = now + interval` set on the wall clock (`:652`), never clamped.
**Fix** treat `next_run_at > now + interval` as due (or clamp it). **Done when** the third command queues the monitor.
**Regression risk and checks** monitors with long intervals; scheduler tests.

### OPS-19 Console reads slow down with the number of research tasks (no time index on web_tasks)
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** F6 / scale · **Journey** a long-lived individual (months of questions) opens the console.
**Reproduce** `data/f6_huge/`: `fill_huge.py DB 110000` on a stopped individual, start it, `bash measure.sh huge`; in-process `python profile_handlers.py DB` (`profile_huge.txt`).
**Expected** reads that show the latest few items stay near constant. **Actual** at 110k tasks (784 MB): `/api/self` 3.51 s p50 (44x the empty individual), `/api/presence` 0.63 s, `/api/web/tasks` 0.51 s, `/api/web/resume` 0.57 s (10x each); presence is polled by every open page. Start-up, page load and remarks unchanged.
**Root cause** PROVEN: web_tasks has only `(status, updated_at)` and `(family, created_at)` indexes (`instance/schema.py:2082-2083`, `3376-3377`); listing queries sort the whole table (`SCAN web_tasks / USE TEMP B-TREE FOR ORDER BY`), and `readiness.py:189-192` sorts once per mode (10 modes) by `coalesce(finished_at, updated_at)`. With probe indexes on a copy: `/api/web/tasks` 0.205 -> 0.002 s, resume 0.535 -> 0.002 s; `/api/self` stayed 2.8 s (readiness needs an expression index or a bounded query).
**Fix** time indexes (+ an index on `(mode, coalesce(finished_at, updated_at))`) in a migration; keep result/checkpoint blobs out of the hot row.
**Done when** the four endpoints stay < 0.15 s p95 at 110k tasks.
**Regression risk and checks** migration time on large files; write cost of extra indexes; `tests/test_readiness.py`.

### OPS-20 The CLI's "pick up where we stopped" names an older task once the interrupted work has finished
**Severity** P3 · **Class** behaviour · **Subject** S-main · **Criterion** D3 · **Journey** two tasks were interrupted by a crash and later finished; the owner asks the CLI to pick up.
**Reproduce** `crash/`: `python d3.py 6` (raw `d3.jsonl`, rounds 1, 3, 5 then the following single-task round).
**Expected** the most recently interrupted work. **Actual** console API named the latest interrupted task 6/6; the CLI named a task of the previous round 3/3 (the last task the CLI surface itself talked about). On `crash1` an early failed action was named in every probe ("failed is unresolved").
**Root cause** PROVEN by the documented ordering (`webcortex/resume.py:9-12`: unresolved first, then the task this surface last talked about, then recency): it is per surface by design (D-V1); the result surprises when the surface's last task is older than the interrupted one.
**Fix** after a restart, rank tasks interrupted by that restart above "this surface last talked about"; let a failed task older than the last restart drop out of "unresolved" after it was shown once.
**Done when** `d3.py` gives the latest interrupted task 6/6 on both surfaces. **Regression risk and checks** D-V1 behaviour for the normal (no crash) case; resume tests.

### OPS-21 `nsf web memory status` takes 90.7 s when the memory service hangs
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** F2 (diagnostics) · **Journey** the owner checks memory status because answers seem to forget.
**Reproduce** `faults/`: `curl -s "127.0.0.1:27500/fault?svc=embed&mode=hang"; curl -s "127.0.0.1:27500/fault?svc=rerank&mode=hang"`; `time nsf web memory status` (raw `memstatus_hang.txt`).
**Expected** a status within ~15 s. **Actual** 90.7 s, exit 0, "no answer within the deadline" (stand-in log: 3 rounds of embed + rerank `GET /v1/models` at 15 s each).
**Root cause** PROVEN for 15 s per probe (`inference/gateway.py:526`, `timeout=min(read_timeout, 15.0)`); HYPOTHESIS for the three rounds (retries or three callers): a trace of the command would prove it.
**Fix** one probe per endpoint, in parallel, 5 s each. **Done when** the hung case answers in <= 10 s. **Regression risk and checks** slow-starting memory service reported as down (say "not answering yet").

### OPS-22 `/api/llm/status` waits 15 s when the model hangs
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** F2 · **Journey** the console's model status view while the model hangs.
**Reproduce** `faults/`: model `hang` or `slow`, `curl` `/api/llm/status` with the console token (raw `m_model.jsonl`, report views: 15.1 s / 15.0 s).
**Expected** an immediate "not answering" status. **Actual** 15 s per request.
**Root cause** PROVEN: the status probes `GET /models` with a 15 s cap (`inference/gateway.py:526`). **Fix** answer from the last probe result and refresh in the background; 3-5 s probe.
**Done when** `/api/llm/status` < 1 s under hang. **Regression risk and checks** stale status shortly after recovery.

### OPS-23 No network and a captive portal are never named
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** F2 · **Journey** the laptop is offline or behind a hotel sign-in page.
**Reproduce** `faults/`: `bash net_all.sh` (raw `m_net.jsonl`; `UAT_NET=offline|portal` through the hook).
**Expected** "No network connection" / "A network sign-in page answered instead of the site". **Actual** offline: "Nothing could be read: every source tried failed (site1.uat.test: connect_failed, …)"; portal: "No usable claims were extracted from 3 sources read" (the portal pages counted as sources). All within 30 s; recovery without restart.
**Root cause** HYPOTHESIS: no connectivity classification across failures (all hosts connect_failed = offline; same login page from every host = portal). Proof: a code search for such a check in webcortex/net.py and the answer writer.
**Fix** classify "all sources failed to connect" as offline and identical sign-in pages as a portal; say so. **Done when** both conditions give the plain sentence.
**Regression risk and checks** one site down must not read as "offline".

### OPS-24 Checkpoint and restore messages are thin or misleading
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** F4 · **Journey** the owner restores or forgets.
**Reproduce** `data/`: `recover.sh truncate` (`nsf archive unpack` prints nothing on success); `nsf checkpoint restore 2 restored.sqlite` (raw `r1.json`); `t_stale.sh` (epoch forget).
**Expected** each command says what it did. **Actual** `archive unpack` prints nothing; the restore result's `settings_carried` key holds the epoch-replay result (`deleted/epochs/derived_deleted`) instead of settings; a second forget that leaves archives stale says nothing because they were already stale (`instance/cli_memory.py:36-38`).
**Root cause** PROVEN by outputs and `cli_memory.py:36-38`. **Fix** a one-line result for unpack; a correct key name; say "N archives still hold forgotten records" whenever any does.
**Done when** the three commands print the plain results. **Regression risk and checks** JSON consumers of the restore result.

### OPS-25 One command run with the clock days ahead permanently expires recent evidence
**Severity** P3 · **Class** behaviour · **Subject** S-main · **Criterion** (robustness) · **Journey** a wrong date > 7 days ahead (RTC fault), any `nsf` command.
**Reproduce** `data/clock_spub/clk_cli_observe_plus10d.txt` (`nsf init`, `nsf epoch start e1`, 3 x `nsf observe`, then `UAT_CLOCK_OFFSET=864000 nsf observe …`).
**Expected** a clock far ahead of the newest record is noticed (as `sleep/cycle.py` does) before expiring anything. **Actual** evidence 3 -> 1 (3 consolidated to readings, deletion_log +1); the +10 d record lives until true + 17 d. Beliefs unchanged.
**Root cause** PROVEN: `instance/governance.py:1753-1755` sweep with wall `now` on every command; no check against the newest stored time.
**Fix** refuse to expire when `now` is far beyond the newest stored timestamp; say the clock looks wrong. **Done when** the reproduce keeps the 3 observations.
**Regression risk and checks** real long absences (weeks) must still expire.

### OPS-26 A burst of simultaneous requests gets "connection reset" (listen backlog 5)
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** F6 (limits) · **Journey** several clients (API, MCP, pages) at once.
**Reproduce** `data/f6_huge/`: `python -I f6_load.py 27662 <datadir> 1 30 30 out.json` (11/60 reset); `python -I backlog_probe.py 60 0.5` (`backlog_probe.txt`: 27-35/60 reset with the default, 60/60 ok with 128).
**Expected** requests queue or get a plain "busy". **Actual** TCP reset; nothing stored (clean). A browser would show "Server stopped. Restart `nsf console` …" (`console/web/console.js:271-276`), which is false.
**Root cause** PROVEN: `ConsoleServer` (`console/server.py:1208`) inherits socketserver's `request_queue_size = 5`. **Fix** `request_queue_size = 128` on the console (and Pocket) servers.
**Done when** 60 simultaneous POSTs give 0 resets. **Regression risk and checks** none known.

### OPS-27 The busy answer is not in plain words; Pocket's limit answers are empty
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** F6 (limits) · **Journey** the instance is busy writing; a request waits > 2 s.
**Reproduce** `f6_load.py … 1 30 30` -> 4/60 HTTP 503 `{"error": "instance busy; retry"}`.
**Expected** "Your machine is busy with another request; trying again…" and an automatic retry. **Actual** the API words are shown as is (`console.js:283-285`); Pocket's own limits answer 429 with an empty body (`pocket/server.py:448, 467, 981`).
**Root cause** PROVEN for the API text (`console/server.py:1166-1167`); the page wording is HYPOTHESIS (not seen in a browser; a forced-busy browser run would prove it).
**Fix** plain sentence + retry honouring Retry-After; a body for Pocket's 429. **Done when** a forced-busy browser run shows the sentence and the retry succeeds.
**Regression risk and checks** retry storms (cap retries).

### OPS-28 The learning-cycle kill test fails on a slow runner because of its own timing
**Severity** P3 · **Class** testing · **Subject** S-main · **Criterion** (CI health) · **Journey** CI run 48985912903 `assert 0 == 1`.
**Reproduce** `history/`: the unmodified test pinned to one loaded CPU (`taskset -c 0` + one busy loop): 3/4 runs fail with the CI message (`history/NOTES.md` (c)).
**Expected** the test waits for the fresh process to die. **Actual** it kills the process group (`tests/learning/test_learning_cycle.py:412`) but the fresh process is in its own session (`learning/candidate.py:667-668`) and dies only by its parent-death signal, asynchronously; the sweep then rightly keeps the folder.
**Root cause** PROVEN (300/300 probe, reproduction). **Fix** (test) wait until `_in(scratch) == []` as the `alone` test does; correct the docstring.
**Done when** 20/20 passes pinned to one loaded CPU. **Regression risk and checks** none (test only).

### OPS-29 The 7-day soak simulation's "heap growth" failure is a measurement artefact
**Severity** P3 · **Class** testing · **Subject** S-main · **Criterion** F5 (the simulated soak, not the live one) · **Journey** `scripts/soak_sim.py` 7 days.
**Reproduce** `history/`: 7 days -> last-day heap 2,339k vs ~150k (FAIL); 14 days: days 8-13 flat, only the last value high (raw `soak7.json`, `soak14.json`).
**Expected** a stable heap reads stable. **Actual** the last day fails the growth check.
**Root cause** PROVEN: `scripts/soak_sim.py:211` collects garbage only for a sample at midnight; START is 06:00 (`:56`), so the last group is a 6-hour partial day whose last sample is read without a collection. One-line change (`soak7_gc.diff`) -> last day 84k, all six checks ok. Not a product leak; the live soak (§3) shows no heap growth either.
**Fix** collect before the run's last sample. **Done when** 7-day sim passes. **Regression risk and checks** none (script only).

### OPS-30 Two CI flakes still have no proven cause
**Severity** P3 · **Class** testing · **Subject** S-main · **Criterion** (CI health) · **Journey** CI.
**Reproduce** (a) `tests/sleep/test_sleep_demo.py:81` (`scripts/sleep_demo.py --part 1 --quick`): 0/35 + 0/10 local failures; an injection (writes paused from night 3, `history/scripts/oc_inject.py`) reproduces CI signature 1. (b) `tests/e2e/test_console_shell_e2e.py:366` send-after-stop: 0/30 local.
**Expected** a cause per flake. **Actual** HYPOTHESIS only: (a) the demo never checks that a night's tick opened a cycle (`sleep_demo.py:1117,1140,1158,1176` read `cycles(db)[-1]`), so any admission refusal shows as the CI failure; (b) the web-status pre-read returned "off" or the click landed before the page was ready. What would prove them: the demo recording each tick's action/reason; a Playwright trace of a failing CI run.
**Fix** (a) assert each night's tick opened a cycle and print the refusal reason; (b) record traces on failure in CI.
**Done when** the next failure of either carries its cause. **Regression risk and checks** none (tests only).

## 6. Observations (not findings)

- **Pocket names LAN addresses while bound to 127.0.0.1.** `nsf start` prints `[pocket] Listening on https://127.0.0.1:27710`
  and then `Open on your phone or tablet: https://<hostname>:27710, https://<LAN-IP>:27710, …` and a setup page at
  `http://<LAN-IP>:27711/`, none of which a phone can reach with `--bind 127.0.0.1` (seen in every start here, e.g.
  `idle/start_banner.txt`). For the security / day-1 lanes.
- **Direct queries to Wikipedia and other public APIs.** Besides the configured SearXNG, the research worker queried
  `en.wikipedia.org` directly (real HTTP 429 answers seen in limitations, `faults/NOTES.md`). This is the default provider list
  (`webcortex/config.py:126-128`: openwebsearch, wikipedia, arxiv, openalex, crossref, pubmed, pypi, npm, osv, github) and is
  documented in `docs/guide/PRIVACY.md:19` ("Search queries … to … the structured APIs", web access on). Reported neutrally for
  the lead's "no external call" expectation: the owner is told in the privacy guide, not at setup or per question.
- **Logs and private words: pass.** No `*.log` files; `internal-state.jsonl` is capped (`internal_state.py:40` HISTORY_KEPT=720,
  trimmed at 2x `:329`); the private markers of remarks and questions occur only in `individual.sqlite`/`-wal`, not in the web
  cache, inference ledger, internal state, start output or the user journal (`faults/NOTES.md`, "Logs and private text").
- **Schema upgrade under kill -9: works.** 9 kills during S-pub (38) -> S-main (39) upgrade: next start redoes the safety copy and
  migration, says so, one valid safety copy, nothing lost (`crash/mig.jsonl`). S-main file opened by S-pub refuses in plain words
  before writing anything, file unchanged (`data/clock_spub/NOTES.md`).
- **WAL deleted after a hard kill** silently loses the last turns (SQLite semantics). Only matters to an owner who copies
  `individual.sqlite` alone as a backup; no guide says to copy the `-wal` or use a checkpoint (`data/NOTES.md` §1c).
- **All remarks of the owner share one dialogue thread** across surfaces (`dialogue/store.py:18,37-41`, 3 h gap): five
  "conversations at once" are one interleaved conversation, and each reply's prompt carries the other remarks. A live F6 run
  should check replies for borrowed subjects (`data/f6_huge/NOTES.md`).

## 7. What was not checked

- Anything with the live model (L): F6's 10 s bar, D3 as the criterion states it, plainness judged by a model or person.
- A kill inside a tool's own execution (the INTERRUPTED question, `nervous/loop.py:2233-2245`), a non-idempotent action
  (service record add, terminal command), the synthesising and evaluating stages, power cut / OS crash (WAL durability).
- The console page in a browser after a kill; the Pocket surface under faults; memory faults with a non-empty knowledge base
  (the memory models were never consulted: no knowledge items); a real SearXNG losing its upstream engines; start-up slow/cut cells.
- A real suspend/resume (the clock step was simulated); sleep cycles and long actions under a clock step.
- Pocket hourly limits; tables other than evidence, web_tasks and dialogue_turns at scale.
- F5 and H3 in a visible browser on a person's screen, on a phone, or with a GPU; F5 beyond 2.6 h; the soak used the stand-in model.
- The standard install's containers (core profile only: the stack would start containers on this host).
- WebKit / Safari.

## Note by the lead on the local suite
Local run on `ba24db97` (detached worktree, 2026-12-16): all groups pass except `test_learning_driver_the_cheater_s_roots_never_hold_the_home` and two cases of
`test_read_ahead.py::test_an_interruption_with_read_ahead_in_flight…` (`cancel`, `deny_mid_run`). In a clean clone of the same commit all three pass (3 passed in 7.94 s).
The first fails every time on this host, with its 105 worktrees; the other two failed under load, cause not proven.

## Item: nsf sleep now hang

The security lane killed `nsf sleep now` in its first SEC-03 run after more than 20 minutes. The identical second run
finished. Evidence is in `sleepnow/` (`NOTES.md`, scripts, `out/`); its kinds are D and S.

- **Result:** seen once, not reproduced in 11 tries of that sequence with stdin like the security lane's (/dev/null), nor in
  about 30 more `sleep now` runs. Those runs covered a core install with sleep on, a hanging or slow stand-in, learning at `propose`,
  `nsf start` beside it, and 8 rounds of `sleep now` with 2 `sleep tick` at once. The longest took 1.6 s.
- **Where run 1 was:** idle. Its capped scope used 26.3 s of CPU in 25 min 15 s, with a 92 MB peak; run 2 used 35 s of CPU in 13 s
  (`sleepnow/out/security_run_accounting.txt`, from the user journal). So it was not a long learning stage, not memory
  pressure and not load from other lanes.
- **What the path can wait on** (an audit hook): one SQLite open and one `input()` without `--yes`. A full cycle with `--yes` adds only SQLite opens. There is
  no socket, no lock and no model call; sleep makes none.
  - The only wait with no bound is the confirmation question.
  - With an open stdin that never sends EOF, the question waits for good. Reproduced in slp2: py-spy shows `_ask_now
    (sleep/cli.py:474)` and wchan `anon_pipe_read`. With `>/dev/null`, nobody sees the question.
- **Classification:** a wait at an invisible confirmation prompt. This is the only cause the code allows (HYPOTHESIS for run 1:
  its stdin was not recorded). It is not a real hang, not a long stage, not lock waiting and not contention.
- **Stop behaviour:**
  - Ctrl-C ends it (rc 130), at the question or mid-cycle, but prints a Python traceback (up to 29 lines).
  - SIGTERM ends it silently (rc 143).
  - After every stop the file was intact (`integrity_check` ok). An interrupted cycle is finished by the next tick, even when SIGTERM left
    a lease (a dead holder's lease is taken at once, `sleep/cycle.py:566-572`). No cycle was left locked.
- **Correction for the security lane's SEC-03 table:** the row "`nsf sleep now` → stale" says nothing about sleep. That
  call never starts a cycle: there was no `--yes` and stdin was EOF, so the answer was "Nothing was started", and sleep is off by default
  ("sleep is off (sleep_off)" even with `--yes`). Run 2's `sleep_cycles` is empty. Whether a cycle on a sleep-on
  individual touches a stale archive was not tested.

### OPS-31 `nsf sleep now` waits without limit at a question nobody can see when its output is redirected
**Severity** P3 · **Class** interface · **Subject** S-main (the prompt is in v1.0.0's sleep CLI as well; S-pub not run) · **Criterion** F2 ("nothing hangs"; the wait is at a prompt, not on a service: with every stand-in service hanging, `sleep now --yes` still ended in 1.6 s, a pass for F2 on this path) · **Journey** a script or agent runs `nsf sleep now > log` with stdin inherited from a pipe or terminal.
**Reproduce** `sleepnow/run_sec03.sh slp2 pipe 0 125` (the security sequence with stdin an open FIFO), or simply
`sleep 999 | nsf sleep now --db DB > /dev/null`. **Expected** a command that cannot ask refuses at once, as it already does for `--json`
("add --yes"). **Actual** it waits with no limit (125 s, then stopped), and the question went to /dev/null. Ctrl-C then prints a
Python traceback, not one sentence. With stdin /dev/null it ends at once: "Nothing was started", rc 2.
**Root cause** PROVEN by slp2 (py-spy) and the audit: `sleep/cli.py:470-476` calls `input()` whenever `--yes` is
missing. Only `--json` is refused up front (`sleep/cli.py:483`). `_handler` (`sleep/cli.py:716-733`) catches `Refused` but not
`KeyboardInterrupt`. That this caused the security lane's run 1 is HYPOTHESIS: its stdin was not recorded, and this session's
Bash tool gives /dev/null. **Fix**
1. Ask only when stdin and stdout are terminals. Otherwise refuse in one line, as the `--json` rule does ("Starting a cycle asks first: add --yes").
2. Catch `KeyboardInterrupt` in `_handler` and say "Stopped. The cycle goes on at the next pass." (or "Nothing was started.").

The same check suits every `approvals.at_terminal` caller (`instance/approvals.py:248`).
**Done when** `sleep 999 | nsf sleep now > /dev/null` ends within 1 s with rc 2 and a plain refusal, and Ctrl-C prints one line.
**Regression risk and checks** scripts that pipe "y" into the prompt would need `--yes`: grep the tests and docs for that; `tests/sleep/`.
