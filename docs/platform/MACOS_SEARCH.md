# The search engine on a Mac (package MS-19)

A beta, like the rest of the Mac: **Beta only on Mac Studio**. It is built for the Mac Studio, has not yet run on a
real one, and comes with no guarantee. Nothing here claims equality with the DGX Spark (owner decision D10 is
unsigned).

**It turns on only once the control M7 passes on your Mac.** M7 checks that the search engine cannot reach your Mac's
own services (owner decision D1). Until then, and whenever M7 does not pass, `nsf services status search` says
"blocked" with a plain sentence, never "ready".

GitHub's macOS runner cannot start the virtual machine, because it has no nested virtualization. So the parts that
only a real Mac can show are unproven:
- the machine starting;
- the image pulled into it;
- the published port reaching the Mac;
- M7 passing.

You add it after the install with `nsf setup --with search`. `nsf setup --core` never plans it.

## What runs

| What | Where |
|---|---|
| The search engine | The SearXNG image the DGX Spark runs, pinned by its digest, started with the same container flags (`webcortex/providers/searxng.py`, `Container.run_args`, unchanged). These include the honest-User-Agent patch and its header check. It publishes on 127.0.0.1:8888, as on the Spark. |
| The container's runtime | A small Linux virtual machine on your Mac. It has 2 processors, 2 GB of memory, an 8 GB system disk and an 8 GB data disk; the disks are sparse files that grow as they fill. It uses Apple's Virtualization framework (VM type `vz`, macOS 13 or later). |
| The programs | Colima 0.10.3 runs the machine through Lima 2.2.1, under its own profile `nsf-search` and its own folders. The docker command 29.10.2 talks to the machine's Docker. |
| How it is started | One launchd agent, `neuroscifi.search-vm`, runs `deploy/macos/search/vm_launch.py`, which runs `colima start --foreground`. |
| Docker Desktop | If Docker Desktop is already installed, setup uses it, under Docker's licence. It is free for personal use and small businesses, and paid for larger ones. |

With Docker Desktop, M7 is expected to fail. Docker Desktop opens your Mac's own services to every container
(`host.docker.internal`), and NeuroSciFi cannot close that inside Docker Desktop. Search then stays blocked.
To use NeuroSciFi's own machine instead, run `NSF_SEARCH_RUNTIME=colima nsf setup --with search`. The choice is kept in
`~/.config/neuroscifi/search/mac.json`.

## The programs, without Homebrew

No Homebrew is used (owner decision D2), and there is no administrator step. Setup downloads three files from their
publishers into `~/.local/share/neuroscifi/runtimes/search`. It keeps a file only when its size and sha256 are the
pins in `deploy/macos/search/runtime.json`.

The download rules:
- Only HTTPS is used.
- Only the publishers' hosts are allowed, and the same holds for every redirect.
- Archives are unpacked with Python's `data` filter, so nothing lands outside the folder.

| Program | Version | sha256 | Size | Source of the hash |
|---|---|---|---|---|
| Colima (MIT) | 0.10.3 | `980ad8bf61a4ca370243f4cb41401a61276dcd2c2502bee7b9b86f9250169f34` | 15,656,320 | `colima-Darwin-arm64.sha256sum` of the release |
| Lima (Apache-2.0) | 2.2.1 | `9e9eacce88f37e185c346bad73aa6136f738d8cdf8c3bb23cd42b071824bc66e` | 38,328,082 | `SHA256SUMS` of the release |
| docker command (Apache-2.0) | 29.10.2 | `d014808f55a299eb8f61c8c13c47fc673bf8092a92ff87c48b33dc975fe895f6` | 10,342,428 | `docker-29.10.2.tgz.sha256` on download.docker.com |

Each hash was read from the publisher's checksum file. Each was then confirmed on 2026-12-12 by downloading the file
and computing its sha256.

Colima downloads the machine's disk the first time the machine starts:
- the file is colima-core v0.10.4's Ubuntu 24.04 image;
- it is 332,354,401 bytes;
- Colima checks it against the sha512 written into Colima 0.10.3 (also in `runtime.json`).

The search engine's image is about 395 MB, pulled into the machine. In all, setup downloads about 0.8 GB, and the
machine's disks may grow to 16 GB on your Mac.

Before the image is pulled, the machine is asked for its own free disk (`df` of `/var/lib/docker`). The Mac's free disk
is checked earlier, by setup.

## Its own folders: with NeuroSciFi's own machine, nothing of yours is touched

| Path | What |
|---|---|
| `~/.local/share/neuroscifi/vm` | `COLIMA_HOME`: the profile's `colima.yaml`, Lima's folder (`LIMA_HOME=…/vm/_lima`), the Docker client's settings (`DOCKER_CONFIG=…/vm/_docker`) and the machine's disks |
| `~/.local/share/neuroscifi/runtimes/search` | Colima, Lima and the docker command |
| `~/.config/neuroscifi/search/` | `mac.json` (which runtime) and `vm.json` (the launcher's settings) |
| `~/.local/state/neuroscifi/run/search-m7.json` | the last M7 report, readable by the owner only |
| `~/Library/LaunchAgents/neuroscifi.search-vm.plist`, `~/Library/Logs/neuroscifi/search-vm.log` | the agent and its log |

With NeuroSciFi's own machine (Colima), these are never read or changed:
- `~/.colima`, `~/.lima` and `~/.docker`;
- a Colima, Lima or Docker of your own;
- your docker context.

With Docker Desktop it is different, and said here:
- the docker command uses Docker Desktop's own settings in `~/.docker` (its socket `~/.docker/run/docker.sock`);
- the search engine's image (about 395 MB) is kept in Docker Desktop, and `nsf uninstall` leaves it there: remove it
  in Docker Desktop, or with `docker image rm` of the image named in `deploy/macos/search/loopback.py` (`IMAGE`).

Colima runs with `--activate=false --ssh-config=false --save-config=false`. The machine shares one folder with your
Mac, read-only: the search engine's settings (`~/.config/neuroscifi/searxng`). It gets no address on your network, and
no SSH agent is forwarded.

Lima keeps a download cache in `~/Library/Caches/lima`, and it cannot be moved. That cache may be shared with a Lima of
your own, so removal leaves it in place.

The machine's sockets must fit macOS's 103 bytes. With your home folder at `/Users/<name>`, a name of up to about 20
characters fits. A longer one is refused with that sentence.

## The control M7

The script is `deploy/macos/search/loopback.py`. It is the same code at setup, in `nsf services probe search`, after
each start of the machine, and in ACCEPTANCE_MAC AM-6.11 (`scripts/acceptance_mac/search_loopback.py`).

The control runs in three steps:
1. **Listeners on your Mac.** For the time of the control, each port of NeuroSciFi's loopback services has a listener
   on 127.0.0.1: 8811, 18431, 18432, 18441 and 18442, plus one port the system picks. A failed connection then proves
   that the path is closed, not that nothing listened.
2. **Connections from a throwaway container.** The control runs BEFORE the search engine starts, in a container of
   the same pinned image removed after it (`docker run --rm`), on Docker's default bridge with the search engine's
   own user, read-only root, dropped capabilities and limits, so the search engine itself never runs unchecked.
   Using SearXNG's own Python, it tries every port, and port 80 (the HTTP API of Lima's gateway), at the machine's
   gateway, at 192.168.5.1, .2, .3 and .254, at the default gateways of Colima's other network and Docker Desktop,
   and at every address of `host.lima.internal`, `host.docker.internal` and `gateway.docker.internal`.
   TCP port 53 of each gateway address is tried too, and only recorded (`dns` in the report): the firewall leaves
   name lookups open.
3. **The positive control.** The container must still reach a public host on port 443.

The verdicts:

| Verdict | When | What happens |
|---|---|---|
| pass | No connection reached your Mac, and the internet answered. | The search engine is started. |
| fail | Any connection reached your Mac. | It is not started (one left running is stopped); search is blocked. |
| cannot_check | The container could not be run, or the internet did not answer. | The same as a fail. |

The report records the machine's boot id, read from the machine itself (`colima ssh`; with Docker Desktop, from a
throwaway container, whose kernel is the machine's). A pass counts only until the machine starts again.

Docker never starts the search engine on its own on a Mac: after creating it with the Spark's flags, setup sets its
restart policy to "no". After each start of the machine, the launcher waits for Docker (every 5 s for 15 minutes,
then every minute, for as long as the machine runs), runs M7 in a throwaway container, and starts the search engine
only on a pass. Whatever else happens (another verdict, an error), it stops the search engine on the way out.

## The firewall inside the machine

The script is `deploy/macos/search/guard.sh`, provisioned as root at every start.

Colima's network is Lima's user-mode network. Its gateway, 192.168.5.2, is translated to your Mac's 127.0.0.1. Without
a rule, a container could open `http://192.168.5.2:18441` and reach a service that listens only on your Mac's loopback
address.

The guard adds one chain to the mangle table's `PREROUTING`, which a container's packets pass before routing. Applied
again, it builds the rules whole in a second chain (`NSF-SEARCH-A`, `NSF-SEARCH-B` in turn), makes `PREROUTING` jump to
it first, and only then removes the old one, so there is no moment without the rules. One apply runs at a time (a
lock in `/run`):

| Packets | Rule |
|---|---|
| The machine's own traffic | Untouched. |
| Name lookups (port 53) | Allowed to the machine's name servers. |
| Anything else from a container to the machine's network or its gateway | Dropped. |
| IPv6 from a container | Dropped. |

A systemd unit makes the guard a requirement of `docker.service`. If the rules cannot be made, Docker does not start:
it fails closed.

This is tested on Linux, in network namespaces built in the shape of Colima's machine (`tests/test_search_guard.py`):
- before the guard, the control fails;
- after it, the control passes;
- the machine's own traffic still works.

The stand-in uses the kernel's NAT where Lima uses gvisor. Lima's own gateway and Colima's DNS are therefore part of
AM-6.11 on the Mac.

## AM-6.11: what to record on the Mac

`scripts/acceptance_mac/search_loopback.py` writes one evidence file. Besides the control's report, it records:
- `mount` inside the machine: only `~/.config/neuroscifi/searxng` may be shared with the Mac, and read-only;
- whether Lima wrote outside `LIMA_HOME`: `~/.lima`, `~/.colima` and `~/Library/Caches/lima` before and after;
- TCP port 53 at the gateway (`dns` in the report): whether it answers, and whether what answers is Lima's own name
  server or a service on the Mac's loopback port 53. The latter would be a path the firewall leaves open (name lookups
  only), recorded as a finding;
- the firewall's rules (`guard.sh show`) and the programs' versions.

## Removal

`nsf uninstall` deletes the machine first, with NeuroSciFi's own colima: `colima delete --force --data` of every
profile in its own `COLIMA_HOME`, with only its own folders in the environment. It then removes the folders above,
including the disks and the programs.

The installer's sh fallback (`install.sh --uninstall`, `rm_vm`) does the same. A test holds its list equal to
`providers.json`'s `installs`.

A Colima, Lima or Docker of your own is never touched. Neither is `~/Library/Caches/lima`.

## Evidence, and what it does not show

`.github/workflows/macos-search.yml` runs on GitHub's macOS runner. There:
- it records `kern.hv_support`;
- it shows that `nsf services status search` is never "ready" and says the Linux virtual machine cannot start on this
  computer;
- it downloads and checks the three pinned programs and runs their `--version`;
- it runs the unit tests (`tests/test_macos_search.py`);
- it tries `colima start` for information only.

Run 49050848273 (head 1b39ef3b, macos-26 runner, "Apple M1 (Virtual)", macOS 26.7.3) passed:
- `kern.hv_support` was 0;
- `nsf services status search` said `cannot_run`: the Linux virtual machine cannot start on this computer;
- the three programs downloaded, matched their pins and answered `colima version v0.10.3`, `limactl version 2.2.1`
  and `Docker version 29.10.2`;
- 130 unit tests passed (6 skipped: the Linux-only network tests);
- `colima start` failed as expected ("error starting vm"), and `colima delete` of the profile then succeeded.

These are unmeasured or unshown:
- the machine starting on a real Mac;
- its memory and disk use;
- the first start's duration;
- M7 on a real Mac;
- the search results' quality against the Spark's.

## Limits that stay as they are

- The search engine is not unloaded while idle on a Mac yet, because the idle policy reads containers.
- With Docker Desktop, search stays blocked, because M7 is expected to fail there.
- A Mac that is itself a virtual machine cannot run it.
