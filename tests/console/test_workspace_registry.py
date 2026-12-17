"""The Workspace presenter (PRESENCE package 5B; docs/ui/PRESENCE_ARCHITECTURE.md section 8): its node check
(tests/js/workspace_check.mjs: every documented kind selects its presenter, the unknown kind falls back, provenance
first, hostile words stay text, dispose, no fetch, and the "Made and kept" page unchanged), and its two files: served
by the console with their content types and the unchanged headers, shipped as package data, and kept to what this
package may do (no markup from data, no fetch, styles scoped under .ws- classes)."""
import fnmatch
import http.client
import re
import shutil
import subprocess
import threading
import tomllib
from pathlib import Path

import pytest

from neuroscifi.console import server
from neuroscifi.instance import store

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "src" / "neuroscifi" / "console" / "web"
CHECK = ROOT / "tests" / "js" / "workspace_check.mjs"
T0 = 1_800_000_000.0
FILES = {"/workspace.mjs": ("workspace.mjs", "text/javascript; charset=utf-8"),
         "/workspace.css": ("workspace.css", "text/css; charset=utf-8")}


def test_the_presenter_checks_pass_under_node():
    node = shutil.which("node")
    assert node, "node runs the console's checks"
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "workspace check ok" in out.stdout, out.stdout + out.stderr


def test_the_files_are_console_assets_with_their_content_types():
    for url, entry in FILES.items():
        assert server.ASSETS[url] == entry, url
        assert (server.WEB / entry[0]).is_file(), url


@pytest.fixture
def console(tmp_path):
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    srv = server.ConsoleServer(path, 0, token="t" * 40, clock=lambda: T0 + 60)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_console_serves_them_without_a_token_and_with_its_headers(console):
    for url, (name, kind) in FILES.items():
        conn = http.client.HTTPConnection("127.0.0.1", console.server_port, timeout=10)
        try:
            conn.request("GET", url, headers={"Host": f"127.0.0.1:{console.server_port}"})
            response = conn.getresponse()
            body = response.read()
        finally:
            conn.close()
        assert response.status == 200, url
        assert response.headers["Content-Type"] == kind
        assert {k: response.headers[k] for k in server.HEADERS} == server.HEADERS
        assert body == (WEB / name).read_bytes()


def test_they_are_package_data():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    for name, _ in FILES.values():
        assert any(fnmatch.fnmatch(f"web/{name}", pat) for pat in data["neuroscifi.console"]), name


def code(text):
    """The module without its comments (a comment may name what the code must never do)."""
    return re.sub(r"(?m)^\s*//[^\n]*$|/\*.*?\*/", "", text, flags=re.S)


def test_the_module_writes_no_markup_and_fetches_nothing():
    text = code((WEB / "workspace.mjs").read_text(encoding="utf-8"))
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                   "fetch(", "XMLHttpRequest", "import(", ".style", "'style'", "setAttribute('on"):
        assert banned not in text, banned
    assert re.search(r"^import \{[^}]+\} from '\./artifacts\.mjs';$", text, re.M), "the viewers are artifacts.mjs's own"


def test_the_stylesheet_is_scoped_to_its_own_classes():
    """Linking workspace.css changes nothing on a page that has no .ws- element: every selector names one."""
    css = re.sub(r"/\*.*?\*/", " ", (WEB / "workspace.css").read_text(encoding="utf-8"), flags=re.S)
    selectors = [s.strip() for block in re.findall(r"([^{}@]+)\{[^{}]*\}", css) for s in block.split(",")]
    selectors = [s for s in selectors if s and not re.fullmatch(r"(from|to|\d+%)", s)]
    assert selectors
    assert all(".ws-" in s for s in selectors), [s for s in selectors if ".ws-" not in s]
    assert ':root[data-motion="reduce"] .ws-' in css and "forced-colors: active" in css
    for physical in ("margin-left", "margin-right", "padding-left", "padding-right", "border-left", "border-right",
                     "text-align: left", "text-align: right", " left:", " right:"):
        assert physical not in css, physical
