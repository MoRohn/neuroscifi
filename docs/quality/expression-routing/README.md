# One conversation across text, speech and movement

Measured on Omarchy with disposable individuals, Qwen3 30B A3B, Kokoro and Chromium on Linux ARM64. Compare `f4cf079e` with the application at `3a4844e9`. The later integration assertion at `7b991272` changes only tests. `bd872951` names the read-only eligibility argument `surface` so the task-origin audit distinguishes it from a task launch. No owner grant, voice setting, history, release pin or database schema changed.

## Delivery v1

[The planner](../../../src/neuroscifi/dialogue/delivery.py) consumes the same move, active style levels, explicit choices and final checked wording as [the conversation](../../../src/neuroscifi/dialogue/turn.py). The established character prompt supplies warmth, curiosity, candor and restraint. No second relationship model. A conversational reply can carry this optional object.

```json
{"delivery":{"v":1,"turn":"dt_example","intent":"clarify","tone":"curious","pace":0.97,"motion":0.58,"energy":0.58}}
```

The ID identifies the exchange. The bubble checks the typed reply ID. The hub separately identifies the playback, links it to the exchange, and supplies the plan only with that reply. Motion and energy are bounded fractions. Pace multiplies the configured speed. No prompt, evidence text or private reasoning is included. Status and cancellation stay with the existing task, playback and bubble events. A gesture cannot mark an operation complete.

| Intent | Wording | Speech | Existing shape system |
|---|---|---|---|
| Answer or acknowledgment | Respect vocabulary, length and formatting. Notice the detail. | Near base rate | Focus or receptive posture |
| Clarification or exploration | Ask for the missing piece | Slightly slower, natural question punctuation | Focus and receptivity |
| Suggestion | Offer a useful next step when welcome | Steady | Broader stance |
| Self-reported milestone | Recognize a specific achievement | Slight lift | Brief expansion and flexibility |
| Repair | Acknowledge the change | Composed | Small reset and focus |
| Uncertainty | Keep qualifications audible | Measured | Inward, contemplative |
| Disagreement | Hold the substantive position | Steady | Restrained focus |
| Heavy or urgent exchange | Preserve existing safety path | No playful treatment | Quiet, no celebratory cue |

The milestone recognizer accepts a small set of first-person completed actions and nouns. It combines only the reported object, verb and welcome style, avoiding inventions from nearby memories. It does not infer the person's feelings. Deterministic acknowledgments and safe fallbacks can skip generation. Danger handling takes priority. For ambiguous reaction feedback immediately after a celebration the safety reader gets that context and the original words.

[The deployed speech server](../../../deploy/voice/tts_server.py) accepts voice and speed (0.5–2). Rate combines pace and a small energy adjustment. Existing sentence boundaries, punctuation, pronunciation lexicon and phoneme handling remain. No independent pitch, emphasis, emotion or SSML controls. Qualifying language triggers full speech for recognized caveats in longer replies. Other long answers can still use the existing spoken summary and screen handoff. This heuristic cannot detect every qualification.

[The client](../../../src/neuroscifi/voice/web/voice-client.mjs) starts the gesture with the first scheduled WebAudio sentence. A stopped playback loses its sources and timers, including during context startup. A late research result stays readable while talk is playing. Resume retains speed without repeating the gesture. Muted or unavailable audio leaves the text visible. Typed streaming retains the existing word-by-word behavior and adds a single final cue even when all the text already arrived. [Living](../../../src/neuroscifi/presence/web/living.mjs) applies a short envelope to the existing springs. The established renderer, visual vocabulary, measured speech level, semantic props and status indicators remain in charge. Reduced motion and hidden pages suppress the additional gesture. Feedback never implies a completed tool operation.

## Control and persistence

In **How we talk**, choose speech pace, vocal energy, movement or shared expressiveness. Natural clears the chosen override. Inspect the attributed items, withdraw one, reset learning, or forget an exchange. Turning off inferred learning still respects explicit instructions. The active instruction supersedes earlier choices. Withdrawal does not revive an older instruction. Choose the prior setting to restore it.

“Speak more slowly” and “Less animation” persist separately. “Just this time” leaves no standing choice. “For now” lasts in this thread. “Keep the humor, but be more direct” updates two shared dimensions. “Be calmer when we’re working” affects technical and task discussions. “That reaction was too much” is immediate thread feedback. Repeated feedback can inform the existing evidence, trial and retirement process for shared expressiveness. Channel overrides require explicit choices. Duration, continued use and silence are never new training signals.

The existing per-person evidence log retains instruction, source, time, scope, originating turn and withdrawal state. Delivery is versioned in exchange detail. There is no new profile or migration. [Three fresh interpreters](proof/preferences.jsonl) exercised replacement, scope, independent family defaults, consolidation, unrelated learning and reset. [Personal memory](proof/personal.json) retained Hillwick after the correction and excluded quoted locations. One generated answer also speculated about the cat's location. The stored home and pet facts were separate. Retrieval correctness does not guarantee that every generated elaboration is supported.

## Recordings and measurements

[Raw measurements](proof/measure.json) include the first typed reply, playback events and sampled intents. Listen to the actual 24 kHz provider WAVs and compare silent excerpts of the browser capture. These recordings are separate so alignment is measured from events, independent of clip trimming.

| Same words, “So Stonebay is home.” | Requested slower | Requested faster |
|---|---|---|
| Before | [1.90 s](proof/before-slow.wav) · [video](proof/before0.mp4) | [1.90 s](proof/before-fast.wav) · [video](proof/before1.mp4) |
| After | [2.20 s](proof/after-slow.wav) · [video](proof/after0.mp4) | [1.75 s](proof/after-fast.wav) · [video](proof/after1.mp4) |

Loopback ASR rendered the synthetic place as “Stone Bay” on all four samples. For the same painting milestone, compare [less movement](proof/after2.mp4) and [more movement](proof/after3.mp4). The resolved movement weights were 0.264 and 1.0. The films also include ongoing semantic animation. The deterministic renderer test holds the starting body constant and checks the changed outline.

| Automated observation | Before | After |
|---|---:|---:|
| Matching delivery intent on first frame sampled after speech notification | No contract | 10/10 |
| Scheduled audio onset to matching sample | Unavailable | 3.9–24.5 ms |
| Median reply event to scheduled first audio | 100.5 ms | 76.0 ms |
| Browser frame interval, p95 | 19.4 ms | 19.5 ms |
| Smoothed body computation time, p95 | 2.9 ms | 3.9 ms |
| Sampled frames with rendered body | 6,180/6,180 | 2,401/2,401 |
| Page exceptions | 9 | 0 |
| Muted final reply with audio | 0/1 | 0/1 |

The baseline trace completed recording but failed the page-error assertion. A state flag shadowed the calm method. Baseline feedback about the reaction also produced an unrelated German safety reply. The candidate acknowledged all five requested corrections across the playback and restart scripts. [Live interruption](proof/voice_uat.json) stopped sound 245.5 ms after onset, with one interruption event. [Lifecycle regressions](../../../tests/js/delivery_check.mjs) check stale and duplicate cues, background, reduced motion, late tools, startup cancellation and failed synthesis. The figures cover scripted samples, with no physical speaker or microphone latency measurement. Different generated replies and concurrent load limit speed comparisons. No blinded human panel or longitudinal preference study was available.

## Two routing repairs

* [Before](proof/before.json) the fixture received three query strings including filenames. [After](proof/routes.json) exit 2 left zero tasks and zero searches. [Disk and task evidence](proof/rename.json) shows one refused instruction and three independently verified one-step renames, each preserving SHA-256. [Cutover](proof/cutover.json) distinguishes cancellation before the write, cancellation after the write, voice and control. No held lease remained. The owner still needs an eligible place. Quoted or unusual operands can require clarification. Explicit research modes, Pocket's research-only boundary, authorization, privacy checks and action ceilings remain separate.
* The unchanged [live test](../../../tests/e2e/test_voice_e2e.py) transcribed the Python question exactly, acknowledged at 1.945 s and started answer audio at 21.367 s after voice activity ended. Six mode changes preserved the evidence reference. [Independent SQL](proof/measure.json) found one completed voice task, four source rows from one domain and 32 joined claims. The answer explicitly marked weak support. Multiple pages on that domain do not independently corroborate the date or version.

## Reproduce and roll back

Use disposable checkouts on the configured Spark. Set `PYTHONPATH=$PWD/src` in each and use the installed Python environment. Run the [original offline probe](../journeys-6023664e/route_probe.py) with an output filename, then the adjacent rename and cutover scripts. Run `python scripts/dialogue/verify_personal_memory.py --live` and `python docs/quality/expression-routing/restart.py`. Run the unchanged live research and barge-in tests with `python -m pytest -m live_services tests/e2e/test_voice_e2e.py -k 'research_question or barge_in'` using a fresh `--basetemp` directory named `voicefinal`.

Copy [probe.py](probe.py) into each disposable tree as `tests/e2e/test_expression_probe.py`. With `PROOF` pointing to sibling output folders `original` and `final`, run that test under pytest with `-m live_services`. Run [measure.py](measure.py) from their parent. The trace collects only disposable synthetic prompts, server replies, frame samples and playback bytes. No real-owner microphone or account is required.

To roll back the feature independently revert `3a4844e9` and refresh the Pocket shell. For the release-date rule revert `b1f6f80e`. For file routing revert `bd872951`, `7b991272`, `c668e91b`, `ce7375dd`, then `2e18a169`. A file rollback restores the original disclosure risk. Keep ungranted file instructions out of web ask. Reverting code cannot retract past queries. No down migration or deletion of conversations is required.
