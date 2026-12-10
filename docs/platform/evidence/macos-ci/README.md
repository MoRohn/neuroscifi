# macOS CI evidence

What GitHub's hosted macOS runner says about the platform, recorded by the workflow
`.github/workflows/macos.yml` ("macos (informational)") and committed here so that every macOS adapter is built
against real macOS output, not memory. One file per collected run.

## The rule

After a nightly run of the workflow on `main` (or a run by hand), the maintainer:

1. downloads its artifacts: `gh run download <run id> -D <folder>`;
2. merges them: `python3 scripts/machine_probes/collect.py <folder> <out.json>` (it prints the file's name);
3. commits the result here as `<date>-<ImageVersion>.json`: the date of the run (UTC, `YYYY-MM-DD`) and the
   runner image's `ImageVersion`, both taken from the run's `machine.json`.

A file here is never edited by hand. A newer image gives a new file; the old one stays, because the image changes
weekly and a fact may change with it.

## What a file holds

- `image`, `machines`: `ImageOS`, `ImageVersion`, `sw_vers`, `uname -m`, the memory size and CPU name of every job
  of the run, and `python`, the `sys.version` of the interpreter its venv runs (`machine.json`); `images_differ` is
  true when the jobs of one run ran on different images. The first file (2026-12-05) has no `python` key.
- `probes`: one record per probe of `scripts/machine_probes/` (`run_all.py` runs them):
  `{"probe", "status": "ok" | "unsupported" | "refused", "facts", "commands", "date", "machine"}`. `unsupported`
  means the platform lacks the call; `refused` means a probe that changes the machine ran somewhere other than a
  GitHub-hosted macOS runner. `crashed` lists probes that raised or printed no valid record: their facts are absent,
  and the probe job of that run failed.
- `statuses`: each probe's status, for a quick look.

The probe `http_server_start` asks why the first HTTP server of a process took about 35 s on the runner. In a fresh
child process each, with a limit of 72 s, it times `socket.getfqdn("127.0.0.1")`, `socket.getfqdn()`, a
`ThreadingHTTPServer` and a plain `socketserver.TCPServer` on 127.0.0.1, twice each. It records milliseconds and
yes-or-no facts only (for example "the answer ends in .local"), never a name the lookups return. If `getfqdn` takes
the 35 s and the plain `TCPServer` does not, the slow step is the reverse name lookup that `HTTPServer.server_bind`
makes. `socket.getfqdn()` asks the network's name service for the computer's own name, so that case runs only on a
GitHub-hosted runner; anywhere else the record says it was not run, and no call looks the own name up. The other
three cases look up 127.0.0.1 only, as Python's own HTTP server does when it starts, and run everywhere.

The probes that change the machine (`_common.DESTRUCTIVE`: `sudo_and_accounts`, `listener_owner`,
`peer_credentials`, `launchd`, `bash32`) create and delete a throwaway account, use `sudo -n`, load a launchd agent
or run the deploy scripts. They refuse unless `GITHUB_ACTIONS=true`, `RUNNER_ENVIRONMENT=github-hosted`, the
system is macOS, the account is the hosted runner's and its home folder is `/Users/runner` (read from the account
database, not from `$HOME`), so running the folder on your own Mac creates nothing. A refusal names the conditions
that failed. The throwaway account's random password is on `sudo`'s command line for a few seconds, where other
local users could see it in `ps`; it is redacted in the record, and the runner is thrown away after the job.

A probe that passes its time limit (300 s) counts as a crash and turns the probe job red, on purpose: a fact that was
not recorded must not look recorded. It first gets SIGTERM. A probe that changes nothing simply stops. A probe that
changes the machine turns the SIGTERM into its cleanup (stopping its helpers, booting out its launchd job, deleting
the throwaway account and checking that it is gone) and ignores any further SIGTERM, so a second one cannot cut the
cleanup short. The workflow gives it 100 s for that (`--grace 100`; the longest cleanup, `listener_owner`'s, takes at
most 97 s); a probe still there after 100 s is killed (SIGKILL), whatever it was doing. With one probe stuck, the
probe step needs at most 1851 + 400 s, about 37.5 minutes, under its 38-minute limit.

## When the workflow runs

- Every push, any branch, `main` too: the probe job only. GitHub's free macOS machines are few: when every push to
  `main` also started the 13 suite jobs, GitHub cancelled some of them for lack of a machine, and the run ended
  "failure" for that alone.
- The nightly schedule (on `main`) and a run by hand (`workflow_dispatch`): the probe job and the test suite on macOS
  (the rows of `scripts/ci_shards.py tests`, 13 jobs, at most 4 at a time), then a summary job that writes passed,
  failed, errors and skipped per row and the failing test ids to the run's summary.
- The suite's evidence for one merge: the next nightly run, or at once by hand after the push:
  `gh workflow run macos.yml --ref main`.
- In a public repository GitHub disables a scheduled workflow after 60 days without activity in the repository; the
  nightly run then stops until someone enables it again (Actions tab).

Every run on `main` has its own concurrency group (its run id), so no run on `main` cancels another: a cancelled run
reads as not successful on its commit. A push to `main` starts one job, so overlapping push runs cost little and
every merge keeps its probe record. Two suite runs overlap only when a run by hand meets the nightly one; their jobs
then queue for the account's macOS runners (at most 5 macOS jobs at a time on the Free plan). On any other branch a
newer run cancels the older one.

How the suite runs, so that the runner's own noise does not count as a failure:

- The venv is made from the interpreter `actions/setup-python` installed (its `python-path` output), and
  `machine.json` records that interpreter's `sys.version`.
- Temporary folders are short and have the account's own group: a step makes `/tmp/n` (`chgrp "$(id -gn)"`), and the
  suite runs with `--basetemp=/tmp/n/b` and `TMPDIR=/tmp/n`. macOS accepts a local socket path of at most 103 bytes and
  the default folder left too little room. Seen: once the suite ran under `/tmp`, five tests that compare a mode or a
  group failed, and the set-group bit was gone. Our reading of the cause: on macOS a new entry takes the group of the
  folder it is made in, and `/tmp` has a group the account is not in. The probe `tmp_group` checks this reading and its
  record is the evidence. The answer is not in yet.
- The JUnit file carries the output of failing tests (pytest's `junit_logging=all` with
  `junit_log_passing_tests=False`, on the suite step's command line only). A test that fails in a fixture has no
  output element of its own: what it printed is inside its error text. The summary prints names and counts only,
  never that output.

`astral-sh/setup-uv` caches by default on hosted runners; a run restores caches only from its own branch or from
`main`, so a branch cannot change what `main` restores.

Runs from a branch that is not `main`: the repository has only `main` on GitHub and the lead pushes merges only, so a
builder's worktree branch never runs this workflow, and the first macOS evidence of any package arrives after its
merge. A run before the merge happens only if the lead pushes that branch: the push runs the probe job only, and
`gh workflow run macos.yml --ref <branch>` then runs the suite on it.

## Finding: the first HTTP server of a process waits 35 s for a name lookup

Measured by the probe `http_server_start` on GitHub's macOS runner, run 47928308980 (milliseconds, in a fresh process
each, the first call and the second):

| case | first call in a process | second |
|---|---|---|
| `socket.getfqdn("127.0.0.1")` | 35 007 ms | 0.3 ms |
| `ThreadingHTTPServer(("127.0.0.1", 0), ...)` | 35 007 ms | 0.4 ms |
| plain `socketserver.TCPServer` | 0.1 ms | 0.0 ms |

`http.server.HTTPServer.server_bind` calls `socket.getfqdn(host)` to fill `server_name`, and on that machine the
reverse lookup is slow once per process. It was cause R1 of the first suite run (17 failures: servers that "did not
start" within a test's limit). The product never reads `server_name` (only CGI handlers do), so its servers no longer
look a name up: they bind through `neuroscifi.localserver.NoLookupBind` (the Pocket bridge, the console, the fixture
web, the voice TTS wrapper), and the tests' own stub servers do the same through a session fixture in
`tests/conftest.py`. `tests/test_no_name_lookup.py` fails when a product server asks for a name again.

## Informational until the gate is switched on

The suite's test step carries `continue-on-error` at step level while `MACOS_SUITE_GATES` is `"0"`, so failures
are listed in the summary but do not turn the commit red. After the first all-green suite run on `main` the lead
sets `MACOS_SUITE_GATES: "1"` in the workflow. The workflow is not a required check (repository settings). The probe
job fails now, by design, when a probe crashes.

A hung test must not fail the job either, so the test step has its own `timeout-minutes` (80) below the job's (90).
GitHub's documentation does not say whether a step with `continue-on-error` that passes its own timeout lets the job
succeed. Confirm it on the first run on `main` where a step times out: look at that suite job's conclusion. If the
job failed anyway, replace the step's `timeout-minutes` with a time limit inside the command, so that the step ends
as an ordinary failure, which `continue-on-error` covers.
