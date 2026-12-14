# Hardware measurements of the v1 release candidate, 2026-12-14 (lane m1, owner decision D-V8)

Measured on the reference machine only: NVIDIA DGX Spark (GB10, aarch64, 20 cores, 121.9 GiB unified memory), tree
`a7f98150` (branch `v1-rc`). Machine facts from read-only commands: `raw/facts.txt`. Mac Studio and x86 were not used.

Owner's word (D-V8): read-only use of the running services (model, voice, memory, search) with a throwaway individual;
nothing stopped, restarted or reconfigured, so **service cold start is not measured**. Every individual here is a
scratch one; the owner's individual, settings and data were not opened. The keys are named by path and read by the
product, never copied (`raw/` was checked for both key values: none present). The measurements ran after the live run
(D-V5) had finished, with no other lane running; unrelated containers of other projects stayed resident, as in every
earlier measurement on this machine.

Method: `scripts/measure.py SCRATCH raw SECTION...` (sections prepare, ttft, check, checkpoint, servers, voice,
memory), run once as one capped command; `scripts/facts.sh`. Each section writes `raw/<section>.json` with every
individual reading. Timings of commands are wall time of a new process, as a person runs them (the interpreter's own
start is given separately: `nsf --version` p50 0.29 s). Pages: Playwright's Chromium, each load in a new browser
context (empty cache, service workers blocked), 1280 x 800, the first load in a just-launched browser.

## Floors

The spec sets **no numeric hardware floor**: section 2 ("Hardware") says budgets are set from the first measured run
before tuning, and the release record's floors (section 6) hold none for hardware. This is that first run, so no row
below is "met" or "not met"; each figure is a candidate budget for the release lead to set. Where the code or an
earlier measurement holds a reference, it is named, not used as a floor.

## Results

| Measure (spec / brief) | Result | Reference |
|---|---|---|
| First answer token, short answer through the gateway (streaming, 10 calls, one at a time) | p50 143 ms, p90 185 ms, max 227 ms | 141 ms p50 on 2026-11-24 (`docs/acceleration/PERFORMANCE.md`, "short reply") |
| Total time of that short answer (3-10 tokens) | p50 298 ms, p90 357 ms, max 363 ms | |
| `nsf check`, standard install, with its one real question | 1.02 s (1 run; "answered in 0.4 s") | the check's own question timeout is 30 s |
| `nsf check --no-ask`, standard install | p50 0.50 s (3 runs) | |
| `nsf check`, core install without a model (offline example task) | p50 0.58 s (3 runs), example answered | |
| Resume, "Pick up where we stopped", console route on journey C's individual (stand-in path) | p50 25.9 ms, p90 31.3 ms, max 36.2 ms (20 requests); kind `resume` every time, 0 tasks added | |
| Console process cold start (new process to first HTTP 200) | 0.27 s | |
| Pocket bridge process cold start (same) | 0.29 s | |
| Console cold page load: first contentful paint / load event / ask box visible | p50 62 ms / 119 ms / 257 ms; max 72 / 217 / 373 ms (6 loads) | |
| Pocket cold page load: first contentful paint / load event / Presence visible | p50 48 ms / 107 ms / 144 ms; max 72 / 165 / 226 ms (6 loads) | |
| Memory of the product's own processes after those loads (PSS / RSS) | console 119 / 138 MiB; Pocket 81 / 100 MiB | |
| Memory of the service containers (`docker stats`) | model 43.4 GiB, speech-to-text 4.53 GiB, memory by meaning 1.56 GiB, text-to-speech 639 MiB, search 134 MiB, ports 11 MiB | |
| Machine memory pressure | 40.1 GiB of 121.9 GiB available; swap 104.4 GiB free of 121.9 GiB; pressure stall 0; the product's own level `ok` (`nsf resources status`) | |
| Checkpoint create, 2.0 MB individual (journey C) | p50 0.33 s (5 runs; archive 108 KB each) | |
| Checkpoint restore of each | p50 0.31 s (5 runs, all exit 0) | |
| Voice: text-to-speech of one 5.1 s sentence / speech-to-text of it (`nsf voice health`, 3 runs) | TTS p50 96 ms, ASR p50 209 ms; word error rate 0 on all 3 | |

The individual for resume, the servers and checkpoints is journey C's on seed 0 (stand-in model, fixture hosts,
offline; 13 of 13 checks met when it was made). The resume figure is the console's route end to end over loopback
(`POST /api/web/tasks`), the resolver included; it calls no model.

## Requests made to the running services

- Model: **11 generating calls** (10 for the latency rows, 1 by `nsf check`'s first question); the server's request
  counter rose by exactly 11 over the section run. Non-generating: the model list (`GET /v1/models`) by `facts.sh`
  (3 runs of `facts.sh`, 2 of them while debugging) and by `nsf check`'s health look (4 runs, plus 1 while debugging).
- Voice: 3 text-to-speech and 3 speech-to-text requests (`nsf voice health`), plus its engine health probes and
  `nsf check`'s status looks.
- Memory by meaning and search: status looks only (`nsf check`, `nsf resources status`); no query.
- While the live run was going, the sections without generating calls (checkpoint, servers twice, memory, one
  `nsf check --no-ask`) were run to a scratch folder to find harness bugs; two were fixed (journey C needs its root
  made first; `nsf checkpoint list` takes no `--dir`) and Pocket's ready marker was changed from the page body to the
  Presence figure. Those numbers were thrown away. `raw/prepare.json` was written then (setup only, no timing used).

## Not measured, and why

- Service cold start: excluded by the owner's word (nothing restarted).
- Voice interruption (barge-in): needs a person speaking into a real microphone (`nsf voice selftest` is guided; its
  fake device advances by frames, not in real time, so its onset-to-stop figure would not be a latency). The code's
  own pass rule is 1,500 ms onset to stop; not checked here.
- Latency under competing work (foreground beside background requests): not run, to keep the model calls to the
  handful D-V8 allows; the 2026-11-24 figures in `docs/acceleration/PERFORMANCE.md` are the latest.
- Model handoffs: one chat model runs; the vision model is not installed on this machine.
- Behaviour with search, model, vision, network or audio unavailable: making a service unavailable was outside D-V8.
- The research worker's memory (`nsf web work` was not started: a worker on an individual with web access could fetch).
- Mac Studio, x86, phones, WebKit: not on this machine.
