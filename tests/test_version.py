"""The release version is written once (src/neuroscifi/__init__.py) and every other place derives it or is tied to it
here (REL-01: a wheel once named the previous release); `nsf --version` names the installed commit, and the setup
record keeps the version and commit of the app that last ran setup (spec v1, R-a and R-b)."""
from pathlib import Path
import json
import re
import subprocess

from packaging.version import Version

import neuroscifi
from neuroscifi import cli, setup_cli, setup_record
from neuroscifi.webcortex import mcp

ROOT = Path(__file__).resolve().parents[1]


def test_every_version_declaration_is_1_1_2():
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert not re.search(r'(?m)^version = "', pyproject), "pyproject.toml repeats the version"
    assert 'dynamic = ["version"]' in pyproject and 'version = {attr = "neuroscifi.__version__"}' in pyproject
    badge = re.search(r"badge/version-([0-9a-z.]+)-", (ROOT / "README.md").read_text()).group(1)
    assert neuroscifi.__version__ == mcp.SERVER_INFO["version"] == badge == "1.1.2"
    assert str(Version(neuroscifi.__version__)) == neuroscifi.__version__        # Python packaging's own spelling


def test_the_web_user_agent_names_the_release():
    """R4 item 6: the 0.7.0 release still sent "NeuroSciFi-WebCortex/0.6". The User-Agent is derived from the package
    version (major.minor); the robots.txt product token stays "NeuroSciFi-WebCortex". The open-webSearch patch script
    carries the same literal (tests/webcortex/test_openwebsearch.py ties it to config.USER_AGENT)."""
    from neuroscifi.webcortex import config, net
    from neuroscifi.inference import gateway
    from neuroscifi.stack import weights
    assert config.USER_AGENT == "NeuroSciFi-WebCortex/1.1 (research agent; honours robots.txt)"
    assert net._product_token(config.USER_AGENT) == "neuroscifi-webcortex"
    script = (ROOT / "deploy" / "open-websearch" / "apply-honest-ua.mjs").read_text()
    assert f'export const USER_AGENT = "{config.USER_AGENT}";' in script
    assert gateway.USER_AGENT == "NeuroSciFi-Inference/1.1" and weights.USER_AGENT == "neuroscifi/1.1.2"


def _git(*args, cwd):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "PATH": "/usr/bin:/bin", "HOME": str(cwd)}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def test_the_app_identity_is_the_checkouts_commit_else_the_archive_marker_else_unknown(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    _git("init", "-q", "-b", "main", cwd=checkout)
    (checkout / "a.txt").write_text("a\n")
    _git("add", "a.txt", cwd=checkout)
    _git("commit", "-qm", "one", cwd=checkout)
    head = _git("rev-parse", "HEAD", cwd=checkout)
    (checkout / ".neuroscifi-archive").write_text("f" * 40 + "\n")          # git wins over a marker
    assert setup_record.app_identity(checkout) == {"version": "1.1.2", "commit": head}
    unpacked = tmp_path / "unpacked"
    unpacked.mkdir()
    (unpacked / ".neuroscifi-archive").write_text("0123456789abcdef0123456789abcdef01234567\n")
    assert setup_record.app_identity(unpacked)["commit"] == "0123456789abcdef0123456789abcdef01234567"
    (unpacked / ".neuroscifi-archive").write_text("main\n")                  # what the 0.7.0 installer wrote
    assert setup_record.app_identity(unpacked)["commit"] is None
    assert setup_record.app_identity(tmp_path / "neither")["commit"] is None


def test_nsf_version_prints_the_version_and_the_installed_commit(capsys, monkeypatch):
    monkeypatch.setattr(setup_record, "app_identity", lambda root=None: {"version": "1.1.2", "commit": "a" * 40})
    try:
        cli.build_parser().parse_args(["--version"])
    except SystemExit as stop:
        assert stop.code == 0
    assert capsys.readouterr().out == f"nsf 1.1.2 (commit {'a' * 40})\n"
    monkeypatch.setattr(setup_record, "app_identity", lambda root=None: {"version": "1.1.2", "commit": None})
    try:
        cli.build_parser().parse_args(["--version"])
    except SystemExit as stop:
        assert stop.code == 0
    assert capsys.readouterr().out == "nsf 1.1.2 (unknown commit)\n"


def test_nsf_version_of_this_checkout_names_its_head():
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    assert setup_record.app_identity() == {"version": neuroscifi.__version__, "commit": head}


def test_the_setup_record_keeps_the_version_and_commit_of_the_app_that_ran_setup(tmp_path, monkeypatch):
    monkeypatch.setattr(setup_record, "app_identity", lambda root=None: {"version": "1.1.2", "commit": "b" * 40})
    path = tmp_path / "config" / "setup.json"
    setup_cli._write_record(path, {"version": 2, "db": "/x.sqlite", "profile": "core"})
    record = json.loads(path.read_text())
    assert record["app"] == {"version": "1.1.2", "commit": "b" * 40}
    assert {k: v for k, v in record.items() if k != "app"} == {"version": 2, "db": "/x.sqlite", "profile": "core"}
    monkeypatch.setattr(setup_record, "app_identity", lambda root=None: {"version": "1.1.2", "commit": "c" * 40})
    setup_cli._write_record(path, {"version": 2, "db": "/x.sqlite", "profile": "core"})     # a later app's setup
    assert json.loads(path.read_text())["app"]["commit"] == "c" * 40


def test_this_tree_does_not_reuse_the_qualified_version_for_another_build():
    """O-5: two different builds must not share one version. If QUALIFIED.json names this version, the build inputs
    (src, the installer, pyproject.toml) must be those of the qualified commit; a changed build takes a new version.
    Passes while the version is ahead of the qualified one, or nothing is qualified, or the commit is not in this
    clone (a shallow checkout)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("release_qualify", ROOT / "scripts" / "release" / "qualify.py")
    qualify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qualify)
    data = qualify.read_qualified(ROOT / "release" / "QUALIFIED.json")
    if data["commit"] is None or subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", data["commit"]],
                                                capture_output=True).returncode != 0:
        return
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert qualify.shared_version_reason(ROOT, head, data) is None
