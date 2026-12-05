"""Merges one macOS workflow run's probe outputs and machine.json files into one evidence file.

    gh run download <run id> -D <folder>
    python3 scripts/machine_probes/collect.py <folder> <out.json>

The maintainer commits the result as docs/platform/evidence/macos-ci/<date>-<ImageVersion>.json (that folder's
README); this prints that name. <folder> holds the run's artifacts: macos-probes/ (probe-out/*.json, run_all.json,
machine.json) and one macos-suite-<row>/ per suite job (machine.json beside its JUnit file). Standard library only."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from _common import RECORD_KEYS


def collect(folder: Path) -> dict:
    probes, machines, crashed, only_safe = {}, {}, [], None
    for path in sorted(folder.rglob("*.json")):
        data = json.loads(path.read_text())
        if path.name == "machine.json":
            machines[path.parent.relative_to(folder).as_posix()] = data
        elif path.name == "run_all.json":
            crashed += data.get("crashed", [])
            only_safe = data.get("only_safe")
        elif isinstance(data, dict) and set(data) == RECORD_KEYS:
            probes[data["probe"]] = data
    first = next(iter(machines.values()), {})
    date = (first.get("date") or datetime.now(timezone.utc).isoformat())[:10]
    image = {key: first.get(key) for key in ("ImageOS", "ImageVersion")}
    return {
        "name": f"{date}-{image['ImageVersion'] or 'unknown-image'}.json",
        "date": date,
        "image": image,
        "machines": machines,
        "images_differ": len({m.get("ImageVersion") for m in machines.values()}) > 1,
        "probes": probes,
        "statuses": {name: record["status"] for name, record in sorted(probes.items())},
        "crashed": sorted(set(crashed)),
        "only_safe": only_safe,
    }


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        sys.exit("usage: collect.py <folder of downloaded artifacts> <out.json>")
    evidence = collect(Path(argv[0]))
    Path(argv[1]).write_text(json.dumps(evidence, indent=1, sort_keys=True) + "\n")
    print(f"wrote {argv[1]}: {len(evidence['probes'])} probe(s), {len(evidence['machines'])} machine record(s); "
          f"commit it as docs/platform/evidence/macos-ci/{evidence['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
