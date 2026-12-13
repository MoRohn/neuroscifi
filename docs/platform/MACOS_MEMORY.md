# Memory by meaning on a Mac (package MS-20)

A beta, as the rest of the Mac: **Beta only on Mac Studio**. Built for the Mac Studio, not yet run on a real one, no
guarantee. Where it runs on Apple's GPU, its scores are not yet measured against the Spark's. Nothing here claims equality with
the DGX Spark (owner decision D10 is unsigned).

## What runs

The same server and the same models as on the Spark:

- **The server:** `deploy/memory/server.py` (NeuroSciFi's own memory server).
- **The models:** the catalog's two safetensors models, Qwen3-Embedding-0.6B and Qwen3-Reranker-0.6B. The files are
  the same, so the X5 digest is the same.
- **The Python packages:** transformers 5.22.1, tokenizers 0.23.3 and safetensors 0.8.0, the Spark image's own
  versions. PyTorch is 2.15.0 for macOS, which is **not** the Spark's version: the Spark has 2.14.0+cu130, a CUDA
  build with no Mac wheel.
- **Where it runs:** natively on the Mac, not in a container.

| Part | What it is |
|---|---|
| `deploy/macos/memory/launch.py` | The launcher. It checks every model file's size and sha256 against the catalog, then starts `server.py` under `deploy/macos/sandbox/memory.sb` and the Spark's `forward.py` (unedited, through `forward_native.py`) under `forward.sb`, each under the memory watchdog of `deploy/macos/contain.py` and the listeners' backstop. The server gets no network but its two Unix sockets and an empty environment, and it is offline. The forwarder serves 127.0.0.1:18441 and :18442, byte for byte, on the sockets launchd binds and the launcher hands over (it binds nothing: MS-26), and never reads the key. |
| `deploy/macos/memory/requirements.lock` | The pinned packages, every one by sha256, for macOS 15+ on arm64. They are installed with `uv pip sync --require-hashes` (which also removes any package the lock does not name) into the memory server's own venv, made on uv's own CPython 3.12.16 (`uv venv --managed-python -p 3.12.16`: uv checks that build against the sha256 it ships with; no interpreter from the PATH). |
| `src/neuroscifi/machine/darwin/memory.py` | Installs the venv. Chooses the step of the ladder. Writes the launcher's settings and the two launchd agents (`neuroscifi.memory`, `neuroscifi.memory-ports`). |
| `src/neuroscifi/stack/native.py` | Gives `nsf setup`, `nsf start`, `nsf services` and `nsf check` the same shapes as the container path. After a bring-up it runs the contract rows (M1-M5, X1, X2, X4, X5). |
| `src/neuroscifi/machine/darwin/listeners.py` | Who listens on the two ports: `lsof`, this account's own listeners only. A key goes only to an address one of them would accept. This is the narrow part of MS-10 that memory by meaning needs. |
| `deploy/macos/providers.json` (`memory-server-mps`) | The provider's terms and its limits. `installs` lists every path it puts on the Mac. |

The changes to `server.py` are additive and inert on the Spark. They are:

- `--device mps`;
- the MPS cache release;
- `--attn`, `--dtype` and `--mps-memory-fraction`;
- `--batch-tokens` and `--batch-sequences`;
- `--embed-only`;
- `--loaded-digest`, which sets `X-NSF-Loaded-Sha256` on `/health`.

`run.sh` passes none of these options. The recorded library calls of the original on cuda and cpu are unchanged
(`tests/test_memory_server_devices.py`). Both the old and the new `Models` gave bitwise-identical embeddings and
scores on 21 texts in the Spark image (torch 2.14.0+cu130): on cuda, sha `5e27ddaa…`, and on cpu, sha `16135144…`.
The freeze entry is `tests/machine/spark/freeze.json`, by MS-20.

The two options a Mac may need were also checked on cpu in the Spark image, against the default (sdpa, float32):

| Option | Least cosine of the embeddings | Largest score difference | All values finite |
|---|---|---|---|
| `--attn eager` | 0.99999985 | 4.0e-6 | yes |
| `--dtype bfloat16` | 0.99868 | 0.0073 | yes |

Apple's GPU itself was not measured.

## The ladder

The step is chosen each time memory by meaning is brought up, from two facts:

- the Mac's memory (`sysctl hw.memsize`);
- whether Apple's GPU works under the profile. `launch.py metal` runs one bfloat16 operation, outside the sandbox
  and then under `memory.sb`; it asks again only after the venv changes.

`nsf services status memory` shows the step and the reason for it.

| Step | When | How it runs | Watchdog cap |
|---|---|---|---|
| `gpu` | GPU works, 64 GiB or more | Apple's GPU, bfloat16 | 8 GiB |
| `gpu-capped` | GPU works, 32 GiB or more (a 36 GB Mac Studio) | GPU memory capped at 5 GiB (`--mps-memory-fraction`, a share of Apple's recommended working set, taken as 75 % of the memory: to be measured on a Mac) | 6 GiB |
| `gpu-small` | GPU works, 24 GiB or more | capped at 4 GiB, passes of 2048 tokens and 8 texts | 6 GiB |
| `embed-only` | GPU works, 16 GiB or more | the embedding model alone, capped at 2.5 GiB: memory is found by meaning, and nothing unrelated is left out | 4 GiB |
| `cpu` | the GPU does not work under the profile (or cannot be checked), 16 GiB or more | the processor, float32 (slower) | 10 GiB |
| `lexical` | less than that, or the memory cannot be read | nothing runs: memory is ranked by its words | none |

The owner can choose a step with `NSF_MEMORY_MAC_STEP=<step>` in `deploy/memory/memory.env` or in the override,
`~/.config/neuroscifi/memory/memory.env`.

## Decisions

- **Opt-in, not in the default install.** Exactly when setup plans it on a Mac:
  - `nsf setup --with memory` plans it;
  - a plain `nsf setup` (without `--core`) plans it too, on its plan screen with its download, and nothing is
    downloaded or started before that screen's "Continue? [Y/n]" is answered yes (or `--yes` is given);
  - `nsf setup --core` never plans it, and the installer runs the core install on a Mac (`nsf setup --core`), so
    installing NeuroSciFi on a Mac does not add it; `install.sh` names `nsf setup --with memory` among its reasons.

  Why:
  - Apple's GPU has not run it on any Mac.
  - Whether Metal works under the sandbox profile is not known. The candidate rules (`METAL "1"`: the GPU driver's
    and IOSurface's user clients, and `com.apple.MTLCompilerService`) are not shown on a Mac with a GPU.
  - The public Mac row waits for the owner (D14).
  - It is about 2.6 GB to download.

  Once it has passed on a real Mac Studio, the recommendation is to add memory to the Mac's default install. That
  needs `install.sh` and setup to treat the services that cannot run on a Mac as left out, not as needing attention.
- **Its own venv** at `~/.local/share/neuroscifi/venvs/memory`, not the app's. Why:
  - PyTorch's size and pins stay out of the app.
  - The profile reads one folder of packages, not the app's.
  - An uninstall removes one folder.

  The venv is made on uv's own CPython 3.12.16 (`--managed-python`, checked by uv against the sha256 it ships
  with), and `uv pip sync` makes its packages exactly the lock's. It is marked with the lock's sha256 and that
  interpreter's version, so a changed lock or interpreter installs again.

## Fallback, documented only (not built)

llama.cpp's `llama-server` (MIT) would be the fallback: one pinned release binary, run twice (embedding and
reranking), each on a Unix socket under the same kind of profile, behind `deploy/macos/front.py`.

- Its weights would be our own BF16 GGUF conversions of the catalog's safetensors. These are new catalog entries, so
  X5 would name different files.
- The reranker's template would be rewritten to the string the client already builds.

It is built only if the primary path is shown impossible on a real Mac.

## What it puts on the Mac

The `installs` list of the provider is the data an uninstall reads. Every path is under the home folder:

| What | Path |
|---|---|
| The two launchd agents | `~/Library/LaunchAgents/neuroscifi.memory.plist`, `neuroscifi.memory-ports.plist` |
| Their logs | `~/Library/Logs/neuroscifi/memory.log`, `memory-ports.log` (and `.log.1`) |
| The venv | `~/.local/share/neuroscifi/venvs/memory` |
| The cache folder (the only folder the server may write) | `~/Library/Caches/neuroscifi/memory` |
| The sockets' folder | `~/Library/Caches/neuroscifi/m` |
| The launcher's settings | `~/.config/neuroscifi/memory/mac.json` |
| The pid files | `~/.local/state/neuroscifi/run/neuroscifi.memory.pid`, `neuroscifi.memory-ports.pid` |
| The key | `~/.config/neuroscifi/memory/api_key` (shared with the Spark's layout) |
| The models | `~/.local/share/neuroscifi/models/qwen3-{embedding,reranker}-0.6b` |

## Evidence

On GitHub's macOS runner, run 48996087504 on 2026-12-12 ([its files](evidence/macos-memory/README.md)):

| What | Result |
|---|---|
| The runner | A virtual M1: 3 processors, 7 GB, macOS 26.7.3, no GPU for Metal |
| The download | `nsf services fetch memory --yes`: 2.4 GB of models. The venv holds 1008 MB, bytecode included |
| The start | `nsf services start memory` through launchd, at the processor's step. Ready after 160 s of loading |
| The contract rows | M1-M5, X1, X2, X4 and X5 pass (15 of 15 checks) |
| Apple's GPU under the profile | "cannot check" |

After the security review, run 49000695975 on 2026-12-12 (commit 3672b2f8, the same runner image) with the venv on
uv's CPython 3.12.16 and its packages made exactly the lock's:

| What | Result |
|---|---|
| On disk | The venv holds 1001 MB, bytecode included; uv's CPython 3.12.16 holds 71 MB (25 MB to download) |
| The start | Through launchd at the processor's step. The models loaded in 80 s |
| The contract rows | M1-M5, X1, X2, X4 and X5 pass (15 of 15 checks) |
| Apple's GPU under the profile | "cannot check" |
| The sandbox log | The forwarder tried writing the interpreter's bytecode and was refused (it now runs with `-B`) |

## What only a real Mac Studio can measure

- Whether Apple's GPU works under `memory.sb`. GitHub's runner has no GPU for Metal: its check says "cannot check".
- The scores on Apple's GPU against the Spark's (M5's thresholds, and the 98 % paraphrase figure).
- The memory each step really holds. This covers the footprint the watchdog reads, whether 5 GiB is enough at
  `gpu-capped` on 36 GB, and the 75 % working-set figure.
- How long a lookup takes, and the warm-up.
- launchd in a real login session.
- What `lsof` shows of another account's listener.
- Which IOKit properties Metal reads. `memory.sb` allows `iokit-get-properties` unfiltered when `METAL` is "1":
  **unproven**, because no Mac with a GPU has run the profile, and to be tightened on the first real Mac to the GPU's
  and IOSurface's classes (AGXAccelerator, IOSurfaceRoot and the like) or to the properties named in its sandbox
  log. Reading properties opens nothing and writes nothing; a tightened rule that is too narrow shows as "refused
  under the profile", and the server then runs on the processor.

## Limits that stay as they are

- **The listener check on a Mac fails closed.** `lsof` shows only this account's processes, so the key is sent
  only to an address one of them listens on; anything the check cannot read, or any error in it, keeps the key.
- **IPv6-only sockets (left to MS-10).** The check counts this account's listener on `::` as taking a connection to
  127.0.0.1, which is true of a dual-stack socket (`IPV6_V6ONLY` off, the macOS default). Whether to tell an IPv6-only
  one apart (lsof does not show the option) is MS-10's decision. The forwarder serves sockets launchd binds on
  127.0.0.1, so memory by meaning does not rely on it.
- **X5 on a Mac means "checked at start".** The launcher checks every file's size and sha256 against the catalog
  before the server starts, and refuses a file that does not match; the header `X-NSF-Loaded-Sha256` then names the
  catalog digest of the files it checked. It is not a hash of what the server holds in memory.
- **The Metal check outside the profile** runs with a fresh temporary folder as its home, removed afterwards, never
  the cache folder the server may write. **The interpreter's folder** (read whole by both profiles) is refused when
  it is `/`, the home folder, or a folder holding the key, the settings or the cache.
