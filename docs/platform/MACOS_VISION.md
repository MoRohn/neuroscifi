# The vision model on a Mac (package mac-vision)

A beta, as the rest of the Mac: **Beta only on Mac Studio**. Built for the Mac Studio, not yet run on a real one, no
guarantee. It is the same model as the DGX Spark's, Holo-3.1-9B, with its language part as an 8-bit file (Q8_0) and its
image part as a 16-bit file (F16), served by llama.cpp instead of the Spark's 16-bit weights on vLLM. Where it points
on a screen, its speed and its memory use on a Mac are not measured, and nothing here claims them equal to the Spark's
(owner decision D10 is unsigned).

Add it with `nsf setup --with vision`, on a Mac with **at least 36 GiB of memory** (decision MV1, proposed with this
package for the owner to confirm, see below: a Mac with less gets no vision model, and `nsf setup` and `nsf services
status vision` say so with the Mac's own figure). The installer's core install on a Mac never plans it. Before
anything is fetched, setup says what it will take:

| | |
|---|---|
| Download | about 18.8 GB of H Company's own weights (the Spark's files), about 123 MB for the build, about 150 MB for the conversion's environment |
| Disk at the peak | about 32 GB: the weights and the two files made from them side by side, the conversion's environment and the build; setup checks the free disk first and stops if it is short |
| Disk after | about 10.4 GB (the two files) and the program; the weights and the conversion's environment are deleted |
| Time | about 30 to 60 minutes, an estimate (not measured on a Mac), most of it the download and the build |

It also needs Apple's Command Line Tools (a compiler): setup checks and, where they are missing, says to run
`xcode-select --install`. It never installs Homebrew.

## What runs

| Part | What it is |
|---|---|
| llama.cpp v1.1.1 `llama-server` with its multimodal library | The model server (MIT), built on the Mac from the local model's pinned source with the same options, in an environment of its own (`~/.local/share/neuroscifi/venvs/vision`: the vision model does not need the local model installed). It loads the language file and the image part (`--mmproj`), listens on a Unix socket, not on a port, renders Holo's own chat template (read from the file) with its jinja engine and holds a JSON schema with its grammar. |
| `deploy/macos/front.py` (kind `vision`) | NeuroSciFi's front, on 127.0.0.1:8826, the Spark's vision port. It binds nothing: launchd binds 127.0.0.1:8826 (the `neuroscifi.vision-front` agent's Sockets entry), the launcher hands the socket over, and `front.sb` allows no TCP bind (MS-26, as the local model's front); a launcher that refuses to start holds the socket closed. It checks the key, answers `/v1/models`, `/metrics` and `/health` (with the digest of both files' checked lines), relays `/v1/chat/completions` only, and reaches the server by its socket only. It holds what the Spark's vLLM holds and llama-server has no setting for: at most 2 images a request (the Spark's `NSF_VISION_MM_LIMIT`), and no video or audio part (the Spark's video limit is 0). A content part is text or an image inside the request (a `data:image/...;base64,` URL in strict base64); an image named by an address, which llama-server would fetch, is refused too. Each image is measured before llama-server decodes it (which it does whole, with no limit of its own): a PNG, the only format the product's client sends, of at most 4 194 304 pixels and 16 MiB, the limits that client keeps, whose pixel data inflates to no more than its size allows (the front inflates it in 1 MiB pieces, counted and dropped; a 1 MB file declaring 1 x 1 pixel could otherwise make llama-server inflate a GiB); any other format is refused. The request is read strictly (UTF-8, one JSON object, no NaN, nesting Python can follow; anything else is refused) and what llama-server receives is the checked request written again in ASCII (every other character as its `\u` escape), never the bytes that came in, so a body llama-server would read otherwise than the front cannot carry anything past the checks; an escaped surrogate with no other half is refused. What reading requests costs is capped together: each is charged 5 times its body before it is read, then 9 times if it holds a character outside ASCII, 10 times if one above U+FFFF (raw or escaped: Python then holds every string with it in 4 bytes a character), and 80 bytes for each structural character (`,` `:` `[` `{`), before it is parsed (all measured, the body included: up to 9.75 times its size for text, up to 27 times for a body of tiny objects), within 480 MiB at once: the largest request whatever its characters, or two in ASCII. A request that could never fit is answered 413, one that must wait 503. With the replies and the process itself the front stays at about 548 MiB at worst, under its watchdog's 640 MiB. The local model's front has the same rule, within 160 MiB (about 228 MiB at worst, under its 256 MiB). It passes vLLM's `structured_outputs: {"json": SCHEMA}`, which the product sends with a grounding request and llama-server ignores, as llama-server's own `json_schema`, so the answer is held to the schema while it decodes; any other kind of structured output is refused rather than dropped. |
| `deploy/macos/model/llama_cpp_launch.py` (service `vision`) | The local model's launcher, given the vision model's settings: before each start it checks both files' size and sha256 (10.4 GB), then starts llama-server under `deploy/macos/sandbox/model.sb` (the one folder holding both files, its socket, its cache) and the front under `front.sb`, each under the memory watchdog of `deploy/macos/contain.py` (the server's cap: 20 GiB, an estimate). A file that differs keeps the server from starting, with the reason in `nsf services status vision`. |
| `src/neuroscifi/machine/darwin/vision.py` | Builds the program, makes both files, writes the launcher's settings and the two launchd agents (`neuroscifi.vision`, `neuroscifi.vision-front`). |
| `src/neuroscifi/stack/native_vision.py` | Gives `nsf setup`, `nsf services` and `nsf check` the shapes of the container path; after a bring-up it runs the vision model's checks (below). |
| `deploy/macos/providers.json` (`llama-cpp-vision`) | The provider's terms and limits; `installs` lists every path it puts on the Mac. |

**What llama-server is asked.** The Spark's settings, read from `deploy/vision/vision.env` and your
`~/.config/neuroscifi/inference/vision.env`: the port, the key's folder, the KV cache, the images per request and the
image sizes. The Spark's figures (1.61 GB of KV cache, 8192 tokens a request, 4 requests) give 4 requests at once, each
with its own 8192 tokens (`-c 32768 -np 4 --no-kv-unified`): llama-server keeps its KV cache in 16 bits, 32 768 bytes a
token for this model (its 8 full-attention layers; the other 24 layers keep a small fixed state per request instead).
The Spark's image sizes (`NSF_VISION_MM_KWARGS`: at least 65 536 and at most 4 194 304 pixels) become llama-server's
`--image-min-tokens 64 --image-max-tokens 4096` (one image token is 32 x 32 pixels: 16-pixel patches merged 2 x 2).
Every layer meant for Apple's GPU (`-ngl 999`), no automatic resizing (`-fit off`), no prompt cache beyond the
requests' own (`-cram 0`), no built-in chat app, no `/slots`, `--offline`, no `--media-path` (no image is read from a
file). Its own key option is not used: the front checks the key, and the socket is in a folder only your account can
enter. Its served name is `holo-3.1-9b-q8_0` (the Mac's own file, not the Spark's `holo-3.1-9b`), and setup points the
vision provider's settings at it.

**Apple's GPU, or the processor.** As the local model's: the build has Metal on, and whether Apple's GPU works under
`model.sb` has not been seen. If it does not, put `NSF_LLAMA_METAL=0` in `~/.config/neuroscifi/inference/vision.env`:
the program is built again without Metal and runs on the processor (much slower: see the Linux run below).

**Running, not on demand.** On the Spark the vision model is started by the step that needs it and stopped by the idle
policy once idle (`resources/idle.py`, which starts and stops containers). On a Mac it runs while its launchd agents are
loaded: setup starts it, it starts again at your next login, and `nsf services stop vision` stops it until then. The idle
policy leaves it alone there (`idle.contained`), the nervous system's vision level says "stopped, nsf services start
vision" when it is not running, and `nsf start` names it without starting it. While it runs it holds an estimated
14 GB of memory (not measured).

## Built from source

The local model's pinned source, `deploy/macos/model/source.json` (llama.cpp's archive of the tag `v1.1.1`, 40 268 788
bytes, sha256 `fc070bab744397dba8bff7caf1b14346ff6305418da6a456ac5b74e293e4ed7b`), its CMake lock and its options,
unchanged: the multimodal library (`libmtmd`) is part of `llama-server` in that build. See
[the local model](MACOS_MODEL.md#built-from-source).

## Does llama.cpp support Holo-3.1-9B?

Yes, at the pinned v1.1.1, for both parts. Holo-3.1-9B's `config.json` names `Qwen3_5ForConditionalGeneration`
(`model_type` `qwen3_5`; a language part of 32 layers, gated delta-net layers with a full-attention layer every fourth,
and a vision encoder of 27 blocks, 16-pixel patches merged 2 x 2, no deepstack layers). In llama.cpp's source tree:

- `conversion/qwen.py:756` registers `Qwen3_5ForConditionalGeneration` for the language part (`Qwen3_5TextModel`,
  architecture `qwen35`, `src/llama-arch.cpp:45`); `conversion/__init__.py:306` maps it to that module.
- `conversion/qwen3vl.py:24` registers it for the image part (`Qwen3VLVisionModel`, projector type `qwen3vl`);
  `conversion/__init__.py:459` maps it for `--mmproj`.
- Holo has no multi-token-prediction head (its 760 tensors: 426 of the language part, 333 of the image part, the
  output head). The converter asserts one is there unless `--no-mtp` is given (`conversion/qwen.py:333`), so the
  language part's recipe carries `--no-mtp` (`args` in the catalog entry); the image part's carries `--mmproj`.
- `tools/mtmd/mtmd-model.cpp:658-686` loads the `qwen3vl` projector with the Hugging Face processor's own resize
  (bicubic, Python's rounding) and image token limits of 8 to 4096, which `--image-min-tokens` and
  `--image-max-tokens` replace.
- llama-server's chat endpoint reads `json_schema` and `response_format` (`tools/server/server-common.cpp:1520-1545`)
  and `chat_template_kwargs`, but not vLLM's `structured_outputs`: hence the front's renaming.

Run on the reference Linux machine (aarch64, 2026-12-13) with the pinned converter environment
(`deploy/macos/model/convert/requirements-linux.lock`) on the Spark's own files:

| | |
|---|---|
| `--outtype q8_0 --no-mtp` | `holo-3.1-9b-q8_0.gguf`, 9 527 499 776 bytes, sha256 `7288f66f5d163de1bc268f631e45e8f80ae63ac24b78d1cad846105ccc6941f9`, 37 s |
| `--outtype f16 --mmproj` | `mmproj-holo-3.1-9b-f16.gguf`, 918 166 624 bytes, sha256 `dc0d0d6f253c071ba59f3cbc656be7954edaf4602e52848d54c81dab545f31c3`, 3 s |

These are evidence of what the converter makes, **not a pin** (owner decision D3's default: the catalog pins no
reference conversion until one is reviewed). llama-server of the same source, built for that machine's processor,
loaded both, answered on its Unix socket and took screenshots.

**Where it points, on that machine's processor (not a Mac).** The first 24 targets of the vision probe's grounding set (lane N4v, the set the Spark's Holo answered on 2026-12-10: two desktop pages at 1280 x 800 and 1920 x 1080 and one phone page at 412 x 915, sent as they are, not enlarged), each sent with the vision level's own prompt and schema (`json_schema`): **23 of 24** points inside the target; the Spark's 16-bit model on vLLM placed 22 of the same 24. The points differ from the Spark's by a few thousandths of the screen (one of 24 identical), as other weights and another image path would. 24 targets measure nothing about quality: most of the probe's phones, small targets and dialogs, where the Spark misses most, were not among them. On the processor a 1280 x 800 screenshot took 52 s and a 1920 x 1080 one 165 s (1180 and 2219 prompt tokens; the Spark: about 1.2 s); a Mac's speed is unknown. The server's peak memory there was 19.5 GB (VmHWM), with llama.cpp's repacked copy of the 8-bit weights for that processor.

## The two files, made here (owner decision D3)

No third party's GGUF file is downloaded. The Mac downloads H Company's own weights of `Hcompany/Holo-3.1-9B` at
revision `bcd6a36af9f100f57cba28e2bf6481ac3feedf33` (the catalog entry `holo-3.1-9b`, the Spark's own: 13 files,
18 842 763 653 bytes, each pinned by size and sha256), reads every file again against its pin, converts them twice
with llama.cpp's own converter in the local model's conversion environment (`deploy/macos/model/convert/
requirements.lock`, every wheel pinned by sha256; `env -i`, `python -E -s`, offline), and checks both files made.
One conversion runs at a time. The environment and the weights are deleted once both files are checked; when either
differs, neither is kept and nothing is recorded.

The catalog entries `holo-3.1-9b-q8_0` and `holo-3.1-9b-mmproj-f16` pin the converter's version, the source archive,
the environment and the recipe (`outtype`, `args`), and no file hash: the first conversion on a Mac records each file's
size and sha256 (`~/.config/neuroscifi/inference/<entry>.conversion.json`, kept with your settings when NeuroSciFi is
removed), and every later conversion on that Mac must give the same files or they are not used. Both files live in one
folder (`~/.local/share/neuroscifi/models/holo-3.1-9b-gguf`), the one folder the server's sandbox profile may read.

- **Tensor identity to an independent conversion: not checked.** Nothing shows that a Mac's conversion gives the bytes
  another machine's would. The tiny model below shows the converter gives the same bytes on Linux and on GitHub's Mac
  for the same architecture; that is evidence, not proof, for the real files.

## Its checks (VM1-VM4)

The service contract (`docs/platform/SERVICE_CONTRACTS.md`) has no rows for the vision model, so after a bring-up
`stack/native_vision.py` runs four of its own against the front, and setup reports them:

- **VM1** the front lists the served name with the key and refuses a request without it (401).
- **VM2** one screenshot (1280 x 800) and the grounding schema, sent by the product's own client
  (`inference/gateway.py` `look`, as the nervous system's vision level sends it): the answer is a point the vision level
  reads, `x` and `y` whole numbers from 0 to 1000.
- **VM3** three images in one request, or a video part, are refused (400) before llama-server.
- **VM4** `/health` names the two files served (the digest of their checked lines).

A row that does not pass holds the step back ("needs attention"). `nsf services probe` still has no rows for it.

## Memory: why 36 GiB (MV1)

The vision model's own estimate, not measured on a Mac: the two files (10.4 GB), the KV cache of 4 requests of 8192
tokens (1 GiB) and the fixed state of its 24 delta-net layers (about 0.2 GiB), and work buffers for an image of up to
4096 tokens: **about 14 GB while it runs**; the watchdog's cap is 20 GiB. On the reference Linux machine's processor
the same server held 19.5 GB at its peak (see above): there llama.cpp keeps a second, repacked copy of the 8-bit weights for the
processor, which Apple's GPU does not need, so that figure (18.6 GiB, under the cap) is the processor path's, not the GPU's.

36 GiB is the smallest Mac Studio. There the vision model's estimated 14 GB is under 40 % of the memory, which leaves
room for macOS, the core install and the other services a Mac can add (memory by meaning's cap is 8 GiB, speech
recognition's 8 and synthesis' 6; they hold less). On a Mac with 24 GiB or less it would take more than half of the
memory alone, and macOS keeps Apple's GPU to a share of it. The number is a proposal of this package, labelled MV1
(as D6 is the local model's); the owner confirms it or sets another.

**With the local model.** The local model needs 96 GiB (D6) and holds an estimated 47 GB (its cap is 60 GiB). Both on
a 96 GiB Mac: an estimated 61 GB together, within the memory but tight beside macOS and the other services, and their
watchdog caps (80 GiB together) would not both fit with everything else; not measured. 128 GiB or more is where both
are expected to sit side by side with room to spare.

## The tiny model

GitHub's macOS runner has 7 GB of memory and no GPU for Metal, so the real files never run there.
`scripts/weights/make_tiny_qwen35vl.py` makes a model of the same architecture (`Qwen3_5ForConditionalGeneration`:
4 language layers, three delta-net and one full-attention with its output gate, interleaved multimodal rotary
positions; a vision encoder of 2 blocks with the real patch, merge and position-embedding sizes), with **random
weights** from a fixed seed and Holo's **real** tokenizer, chat template and image settings (each file checked against
the catalog's sha256), then converts it with the same pinned converter and the catalog's two recipes. Both files'
sha256 are pinned (`scripts/weights/tiny_qwen35vl.json`: made on Linux aarch64 twice, the same bytes); the macOS runner
must make the same bytes.

`.github/workflows/macos-vision.yml` (informational; `ci.yml` is the gate) then builds llama-server with Metal
(compiled, not run) and without (run), makes the tiny files there, starts them through the launcher, the sandbox
profiles and launchd exactly as setup would, and runs VM1-VM4 (`scripts/macos_vision_tiny.py`). Random weights write
noise, but under the schema's grammar the answer is still a point. The same rows passed against a Linux build of the
same llama-server behind the same front on the reference machine (2026-12-13).

On GitHub's macOS runner (macos-26, Apple M1 virtual machine with 7 GB, run 49105759019 of `macos-vision.yml`, 2026-12-13): both builds succeeded, the tiny files came out with the pinned sha256 (the same bytes as on Linux), `nsf services status vision` on that 7 GB Mac said the vision model is off under MV1, and llama-server under `model.sb` on the processor with its image part, behind the front under `front.sb`, both started by launchd, passed VM1-VM4. Apple's GPU was not there, so the Metal build was compiled, not run.

## Removing it

`nsf uninstall` (and the installer's own removal when `nsf` does not run) stops and removes both agents, the build
environment with the program (`~/.local/share/neuroscifi/venvs/vision`), the conversion's environment if a conversion
stopped half-way (`venvs/vision-convert`), the cache and socket folders (`~/Library/Caches/neuroscifi/vision`, `.../v`),
the logs and the process-number files. **The weights are removed at the default level**, as every other model's are
(the two files, and a download left by a conversion that did not finish: both under `~/.local/share/neuroscifi/models`).
Kept unless you remove everything: your settings, the key (`vision_api_key`) and this Mac's records of its first
conversions (`~/.config/neuroscifi/inference`).

## What is not known yet

- Whether it runs on a real Mac Studio at all, and on Apple's GPU under `model.sb`.
- Where it points on a screen against the Spark (the 8-bit language part, llama.cpp's image path), its speed, its
  memory use (14 GB and the 20 GiB cap are estimates) and how long the conversions take on a Mac.
- The reference conversions' hashes (D3): not produced; tensor identity to an independent conversion: not checked.
- It is not started on demand and not stopped while idle on a Mac (the idle policy reads containers).
- MV1 (36 GiB) waits for the owner.
