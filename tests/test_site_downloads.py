"""The guided page's downloads counter (docs/site/README.md, "The downloads counter"): the release tag made from the
downloads' bytes, the release checked through the API's metadata, GitHub's download counts summed over every installer
release, the line the build renders (or leaves out), the Download buttons' release addresses, when a scheduled run
deploys, and that nothing in CI downloads a release file (each download would add to the count). No network here:
scripts/site/releases.py is given what `gh api` would print."""
import datetime as dt
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
NULLS = ROOT / "tests" / "data" / "site" / "nothing-qualified.json"   # the stand-in is a development build
BASE = "https://example.test/neuroscifi/"
REPO = "MoRohn/neuroscifi"
ZIPS = ("NeuroSF-Installer-Linux.zip", "NeuroSF-Installer-Mac.zip")
NOW = dt.datetime(2026, 12, 12, 14, 7, 31, tzinfo=dt.timezone.utc)


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_site = _load("site_build_site_downloads", "scripts/site/build_site.py")
releases = _load("site_releases", "scripts/site/releases.py")


def release(tag, published="2026-12-12T09:14:02Z", draft=False, rid=None, **counts):
    """A release as GET /repos/OWNER/NAME/releases lists it; counts: asset name -> download_count."""
    return {"id": rid if rid is not None else hash(tag) & 0xFFFF, "tag_name": tag, "draft": draft,
            "published_at": None if draft else published,
            "assets": [{"name": name, "download_count": n} for name, n in counts.items()]}


def assets(**counts):
    return {"NeuroSF-Installer-Linux.zip": counts.get("linux", 0), "NeuroSF-Installer-Mac.zip": counts.get("mac", 0)}


# ---- the sum ----------------------------------------------------------------------------------------------------------

def test_downloads_sum_counts_only_installer_releases_and_only_their_zips():
    listed = [
        release("installer-aaaaaaaaaaaa", **assets(linux=900, mac=300), **{
            "NeuroSF-Installer-Linux.zip.sha256": 40, "NeuroSF-Installer-Mac.zip.sha256": 7, "notes.txt": 3}),
        release("v1.0.0", "2026-11-01T00:00:00Z", **assets(linux=5000, mac=5000)),       # another release
        release("nightly-installer-x", **assets(linux=11)),                              # prefix, not "installer-"
        release("installer-bbbbbbbbbbbb", "2026-12-20T10:00:00Z", **{"NeuroSF-Installer-Mac.zip": 84,
                                                                     "Other-Installer-Linux.zip": 9}),
    ]
    counts = releases.count_downloads(listed, NOW)
    assert counts == {"total": 1284, "linux": 900, "mac": 384, "releases": 2, "since": "2026-12-12T09:14:02Z",
                      "counted_at": "2026-12-12T14:07:31Z"}


def test_downloads_sum_reads_every_page_and_counts_a_release_seen_twice_once():
    one = [release(f"installer-{i:012x}", f"2026-12-{12 + i % 10:02d}T00:00:00Z", rid=i, **assets(linux=1, mac=2))
           for i in range(100)]
    two = [release("installer-ffffffffffff", "2026-12-11T23:59:59Z", rid=500, **assets(linux=10)), one[-1]]
    text = json.dumps(one) + "\n" + json.dumps(two) + "\n"           # gh api --paginate: one array per page
    listed = releases.parse_pages(text)
    assert len(listed) == 102
    counts = releases.count_downloads(listed, NOW)
    assert (counts["total"], counts["linux"], counts["mac"], counts["releases"]) == (310, 110, 200, 101)
    assert counts["since"] == "2026-12-11T23:59:59Z"                  # the first counted release, on the second page


def test_downloads_sum_is_nothing_without_an_installer_release():
    assert releases.parse_pages("[]\n") == []
    assert releases.count_downloads([], NOW) is None
    assert releases.count_downloads([release("v2", **assets(linux=4))], NOW) is None
    assert releases.count_downloads([release("installer-aaaaaaaaaaaa", **{"README.md": 3})], NOW) is None
    assert releases.count_downloads([release("installer-aaaaaaaaaaaa", draft=True, **assets(linux=4))], NOW) is None


def test_downloads_sum_of_a_new_release_is_a_counted_zero():
    counts = releases.count_downloads([release("installer-aaaaaaaaaaaa", **assets())], NOW)
    assert counts["total"] == 0 and counts["releases"] == 1


def test_downloads_sum_refuses_what_is_not_a_page_or_a_count():
    with pytest.raises(ValueError):
        releases.parse_pages('{"message": "Bad credentials"}')
    with pytest.raises(ValueError):
        releases.count_downloads([release("installer-aaaaaaaaaaaa", **{"NeuroSF-Installer-Linux.zip": -1})], NOW)


def test_downloads_count_command_writes_the_file_and_fails_when_nothing_was_counted(tmp_path, capsys):
    pages = tmp_path / "pages.json"
    pages.write_text(json.dumps([release("installer-aaaaaaaaaaaa", **assets(linux=2, mac=1))]))
    out = tmp_path / "downloads.json"
    assert releases.main(["count", "--releases", str(pages), "--out", str(out)]) == 0
    counts = json.loads(out.read_text())
    assert (counts["total"], counts["linux"], counts["mac"]) == (3, 2, 1)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", counts["counted_at"])
    pages.write_text("[]")
    out.unlink()
    assert releases.main(["count", "--releases", str(pages), "--out", str(out)]) == 1
    assert not out.exists()


# ---- the tag and the release ------------------------------------------------------------------------------------------

def test_downloads_tag_is_made_from_the_two_sha256_files():
    files = build_site.installer_files(INSTALLER.read_bytes())
    assert sorted(files) == sorted([*ZIPS, *(f"{z}.sha256" for z in ZIPS)])
    for zip_name in ZIPS:
        assert files[f"{zip_name}.sha256"] == f"{hashlib.sha256(files[zip_name]).hexdigest()}  {zip_name}\n".encode()
    tag = build_site.release_tag(files)
    # cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum | cut -c1-12
    sums = files["NeuroSF-Installer-Linux.zip.sha256"] + files["NeuroSF-Installer-Mac.zip.sha256"]
    assert tag == "installer-" + hashlib.sha256(sums).hexdigest()[:12]
    assert re.fullmatch(r"installer-[0-9a-f]{12}", tag)
    assert build_site.release_tag(build_site.installer_files(INSTALLER.read_bytes())) == tag     # the same every time
    changed = INSTALLER.read_bytes().replace(b"\nFROM_DOWNLOAD=0\n", b"\n# one more line\nFROM_DOWNLOAD=0\n")
    assert build_site.release_tag(build_site.installer_files(changed)) != tag                  # a new release


def test_downloads_files_command_writes_the_release_and_names_it(tmp_path, capsys):
    assert releases.main(["files", "--out", str(tmp_path), "--installer", str(INSTALLER),
                          "--qualified", str(NULLS)]) == 0
    tag, title = capsys.readouterr().out.splitlines()
    files = build_site.installer_files(INSTALLER.read_bytes())
    assert tag == build_site.release_tag(files)
    assert title == f"Installer, development build ({tag.removeprefix('installer-')})"      # nothing is qualified
    script = INSTALLER.read_bytes()
    sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(
        [*((z, files[z]) for z in ZIPS), ("install.sh", script)]))
    expected = {**files, "install.sh": script, "SHA256SUMS": sums.encode()}
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*expected, "notes.md"])
    for name, data in expected.items():
        assert (tmp_path / name).read_bytes() == data, name
    notes = (tmp_path / "notes.md").read_text()
    assert "never replaced" in notes and "Beta only on Mac Studio" in notes and sums in notes
    assert "development build" in notes and "installs `main` as it is" in notes


def _api_release(files, tag="installer-aaaaaaaaaaaa", digests=True):
    return {"tag_name": tag, "draft": False, "assets": [
        {"name": name, "size": len(data), "state": "uploaded",
         "digest": "sha256:" + hashlib.sha256(data).hexdigest() if digests else None}
        for name, data in files.items()]}


def test_downloads_release_check_passes_only_for_exactly_this_builds_files():
    files = build_site.installer_files(INSTALLER.read_bytes())
    assert releases.check_release(_api_release(files), files) == []
    assert releases.check_release(_api_release(files, digests=False), files) == []      # sizes, when no digest
    wrong = _api_release(files)
    wrong["assets"][0]["size"] += 1
    wrong["assets"][1]["digest"] = "sha256:" + "0" * 64
    problems = releases.check_release(wrong, files)
    assert len(problems) == 2 and "bytes on the release" in problems[0] and "digest" in problems[1]
    short = _api_release(files)
    short["assets"].pop()
    short["assets"].append({"name": "extra.txt", "size": 1, "state": "uploaded", "digest": None})
    assert [p.split(":")[0] for p in releases.check_release(short, files)] == [
        "extra.txt", "NeuroSF-Installer-Mac.zip.sha256"]
    half = _api_release(files)
    half["assets"][0]["state"] = "starter"
    half["draft"] = True
    assert len(releases.check_release(half, files)) == 2


def test_downloads_verify_command_fails_loudly_on_a_mismatch(tmp_path, capsys):
    script = INSTALLER.read_bytes()
    files = releases.release_files(script, build_site.installer_files(script))
    for name, data in files.items():
        if name != "SHA256SUMS":              # what the smoke check has: the site's files; SHA256SUMS is made from them
            (tmp_path / name).write_bytes(data)
    good = tmp_path / "release.json"
    good.write_text(json.dumps(_api_release(files)))
    assert releases.main(["verify", "--release", str(good), "--dir", str(tmp_path)]) == 0
    changed = script + b"# changed\n"
    other = releases.release_files(changed, build_site.installer_files(changed))
    good.write_text(json.dumps(_api_release(other)))
    assert releases.main(["verify", "--release", str(good), "--dir", str(tmp_path)]) == 1
    # each zip and install.sh: size and digest; each .sha256 and SHA256SUMS: digest (the same length)
    assert capsys.readouterr().out.count("::error::") == 9


# ---- the build: the buttons, the line, downloads.json -----------------------------------------------------------------

def _counts(path, **over):
    counts = {"total": 1284, "linux": 900, "mac": 384, "releases": 2, "since": "2026-12-12T09:14:02Z",
              "counted_at": "2026-12-12T14:07:31Z", **over}
    path.write_text(json.dumps(counts))
    return path


@pytest.fixture(scope="module")
def counted(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("counted")
    build_site.build(tmp / "site", BASE, installer=INSTALLER, qualified=NULLS,
                     downloads=_counts(tmp / "downloads.json"))
    return tmp / "site"


@pytest.fixture(scope="module")
def uncounted(tmp_path_factory):
    out = tmp_path_factory.mktemp("uncounted") / "site"
    build_site.build(out, BASE, installer=INSTALLER, qualified=NULLS)
    return out


def test_downloads_buttons_point_at_the_installers_github_release(uncounted):
    html = (uncounted / "get" / "index.html").read_text(encoding="utf-8")
    tag = build_site.release_tag(build_site.installer_files(INSTALLER.read_bytes()))
    hrefs = dict(re.findall(r'id="(dl-[a-z]+)" href="([^"]+)" rel="nofollow" download>', html))
    assert hrefs == {"dl-linux": f"https://github.com/{REPO}/releases/download/{tag}/NeuroSF-Installer-Linux.zip",
                     "dl-mac": f"https://github.com/{REPO}/releases/download/{tag}/NeuroSF-Installer-Mac.zip"}
    assert f'<a href="https://github.com/{REPO}/releases/tag/{tag}">GitHub release</a>' in html
    assert releases.page_release_tag(html, REPO) == tag
    for zip_name in ZIPS:                              # the site's own copies stay, for the terminal way
        assert (uncounted / zip_name).is_file() and (uncounted / f"{zip_name}.sha256").is_file()
    assert f"curl -fsSL {BASE}install.sh | sh" in html


def test_downloads_page_tag_reads_the_buttons_whatever_the_order_of_their_attributes(uncounted):
    html = (uncounted / "get" / "index.html").read_text(encoding="utf-8")
    tag = releases.page_release_tag(html, REPO)
    shuffled = re.sub(r'<a class="(btn btn-primary btn-dl)" id="(dl-[a-z]+)" href="([^"]+)" rel="nofollow" download>',
                      r'<a download href="\3" data-x="1" rel="nofollow" id="\2" class="\1">', html)
    assert shuffled != html and shuffled.count('data-x="1"') == 2
    assert releases.page_release_tag(shuffled, REPO) == tag


def test_downloads_buttons_follow_the_repository_and_a_page_with_mixed_releases_is_refused(tmp_path):
    build_site.build(tmp_path / "fork", BASE, installer=INSTALLER, qualified=NULLS, repo="someone/neuroscifi")
    html = (tmp_path / "fork" / "get" / "index.html").read_text(encoding="utf-8")
    assert html.count("https://github.com/someone/neuroscifi/releases/download/installer-") == 2
    with pytest.raises(SystemExit, match="0 Download buttons"):
        releases.page_release_tag(html, REPO)
    mixed = re.sub(r"(releases/download/installer-)[0-9a-f]{12}(/NeuroSF-Installer-Mac)", r"\g<1>000000000000\2",
                   html)
    with pytest.raises(SystemExit, match="different releases"):
        releases.page_release_tag(mixed, "someone/neuroscifi")
    with pytest.raises(SystemExit, match="not a GitHub repository"):
        build_site.build(tmp_path / "bad", BASE, installer=INSTALLER, qualified=NULLS, repo="no slash")


def test_downloads_build_refuses_a_release_that_is_not_its_own(tmp_path):
    tag = build_site.release_tag(build_site.installer_files(INSTALLER.read_bytes()))
    build_site.build(tmp_path / "ok", BASE, installer=INSTALLER, qualified=NULLS, release=tag)
    with pytest.raises(SystemExit, match="the release checked is installer-000000000000"):
        build_site.build(tmp_path / "no", BASE, installer=INSTALLER, qualified=NULLS, release="installer-000000000000")


def test_downloads_without_a_count_the_line_is_absent(uncounted):
    html = (uncounted / "get" / "index.html").read_text(encoding="utf-8")
    assert 'id="dl-count"' not in html and "downloads of the installer" not in html
    assert "The count under the button" not in html
    assert not (uncounted / "downloads.json").exists()
    assert "Counted" not in html and "{{" not in html
    assert "where nothing is counted" in html               # where the files come from is said either way


def test_downloads_with_a_count_the_line_and_the_note_are_there(counted):
    html = (counted / "get" / "index.html").read_text(encoding="utf-8")
    line = re.search(r'<p class="dl-count" id="dl-count">.*?</p>', html)[0]
    assert line == ('<p class="dl-count" id="dl-count"><span class="dl-n">1,284</span> downloads of the installer since '
                    '<time datetime="2026-12-12">12\u00a0Dec\u00a02026</time> <span class="dl-at">Counted '
                    '<time datetime="2026-12-12T14:07Z">12\u00a0Dec\u00a02026, 14:07\u00a0UTC</time></span></p>')
    assert html.index('id="dl-count"') > html.index('id="beta-note"')          # under the download and its meta
    assert html.index('id="dl-count"') < html.index('id="os-switch"')
    assert html.count("downloads of the installer") == 1                         # on get/ only, once
    assert "downloads of the installer" not in (counted / "index.html").read_text(encoding="utf-8")
    note = re.search(r'<p class="dl-src">(.*?)</p>', html, re.S)[1]
    for words in ("not people or installs", "repeated and automated downloads are in it",
                  "published on 12\u00a0Dec\u00a02026", "before that first release are not", "15&nbsp;minutes",
                  "at least once a day", "more than a day old means counting has stopped"):
        assert words in note, words
    record = json.loads((counted / "downloads.json").read_text())
    assert record["total"] == 1284 and re.fullmatch(r"[0-9a-f]{64}", record["inputs"])
    assert record["tag"] == build_site.release_tag(build_site.installer_files(INSTALLER.read_bytes()))


def test_downloads_inputs_digest_follows_the_sites_inputs_not_the_count(tmp_path, monkeypatch, counted):
    inputs = json.loads((counted / "downloads.json").read_text())["inputs"]

    def digest(out, **over):
        build_site.build(tmp_path / out, over.pop("base", BASE), installer=INSTALLER, qualified=NULLS,
                         downloads=_counts(tmp_path / f"{out}.json", **over))
        return json.loads((tmp_path / out / "downloads.json").read_text())["inputs"]

    assert digest("recount", total=99999, linux=1, mac=2, counted_at="2027-01-01T00:00:00Z") == inputs
    assert digest("elsewhere", base="https://example.test/other/") != inputs
    site = tmp_path / "site-src"
    import shutil
    shutil.copytree(build_site.SITE, site)
    monkeypatch.setattr(build_site, "SITE", site)
    assert digest("same-copy") == inputs                                  # a copy of the same files: the same
    (site / "get" / "get.css").write_text((site / "get" / "get.css").read_text() + "\n/* changed */\n")
    assert digest("changed") != inputs                                    # one byte of one input: another


# ---- the words -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("n,words", [(0, "0 downloads"), (1, "1 download"), (2, "2 downloads"), (999, "999 downloads"),
                                     (1000, "1,000 downloads"), (1284, "1,284 downloads"),
                                     (1234567, "1,234,567 downloads")])
def test_downloads_words_have_a_singular_and_a_comma_between_thousands(n, words):
    assert build_site.downloads_words(n) == words
    counts = {"total": n, "linux": n, "mac": 0, "releases": 1, "since": "2026-01-05T00:00:00Z",
              "counted_at": "2026-12-31T23:59:59Z"}
    line, note = build_site.downloads_html(counts)
    number, rest = words.split(" ")
    assert f'<span class="dl-n">{number}</span> {rest} of the installer since ' in line
    assert '<time datetime="2026-01-05">5\u00a0Jan\u00a02026</time>' in line
    assert '<time datetime="2026-12-31T23:59Z">31\u00a0Dec\u00a02026, 23:59\u00a0UTC</time>' in line
    assert build_site.downloads_html(None) == ("", "")


@pytest.mark.parametrize("bad", [{"total": -1}, {"total": True}, {"linux": 2000}, {"releases": 0},
                                 {"since": "2026-12-12T09:14:02+01:00"}, {"counted_at": None}, {"total": "1284"}])
def test_downloads_build_refuses_a_count_that_is_not_one(tmp_path, bad):
    with pytest.raises(SystemExit, match="downloads count|impossible numbers"):
        build_site.build(tmp_path / "out", BASE, installer=INSTALLER, qualified=NULLS,
                         downloads=_counts(tmp_path / "d.json", **bad))
    (tmp_path / "e.json").write_text('{"total": 3}')
    with pytest.raises(SystemExit, match="not a downloads count"):
        build_site.build(tmp_path / "out", BASE, installer=INSTALLER, qualified=NULLS, downloads=tmp_path / "e.json")


def test_downloads_build_takes_the_count_and_the_release_from_the_command_line(tmp_path, capsys):
    out = tmp_path / "site"
    served = build_site.stamped(build_site.INSTALLER.read_bytes(), build_site.load_qualified())   # the real installer
    tag = build_site.release_tag(build_site.installer_files(served, build_site.zip_date(build_site.load_qualified())))
    assert build_site.main(["--out", str(out), "--base-url", BASE, "--downloads", str(_counts(tmp_path / "d.json")),
                            "--release-tag", tag]) == 0
    assert json.loads((out / "downloads.json").read_text())["tag"] == tag
    assert "1,284" in (out / "get" / "index.html").read_text(encoding="utf-8")
    # the real installer and the real release/QUALIFIED.json: the release is named for what that file says
    version = json.loads((ROOT / "release" / "QUALIFIED.json").read_text())["version"]
    assert releases.main(["files", "--out", str(tmp_path / "rel")]) == 0
    what = f"Installer of NeuroSciFi {version}" if version else "Installer, development build"
    assert capsys.readouterr().out.splitlines()[-2:] == [tag, f"{what} ({tag.removeprefix('installer-')})"]


# ---- when a run deploys -------------------------------------------------------------------------------------------------

NEW = {"total": 12, "linux": 10, "mac": 2, "tag": "installer-aaaaaaaaaaaa", "inputs": "1" * 64,
       "counted_at": "2026-12-12T14:00:00Z"}
LIVE = {**NEW, "counted_at": "2026-12-12T13:45:00Z"}


@pytest.mark.parametrize("event,new,live,deploy", [
    ("push", None, None, True),
    ("workflow_dispatch", NEW, LIVE, True),
    ("schedule", NEW, LIVE, False),                                       # nothing changed: no pointless deploy
    ("schedule", NEW, {**LIVE, "total": 11, "linux": 9}, True),           # the count changed
    ("schedule", NEW, {**LIVE, "inputs": "2" * 64}, True),                # a push whose deployment failed: repaired
    ("schedule", NEW, {**LIVE, "tag": "installer-bbbbbbbbbbbb"}, True),   # another release on the page
    ("schedule", NEW, {**LIVE, "commit": "another"}, False),              # a commit outside the site's inputs: nothing
    ("schedule", NEW, {**LIVE, "counted_at": "2026-12-11T18:01:00Z"}, False),   # just under 20 h old: not yet
    ("schedule", NEW, {**LIVE, "counted_at": "2026-12-11T17:59:00Z"}, True),    # over 20 h: "Counted" kept honest
    ("schedule", NEW, {**LIVE, "counted_at": "yesterday"}, True),
    ("schedule", NEW, None, True),                                        # the live site shows no count
    ("schedule", None, LIVE, False),                                      # not counted: keep what is live
    ("schedule", NEW, {"message": "not json we wrote"}, True),
    ("schedule", NEW, ["a list"], True),
])
def test_downloads_scheduled_runs_deploy_only_when_something_changed(event, new, live, deploy):
    assert releases.should_deploy(event, new, live, NOW - dt.timedelta(minutes=7))[0] is deploy


def test_downloads_decide_command_prints_safe_step_outputs(tmp_path, capsys):
    (tmp_path / "new.json").write_text(json.dumps(NEW))
    (tmp_path / "live.json").write_text("<html>not found</html>")
    assert releases.main(["decide", "--event", "schedule", "--new", str(tmp_path / "new.json"),
                          "--live", str(tmp_path / "live.json")]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "deploy=true" and len(out) == 2
    assert json.loads(out[1].removeprefix("reason=")) == "the live site shows no count"
    assert releases.main(["decide", "--event", "schedule", "--new", str(tmp_path / "missing.json")]) == 0
    assert capsys.readouterr().out.startswith("deploy=false\nreason=\"")


def test_downloads_drafts_named_like_the_release_are_warned_about(tmp_path, capsys):
    listed = [release("installer-aaaaaaaaaaaa", draft=True, rid=7, **assets()),
              release("installer-bbbbbbbbbbbb", draft=True, rid=8, **assets()),
              release("installer-aaaaaaaaaaaa", rid=9, **assets())]
    warnings = releases.draft_warnings(listed, "installer-aaaaaaaaaaaa")
    assert len(warnings) == 1 and "id 7" in warnings[0] and "not counted" in warnings[0]
    (tmp_path / "all.json").write_text(json.dumps(listed))
    assert releases.main(["drafts", "--releases", str(tmp_path / "all.json"), "--tag", "installer-aaaaaaaaaaaa"]) == 0
    assert capsys.readouterr().out.count("::warning::") == 1


# ---- the workflow, and our own traffic ------------------------------------------------------------------------------------

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
SCANNED = [*WORKFLOWS,
           *sorted(p for p in (ROOT / "scripts").rglob("*") if p.suffix in {".py", ".sh", ".mjs", ".js", ".yml"}),
           *sorted((ROOT / "tests" / "e2e").rglob("*.py"))]
FETCH = re.compile(r"\b(curl|wget|urlopen|urlretrieve|Invoke-WebRequest|requests\.get|httpx|fetch|aria2c|goto|"
                   r"gh\s+release\s+download)\b")


def _logical_lines(text):
    """Lines with shell continuations (a trailing backslash) joined."""
    return re.sub(r"\\\n\s*", " ", text).splitlines()


def test_downloads_nothing_in_ci_fetches_a_release_file():
    """A release file fetched by CI would add to the count the page shows. The Pages smoke check reads the release's
    metadata (gh api .../releases/tags/TAG) and downloads only the site's own copies; the browser tests answer release
    requests themselves. Every workflow, every script under scripts/ and every browser test is searched."""
    assert WORKFLOWS and len(SCANNED) > 50, "the search saw almost nothing"
    found = []
    for path in SCANNED:
        text = path.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(_logical_lines(text), 1):
            if "releases/download" in line and FETCH.search(line):
                found.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
            if re.search(r"gh\s+release\s+download|browser_download_url", line):
                found.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
            if path.suffix == ".yml" and "application/octet-stream" in line:
                found.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
    assert found == []


def test_downloads_the_check_itself_catches_a_fetch():
    caught = [line for line in _logical_lines('curl -fsSLO \\\n  "https://github.com/o/r/releases/download/t/x.zip"\n'
                                              "echo releases/download is a path\n")
              if "releases/download" in line and FETCH.search(line)]
    assert len(caught) == 1


def test_downloads_e2e_tests_never_reach_github_for_a_release_file():
    # the browser tests answer every releases/download request themselves (page.route), so a click never reaches GitHub
    source = (ROOT / "tests" / "e2e" / "test_get_e2e.py").read_text(encoding="utf-8")
    assert 'page.route("**/releases/download/**"' in source


def _job(workflow, name):
    start = workflow.index(f"\n  {name}:\n")
    following = re.search(r"\n  [a-z-]+:\n", workflow[start + 1:])
    return workflow[start:start + 1 + following.start()] if following else workflow[start:]


def test_downloads_pages_workflow_scopes_the_write_token_to_the_release_job_on_main():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    release, build = _job(workflow, "release"), _job(workflow, "build")
    assert workflow.count("contents: write") == 1 and "contents: write" in release
    assert "contents: write" not in workflow[:workflow.index("\njobs:")]
    assert "contents: read" in build and "pages: read" in build and "pages: write" not in build
    assert "    if: github.ref == 'refs/heads/main' && needs.ci.outputs.sha != ''\n" in release
    not_main = _job(workflow, "not-main")
    assert "    if: github.ref != 'refs/heads/main'\n" in not_main and "exit 1" in not_main
    # the token reaches two steps of the release job (the installer's release, the source release), both after
    # setup-python, and no checkout keeps credentials on disk
    assert release.count("GH_TOKEN") == 2
    assert release.index("GH_TOKEN") > release.index("id: release") > release.index("setup-python")
    assert workflow.count("persist-credentials: false") == 4            # ci, release, build, smoke
    for line in re.findall(r"^\s*(?:- )?uses: .*$", workflow, re.M):
        assert re.fullmatch(r"\s*(?:- )?uses: [\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", line), line


def test_downloads_pages_workflow_makes_the_release_counts_and_refreshes_on_a_schedule():
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert 'cron: "7,22,37,52 * * * *"' in workflow
    release, build, rest = _job(workflow, "release"), _job(workflow, "build"), workflow[workflow.index("\n  deploy:"):]
    create = [line for line in _logical_lines(release) if "gh release create" in line]
    assert len(create) == 2 and all("--latest=false" in line for line in create)     # the installer's, the source's
    assert '--target "$SITE_SHA"' in create[0] and '--target "$qualified"' in create[1]
    assert "--clobber" not in workflow and "gh release upload" not in workflow and "gh release delete" not in workflow
    assert release.index("releases.py files") < release.index("releases.py drafts") < release.index(
        "gh release create") < release.index("releases.py verify") < release.index('echo "tag=$tag"')
    assert "tag: ${{ steps.release.outputs.tag }}" in release
    # a scheduled run warns instead of failing on GitHub's API, and does not deploy
    assert 'if [ "$GITHUB_EVENT_NAME" = schedule ]; then echo "::warning::' in release
    # but a release whose files are not this build's is an error on every run, scheduled ones included
    verify = [line for line in _logical_lines(release) if "releases.py verify " in line]
    assert len(verify) == 1 and verify[0].rstrip().endswith(
        """|| { echo "::error::the release $tag does not hold this build's files"; exit 1; }"""), verify
    assert "--annotate" not in workflow and 'token: ""' in release
    assert "needs: [ci, release]" in build and "RELEASE_TAG: ${{ needs.release.outputs.tag }}" in build
    assert '--repo "$GITHUB_REPOSITORY" --release-tag "$RELEASE_TAG" $COUNT_ARGS' in build
    assert 'gh api --paginate "repos/$GITHUB_REPOSITORY/releases?per_page=100"' in build
    assert "github.event_name != 'schedule' || steps.count.outputs.args != ''" in build
    links = build[build.index("check_links.py") - 200:build.index("check_links.py")]
    assert "github.event_name != 'schedule'" in links                    # no link check on a scheduled run
    assert "releases.py decide --event \"$GITHUB_EVENT_NAME\" --new _site/downloads.json" in build
    assert "deploy=false" in build                                       # the live site unreachable: no deploy
    assert "if: steps.decide.outputs.deploy == 'true'" in build
    assert "if: needs.build.outputs.deploy == 'true'" in rest
    smoke = _job(workflow, "smoke")
    assert "releases.py page-tag --page get.html" in smoke and "releases.py verify --release release.json" in smoke
    assert 'gh api "repos/$GITHUB_REPOSITORY/releases/tags/$tag"' in smoke
