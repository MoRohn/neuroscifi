# The installer in clean environments (2026-12-11, after the reviews)

What was run to show that `scripts/install/install.sh` (served as `https://morohn.github.io/neuroscifi/install.sh`)
takes a computer that has never seen NeuroSciFi to a set-up install and a passing `nsf check`, and what was not.

## How it was run

`sh scripts/install/validate_clean.sh` on the reference host (NVIDIA DGX Spark, aarch64). The ubuntu, debian and
resume runs were made again at commit `728c3711` of branch `onboarding`, after the fixes of the two reviews (the
installer's uv is now pinned and checked, its downloads HTTPS only); the offline and amd64 runs are from the first
round, commit `ff61a66f` of branch `onboarding-installer`, and were not repeated. Each run:

- starts a fresh container of a stock image (`ubuntu:24.04`, `debian:12`) with only what a person who types the
  page's command already has besides the base system: `curl`, `ca-certificates`, `git` (and `procps`, used only by
  the interruption run to find the process to interrupt), and an ordinary account (uid 1000), no Python, no uv;
- feeds the installer on standard input, as `curl ... | sh` does, under the image's `/bin/sh` (dash on both);
- uses the committed tree of this branch as the repository (`--repo /src`, a bare clone mounted read-only,
  `--ref` the branch) with `--core --yes --no-start`;
- then runs `~/.local/bin/nsf check` inside the same container.

The containers reach astral.sh (uv's installer for uv 0.13.14, checked against its sha256), GitHub (uv's Python
3.12) and PyPI (the packages) over the network, as a person's computer would. Durations are wall-clock seconds on this host and network; on a slower network the uv,
Python and package downloads (about 30 MB and 150 MB) take longer.

## Results

| Run | Image | Installer exit | Seconds | `nsf check` exit | What it shows |
|---|---|---|---|---|---|
| ubuntu (`728c3711`) | ubuntu:24.04 | 0 | 16 | 0 | a fresh core install, ready for its first question |
| debian (`728c3711`) | debian:12 | 0 | 12 | 0 | the same under Debian |
| resume (`728c3711`) | debian:12 | 130, then 0 | 14 (both runs) | 0 | Ctrl-C during the Python packages, then the same command again resumes and finishes |
| offline (`ff61a66f`) | ubuntu:24.04, `--network none` | 2 | 1 | not run | stops in Prepare with the network message; nothing installed |
| amd64 (`ff61a66f`) | ubuntu:24.04, `--platform linux/amd64` (qemu) | 2 | 14 | not run (no nsf) | uv crashes under this host's qemu; the installer stops with the reason |

In the first round (`ff61a66f`) the same three runs ended the same way (exits 0, 0, 130 then 0; `nsf check` 0).

### ubuntu:24.04 and debian:12: the final screen (both runs print the same)

```text
Awaken
  Check           is NeuroSciFi ready for its first question? (nsf check)

NeuroSciFi check: is it ready for its first question?
  setup         ready            core install, set up by nsf setup
  individual    ready            ~/.local/share/neuroscifi/individual.sqlite opens and is kept safe
                                 Note: its folder is not on a disk this computer shows as encrypted; for real use keep it on one.
  console       ready            the owner console can start (port 8766 is free)
  pocket        ready            Pocket can start on 172.17.0.7 (certificate valid for 396 more days; port 8765 is free, port 8764 is free)
  search        left out         not part of the core install (nsf setup --with search adds the search engine)
  model         left out         not part of the core install (nsf setup --with model adds the local model)
  memory        left out         not part of the core install (nsf setup --with memory adds memory by meaning)
  voice         left out         not part of the core install (nsf setup --with voice adds voice)
  vision        left out         not installed by this setup (nsf setup --with vision adds the vision model)
  first answer  left out         no model is configured, so your Neuro agent answers extractively (from your own records and the sources found) until one is (nsf llm config --url URL)

NeuroSciFi is ready for its first question.

  NeuroSciFi is installed. To start it: ~/.local/bin/nsf start
    It opens the owner console in your browser: ask your Neuro agent a first question there.
    To add a phone: in the console's menu choose "Add a phone" and scan its two codes.
```

The Install stage of the Debian run, as printed:

```text
  uv              installing uv 0.13.14 from https://astral.sh/uv/0.13.14/install.sh ... done: uv 0.13.14 (2 s)
  App folder      getting NeuroSciFi (onboarding) from /src, the latest version only ... done (1 s)
  Python          downloading Python 3.12 and creating the environment (about 30 MB) ... done: Python 3.12.16 (2 s)
  Packages        installing NeuroSciFi's Python packages (a first install takes a few minutes) ... done (3 s)
  nsf             linked: ~/.local/bin/nsf
                  ~/.local/bin is not on your PATH yet. To type nsf in a new terminal, add this line to your
                  shell's startup file (~/.profile, or ~/.bashrc, ~/.zshrc), then open a new terminal:
                    export PATH="$HOME/.local/bin:$PATH"
```

`install.json` and `install.log` were `-rw-------` in both, and `install.json` ended with `"complete": true,
"result": "ready"`.

### resume: interrupted during the Python packages, then run again

One second after `uv pip install` started, SIGINT was sent to the installer's process group (what Ctrl-C in a
terminal sends). First run:

```text
  Packages        installing NeuroSciFi's Python packages (a first install takes a few minutes) ...

  Stopped. What was done is kept. Run the same command again to continue.
exit 130
```

State left behind: `"complete": false, "result": "interrupted", "stage": "Install", "done":
["prepare","uv","app","python"]`. The same command again:

```text
NeuroSciFi installer
Resuming the installation that stopped in Install: each step is checked again.
...
  Packages        installing NeuroSciFi's Python packages (a first install takes a few minutes) ... done (2 s)
```

and it ended as the clean runs did (installer exit 0, `nsf check` exit 0).

### offline: `--network none` (first round, `ff61a66f`)

```text
Prepare
  This computer   a Linux computer (Linux aarch64, 122 GiB memory, 3705 GB free disk)
  GPU             no NVIDIA GPU found
  Docker          not installed
  uv              not yet: the install step adds it
  Python 3.12     not yet: uv downloads it
  Network         none of github.com, huggingface.co and pypi.org answers
  Already here    nothing yet
  Recommended     the core install: NeuroSciFi without its four services, because
                  - no NVIDIA GPU was found: the local model, memory by meaning and voice need one

  Prepare stopped: this computer cannot reach pypi.org and github.com, where NeuroSciFi and its parts are downloaded from
  Fix             check the network connection (behind a proxy, set HTTPS_PROXY), then run the same command again
  Details         ~/.local/state/neuroscifi/install.log
```

### amd64 under qemu: not a result about x86 computers (first round, `ff61a66f`)

```text
  uv              installing uv from https://astral.sh/uv/install.sh ... not done (7 s)

  Install stopped: uv was installed, but it does not run on this computer
  Fix             the log says how it stopped; uv's own page lists the computers it runs on: https://docs.astral.sh/uv/
  Details         ~/.local/state/neuroscifi/install.log
```

uv's x86_64 binary dies with a segmentation fault under this host's qemu user emulation, outside the installer too
(checked by hand with uv 0.13.14 and 0.5.31: exit 139). So no x86 install could be run here. The run did find a
defect: before this, the installer printed "done" for a uv that does not run; it now stops with the reason
(covered by `tests/test_install_script.py::test_a_uv_that_does_not_run_is_said_and_stops_the_install`).

## Also tested, without containers

`tests/test_install_script.py` (162 tests: 54 cases under `sh`, dash and busybox ash) drives the script with fake
`uname`, `nvidia-smi`, `docker`, `df`, `curl`, `uv` and app `nsf` commands and a tiny local repository: the
recommendation for a DGX Spark, a Linux computer with an NVIDIA GPU, Docker and 64 GiB, one without a GPU, Docker
closed to the account (the `usermod` fix), Docker without the GPU device (the CDI fix), low memory, low disk (refused
with the number), a Mac and Windows (exit 4, nothing changed), no network, huggingface.co unreachable, the `--check
--json` keys, `--dry-run` changing nothing, a full run, a re-run keeping an app folder with changes of yours and
fast-forwarding a clean one, Ctrl-C during the packages and the resume, a half-cloned folder, no terminal without
`--yes` (nothing asked, nothing changed, the command to run said), the GitHub archive when git is missing, `--source`,
the script inside a clone, an `nsf` of someone else's left alone, and a person at a terminal (a pty) answering no and
yes. Since the reviews it also covers: a re-run after a standard or a core setup passing no profile to `nsf setup`
(the recommendation shown for reference only, the disk threshold not applied to a standard install already set up);
a full clone of yours at `--dir` fast-forwarded and still a full clone, and kept as it is with commits of yours, with
commits on both sides, on another branch, or from another origin (nothing fetched); a folder git cannot read; a log
that is a link to someone's file (not written, not chmod'ed); a uv installer whose sha256 differs (not run); exit 3
after `nsf start` when a part needs attention, and start's own code otherwise; the disk measured at Docker's folder;
`nvidia-smi` failing or finding no device; a DGX that is not a Spark; Podman's docker and rootless Docker; a stale
`nsf` link and one to another NeuroSciFi replaced; `--ref`/`--repo` values that look like options or other
protocols; a `--dir` in a folder of another account; only a marked environment replaced; a HOME of another account;
a package index that does not answer (blocks a first install, only warns when the environment is in place); a
download cut short; a password in an https `--repo` kept out of the log and the state; "installed here before" only
for the same folder; the PATH line printed and no dotfile touched. `tests/test_check_cli.py` (13 tests) covers
`nsf check`, now also a port held by a program of yours that does or does not answer as NeuroSciFi, a setup record
others may write (the `chmod 600` fix), `--db` without a setup record (exit 2), control characters in the model's
answer, and no wake request while looking. shellcheck (`-s sh`, koalaman/shellcheck:stable) reports nothing for
`install.sh` and `validate_clean.sh`.

## Not tested

- **A real Mac Studio**: never. The Mac beta was run on GitHub's Apple-silicon runner only (below, [The Mac beta](#mac-beta)).
- **The standard install's downloads** (about 94 GB of weights and images with the vision model; the installer
  asks for about 110 GB free where they land): not re-run. On this host the installer's
  `--check` recommends the standard install (output below); the standard path hands everything after the app folder
  to `nsf setup`, whose downloads are measured in docs/guide/INSTALL.md.
- **An x86_64 computer**: see the amd64 run above; CI's x86 runners run `tests/test_install_script.py` and
  `tests/test_check_cli.py`, not a clean install.
- **Fedora, Arch, Alpine and other distributions** as containers; busybox ash is tested only through the shims.
- **People**: no usability test with participants was possible (spec assumption A6).
- **Python's indirect dependencies are not locked**: the installer pins uv (version and installer sha256), and
  `uv pip install -e '.[web,crypto]'` installs NeuroSciFi's direct dependencies within the ranges in
  `pyproject.toml`; the packages those pull in are whatever the index serves that day, unhashed. A lock file with
  hashes was not part of this work.
- **A computer with only wget** (no curl): the wget path (`--https-only`) has no test and no container run; a
  busybox wget, which cannot be held to HTTPS, is refused with the curl fix.
- **The review fixes in containers**: the sha256 check of uv's installer, Podman, rootless Docker, a full clone of
  yours and the package-index warning ran only against the test shims; the container runs above exercise the pinned
  uv download and the HTTPS-only curl for real.

`--check --json` on this host (the reference DGX Spark, the owner's account, with NeuroSciFi already set up), run at
`728c3711` from inside a clone (`sh scripts/install/install.sh --check --json`, so the app is that clone):

```json
{"os":"linux","arch":"aarch64","machine":"dgx-spark","machine_label":"NVIDIA DGX Spark","memory_gib":122,"disk_free_gb":3704,"gpu":{"nvidia":true,"name":"NVIDIA GB10"},"docker":"usable","cdi":true,"python312":true,"uv":true,"git":true,"network":{"github":true,"huggingface":true,"pypi":true},"recommend":"standard","reasons":["the reference machine: every service is run and measured on it"],"fixes":[],"existing":{"app":true,"individual":true,"setup_record":true}}
```

## From the live site (2026-12-11, after the merge to main)

The command the guided page gives, run in a fresh `ubuntu:24.04` container as a new ordinary account through a
login shell (`su - pat`, so Ubuntu's umask 002 applies), against GitHub and the deployed Pages site:
`curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- --core --yes --no-start`, then `nsf check`.

| Run | Installer exit | Seconds | `nsf check` exit | What it shows |
|---|---|---|---|---|
| main 3836d60a | 2 | 13 | 2 | `nsf setup` refused `~/.config/neuroscifi`: `mkdir(parents=True)` had made it 0775 under umask 002. The containers above used `docker exec` with umask 022 and did not show it |
| main 3a677fd3 (fix: setup and the installer tighten the umask; a folder of ours left group-writable is tightened) | 0 | 14 | 0 | the core install from the live site, ready for its first question |

## Mac beta

On GitHub's Apple-silicon runner, 2026-12-11, branch `mac-beta`.

**Beta only on Mac Studio: built for it, not yet verified on a real Mac Studio, no guarantee.** The runner is a virtual
Mac (`VirtualMac2,1`, "Apple M1 (Virtual)", 7 GB of memory, macOS 26.7.2, `/bin/sh` = GNU bash 3.2.57), not a Mac
Studio: the installer named it "a Mac with Apple silicon" and printed the line that it is untested beyond the Mac
Studio. What the workflow `.github/workflows/mac-install.yml` does, as a person would from a NeuroSciFi folder:

1. Ollama from Homebrew with `qwen2.5:0.5b`, started before the install: the "model server you already run" (CI
   installs it; the product never does).
2. `sh scripts/install/install.sh --source "$PWD" --check`, then `--check --json` (`"machine":"mac"`,
   `"recommend":"core"`, the same keys as on Linux).
3. `sh scripts/install/install.sh --source "$PWD" --yes --no-start` with no terminal: uv 0.13.14 downloaded and checked
   by sha256 (`shasum` on macOS), the Python 3.12 environment, the packages (`.[web,crypto]`), the `nsf` link,
   `nsf setup --core --yes`, `nsf check`; then the same command again (every step checked again, nothing redone).
4. `nsf check`, then `nsf llm ask "In one short sentence: what is the capital of France?"`.
5. `nsf start --no-browser` in the background; the console page on loopback, the Pocket bridge over HTTPS on the LAN
   address setup chose (found without `ip`), `nsf add-phone --no-wait` (its codes come from the running bridge over
   the local control channel, which tells who asks with `LOCAL_PEERCRED` on macOS); then SIGTERM, which `nsf start`
   handles as Ctrl-C.

| Run | Commit | Job | Result |
|---|---|---|---|
| [48859321009](https://github.com/MoRohn/neuroscifi/actions/runs/48859321009) | `bce8610d` | stopped by hand after 9 min in the last step | every step through `nsf llm ask` passed; console and Pocket answered and `nsf add-phone` passed, then the step hung: the workflow sent SIGINT to a background job, which a script starts with SIGINT ignored. The workflow now sends SIGTERM, which `nsf start` handles as Ctrl-C. Setup and `nsf check` still offered the services back with `nsf setup --with NAME`, which cannot work on a Mac; fixed in the next commit |
| [48861380145](https://github.com/MoRohn/neuroscifi/actions/runs/48861380145) | `b9459ae8` | 1 min 36 s (19:58:53 to 20:00:29 UTC) | **passed**, every step; `nsf start` exit 0 after SIGTERM |

What the transcript shows (artifact `mac-install-transcript` of the passing run):

- Prepare: `a Mac with Apple silicon (Darwin arm64, 7 GiB memory, 101 GB free disk)`, the beta line, `Local model
  Ollama (127.0.0.1:11434) answers: setup uses it to write answers`, the core install recommended because the four
  services and the vision model need Docker with an NVIDIA GPU. No GPU or Docker row.
- Setup: `6. model  done  configured http://127.0.0.1:11434/v1 with model qwen2.5:0.5b`; the whole install took 14 s
  in the first run (uv downloaded, the runner's own Python 3.12, the packages from PyPI).
- `nsf check`: every core part ready; `first answer  ready  qwen2.5:0.5b answered in 1.4 s` and "Your Neuro agent:
  Hello, my owner!". The port lines say "could not be checked": macOS has no `/proc/net/tcp`, so `nsf check` cannot
  tell who holds a port (it does not guess).
- `nsf llm ask`: "Paris is the capital of France." from `qwen2.5:0.5b`, labelled as model output not checked against
  evidence.
- The console answered `HTTP 200` (59 765 bytes) on 127.0.0.1:8766, Pocket `HTTP 200` on its LAN address, `nsf
  add-phone --no-wait` exited 0.

What a Mac does not give as Linux does (said in docs/guide/INSTALL.md and REQUIREMENTS.md): a file handed over in the
console is kept unread (no memory limit for its reader is known to work on macOS: `RLIMIT_AS` is not accepted there,
probe `rlimits`); the services `nsf start` runs have no parent-death signal, so they keep running if `nsf start` itself
is killed outright (Ctrl-C, a closed terminal and `kill` stop them). Not run on the runner: the browser opening the
console (`--no-browser`), a phone pairing, an Intel Mac (the installer's refusal is tested with fakes), LM Studio
(its address is probed the same way; tested with a fake server).

The existing informational macOS suite on the branch: run by hand on `b9459ae8`
([48861435675](https://github.com/MoRohn/neuroscifi/actions/runs/48861435675)); its probe job passed, and its test jobs
had not started when this was written (GitHub's macOS runners were busy with main's nightly run). Its failure list is
to be compared with main's nightly run of the same day ([48859132928](https://github.com/MoRohn/neuroscifi/actions/runs/48859132928)).

<a id="the-downloads"></a>
## The downloads (2026-12-11, branch of the guided download)

The guided page offers `NeuroSF-Installer-Linux.zip` (`Install-NeuroSF.sh`) and `NeuroSF-Installer-Mac.zip`
(`Install-NeuroSF.command`), built by `scripts/site/build_site.py`: `install.sh` with its one line `FROM_DOWNLOAD=0` set
to 1, stored in a zip entry marked as made on Unix with mode 0755, dated (since the release binding, below) by the day
the build was qualified or 1980-01-01 before that, the same bytes on
every build, with a `.sha256` beside each. With `FROM_DOWNLOAD=1` the installer, started without a terminal on a Linux
desktop (`DISPLAY` or `WAYLAND_DISPLAY`), opens a terminal window and runs itself there once, and after an error waits
for Return where someone is looking. `curl | sh`, `sh install.sh`, a Mac, SSH (`ssh -X` too), `--check --json` and a
session without a desktop never open one.

*Changed after the independent review (same day):* the wait for a window called `wait` a second time on a launcher
already reaped, which then returns non-zero, so a terminal that returns at once (gnome-terminal, ptyxis, kgx) whose
window took more than about 2 seconds got a second terminal and a second installer. Now each try has its own mark and
its launcher is reaped once; a launcher that returned 0 keeps its full 20 seconds; giving up deletes the mark, and a
window that opens after that stops at once and changes nothing (whoever deletes the mark first wins). The terminal
list gained `xdg-terminal-exec` (first), `alacritty`, `kitty`, `foot`, `wezterm` and `ghostty`, with
`x-terminal-emulator` last (qterminal, xfce4-terminal and terminator, behind it, can split a path again); the files in
the zips lost their space (`Install-NeuroSF.sh`, `Install-NeuroSF.command`); the pause after an error no longer waits
with `--yes` or over SSH; the desktop message points to the terminal way on the page. After the second review: the mark travels as a
hidden first argument (`--nsf-window-mark FILE`, taken only by a download and only for a file named `nsf-window.*`,
not in `--help`), since a terminal that hands the command to an instance already running may not pass the
environment on; the old code gave such a terminal a second installer after 20 seconds (the new test, a fake that runs
the window with `env -i`, failed on it). A `mktemp` that fails is said in the log and the message, with exit 2.

What was checked:

- `tests/test_site.py`: both zips, one entry each with `create_system` 3 and mode `0100755`, contents equal to the
  installer but for the marker line, two builds of the real installer byte-identical, the `.sha256` files and the
  sizes and hashes on the page. `unzip -Z` on this host lists `-rwxr-xr-x ... unx ... stor`, and `unzip` extracted
  `Install-NeuroSF.sh` with mode 0755.
- `tests/test_install_script.py`: a fake terminal program on `PATH` for each of `xdg-terminal-exec`,
  `gnome-terminal --`, `ptyxis --`, `kgx --`, `konsole -e`, `xfce4-terminal -x`, `alacritty -e`, `kitty --`, `foot --`,
  `wezterm start --`, `ghostty -e`, `xterm -e` and `x-terminal-emulator -e` (each form from its manual page, docs or
  source; Debian Policy 11.8.3 for `x-terminal-emulator -e`) receives `/bin/sh <the script> <its options>` as separate
  words, from a folder with a space in its name, runs the installer exactly once, and the installer in the window
  finishes; they are tried in that order; a program that cannot open a window is passed over for the next; a terminal
  that returns 0 at once and starts its window 3 seconds later, with another terminal program on `PATH`, gives exactly
  one window (the code before the review failed this test: "wait: pid … is not a child of this shell", then a second
  terminal); a window whose mark is gone stops and changes nothing; with no terminal program, `notify-send` gets the
  reason and the way to the terminal way on the page, the log gets it and the exit is 2; `FROM_DOWNLOAD=0`, a Mac, no
  desktop, `ssh -X` and `--check --json` open nothing; in a pty, an error waits for Return, and success, "no" at the
  go-ahead, the curl copy, `--yes` and an SSH session do not. The relaunch was also run by hand under dash (`debian:12`) and
  busybox ash (`busybox:stable`) in containers with a fake `x-terminal-emulator`.
- `.github/workflows/mac-install.yml` now builds the site on the Apple-silicon runner, checks the Mac zip with
  `shasum -a 256 -c`, unzips it with `ditto -x -k` (what Archive Utility uses), checks the exec bit, and runs
  `Install-NeuroSF.command` as its own program with `--source "$PWD" --yes --no-start`. **Not run yet** on this branch
  at the time of writing. (The runner has no terminal, so it cannot show the pause after an error.)

Not verified (nothing here has a desktop):

- **A real double-click** in GNOME's Files ("Run as a Program", which Files offers only for an executable text file),
  KDE's Dolphin ("Launch", "Execute" before Frameworks 6.14, which runs it with no terminal), or macOS Finder; that
  GNOME's and KDE's extractors keep the mode is read from their sources (gnome-autoar, libarchive, Ark), not tried.
- **Gatekeeper on a downloaded `.command`**: Apple documents "Open Anyway" in System Settings › Privacy & Security for
  apps; for a quarantined script, reports differ (a dialog, or "operation not permitted"). The page says "may refuse"
  and offers the terminal way as the alternative. Whether Safari's "Open safe files after downloading" unzips it is
  per Safari setting.
- **A real terminal program** opening the window: only fakes were run. `gnome-terminal`, `kgx`, `wezterm` and an
  `xfce4-terminal` server may return at once; the installer then still waits up to 20 seconds for the window's copy
  to start. Whether alacritty and qterminal return before their window closes was not found in their docs.
- **`nsf start` opening the browser from that window**: `nsf start` opens it itself when `DISPLAY`, `WAYLAND_DISPLAY`
  or macOS is there; the installer does not open it a second time.

<a id="the-qualified-build-and-the-ci-gate"></a>
## The qualified build and the ci gate (2026-12-13, branch `v1-r1`)

What changed: `release/QUALIFIED.json` (nulls on this branch: nothing is qualified yet) is stamped into the installer
the site serves (`RELEASE_VERSION`, `APP_COMMIT`, `APP_ARCHIVE_SHA256`, and `INSTALLER_VERSION` from the installer's
own sha256). With a commit named, a new install fetches that commit by its id (`git fetch --depth 1 origin <commit>`,
never `git clone --branch`) and stops, with nothing installed, when `git rev-parse HEAD` is another commit; without
git it downloads `neuroscifi-<commit>.tar.gz` from the release `source-<commit>` before anything is installed, checks
the sha256 of the tar it decompresses to, and stops with nothing unpacked and nothing installed when it differs. An
install on `main` (what a development build got) is moved to the qualified commit on the next run, said as "moved to
the qualified commit"; one with changes of yours, on another branch, or with commits the qualified commit does not
have, is kept, as before. `--ref` installs what it names and says "not the qualified build". With nulls the installer
gets `main` as before and says "a development build". An archive install's `.neuroscifi-archive` now holds the
commit (the one GitHub's archive names in its header for a development build), not `main`. `nsf --version` prints
"nsf 1.0.0rc1 (commit <40 hex>)", or "(unknown commit)", and the setup record keeps `"app": {"version", "commit"}`.

`git archive` was run twice for the same commit on this host (git 2.56.0): the tar (146,452,480 bytes) and the tar.gz
(49,193,858 bytes) were each the same bytes both times. The sha256 is taken of the uncompressed tar because the gzip
around it is not stable across git versions (2.38 moved it from the gzip program into git; GitHub's archive checksums
changed in January 2023 for that reason) and zlib versions; `qualify.py` pins `core.autocrlf`, `core.eol` and
`tar.umask`, and a repository's own attributes (`.gitattributes`, `$GIT_DIR/info/attributes`) would still change the
tar: `qualify.py --check` says so when they do (tested).

What was checked: `tests/test_install_script.py` (a stand-in repository whose `main` moves on after qualification:
the qualified commit is installed, fetched by its id; a git whose `rev-parse HEAD` names another commit: stops,
nothing installed; a tampered archive: stops, no uv, no app folder, only the installer's own state and log written;
the right archive: installed, the marker holds the commit; `--ref main`: main's tip and the words; nulls: main as
before and "a development build"; an install on main moved, one with changes kept, then "already up to date"; a clone
of yours with commits of its own or on another branch kept). `tests/test_release_qualify.py` (the digest is that of
the uncompressed tar; `--check` passes after main moves on and fails for another tree, for attributes that change the
archive, and for a wrong version; the asset decompresses to the qualified tar). `tests/test_site_release.py` (the
stamp, the zips' date, the release title and notes, the source release and its check, and `pages.yml` read as YAML:
it starts on `workflow_run` of `ci` for `main`, keeps the schedule, and the release, build, deploy and smoke jobs all
hang on the gate's commit). `tests/test_version.py` (`nsf --version`, the setup record).

**Unverified until a push**: the `pages.yml` gate itself (`gh run list` against real ci runs, the `workflow_run`
trigger, the source release's creation, fetching the qualified commit by its id from GitHub). A GitHub release
`source-<commit>` has never been made: none exists until a commit is qualified. Fetching a commit by its id from
github.com (protocol v2 allows a reachable commit) was not tried from this branch; the tests fetch from a local
repository.
