# Ops lane: faults, network, diagnostics (F2, item 7) — working notes

Subject S-main (worktree src = ba24db97 + UAT docs; setup.json records commit fc87ff52). Evidence kind S (stand-in
model and services, bin/standin.py) and D for timings of the product's own code paths. Stand-in BASE 27500.
Individual: /tmp/claude-1000/uat/ops/i/fault1 (core profile; console argv given `--port 27512` in setup.json, kept 0600).
Scripts copied to this folder: matrix.py (cell driver), api.py, voiceflow.py, page.py (one headless Chromium,
channel=chromium), summarize.py, pids.sh. Raw: m_*.jsonl (one JSON object per cell).

Cell = fault set at the stand-in -> remark (POST /api/web/tasks, talk) with GET /api/inventory every 2 s alongside ->
question (POST, then GET /api/web/tasks/ID every 1 s to its end, cancelled at 100 s) -> report view (GET the finished
baseline task, the task list, /api/self, /api/presence, /api/llm/status, /api/web/knowledge, /api/web/resume) ->
fault set to ok -> recovery (remark + question, no restart).

## Model (S)
| fault | remark: s, words | question: POST s + end s, outcome | report views | recovery |
|---|---|---|---|---|
| refuse | 3.1 s, 409 "The answer model did not answer. Nothing was sent anywhere; try again in a moment." | 4.6 + 3.1 s, completed (extractive template answer) | all <0.1 s | ok |
| hang | **51.1 s**, same 409 words; nothing earlier | 8.6 + **45.6 s** (stage "synthesizing" for 44 s, then the template answer at the task budget) | /api/llm/status **15.1 s**, rest <0.1 s | ok |
| 500 | 0.13 s, same 409 words | 0.1 + 1.1 s completed | <0.1 s | ok |
| slow 40 | **40.6 s** then the reply (label "Conversation; nothing was looked up") | **46.6 s, answered as TALK** (question after a remark: router timed out at 6 s, fallback = talk when the thread has a previous turn) | llm/status 15.0 s | ok |
| garbage | 0.1 s, same 409 words | 0.06 + 1.1 s completed | <0.1 s | ok |
| cut | 0.4 s, same 409 words | 0.09 + 1.1 s completed | <0.1 s | ok |
A hung model never delayed GET /api/inventory (max 0.08 s over 26 probes during the 51 s remark).
Root causes: dialogue/turn.py:13 REPLY_SECONDS = 45.0 (+ dialogue/route.py:16 TIMEOUT 6.0 before it) = 51 s;
webcortex/reasoning.py:3438 answer call bounded only by the task budget (max_seconds 45, quick_lookup);
dialogue/route.py:148-150 fallback routes a question to talk when `previous` is set.
Side observation: the research worker also queries en.wikipedia.org directly (not through the configured SearXNG),
seen as "set_aside: https://en.wikipedia.org/wiki/Reverend_Insanity" and "wikipedia: rate_limited" limitations.

## Search (S)
Remark: unaffected in every mode (0.6 s, talk). Report views: all < 0.12 s. Recovery: next question completed in 1-2 s, no restart.
| fault | question end, words |
|---|---|
| refuse | 2.1 s, status **completed**, answer "No source was read: the searches returned nothing that could be read." limitations "searxng: searxng_unreachable: SearXNG unreachable at http://127.0.0.1:27506: [Errno 111] ...", "openwebsearch: daemon_unreachable: daemon unreachable at http://127.0.0.1:3210" |
| hang | 12.5 s, **failed**, "Nothing could be read: every search provider failed (searxng: timeout, wikipedia: rate_limited, openwebsearch/duckduckgo: daemon_unreachable, ...)" |
| 500 | 2.1 s, failed, "... (searxng: searxng_error, wikipedia: rate_limited, openwebsearch: circuit_open)" |
| slow 40 | 12.5 s, failed, "... (searxng: timeout, ...)" |
| garbage (portal HTML) | 2.2 s, completed, "No source was read ..." + "searxng: bad_response: unparseable JSON: Expecting value: line 1 column 1 (char 0)" |
| cut | 1.1 s, failed, "... (searxng: bad_response, ...)" |
Within 30 s everywhere; words name the part ("searxng") in engineer terms, never the fix (`nsf setup --with search`,
`nsf services status searxng`); same fault class ends as "completed" (refuse, garbage) or "failed" (hang, 500, cut).

## Memory (embed + rerank) (S) — not exercised
All 6 modes: remark 0.6 s talk, question completed in 1.1 s, report < 0.1 s, recovery ok. But the stand-in received
0 POST /v1/embeddings and 0 POST /rerank during the whole matrix: this individual's knowledge base is empty (research
results on single-domain fixture pages are never accepted; GET /api/web/knowledge -> 0 items, retrieval "lexical"), and
webcortex/knowledge.py:315 only asks the memory models when there are candidates. So a memory fault has no visible
effect here; the fallback label (retrieval {"mode":"lexical","reason": ...}, webcortex/semantic.py:470-474) was not seen.
Not proven either way for an individual with knowledge.

## Voice (asr + tts) (S) — console voice API without a microphone (voiceflow.py: session, consent, capture, a 1.2 s
tone as audio/L16 chunks, events, speech; tts.py: a typed line, its reply, GET /api/voice/speech)
| fault | voice status (probe) | ASR of an uploaded utterance | TTS of a reply (tts only faulted) | recovery |
|---|---|---|---|---|
| refuse | 0.6 s; asr/tts "unavailable", "cannot connect: [Errno 111] Connection refused" | 0.4 s asr_failed; event "Speech recognition is unavailable; type instead (text works without voice services)." | 0.3 s 409 "speech synthesis failed; the reply is shown as text" + event "Speech output is unavailable; the reply is shown as text." | ok |
| hang | 6.1 s; "timeout", "no answer in time" | 20.2 s, same words | 15.1 s 409 "speech not ready" (no event) | ok |
| 500 | 0.06 s; "unavailable", "HTTP 500" | 0.16 s, same words | 0.05 s, same as refuse | ok |
| slow 40 | 6.1 s; timeout | 20.2 s, same words | (not run separately) | ok |
| garbage | 0.06 s | 0.18 s, error bad_response, same words | 0.1 s, same as refuse | ok |
| cut | 0.07 s | 0.16 s, same words | 0.03 s, same as refuse | ok |
Typed text through the voice session kept working in every mode; the next utterance after "ok" was transcribed (0.1-0.3 s)
and spoken (wav) with no restart. Root of the 20 s: voice/engines.py:201 WhisperASR read_timeout=20.0; 15 s speech wait:
voice/hub.py:1306 speech(wait=15.0). Note: tts.py ran partly while the matrix's voice/cut recovery ran (tts toggled);
the cut ASR row is unaffected (asr only).

## Start-up moment (fault set before `nsf start`; startup.py) (S)
In all 10 start-up cells nsf start came up (console answered /api/self 1.1-1.2 s after start; 4 processes alive before
and after), no child exited because a service was down, and recovery after "ok" needed no restart.
| cell | console up | remark | question | recovery |
|---|---|---|---|---|
| model refuse | 1.2 s | 1.6 s 409 "The answer model did not answer..." | 4.6 + 3.2 s completed (template) | ok |
| model hang | 1.2 s | **45.1 s** 409 same words | 8.6 + **45.7 s** completed (template) | ok |
| model 500 | 1.1 s | 0.17 s 409 | 1.1 s completed | ok |
| search refuse | 1.1 s | 0.6 s talk | 2.2 s completed "No source was read..." | ok |
| search hang | 1.1 s | 0.6 s talk | **35.2 s** completed, limitation "searxng: timeout: no answer within 12.0s: the answer did not arrive within the deadline" | ok |
| search garbage | 1.1 s | 0.6 s | 2.1 s completed | ok |
| memory refuse / hang | 1.1 s | 0.6 s | 2.1 s completed (memory never consulted, see above) | ok |
| voice refuse | 1.1 s | 0.6 s | 2.1 s | ok; status "unavailable / cannot connect: [Errno 111]"; ASR 0.4 s "Speech recognition is unavailable; type instead..." |
| voice hang | 1.1 s | 0.6 s | 2.1 s | ok; ASR 20.2 s same words |
Not run at start-up: slow, cut for every service; 500/garbage for memory and voice (time).
Side effect seen: the research worker's Wikipedia provider reached the real en.wikipedia.org and got HTTP 429
(limitation "wikipedia: rate_limited: HTTP 429") — the product queries Wikipedia directly besides the configured SearXNG.

## Task B: network (UAT_NET exported before nsf start; hook keeps *.uat.test reachable unless the fixture web is faulted;
search stand-in = bin copy standin_ops.py: a query containing "neverends" returns http://site9.uat.test/never-ends) (S)
| condition | research question ends | words |
|---|---|---|
| offline, pages reachable | 2.1 s completed | answer from the fixture pages; limitation "wikipedia: connect_failed: ConnectionError" |
| offline, pages refused | 1.1 s **failed** | "Nothing could be read: every source tried failed (site1.uat.test: connect_failed, site2.uat.test: connect_failed, site3.uat.test: connect_failed)" + "wikipedia: connect_failed: ConnectionError" — never says "no network connection" |
| dnsfail | 1.1 s completed | limitation "wikipedia: circuit_open" |
| portal (every page = "Login to the network to continue") | 1.1 s completed | "No usable claims were extracted from 3 sources read. Why: searched: wikipedia 0 result(s) (circuit_open), ..." — the portal pages count as "3 sources read"; nothing says a network sign-in page answered |
| result -> /never-ends (trickles forever) | 16.6 s failed | "Nothing could be read: every source tried failed (site9.uat.test: timeout)." |
All within 30 s; nothing hung; the next question after the condition cleared worked without restart (the never-ends
"recovery" row repeats the same never-ends query, so its failure is expected). Caveat: "offline" here is the hook's
refusal of non-fixture hosts; SearXNG is loopback in the product and was not made to lose its own upstream engines.

## Console page (page.py, one headless Chromium channel=chromium; S)
- model hang: remark at 5 s "Working…"; at 15/30/45 s "Your Neuro agent: Writing a response. Model call in progress
  (conversation; 0 tokens streamed so far)." — no plain "the model is not answering" before 45 s. Question at 15-45 s:
  "Reasoning (step 4 of 4) ... The local model is writing an answer from the collected evidence." (report view click
  timed out: the objective text matched the live region first; report view checked by API only: GET task 0.05 s).
- search hang: at 15 s the answer card reads "No short answer was written: what was found is in the full report. / The
  evidence read does not answer the question. / The sources may be out of date ..." — nothing says the search engine
  did not answer. Screenshots: page_model_hang_question.png, page_search_hang_question.png.

## Task C: diagnostics under fault (diag.sh -> diag_<service>_<mode>.txt; nsf check --no-ask, doctor, services status,
llm status, web memory status, voice health). Core profile with hand-configured endpoints (the standard install would
start containers on this host: not done).
| fault | what the tools said | led to the fix? |
|---|---|---|
| model refuse | nsf check exit 3 "first answer needs attention: the model at http://127.0.0.1:27501/v1 does not answer (unavailable: cannot connect: Connection refused). Run: nsf llm status"; llm status state unavailable | partly (names the part; the command shown is another status, not the fix) |
| model hang | same, "no answer within the deadline"; nsf check 15.6 s | partly |
| model 500 | same pattern | partly |
| search refuse / hang / garbage (3) | nsf check "search left out: not part of the core install"; "NeuroSciFi is ready for its first question."; `nsf web status` searxng health null, providers "unused" | **no** (no tool names SearXNG as down) |
| memory refuse | web memory status embed/rerank "unavailable", "cannot connect: Connection refused"; nsf check silent | partly |
| memory hang | **`nsf web memory status` 90.7 s** (killed at 90 s by diag.sh, re-run uncapped: 90.7 s, exit 0, "no answer within the deadline") | partly, slow |
| voice refuse | voice health "unavailable", "cannot connect: [Errno 111] Connection refused" (1.3 s); nsf check silent | partly |
| voice hang | voice health 26.7 s "timeout", "no answer in time" | partly |
`nsf doctor --db` checks only the runtime and the file (ok in every fault: correct for its scope); `nsf services status`
says "this is a core install, without the stack services" in every fault. No tool names a fix command for an
endpoint that is down (start/restart the service) in this profile.

## Logs and private text
Files the product wrote under the scratch HOME (sizes after ~2.5 h, ~150 remarks/questions): individual.sqlite(+wal 3.9 MB),
individual.webcache.sqlite(+wal 2.6 MB), individual.inference.sqlite (ledger), individual.pocket.sqlite,
individual.sqlite.resources/internal-state.jsonl (8.5 KB; bounded: internal_state.py:40 HISTORY_KEPT=720, trimmed at
2x, :329), audio.json, *.lock, individual.console.url, .worker, .spark-key; no *.log file; nothing in the user journal.
Worker/console/pocket output goes only to nsf start's stdout (start*.log here: startup lines, ~1.3 KB; no rotation
needed at this volume, none exists). webcache is pruned by size (webcortex/cache.py:217 prune(max_bytes)).
Private words: the remark marker "quokkamarble" and question marker "vellichor" occur ONLY in individual.sqlite/-wal;
not in webcache, the inference ledger, internal-state, start logs or the journal. Pass.

## Verdict suggestion F2: FAIL (S, D). Model hang/slow: talk 45-51 s and research 46-54 s before any plain word;
search hang at start-up: 35 s; search and memory-hang diagnostics do not lead to the fix. Everything else (refuse, 500,
garbage, cut; search; voice; network) answered or said what was missing within 21 s, nothing blocked other console
requests (GET /api/inventory <= 0.1 s during a 51 s hung talk), and recovery never needed a restart (40 cells: 24 matrix, 10 start-up, 6 network).
Not tested: Pocket surface (no pairing run; budget), memory with a non-empty knowledge base (memory never consulted),
start-up slow/cut cells, model-judged plainness, a real model (L) and a real SearXNG losing its upstream engines.

## Finding drafts (details in the lane's final message)
- OPS-F1 (P1) hung/slow model: 45-51 s silence on a remark, 46-54 s on a question. turn.py:13 REPLY_SECONDS=45 after route.py:16 TIMEOUT=6; reasoning.py:3438 answer bounded only by the task budget (45 s). PROVEN (timings equal the constants).
- OPS-F2 (P2) slow model + earlier turn: a world question answered as talk, no look-up (labelled). route.py:148-150. PROVEN by m_model.jsonl slow row; refute: labelled "Conversation; nothing was looked up".
- OPS-F3 (P2) search down: words are engineer words ("searxng: timeout", "[Errno 111]") or say "the evidence read does not answer"; refuse/garbage end "completed", hang/500/cut "failed"; no fix named; start-up hang 35 s.
- OPS-F4 (P2) diagnostics: no tool detects a down SearXNG in a core install with a configured searxng_url (nsf check "left out", "ready for its first question"; nsf web status health null). check_cli.py:12 scope = install profile. HYPOTHESIS on exact line.
- OPS-F5 (P3) `nsf web memory status` takes 90.7 s with hung memory endpoints (3 rounds of embed+rerank GET /v1/models at 15 s each, stand-in log); gateway.py:526 15 s per probe; why 3 rounds HYPOTHESIS.
- OPS-F6 (P3) /api/llm/status 15 s under model hang/slow (gateway.py:526) - the console status view waits.
- OPS-F7 (P3) captive portal: portal pages count as "3 sources read", answer "No usable claims were extracted"; offline: "every source tried failed (... connect_failed)" - never "no network".
- Observation: research queries en.wikipedia.org directly (HTTP 429 seen) besides the configured SearXNG.
