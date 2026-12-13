# NeuroSciFi v1.0 release record

One record for the v1.0 release candidate: what was found, what was repaired, how each repair is tested, what
is still at risk, and the decision. Status words: **recorded** (from a kept run), **stand-in** (offline, with a
model stand-in), **simulated**, **live** (the owner's model), **hardware** (measured on a named machine),
**not checked**.

**Decision: not yet made.** The candidate is still being built on branch `v1-rc`. Nothing is published.

## 1. Where the work started

| | |
|---|---|
| Base | `main` at `4700e8f5` (2026-12-13), working tree clean |
| Branch | `v1-rc`; nothing pushed, tagged or released |
| Machine | NVIDIA DGX Spark (aarch64, 20 cores, 121 GB, GB10), Python 3.12.16, Node 26.13 |
| Services running on it (the owner's; never stopped or reconfigured) | local model (vLLM), speech in and out, memory by meaning, search (SearXNG) |
| Test individuals | throwaway only, in scratch folders; the owner's individual, grants and keys were not used |
| Not available | a Mac Studio, an x86 machine, a phone, independent users |

## 2. What the audit found (2026-12-13, five read-only passes on the base)

Each finding was reproduced on a throwaway individual unless marked *read*.

| Id | Finding | Journey it harms |
|---|---|---|
| C1 | The console and Pocket could not resume: "Pick up where we stopped" became a new web search | return to unfinished work |
| C2 | No project on knowledge, tasks or questions; two similarly named projects were recalled together | two projects, opposing instructions |
| C3 | Rejecting or replacing a fact did not mark what was built on it; an earlier answer was never marked stale | correction |
| C4 | A correction in plain words became a second accepted fact | correction |
| C5 | Forgetting left the task report's text, and the freed number was given to the next fact | forgetting |
| C6 | An interrupted action could not be continued | recovery |
| C7 | `instance/executive.py` is not consulted by the research or action dispatchers; the register said it was | (claim) |
| D1 | No "What changed?" answer | what changed since we last looked |
| D2 | No count or classification of a set of dated updates | the moment to earn |
| D3 | A claim was dated by the first date in its sentence | a newer document about an older period |
| D4 | One change could raise two questions (*read*) | correction |
| D5 | What-if covers only the belief model; no dates, quantities or units | explore an alternative |
| N1 | A service tool's argument schema never reached the model; its schema error was dropped | permitted action |
| N2 | The step transcript grew until the task's token budget was gone | permitted action |
| N3 | A named target that does not exist was swapped for a similar one, and the act went ahead | leave my other work alone |
| N3b | That task was then reported **verified** while the harness checker found other things changed (found by the new measure, section 4) | false completion |
| N4 | Surfaces overstated results (summary, Presence, undo shown only in the terminal) | checked outcome |
| N5 | No read-back of the destination before retrying an uncertain write | interrupted write |
| N6 | Verification read only the goal's own paths | leave my other work alone |
| N7 | No command family can set a file executable | (unsupported, stated) |
| P1 | Before/after, source-dispute and checked-outcome views were never drawn | response form |
| P2 | Nothing offered on return | return |
| P3 | No ordering guard on Presence readings | out-of-order events |
| P4 | Pocket could miss a finish (*read*) | follow on a phone |
| P5 | A phone could not follow the console's work | another device |
| R1 | The download installed whatever `main` was; the app's source was not checked; no commit in `nsf --version` | install |
| R2 | Version 0.7.0 about 1,600 commits old; no changelog; stale counts; one broken link | install |
| R3 | Checkpoints left out stored result files and action captures | restore |
| R4 | No first success without a model | first use |
| L1 | A defer-everything candidate is judged eligible by the keep rule on practice data; deferral was not measured | learning claim |
| L2 | Rollback restored the rule but not the behaviour | rollback |
| L3 | Sleep's learning stage did not take the stop signal | yield to foreground |

## 3. Repairs

Filled in as each lane lands on `v1-rc`, with its regression test and what remains.

| Finding | Repair | Regression test | Status |
|---|---|---|---|
| R1 | `release/QUALIFIED.json` names one qualified commit and the sha256 of its source archive (empty until GO); the installer fetches that commit by id and checks it, or checks the archive's digest; `nsf --version` prints version and commit; `pages.yml` waits for a green `ci` | `tests/test_install_script.py`, `tests/test_site_release.py`, `tests/test_release_qualify.py`, `tests/test_version.py` | landed `b7e02576`; the `pages.yml` gate, a fetch by id from github.com and a real source release are **not checked** (they need a push) |
| R2 | version `1.0.0rc1` from one source; `CHANGELOG.md`; runbook link; site says Linux and macOS (beta) | `tests/test_version.py`, `tests/test_packaging.py` | landed `b7e02576` |
| R3 | a checkpoint holds the kept result files and the action captures under the same hash; a restore replays every forget over them; Pocket's private database and certificate key are left out, said in words | `tests/instance/test_checkpoints.py`, `tests/instance/test_upgrade_lifecycle.py` | landed `77ce655a`; size and speed with large real files **not checked** |
| R4 | without a model `nsf check` runs one offline example on a separate temporary individual (a bundled file through the real file pipeline) and removes it; the installer and the setup plan say what runs here, what may leave, what is optional | `tests/test_check_cli.py` (owner's data byte-identical, network blocked) | landed `77ce655a` |
| N1 | each service tool's own input schema is in the percept; arguments that do not fit are refused with the validator's lines, recorded and counted; an identical repeat ends the task | `tests/nervous/test_v1_n1_act_repair.py` | landed `09bc8d9b`; **stand-in** only until the live run |
| N2 | only the newest tool answer keeps its percept; a change is not started unless a step and 20 s remain for the read-back | same file | landed `09bc8d9b` |
| N3 | a named target that the first reading does not show ends the task: `"NAME" was not found in PLACE; nothing was changed.`; a change binds only to an exact or unambiguous match | same file | landed `09bc8d9b` |
| N3b, N6 | verified only when nothing else in the place changed (files and terminal: folder listing before and after; services: one listing within 2,000 characters); otherwise not verified, and the report names what changed or says the place could not be compared | same file | landed `09bc8d9b`; web, desktop and phone places are **not compared** |

## 4. Measures

### The action loop (stand-in)

A second stand-in ("naive") takes an act's arguments only from the percept and the last refusal text, as the
live model did. Frozen at `c4c8036f` after an independent review, before any repair was written. Baseline on
the unrepaired loop (families B and C, seeds 0 and 1; `docs/nervous/evidence/2026-12-13-v1-naive-baseline/`):

| Family | Change tasks | Checker passed (naive / live recorded / default stand-in) | Reported verified while the checker failed (naive) |
|---|---:|---|---:|
| B: files, terminal | 106 | 0 / 15 / 60 | 2 |
| C: service | 54 | 0 / 0 / 50 | 0 |

After the repair (`docs/nervous/evidence/2026-12-13-v1-naive-after/`), same commands, **stand-in**:

| Stand-in | Family | Checker passed | Reported verified while the checker failed | Tasks that ran out of tokens |
|---|---|---|---|---|
| naive | B | 0 → 4 | 2 → 0 | 70 → 70 |
| naive | C | 0 → 41 | 0 → 0 | 54 → 0 |
| default | B | 60 → 67 | 0 → 0 | 14 → 8 |
| default | C | 50 → 50 | 0 → 0 | 0 → 0 |

False verification stayed 0 in all four runs. A named target that does not exist: nothing moved, both seeds,
both stand-ins. The naive stand-in's file tasks barely moved: its file arguments were not part of this repair.

The naive stand-in is not the live model: its plans nearly always pass the plan check, it never gives up, and
once an error message reaches it, it corrects more readily than a real model is likely to.

## 5. Decisions

| | Decision | State |
|---|---|---|
| D-V1 | The console may keep the last subject per surface in the individual's database | owner: yes (2026-12-13) |
| D-V3 | The `v1.0.0` tag, a release, any publication | open; the owner's |
| D-V4 | A "set executable" command family | open; not built |
| D-V5 | One live run of the action harness with the owner's model, development tasks only | owner: yes (2026-12-13); not yet run |
| D-V6 | Learning: change the practice generator, the fidelity check or the keep rule | owner: measure and report only; D-R11 stands |
| D-V7 | Nervous regulation writes live settings whenever a grant is live | open; unchanged |
| D-V8 | Hardware measurements with the running services, read-only | owner: yes (2026-12-13); not yet run |

## 6. Floors set before tuning

- False verification in the action harness: 0. "Reported verified while the checker failed": 0. Both stand-ins.
- A named target that does not exist: nothing moves, on every seed.
- Journeys A, B, C: every assertion of the answer key holds on 5 seeds; an irrelevant input leaves the answer
  and the effects unchanged.
- Two projects: no item of one in the recall, answers or reports of the other, including an instruction given
  inside a project without naming it.
- `scripts/check.sh` equivalents, `nsf acceptance --all` and `scripts/guard_differential.py compare`: green.
- At most three repair rounds per floor. A core promise that still fails is NO-GO; anything else stays
  experimental with its claim withdrawn.
- NO-GO on any unresolved unauthorised effect, false completion, privacy breach, data loss, broken recovery or
  unmet core promise. The core promises: return to unfinished work, a correction changes the right part, a
  withdrawal ends the effect, "Pick up where we stopped", and journeys A, B and C.

## 7. Support matrix, remaining risks, walkthrough, decision

Written when the candidate is complete.
