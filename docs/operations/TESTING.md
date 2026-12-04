# Testing and what it does not cover

Run from the project root with the virtual environment active (`. .venv/bin/activate`). `bash scripts/check.sh` runs layers 1 to 4 and stops at the first failure.

## Layers

| # | Layer | Command | What it checks |
|---|---|---|---|
| 1 | Lint | `ruff check .` | Python syntax errors and undefined names (`E9`, `F`; ADR-004). |
| 2 | Python tests | `pytest -q --ignore=tests/e2e` | Compression and archives, the model and lab code, the Pocket store, the Pocket HTTP server over a real TLS handshake (skipped when OpenSSL is unavailable), the invitation file (`tests/test_pocket_invitation.py`), and the whole instance layer (`tests/instance`). |
| 3 | Node checks | `for f in tests/js/*.mjs; do node "$f"; done` | The shipped sensor controller, service worker, offline behavior and field model with synthetic media and time. |
| 4 | Numerical reproduction | `python scripts/reproduce.py` (or `nsf reproduce`) | Rebuilds the deterministic evidence and compares it with the supplied results to numerical tolerance. |
| 5 | Browser end to end | `bash scripts/e2e.sh` | Chromium (Playwright; first run needs `playwright install chromium`, or set `NSF_CHROMIUM=/usr/bin/chromium`) against an in-process bridge: prototype journey, field session and vault, evening review, offline cold open, phone and tablet layouts, keyboard focus, and axe-core accessibility with no serious or critical findings. `npm ci` installs axe-core the first time. Screenshots go to `test-results/`. |
| 6 | Acceptance | `nsf acceptance --all` *(available from 0.5.0)* | Simulated first-release milestones, labelled as simulated (ADR-014). |
| 7 | Unit syntax and hardening | `systemd-analyze verify --man=no deploy/systemd/*`; `bash -n deploy/install.sh`; `bash deploy/install.sh --dry-run --llm-user $USER` (the full stack; `--core` for the core alone) | The units parse and the installer script parses and prints its plan. Not run in CI. |

Focused runs: `pytest -q tests/test_pocket_invitation.py tests/test_mobile.py tests/test_mobile_http.py` for Pocket; `pytest -q tests/instance` for the instance.

**No thread is left behind.** Layer 2 fails at the end of the session when a thread of NeuroSciFi (a name starting with `nsf-`, a target defined in the package, or a method of an object of the package or of a server serving one of its handlers) is still alive, and names the test file that started it (`tests/thread_check.py`, used by `tests/conftest.py`). A test that starts a server closes it (`server_close()`), a voice hub (`close()`), or a bridge run in a thread (`main(started=...)`, then `server.shutdown()`). Leaked threads had gathered to 35 by the time a test forked six children, and a forked child inherits every lock such a thread holds; that test now starts its processes with the `spawn` method.

**The two-account install** is checked with real accounts by `scripts/two_account_check.py`, which `tests/test_deployment_accounts.py` runs: it needs `unshare --user --map-root-user --map-auto --mount` (unprivileged user namespaces with subordinate uids) and is skipped, with the reason, where the host forbids it.

`systemd-analyze verify` on a host without the venv reports that `/opt/neuroscifi/venv/bin/nsf` is not executable. To check the units cleanly, lay out a root with a stand-in file at that path and run `systemd-analyze verify --root=DIR --man=no /etc/systemd/system/neuroscifi-pocket.service ...`.

## Browser engines for the browser tests

`NSF_E2E_BROWSERS` chooses the engines of layer 5 (ADR-107): a comma-separated list of `chromium` and `webkit`, default
`chromium`. Each browser test runs once per listed engine, and its name ends with the engine, for example
`test_owner_journey[webkit]`. WebKit is Playwright's WebKit on Linux, run in a container, not Safari: report results
as "tested in Playwright WebKit".

```
bash scripts/e2e.sh                                    # Chromium only, as before
scripts/ui/webkit_runtime.sh start                     # WebKit: start the server first (docs/presence-project/WEBKIT_RUNTIME.md)
NSF_E2E_BROWSERS=webkit bash scripts/e2e.sh            # WebKit only
NSF_E2E_BROWSERS=chromium,webkit bash scripts/e2e.sh   # both
scripts/ui/webkit_runtime.sh stop                      # when done
```

On this workstation, start every run inside the memory cap: `.omc/bin/capped bash scripts/e2e.sh`.
`NSF_WEBKIT_WS` overrides the WebKit server's address (default: what `scripts/ui/webkit_runtime.sh endpoint` prints).
If WebKit is listed and no server answers, the run stops before any test with what was asked, what was tried and
the start command; it never skips WebKit and never uses Chromium instead. An unknown engine name stops the run the
same way. A test marked `chromium_only("reason")` is left out of the WebKit run and named, with its reason, at the
end of the run; a test marked `webkit_only("reason")` is left out of the Chromium run the same way.

**Limits of this WebKit.** Playwright's WebKit build stops answering when a page asks for its push subscription
(`PushManager.getSubscription()`), and Pocket asks on every load. In WebKit runs the `new_page` fixture therefore
makes that call answer "no subscription", and every run that lists WebKit says so at the end. The canary
`tests/e2e/test_webkit_limits.py` fails when a Playwright release fixes the build, and says to remove the stub.
A test that routes Pocket's requests opens its page with `new_page(routed=True)`, which blocks service workers in
WebKit only, because WebKit's routing does not see a worker-controlled page's requests. The container allows 4096
tasks: each open WebKit page costs about 40, and at the former 1024 a run failed at about the thirteenth open page. WebKit's first microphone grant fires `devicechange` for the devices it reveals;
Pocket goes on sensing when the devices are the same ones it noted at the grant, so the sound tests pass in WebKit.
A `<video>` outside the page does not start playing a camera stream within 8 s there; Pocket's light measurement
therefore attaches its video to the page, invisible, for the length of the measurement (since package 3C), and
`test_pocket.py` passes 13 of 13 in WebKit. Details and the per-test results:
`docs/presence-project/WEBKIT_RUNTIME.md`, "Limits of this WebKit".

## How CI runs

`.github/workflows/ci.yml`, on every push and pull request, Ubuntu with Python 3.12 and Node 22:

1. `plan`: asks `scripts/ci_shards.py` for the test jobs. That script is the one list of them.
2. `check`: ruff, the JavaScript checks and the reproduction (`bash scripts/check.sh` with `NSF_CHECK_NO_PYTEST=1`: layers 1, 3 and 4).
3. `tests`: layer 2 as jobs side by side, one per line of `python scripts/ci_shards.py`. Each job is one pytest run, or one slice of a run chosen with `NSF_TEST_SLICE` (`tests/ci_slices.py`): `2/3` is every third test file starting at the second, `2/3:tests` every third test.
4. `acceptance` (after `check`): `nsf acceptance --all --out acceptance.json`, uploaded as an artifact.
5. `e2e` (after `check`): installs Chromium with Playwright and runs `scripts/e2e.sh`, in two slices by test file; screenshots uploaded as artifacts.

Why the tests are split: on a runner they do not fit one job's 60 minutes (about 70 minutes on the reference host, about three times that on a runner; `tests/acceptance/test_mcs_final.py` alone needs about an hour there). `bash scripts/check.sh` is still the one command for a person, and it runs every test. `tests/test_ci_shards.py` fails when a test file is in no job or in two, and `tests/test_unique_test_names.py` when two test files share a name, which stops a one-command run at collection.

CI does not run layer 7.

## What is not covered

State this plainly when reporting results.

- **No handset has been tested.** The browser tests use headless Chromium with a fake microphone and camera. Real phone browsers, real sensors, iOS Safari behaviour, install-to-home-screen, and permission prompts are untested. The Android and iOS native collectors were not built or run on physical hardware.
- **Development host.** The release was built and tested on an NVIDIA DGX Spark: aarch64, 20 cores, GB10 GPU, 121 GB unified memory. It runs a general Arch-based distribution, not DGX OS, and has no camera or microphone attached.
- **What was measured on it:**
  - the CPU probe;
  - the GB10 CUDA probe (`nsf lab profile_device --device cuda`, with the `gpu` extra);
  - the compression bake-off;
  - host observe→decide latency, idle and under concurrent learning and checkpointing (acceptance `device_ownership`).

  The results are in `docs/quality/evidence/`.
- **Not measured: sensor-to-action latency with real sensors, dropped inputs from real capture, and energy per skill.** There are no capture devices or power meter (OPS-06 sensor part).
- **No GPU in the regular suites.** The instance, Pocket and console tests do not use the GPU. The CUDA path is a separate probe and is not part of `scripts/check.sh` or CI.
- **The deployment is unexercised.** `deploy/install.sh` has been syntax-checked and dry-run only. The units have passed `systemd-analyze verify` and a user-mode sandbox run of the CLI, but have not been started as system services. Namespace hardening (`ProtectSystem=strict`, `PrivateTmp`) has not run, nor TLS to a real phone, nor an encrypted volume, nor a power-loss recovery.
- **The acceptance scenarios are simulated.** They do not claim physical validation.
- **Not tested at all:** a trusted public certificate chain, VPN or LAN topology, backup tooling exclusions, and concurrent heavy load.
