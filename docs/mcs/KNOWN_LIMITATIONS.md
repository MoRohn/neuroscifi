# Known limitations (deliverable O, started)

Status: 2026-11-30, Wave 0. This is the start of deliverable O of the directive's section 24: what the programme
already knows will not be delivered, or cannot be measured honestly, before anything is built. Later waves add to it
from what they measure; nothing here is removed except by a measurement that says so. Sources: the Wave 0 audits
([COGNITIVE_ARCHITECTURE_AUDIT.md](COGNITIVE_ARCHITECTURE_AUDIT.md), cited A §n), the scientific assessment
([RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md), B §n), the capability matrix
([CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md)), the Wave 0 evaluation design, the adversarial review of the design and
the evaluation design, and the programme's rulings (version 3) with the owner's answers of 2026-11-30.

## 1. What cannot be measured honestly here, and what is claimed instead

| Directive item | Why it cannot be measured here | What is claimed instead |
|---|---|---|
| Improvement on real experience | no settled real outcomes exist; the owner has said there is **no live individual with readings yet**; the owner's files are out of bounds for every lane | "in synthetic worlds driven through the real modules", on every figure. Nothing is measured on real use |
| Human-authored test examples (section 11) | the owner is the only available human author and answered **"not now"** | **unmet**. Text written by a model lane is labelled "independently authored (model)", never human-authored. (Had the owner written the proposed tier, about 24 looks, a rate would carry a standard error near 0.07-0.09: enough to show a gross failure and nothing finer) |
| Real resource pressure | the host is shared; other tenants and the running `neuroscifi-*` containers must not be touched | a **simulated** gate schedule at the `background_gate` seam, and rlimits on the benchmark's own child process. Never real host pressure |
| Model weight adaptation | prohibited: `evolution.model_adaptation_guard` refuses autonomous origins; ledger levels 4-5 are refused; ruling R10 | not built, not measured |
| Reasoning accuracy; deficiency attribution to reasoning | no reasoning component runs offline (no model in the benchmark) | not measured; stated as not measured |
| GPU time, energy | the planned mechanisms use no GPU; energy is not directly measurable here | GPU: "not used", guarded by an import check; energy: "not measured" |
| Latency of a full interactive answer | the model's generation time needs the model service | observe-to-decide (`nsf bench`) and the answer path with a stub model: "without generation time" |
| Device disconnection with real devices | no devices in the benchmark | a dropped connection at the transport seam in a test server |
| 100 cycles on the knowledge-cycle track at full size | no run beyond 16 cycles was ever recorded; a larger `--cycles` redraws the whole world | measured first by a cost pilot; if too slow, 100 cycles on a stated subset, descriptive |
| Unseen contexts in the strong sense | every world is written by this project's lanes | unseen draws and shape variants written by a separate lane: "not evidence about inputs written any other way" |
| Strategy-selection and replay effectiveness | no planned mechanism selects strategies; replay is not built (it never re-injects evidence) | "no mechanism to measure"; re-testing is measured instead |
| The live individual's readings per scope | the owner's data; no live individual with readings exists | the sparse regime is a primary regime of the synthetic benchmark; whether the first mechanism would act on real data is unknown |

## 2. What will not be delivered

The full list, with reasons, is [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) section 11. In short: model weight
adaptation; self-modifying code or any learner that can reach its evaluator, sentinel, budgets, permissions or
admission thresholds; replay of evidence into beliefs or knowledge; interleaving; deficiency counts driving plasticity
directly; learning progress as a control signal; bandit selection of strategies (not now); research prioritisation as
an MCS mechanism (not now); a reader for the procedural provider weights; settlement of graph forecasts and kept
what-if answers (no real outcome exists: breaks B3 and B4 stay open, and B5 and B6 too); action-conditioned
forecasting; predictive-coding dynamics as an architecture; further work on scenario records and automatic
supersession; new gate inputs without a measurement; a GPU path; OMNIMIND interpretations as a learning signal; a new
Presence word or MCP tool; human-authored test material (owner: not now).

Two directive items were found missing from the Wave 0 design by the adversarial review and are **open**: the ten
plasticity-profile dimensions of section 7 and its seven knowledge categories are not mapped one by one; only the
reading error is a profile dimension in the plan.

## 3. Techniques rejected for this system

As graded in [RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md) section 9.1, kept rejected by the rulings:

| Rejected | Reason |
|---|---|
| Elastic Weight Consolidation, Synaptic Intelligence, Memory Aware Synapses | approximate what the core already computes exactly; they need weights and loss trajectories |
| Experience replay into beliefs; interleaving | double counting (the copy defect by another route); conjugate updates are order-invariant |
| MAML, learned optimisers, IDBD-style meta-gradients (unless the graph learner is online-gradient) | no differentiable inner learner, too few tasks, compute; VeLO's generality contested |
| Population-based training (live), Hyperband | selection on noisy evaluations; no parallel population; grid or random search suffices offline |
| Contextual bandits (now) | data volume; the earlier contextual examination was void |
| The free-energy principle or active inference as the architecture; predictive-coding message passing | not falsifiable as used; adds no computable function beyond the Bayes already present |
| The hierarchical Gaussian filter | a discrete grid does the job with fewer assumptions |
| BCM thresholds, synaptic tagging, synaptic scaling, complementary learning systems as new subsystems | their functions already exist or have no counterpart; analogies only |
| Learning progress or deficiency counts as direct plasticity controls | noisy at small n; integral windup and positive feedback |
| Schema consistency as acceptance evidence | self-referential corroboration |
| Model self-assessment as any gate or reward | replicated negative evidence; objective hacking |
| Fused multi-metric scores | they hide critical regressions |

## 4. Limits of the first mechanism, known before it is built

The first adaptive mechanism is per-scope selection of the reading error by predictive score, with a sparse route
(Rulings v3). What is already known about it, from arithmetic on the code and the design (not from a measurement):

- **A gain would be a gain in predicting readings, nothing wider.** The mechanism is selected by predictive score and
  judged by predictive score on later readings; that is not circular (the judged readings are future ones and the
  truth is the generator's), but whether better predictions improve any decision the owner sees is not shown by it.
- **It barely moves decisions.** A factor is identifiable at |p − 0.5| ≥ 0.37 (`instance/beliefs.py:60`); across the
  whole grid that is reached after a net 1-3 agreeing readings (e = 0.05 and 0.10: 1; 0.15 and 0.20: 2; 0.30: 3). Its
  product effect would fall on change alarms and owner questions, which is why false alarms, detection delay,
  recovery, owner questions and confidently wrong beliefs gate its verdict.
- **As first designed, it would rarely have acted.** With a 64-reading minimum, a 3.0-nat margin, a 64-reading dwell
  and at most 2 revisions per scope per 30 days, the share of readings that arrive after a stream's 64th reading was
  at most 0.11 at 14 cycles, 0.39 at 30 and 0.74 at 100 (upper bounds), and about 180 readings were needed to move a
  truly cleaner scope (true e = 0.05) away from 0.10. This is why the rulings added the sparse route and choose the
  primary horizon from exposure arithmetic; whether the amended mechanism acts often enough is itself a result to be
  measured.
- **It may never act on a real individual.** Readings are bits the owner declares by hand; no document estimates
  readings per scope on real use, and no live individual with readings exists yet.
- **It cannot by itself move "learning-efficiency growth"**, the directive's "better at learning over time": one
  scope's noise level learns nothing for another. The sparse route's pooling is the one part that carries information
  across scopes. Reported, not assumed.
- **"Supported" is not expected to be common.** The acceptance rule is a conjunction of about fifteen conditions; a
  truly good mechanism can fail one by chance, so "inconclusive" is expected to be common. That is the conservative
  direction, and a real cost.

## 5. Limits of the evaluation itself

- **Everything is synthetic, written by this project's lanes.** The strongest result the design can produce is
  "supported in synthetic worlds whose families and conventions are listed". Separate lanes reduce, and do not
  remove, the common-author problem.
- **The mixture decides the size of every effect.** How often scopes are volatile, noisy or sparse is drawn from
  ranges a lane chose; a mechanism can be "supported" under these ranges and useless under the owner's real ones,
  which are unmeasured. Per-family figures are published so a reader can reweight.
- **Spreads are guesses until the pilot.** Every recorded spread rests on 3-4 seeds and one metric; the belief-stream
  track has none. The plan fixes the number of world instances only after a 20-instance pilot.
- **The simulated owner** removes real interaction: the core relearns only on the owner's confirmation and asks at
  most three questions per epoch per week, so the unchanged system's recovery is partly the owner model's doing.
- **The leak audit checks only features someone thought of.** A convention nobody listed can still exist.
- **Sealed sets depend on a public randomness beacon** (drand, reachable from this host): the set is drawn at look
  time from the freeze commit and a beacon round named before it is published. Before that method, every sealed set
  was a plaintext file guarded by procedure only, and two of the three Genesis withheld sets were partly spent through
  lanes that saw their failure categories.
- **Compute is a guess**: about 30-50 CPU-hours for the whole plan (6-10 hours of wall time at 6 workers), not
  measured; a cost pilot comes first.
- **No experiment has been run in Wave 0.** The discovery and design lanes read the code (and made two scratch
  checks); the baseline lane runs the existing regression suites only. Runtime figures beyond the recorded ones are
  guesses.

## 6. Open results inherited from the earlier programmes

MCS starts from these; it does not close them by being built, and none of them is reinterpreted here:

| Result | Figures | Source |
|---|---|---|
| The learning loop shows "no measured gain" and sits below a blind round-robin of the same budget | held-out 0.631 / 0.571 against 0.786 / 0.708; withheld 0.17-0.26 below; beats no loop on every seed in 1 world of 3 | A §0 item 5; A §10.1-10.2 |
| Knowledge decays over repeated cycles in every configuration | 0.875 → 0.438 and 0.854 → 0.463 over 14 cycles (partly by the worlds' design) | A §10.2 |
| Copies and the system's own outputs count as independent support at the shipped defaults | held-out 127 rows below the two-root bar (40 false), 142 of 612 true values not held; withheld 110 (26 false), 129 of 356 | A §7.2 |
| Stated confidence worse than a constant on the withheld worlds | Brier 0.250 / 0.323 / 0.282 against 0.248 / 0.218 / 0.239 | A §0 item 15 |
| The withheld sets the project owns are spent | learning-cycle worlds 3 looks, source worlds 2, counterfactual family 5 | A §10.11 |
| Predictive regulation is supported on a simulated plant only, and fails its own shadow criterion on staged data | 0.80 / 0.83 breaches avoided; 198 added false alarms against 78 added hits; no host week run | A §10.5 |
| Hostile files: not supported (OMNIMIND) | 2 of 72 answered instead of refused on the third look; not diagnosed | Appendix A of A |

## 7. What a build would carry

- **Schema changes are forward-only.** The planned MCS migrations run on open whatever the settings; an individual
  file or archive touched by an MCS build cannot be opened or restored by `e4d17af`-era software ("Instance schema N
  is newer than this software"). The rulings add a checkpoint before the first MCS migration and require the
  rollback sentence to say "the same software". That checkpoint is a short-lived safety net (the first expiry or
  forget marks it stale and the nightly rebuild deletes it; otherwise it is pruned within about a week). The
  lasting way back is the owner's own copy taken at step 1 of the upgrade procedure
  (`docs/operations/MIGRATIONS.md`, section 2), which holds whatever is forgotten later and must be deleted when
  it is no longer needed (ARCHITECTURE 14).
- **A changed noise profile changes what the owner already saw**: beliefs are computed on read, so an applied profile
  rewrites past posteriors. The rulings require a distinct resolution wording (not "resolved by evidence", which
  today's path writes, `instance/executive.py:273`) and an apply-time check that the scope has no open question
  (`executive.py:485`).
- **Surfaces stay narrow.** No instance setting is changed from the console today; Pocket has no owner scope; the MCP
  tool set is frozen at six by a test; Presence shows a running MCS job only through the existing word `analyzing`.

## 8. Limits of governed forgetting and of damaged settings, found while hardening them (2026-11-30)

What a forget does not reach is registered, one entry each, in [FORGET_RULES.md](FORGET_RULES.md) (the "gaps"
section, generated from `instance/forget_rules.py` and pinned by a test). Beside those:

- **An unreadable instance settings row stops every command.** If the individual's own settings row (`config`)
  cannot be read as JSON, every `nsf` command that opens the file exits 2 with "invalid JSON" (the sweep that
  runs before each command reads that row): `nsf config`, `nsf sweep`, `nsf forget`, `nsf web status`,
  `nsf checkpoint list` and `nsf checkpoint restore` alike. `nsf doctor` still runs, and `nsf setup` says the
  settings cannot be read, writes nothing and turns nothing on. Setup points to a checkpoint archive taken
  before the damage, but `nsf checkpoint restore` stops on the same row, so there is no route through `nsf`:
  only unpacking the archive by hand (`nsf archive unpack`, RUNBOOK section 5) or a hand edit of the row. The
  behaviour is the same at `3beb6b7`; the forgetting work did not change it. A damaged field inside a readable
  row is a different case and is handled: it reads as the cautious value, is named by the status commands, and
  each named problem has a repair command that works.
- **What a voice client already received stays on that device.** A forget removes the lines from the file, from
  every archive it rewrites and from the running hub's memory; it cannot recall what a phone or console has
  already shown or played.

## 9. Limits found when Wave 1 and the source relation were built and reviewed (2026-11-30)

- **On an individual that does not keep expired readings, two of the ledger's families stay empty.** A stored
  prediction (`change.alarm`, `epoch.match`) is deleted whenever a learning reading leaves its epoch
  (ARCHITECTURE 3.3). With consolidation off (not the default), or once `max_consolidated_rows` turns readings
  away, every reading leaves when it expires, so every stored prediction of its epoch goes with it: on 60 staged
  days with consolidation off, 11 rows were written and none was kept. Such an individual never reaches the
  floor of 20 outcomes for "noticing a change" and "recognising an earlier setup", and `nsf mcs status` says so.
  This is kept on purpose: under the owner's retention settings (consolidation off, or the cap on consolidated
  readings reached) expired readings leave nothing, and a figure computed from them would be the one derivative
  that outlives them. A narrower exact rule exists (an alarm would go only when a reading of its own 64-reading
  window leaves). Under the narrower rule an alarm would live as long as the readings of its own window, so
  such an individual would show a rolling record over its retention period; `epoch.match` would still go on any
  loss, since its posterior uses every epoch. The narrower rule is not built; the wider one is kept because it
  is simpler and errs on the side of deleting.
- **The same rule deletes more than it must where readings are kept.** Every `epoch.match` row goes when any
  epoch loses a learning reading, and alarms of linked epochs go with their neighbour's. A forget therefore
  costs the ledger more history than the forgotten readings strictly require.
- **Two strata of the ledger are not built**: by the decision in force and by "habit applies". No record holds
  the decision in force at each reading. The two breaks of the audit that these were to close stay open.
- **History of the next-reading score is not a record of what was shown.** `--as-of T` for `reading.next` gives
  the readings held now and settled by T, over each scope's current segment; readings forgotten or expired
  since are not in it.
- **The source relation never confirms independence.** Nothing in the product stores an owner's declaration of
  independent publishers, and one project's records across registries are its own publications. So the
  relation returns `dependent` or `unresolved`, the strict setting (`tri_state`, refused while not reviewed)
  would hold every admission that rests on corroboration alone, and the track is withdrawn before its
  preregistration, with no look and no verdict (PREREGISTRATION, Correction 44; ARCHITECTURE 10; ADR-088).
- **What a forget of a partner, a camera or a source still does not reach, registered as gaps in
  `instance/forget_rules.py` (and so in FORGET_RULES.md).** One gap found on the way is repaired: a forgotten
  partner's or camera's name no longer stays in a claim's stored fields (`names_in_claim_subject_flags`,
  repaired in `c90a6e2`). Still open, each owed a repair or the owner's decision:
  1. `names_without_word_boundaries`: a forgotten name where the product stored it without the word boundaries
     the scrub matches by. Three cases: a name run into a longer outlet name in an attribution line's origin
     key; a fragment of the name where a stored excerpt was cut inside it; and what an outlet key keeps of a
     name with a letter outside a-z.
  2. `forgotten_source_addresses_in_other_pages`: forgetting a source removes its own rows, not another page's
     record of it. A page whose canonical address is on the forgotten host keeps it, and claims keep its origin
     keys.
  3. `forgotten_host_named_in_statements`: a host's name written inside a statement by pages of other hosts
     survives a forget of that host's domain, in claims, in the knowledge built from them and in task reports.
  4. The wider `names_inside_urls_and_domains`: a forgotten name inside an address or a domain stays until the
     owner forgets that source too.

  One known consequence of the repair, being fixed in a follow-up: forgetting a partner whose name is a common
  word also rewrites that word inside a registry advisory's summary.
- **Voice and research answers: what the repair of `69d9932` leaves open.** That repair stops a closed voice
  hub from taking or delivering a research answer, and stops a new session from getting one twice. Still true,
  and recorded for the owner: a second research question in one session hides the first answer from voice; and
  a delivery that outlasts the close limit, or a process that dies between the claim and the transcript write,
  can leave the answer unspoken.
- **On an individual that does not keep expired readings, M1 does not run.** This is a rule since
  PREREGISTRATION, Correction 47: there M1 names no candidate and drafts no proposal, open proposals are ended,
  and `nsf mcs status` says so; profiles in force stay under the regret check. The reason follows. When a
  learning reading leaves an
  epoch, every non-terminal proposal of that epoch is ended, whatever its scope, because which of a proposal's
  readings were counted depended on the other scopes (ARCHITECTURE 3.3, ruling R2; PREREGISTRATION, Correction
  46). A candidate whose test was cut short before it was supported is then excluded for the segment. With
  consolidation off, or once the cap on consolidated readings is reached, readings leave continuously, so no
  forward test there can complete. It is the same limitation the ledger has there. And a scope's own losses
  would erase its exclusions again and again, letting a refuted candidate be tested anew.
- **A loss of a scope's own reading lets a refuted candidate be tested once more.** The owner's forget of one
  of a scope's readings, and the catch-up after older software forgot (for every scope of the epoch dated
  before the loss), delete the scope's MCS rows whole, its exclusions and the proposals its limits count among
  them. The privacy contract decides this: a row that records a test which used a forgotten reading is not
  kept. A restore from an archive taken before a proposal existed drops that proposal's row and its exclusion
  in the same way. Each fresh test must still be earned on new readings, and every move needs the owner's
  approval (PREREGISTRATION, Correction 47).
- **A proposal that was waiting for the owner can disappear.** After a forget in its epoch, or after readings
  there expired without being kept, a supported proposal is ended and tested again from new readings. The
  owner's view is to say so in plain words; the writers that show proposals are not built.

## 10. State at the merge into `main` (2026-12-02): what is not done

Branch `mcs` was merged on the owner's instruction to land what was built. This section is the honest remainder.

### 10.1 Nothing is shown to work

- **No rehearsal and no look has been run.** The look ledger (`docs/quality/evidence/mcs_final_uses.jsonl`) is
  empty. M1 holds no `retain` row anywhere, so on every individual nothing is suggested, applied or changed,
  whatever `mcs_plasticity` says. Whether M1 helps is unknown.
- **The code is ahead of the preregistration's text.** An independent critic ruled on 40 questions about the built
  rules (Q1 to Q40). Fifteen rulings replace a rule. Eight of them are built: a decided outcome is stored
  apart from the running score (Q1); no deficiency opens while a scope is held or its limits refuse, or while M1
  is not active (Q2, Q11); a `seal verify` report with an unknown commit is refused (Q8); an apply closes its
  deficiency (Q10); an applied change whose segment ends is reset and withdrawn (Q18); the pinned files are the
  run-time set plus the import closure (Q31); the isolation wrapper (Q16, not yet used by the arms). Built besides:
  no draft from a deficiency opened before a regret rollback (Q5), the stray-copy check (Q15), the compute cap as
  CPU time (Q32), the machine record (Q33, Q34). **Their registered wording (Correction 48) is not written**, and
  it must be committed before any freeze. **Seven replacing rulings are not built, and the critic's condition is
  that each is built before the code is pinned for a rehearsal:** the strict belief read (Q14: neither the
  product's `reading_probability(strict=...)` nor its use in the arms exists), the cost ceiling at the 95th
  percentile on the frozen tree (Q36), and the harness's metric rulings (Q24 to Q28). Also not built: the seams
  (Q22, Q23) and the harness's Q12, Q21 (showing on the frozen tree that a governance sweep leaves M1's table
  unchanged), Q35, Q37 and Q38. Q39 (two sparse sources showing one estimate) was traced to legitimate pooling
  and the command now says so, but the critic has not closed it. Questions Q41 to Q130 are not ruled.
- **Three points for the critic that the builds raised.** A deficiency whose candidate would be a second reversal
  no longer opens, so the sentinel's reversal hold (which only the owner clears) is now rare: less restrictive, and
  any count of such holds would under-count. The move that writes `supported` stores the running score, not the
  score at the decision, because schema 26 drops `due` and `due_f` on that move. A `supported` result can be
  written, after a wait, while the running score has since fallen: the apply's own re-check is what then refuses.
- **One decision was the coordinator's, not ruled:** a deficiency whose candidate equals the value in force is
  closed `no_longer_holds` when no live proposal rests on it.

### 10.2 Before any rehearsal or look

- **No freeze is possible today.** Eight product lines trip the pinned-files rule (an import by a name that is not
  a literal, or through a package without `__init__.py`): `archive.py:18`, `artifacts/adapters/__init__.py:57` and
  `:112-113`, `artifacts/adapters/_b1.py:16`, `_b2.py:27`, `artifacts/make/__init__.py:34`, `instance/cli.py:425`.
  Two tests in `tests/acceptance/test_mcs_final.py` pin this list (`BLOCKED_AT_HEAD`: each file and what its line
  does): a site in a new file, one more or one fewer of a kind in a file, or a changed kind fails them. Line numbers
  are not compared, so a site that only moves, one site swapped for another of the same kind in the same file, or a
  second call of the same kind on a line already pinned, does not. Update this list together with the pin.
  Three import tricks are neither refused nor disclosed, and four harmless constructs are refused.
- **The harness cannot run a rehearsal.** The M1 arm itself and the arms XG, A1, A2, W and P2 are not built, nor
  are M1's conditions read from its own records; `controls.harness()` therefore refuses, and controls V1, V2 and
  V6 are not computed. The registered CPU cap is not bound (an interim 600 seconds is used, and the registered
  rule would end some P1 runs); the reply line the parent reads and the canary scan are unbounded; routes past the
  child's guard remain (sqlite's own file opening and extensions, sibling runs' folders, reverse DNS, a signal to
  the parent); the owner's window counts a change after the scope's last reading. The arms do not start through
  the isolation wrapper, and when they do, bubblewrap's own `PWD` makes
  every arm fail its isolation report until it is removed; a signal death arrives as 128 + the signal under the
  wrapper; the CPU of a process a child forks and never waits for is not counted; there is no per-child memory or
  file-size limit; the predictive read is not verified to use the resolver; seven mutants of the harness and three
  of the look tool survive. Whether an arm must also be kept from the measurement package's other files (only the
  worlds are hidden today) is an open question for the critic.
- **The wrapper hides the repository only because this checkout lies under the home directory.** A checkout
  elsewhere would leave its `.git` readable to an arm.
- **Personal data.** Nothing the look tool and the seal write (checked on their five written files) holds a home path, the user name or the host name, with one known
  hole: a home path written directly before `.`, `_` or `-` is not replaced when the home folder's name does not
  contain the user name. The repository's public address and the operator's notes are written as given.
- **The belief hook's cost** was last measured one round before its final changes (95th-percentile ratio 1.036 for
  `compute`, 1.048 for `decide`, against a ceiling of 1.05) and must be measured again on the frozen tree.
- **The owner's open questions** (twenty, among them the branch protection that the first look's push witness
  needs) are not asked yet.

### 10.3 Before any promotion: owner-facing faults that exist only while M1 is active

None can be reached today, because nothing is promoted.

- After two applied changes on one source, `nsf mcs rollback` undoes only the later one; a second rollback says
  there is nothing to roll back while the first change stays in force, and `nsf mcs plasticity` still offers the
  command. `nsf mcs mode off` does return every source to the standard.
- On a setup the belief path cannot read (more than six confirmed mechanism changes) with a tuned setting in
  force: `approve` records an approval with a false sentence, `cancel` and `mode off` print a raw message, and
  `mode off` stops part-way (the setting is off and nothing tuned is used, but the resets are not written).
- `nsf mcs plasticity` promises a note "at the next session" for a source whose next candidate would be a second
  reversal; none comes.
- After consolidation was turned off and on again, `nsf mcs proposals` gives the wrong cause for suggestions that
  ended.
- A suggestion whose result is decided but waits under a pause is described two ways at once.
- The sentinel's reversal hold is placed again at the next session after the owner's `resume`.
- The apply-time re-check between the two bounds has no killing test.
- A damaged saved `mcs_plasticity` reads as off, and the next session then resets tuned settings.

### 10.4 Smaller, later

The commands' remaining wording list (raw setting names, "stretch", long sentences, `inspect` on a proposal,
deficiency or hold id), the commands' plants and mutants not re-run after their last round, a showing count kept
in ended proposals, the console's guard for a malformed skipped-revision note, Pocket's outbox end-to-end failure
and the intermittent tests, which wait for the owner's end-to-end pass.

## 11. Limits of the period note (LIVING S2b-1, 2026-12-08)

When a question names a period ("this month", "recent") and no sentence of the model-written answer rests on a
statement dated inside it, a rules note says so (`webcortex/reasoning.py` `window_note`, `reasoning.period`). Its
words are true about the rule below, and the rule has these limits:

- **The event date is the first date in the sentence.** A claim's date is its event date, else its publication
  date, and the event date is the first date found in the claim's sentence (`claims.py`, `events[0]`). A sentence
  that names an older date first ("Since March 2020 the team has shipped; version 5 came out on 1 December 2026")
  counts as dated in March 2020, so a correct answer about a release inside the period can get the note and the
  answer model then shows it as not answered. The failure is toward over-warning; nothing is hidden.
- **"This month" is the last 31 days, not the calendar month** (`temporal.py`'s existing rule, not changed here).
  On 8 December a claim dated 15 November counts as inside, so no note is given; the words say "the last 31 days" and
  never name a month.
- **The period ends on the report's own day.** A claim dated later (a planned release) is not inside it.
- **A search engine's date counts.** A claim with no date of its own takes the date a search engine reported for one
  of its sources; when that puts it outside, the words count it as "dated only by a search engine", not as undated.
  When that date falls inside the period, the claim counts as inside and no note is given, although a search
  engine's date is less reliable than the page's own (the miss direction).
- **Dates are compared by day**, so the period's first day is exact only to the day.
- **A long composed note is cut after whole sentences** (voice at 300 characters, Pocket at 600): the verdict note
  comes first, then the period words, then the word-sense note; what is left out is said to be left out ("More
  notes are left out."), and when not even the first sentence fits the short form is given instead ("this answer
  has notes too long to give here; they are in the full report"). Every verdict note the writer can produce (at
  most 270 characters, from its 200-character statement cap) fits on voice with that line.
