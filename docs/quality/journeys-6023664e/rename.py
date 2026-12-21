"""From the repository root, in the test environment on Spark. Only disposable file grants."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

from neuroscifi import cli
from neuroscifi.inference import config, context, ledger
from neuroscifi.instance import store
from neuroscifi.webcortex import state


def run(i, grant):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "scratch.sqlite"
        box = Path(tmp) / "workspace"
        box.mkdir()
        payload = f"Receipt-{i}\n".encode()
        (box / "notes.txt").write_bytes(payload)
        with contextlib.closing(store.create(path, time.time())) as db:
            config.set_config(
                db,
                {
                    "base_url": "http://127.0.0.1:8811/v1",
                    "model": context.SPARK_MODEL,
                    "max_context_tokens": 32768,
                },
                time.time(),
            )
            assert not state.get_config(db).enabled
        if grant:
            with contextlib.redirect_stdout(io.StringIO()):
                assert (
                    cli.main(
                        [
                            "nervous",
                            "grant",
                            "files",
                            str(box),
                            "--up-to",
                            "persistent",
                            "--db",
                            str(path),
                        ]
                    )
                    == 0
                )
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "neuroscifi.cli",
                "web",
                "ask",
                "--db",
                str(path),
                "Rename notes.txt to ideas.txt in my workspace",
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        rows = {}
        with contextlib.closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        ) as c:
            for mode, status, result in c.execute(
                "SELECT mode,status,result FROM web_tasks"
            ):
                r = json.loads(result or "{}")
                rows.update(
                    mode=mode,
                    status=status,
                    action={
                        k: v
                        for k, v in (r.get("action") or {}).items()
                        if k in ("outcome", "reason", "channel", "steps")
                    },
                )
        calls = []
        if ledger.ledger_path(path).exists():
            with contextlib.closing(sqlite3.connect(ledger.ledger_path(path))) as c:
                calls = c.execute(
                    "SELECT purpose,locality,status,count(*) FROM calls GROUP BY 1,2,3"
                ).fetchall()
        files = {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in box.iterdir()
            if f.is_file()
        }
        print(
            json.dumps(
                dict(
                    trial=i,
                    permitted=grant,
                    exit=p.returncode,
                    tasks=rows,
                    calls=calls,
                    files=files,
                    expected=hashlib.sha256(payload).hexdigest(),
                    cli=(p.stdout or p.stderr).replace(tmp, "<tmp>")[:400],
                )
            ),
            flush=True,
        )


if __name__ == "__main__":
    for i in range(4):
        run(i, bool(i))
