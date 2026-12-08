"""Runs the agent's words checks (tests/presence/agent_words_check.mjs) under node: presence/web/agent.mjs against the
shared contract tests/data/agent_words.json, the same file tests/test_agent_words.py holds the Python helper to."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def test_the_javascript_helper_keeps_the_contract():
    out = subprocess.run(["node", "--max-old-space-size=256", str(HERE / "agent_words_check.mjs")], capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "agent words checks passed" in out.stdout
