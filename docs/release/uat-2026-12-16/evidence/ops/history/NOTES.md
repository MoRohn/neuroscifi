# ops / item 8: regression history (known flaky tests, soak heap growth)

Subject S-main ba24db97 (worktree, read only). Evidence kind D (deterministic, this host, aarch64) unless noted;
CI facts read from GitHub Actions logs (read only, `gh run view --log-failed`), raw/ci_hits.txt.
Scripts in scripts/; every run used its own HOME/TMPDIR under /tmp/claude-1000/uat/ops/hist (removed afterwards).
No product code edited; injections only in copies under scratch.

## (c) learning cycle kill test: test-harness timing, PROVEN
- Test: tests/learning/test_learning_cycle.py:417 (`..._a_sub_step_killed_mid_test_...`), helper `_killed` :390-414.
- CI: run 48985912903 (2026-12-12), `assert 0 == 1` where `0 = learning.sweep(time.time() + GRACE + 1)` (line 433 today).
- Product path: candidate.test starts the fresh process with `start_new_session=True` (src/neuroscifi/learning/candidate.py:667-668);
  it dies only by its own parent-death signal (candidate.py:578-582, `prctl(PR_SET_PDEATHSIG, SIGKILL)`), asynchronously.
  learning.sweep keeps any folder a live process has as cwd (src/neuroscifi/learning/cycle.py:944,957-958; `_in_use` :916-928).
- The test kills the sub-step's process GROUP (`os.killpg`, :412) and its docstring says "the fresh process too"; but the fresh
  process is in its own session, so killpg does not reach it. The sibling `alone` test waits up to 10 s for the folder to be
  empty of processes (:456-459); the group test does not wait, so the sweep can run while the child is still dying.
- Probe scripts/pdeath.py (the product's own `_GUARD`, same launch flags): 300 of 300 iterations the child was NOT in the parent's
  group and still had its cwd in the folder right after `wait()`; it was gone after 1.2 ms median, 3.6 ms max (idle host).
- Reproduction, unmodified test plus one logging line (instrumented copy, `alive.log`): idle 1/1 pass, 8/8 pass on 28 busy loops;
  pinned to ONE loaded CPU (`taskset -c 0` + one busy loop): 3 of 4 runs FAIL with exactly the CI message
  (`assert 0 == 1`, `where 0 = sweep(...)`), alive-after-kill = 1 in each; the 4th failed with ProcessLookupError at :412
  (the sub-step finished before the kill: a second, rarer timing flaw of the same helper on a slow runner).
- Verdict: test-harness timing (the product's sweep is right to keep a folder a process still works in; the next sweep removes it).
  Fix (test): after `_killed(..., alone=False)` wait until `_in(scratch) == []` as the alone test does; correct the docstring.

## (a) sleep demo owner_commands: HYPOTHESIS (demo-harness), not reproduced
- Test: tests/sleep/test_sleep_demo.py:81 runs scripts/sleep_demo.py --part 1 --quick; check `check_commands` scripts/sleep_demo.py:1081-1187.
- CI: 48784886964 (4da2fe20) "FAIL owner_commands: turned off; a pause that reaches the end; every command exited 0";
  48851127894 (3a677fd3) "FAIL owner_commands: a pause that reaches the end; every command exited 0". Both 2026-12-11.
  Not seen in the ~150 ci runs since (scan of every failed run's log, raw/ci_hits.txt).
- Local: 0 of 35 isolated check_commands runs (5 idle, 30 on one loaded CPU; scripts/oc_loop.py), 0 of 10 full Part 1 runs on two
  loaded CPUs (scripts/demo_loop.sh). ~1 s per check, 15 s per Part 1.
- The check never verifies that a night's tick opened a cycle: it reads `cycles(db)[-1]` (sleep_demo.py:1117,1140,1158,1176).
  Any admission refusal of that tick (sleep/admit.py:67-104: quiet, foreground signal, pressure, writes_paused, admit_error)
  leaves the previous night's cycle as "c3"; `nsf sleep pause` then exits 2 "No cycle is open." Injection (scripts/oc_inject.py,
  writes paused from night 3) reproduces CI signature 1 exactly. Signature 2 also needs `config --off` (night 2) to fail; not
  reproduced; what refused on the runner is unknown (the demo records no tick result). No product race shown.
- What would prove it: the record's facts of a failing run (the `said` lines and each tick's `action`/`reason`), or the demo
  asserting that each night's tick opened a cycle.

## (b) console "send after server stop": HYPOTHESIS, not reproduced
- Test: tests/e2e/test_console_shell_e2e.py:366. CI attempt 1 of run 49704444083 (b5e66264, 2026-12-16): the FIRST expect failed,
  `#offline` stayed hidden 10 s after the routed abort of the question's POST (raw/ci_49704444083_send_after_stop.txt);
  also failed on this host on older code (handoffs: morphogenesis directive-3, relational 2026-12-16 waiver, living L2a).
- Local: 0 of 30 (15 idle, 15 on three loaded CPUs; scripts/e2e1.sh, chromium, nospeech plugin), ~8 s each.
- Product path: console.js:259-283 `request()`: a fetch failure sets offline (:273-276); a success clears it only for a request
  made after the last failure (:280). The ask box first reads the web status (ask-console.mjs:180, console.js:3242-3245) and
  posts /api/web/tasks only if it says web access/actions/talk are on (ask-console.mjs:184-187).
- For #offline never to show, the aborted POST must not have been sent or its failure not reached request(). Candidates:
  the web-status pre-read returned "off" (no POST, `webOff()`, no banner), or the click landed before the page was ready.
  Not distinguished; what would prove it: a Playwright trace (network log) of a failing CI run.
- Side observation (code reading, not the CI symptom): a late FAILURE of a request made before a newer success sets offline
  again unconditionally (:273-276, no `mine` guard, unlike :280); the 'back' poll clears it after POLL_MS=2000 (console.js:1582,
  ask-console.mjs:65). A false "Server stopped" for up to ~2 s; benign.

## (d) Pocket page-end check: test-harness timing (the product's one-frame lag), resolved by b0e5a660
- Test: tests/e2e/test_pocket_composer_e2e.py:455; page-end part :475-487.
- CI: 49059371496, 49314925792, 49319423785 (chromium-tablet) all `828.421875 <= 581.03`; 48988867304 (chromium-phone) 999.59.
  Identical numbers in three runs: a deterministic layout state read at one instant (the end without its bottom scroll padding),
  not noise. The test comment says the padding follows `--ask-h` one frame late. The check waits up to 3 s since b0e5a660;
  no failure of this test in any ci run after it (raw/ci_hits.txt). Not run here (CI-runner fonts; the lane's budget).
- Note: 49635737966 (2026-12-15) failed a different test, tests/e2e/test_console_composer_e2e.py::
  test_nothing_focused_is_hidden_under_the_ask_box[chromium-desktop] (to_contain_text); not investigated.

## 7-day soak "heap growth": measurement artefact, PROVEN; not a leak
- Check: scripts/soak_sim.py:302-309 (Python heap = tracemalloc current, :155, :216); last day's growth > 2 x median + 1 MB fails.
- Reproduced: 7 days (243 s here, not 71 s): heap per day 199k,1118k,174k,185k,129k,148k,**2,339k** -> growth FAIL (raw/soak7.json).
- 14 days (raw/soak14.json): day 7 = 163k, days 8-13 = 122k-156k (flat), only the LAST value 3,117k. Growth does not continue.
- Root cause: soak_sim.py:211 runs gc.collect() only for a sample at midnight (`day(sample) != day(sample-1)`); START is 06:00
  (soak_sim.py:56) so the run ends at 06:00 and the last group (by_day, :299-302, `day(at-1)`) is a 6-hour partial day whose
  last sample is read WITHOUT a collection: uncollected cyclic garbage (what the comment at :212-214 warns of) is counted.
- Proof: copy with one change (also collect before the run's last sample, scripts/soak_sim_gc.diff): 7 days, last day 84k,
  all six checks ok (raw/soak7_gc.json).
- DB growth (not asked): alternates + / - by ~1-3 MB a day (WAL checkpoints), no trend over 14 days.

## Open operational items from the logs bearing on F1/F2/F4/F5 (from the documents only; not retested here)
- docs/release/V1_RELEASE_RECORD.md:237-239: not measured: service cold start, behaviour with a service unavailable, the research
  worker's memory (F2/F4/F5 rely on other ops sub-lanes' runs).
- V1_RELEASE_RECORD.md:289-290: the confirmation dialog still scrolls at 235 % text on a sideways phone and at 740x360 at 200 % (F1).
- V1_RELEASE_RECORD.md:254: Pocket page-end cause stated "unproven" there; above: a one-frame padding lag, test timing.
- .omc/handoffs/v1.md:301-303: two single CI failures with cause unknown: thread cancel line "Cancelled", and the kill test (now root-caused, above).
- docs/nervous/STATUS.md:176: restoring from the trash has a check-then-rename race (open, F4 integrity; not tested here).
