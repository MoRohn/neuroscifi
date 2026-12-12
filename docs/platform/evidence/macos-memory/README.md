# Memory by meaning on GitHub's macOS runner

What `.github/workflows/macos-memory.yml` ("macos memory (informational)") recorded for package MS-20: memory by
meaning installed and run end to end on GitHub's hosted macOS runner. There is one folder per run that is kept, named
`<date>-<ImageVersion>`. Each folder holds the workflow's `memory-evidence` artifact as downloaded
(`gh run download <run id> -n macos-memory`), with two changes:

- the progress bars are removed from `memory.log`;
- the sandbox's log is reduced to `sandbox-refusals-summary.txt`, one line per refusal with its count.

The runner is a virtual Mac with 3 processors and 7 GB of memory, and it has no GPU for Metal. So the server runs at
the processor's step, and the Metal check says "cannot check". None of this is a Mac Studio, and none of it is
Apple's GPU.

## 2026-12-12, run 48996087504 (commit 705d9326, image macos26 20261207.0551.1, macOS 26.7.3)

What the run did:

1. `nsf services fetch memory --yes` downloaded the two models (2.4 GB, sha256-checked) and installed the pinned
   packages into their own venv (1008 MB on disk, bytecode included).
2. `nsf services start memory` wrote the two launchd agents and loaded them in the runner's login session.
   - The forwarder ran under `forward.sb` and the server under `memory.sb`, each under the memory watchdog.
   - The server loaded both models on the processor in 160 s.
   - `start.json` says ready, and the contract rows pass: M1, M2, M3, M4, M5, X1, X2, X4 and X5.
3. `nsf services probe memory`, run again afterwards, gave 15 of 15 checks passed (`contract.json`).
   - X1 passes through the Mac's listener table (lsof).
   - X5 passes through the server's `X-NSF-Loaded-Sha256`, the catalog's digest of the files the launcher checked.
4. The Metal check (`metal.json`) gave "cannot check": PyTorch 2.15.0 has mps built, and the GPU was not available
   either outside the sandbox or under `memory.sb`.
5. `nsf services stop memory` booted both agents out.

What the profile refused (`sandbox-refusals-summary.txt`) did not stop the server:

- preferences;
- LaunchServices;
- DiskArbitration;
- the virtual GPU's user client;
- one POSIX semaphore.

The first run (48994647478) is not kept. It found three faults, each fixed before this run:

- a launcher that had not written its pid file yet read as "failing";
- every start tried to write bytecode into the read-only venv;
- the Metal rule used the wrong operation name for macOS 26.
