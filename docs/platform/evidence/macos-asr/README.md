# Speech recognition on GitHub's macOS runner

What `.github/workflows/macos-asr.yml` ("macos asr (informational)") recorded for package MS-21: speech recognition
built and run end to end on GitHub's hosted macOS runner. One folder per kept run, named `<date>-<ImageVersion>`; each
holds the workflow's `macos-asr` artifact as downloaded (`gh run download <run id> -n macos-asr`), with the progress
output removed from `asr.log` and the sandbox's log reduced to `sandbox-refusals-summary.txt` (the refusals that name
the server).

The runner is a virtual Apple M1 with 3 processors and 7 GB of memory and has no GPU for Metal, so the server runs on
the processor (it is built without Metal in any case). The runner has the full Xcode installed, so the check for
Apple's Command Line Tools passed through `xcode-select -p` (`clt.txt`); a Mac with no tools at all is not shown here.
None of this is a Mac Studio.

## 2026-12-12, run 49013542691 (commit 25cfc194, image macos26 20261207.0551.1, macOS 26.7.3)

1. `nsf services fetch voice --yes` downloaded the weights (1,624,555,275 bytes, sha256-checked against the catalog),
   built whisper.cpp v1.9.6 from the pinned archive with the pinned CMake, and installed the program. `marker.txt`
   holds the pins it checked; `program-sha256.txt` the built program's sha256 (a build on another image gives another
   one; it is recorded, not pinned). The environment with the program is 149 MB on disk (`size.txt`).
2. `nsf services start voice` wrote the two launchd agents and loaded them; the server ran under `runtime.sb` and
   the front under `front.sb`. `start.json` says ready and the contract rows V1, V2, X1, X2, X4 and X5 pass
   (`contract-asr.json`; `contract-voice.json` is the whole voice report, where speech synthesis is "not run").
3. Word error rate on whisper.cpp's `samples/jfk.wav` (`wer.json`): 0.0 on the processor. The one recording is a
   smoke check that the model and the route work end to end; it is not a measure of accuracy and not a comparison
   with the Spark.
4. `nsf services stop voice` booted both agents out.

The server's refusals under the profile (`sandbox-refusals-summary.txt`) are metadata reads of `/`, `/home` and
`/private/tmp` and one preference file; it ran correctly with them refused.
