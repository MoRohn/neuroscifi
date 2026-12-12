"""Probe (DESTRUCTIVE: refuses off a GitHub-hosted macOS runner): how launchd treats a user agent with
KeepAlive = {SuccessfulExit = false}. A trivial agent is bootstrapped in gui/<uid> (falling back to user/<uid>) three
times: its program exits 0; exits 1 on its first two starts; or waits and is killed with SIGKILL. For each, when it
was started again (seconds after the first start, as this probe saw its log grow) and what `launchctl print` says
(runs, last exit code). The agent is booted out at the end of each case, always. Each agent's plist is the one
NeuroSciFi's launchd adapter renders (neuroscifi.machine.darwin.launchd, MS-17), and the three are checked by
`plutil -lint` first. Worst case 235 s: the lint 10, then per case two bootstraps, a print and a bootout of at most
10 s each, plus the watch (15, 40, 45)."""
from _common import emit, require_hosted_runner, run, tail

NAME = "launchd"
LABEL = "com.neuroscifi.probe.launchd"
AGENT = """#!/bin/sh
# $1: the log (one line per start: the pid); $2: the case
n=$(wc -l < "$1" | tr -d ' ')
echo "$$" >> "$1"
case "$2" in
  exit0) exit 0 ;;
  exit1) [ "$n" -ge 2 ] && exit 0; exit 1 ;;
  sigkill) [ "$n" -ge 1 ] && exit 0; exec sleep 300 ;;
esac
"""
WATCH_SECONDS = {"exit0": 15, "exit1": 40, "sigkill": 30}


def main():
    require_hosted_runner(NAME)
    import os
    import re
    import shutil
    import signal
    import tempfile
    import time
    from neuroscifi.machine.darwin.launchd import Launchd

    uid = os.getuid()
    adapter = Launchd(uid=uid)
    folder = tempfile.mkdtemp(prefix="nsf-launchd-")
    agent = os.path.join(folder, "agent.sh")
    with open(agent, "w") as handle:
        handle.write(AGENT)
    os.chmod(agent, 0o755)

    def starts(log):
        with open(log) as handle:
            return [line.strip() for line in handle if line.strip()]

    def one_case(case):
        label = f"{LABEL}.{case}"               # one label per case: a bootout and a new bootstrap never collide
        log = os.path.join(folder, f"{case}.log")
        plist = os.path.join(folder, f"{case}.plist")
        out, domain = {}, None
        for candidate in (f"gui/{uid}", f"user/{uid}"):
            done = run(["launchctl", "bootstrap", candidate, plist], timeout=10)
            if done["returncode"] == 0:
                domain = candidate
                break
            out[f"bootstrap_{candidate.split('/')[0]}_error"] = tail(done)
        out["domain"] = domain.split("/")[0] if domain else None
        if domain is None:
            return out
        try:
            begin, seen, times, killed = time.monotonic(), 0, [], False
            while time.monotonic() - begin < WATCH_SECONDS[case] + (15 if case == "sigkill" else 0):
                lines = starts(log)
                for _ in lines[seen:]:
                    times.append(round(time.monotonic() - begin, 2))
                seen = len(lines)
                if case == "sigkill" and not killed and lines and lines[0].isdigit():
                    killed = True
                    try:
                        os.kill(int(lines[0]), signal.SIGKILL)
                        out["killed_at_seconds"] = round(time.monotonic() - begin - times[0], 2)
                    except OSError as e:
                        out["kill_error"] = type(e).__name__
                time.sleep(0.1)
            out["first_start_after_bootstrap_seconds"] = times[0] if times else None
            out["starts_at_seconds"] = [round(t - times[0], 2) for t in times] if times else []
            out["started_again"] = len(times) > 1
            shown = run(["launchctl", "print", f"{domain}/{label}"], timeout=10)["stdout"]
            for key in ("runs", "last exit code", "last terminating signal"):
                found = re.search(rf"^\s*{key} = (.+)$", shown, re.M)
                out[f"launchctl_print_{key.replace(' ', '_')}"] = found.group(1).strip()[:80] if found else None
        finally:
            run(["launchctl", "bootout", f"{domain}/{label}"], timeout=10)
        return out

    def render(case):
        """The adapter's agent for this case (its own label; output to /dev/null, not the person's log folder)."""
        log = os.path.join(folder, f"{case}.log")
        open(log, "w").close()
        rendered = adapter.plist(f"probe.launchd.{case}", ["/bin/sh", agent, log, case])
        rendered.update(Label=f"{LABEL}.{case}", StandardOutPath="/dev/null", StandardErrorPath="/dev/null")
        with open(os.path.join(folder, f"{case}.plist"), "wb") as handle:
            handle.write(adapter.render(rendered))
        return rendered

    try:
        agents = {case: render(case) for case in WATCH_SECONDS}
        lint = run(["plutil", "-lint", *(os.path.join(folder, f"{case}.plist") for case in WATCH_SECONDS)],
                   timeout=10)
        facts = {"KeepAlive": agents["exit0"]["KeepAlive"], "ThrottleInterval": agents["exit0"]["ThrottleInterval"],
                 "rendered_by": "neuroscifi.machine.darwin.launchd", "plutil_lint_ok": lint["returncode"] == 0,
                 "cases": {case: one_case(case) for case in WATCH_SECONDS}}
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
