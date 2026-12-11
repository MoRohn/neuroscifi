"""The product website (site/, built by scripts/site/build_site.py, deployed by .github/workflows/pages.yml): a build
is complete, works under the repository's /neuroscifi/ path, keeps its strict CSP and reuses the product's entity
modules unchanged; the guided page (get/) is built with the installer's sha256 and claims nothing outside the
capability register. No browser here: tests/e2e/test_site_e2e.py and test_get_e2e.py drive the built pages."""
import hashlib
import importlib.util
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "neuroscifi" / "presence" / "web"
BASE = "https://example.test/neuroscifi/"
# a stand-in for scripts/install/install.sh (the installer lane's file), so these tests do not depend on it
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
PAGES = ("index.html", "404.html", "get/index.html")
EXTERNAL = re.compile(r"^(?:https?:|mailto:|data:|#)")
CSS_URL = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)")
MODULE_SPEC = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)['"](\.{1,2}/[^'"]+)['"]""")


def _load_build_module():
    spec = importlib.util.spec_from_file_location("site_build_site", ROOT / "scripts" / "site" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Page(HTMLParser):
    """The parts of an HTML page these tests read: every tag with its attributes, and the text of each <script>."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.tags = []          # (tag, {attr: value})
        self.scripts = []       # ({attr: value}, text)
        self._script = None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self.tags.append((tag, a))
        if tag == "script":
            self._script = (a, [])

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.scripts.append((self._script[0], "".join(self._script[1])))
            self._script = None

    def handle_data(self, data):
        if self._script is not None:
            self._script[1].append(data)

    def refs(self):
        """Every address the page asks the browser to load or link to (src, href, each srcset candidate)."""
        out = []
        for _tag, a in self.tags:
            for key in ("src", "href"):
                if a.get(key):
                    out.append(a[key])
            if a.get("srcset"):
                out.extend(part.strip().split()[0] for part in a["srcset"].split(",") if part.strip())
        return out

    def meta(self, **match):
        return [a for tag, a in self.tags if tag == "meta" and all(a.get(k) == v for k, v in match.items())]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "neuroscifi"
    _load_build_module().build(out, BASE, installer=INSTALLER)
    return out


def _resolve(page_file: Path, ref: str, root: Path) -> Path:
    path = unquote(urlsplit(ref).path)
    if ref.startswith(BASE):                      # the 404 page addresses the site root absolutely (any path serves it)
        return root / unquote(urlsplit(ref[len(BASE):]).path)
    return (page_file.parent / path).resolve()


def test_site_build_writes_the_pages_and_crawler_files(built):
    for name in ("index.html", "404.html", "robots.txt", "sitemap.xml", ".nojekyll", "get/index.html", "get/get.mjs",
                 "get/get.css", "get/get-boot.js", "app/behavior.mjs"):
        assert (built / name).is_file(), name


def test_site_build_leaves_no_placeholder(built):
    left = [p.relative_to(built).as_posix() for p in built.rglob("*")
            if p.is_file() and p.suffix in {".html", ".xml", ".txt", ".css", ".mjs", ".js"}
            and "{{" in p.read_text(encoding="utf-8")]
    assert left == []


def test_site_base_url_reaches_canonical_sitemap_and_robots(built):
    assert f"<loc>{BASE}</loc>" in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert f"<loc>{BASE}get/</loc>" in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert f"Sitemap: {BASE}sitemap.xml" in (built / "robots.txt").read_text(encoding="utf-8")
    page = Page((built / "index.html").read_text(encoding="utf-8"))
    assert [a["href"] for t, a in page.tags if t == "link" and a.get("rel") == "canonical"] == [BASE]
    get = Page((built / "get" / "index.html").read_text(encoding="utf-8"))
    assert [a["href"] for t, a in get.tags if t == "link" and a.get("rel") == "canonical"] == [f"{BASE}get/"]


@pytest.mark.parametrize("name", ["index.html", "get/index.html"])
def test_site_page_references_are_relative_and_resolve_to_built_files(built, name):
    page_file = built / name
    refs = [r for r in Page(page_file.read_text(encoding="utf-8")).refs() if not EXTERNAL.match(r)]
    assert refs, "the page references no local file: the parser saw nothing"
    absolute = [r for r in refs if r.startswith("/")]
    assert absolute == [], "a root-relative address breaks under the /neuroscifi/ path of GitHub Pages"
    missing = [r for r in refs if not (_resolve(page_file, r, built) / ("index.html" if r.endswith("/") else "")).is_file()]
    assert missing == []


def test_site_404_references_resolve_from_any_depth(built):
    page_file = built / "404.html"
    refs = [r for r in Page(page_file.read_text(encoding="utf-8")).refs() if not r.startswith(("mailto:", "#"))]
    own = [r for r in refs if not re.match(r"^https?:", r) or r.startswith(BASE)]
    # Pages serves 404.html at whatever path was asked for, so its own files must be addressed from the site root
    assert own and all(r.startswith(BASE) for r in own), own
    missing = [r for r in own if not _resolve(page_file, r, built).exists()]
    assert missing == []


def test_site_css_urls_resolve_to_built_files(built):
    missing = []
    for css in built.rglob("*.css"):
        for ref in CSS_URL.findall(css.read_text(encoding="utf-8")):
            if EXTERNAL.match(ref):
                continue
            if ref.startswith("/") or not _resolve(css, ref, built).is_file():
                missing.append(f"{css.relative_to(built)}: {ref}")
    assert missing == []


def test_site_entity_modules_are_the_products_own_unchanged(built):
    modules = sorted((built / "app").glob("*.mjs"))
    assert {m.name for m in modules} >= {"planner.mjs", "motion.mjs", "renderer.mjs", "theme.mjs"}
    changed = [m.name for m in modules if m.read_bytes() != (WEB / m.name).read_bytes()]
    assert changed == []


def test_site_design_files_are_the_products_own_unchanged(built):
    for name in ("ui.css", "theme.css", "theme-boot.js"):
        assert (built / "app" / name).read_bytes() == (WEB / name).read_bytes(), name


def test_site_every_relative_module_import_resolves(built):
    files = [built / "site.mjs", built / "hero-gl.mjs", built / "get" / "get.mjs", *sorted((built / "app").glob("*.mjs"))]
    missing = []
    for f in files:
        for spec in MODULE_SPEC.findall(f.read_text(encoding="utf-8")):
            if not (f.parent / spec).resolve().is_file():
                missing.append(f"{f.relative_to(built)} imports {spec}")
    assert missing == []


def test_site_pages_carry_a_strict_content_security_policy(built):
    for name in PAGES:
        csp = Page((built / name).read_text(encoding="utf-8")).meta(**{"http-equiv": "Content-Security-Policy"})
        assert len(csp) == 1, name
        rules = dict((part.split() + [""])[:2] for part in csp[0]["content"].split(";") if part.strip())
        assert rules.get("script-src") == "'self'" and rules.get("style-src") == "'self'", (name, rules)
        assert "unsafe-inline" not in csp[0]["content"] and "unsafe-eval" not in csp[0]["content"], name


def test_site_has_no_inline_script_but_the_structured_data(built):
    for name in PAGES:
        page = Page((built / name).read_text(encoding="utf-8"))
        inline = [(a, text) for a, text in page.scripts if not a.get("src")]
        assert all(a.get("type") == "application/ld+json" for a, _ in inline), (name, inline)
    page = Page((built / "index.html").read_text(encoding="utf-8"))
    assert sum(1 for a, _ in page.scripts if a.get("type") == "application/ld+json") == 1


def test_site_has_no_inline_style_attribute_or_element(built):
    for name in PAGES:
        page = Page((built / name).read_text(encoding="utf-8"))
        styled = [(t, a) for t, a in page.tags if "style" in a or t == "style"]
        assert styled == [], name


def test_site_index_carries_description_canonical_and_social_card(built):
    page = Page((built / "index.html").read_text(encoding="utf-8"))
    description = page.meta(name="description")
    assert description and len(description[0]["content"]) >= 50
    assert page.meta(property="og:image")[0]["content"] == f"{BASE}brand/social-preview.png"
    assert (built / "brand" / "social-preview.png").is_file()
    assert page.meta(property="og:title") and page.meta(name="twitter:card")
    assert [t for t, a in page.tags if t == "html" and a.get("lang") == "en"]


def test_site_hero_says_what_the_deployment_smoke_check_looks_for(built):
    # .github/workflows/pages.yml's smoke job greps the deployed page for this phrase
    assert "One developing artificial" in (built / "index.html").read_text(encoding="utf-8")
    assert "One developing artificial" in (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")


def test_site_docs_link_checker_finds_no_broken_link():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "site" / "check_links.py")], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert ", 0 broken links" in run.stdout


# ---- the guided page (get/) and the installer it hands out ---------------------------------------------------------

def _visible_text(html: str) -> str:
    """The page's words as a person reads them: no tags, scripts, styles or comments."""
    html = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&nbsp;", " ")


def test_site_build_serves_the_installer_and_prints_its_sha256_on_the_guided_page(built):
    script = INSTALLER.read_bytes()
    sha = hashlib.sha256(script).hexdigest()
    assert (built / "install.sh").read_bytes() == script
    assert (built / "install.sh.sha256").read_text(encoding="utf-8") == f"{sha}  install.sh\n"   # sha256sum -c
    page = Page((built / "get" / "index.html").read_text(encoding="utf-8"))
    verify = [a for t, a in page.tags if a.get("id") == "verify"]
    assert verify and "hidden" not in verify[0], "the checksum line is hidden although the installer is there"
    assert sha in (built / "get" / "index.html").read_text(encoding="utf-8")


def test_site_build_without_the_installer_hides_the_checksum_line(tmp_path):
    out = tmp_path / "neuroscifi"
    files = _load_build_module().build(out, BASE, installer=tmp_path / "no-such-install.sh")
    assert "install.sh" not in files and not (out / "install.sh").exists()
    text = (out / "get" / "index.html").read_text(encoding="utf-8")
    assert "{{" not in text
    verify = [a for t, a in Page(text).tags if a.get("id") == "verify"]
    assert verify and "hidden" in verify[0]


def test_site_build_fails_without_the_installer_when_it_is_required(tmp_path):
    with pytest.raises(SystemExit, match="missing.sh is missing .--require-installer"):
        _load_build_module().build(tmp_path / "out", BASE, installer=tmp_path / "missing.sh", require_installer=True)


def test_site_deployment_requires_the_installer_and_smoke_checks_the_guided_page():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert '"scripts/install/**"' in workflow
    assert "--require-installer" in workflow
    assert '"${url}get/"' in workflow and "Get NeuroSF" in workflow
    assert '"${url}install.sh"' in workflow and "#!/bin/sh" in workflow
    assert "Get NeuroSF" in (ROOT / "site" / "get" / "index.html").read_text(encoding="utf-8")
    # all three are fetched inside the retry loop (the CDN may serve a new page before the new installer), and the
    # sha256 the guided page shows must be the served installer's
    loop = workflow[workflow.index("for i in $(seq"):workflow.index("done", workflow.index("for i in $(seq"))]
    for fetched in ('"$url" page.html', '"${url}get/" get.html', '"${url}install.sh" install.sh'):
        assert fetched in loop, fetched
    assert 'sha256sum install.sh' in loop and '<code id="sha">' in loop and '"$shown" != "$served"' in loop
    assert '<code id="sha">{{INSTALL_SHA256}}</code>' in (ROOT / "site" / "get" / "index.html").read_text(encoding="utf-8")


def test_site_hero_and_begin_lead_to_the_guided_page(built):
    page = Page((built / "index.html").read_text(encoding="utf-8"))
    primary = [a for t, a in page.tags if t == "a" and "btn-primary" in a.get("class", "").split()]
    assert primary and primary[0]["href"] == "get/", primary
    assert "curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh" in (built / "index.html").read_text(encoding="utf-8")


def test_site_guided_page_stages_and_their_addresses(built):
    page = Page((built / "get" / "index.html").read_text(encoding="utf-8"))
    stages = ["discover", "personalize", "prepare", "install", "initialize", "awaken"]
    sections = [a["id"] for t, a in page.tags if t == "section" and "stage" in a.get("class", "").split()]
    assert sections == stages
    rail = [a["href"] for t, a in page.tags if t == "a" and a.get("href", "").startswith("#") and a["href"][1:] in stages]
    assert [f"#{s}" for s in stages] == rail[:6]


@pytest.mark.parametrize("name", ["index.html", "get/index.html"])
def test_site_pages_claim_nothing_outside_the_capability_register(built, name):
    """docs/CAPABILITIES.md: the DGX Spark is the one machine run and measured; a Mac with Apple silicon takes the core
    install as a beta only ("Beta only on Mac Studio": not yet verified on a real Mac Studio, no guarantee); nothing
    installs on Windows yet; any other Linux computer is not a reference machine. A sentence that says otherwise is a
    mistake."""
    text = _visible_text((built / name).read_text(encoding="utf-8"))
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
    for sentence in sentences:
        if re.search(r"\bMac\b|Mac Studio|Windows", sentence):
            assert not re.search(r"\bsupported\b|\bruns on\b|\bworks on\b|\bcompatible\b", sentence, re.I), sentence
            assert re.search(r"\bnot\b|\bnothing\b|being built|\bno\b|\bbeta\b", sentence, re.I), sentence
    assert not re.search(r"\byour Spark\b", text), "the owner's rule: 'your machine', never 'your Spark'"
    assert not re.search(r"(?<!\bno )\bguarantee", text, re.I)      # only the beta's "no guarantee"
    # sizes follow the guide (docs/guide/REQUIREMENTS.md, the vision model included since 2026-12-11)
    if name == "get/index.html":
        assert "94 GB" in text and "75 GB" not in text
        assert "Mac" in text and "Windows" in text
    # Linux means 64-bit Linux (x86_64 or aarch64); the standard install is recommended only on the DGX Spark, and no
    # sentence promises that setup catches what another computer cannot run
    assert not re.search(r"\bany Linux\b|\bruns Linux\b", text, re.I)
    assert "64-bit Linux computer (x86_64 or aarch64)" in text
    assert not re.search(r"setup (checks each service|says if a part)", text)
    assert not re.search(r"\bonly privacy-screened\b", text)


def test_site_guided_page_script_has_no_regex_lookbehind():
    # Safari before 16.4 cannot parse a lookbehind: one in the module would stop the whole page there
    for name in ("get.mjs", "get-boot.js"):
        source = (ROOT / "site" / "get" / name).read_text(encoding="utf-8")
        assert "(?<=" not in source and "(?<!" not in source, name
