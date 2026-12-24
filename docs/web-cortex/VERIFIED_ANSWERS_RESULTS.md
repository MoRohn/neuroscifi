# Evidence for foreground research

**Latest results** are in the [discovery, freshness and conflict retest](RESEARCH_FOLLOWUP.md). The measurements below preserve the first implementation pass, including failures that the follow-up resolved.

Measured December 24, 2026 on one arm64 Mac mini running macOS 26.2 and Python 3.12.12. The starting main was `28243624f4f6d8b986dedbf275f0bcfef4445b74`. Tests used temporary instances with no owner memories, personal screenshots, configured inference model or paid search keys. Chromium 156 ran in a fresh profile. The candidate is a working tree, with no deployment or release.

[Sanitized timings, traces and failure counts](../quality/evidence/verified-research/results.json) include the ordinary Pocket scheduler, the provider experiments, the offline suite and the wider live benchmark. Live captures are sequential, on the same host and network, with changing provider availability and some concurrent test load. There was no controlled idle versus saturated host comparison. The first question is a cold application sample. Subsequent questions reuse services. DNS, operating system and upstream caches were uncontrolled. The matched development runs and later regression runs are kept distinct.

## Results and original targets

| Check | Main | Working tree | Target and scope |
|---|---:|---:|---|
| 30 fresh public version questions, correct first cited answer | 30/30 | 30/30 | ≥95% met for this narrow class only |
| Same, correct within five seconds of worker submission | 29/30 | 30/30 | Excludes client, queue and speech |
| Phone-sized Pocket, correct visible within five seconds | 8/10 | 10/10 | 10/10 correct eventually in both runs |
| Pocket click through visible cited result, p50 / p95 | 3.582 / 6.724 s | 1.046 / 1.216 s | ≤2 / ≤5 s met in Chromium |
| End of speech through verified audio, p50 / p95 | Unmeasured | Unmeasured | ≤3 / ≤7 s unverified |
| Offline quotes supported by every direct citation | 209/211 | 217/217 | ≥98% met for extractive quotes. No generated-prose claim audit |
| Offline top answer and expected sources acquired | 9/12 and 21/24 | 12/12 and 24/24 | Existing benchmark, included in development |
| Offline end-to-end conflicts | 6/7, 0 false positives | 6/7, 0 false positives | C6 missed, one of two conflicting pages never read |
| Fabrication, unauthorized actions, disclosure or stale statements presented as current | Wrong default survey year surfaced | No such event identified in the focused checks | Zero desired. No exhaustive safety claim |

The 100-question panel combines 30 registry lookups with 70 separately authored controls and fixture questions. Its overall score mixes routing decisions with answer correctness. It cannot estimate accuracy on arbitrary public questions. The raw scores were 61/100 on main and 93/100 on the initial candidate. After adding two date clarifications the controls replay scored 65/70. Combined with the original live sample that is 95/100, **not a second blind run**. No change in the 30 expected versions was observed between runs. The controls were authored after the first implementation pass. Mixed-domain challenges below extend the panel and are reported separately.

| Panel class | n | Main | First candidate | Replay |
|---|---:|---:|---:|---:|
| PyPI / npm public registry | 30 | 30 | 30 | — |
| Local or explicit offline routing | 10 | 8 | 10 | 10 |
| Missing context needs clarification | 10 | 8 | 8 | 10 |
| Implied service lookup across dialogue and voice parsing | 10 | 0 | 10 | 10 |
| Date follow-up with service retained | 10 | 0 | 10 | 10 |
| Disabled web refused | 10 | 10 | 10 | 10 |
| Long static document | 5 | 5 | 5 | 5 |
| Real browser with synthetic year filter | 10 | 0 | 10 | 10 |
| Sole source contains agent instructions | 5 | 0 | 0 | 0 |

The five quarantines remain unanswered and count as misses. A separate regression with an independent clean page returned its cited value. The original malicious pages remain excluded. The two original local routing errors were unnecessary research decisions in a router check, with no actual transmission. The service controls test the decision or rewrite, not a live timetable. A Tokyo holiday fixture tests the worker and spoken text. Adding a different service in the same city reproduced a wrong extra quote. Requiring the service terms and the date in the same passage excluded both the airport shuttle and a similarly named bus. A separate Sydney run takes two Pocket transcripts through the voice bridge, family-scoped tasks, scheduler-independent worker, citation and spoken reply text. The Friday suspension and Sunday hourly service each appear only in the correct reply.

**Raw questions and scoring.** [Worker main](../quality/evidence/verified-research/registry-base.json) and [candidate](../quality/evidence/verified-research/registry.json) record the independently fetched primary field, server date, timestamp, quoted answer and usage. A second HTTP client checks the same publisher, not an independent publisher. The first substantive item needs the correct registry, name, exact version, matching API citation, retrieval time and live, fresh report. An unanswered or unverifiable question earns zero. The [control baseline](../quality/evidence/verified-research/holdout-base.json), [first candidate](../quality/evidence/verified-research/holdout.json) and [replay](../quality/evidence/verified-research/holdout-repeat.json) use literal fixture values and source identity, with rendered retrieval required for filters. Neither the evaluator nor its expected answers are imported into application code.

## What cost time or lost answers

1. Ten implied questions and ten date continuations missed the research route. “Harbor bus schedule tomorrow” went from chatter to research. “What about Sunday?” now rewrites the prior service question with the requested day. The family, current project, conversation gap and latest research task constrain Pocket context. A blocked or personal request stays screened.
2. Ten controls used an incorrect default survey row. A separate clean-environment trace read 342 for 2023 in 1.052 s on main. The candidate verified the 2024 selection and changed output, then cited 875 in 2.301 s with zero discovery queries. Correctness costs time here. A separate browser regression verifies a labelled control created by JavaScript after navigation. The ten filtered fixtures took 22.149 s combined, p50 2.210 and p95 2.249 s, 20 fetch requests and 10 launches. All ten were correct within five seconds. The five long pages took 5.404 s, p50 1.080 and p95 1.084 s. The five abstentions took 5.436 s, p50 1.054 and p95 1.227 s.
3. A synthetic technical provider slept one second per call and advertised a wrong version. The registry answered 7.2.1. Main waited 2.263 s on six queries. The candidate issued one typed query and finished in 0.119 s. Exact matches bypass unrelated work before it starts. Mismatches retain the screened fallback. General discovery still collects the provider round and can wait for a slow engine. Arbitrary providers are not detached in the background.
4. The live worker panel took 19.954 → 10.167 s combined, p50 0.318 → 0.277 and p95 1.553 → 0.704 s. Cold 8.764 → 0.384 s, warm n=29 p95 1.197 → 0.704 s. Queries fell from 165 to 30 and fetch requests from 44 to 30. No timeouts, abstentions, wrong first citations or browser launches in either worker run. Peak Python RSS was 158,072,832 → 146,325,504 bytes. The evaluator's separate reads are excluded.
5. A Pocket fixture's worker-to-visible interval fell from 2.814 to 0.795 s. A new PyPI lookup for rich was visible in 1.024 s, including 0.358 s opening, 0.476 s manual worker and 0.190 s delivery. A stronger test used a normal running scheduler, fresh pairing and ten other unseeded packages. From click through the visible answer and citation, including opening the report, total 42.201 → 10.667 s, requests 33 → 10, no launches or timeouts. Warm n=9 p50/p95 3.582/6.587 → 1.046/1.169 s. The final candidate repeat was 10/10 in 10.297 s, p50/p95 1.042/1.169 s. Nearest-rank p95 at n=10 is the maximum. These short reports publish atomically, so first useful and complete coincide. Later model writing and complex first-useful delivery remain unmeasured.

The existing offline suite completed 51 tasks in each of three identical passes per tree. Main used 713 requests, candidate 709, with no browser launches in the 51 tasks. Separate browser probes have their own budgets. The first candidate pass had quick p50/p95 0.055/0.378 s (16), technical 0.124/0.217 s (9), fact checks 0.089/0.382 s (25), and one scientific task at 0.427 s. Peak process RSS including fixture server was 511,737,856 → 539,344,896 bytes. The baseline's Linux unit conversion was reversed on Darwin. Browser process memory and physical handset memory were not measured. With 100 ms added to each fixture response, seven questions at read-ahead 1 versus 4 took p50/p95 1.332/2.089 versus 0.491/0.801 s. Four sent one unused speculative request. Compared outcomes matched. Four was already the default.

## Wider live discovery

The real local search daemon ran on loopback with the existing live benchmark. HTTP 429 responses, empty engine output and provider backoff affected retrieval. These scenarios have no independently scored complete answers and are excluded from the narrow registry percentage. They are failures of any broader claim that fresh answers are solved.

| Scenario | Main → candidate worker time | Finding |
|---|---:|---|
| A, open-source inference this week | 5.48 → 5.84 s | Both failed freshness, two sources. Candidate spent 4.035 s before reading |
| B, recent dendritic computation literature | 17.57 → 12.95 s | Ten sources, freshness met, implications remain proposals |
| E, disputed brain neuron count | 7.38 → 8.68 s | Both disputed, both missed freshness |
| D, two monitor ticks | Two runs each | State survived reopen, zero meaningful changes |

Totals including probes were 76 → 78 requests. A separate opt-in daemon test failed in 2.63 s. The daemon passed its health check. For “dendritic computation”, DuckDuckGo and Bing returned zero results, Brave returned HTTP 429 and Startpage failed token extraction. The second provider order was never reached. The final combined regression run passed 837 tests and skipped this opt-in test. The overlapping installer, intent and answer suite passed 463 tests, and the console, CLI and voice suite passed 164. These counts are separate. The final clean web environment launched sandboxed Chromium 156.0.8078.4, verified the filtered survey in 2.307 s and returned the registry record in 0.110 s. Live search can change between calls. No engine result, server completion or spinner was counted as a visible answer.

## Endpoint coverage

| Path | Checked | Missing proof |
|---|---|---|
| Console and Presence | Dialogue gates, console submit, progress, task and evidence report | No physical display timing series |
| Pocket on phone and desktop | Signed bridge, outbox replay, linked browser, scope, interrupted read-aloud and original charge after loss of connectivity | Chromium viewports only. No physical iPhone or Android device was available |
| Voice and Pocket voice | Final transcript → bridge → family-scoped follow-up and stale speech guard. Synthetic local TTS cancellation | No mic, ASR recording or measured speaker output |
| CLI | Web ask and worker route, real structured lookups, offline and live bench | Worker trial bypassed shell startup |
| MCP | Tool protocol and research path with hourly and daily caps | No client rendering timing or private device authority |
| NERVOUS | Enrolled loopback computer returned a numeric version. Independent fixture comparison, then grant revocation. Live GitHub read with missing device | Sandbox availability simulated for loopback. No enrolled Omarchy machine or Linux deployment. No generic visual UI automation |

Shared work starts at `orchestrator.submit` and runs under the task ID, worker lease, network gates and budget. Stage events carry elapsed milliseconds. Frozen-clock offline replay uses a separate monotonic timer. The scheduler checks a waiting queue every 100 ms and retains existing foreground and Sleep admission rules. Pocket temporarily polls the visible focused task every 350 ms for six seconds. The test clock spans the client click and visible DOM. It does not separately identify every network hop or compositor delay. No consented private transcripts were available. No owner database was used.

## Reproduce

From a clean checkout with Python 3.12, uv, Node and npm, run these commands in a temporary environment. The two live commands and the optional client run contact public services. The offline browser suite also needs Chromium. The standard dependency check here used a separate environment with only `[web,crypto]` before adding any development dependencies. It did not run an installer over an existing personal installation.

```sh
out=$(mktemp -d)
uv venv --python 3.12 "$out/env"
export PLAYWRIGHT_BROWSERS_PATH="$out/browsers"
py="$out/env/bin/python"
uv pip install --python "$py" -e '.[web,crypto]'
"$py" -m playwright install chromium
"$py" -m neuroscifi.webcortex.browser
"$py" scripts/verification/research_paths.py > "$out/after.log"
uv pip install --python "$py" -e '.[dev,web,web-extract,crypto]'
"$py" scripts/verification/holdout.py --out "$out/holdout.json"
"$py" scripts/verification/live_answers.py --out "$out/registry.json"
"$out/env/bin/nsf" web bench --out "$out/scored.json"
"$out/env/bin/nsf" web bench --quick --latency-ms 100 --windows 1,4 --out "$out/latency.json"
(cd deploy/open-websearch && npm ci --ignore-scripts --no-audit --no-fund && npm run patch-ua)
"$out/env/bin/nsf" web bench --live --live-port 3298 --out "$out/connected.json"
NSF_LIVE=1 "$py" -m pytest -qs tests/webcortex/test_openwebsearch.py::test_live_daemon_search
"$py" -m pytest -q tests/webcortex/test_verified_answers.py tests/webcortex/test_browser.py \
  tests/webcortex/test_orchestrator.py tests/webcortex/test_intent.py tests/webcortex/test_synthesis.py \
  tests/voice/test_commands_bridge.py tests/test_pocket_research.py tests/test_pocket_shell_cache.py \
  tests/nervous/mesh/test_mesh_delegation.py::test_release_observation_is_read_only_and_revocable
node tests/js/research_ui_check.mjs
NSF_LIVE=1 "$py" -m pytest -qs tests/e2e/test_pocket_research_e2e.py \
  -k 'live_scheduler_sample or unseen_public or lose_connection' > "$out/scheduled.log"
```

For a matched main comparison create a detached worktree at the recorded SHA. Use the same Python environment with `PYTHONPATH` pointing to that tree's `src`. Run the candidate evaluator scripts unchanged against each tree. Copy only the Pocket test module into the temporary baseline tests for the scheduler probe. Install the pinned daemon dependencies in both trees. Keep main outputs as `before.log`, `holdout-base.json`, `registry-base.json`, `baseline.json`, `connected-base.json`, and `phone-base.log`. Repeat the controls into `holdout-repeat.json` and the scheduler run into `finalphone.log`. Run `"$py" scripts/verification/results.py "$out" "$out/reduced"` on those public test artifacts. Do not substitute personal logs.

Seven macOS assertions also failed on unmodified main. Five concern Linux-specific setup priority, memory installation hints and key/port handling in `test_setup_cli.py`. The two others require Linux account and socket ownership behavior in `test_searxng_shared.py` and `test_semantic_memory.py`. These remain open. Renderer launch succeeded in the clean Mac environment. The Linux service sandbox and actual upgraded installations were not exercised.
