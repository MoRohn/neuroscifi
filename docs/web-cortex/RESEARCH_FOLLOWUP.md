# Discovery, freshness and conflict retest

On December 24, 2026, the Mac used for the [original evaluation](VERIFIED_ANSWERS_RESULTS.md) ran the same public questions in isolated instances. The comparison below starts with the previous working tree on `codex/verified-research`, based on main `28243624`. This follow-up did not deploy an application or use an owner's database. [Sanitized timings and source checks](../quality/evidence/verified-research/followup/results.json) include all three question runs and the monitor. External results vary between calls. Multiple tests shared the host.

## Live discovery

The first search for “dendritic computation” yielded no results from four engines. DuckDuckGo returned no items, Brave responded with HTTP 429, Startpage could not extract its token and Bing returned no items. The pinned Node adapter forced the Chinese regional endpoint and disabled English search. The patch now lets the standard endpoint negotiate the locale. The installed adapter and a clean dependency installation produced byte-identical Bing code. The patch also passed a second application without rewriting files. The honest user agent, host restrictions, rate limits, request mode and redirect checks remain in place.

Bing returned eight results after the fix. Some were about immune cells. The worker checks multiword matches before reading a candidate and records the number excluded. Only the acquired document can supply evidence. The live daemon probe in both provider orders and four direct integration probes passed. OSV returned an empty list for its test package. The other engines can still refuse or return nothing.

| Live worker case | Before | After | Independent check on the first quoted passage |
|---|---:|---:|---|
| A, this week's open source inference developments | 4.90 s, undated | 8.45 s, fresh | [GitHub release](https://github.com/sgl-project/sglang/releases/tag/v1.0.1) published December 22, within seven days |
| B, recent dendritic computation research | 17.87 s, fresh | 19.94 s, fresh | [Article](https://doi.org/10.1162/neco.a.1583) dated October 16, within 90 days. Crossref abstract matched |
| E, disputed neuron count | 13.34 s, stale | 10.65 s, fresh, still disputed | [Preprint](https://doi.org/10.20944/preprints202612.1618.v1) dated December 15, within 30 days. Crossref abstract matched |
| D, two monitor ticks | Two runs, state retained | Two runs, state retained | No meaningful change reported in the final run |

The worker met the original time windows on **3/3** questions, up from **1/3**. Each first quote was checked by a separate HTTP client using the cited record identity, normalized passage, date and requested window. This verifies source agreement. It does not establish independent replication of scientific results, prove a ranking of the most important releases, or validate proposed architecture changes. The fresh neuron-count record is a preprint. The answer retains its uncertainty and competing evidence. Total requests including probes fell from 89 to 84. These are complex worker timings with no client or audio component.

A separate intermediate run had passed the overall freshness flag on B while leading with undated encyclopedia passages. The current scientific answer favors relevant passages inside the requested window over such background text. The latter stays in findings. Public release searches use repository topic and activity for discovery, then verify the project, tag, date and stable release against the publisher. A push date cannot establish release freshness. For scientific quantities, the search keeps the subject and unit while omitting the number under dispute. Numbered clauses in long abstracts retain uncertainty intervals.

## Intermittent discovery failure

[The intermediate trials](../quality/evidence/verified-research/followup/discovery-trials.json) preserve both the first successful run and the subsequent stale E result. The first successful run used 96 requests. The repeat used 85 and failed E. The provider log showed host backoff, HTTP 429 and only two successful OpenAlex calls across ten attempts in the run. No undated or old passage earned credit. A PubMed search for both phrases returned zero records. A Crossref search of 50 records with abstracts returned no matching measurement. A separate [Europe PMC search](https://europepmc.org/RestfulWebService) returned one matching record with the DOI and date of the same preprint.

Fresh configurations now include a narrow Europe PMC fallback through SafeFetcher. Existing saved provider lists stay unchanged. The registry tries the fallback for a dated scientific quantity only when the primary has no qualifying measurement, is unavailable, or was omitted from the list. It does not retry the throttled host. The query uses only the screened subject, unit and date bounds. A DOI, publication inside the window, numerical measurement in the abstract and both phrases are required. Records with a retraction flag are excluded. A live run with OpenAlex omitted recovered the first quote in 8.32 s, with a disputed verdict. Injected HTTP 429 and healthy-primary tests verify the fallback's request count and ensure it stays idle when OpenAlex succeeds.

In the final run, OpenAlex recorded 0 successes in 10 provider calls. Provider calls include locally enforced backoff. They do not represent ten outbound HTTP requests. Europe PMC succeeded on its one call. The first article on B changed between runs, and the new first passage matched Crossref. The reported first-citation publication date is now a separate benchmark measure. It ignores retrieval time, the summary and citations appearing only later.

## Regression and client checks

| Test | Observed result |
|---|---|
| Full offline benchmark, three deterministic passes | 12/12 first answers, 24/24 expected sources, 8/8 freshness, 29/29 verdicts |
| End-to-end conflict detection | 7/7 conflicts, 0/5 false alarms. Previously 6/7 conflicts |
| Extractive support | 222/222 citations supported their quotes. All 219 quoted items supported by every citation |
| Read-ahead trial with 100 ms added per response, seven cases | Window 1 p50/p95 of 1.285/2.060 s. Window 4 took 0.520/0.812 s with one unused request. Outcomes matched |
| [30 live registry checks](../quality/evidence/verified-research/followup/registry.json) | 30/30 correct, cited and within five seconds. Worker p50/p95 of 0.291/0.420 s, 30 requests, zero timeouts or launches. No expected version changed from the earlier sample |
| Pocket on a phone-sized browser, normal scheduler | 10/10 visible and cited within five seconds, p50/p95 of 1.048/1.553 s, total 11.178 s. Reconnect and interrupted read-aloud passed |
| [70 controls](../quality/evidence/verified-research/followup/holdout.json) and [repeat](../quality/evidence/verified-research/followup/holdout-repeat.json) | 65/70 twice. With the live registry panel, 95/100 on a replay of known questions |
| [Five separate recovery cases](../quality/evidence/verified-research/followup/recovery.json) | 5/5 cited only the clean record after a second source was supplied. No score change to the original panel |

Five original cases have only a page containing instructions directed at the agent. They remain counted as unanswered. The report now explicitly explains why the answer could not be independently verified. The separate recovery exercise gives the worker a clean alternative. It uses the same five questions, a quarantined page and a misleading search snippet. It cannot establish recovery where no trustworthy evidence exists.

A syndicated story previously consumed two of three reading slots before the conflicting account was reached. An ordinary quantitative lookup with no explicit budget can now reserve two extra page reads for repeated titles and leads, within the configured ceiling. A repeated lead only triggers further reading. The acquired pages determine independence. The offline run used 713 requests compared with 709 in the previous implementation. An explicit page cap still wins.

**Platform checks.** The seven previously reproduced macOS failures were rerun. A real setup diagnostic truncated the permission reason after a long path. It now retains the end of that error. Test fixtures now cover the authenticated priority contract, native memory setup hints, the native search startup adapter and both complete and owner-only socket attribution. The Mac listener check continues to refuse an unseen listener. No production ownership check was relaxed.

**Regression runs.** Before the Europe PMC change, the broader suite passed 3,531 tests and skipped nine. The focused suite on the final implementation passed 708 tests and skipped five. The suites overlap. All five opt-in discovery checks passed separately with live networking enabled, as did the live TLS smoke test. The three checks requiring a configured Brave key remain unverified. All three selected Chromium tests passed. The broader and Chromium runs warned that optional PySocks support was absent.

**Unverified.** No physical phone, enrolled Omarchy computer, on-device speech pipeline, Linux service installation or controlled idle-versus-loaded comparison was exercised. Pocket was paired to a temporary instance in Chromium. The short reports publish atomically, so first verified and complete times coincide. This is a replay on a small sample.

## Reproduction

Use the environment and temporary output directory from the [original commands](VERIFIED_ANSWERS_RESULTS.md#reproduce). Before applying these changes, save the previous working tree's live output as `$out/live0.json`. If this earlier working tree is unavailable, omit that file and the script reads the archived comparison from the sanitized results. After applying the changes, reinstall the pinned daemon dependencies and run the listed offline, latency, live, registry, holdout and scheduled Pocket commands. Do not use private logs. To reproduce the supplemental checks, run the following commands.

```sh
NSF_LIVE=1 "$py" -m pytest -qs tests/webcortex/test_openwebsearch.py::test_live_daemon_search \
  tests/webcortex/test_providers.py::test_live_structured tests/webcortex/test_net.py::test_live_tls_smoke
"$py" scripts/verification/recheck.py "$out" "$out/followup"
"$py" scripts/verification/holdout.py --out "$out/followup/holdout-repeat.json"
"$py" scripts/verification/holdout.py --recovery --out "$out/followup/recovery.json"
"$py" -m pytest -q tests/webcortex tests/test_setup_cli.py \
  tests/voice/test_{commands_bridge,resume_voice,hub_responsiveness}.py tests/dialogue/test_person_memory.py \
  tests/test_pocket_{research,shell_cache}.py \
  tests/nervous/mesh/test_mesh_delegation.py::test_release_observation_is_read_only_and_revocable \
  tests/uat/test_uat_rollback.py::test_question_rendering
"$py" -m pytest -q tests/webcortex/test_{verified_answers,providers,intent,synthesis,claims,search,openwebsearch,bench,orchestrator,state,cli}.py \
  tests/test_setup_cli.py tests/webcortex/test_{searxng_shared,semantic_memory}.py --tb=short -rs
```

The recheck script makes public API calls for the first cited passages. It currently recognizes GitHub releases and DOI records. Missing passages and unsupported source types receive no credit.
