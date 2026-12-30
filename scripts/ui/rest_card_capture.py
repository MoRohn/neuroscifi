#!/usr/bin/env python3
"""The pictures of the console's Rest card in docs/guide/REST.md, light and dark.

    PYTHONPATH=src python scripts/ui/rest_card_capture.py [--out DIR]

The state is made by the product's own code on a scratch individual in a temporary folder: Rest is on, a scripted model
carries three requests of one wording in an allowed folder, and a Rest period learns the procedure from them
(tests/growth/chainkit.py, whose clocks the script moves; the card's browser tests use the same). The owner console then
serves it on a free loopback port. The checks for host paths and names are those of readme_screenshots.py. Needs
Chromium and ImageMagick (`magick`)."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

os.environ["TZ"] = "UTC"                            # the card's times say nothing about this machine
time.tzset()

from playwright.sync_api import expect, sync_playwright  # noqa: E402
import pytest  # noqa: E402

import readme_screenshots as shots  # noqa: E402

sys.path.insert(0, str(shots.ROOT / "tests" / "growth"))
import chainkit  # noqa: E402
from neuroscifi.console.server import ConsoleServer  # noqa: E402

WIDTH = 900


def capture(browser, url, theme, path):
    ctx = shots.context(browser, WIDTH, 900, theme)
    page = ctx.new_page()
    page.goto(url)
    expect(page.locator("#h-presence")).to_be_visible()
    shots.console_go(page, "growth", None)
    card = page.locator(".restcard")
    expect(card).to_contain_text("A procedure to organize in your folders")
    expect(page.locator("html[data-view='growth'][data-inflight='0']")).to_have_count(1)
    shots.mask(page, [["#instanceId", "demo"]])
    # the window: the header with the entity, the card whole, and 12 px of the page under it
    top = page.evaluate(shots.BELOW_HEADER)
    page.set_viewport_size({"width": WIDTH, "height": int(top + card.bounding_box()["height"] + 12)})
    card.evaluate(f"e => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - {shots.BELOW_HEADER})")
    shots.settle(page, 900)
    shots.snap(page, path, path.stem)
    ctx.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=shots.ROOT / "docs" / "guide" / "assets")
    out = ap.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        world = chainkit.World(Path(folder), patch, enabled=True)
        world.three()
        world.rested()
        chainkit.in_use_once(world)
        server = ConsoleServer(world.path, 0, token="rest-card-" + "r" * 32, clock=world.clock)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = shots.chromium(pw)
                for theme in shots.THEMES:
                    raw = Path(folder) / f"rest-card-{theme}.png"
                    capture(browser, server.url, theme, raw)
                    subprocess.run(["magick", str(raw), "-strip", "-quality", "82", "-define", "webp:method=6",
                                    str(out / f"{raw.stem}.webp")], check=True, timeout=120)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
