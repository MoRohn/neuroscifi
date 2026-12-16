# Lane `install`: installer lifecycle in clean containers (UAT 2026-12-16)

NO-MODEL lane: no model call was made. All containers ran on this DGX Spark's CPU (aarch64), so the evidence kind is **C**
(clean container on this hardware), never another machine. No x86_64 or emulated run was made. Raw transcripts are in
`raw/`, with home paths shortened to `~`. Scripts are in `scripts/`: `drive.py` answers prompts in a pseudo-terminal and
stamps each line with a time, `variant.sh` runs one variant, `kill9.sh`, `pins.py`, `ask.py` (Playwright),
`dbstat.py` and the Dockerfiles.

## What was run

| # | Run | Subject | Result |
|---|---|---|---|
| 1 | Ubuntu 24.04, non-root, curl only (no git, no Python): `curl … install.sh \| sh`, interactive | S-pub | From go-ahead to "running" in **22 s**: archive 4 s, uv 2 s, Python 4 s, packages 5 s. `nsf check` runs the offline rain example. `raw/u24a-install.txt` |
| 2 | Same: console in Chromium (Playwright, in the container's network namespace), two questions | S-pub | See INSTALL-05. `raw/console-spub.json`, `shots/spub-core-capital-main-view.png` |
| 3 | Same: `nsf uninstall`, choice 1 (keep memory); reinstall; Ctrl-C at setup; rerun; then `curl … \| sh -s -- --uninstall --everything`; home folder compared with the clean image | S-pub | Removes what it lists and keeps what it lists; the reinstall finds the kept individual. See INSTALL-08 for what is left over. `raw/u24a-uninstall*.txt`, `raw/u24a-reinstall2.txt` |
| 4 | Ubuntu 24.04 with git, Python 3.12, unzip: Linux zip downloaded from the button's release link, sha256 = page, opened in a terminal; folder grant ~/workspace | S-pub | Done in 35 s. `raw/u24z-zip-install.txt` |
| 5 | Zip opened with no tty and no display; then with `DISPLAY=:0` and no terminal program | S-pub | Without a display: exit 2, "no terminal to ask", no log (the SSH or script path). With a display: the log entry and the message are written. A real double-click was **not run** (the brief forbids it). |
| 6 | Content on S-pub (3 asserted facts, 1 web task, 1 grant, 1 checkpoint), then upgrade with the installer restamped to `ba24db97` (`scripts/` and the notes: only `APP_COMMIT` and `APP_ARCHIVE_SHA256` changed) | S-pub→S-main | 38→39, `integrity_check` ok, no table count lower, 4 dialogue tables added, safety copy present. `raw/u24z-upgrade.txt`, `raw/db-before/after-upgrade.json` |
| 7 | Downgrade: S-pub `nsf` opens the 39 file | S-pub | Refused clearly, file sha256 unchanged |
| 8 | The old downloaded zip opened again after the upgrade, "1) Update it" | both | **Downgrades the app** (INSTALL-01). `raw/u24z-old-zip-after-upgrade.txt` |
| 9 | kill -9 during the 38→39 upgrade of a 346 MB individual (3 kept files of 120 MB): 5 delays × 2 kills, then run to completion | S-pub file, S-main build | All 5 at 39, integrity ok, every count equal, exactly 1 safety copy (361 MB), no partial files. `scripts/kill9.sh` |
| 10 | No network: `curl \| sh` and `sh install.sh` | S-pub | curl prints only "Could not resolve host" (exit 0, which is how a pipe works). The file stops in Prepare: "cannot reach pypi.org and github.com", with the proxy hint, and changes nothing. |
| 11 | Network cut 1.5 s into the Python download; reconnected; run again | S-pub | Stops with exit 2; the rerun resumes and completes. `raw/netcut*.txt` |
| 12 | Ctrl-C during Archive, uv, Python, Packages, setup, check/start; each followed by the same command again | S-pub | Every run exits 130 and the next resumes; the last one completes. `raw/ctrlc-summary.txt` |
| 13 | Disk full: tmpfs home, filled to 40 MB free once the app was unpacked; freed; run again | S-pub | Stops in Packages; the rerun resumes and completes. `raw/diskfull*.txt` |
| 14 | Home mounted `noexec` | S-pub | "uv's installer ran, but ~/.local/bin/uv is not there" (misleading). `raw/noexec-home.txt` |
| 15 | Debian 12, curl only, `--yes` | S-pub | Ready in 22 s. `raw/d12.txt` |
| 16 | Root (HOME=/root) and root with HOME=/home/ada (what sudo without -H gives) | S-pub | Root installs for root, with a note; the other HOME is refused with "run the installer as yourself, without sudo" |
| 17 | wget only (curl removed): `wget -qO- … \| sh` | S-pub | Completes |
| 18 | GPU look-alike (`nvidia-smi` says GB10, `/etc/dgx-release`), no Docker: `--check` | S-pub | GPU found; recommends the core install "because Docker is not installed", with the Docker link and `nsf setup --full` |
| 19 | PATH: is `nsf` found in a new shell? | S-pub | A login shell finds it (Ubuntu's .profile). A non-login interactive shell does not (INSTALL-10). |
| 20 | Release assets via read-only `gh` and curl | S-pub | INSTALL-J4 evidence below |
| 21 | The installed S-main build (row 6), core, no model: "hi" and "What is the capital of Australia?" in the console | S-main | Bubble present. Both questions go to web research. `raw/console-smain-core.json`, `shots/smain-core-*.png` |
| 22 | Every pinned weight file (71 files, 6 Linux models) by HEAD; both image digests by `docker manifest inspect` | J3 | All can be downloaded today (below). `raw/j3-pins.json` |

## Results against the criteria

| Id | Verdict | Kind | Evidence |
|---|---|---|---|
| J1 | **MET** for aarch64 Ubuntu 24.04 and Debian 12 | C | Rows 1, 3, 4, 10–17. The published installer completes from nothing, by `curl \| sh`, the zip in a terminal, wget, with or without git and Python, and as root. Interrupted 9 ways (Ctrl-C at 6 steps, network cut, disk full, setup prompt), the same command resumes and completes. `nsf uninstall` and `--uninstall --everything` remove what they list and keep what they list; the listed leftovers are in INSTALL-08. **Not covered:** a real desktop double-click, Fedora, x86_64. |
| J2 | **NOT MET** (S-pub) / UNVERIFIED (S-main with a model) | D, C | INSTALL-02: the build the installer gives lacks conversation, the bubble, the shape that follows the words and `nsf talk`, and the live site and README show all of them as the real interface. S-main has the bubble. Its conversation needs the local model, which this NO-MODEL lane could not run (INSTALL-04). |
| J3 | **UNVERIFIED** | — | Not run (the owner's containers hold the names and ports). Every pin can be downloaded today. The steps for a person with a spare Spark are at the end. |
| J4 | **MET** | D | site `install.sh` 9e2345d6 = release `installer-a3e13899cd13` asset. Both zips' sha256 = the page = `.sha256` = `SHA256SUMS`. Each zip holds `install.sh` with only `FROM_DOWNLOAD=1` changed (mode 755). Installer stamps: `RELEASE_VERSION=1.0.0`, `APP_COMMIT=7168f538…`, `APP_ARCHIVE_SHA256=4aad69ae…` = `release/QUALIFIED.json` = the gunzipped `source-7168f538…` asset = a local `git archive 7168f538`. Tag v1.0.0^{} = 7168f538. The installed `nsf --version` says `1.0.0 (commit 7168f538…)`. |
| J5 | **NOT MET** | D | INSTALL-03 |
| F3 | **MET** | C | Row 6: 38→39, integrity ok, no count lower, safety copy present (here the owner's own checkpoint, reused, and said so). Row 9: kill -9 ten times, no damage. Row 7: the downgrade is refused with no damage. Going back with an old installer is a separate problem: INSTALL-01. |

Day 1, as a person on clean Ubuntu would see it (row 1): one command, one "Go ahead?", one "Continue?", two optional
questions, about 22 seconds, an offline example answer, then "NeuroSciFi is running". With no browser present, the
console link is only in a file (`individual.console.url`). The first real question gives a "Completed" line with
"Details / Open" and no answer text in the main view, and "hi" starts a web search that finds a 1980s sitcom
(INSTALL-05).

Web research on a core install without SearXNG still works: Wikipedia and the public catalogues answer. Every status
line says "some search providers are failing", and answers are extractive, carry a single-source warning and include
off-topic sentences.

## Findings

### INSTALL-01 An earlier downloaded installer, opened again after an upgrade, moves the app back and the agent cannot open its memory
**Severity** P1 · **Class** implementation · **Subject** both (the same `scripts/install/install.sh`) · **Criterion** F3, J1 · **Journey** upgrade, then "Opening the installer again is always safe" (get page)
**Reproduce** Install with the zip (git present). Upgrade with an installer stamped with a newer qualified commit (`sh install-new.sh --no-start`). Then `cd ~/Downloads && ./Install-NeuroSF.sh` → `1) Update it` → Return (`raw/u24z-old-zip-after-upgrade.txt`).
**Expected / Actual** Expected: the old installer sees that a newer build is installed, changes nothing and points to the current installer. Actual: the plan says "move … to NeuroSciFi 1.0.0, the qualified build", then "moved to the qualified commit 7168f538". `nsf setup` then fails with "Instance schema 39 is newer than this software (38)", and the screen's fix is "run the same command again", which repeats the same step. `nsf check` says "update NeuroSciFi (run the installer again)", which leads back to the same old installer. The individual is not damaged (sha256 unchanged).
**Root cause** PROVEN: `scripts/install/install.sh:1277-1279`. When the copy is shallow or pinned and HEAD equals the mark the installer left, it runs `git reset --keep FETCH_HEAD` to the stamped commit whatever the direction. Neither commit order nor schema version is compared. With `PIN=1` and an older stamp this is a downgrade.
**Fix** Before moving a pinned install, fetch enough history to compare (or carry a monotonically increasing release number in the stamp). Never move to an older qualified build: say "a newer NeuroSciFi (commit …) is installed; this installer is older; get the current one at …/get/". In `nsf check`, when the file is newer than the software, name the page, not "run the installer again".
**Done when** In a container test, an old-stamped installer opened after an upgrade leaves HEAD unchanged, exits 0 or 2 with that sentence, and `nsf check` stays ready.
**Regression risk and checks** The development-build path (`PIN=0`, main moved back by force-push) and the "a development install on main moves to the qualified commit" path must keep working. Add both cases to the installer tests.

### INSTALL-02 The build the published installer gives lacks what the live site and README show as the real interface
**Severity** P0 (gate R criterion, trust) · **Class** claim · **Subject** S-pub · **Criterion** J2, K1 · **Journey** visitor reads the site, installs, says "hi"
**Reproduce** Install with `curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh` (installs 7168f538). Then: `nsf talk` gives "invalid choice: 'talk'". `git merge-base --is-ancestor a15478de 7168f538` (living body and bubble), the same for `c7ea2035` (conversation) and `c551fd7b` (semantic form): all three are not ancestors. In the console, "hi" starts a web research task ("Hi-de-Hi! is a British sitcom…", `raw/console-spub.json`).
**Expected / Actual** Expected: what the site and README describe is what installs. Actual: the live site says "These are screenshots of the real interface… Conversation: a remark gets a reply, not a web search", "Its shape follows what you talk about" and "one bubble holds what you said and the reply". README line 40 says "You can just talk". The installed build has none of them, and its main view shows "Completed · Details · Open" instead of a bubble (`shots/spub-core-capital-main-view.png`).
**Root cause** PROVEN: `.github/workflows/pages.yml` publishes the site, and README describes, `main` (ba24db97), while the installer stamped by the same workflow installs `release/QUALIFIED.json`'s commit 7168f538, 79 commits behind. Nothing ties the claims to the qualified commit.
**Fix** Either qualify the current candidate (with a new version, see INSTALL-03) and restamp, or build the site and README feature copy from the qualified commit. Add a CI check: every feature the site names exists in the qualified commit (for example `nsf talk --help` passes at `APP_COMMIT`).
**Done when** A container install by the published command answers "hi" as the site describes (with the stated model condition), and the CI check is green.
**Regression risk and checks** The site deploy job. Re-run the pages workflow's served-file checks.

### INSTALL-03 Two different builds both call themselves 1.0.0
**Severity** P1 · **Class** configuration · **Subject** both · **Criterion** J5 · **Journey** any
**Reproduce** `PYTHONPATH=src python -m neuroscifi.cli --version` on ba24db97 gives `nsf 1.0.0 (commit …)`. The installed S-pub gives `nsf 1.0.0 (commit 7168f538…)`. `src/neuroscifi/__init__.py:1` is `"1.0.0"` at both commits. The README badge says 1.0.0. The individual's birth record says `"software_version": "1.0.0"` from either build. An installer stamped with ba24db97 shows "NeuroSciFi 1.0.0, the qualified build (commit ba24db97…)".
**Expected / Actual** Expected: a different build carries a different version. Actual: the same version word, told apart only by a commit suffix, and only when git or `.neuroscifi-archive` is present (an editable install from a plain folder says "unknown commit").
**Root cause** PROVEN: the version is not bumped after the release commit, and no check enforces it.
**Fix** Bump to a development version (for example `1.0.1.dev0`) right after qualifying. In CI: if HEAD ≠ `QUALIFIED.commit`, then `__version__` ≠ `QUALIFIED.version`.
**Done when** The check is in CI and main's `nsf --version` differs from 1.0.0.
**Regression risk and checks** Tests that read the version (the about page, birth meta, the pages workflow release title).

### INSTALL-04 "You can just talk" needs the local model; on a core install a remark goes to web research
**Severity** P2 · **Class** claim · **Subject** S-main · **Criterion** J2, K1 · **Journey** core install (any Linux without an NVIDIA GPU, which is what the installer recommends there)
**Reproduce** Install S-main core (row 6), `nsf start --no-browser`, then ask "hi" in the console (`raw/console-smain-core.json`, `shots/smain-core-hi.png`).
**Expected / Actual** README line 40 says, with no condition: "You can just talk… it answers in conversation". Actual: with no model, "hi" becomes research and returns "No short answer was written: what was found is in the full report." `docs/CAPABILITIES.md:150` says conversation is "answered by the local model".
**Root cause** HYPOTHESIS: conversation is routed only when a model answers, and the fallback is research. Proof would be one run with a stand-in model (S), which this lane could not make.
**Fix** Condition the README and site sentence ("with the standard install or a model you set up"), or give a non-model conversational reply on core that says it cannot converse without a model.
**Done when** README and site name the condition, or core answers "hi" with a conversation reply.
**Regression risk and checks** The claim-register tests that keep README and site wording.

### INSTALL-05 First real answer on a core install: hidden behind "Open", noisy, and every status says providers are failing
**Severity** P2 · **Class** behaviour / configuration · **Subject** S-pub (main view), both (providers note) · **Criterion** Day 1 (I-group, lane-crossing) · **Journey** first question after install
**Reproduce** Row 2. Ask "What is the capital of Australia?"
**Expected / Actual** S-pub's main view shows "Completed · “…” Details Open" and no answer. After Open, the first sentence is correct ("Canberra, the capital city of Australia…"), but the list also has "Capital punishment in Australia has been abolished…", ten caution lines and "No cited source is dated within the required 1 year". Every status says "Note: some search providers are failing". S-main shows "No short answer was written" in the bubble for the same question (`shots/smain-core-capital.png`).
**Root cause** PROVEN for the note: the core install's Web Cortex config still lists the `openwebsearch` provider at `http://127.0.0.1:3210` (birth meta `webcortex.providers`, `raw/db-before-upgrade.json` run), and the core install never starts it, so it always counts as failing. HYPOTHESIS for the answer quality: the extractive template ranks clusters by lexical overlap ("capital"). Lanes B and C own the evaluation.
**Fix** Leave out (or call "left out") providers whose service the profile does not run. Put the top extractive sentence in the main view.
**Done when** A fresh core install shows no "providers failing" note, and the main view shows a short answer.
**Regression risk and checks** Research tests that rely on the openwebsearch provider in the standard install.

### INSTALL-06 An install made without git (the Ubuntu desktop default) can never be updated by running the installer again
**Severity** P2 · **Class** implementation · **Subject** both · **Criterion** F3, J1 · **Journey** upgrade on a machine without git
**Reproduce** Install on `ubuntu:24.04` with curl only (row 1), then run the installer again: "App folder … kept as it is (installed from an archive; to update it, remove the folder and run again)" (`raw/ctrlc-summary.txt`, `raw/u24a-reinstall2.txt`).
**Expected / Actual** Expected: a newer qualified build is installed in place. Actual: nothing moves, and the person is told to delete a folder by hand.
**Root cause** PROVEN: `scripts/install/install.sh:1204-1210` (`update_app` returns at once without `.git`).
**Fix** Download and verify the new archive, unpack it into a staging folder, move the old app aside, rebuild `.venv`, and swap. Refuse to go back to an older build (INSTALL-01).
**Done when** A container without git moves from one stamped commit to a newer one by running the installer again.
**Regression risk and checks** Staging and cleanup paths. Interrupting the swap (Ctrl-C, kill) must leave a working app.

### INSTALL-07 The upgrade's safety-copy message and free-space check leave out the kept files
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** F3 · **Journey** upgrade of an individual with kept files
**Reproduce** `scripts/kill9.sh`: the message says "a safety copy of it, about 2 MB, is saved", and the copy is 361 MB.
**Root cause** PROVEN: `src/neuroscifi/instance/store.py:1007` counts the database and WAL only. The checkpoint also holds the kept files, and the free-space check uses the same size.
**Fix** Include the resources folder in `size`.
**Done when** The message gives the checkpoint's size within 10 %, and the check refuses when only the database fits.
**Regression risk and checks** Tests of `_checkpoint_before_mcs`.

### INSTALL-08 "Remove everything" leaves the installer's own uv cache (123 MB) and calls it shared
**Severity** P3 · **Class** behaviour · **Subject** both · **Criterion** J1 (keeps what it says) · **Journey** uninstall --everything
**Reproduce** Row 3. Diff of the home folder against the clean image: `~/.cache/uv` (123 MB), empty `~/.local/share/uv/python/{.lock,.gitignore,.temp}`, `~/.local/state/neuroscifi-uninstall.log`, empty folders.
**Expected / Actual** The leftovers are listed, so the criterion holds. But the reason given, "shared with other projects of yours", is not true when the installer put uv there (`uv_by_installer: true`), and the advice "uv cache clean" comes after uv was removed.
**Root cause** PROVEN: `src/neuroscifi/uninstall_cli.py:153`, `scripts/install/install.sh:2045`.
**Fix** When the installer installed uv and nothing else uses the cache, remove it under `--everything`, or say "only NeuroSciFi used it: rm -rf ~/.cache/uv".
**Done when** After `--everything` on a machine where the installer put uv, the home folder equals the clean one apart from the removal log.
**Regression risk and checks** Never remove a uv that the person had before.

### INSTALL-09 Several stops do not name their cause on the screen
**Severity** P3 · **Class** interface · **Subject** both · **Criterion** J1 · **Journey** interrupted install
**Reproduce** Row 11 (network cut): "the Python 3.12 environment could not be created". Row 13 (disk full): "NeuroSciFi's Python packages could not be installed". Row 14 (`noexec` home): "uv's installer ran, but ~/.local/bin/uv is not there", although the file is there. Row 12: Ctrl-C during Archive or uv prints only `^C`, with no "Stopped. What was done is kept". Stopping `nsf start` prints 25 lines of JSON from the research worker.
**Root cause** PROVEN: `scripts/install/install.sh:1329` and `:1062` print a fixed sentence. The cause is only in the log ("Temporary failure in name resolution", "No space left on device"). `[ -x ]` is false on a `noexec` mount.
**Fix** Scan the logged output for the common causes (DNS or connect errors, ENOSPC, noexec) and say them on the screen.
**Done when** Those three runs name the network, the full disk and the `noexec` home on screen.
**Regression risk and checks** Low.

### INSTALL-10 The PATH advice does not work on a desktop terminal
**Severity** P3 · **Class** interface · **Subject** both · **Criterion** J1 · **Journey** typing `nsf` after the install
**Reproduce** Row 19. `bash -lc 'command -v nsf'` finds it; `bash -ic 'command -v nsf'` (a new GNOME terminal) does not.
**Root cause** PROVEN: `scripts/install/install.sh:1412` suggests "~/.profile … then open a new terminal", but `~/.profile` is read only at login, and Ubuntu's default `.profile` already adds `~/.local/bin` once it exists.
**Fix** Say "log out and in again (or add the line to ~/.bashrc)". Meanwhile the installer already prints the full path, `~/.local/bin/nsf start`, which works.
**Done when** The advice, followed literally, gives a terminal where `nsf` resolves.

### INSTALL-11 Wording on the core install names things that are not there
**Severity** P3 · **Class** claim · **Subject** both · **Criterion** K1 · **Journey** install screens
**Reproduce** Row 1. Prepare and setup say "Runs here … and the services setup starts (the model included)" on a core install with no services and no model (`scripts/install/install.sh:972` and setup's plan). The memory skip says "optional: bash deploy/memory/run.sh start" (`src/neuroscifi/setup_cli.py:94`), a developer command, while the other parts say `nsf setup --with NAME`. The get page says "extract **Install-NeuroSF**", and the file is `Install-NeuroSF.sh` (`site/get/index.html:99`). The installer offers `--without autonomy`, setup offers `--no-autonomy`.
**Fix** Make the sentences follow the profile, use `nsf setup --with memory`, and use the real file name.
**Done when** A core install's screens mention no service or model it does not run.

## J3: what a person with a spare DGX Spark must run (UNVERIFIED here)

Checked today (`raw/j3-pins.json`): all 71 weight files of the six Linux models answer HEAD with the catalog's size, and
28/28 LFS sha256 match (the 43 small files have no LFS sha256 and their size matches).
`vllm/vllm-openai@sha256:48c0a41e…` (arm64 and amd64) and `searxng/searxng@sha256:fc1d81d7…` resolve.
The voice images are built locally from that base with `==` pins and a sha256-pinned spaCy wheel.
NeuroSciFi's direct Python dependencies are `==` pins; the transitive ones are not locked (no `uv.lock`), which is a
drift risk.

On a fresh Spark (DGX OS, nothing of NeuroSciFi, account in the `docker` group, NVIDIA Container Toolkit with the CDI
spec, `nvidia-ctk cdi generate`):
1. `time (curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh)`: confirm "standard (recommended)", the download size shown (about 94 GB) and the free-disk check (110 GB). Record each stage's time.
2. `nsf check`: every part ready. `nsf services status`. `free -g` (the services hold about 54 GiB). `docker ps` names and ports.
3. Ask one question in the console with the local model, and say "hi". Run `nsf talk`.
4. `nsf uninstall --everything`: images, weights and folders gone. Diff the home folder.

What could go wrong on a fresh Spark: no CDI spec or no `docker` group (the installer then recommends core, row 18);
image and weight downloads of about 94 GB over a slow line (resumable?, not checked); a weight revision withdrawn
upstream (none today); unlocked transitive wheels; container names `neuroscifi-*` and their ports are global, so a
second install on a machine that already runs them, such as this one, would collide.

## Not checked

A real desktop double-click (forbidden by the brief). Fedora (no image pulled). x86_64, native or emulated. `nsf setup
--dry-run` for the standard profile (not run, to be sure nothing global changes). Anything with a model: S-main's
conversation and the first-answer quality with the local model. The Mac zip. Pocket pairing.

Housekeeping: every `uat-inst-*` container and `uat-install-*` image was removed. `ubuntu:24.04`, `debian:12` and the
Playwright image were present before and are kept. `docker builder prune -f` was run once to drop the build cache of
those images. It also drops other dangling build cache on this machine (cache only; no container or image of anyone
else was touched).
