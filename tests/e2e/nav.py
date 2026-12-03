"""Navigation for the browser tests, driven by the one destination table (src/neuroscifi/presence/web/destinations.mjs;
docs/ui/PRESENCE_ARCHITECTURE.md §3.5). `go(page, dest)` opens a destination by its id: on a page with the shared shell
(the console since package 3B) it opens the menu and activates `[data-dest="<id>"]`; on Pocket before package 3C it
clicks Pocket's section link, or sets the address when the page has the section but no link. The console has no
sidebar (`#nav`) any more: a console page without the menu button is an error, never a reason to look for one. Then it
waits as the existing `go()` helpers do. The table is read from the module through node, never copied here."""
from functools import lru_cache
import json
from pathlib import Path
import subprocess

from playwright.sync_api import expect

MODULE = Path(__file__).resolve().parents[2] / "src" / "neuroscifi" / "presence" / "web" / "destinations.mjs"


@lru_cache(maxsize=1)
def destinations():
    """Every destination of both apps, as destinations.mjs exports them."""
    script = (f"import {{ DESTINATIONS }} from {json.dumps(MODULE.as_uri())};"
              "process.stdout.write(JSON.stringify(DESTINATIONS));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60,
                         check=True)
    return tuple(json.loads(out.stdout))


def entry(app, dest):
    """The destination `dest` of `app` ('console' or 'pocket'); KeyError when the app has none."""
    for e in destinations():
        if e["app"] == app and e["id"] == dest:
            return e
    raise KeyError(f"{app} has no destination {dest!r}")


def current(page):
    """The current destination's id (html[data-view]), or None on a page that does not say (Pocket before 3C)."""
    return page.locator("html").get_attribute("data-view")


def go(page, dest):
    """Open destination `dest` of the page's app and wait until it has settled."""
    app = page.locator("html").get_attribute("data-app")
    e = entry(app, dest)
    if page.locator("#menuBtn").count():
        page.locator("#menuBtn").click()
        page.locator(f"#menu [data-dest='{dest}']").click()
        # settled includes the menu's close: choosing the page already open changes no address, so nothing below
        # would wait while the menu still fades out over the page
        expect(page.locator("#menu")).to_be_hidden()    # a closed <dialog> (no eval: the pages' CSP forbids it)
    elif app == "console":
        raise AssertionError("the console has no menu button (#menuBtn): since package 3B every page is reached "
                             "through the menu")
    else:
        link = page.locator(f"nav a[href='{e['hash']}']")
        if link.count() and link.first.is_visible():
            link.first.click()
        elif any(page.locator(f"#{s}").count() for s in e["sections"]):
            page.evaluate("hash => { location.hash = hash; }", e["hash"])
        else:
            raise AssertionError(f"{app} has no {dest!r} on this page yet (the shell packages add it)")
    html = page.locator("html")
    if html.get_attribute("data-view") is not None or page.locator("#menuBtn").count():
        expect(page.locator(f"html[data-view='{dest}']")).to_have_count(1)
    if html.get_attribute("data-inflight") is not None:
        expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    shown = [s for s in e["sections"] if page.locator(f"#{s}").count()]
    if shown:
        expect(page.locator(f"#{shown[0]}")).to_be_visible()
    for s in shown:
        expect(page.locator(f"#{s} [aria-busy='true']")).to_have_count(0)
