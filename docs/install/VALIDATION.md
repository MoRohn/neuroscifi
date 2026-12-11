# The installer in clean environments (2026-12-11)

What was run to show that `scripts/install/install.sh` (served as `https://morohn.github.io/neuroscifi/install.sh`)
takes a computer that has never seen NeuroSciFi to a set-up install and a passing `nsf check`, and what was not.

## How it was run

`sh scripts/install/validate_clean.sh` on the reference host (NVIDIA DGX Spark, aarch64), at commit `ff61a66f` of
branch `onboarding-installer`. Each run:

- starts a fresh container of a stock image (`ubuntu:24.04`, `debian:12`) with only what a person who types the
  page's command already has besides the base system: `curl`, `ca-certificates`, `git` (and `procps`, used only by
  the interruption run to find the process to interrupt), and an ordinary account (uid 1000), no Python, no uv;
- feeds the installer on standard input, as `curl ... | sh` does, under the image's `/bin/sh` (dash on both);
- uses the committed tree of this branch as the repository (`--repo /src`, a bare clone mounted read-only,
  `--ref onboarding-installer`) with `--core --yes --no-start`;
- then runs `~/.local/bin/nsf check` inside the same container.

The containers reach astral.sh (uv), GitHub (uv's Python 3.12) and PyPI (the packages) over the network, as a
person's computer would. Durations are wall-clock seconds on this host and network; on a slower network the uv,
Python and package downloads (about 30 MB and 150 MB) take longer.

## Results

| Run | Image | Installer exit | Seconds | `nsf check` exit | What it shows |
|---|---|---|---|---|---|
| ubuntu | ubuntu:24.04 | 0 | 16 | 0 | a fresh core install, ready for its first question |
| debian | debian:12 | 0 | 15 | 0 | the same under Debian |
| resume | debian:12 | 130, then 0 | 16 (both runs) | 0 | Ctrl-C during the Python packages, then the same command again resumes and finishes |
| offline | ubuntu:24.04, `--network none` | 2 | 1 | not run | stops in Prepare with the network message; nothing installed |
| amd64 | ubuntu:24.04, `--platform linux/amd64` (qemu) | 2 | 14 | not run (no nsf) | uv crashes under this host's qemu; the installer stops with the reason |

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
  first answer  left out         no model is configured, so your Neuro agent answers extractively (from your own records and the sources found) until one is (nsf llm config --url URL)

NeuroSciFi is ready for its first question.

  NeuroSciFi is installed. To start it: ~/.local/bin/nsf start
    It opens the owner console in your browser: ask your Neuro agent a first question there.
    To add a phone: in the console's menu choose "Add a phone" and scan its two codes.
```

The Install stage of the Debian run, as printed:

```text
  uv              installing uv from https://astral.sh/uv/install.sh ... done: uv 0.13.14 (1 s)
  App folder      getting NeuroSciFi (onboarding-installer) from /src, the latest version only ... done (1 s)
  Python          downloading Python 3.12 and creating the environment (about 30 MB) ... done: Python 3.12.16 (4 s)
  Packages        installing NeuroSciFi's Python packages (a first install takes a few minutes) ... done (5 s)
  nsf             linked: ~/.local/bin/nsf
                  ~/.local/bin is not on your PATH yet. To type nsf in a new terminal, add it:
                    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.profile   (then open a new terminal)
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

### offline: `--network none`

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

### amd64 under qemu: not a result about x86 computers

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

`tests/test_install_script.py` (96 tests: 32 cases under `sh`, dash and busybox ash) drives the script with fake
`uname`, `nvidia-smi`, `docker`, `df`, `curl`, `uv` and app `nsf` commands and a tiny local repository: the
recommendation for a DGX Spark, a Linux computer with an NVIDIA GPU, Docker and 64 GiB, one without a GPU, Docker
closed to the account (the `usermod` fix), Docker without the GPU device (the CDI fix), low memory, low disk (refused
with the number), a Mac and Windows (exit 4, nothing changed), no network, huggingface.co unreachable, the `--check
--json` keys, `--dry-run` changing nothing, a full run, a re-run keeping an app folder with changes of yours and
fast-forwarding a clean one, Ctrl-C during the packages and the resume, a half-cloned folder, no terminal without
`--yes` (nothing asked, nothing changed, the command to run said), the GitHub archive when git is missing, `--source`,
the script inside a clone, an `nsf` of someone else's left alone, and a person at a terminal (a pty) answering no and
yes. `tests/test_check_cli.py` (9 tests) covers `nsf check`. shellcheck (`-s sh`, koalaman/shellcheck:stable) reports
nothing for `install.sh` and `validate_clean.sh`.

## Not tested

- **A Mac**: no Mac here. The script's macOS path is only the detection and the "not yet" message (exit 4), tested
  with a fake `uname` and `sysctl`; it has not run on macOS's own `/bin/sh` (bash 3.2).
- **The standard install's downloads** (about 75 GB of weights and images): not re-run. On this host the installer's
  `--check` recommends the standard install (output below); the standard path hands everything after the app folder
  to `nsf setup`, whose downloads are measured in docs/guide/INSTALL.md.
- **An x86_64 computer**: see the amd64 run above; CI's x86 runners run `tests/test_install_script.py` and
  `tests/test_check_cli.py`, not a clean install.
- **Fedora, Arch, Alpine and other distributions** as containers; busybox ash is tested only through the shims.
- **People**: no usability test with participants was possible (spec assumption A6).

`--check --json` on this host (the reference DGX Spark, the owner's account, with NeuroSciFi already set up):

```json
{"os":"linux","arch":"aarch64","machine":"dgx-spark","machine_label":"NVIDIA DGX Spark","memory_gib":122,"disk_free_gb":3706,"gpu":{"nvidia":true,"name":"NVIDIA GB10"},"docker":"usable","cdi":true,"python312":true,"uv":true,"git":true,"network":{"github":true,"huggingface":true,"pypi":true},"recommend":"standard","reasons":["the reference machine: every service is run and measured on it"],"fixes":[],"existing":{"app":false,"individual":true,"setup_record":true}}
```
