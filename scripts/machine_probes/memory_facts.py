"""Probe: what macOS says about memory: `sysctl -n hw.memsize vm.swapusage kern.memorystatus_vm_pressure_level`,
`vm_stat` parsed into page counts, and `memory_pressure -Q` (its free percentage) if present. A hosted runner's
figures say nothing about real pressure on a Mac Studio; they show the commands' shapes. Safe: reads only."""
import re
import shutil
import sys

from _common import emit, not_applicable, run, tail

NAME = "memory_facts"
SYSCTLS = ("hw.memsize", "vm.swapusage", "kern.memorystatus_vm_pressure_level")


def main():
    if sys.platform != "darwin":
        not_applicable(NAME, "sysctl hw.*, vm_stat and memory_pressure are macOS commands")
        return
    facts = {"sysctl": {}}
    for key in SYSCTLS:
        done = run(["sysctl", "-n", key])
        value = done["stdout"].strip()
        facts["sysctl"][key] = (int(value) if value.isdigit() else value) if done["returncode"] == 0 else \
            {"error": tail(done)}
    done = run(["vm_stat"])
    if done["returncode"] == 0:
        size = re.search(r"page size of (\d+) bytes", done["stdout"])
        facts["vm_stat"] = {"page_size": int(size.group(1)) if size else None,
                            "pages": {m.group(1).strip(): int(m.group(2))
                                      for m in re.finditer(r"^([^:\n]+):\s+(\d+)\.?$", done["stdout"], re.M)}}
    else:
        facts["vm_stat"] = {"error": tail(done)}
    if shutil.which("memory_pressure"):
        done = run(["memory_pressure", "-Q"])
        free = re.search(r"free percentage:\s*(\d+)%", done["stdout"])
        facts["memory_pressure_Q"] = {"returncode": done["returncode"],
                                      "free_percentage": int(free.group(1)) if free else None}
    else:
        facts["memory_pressure_Q"] = "not present"
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
