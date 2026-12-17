"""UAT-01: the pages show only what the qualified build includes.

pages.yml's gate job runs `scripts/release/qualify.py --site-gate` before anything is released or deployed, with the
history it needs, and qualify.SITE_INPUTS covers every path scripts/site/build_site.py reads, so a site input cannot
change after the qualified commit without the gate seeing it. The gate's own logic: tests/test_release_qualify.py."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / ".github" / "workflows" / "pages.yml"


def _qualify():
    spec = importlib.util.spec_from_file_location("release_qualify", ROOT / "scripts" / "release" / "qualify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ci_job() -> str:
    text = PAGES.read_text()
    start = text.index("\n  ci:\n")
    end = text.index("\n  release:\n")
    return text[start:end]


def test_the_pages_gate_runs_the_site_gate_before_it_names_a_commit_to_publish():
    job = _ci_job()
    assert "fetch-depth: 0" in job and "sparse-checkout" not in job
    gate = job.index('qualify.py --site-gate "$SHA"')
    assert gate < job.index('echo "sha=$SHA" >> "$GITHUB_OUTPUT"')
    assert re.search(r'qualify\.py --site-gate "\$SHA" 2>&1\) \|\| stop ', job)     # a refusal stops the publication


def test_every_path_the_site_build_reads_is_a_site_input():
    inputs = _qualify().SITE_INPUTS
    source = (ROOT / "scripts" / "site" / "build_site.py").read_text()
    read = {"/".join(re.findall(r'"([^"]+)"', m)) for m in re.findall(r'ROOT((?: / "[^"]+")+)', source)}
    read -= {"_site", "release/QUALIFIED.json"}           # the output, and the record the gate itself reads
    assert read, "no paths found in build_site.py"
    missing = [p for p in sorted(read) if not any(p == i or p.startswith(i + "/") for i in inputs)]
    assert not missing, f"build_site.py reads {missing}, which qualify.SITE_INPUTS does not cover"
    for path in inputs:
        assert (ROOT / path).exists(), path
