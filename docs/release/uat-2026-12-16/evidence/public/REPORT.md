# Lane public: README and GitHub Pages audit (2026-12-16)

NO-MODEL lane: no model call was made. Subjects: **S-pub** = what the download installs (1.0.0, `7168f538`, stamped into
the live `install.sh` 9e2345d6…: `APP_COMMIT=7168f538…`, `RELEASE_VERSION=1.0.0`); **S-main** = `ba24db97`. The live
site (fetched 2026-12-16 ~18:10 UTC, last-modified 17:42 GMT) is byte-identical to a local build of the worktree
(`build_site.py`), apart from the download count: **the live site describes S-main, the download installs S-pub.**

Evidence kinds: D deterministic (code reading, commands, browser automation), M model-judged (the journeys). Rows called
"code detail" in `claims.tsv` point at `claims_code_detail.tsv`, a code-reading pass done for this lane by a delegated
model agent (kind D by code reading; its file:line references were spot-checked, e.g. `instance/approvals.py:72-79`).

## What was run

| Step | Command / tool | Result | Kind |
|---|---|---|---|
| Live vs local build | `curl` the live pages; `python scripts/site/build_site.py --out <scratch>`; `diff` | identical except the downloads line; `install.sh` identical (sha256 9e2345d6…) | D |
| Site tests | `capped pytest tests/test_site.py test_site_downloads.py test_site_release.py test_site_replays.py test_launch_sites.py tests/e2e/test_site_e2e.py tests/e2e/test_get_e2e.py` | 179 passed, exit 0 (`site_tests.txt`) | D |
| Relative links | `scripts/site/check_links.py` | 22 files, 0 broken | D |
| External links | 40 unique http(s) URLs in README, docs/README, CAPABILITIES, guide, site pages; `curl -L` | 40 × 200 (`external_links.txt`) | D |
| Browser audit, Chromium | `site_audit.py` (Playwright): index and get/ at 320/390/768/1280/1920 × light/dark, no JS, reduced motion, keyboard, anchors, meta, Fast-3G, iPhone, 200 % zoom | 0 axe violations in 20 runs; no horizontal overflow at any width or 200 % zoom; 0 console errors; no `{{…}}` placeholder; all anchors resolve (`audit.json`) | D |
| Focus re-check | `kb2.py` (700 ms after each Tab, smooth scroll) | every focus visible and in view except "How acting works" (index) | D |
| WebKit | official Playwright image, `xb.py` (WebKit 27.2) | layout fine at 390/1280; 4 (index) / 2 (get) console errors "Refused to apply a stylesheet … style-src" (`webkit.json`) | D |
| Firefox | Playwright Firefox installed into scratch, run in the same image | did not start (sandbox/profile errors in the container); **UNVERIFIED** | – |
| Lighthouse 12 | 3 runs each, median (`lighthouse.json`) | index mobile 100/100/100/100, LCP 1.5 s, CLS 0, 200 KiB; desktop 100s, 289 KiB; get/ mobile 99/100/100/100, LCP 1.3 s, 172 KiB | D |
| Claims | every sentence of README, site, get/ (`claims.tsv`, 57 rows; `claims_code_detail.tsv`, 45 rows) | see findings | D |
| Visuals | provenance by `git log`, `docs/assets/screenshots/README.md`, `git diff --stat 9190ae1e ba24db97 -- src` (empty); S-pub's own hero from `7168f538` (`shots/s-pub-hero-from-7168f538.webp`) | `visuals.tsv` | D |

## Results against the criteria

| Id | Verdict | Kind | Basis |
|---|---|---|---|
| **K1** | **NOT MET** (S-pub); NOT MET (S-main, smaller) | D | S-pub: the README, site and get/ promise and picture conversation, "How we talk", the bubble, the living body and the shape following talk; none is in 7168f538 (PUB-01). S-main: one false sentence (PUB-03) and overstatements (PUB-04 to PUB-08) |
| **K2** | **NOT MET** (S-pub); MET with refinements (S-main) | D | every product picture was captured at 9190ae1e (src identical to S-main); none shows what S-pub draws. README captions say "Example content/reply" for most; site says so in the footer. Hero: two of three devices carry the same state word (PUB-10) |
| **K3** | MET in Chromium and WebKit; Firefox UNVERIFIED | D | 0 broken links (40 external URLs, the relative links of 22 Markdown files, every in-page anchor); 320 px to 1920 px, 200 % zoom, keyboard, reduced motion, light and dark all usable |
| **J4 (words)** | **NOT MET** | D | "1.0.0" names both S-pub and S-main; README badge says 1.0.0 beside features 1.0.0 lacks (PUB-02) |
| **I1** (public pages) | MET for the first view | D | axe 0 serious/critical in 20 page × width × theme runs; every interactive element reachable by Tab with a visible indicator. States after interaction (tour, tabs, open folds) not axe-scanned |
| **I2** (public pages) | **NOT MET** for get/ | D | index says its figure ignores reduced motion; get/'s figure also moves under reduced motion (6 distinct frames in 10 s), has no pause, and the page does not say so (PUB-09) |
| **I3** (public pages) | UNVERIFIED | D | WebKit fine; Firefox could not be started here |

## Findings

### PUB-01 The public pages describe and picture a build the download does not install
**Severity** P0 · **Class** claim / configuration · **Subject** S-pub · **Criterion** K1, K2, J2 · **Journey** a stranger reads the README or site, clicks Get NeuroSF, installs.
**Reproduce** `curl -s https://morohn.github.io/neuroscifi/install.sh | grep -E '^(APP_COMMIT|RELEASE_VERSION)='` → 7168f538…, 1.0.0. `git ls-tree -r --name-only 7168f538 src/neuroscifi | grep -E 'dialogue/|bubble.mjs|living.mjs|form.mjs|expression.py'` → nothing. `git ls-tree … ba24db97 …` → 20+ files. README "You can just talk", "It learns how you like to be talked to", "How we talk", "takes its shape from what the two of you are talking about"; site #meet "Its shape follows what you talk about", #experience Conversation; hero, entity-alive, entity-talk, console-talk, voice, pocket-* pictures. Compare `shots/s-pub-hero-from-7168f538.webp` (doodle figures, no bubble) with `docs/assets/screenshots/hero-light.png`.
**Expected** every statement and picture true of the build a visitor gets. **Actual** the headline experience (conversation, bubble, living body, semantic form) is absent from S-pub; 79 commits separate them.
**Root cause** PROVEN. `.github/workflows/pages.yml:24` deploys on every green ci run of a push to `main` and builds from that commit (`:206`, `:240`), while `scripts/site/build_site.py:73,126` stamps `install.sh` with `release/QUALIFIED.json` (7168f538). README.md is main's file on GitHub. Nothing ties the copy or pictures to the qualified commit: the ci gate (`pages.yml` job `ci`) checks only that both commits are green.
**Fix** (most effective) release S-main (qualify it after this assessment's conditions) so that copy, pictures and download name one build; then add a gate in `pages.yml` (and a test in `tests/test_site_release.py`): refuse to deploy when `git diff --quiet "$QUALIFIED" "$SHA" -- src site README.md docs/assets/screenshots docs/guide` fails, unless the same push changes `release/QUALIFIED.json`. Development continues on a branch (or main) without moving the public site; the site moves at release. Alternative (weaker): build the site from the qualified commit's tree (`git worktree add … $QUALIFIED`) and leave the README; rejected because the README on GitHub would still run ahead.
**Done when** for the deployed commit, `git diff --quiet $(jq -r .commit release/QUALIFIED.json) HEAD -- src site README.md docs/assets/screenshots` succeeds, and a test fails a pages build that breaks it.
**Regression risk and checks** the scheduled download-count runs must still deploy (they change no input); run `tests/test_site_release.py` and a `workflow_dispatch` dry run.

### PUB-02 "1.0.0" names two builds; the README badge says 1.0.0 beside features 1.0.0 lacks
**Severity** P1 · **Class** configuration / claim · **Subject** both · **Criterion** J4 (words), J5 · **Journey** a visitor compares the README with `nsf --version`.
**Reproduce** `git show 7168f538:src/neuroscifi/__init__.py | grep __version__`; same for ba24db97 → both "1.0.0". README badge `version-1.0.0`.
**Root cause** PROVEN: `src/neuroscifi/__init__.py` was not bumped after the release; no check compares `__version__` with `QUALIFIED.json` for a commit other than the qualified one.
**Fix** bump to a development version (e.g. `1.1.0.dev0`) on the first commit after a release; the README badge reads the qualified version; a test: `__version__ != QUALIFIED.version` unless HEAD is the qualified commit. **Done when** no two commits with different trees report the same release version. **Regression** installer's `build_words`, `nsf --version` tests.

### PUB-03 "Any type of question it asks before going ahead can be skipped" is false
**Severity** P1 · **Class** claim · **Subject** both · **Criterion** K1 · **Journey** an owner relies on the README to know what will always be asked.
**Reproduce** `sed -n 72,79p src/neuroscifi/instance/approvals.py` (`action.continue`, `monitor.proposal`: `built=False`, "you always answer this one"); `docs/guide/APPROVALS.md:63,78`; README.md:127.
**Root cause** PROVEN: README wording predates the two always-asked types. **Fix** COPY.md README 5. **Done when** the README sentence names "most" and links Approvals. **Regression** none (text).

### PUB-04 Two self-descriptions the pages no longer bear out
**Severity** P2 · **Class** claim · **Subject** S-main · **Criterion** K1, E1 · **Journey** a sceptical developer reads #beyond and the social card.
**Reproduce** site/index.html:238 "Honest about itself. What is unproven is labelled unproven, here and in the product." after `e3b467d7` moved the evaluation notes off the page; site/index.html:16 `og:description` "learns only what you accept", while README says it picks up how you like to be talked to by itself.
**Root cause** PROVEN: the owner's rule (no evaluation caveats on public pages) was applied to the notes but not to the sentence promising them; the social card predates conversation learning. **Fix** COPY.md site 2 and 8. **Done when** neither sentence is on the page. **Regression** `tests/test_site.py` text assertions.

### PUB-05 The conversation the pages lead with needs the standard install, and they do not say so where they promise it
**Severity** P1 · **Class** claim · **Subject** S-main · **Criterion** K1 · **Journey** a curious person on an ordinary Linux laptop (core install) expects to "just talk".
**Reproduce** `docs/guide/CONVERSATION.md:5` "Conversation is on in the standard install, because it needs the local answer model; without one, everything works as it did before." README "You can just talk" bullet, site #meet and #experience: no condition. The standard install needs 62 GiB of memory and an NVIDIA GPU (DGX Spark).
**Root cause** PROVEN (text). The condition is in the README's table row only ("with the local answer model"). **Fix** COPY.md README 2, 12; site 5; get/ 3, 5 (decision facts, owner rule). **Done when** every place that promises conversation names the standard install or the local model. **Regression** none.

### PUB-06 "An evidence guard on every answer" / "every sentence" covers research only
**Severity** P2 · **Class** claim · **Subject** S-main · **Criterion** K1 · **Reproduce** README.md:127 "An evidence guard on every answer"; site/index.html:236; conversation replies go through `dialogue/grace.review` (`dialogue/turn.py:187-200`), which checks manner, not citations or numbers. **Root cause** PROVEN: copy written before conversation replies existed. **Fix** "every research answer" (COPY.md site 3; README row: "An evidence guard on every research answer"). **Done when** the scope is named. **Regression** none.

### PUB-07 The README's "What goes out" sentence leaves out research on its own
**Severity** P2 · **Class** claim · **Subject** both · **Criterion** K1, G3 (words) · **Reproduce** README "What goes out is privacy-screened searches, page fetches, empty push notifications, and what you allow it to do"; autonomy is on by default with 20 searches a day (`autonomy.py:63`, `setup_cli.py:1539`); the screen is pattern-based (`webcortex/safety.py:364-372`); a remote model if set up is not named (get/'s FAQ names it). **Root cause** PROVEN (text). **Fix** COPY.md README 1, site 4. **Done when** the sentence names searching on its own. **Regression** none.

### PUB-08 Numbers that read larger or cleaner than they are
**Severity** P3 · **Class** claim · **Subject** both · **Criterion** K1 · **Reproduce** "Browser tests, with an accessibility check: More than 900" (axe runs in 29 of 58 e2e files, about 41 of 573 test functions); docs/guide/TESTING.md states 20,772 / 903 while collection gives 20,800 + 961; core "about 180 MB" omits the app archive (53.6 MB gz) and uv; "brings Python itself" (`install.sh:627-633` uses a system 3.12); Mac vision "two files of 10.4 GB" (10.4 GB together); "forgetting … stays forgotten" (a quoting report keeps its text, marked). **Root cause** PROVEN (text vs code). **Fix** COPY.md README 4, 7, 9, 11; get/ 1, 2. **Done when** each number matches code or collection; a test reads TESTING.md's counts from collection. **Regression** none.

### PUB-09 get/'s figure ignores reduced motion with no pause and no word
**Severity** P2 · **Class** interface · **Subject** both · **Criterion** I2, K3 · **Reproduce** `kb2.py`: reduced motion, 6 distinct figure frames in 10 s; the only button on get/ is "Copy the install command". `site/get/get.mjs:23` "It always moves … whatever the system's reduced-motion setting says." The index says so (site/index.html:178) and has Pause; get/ does neither. **Root cause** PROVEN: owner decision 2026-12-15 applied without the disclosure and the pause control the index has. WCAG 2.2.2 (Level A) asks for a way to pause motion that lasts more than 5 s beside other content. **Fix** COPY.md get/ 6 and a Pause button as on the index. **Done when** under reduced motion get/ shows the sentence and a working Pause (browser test). **Regression** `tests/e2e/test_get_e2e.py`.

### PUB-10 The picture under the header: two of the three devices say the same state
**Severity** P2 · **Class** interface (picture) · **Subject** S-main · **Criterion** K2 · **Reproduce** `docs/assets/screenshots/hero-light.png`: console "PRESENT AND READY", tablet "READING SOURCES", phone "PRESENT AND READY"; at README width the words are about 4 px high. **Root cause** PROVEN: the console capture is taken after the reply has finished (`scripts/ui/readme_screenshots.py`, hero = `console-talk` capture), so its state is rest. **Fix** shot list B1 (console while answering). **Done when** three distinct state words and a ≤ 40-word alt text. **Regression** the script's own checks.

### PUB-11 The two entity clips weigh about 7 MB per README view
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** K3 · **Reproduce** `ls -l docs/assets/screenshots/entity-*.webp` → 3.3-3.7 MB each (one of each pair loads). **Fix** shot list B2/B3 (≤ 1 MB each). **Done when** each ≤ 1 MB.

### PUB-12 The architecture graphic predates conversation
**Severity** P3 · **Class** interface (picture) · **Subject** S-main · **Criterion** K2 · **Reproduce** `git log -1 -- docs/assets/architecture/` → 59ea8617 2026-12-11; the README paragraph under it starts with the conversation path the picture does not draw. **Fix** shot list A1, or COPY.md README 13 until then.

### PUB-13 WebKit reports CSP style refusals on both pages
**Severity** P3 · **Class** implementation · **Subject** S-main (live) · **Criterion** I3 · **Reproduce** `webkit.json`: "Refused to apply a stylesheet because its hash, its nonce, or 'unsafe-inline' does not appear in the style-src directive" ×4 (index), ×2 (get/); screenshots look right. **Root cause** HYPOTHESIS: the product modules set styles WebKit treats as inline under `style-src 'self'` (the site's own scripts create no `<style>`, grep). Proven by logging `securitypolicyviolation` events (`e.blockedURI`, `e.sourceFile`, `e.lineNumber`) in WebKit. **Fix** move that style to a file or allow it by hash. **Done when** WebKit console is clean.

## Journeys of discovery (kind M: a model reading as a stranger; not a person)

**Curious non-technical person.** 10 s: a moving brain, "One developing artificial connectome." and a subline that never says "AI": unclear what it is. 60 s: "Follow one decision" plays a recorded run whose stages a stranger cannot place, and its fold speaks of "state mapping", "aggregator" and "JSON": cold and technical; the entity section that follows is the warm part and lands. 5 min: get/ is clear (download, open, five steps), but on an ordinary laptop they get the core install, without conversation, which the page never tells them before they install (PUB-05). Words to cut for them: "connectome", "individual", "claim states", "C1", "loopback".

**Developer evaluating.** 10 s: README header and badges read well; "AGPL" and Python 3.12 visible. 60 s: the ten-dimension table is dense; rows such as Cognition mix commands, mechanisms and caveats in one cell. The Evidence table's "1,937 inputs, 0 unexplained differences" means nothing without TESTING.md. 5 min: they find CAPABILITIES and the guide: good. They would notice the version badge (1.0.0) and the commit history disagree (PUB-02), and that "every push" CI is green for main, not for what installs.

**Owner of a DGX Spark.** 10 s: "recommended on a DGX Spark" is there. 60 s: Supported environments answers the questions (94 GB, 62 GiB, Docker and the NVIDIA Container Toolkit). 5 min: get/'s Mac paragraph (330 words) is in their way if the switch shows it; the "Can my computer run NeuroSF?" answer is 180 words for a yes. What they install today is 1.0.0 without the pictured bubble (PUB-01).

Repetition: "What goes out" appears in four versions (README, site #beyond, get/ FAQ, CAPABILITIES) with different contents; the installer's steps appear in README, site #begin and get/. Keep one full version (get/) and link to it.

## The GitHub Pages build and how the site ran ahead

`pages.yml` runs after every successful ci run of a push to `main` and every 15 minutes; it builds `site/` + the product's
presence modules + `docs/assets/screenshots` from the commit ci passed, and stamps `install.sh` with `QUALIFIED.json`. Gates:
ci green for the published commit and for the qualified one; the release job (installer release made once, verified by
API); nothing else. So any green push to `main` that changes copy, pictures or product modules is published at once,
while the download stays on the qualified build. That is how the site came to show conversation, the bubble and the
living body (merged 2026-12-15/16) while the download installs 1.0.0 (2026-12-15). The local build and the 179 site tests
pass and match the live site; the tests do not compare the site with the qualified build. Best correction: PUB-01's gate
(publish only when the public inputs equal the qualified commit's, or the push re-qualifies), with a release when the
product's behaviour changes; the README follows the same rule because it is main's file.

## Not checked

- Firefox (could not be started in this environment) and real Safari/iOS devices; a real phone download.
- axe after interaction (tour, tabs, open folds, theme switch); screen readers.
- The S-main console and Pocket were not started for a side-by-side look: the pictures' provenance was established by
  code (captured at 9190ae1e; `src/` identical to ba24db97), which is stronger than an eyeball comparison; S-pub's look
  was taken from its own committed hero (5d05251c, in 7168f538).
- External facts: Brave's monthly credit; GitHub's download count semantics.
- "8 of 8", "1,937 inputs", "7 of 7": documented results, not rerun.
- docs/guide/* and docs/CAPABILITIES.md were used as references and spot-checked, not audited sentence by sentence.
