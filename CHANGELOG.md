# Changelog

What changed between releases, newest first. What NeuroSciFi can do today, with one status word per capability, is
[docs/CAPABILITIES.md](docs/CAPABILITIES.md): it is the status register, and a claim here that it does not back is a
mistake.

## 1.0.0rc1 (unreleased)

Since 0.7.0 the one connectome grew in every area of the register: cognition (one executive that decides whether to
act, observe, ask or defer; the local model choosing the kind of research), memory and knowledge (memory by meaning,
claims verified across independent sources, governed forgetting through every derived record), continuous development
(the recursive learning cycle, MCS and Sleep, all off or experimental with no gain shown yet), the artificial nervous
system (grants, one authority check for every action, the closed loop with read-back verification), perception and
interaction (files, terminal command families, a browser of its own, Android phones, a local vision model, voice),
procedural intelligence (skills, trials, reflexes), distributed embodiment (Pocket families, signed research nodes),
the Presence entity and the one ask box on every device, and observability and governance (traces, the evidence guard,
health checks). Getting it gained the guided page Get NeuroSF, the downloads for Linux and the Mac beta, the
one-command installer and `nsf check`, and removal. Each of these has its status, and its limits, in the register.

The release binding and the version:

- `release/QUALIFIED.json` names the qualified commit and the sha256 of its source archive; it holds nulls until the
  release decision. `scripts/release/qualify.py <commit>` writes it, `--check` makes the archive again and compares,
  and `--asset DIR` writes the release asset. The sha256 is of the uncompressed `git archive` tar, which is the same
  bytes for a commit on every git; the gzip around it is not.
- The site's build stamps the installer from `release/QUALIFIED.json`. With a commit named, the installer fetches that
  commit by its id and checks `git rev-parse HEAD`; without git it downloads the archive of the release
  `source-<commit>` and checks its sha256 before anything is unpacked or installed; an install on `main` is moved to
  the qualified commit on the next run, and one with changes of yours is kept. `--ref` installs what it names and says
  "not the qualified build". With nulls it gets `main` as before and says "a development build". An archive install's
  marker holds the commit, not `main`.
- `INSTALLER_VERSION` is stamped by the build (the first 12 hex digits of the installer's sha256) instead of a
  hand-edited date; the zips stay byte-reproducible and are dated by the day of qualification (1980-01-01 before it).
- The installer's GitHub release also carries `install.sh` and `SHA256SUMS`; the qualified commit's archive gets a
  release of its own, `source-<commit>`, which is not counted as a download of the installer.
- `pages.yml` starts when `ci` completes for a push to `main` and publishes nothing from a commit `ci` has not passed
  (and nothing when the qualified commit has not passed it); the scheduled refresh of the downloads count stays.
  Unverified until a push.
- `nsf --version` prints the version and the installed commit ("unknown commit" when neither a checkout nor an archive
  marker names one); the setup record keeps the version and commit of the app that last ran `nsf setup`.
- The version is `1.0.0rc1`, written once in `src/neuroscifi/__init__.py`; `pyproject.toml` reads it from there. The
  web and inference User-Agents name 1.0 (derived), and so does the open-webSearch patch script, which an existing
  patched open-webSearch install needs again (`npm ci`, then `npm run patch-ua`).
- Fixes: the operations runbook's link to the README's install section; the site's structured data names Linux and
  macOS (beta, Apple silicon); the guided page's terminal commands use the address the site is built for; the README
  says that `NeuroSciFi_Prototype.zip` carries the vendored TufaZip code with its MIT licence and notice.
