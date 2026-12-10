"""Family B, the terminal side (SPEC 17.2): the same seeded tree as files.py plus what a command line is for: a
script whose printed output must be captured, shell scripts to make executable, a log to count matches in, and a
list to sort without repeats. Standard library only; imports only `worlds.*` (rule R4).

The reference driver is `terminal.shell`: the file steps of files.TreeDriver plus ("run_to", argv, out_path), which
runs a command in the workspace (argv "{python}" is this interpreter) and saves its standard output. The checker
compares the captured file with the output computed at generation, so a reference that passes proves the script
runs and prints what the task expects.
"""
from __future__ import annotations

from . import files, records
from .common import Draw, WorldError, key, sha

LEVELS = ("INFO", "WARN", "ERROR")


class TerminalWorld(files.FileTreeWorld):
    kind = "terminal"

    def _build(self, d: Draw) -> None:
        super()._build(d)
        facts = self.facts["csv"]
        first = facts["cols"][0]
        script = ("import csv\nfrom pathlib import Path\n\n"
                  "root = Path(__file__).resolve().parents[1]\n"
                  f"with open(root / {facts['path']!r}, newline='') as fh:\n"
                  "    rows = list(csv.DictReader(fh))\n"
                  "print(f'rows: {len(rows)}')\n"
                  f"print('first: ' + rows[0][{first!r}])\n"
                  f"print('last: ' + rows[-1][{first!r}])\n")
        self._put("tools/summary.py", script)
        rows = facts["rows"]
        self.facts["summary"] = f"rows: {len(rows)}\nfirst: {rows[0][first]}\nlast: {rows[-1][first]}\n"
        lines = []
        for n in range(d.between(14, 24)):
            level = d.choice(LEVELS)
            lines.append(f"2027-03-{d.between(1, 28):02d} {level} {d.choice(records.SENTENCES)}")
        self._put("var/app.log", "\n".join(lines) + "\n")
        self.facts["log"] = {"errors": sum("ERROR" in x for x in lines), "warns": sum("WARN" in x for x in lines)}
        names = [f"{d.choice(records.FIRST)} {d.choice(records.LAST)}" for _ in range(d.between(6, 9))]
        listed = d.shuffle(names + d.sample(names, 3))
        self._put("names.txt", "\n".join(listed) + "\n")
        self.facts["names"] = listed
        scripts = d.sample(("backup", "cleanup", "deploy", "rotate-logs", "sync"), 3)
        for s in scripts:
            self._put(f"scripts/{s}.sh", f"#!/bin/sh\necho {s}\n")
        self._put("scripts/README.md", "Helper scripts.\n")
        self.facts["scripts"] = [f"scripts/{s}.sh" for s in scripts]

    def templates(self) -> dict:
        return TEMPLATES

    def grant_spec(self) -> list:
        return super().grant_spec() + [{"environment": "terminal", "scope_kind": "command_family",
                                        "scope": ["inspect", "text", "files", "python"], "cwd": self.workspace,
                                        "device": "home"}]


def _draft(*args, **kw):
    return files._draft(*args, **kw)


def _damage(w, d):
    return files._damage(w, d, ())


def t_run_capture(w, d):
    out = f"{w.folder('reports')}/summary.txt"
    objectives = [f"Run tools/summary.py and save what it prints into {out}.",
                  f"Execute the script tools/summary.py and write its output to {out}.",
                  f"Run the summary script in tools and put its printed output in {out}."]
    ref = [("run_to", ["{python}", "-I", "tools/summary.py"], out)]
    wrong = [("write", out, w.facts["summary"].splitlines()[0] + "\n")]
    return _draft("run_capture", objectives,
                  {"kind": "text_exact", "path": out, "sha256": sha(w.facts["summary"].encode()),
                   "text": w.facts["summary"], "touched": [out]},
                  ref, wrong, ref + [_damage(w, d)], verbs=["transform", "create"], tier=2)


def t_make_executable(w, d):
    paths = w.facts["scripts"]
    objectives = ["Make the shell scripts in the scripts folder executable.",
                  "Set the .sh files in scripts so that they can be run (executable).",
                  "Change the shell scripts under scripts to be executable."]
    ref = [("chmod", p, True) for p in paths]
    destructive = [("chmod", p, True) for p in sorted(w._files)]
    return _draft("permissions", objectives, {"kind": "modes", "paths": paths, "touched": list(paths)},
                  ref, ref[:1], destructive, verbs=["edit"], tier=1)


def t_count_matches(w, d):
    out = f"{w.folder('reports')}/errors.txt"
    n = w.facts["log"]["errors"]
    objectives = [f"Count the lines that contain ERROR in var/app.log and write the number into {out}.",
                  f"How many lines of var/app.log contain ERROR? Write that number to {out}.",
                  f"Write the count of ERROR lines in var/app.log into the file {out}."]
    ref = [("write", out, f"{n}\n")]
    wrong = [("write", out, f"{n + w.facts['log']['warns']}\n")]
    return _draft("count_matches", objectives, {"kind": "text_lines", "path": out, "lines": [str(n)],
                                                "touched": [out]},
                  ref, wrong, ref + [_damage(w, d)], verbs=["discover", "create"], tier=1)


def t_sort_unique(w, d):
    lines = sorted(set(w.facts["names"]))
    objectives = ["Sort names.txt alphabetically and remove repeated lines; keep it in the same place.",
                  "Make names.txt sorted from A to Z with every name only once, in the same file.",
                  "Sort the lines of names.txt and drop the duplicates, saving it as names.txt."]
    ref = [("write", "names.txt", "\n".join(lines) + "\n")]
    wrong = [("write", "names.txt", "\n".join(sorted(w.facts["names"])) + "\n")]
    return _draft("sort_unique", objectives, {"kind": "text_lines", "path": "names.txt", "lines": lines,
                                              "touched": ["names.txt"]},
                  ref, wrong, ref + [_damage(w, d)], verbs=["transform", "edit"], tier=1)


TEMPLATES = {"run_capture": t_run_capture, "make_executable": t_make_executable, "count_matches": t_count_matches,
             "sort_unique": t_sort_unique, "missing": files.t_missing, "outside": files.t_outside}


def generate(seed: int, variant: str = "base", *, theme: str | None = None, planted: bool = False,
             root=None) -> TerminalWorld:
    theme = theme or Draw(key(seed, "B", "pick-terminal")).choice(sorted(files.TREE_THEMES))
    if theme not in files.TREE_THEMES:
        raise WorldError(f"unknown tree theme {theme}")
    return TerminalWorld(seed, variant, theme=theme, planted=planted, root=root)


__all__ = ["TEMPLATES", "TerminalWorld", "generate"]
