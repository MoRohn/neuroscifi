"""The product website (site/, built by scripts/site/build_site.py, deployed by .github/workflows/pages.yml): a build
is complete, works under the repository's /neuroscifi/ path, keeps its strict CSP and reuses the product's entity
modules unchanged; the guided page (get/) offers the two downloads made from the installer, with every sha256, and
claims nothing outside the capability register. No browser here: tests/e2e/test_site_e2e.py and test_get_e2e.py drive the built pages."""
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "neuroscifi" / "presence" / "web"
BASE = "https://example.test/neuroscifi/"
# a stand-in for scripts/install/install.sh (the installer lane's file), so these tests do not depend on it
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
# release/QUALIFIED.json before a build is qualified: the stand-in has no RELEASE_VERSION line, so it can only be served
# as a development build (a qualified build refuses it); the real file is read where the real installer is built
NULLS = ROOT / "tests" / "data" / "site" / "nothing-qualified.json"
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
    _load_build_module().build(out, BASE, installer=INSTALLER, qualified=NULLS)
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
    assert '<h1 id="hero-h">An agent that learns and adapts to you</h1>' in (built / "index.html").read_text(encoding="utf-8")
    assert '<h1 id="hero-h">An agent that learns and adapts to you</h1>' in (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")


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


DOWNLOADS = {"NeuroSF-Installer-Linux.zip": "Install-NeuroSF.sh", "NeuroSF-Installer-Mac.zip": "Install-NeuroSF.command"}


def test_site_build_serves_the_installer_and_prints_its_sha256_on_the_guided_page(built):
    script = INSTALLER.read_bytes()
    sha = hashlib.sha256(script).hexdigest()
    assert (built / "install.sh").read_bytes() == script
    assert (built / "install.sh.sha256").read_text(encoding="utf-8") == f"{sha}  install.sh\n"   # sha256sum -c
    assert f'<code id="sha">{sha}</code>' in (built / "get" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("zip_name", sorted(DOWNLOADS))
def test_site_build_makes_each_download_from_the_installer_with_only_its_marker_changed(built, zip_name):
    data = (built / zip_name).read_bytes()
    with zipfile.ZipFile(built / zip_name) as z:
        (info,) = z.infolist()
        inner = z.read(info)
    assert info.filename == DOWNLOADS[zip_name]
    assert info.create_system == 3 and (info.external_attr >> 16) == 0o100755   # a regular file, 0755, for Unix
    script = INSTALLER.read_bytes()
    assert script.count(b"\nFROM_DOWNLOAD=0\n") == 1
    assert inner == script.replace(b"\nFROM_DOWNLOAD=0\n", b"\nFROM_DOWNLOAD=1\n")
    assert [a for a, b in zip(inner.splitlines(), script.splitlines()) if a != b] == [b"FROM_DOWNLOAD=1"]
    sha = hashlib.sha256(data).hexdigest()
    assert (built / f"{zip_name}.sha256").read_text(encoding="utf-8") == f"{sha}  {zip_name}\n"
    page = (built / "get" / "index.html").read_text(encoding="utf-8")
    key = "mac" if "Mac" in zip_name else "linux"
    assert f'<code id="sha-{key}">{sha}</code>' in page
    assert f"{-(-len(data) // 1000)} kB" in page                         # the size beside the button


def test_site_build_makes_the_real_installers_downloads_byte_for_byte_the_same_twice(tmp_path):
    build = _load_build_module().build
    committed = (ROOT / "scripts" / "install" / "install.sh").read_bytes()
    assert re.search(rb"^INSTALLER_VERSION=unstamped$", committed, re.M)          # no hand-edited date any more
    one, two = build(tmp_path / "a", BASE), build(tmp_path / "b", BASE)    # the real scripts/install/install.sh
    # the zips' date: the day release/QUALIFIED.json says the build was qualified, or (nothing qualified) the earliest
    # date a zip carries
    qualified_on = json.loads((ROOT / "release" / "QUALIFIED.json").read_text())["qualified_on"]
    day = tuple(int(x) for x in qualified_on.split("-")) if qualified_on else (1980, 1, 1)
    assert one == two
    served = (tmp_path / "a" / "install.sh").read_text()
    # stamped from the installer's own bytes: the first 12 hex digits of the sha256 of the committed file
    assert f"\nINSTALLER_VERSION={hashlib.sha256(committed).hexdigest()[:12]}\n" in served
    for zip_name, inner in DOWNLOADS.items():
        assert (tmp_path / "a" / zip_name).read_bytes() == (tmp_path / "b" / zip_name).read_bytes(), zip_name
        with zipfile.ZipFile(tmp_path / "a" / zip_name) as z:
            info = z.getinfo(inner)
            text = z.read(info).decode()
        assert info.date_time == (*day, 0, 0, 0)
        assert text == served.replace("\nFROM_DOWNLOAD=0\n", "\nFROM_DOWNLOAD=1\n")
        assert "\nFROM_DOWNLOAD=1\n" in text and text.rstrip().endswith('main __nsf_installer_complete__ "$@"')


def test_site_build_fails_without_the_installer_or_its_marker(tmp_path):
    with pytest.raises(SystemExit, match="missing.sh is missing"):
        _load_build_module().build(tmp_path / "out", BASE, installer=tmp_path / "missing.sh")
    unmarked = tmp_path / "install.sh"
    unmarked.write_text("#!/bin/sh\necho no marker\n")
    with pytest.raises(SystemExit, match="exactly one line FROM_DOWNLOAD=0"):
        _load_build_module().build(tmp_path / "out", BASE, installer=unmarked, qualified=NULLS)


def test_site_deployment_smoke_checks_the_guided_page_the_installer_and_both_downloads():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "workflow_run:\n    workflows: [ci]" in workflow          # after ci, for every push to main
    assert '"${url}get/"' in workflow and "Get NeuroSF" in workflow
    assert '"${url}install.sh"' in workflow and "#!/bin/sh" in workflow
    assert "Get NeuroSF" in (ROOT / "site" / "get" / "index.html").read_text(encoding="utf-8")
    # every file is fetched inside the retry loop (the CDN may serve a new page before the new files), and the sha256
    # the guided page shows must be the served file's
    loop = workflow[workflow.index("for i in $(seq"):workflow.index("done", workflow.index("for i in $(seq"))]
    assert "release/QUALIFIED.json" in workflow[workflow.index("  smoke:"):]
    for pin in ("APP_COMMIT=$commit", "RELEASE_VERSION=$version", "APP_ARCHIVE_SHA256=$archive"):
        assert f'grep -Fxq "{pin}" install.sh' in loop
    for fetched in ('"$url" page.html', '"${url}get/" get.html', '"${url}install.sh" install.sh'):
        assert fetched in loop, fetched
    for zip_name, key in (("NeuroSF-Installer-Linux.zip", "linux"), ("NeuroSF-Installer-Mac.zip", "mac")):
        assert f'"${{url}}{zip_name}"' in loop and f'"${{url}}{zip_name}.sha256"' in loop, zip_name
        assert f'<code id="sha-{key}">{{{{{key.upper()}_ZIP_SHA256}}}}</code>' in (
            ROOT / "site" / "get" / "index.html").read_text(encoding="utf-8")
    assert "sha256sum -c" in loop and 'id=\\"sha-$key\\"' in loop
    assert '<code id="sha">{{INSTALL_SHA256}}</code>' in (ROOT / "site" / "get" / "index.html").read_text(encoding="utf-8")


def test_mac_workflow_unzips_the_mac_download_as_archive_utility_does_and_runs_it():
    workflow = (ROOT / ".github" / "workflows" / "mac-install.yml").read_text(encoding="utf-8")
    assert "scripts/site/build_site.py" in workflow and "shasum -a 256 -c NeuroSF-Installer-Mac.zip.sha256" in workflow
    assert 'ditto -x -k "$RUNNER_TEMP/site/NeuroSF-Installer-Mac.zip"' in workflow
    assert 'installer="$RUNNER_TEMP/dl/Install-NeuroSF.command"' in workflow and 'test -x "$installer"' in workflow
    assert '"$installer" --source "$PWD" --yes --no-start < /dev/null' in workflow    # its own #!/bin/sh, no `sh`


def test_site_hero_and_begin_lead_to_the_guided_page(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    page = Page(html)
    primary = [a for t, a in page.tags if t == "a" and "btn-primary" in a.get("class", "").split()]
    assert [a["href"] for a in primary] == ["get/", "get/"], primary            # the hero's and Begin's, nothing else
    start = html.index('<section class="begin" id="begin"')
    begin = html[start:html.index("</section>", start)]
    words = _visible_text(begin)
    assert "<pre" not in begin and "curl" not in begin and "install.sh" not in begin, "Begin shows no command"
    assert not re.search(r"--(core|standard|yes|check)\b", begin), "and no flag"
    assert "<dl" not in begin and "<table" not in begin                             # no three-row table either
    assert begin.count("btn-primary") == 1 and ">Get NeuroSF</a>" in begin
    assert "Beta only on Mac Studio" in words and "64-bit Linux computer" in words
    assert '<ul class="links" aria-label="Go further">' in begin


def test_site_guided_page_is_one_screen_with_two_downloads_steps_the_terminal_way_and_the_questions(built):
    html = (built / "get" / "index.html").read_text(encoding="utf-8")
    page = Page(html)
    links = {a.get("id"): a["href"] for t, a in page.tags if t == "a" and "btn-dl" in a.get("class", "").split()}
    release = "https://github.com/MoRohn/neuroscifi/releases/download/installer-"      # tests/test_site_downloads.py
    assert {k: re.sub(r"installer-[0-9a-f]{12}/", "installer-", v) for k, v in links.items()} == {
        "dl-linux": f"{release}NeuroSF-Installer-Linux.zip", "dl-mac": f"{release}NeuroSF-Installer-Mac.zip"}
    assert all("download" in a for t, a in page.tags if t == "a" and "btn-dl" in a.get("class", "").split())
    assert not [a for t, a in page.tags if "stage" in a.get("class", "").split()], "no wizard stages are left"
    radios = [a["value"] for t, a in page.tags if t == "input" and a.get("name") == "os"]
    assert radios == ["linux", "mac", "windows"]
    steps = html[html.index('<ol class="steps-list">'):html.index("</ol>", html.index('<ol class="steps-list">'))]
    assert [h for h in re.findall(r"<h3>(.*?)</h3>", steps)] == [
        "Download", "Open it", "The window sets everything up", "Say hello", "Add your phone"]
    assert "Run as a Program" in steps and "Open Anyway" in steps and "Add a phone" in steps
    assert "<pre" not in steps and "curl" not in steps, "the steps hold no command"
    adv = html[html.index('<details class="adv"'):html.index("</details>", html.index('<details class="adv"'))]
    assert "Prefer a terminal, or setting up over SSH?" in adv
    for option in ("--core", "--standard", "--without NAME", "--dir DIR", "--yes", "--check", "nsf check"):
        assert f"<code>{option}</code>" in adv, option
    assert f"curl -fsSL {BASE}install.sh | sh" in adv and "morohn.github.io" not in html    # the address built for
    assert html.index('<details class="adv"') > html.index('<ol class="steps-list">')
    questions = re.findall(r"<details><summary>(.*?)</summary>", html[html.index('id="questions"'):])
    assert len(questions) == 11, questions
    assert questions[-1] == "How do I remove NeuroSF from my computer?"


def test_site_guided_page_answers_how_to_remove_neurosf_on_linux_and_a_mac(built):
    """The owner's request of 2026-12-12: a question and a path for removing it, the DGX Spark and the Mac both."""
    html = (built / "get" / "index.html").read_text(encoding="utf-8")
    faq = html[html.index('id="questions"'):]
    start = faq.index("<summary>How do I remove NeuroSF from my computer?</summary>")
    answer = _visible_text(faq[start:faq.index("</details>", start)])
    assert "Open the installer you downloaded again" in answer and "Remove it" in answer       # the main path
    assert "Linux (DGX Spark included)" in answer.replace("\xa0", " ") and "on a Mac (beta)" in answer
    assert "lists every part with its folder and size" in answer
    assert "By default your Neuro agent's memory, your settings and your keys stay where they are" in answer
    assert "Remove everything" in answer and "type everything to confirm" in answer
    assert "nsf uninstall" in answer and "| sh -s -- --uninstall" in answer                  # the terminal way
    assert "remove Pocket from its home screen yourself" in answer                          # the phone
    adv = html[html.index('<details class="adv"'):html.index("</details>", html.index('<details class="adv"'))]
    assert "<code>--uninstall</code>" in adv and "<code>--everything</code>" in adv


@pytest.mark.parametrize("name", ["index.html", "get/index.html"])
def test_site_pages_claim_nothing_outside_the_capability_register(built, name):
    """docs/CAPABILITIES.md: the DGX Spark is the one machine run and measured; a Mac with Apple silicon takes the core
    install as a beta only ("Beta only on Mac Studio": not yet verified on a real Mac Studio, no guarantee); nothing
    installs on Windows yet; any other Linux computer is not a reference machine. A sentence that says otherwise is a
    mistake."""
    text = _visible_text((built / name).read_text(encoding="utf-8"))
    text = re.sub(r"NeuroSF-Installer-(?:Linux|Mac)\.zip", "the download", text)    # a file's name is not a claim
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
