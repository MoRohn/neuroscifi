# Speech recognition on a Mac (package MS-21)

A beta, as the rest of the Mac: **Beta only on Mac Studio**. Built for the Mac Studio, not yet run on a real one, no
guarantee. It is speech recognition only (what your microphone says, as text); speech synthesis is a separate package.
It runs on the processor, not on Apple's GPU, and nothing here claims its speed or its accuracy equal to the DGX
Spark's (owner decision D10 is unsigned).

Add it with `nsf setup --with voice`. The installer's core install on a Mac never plans it.

## What runs

| Part | What it is |
|---|---|
| whisper.cpp v1.9.6 `whisper-server` | The speech recognition program (MIT). It listens on a Unix socket, not on a port, and it ignores the `model` field of a request (one model per server). |
| `deploy/macos/front.py` (kind `asr`) | NeuroSciFi's front, on 127.0.0.1:18431, the Spark's port. It supplies the key (X2), `/v1/models` naming `whisper-large-v3-turbo` (V2), `/metrics` (X4), the weights' digest in `/health` (X5) and the loopback bind (X1). It reaches the server by its socket only. |
| `deploy/macos/voice/asr_launch.py` | The launcher. It checks the weights file's size and sha256 against the catalog, then starts whisper-server under `deploy/macos/sandbox/runtime.sb` (no network at all, only its own socket) and the front under `front.sb`, each under the memory watchdog of `deploy/macos/contain.py`. |
| `src/neuroscifi/machine/darwin/asr.py` | Builds the program, writes the launcher's settings and the two launchd agents (`neuroscifi.asr`, `neuroscifi.asr-front`). |
| `src/neuroscifi/stack/native_voice.py` | Gives `nsf setup`, `nsf start`, `nsf services` and `nsf check` the shapes of the container path. After a bring-up it runs the speech recognition rows of the contract (V1, V2, X1, X2, X4, X5). |
| `deploy/macos/providers.json` (`whisper-cpp-asr`) | The provider's terms and its limits. `installs` lists every path it puts on the Mac. |

The route is the Spark's: whisper-server is started with `--inference-path /v1/audio/transcriptions`, so a request
sent as the voice client sends it (multipart: `model`, `language`, `temperature`, `response_format`, `file`) is
answered as `{"text": "..."}`. whisper-server decodes a WAV of any rate itself (the contract's row V1 sends 24 kHz).

## Built from source, and why

whisper.cpp publishes no macOS program. Its releases (checked 2026-12-12: tag b5907 and the three before it) hold an
Apple framework (a library with no server), Linux programs and Windows programs. So the program is built here, from the
source archive of the release tag, pinned by version and sha256 in `deploy/macos/voice/asr/source.json`. The archive
is GitHub's own `archive/refs/tags/v1.9.6.tar.gz` (10 064 959 bytes). Its sha256 is checked before anything is
unpacked, and the download is refused if it is redirected anywhere but GitHub over HTTPS. A source build is the
sounder choice: a prebuilt program from a third party would be a binary nobody here can reproduce, and the build uses
what the Mac already has.

GitHub makes this archive on request, so its bytes are stable only as long as GitHub's archiver is. If its sha256 ever
differs, the build stops and says so; the pin is then re-made by a reviewed edit of `source.json`, never by the program.

**Apple's Command Line Tools.** The build needs a compiler, which comes with Apple's Command Line Tools. Setup checks
for them first (`xcode-select -p`) and, where they are missing, says so plainly: run `xcode-select --install` (macOS
shows its own window and licence), then run the command again. Setup never installs them itself and never installs
Homebrew (owner decision D2 is open).

**CMake.** The Command Line Tools carry no CMake, and whisper.cpp builds with CMake. The program's own wheel from PyPI
(`cmake==4.5.1`, universal2, no dependencies) is pinned by sha256 in `deploy/macos/voice/asr/requirements.lock` and
installed with `uv pip sync --require-hashes` into the speech recognition's own Python environment, on uv's CPython
3.12.16. The environment also runs the front.

**The build.** `-DGGML_METAL=OFF` and `-DBUILD_SHARED_LIBS=OFF`: a program for the processor, one file, with Apple's
Accelerate framework for its matrix products. Only `whisper-server` is built (a few minutes, about 10 on the runner),
kept, and tried once (`whisper-server -h`); the source and the build folder are removed. The mark of what was built (the
source's sha256, the lock's sha256, the interpreter, the options) is kept, so a later run builds again only when a pin
changes.

## The weights

The Whisper large-v3-turbo file in whisper.cpp's format, `ggml-large-v3-turbo.bin` (16-bit, 1 624 555 275 bytes),
from `ggerganov/whisper.cpp` at revision `5359861c739e955e79d9a303bcbc70fb988958b1`, sha256
`1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69` (the catalog entry `whisper-large-v3-turbo-ggml`,
marked `"only": "macos"`: a container install never reads it, and the catalog entries of the Spark are unchanged).
Setup downloads it with the same downloader and checks as every other weights file.

**What is not shown.** The Spark serves OpenAI's `whisper-large-v3-turbo` from Hugging Face's safetensors files. The
file here is that model converted to whisper.cpp's format by whisper.cpp's own converter, run by its maintainer, not by
NeuroSciFi: no converter is pinned here, because none is run here; the pin is the result's sha256. That the two hold the
same weights is whisper.cpp's claim, not a check made here (it would need a tensor-by-tensor comparison). The limitation
the provider states is "speech recognition uses whisper.cpp with the same Whisper weights converted to its format".

**X5 on a Mac** means checked at start, as for memory by meaning: the launcher checks the file's size and sha256 against
the catalog before the server starts, and the front reports the catalog digest of the checked file. The catalog entry
carries `"served": "whisper-large-v3-turbo"`, the name the front lists, so V2 and X5 read the same name as on the
Spark; the contract's X5 compares the digest with the Mac's entry (`contract._provided_entries`), not the Spark's.

## What it puts on the Mac

Listed in `providers.json`, so `nsf uninstall` removes them by the same list: the two agents (`~/Library/LaunchAgents/
neuroscifi.asr.plist`, `neuroscifi.asr-front.plist`), their logs and older logs (`~/Library/Logs/neuroscifi/asr*.log`),
the Python environment with the program (`~/.local/share/neuroscifi/venvs/asr`), the cache and socket folders
(`~/Library/Caches/neuroscifi/asr`, `.../a`), their process numbers, the launcher's settings
(`~/.config/neuroscifi/voice/asr-mac.json`), the key (`~/.config/neuroscifi/voice/api_key`, shared with the Spark's
layout) and the weights. The default removal takes the app and keeps the settings, key and weights; removing everything
takes them too.

## Isolation

whisper-server runs under `runtime.sb`: no network of any kind (not even loopback), the only listener its own Unix
socket, reads its program, its weights folder and its cache folder only, writes its cache folder and its socket only,
starts nothing. The front runs under `front.sb`: it reads the key file and reaches the server's socket, nothing else.
Negative controls: `deploy/macos/sandbox_probe.py` runs the profile with the values the launcher gives it (profile
`asr`: RUNTIME and CODE the one folder of the program, LOGS the cache folder) and checks that every escape fails,
including a write into the weights folder and a listener on any TCP address. They run on GitHub's macOS runner
(`macos.yml`, job `sandboxes`).

The cache folder is guarded twice. The launcher refuses to start the server when the folder is a link, a file or
another account's, and makes it 0700. The profile grants what is inside the cache and log folders but not the folders
themselves, so the server cannot remove its cache folder and put a link to the home folder in its place (the probe's
`replace-cache` control). Before the front starts, a link or a file where the server's socket belongs is removed. The
build is told not to fetch anything (`FETCHCONTENT_FULLY_DISCONNECTED`, no KleidiAI, no fetched OpenMP).

## Evidence

Run on GitHub's macOS runner (a virtual Mac, macOS 26, three processors, no GPU for Metal), workflow
`.github/workflows/macos-asr.yml`, not on a Mac Studio. See `docs/platform/evidence/macos-asr/README.md` for the run, the
rows and the word error rate. One recording is no measure of accuracy.

## What only a real Mac Studio can show

- Speed: how fast whisper-server transcribes on the processor of a Mac Studio, and whether a build for Apple's GPU
  (Metal, or Core ML for the encoder) runs under a sandbox profile that opens the GPU. This package does not try.
- Accuracy against the Spark's: the converted file's output on speech, compared with the Spark's. None is measured.
- Whether the profile starts the program on macOS 27, which the runner does not have.
- Whether the first build works on a Mac whose Command Line Tools are another version.
- Whether macOS asks the person anything (a firewall dialog for a program that listens; the program listens on a
  socket, so none is expected).

## Limits that stay as they are

- It is not unloaded while idle on a Mac yet (the idle policy reads containers).
- Speech synthesis is another package; `nsf services probe voice` asks for both and says speech synthesis is not running.
- A Mac with less memory than the program needs gets the watchdog's kill and launchd's restart every 10 s: the cap
  (8 GiB of physical footprint) is a guess, not a measurement on a Mac.
