"""Probe (DESTRUCTIVE: it runs the deploy scripts, so it refuses off a GitHub-hosted macOS runner): does stock macOS's
/bin/bash (3.2) read and run deploy/*/run.sh? `/bin/bash --version`; `/bin/bash -n` on every run.sh; `run.sh print`
under /bin/bash with a fake `docker` first on PATH (bash32.sh does the work; this turns its lines into the record).
Worst case 240 s (the script's limit)."""
from _common import emit, require_hosted_runner, run, tail

NAME = "bash32"


def main():
    require_hosted_runner(NAME)
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    done = run(["/bin/bash", "scripts/machine_probes/bash32.sh"], timeout=240, cwd=root)
    facts = {"exit_status": done["returncode"], "syntax": {}, "print": {}}
    for line in done["stdout"].splitlines():
        kind, *fields = line.split("\t")
        if kind == "refused":
            emit(NAME, "refused", {"reason": fields[0] if fields else ""})
            return
        if kind == "bash_version" and fields:
            facts["bash_version"] = fields[0]
        elif kind == "syntax" and len(fields) >= 2:
            facts["syntax"][fields[0]] = {"exit_status": int(fields[1]), "error": (fields[2:] or [""])[0]}
        elif kind == "print" and len(fields) >= 4:
            facts["print"][fields[0]] = {"exit_status": int(fields[1]), "stdout_lines": int(fields[2]),
                                         "fake_docker_calls": int(fields[3]), "error": (fields[4:] or [""])[0]}
    if done["returncode"] != 0:
        facts["error"] = tail(done)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
