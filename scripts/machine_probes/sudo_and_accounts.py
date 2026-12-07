"""Probe (DESTRUCTIVE: refuses off a GitHub-hosted macOS runner): is `sudo -n true` passwordless here, and can a
second local account be created and deleted (`sysadminctl -addUser` / `-deleteUser`, checked with `dscl`)? The
security negative controls of DESIGN.md §8 and the other destructive probes rest on both."""
from _common import emit, require_hosted_runner, run, second_account, tail

NAME = "sudo_and_accounts"


def main():
    require_hosted_runner(NAME)
    sudo = run(["sudo", "-n", "true"])
    facts = {"passwordless_sudo": sudo["returncode"] == 0}
    if not facts["passwordless_sudo"]:
        facts["sudo_error"] = tail(sudo)
    else:
        with second_account() as account:
            facts["second_account"] = account          # the end of the block completes it (deletion_confirmed)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
