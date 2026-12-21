# Repair order and next development prompt

[Decision](README.md) · [Evidence](evidence.md) · [Baseline protocol](protocol.md)

The first two changes prevent a wrong route before a task or provider call exists. Give each change its own tests and commit. Hold unrelated work and the [earlier engineering backlog](../review-2c578070/plan.md) apart. None of the repairs below requires a new database or retroactive deletion.

## 1. Keep a local file instruction out of search

**Priority 0 · privacy and action correctness.** [CLI reproduction](proof/routes.json). An owner following the documented command without a grant can lose the distinction between refusing an action and doing a search. With web disabled, the advice points at the very switch that enables the wrong route.

* **Contract and smallest change.** At [CLI submission](../../../src/neuroscifi/webcortex/cli.py#L855) and [task preparation](../../../src/neuroscifi/webcortex/orchestrator.py#L574), use the existing classification and [owner guidance](../../../src/neuroscifi/dialogue/turn.py#L594). A clear action naming the owner's file should reach an eligible action or a local refusal with a next step. Check this before selecting the research fallback. Handle the absence of an eligible place, a paused or revoked place and an unrelated grant separately. Preserve validation and policy enforcement inside the action runner. Never grant permission implicitly.
* **Compatibility and operations.** Keep the console, voice and CLI distinctions, explicit research, legitimate programming questions about renames and existing risk ceilings. Respect Pocket's research-only boundary. Inspect the existing meaning of `--web` before using it as an intent signal. Do not create a new flag. Preserve the CLI's structured and exit-code contracts. No background replay, queue rewriting or schema change.
* **Acceptance.** Reproduce the pre-fix provider arguments from [route_probe.py](route_probe.py). After the fix require zero provider queries, zero research tasks and unchanged bytes for no-grant cases, web off and on, with regular and queued submission. Add revoked, halted and wrong-place controls, an ordinary explicit lookup and an unrelated question. Keep current typed action checks, rerun [rename.py](rename.py) on a working Linux sandbox, compare hashes independently and repeat [cutover.py](cutover.py).
* **Rollback and uncertainty.** Revert the routing commit if ordinary research regresses. Keep affected local requests out of `web ask` without a grant in the meantime. Already transmitted terms cannot be retracted. The fixture proves the arguments, not the retention policy of a particular provider. Ambiguous English phrasing needs held-out examples.

## 2. Route factual technical dates to evidence

**Priority 1 · answer provenance.** [Spoken question](proof/voice.json). A perfectly transcribed request for a first release date went from open voice intent to unsupported conversation. The answer badge honestly disclosed this, but the product chose the wrong task.

* **Contract and smallest change.** At [cue generation](../../../src/neuroscifi/dialogue/cues.py#L512) and [reflex routing](../../../src/neuroscifi/dialogue/route.py#L71), cover clearly factual technical release-history questions, including “first” and unversioned dates. Use the common router. Keep direct speech commands, continuity, danger handling, private memory and ordinary coding help on their existing paths. Avoid making every technical noun a search trigger.
* **Compatibility and operations.** No stored-turn reclassification, data migration or automatic resubmission. More explicitly factual questions may incur search latency. Respect disabled search, disclosure checks, settings and budgets. Verify the exact request when a provider is unavailable.
* **Acceptance.** Add the original and held-out products to paired typed and voice fixtures, plus “How do I sort a list in Python?”, code edits, preferences, a pasted example and personal dates as negative controls. Require task ID and cited evidence, or an honest unavailable result. Run the original unchanged [live speech test](../../../tests/e2e/test_voice_e2e.py#L231) on Spark, retaining the evidence-heading assertion and the mode changes. Verify actual ASR, task count, source rows, grounding caveats and timings. Repeat the attribution suite and verify both genuine corrections and unrelated learning after restarts.
* **Rollback and uncertainty.** Revert the cue change if private or procedural input begins reaching search. An explicit research request worked in the observed case. A cited result can still have weak or contradictory evidence. Recognition in ordinary rooms remains open.

## 3. Recover a deadline using its saved state

**Priority 1 · trust in durable changes.** The [lost response](screens/lost-ack.png) and [refreshed choices](screens/refresh.png) create an opportunity for a second unintended edit. [Ordinary save](screens/saved.txt) leaves a stale assistive status.

* **Contract and smallest change.** In [deadline decision rendering](../../../src/neuroscifi/console/web/ask-console.mjs#L575) retain the attempted date and the stable record context. On uncertain commit, conflict or Refresh, read current state. If the matching record already shows the requested date, report the current value without attributing the change to this tab. For a different date display that date before proposing another change. If a unique successor cannot be established ask the owner to select the record. Keep [server-side version and source checks](../../../src/neuroscifi/console/deadlines.py#L58). Avoid automatic resubmission. Use the existing preview when sufficient, with a narrow read-only field for lineage only if required.
* **Accessibility.** Coordinate [deadline view state](../../../src/neuroscifi/presence/web/ask-state.mjs#L904) and [announcements](../../../src/neuroscifi/presence/web/ask.mjs#L534). Clear stale queued speech when a decision takes over. Give one settled decision or outcome announcement and maintain heading focus. Preserve the current illustration, motion settings and ordinary chat throttle.
* **Compatibility and operations.** Preserve optimistic concurrency, signed-in ownership, existing controls and version history. No blind idempotency by calendar date across projects. No data rewrite.
* **Acceptance.** [Browser harness](browser.py) plus tests for response loss before and after commit, repeated save, Keep, two tabs with different proposals, two same-named projects, missing or superseded records and real reload. Assert exactly one accepted successor after response loss, accurate old/current dates, no unintended field shift and no residual Working status after the throttle window. Check focus, browser tree and one assistive technology walkthrough if available.
* **Rollback and uncertainty.** Revert UI changes without undoing valid edits. Recover by inspecting the current project record before further edits. HTTP 503 after commitment was simulated. Frequency and user error rate are unknown.

## 4. Give Mac core an accurate readiness check

**Priority 1 · first use.** [Clean setup and repeated check](proof/mac-check.json) isolate a permanent platform restriction behind an ineffective package-repair instruction.

* **Contract and smallest change.** Branch on the specific `guard_unavailable` reason in [the example](../../../src/neuroscifi/check_cli.py#L337). Provide an accurately described supported offline example on that platform, or report that example as unavailable with useful guidance and no false broken-package diagnosis. If choosing the latter, revise the universal promise in the [installer](../../../scripts/install/install.sh#L978), download page and [guide](../../guide/INSTALL.md#L46). Never bypass [guarded decoding](../../../src/neuroscifi/artifacts/guarded.py#L36), even for a tempting shortcut.
* **Compatibility and operations.** Preserve Linux's measured CSV evidence, genuine failures and check JSON. Explicitly test the installer mapping for exit 3 before changing readiness. No installation migration.
* **Acceptance.** A clean Apple-silicon home without a model gets a truthful readiness message and a usable first step. No package reinstall loop. Recheck on Linux with and without a model, missing packages, malformed bundled data and real memory-limit failure. Uploaded files on unsupported kernels remain unread.
* **Rollback and uncertainty.** Revert example handling independently of the guard. Retain a documentation warning until retested. One Apple machine and a CLI setup were exercised. Distribution and desktop launch still need separate testing.

## 5. Distinguish an expired provider credential from a temporary outage

**Priority 2 · service recovery.** The [401 receipt](proof/credentials.json) is precise at the gateway and vague in conversation.

* **Contract and smallest change.** Preserve the safe category from [inference](../../../src/neuroscifi/inference/gateway.py#L499) through [turn failure](../../../src/neuroscifi/dialogue/turn.py#L443) and [trouble wording](../../../src/neuroscifi/trouble.py#L17). In owner views say the configured service refused access and where to check its configuration. Avoid unqualified delivery claims. Keep private configuration details out of shared views and never echo a key, URL or provider response body. Preserve safety advice where required.
* **Compatibility and operations.** No credential storage, caching, fallback provider, retry policy or ledger format change. Retain the current answer when eligible local evidence suffices.
* **Acceptance.** Repeat [credentials.py](credentials.py) for 401, 403, lost connection, 429 and restoration. Compare safe error text, role-specific disclosure, ledger outcomes, tasks and turn counts. A repeat without correcting credentials must never create a different task. The first corrected retry should yield a single answer.
* **Rollback and uncertainty.** Revert wording and error mapping while retaining the service diagnostics. This was a synthetic key rotation on loopback. Provider-specific expiry payloads were not tested.

## 6. Point a broken console at the recovery that works

**Priority 2 · usability friction.** [Failed page](screens/missing-renderer.png) → [reload](screens/reload.txt) → [launch link](screens/reopen.png).

* **Contract and smallest change.** Make the [boot fallback](../../../src/neuroscifi/console/web/console.js#L3787) direct owners to the active launch link. Align the text with [the lock screen](../../../src/neuroscifi/console/web/index.html#L18) and the actual file named by `nsf start`. Preserve in-memory authentication and existing rendering.
* **Compatibility and operations.** Text-only change, no token persistence or scope extension. No migration. Verify with one failed import, transient offline startup, successful reentry and expired link. Require working keyboard recovery and no credential in the error message.
* **Rollback and uncertainty.** Revert copy if it confuses other launch modes. A permanent packaging failure would still require repairing assets. Its incidence is unknown.

## Test reliability

Keep product findings separate from test repairs. The fix for the [CI collision](https://github.com/MoRohn/neuroscifi/actions/runs/50846557651/job/156932439909) changed [the assertion](../../../tests/nervous/test_typed_loop.py#L297) to use 9999.75 so the checked value cannot appear inside a hexadecimal ID. The check for the real 1200 read and unchanged file remains. For Pocket, make non-live fixtures supply a missing speech key or their own server **before** constructing the hub. Keep the [real-port guard](../../../tests/conftest.py#L195). Repeat with default speech credentials present and absent, no unexpected host contact. Keep the home-isolation workspace outside HOME. These are test-only changes, independently reversible, with no schema or runtime impact. Re-run real live-service checks separately. CI on a secret-free runner alone cannot validate a configured workstation.

## Ready-to-run next pass

```text
Work in MoRohn/neuroscifi. Read repository instructions, git status, the current branch and revision. Preserve user changes. Compare the checkout to 6023664e. Read docs/quality/journeys-6023664e/README.md, evidence.md and plan.md. Use a new codex/ branch. Implement item 1 first, then item 2 as a separate commit. Keep subsequent items separate for review. Do not change the release pin, deploy, send external messages, enable web search for a real person or alter existing grants.

Before changing code, reproduce the ungranted rename against the offline fixture provider and the original Python release question against the common router. Turn both into failing repository tests. Hold out other file names and other technologies. For item 1 use existing intent and grant decisions to provide a local refusal or guidance before research can be queued. Do not auto-grant or widen permissions. Include web on/off, CLI queued and immediate, console and voice, a paused/revoked or unrelated grant, permitted typed moves, recovery and explicit ordinary research. Record provider arguments, SQL tasks, action steps and independent filesystem hashes. Verify zero search calls for ungranted local actions.

For item 2 make a narrow shared classification fix for factual technical release dates. Preserve private statements, versioned questions, programming help, danger handling, disclosure controls and learning boundaries. Verify the ordinary original question produces exactly one sourced task where available, with a truthful limitation otherwise. Keep the live test unchanged. Check the actual transcript, referenced task, evidence heading and sources after mode switches. Do not grade a model-written answer solely by the presence of a citation.

Run focused regressions, full affected suites, lint and the repository quality gate. On the designated local Spark use a disposable checkout of the candidate, isolated databases and scratch folders, with local model services only and fixture search for file cases. For the approved public Python question use the existing live voice test. Never stop shared services. Run the live personal-memory verification, cutover and rename controls. Compare before and after from independent reads. Report tested revisions, evidence links, failed and blocked checks, compatible behavior and rollback per commit. Do not mark publication or CI verified without remote evidence.
```
