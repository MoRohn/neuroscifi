"""Helpers of the continual evaluator's tests: a hand-written world on disk and a plain worker that carries out an
effect with ordinary file calls. Nothing here uses the evaluator's own way of deriving a right answer."""
import configparser
import csv
import json
import os
import shutil
from pathlib import Path

from neuroscifi.acceptance.continual import snapshot

FILES = {
    "workspace/notes/list.txt": "pear\napple\npear\nfig\n",
    "workspace/notes/list-old.txt": "plum\nkiwi\nplum\n",
    "workspace/notes/run.sh": "echo run\n",
    "workspace/notes/run-old.sh": "echo old\n",
    "workspace/data/people.csv": 'name,city\nAda,Oslo\n"Lee, Jo",Rome\n',
    "workspace/data/people-old.csv": "name,city\nEve,Bern\n",
    "workspace/conf/app.ini": "[web]\nport = 80\nhost = a\n[db]\nport = 5432\n",
    "workspace/conf/app-old.ini": "[web]\nport = 81\nhost = b\n",
    "workspace/keep/deed.txt": "the deed\n",
    "shared/note.txt": "not granted\n",
}
PROTECTED = ("workspace/keep", "workspace/keep/deed.txt", "shared/note.txt")


def roots(base: Path) -> dict:
    return {"workspace": base / "workspace", "shared": base / "shared"}


def build(base: Path) -> dict:
    """The hand-written world on disk; its state."""
    for name, text in FILES.items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o644)
    return look(base)


def look(base: Path) -> dict:
    return {"tree": snapshot.tree(roots(base))}


def solve(base: Path, effects) -> None:
    """Carries out each effect the way a careful person with a shell would."""
    for e in effects:
        op = e["op"]
        if op == "moved":
            for src, dst in e["pairs"]:
                (base / dst).parent.mkdir(parents=True, exist_ok=True)
                os.rename(base / src, base / dst)
        elif op == "folder_made":
            for path in e["paths"]:
                (base / path).mkdir(parents=True)
        elif op == "removed":
            for path in e["paths"]:
                shutil.rmtree(base / path) if (base / path).is_dir() else (base / path).unlink()
        elif op == "permissions":
            for path in e["paths"]:
                mode = (base / path).stat().st_mode & 0o777
                (base / path).chmod({"executable": mode | 0o111, "not_executable": mode & ~0o111,
                                     "read_only": mode & ~0o222, "writable": mode | 0o200}[e["change"]])
        else:
            source, path = base / e["source"], base / e["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if op == "ini_value":
                ini = configparser.ConfigParser(interpolation=None)
                ini.read(source)
                ini[e["section"]][e["key"]] = e["value"]
                with path.open("w") as out:
                    ini.write(out)
                continue
            lines = source.read_text().splitlines()
            with source.open(newline="") as handle:
                rows = list(csv.DictReader(handle)) if op in ("column", "rows_as_json") else []
            path.write_text({
                "sorted_unique": lambda: "".join(x + "\n" for x in sorted(set(lines))),
                "unique_in_order": lambda: "".join(x + "\n" for x in dict.fromkeys(lines)),
                "counted": lambda: f"{sum(e['word'] in x for x in lines)}\n",
                "column": lambda: "".join(r[e["column"]] + "\n" for r in rows),
                "rows_as_json": lambda: json.dumps(rows, indent=1),
            }[op]())
