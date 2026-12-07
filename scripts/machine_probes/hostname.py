"""Probe: what socket.gethostname() and `scutil --get LocalHostName` say, and how they relate (MS-29's host-name
lease). On a GitHub-hosted runner the values are recorded (they name a throwaway virtual machine); anywhere else only
their shape is, so a contributor's machine name never reaches an output. Safe: reads only."""
import re
import socket
import sys

from _common import emit, hosted_runner, run, tail

NAME = "hostname"


def _shape(value: str) -> dict:
    return {"length": len(value), "has_dot": "." in value, "ends_with_local": value.lower().endswith(".local"),
            "first_label_is_letters_digits_hyphens": bool(re.fullmatch(r"[A-Za-z0-9-]+", value.split(".")[0]))}


def main():
    show = hosted_runner()
    name = socket.gethostname()
    facts = {"values_recorded": show, "gethostname": {**_shape(name), **({"value": name} if show else {})}}
    if sys.platform != "darwin":
        facts["LocalHostName"] = f"not applicable on {sys.platform}: scutil is a macOS command"
    else:
        done = run(["scutil", "--get", "LocalHostName"])
        if done["returncode"] == 0:
            local = done["stdout"].strip()
            facts["LocalHostName"] = {**_shape(local), **({"value": local} if show else {})}
            facts["gethostname_is_LocalHostName_dot_local"] = name.lower() == f"{local}.local".lower()
            facts["gethostname_is_LocalHostName"] = name.lower() == local.lower()
        else:
            facts["LocalHostName"] = {"error": tail(done)}
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
