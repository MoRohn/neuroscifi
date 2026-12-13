# Speech synthesis on a Mac (package MS-22)

A beta, as the rest of the Mac: **Beta only on Mac Studio**. Built for the Mac Studio, not yet run on a real one, no
guarantee. Where it runs on Apple's GPU, some of its steps run on the processor, and its speed and its sound are not
measured against the Spark's. Nothing here claims equality with the DGX Spark (owner decision D10 is unsigned).

Run 49013269910 (head b4ed20e1, macOS 26 runner, processor): fetch, launchd start (ready after 21 s), V3 V4 V5 X1 X2 X5 pass, 28 of 28 sandbox controls, LAN address refused; the venv is 1.18 GB with 71 MB of CPython and the weights 335 MB. Record: `docs/platform/evidence/macos-tts/`.

Setup plans it with speech recognition: `nsf setup --with voice` fetches and starts both units of the `voice` service
(`stack/native_voice.py`, `stack/native_tts.py`), `nsf services status voice` shows both (its `units`), and the voice
is "ready" only when both answer. `nsf setup --core` never plans it. The workflow
(`.github/workflows/macos-tts.yml`) starts the server with `deploy/macos/voice/tts_ci.py` on the runner, as before.

## What runs

The same server, the same weights, the same voices and the same markup as on the Spark:

- **The server:** `deploy/voice/tts_server.py`, **imported, not edited**. `deploy/macos/voice/tts_native.py` loads its
  file by path and uses its `Engine`, `State`, `Handler`, `Server` and `VOICES` as they are: the same twelve voices, the
  same routes (`/health`, `/v1/voices`, `/v1/audio/speech`), the same limits (8 KiB body, 1 000 characters), the
  same Bearer key, the same misaki pronunciation markup, and the same refusal to say "ready" without espeak-ng's
  fallback. It adds only three things: it serves the socket on `127.0.0.1` its launcher hands over (the Spark's
  `main()` binds 0.0.0.0 inside a container), the device is the launcher's choice (`mps` or `cpu`), and `/health` carries `X-NSF-Loaded-Sha256`.
- **The weights:** the catalog's `kokoro-82m` (hexgrad/Kokoro-82M, revision f3ff3571, Apache-2.0): 14 files, each
  checked against its size and sha256 before the server starts. The digest of the checked lines is the contract's
  X5 header, so a changed file keeps it from starting.
- **The Python packages:** `deploy/macos/voice/tts/requirements.lock`, every package by sha256, made for macOS 15+ on
  arm64 from `requirements.in`. They are the Spark image's own versions (`deploy/voice/Dockerfile.tts` and
  `constraints.txt`: kokoro 0.9.4, misaki 0.9.4, spaCy 3.8.7 and its English model by the sha256 of its link,
  phonemizer-fork 3.3.2, espeakng-loader 0.2.4, numpy 2.2.6, transformers 5.22.1, and the rest; a test compares
  them one by one). PyTorch is 2.15.0 for macOS, which is **not** the Spark's version: the Spark has 2.14.0+cu130, a
  CUDA build with no Mac wheel. The Spark's image leaves out `spacy-curated-transformers`; so does the lock. The lock
  also leaves out `docopt`, which `num2words` lists for its command-line program only and which exists as source
  only (no wheel), so it cannot be installed by hash without running its build script.
- **Where it runs:** natively on the Mac, in a Python environment of its own (CPython 3.12.16 from uv, made with
  `uv pip sync --require-hashes`, as the memory server's), supervised by one launchd agent, `neuroscifi.tts`.

| Part | What it is |
|---|---|
| `deploy/macos/voice/tts_native.py` | The server's entry: the Spark's classes on 127.0.0.1. |
| `deploy/macos/voice/tts_launch.py` | The launcher run by the agent. Checks the catalog's files, starts the server under `deploy/macos/sandbox/tts.sb` and the memory watchdog of `deploy/macos/contain.py` (cap 6 GiB on Apple's GPU, 4 GiB on the processor: estimates, to be measured), writes its pid file, answers `metal` (does Apple's GPU work under the profile). Its pid file, signal passing and watchdog are `deploy/macos/memory/launch.py`'s, loaded by path. |
| `deploy/macos/sandbox/tts.sb` | The profile (below). |
| `src/neuroscifi/machine/darwin/tts.py` | Makes the venv, chooses the device, writes the launcher's settings and the agent, starts and stops it. |
| `deploy/macos/voice/tts_ci.py` | The same code as one command per step, for the macOS runner. |
| `deploy/macos/providers.json` (`kokoro-tts-cpu-mps`) | The provider's terms, its limits and its `installs`, the list `nsf uninstall` reads. |

## Where it listens, and why

**On 127.0.0.1:18432, directly, not behind the front** (`deploy/macos/front.py`).

- 18432 is the Spark's port (`deploy/voice/voice.env` `NSF_VOICE_TTS_PORT`, `voice/config.py`'s default `tts_url`), and
  the product's voice client and the contract probe already speak to it with the shared key at
  `~/.config/neuroscifi/voice/api_key`. Nothing in the client changes.
- The front exists to add what a runtime lacks: a key, `/v1/models`, `/metrics`. This server's API is NeuroSciFi's
  own, so it has all of them that its rows ask for (`/health`, `/v1/voices`, key, X5 header). A front would add a hop for
  every audio reply, and a `tts` kind in `front.py`, a file other packages share.
- The cost, named: a Unix socket behind the front would let the profile allow **no TCP at all** (`runtime.sb`). Here
  the profile (`tts.sb`) takes connections on its one port, but binds nothing (MS-26): launchd binds 127.0.0.1:18432
  (the agent's `Sockets` entry), the launcher takes the socket and hands it over (`--listen-fd`), `tts_native.py`
  checks it (a listening TCP socket on 127.0.0.1 or ::1 and the port) and serves it, and the profile denies every
  bind of an IP address, TCP or UDP (the probe's `bind-loopback`, `bind-wildcard`, `bind-other-port`, `listen-unbound`, `listen-unbound-v6`
  and `bind-udp` controls). The launcher's backstop stops the server if it ever listens elsewhere
  ([MACOS_FRONT_AND_SANDBOXES](MACOS_FRONT_AND_SANDBOXES.md)). The contract's **X1** also looks at the listener table.
  If the owner wants the stronger form, the move is a `tts` kind in the front and `runtime.sb`; the launcher and the
  rows stay.
- A request's whole head and body must arrive within 20 seconds (`REQUEST_SECONDS`), and its whole reply must be taken
  within 20 seconds once written (`REPLY_SECONDS`; a reply is a few megabytes of audio at most, which a client on
  loopback takes in well under a second), not only each read and each write: a client that sends or reads a byte at
  a time cannot hold one of the server's 16 slots longer than that (the time the server spends making the audio is
  apart).
- A Kokoro file that fails its check keeps the server from starting (`nsf services status voice` says why). The
  launcher then holds the port: each connection is closed at once, rather than wait in launchd's queue while
  launchd starts the launcher again for it every 10 s. Once the files change (`nsf services fetch voice --yes`) it
  checks them again by itself.

## The sandbox profile

`deploy/macos/sandbox/tts.sb` (deny by default, `system.sb` imported, allows only; parameters PROGRAM LAUNCH RUNTIME
VENV CODE NATIVE MODELS KEY_FILE CACHE PORT METAL):

- reads: the system's libraries, its runtime, its venv, its two code folders, the Kokoro folder, its key file, its cache;
- writes: its cache folder only (its home, temporary folder and spaCy and numba caches);
- maps code from its runtime, its venv and its cache folder (phonemizer copies `libespeak-ng` into the temporary folder
  before it loads it; `file-map-executable` on the cache folder is the price, the one profile that has it);
- network: one loopback port, no outbound connection, no name resolution, no other socket;
- no new process; the same closing denies as every profile (trust, preferences and notification services, other
  processes' arguments, the Data volume by its `/System` path);
- with METAL "1" (the launcher's `metal` check passed) the same **candidate** rules for Apple's GPU as `memory.sb`: the
  test compares the two blocks and allows no more. They are **unproven** on a Mac with a GPU (the runner has none),
  and `iokit-get-properties` is unfiltered, to be tightened on the first real Mac.

Negative controls (`deploy/macos/sandbox_probe.py run --profiles voice-tts`, on a trivial child, run on the macOS runner by `macos.yml`'s `sandboxes` job and by the workflow below): a write to the Kokoro
folder, to the home folder, a connection out to another loopback port, a public address, a decoy Unix socket, a name
lookup, a read elsewhere in the home folder, another service's key, the Data volume path, another process's arguments,
a fork, `/bin/sh`, a Unix socket of its own, another loopback port, and the Mach services of trust, preferences and
notifications, and the LAN address of its own port, must all fail. The same children without a sandbox must escape
every one of them (a Linux test: a control that cannot fail proves nothing).

## Apple's GPU, or the processor

`nsf` asks once per venv, through the launcher's `metal` command, whether one bfloat16 operation runs on Apple's GPU
outside the sandbox and under `tts.sb` with METAL "1". Both: the server runs on `mps`, with `PYTORCH_ENABLE_MPS_FALLBACK=1`
(the steps Apple's GPU lacks run on the processor, as the design says: the Mac's limit, shown in the provider's terms). One
or neither: it runs on the processor, and says which and why (`step` and `why` in the settings file). The owner's
`NSF_VOICE_TTS_DEVICE` (`mps` or `cpu`) chooses by name. It never moves to another provider on its own (D23).

## espeak-ng, without Homebrew

The Spark's server refuses to say "ready" without espeak-ng (`tts_server.require_fallback`): without it every unknown word
(names, new terms, domains) would be dropped from the speech. The Spark's image gets the library from the
`espeakng-loader` wheel. **The same wheel carries it for macOS**: `espeakng_loader-0.2.4-py3-none-macosx_11_0_arm64.whl`
(9.9 MB, on PyPI) holds `libespeak-ng.dylib` (arm64, linked only to `libSystem` and `libc++`) and `espeak-ng-data`, and its
sha256 is in the lock. So the answer to the design's D2 question is: **no Homebrew is needed, nothing is installed
outside the venv, and nothing is unpinned**. The words "cannot run here: needs Homebrew (D2)" are not used for this
provider; had the wheel not carried it, they would have been the provider's status, and it would have stayed off.

Unproven, a Mac only: that macOS lets Python load the copy of the library that phonemizer makes in the cache folder
(library validation, or the profile's `file-map-executable` rule). The server's own guard makes the failure loud: it
does not say ready, `/health` says why, and the launcher's log holds the message. The first run on the macOS runner is the
first evidence.

## What it puts on the Mac

The provider's `installs` list is the one source: the agent `~/Library/LaunchAgents/neuroscifi.tts.plist`, its log
`~/Library/Logs/neuroscifi/tts.log` (and `.log.1`), the venv `~/.local/share/neuroscifi/venvs/tts`, the cache
`~/Library/Caches/neuroscifi/tts`, the settings `~/.config/neuroscifi/voice/tts.mac.json`, the pid file, and the shared
key and the catalog's weights. `nsf uninstall` removes the agent (booted out by its exact label), the venv, cache, pid
and log at the default level; the settings and the key stay until `--everything`; the weights are the models folder's. About
240 MB to download and 1.3 GB on disk for the venv (estimates from the lock's wheel sizes, to be replaced by the runner's
`du`), and about 330 MB of weights.

## Evidence and what it does not show

`.github/workflows/macos-tts.yml` (every action pinned by commit) runs on a push to `mac-tts`: it fetches the files and
the packages, writes the settings and the agent, starts the agent **through launchctl**, waits for ready, and runs the
product's own probe for V3 (a sentence as 24 kHz mono 16-bit WAV), V4 (ready, and every voice listed), V5 (the pronunciation
markup is read, not spoken), X1 (loopback only), X2 (the key is required) and X5 (the files served are the catalog's), **on the
processor** (the runner has no GPU for Metal). Its record is in `docs/platform/evidence/macos-tts/`.

Only a real Mac Studio can show: Apple's GPU under `tts.sb`, how fast it speaks and how it sounds against the Spark's
(the real-time factor is in `/health`; nothing is compared), the memory it holds on each device, whether macOS 27 loads
espeak-ng the same way, and `lsof`'s view of another account's listener.

## Limits that stay as they are

- Not behind the front: the profile limits the port, not the address (above).
- Not unloaded while idle on a Mac yet: the idle policy reads containers.
- Not in `nsf setup` yet: see the top.
