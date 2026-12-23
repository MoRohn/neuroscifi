"""ADR-043 in a real Chromium: the console's Add a phone, the phone setup page and pairing from the QR code's URL.

The Spark side is real: a Pocket bridge with a private CA and a server certificate (pocket/tls.py), its plain-HTTP
setup page and its control socket, and an owner console pointed at the bridge's database. The "phone" is a second
browser context with an iPhone or Android user agent. Whether it trusts the Spark is emulated with Playwright's
ignore_https_errors (a real phone trusts the CA after installing it, which no browser automation can do); the QR
codes are not scanned with a camera: the test opens the URLs they encode, read from the console's API.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import socket
import threading
import time

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store
from neuroscifi.pocket import server as bridge, tls

IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.1 Mobile/15E148 Safari/604.1")
ANDROID = ("Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile "
           "Safari/537.36")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# The scratch bridge's example host name (the README's example, never this computer's): the console's two codes
# encode it, and scripts/ui/readme_screenshots.py refuses an Add a phone capture whose codes encode anything else
# but loopback.
EXAMPLE_HOST = "mymachine.local"


class Spark:
    def __init__(self, folder: Path, monkeypatch):
        run = Path(f"/tmp/nsf-e2e-{os.getpid()}-{time.monotonic_ns() % 10**6}")
        run.mkdir(mode=0o700)
        self.run = run
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
        out = tls.init(folder / "tls", [EXAMPLE_HOST, "127.0.0.1"], ca_dir=folder / "ca")
        ca = folder / "neuroscifi-ca.crt"
        tls.export_ca(ca, ca_dir=folder / "ca", der=True)
        self.db = folder / "ind.sqlite"
        with closing(store.create(self.db, time.time())):
            pass
        self.pocket_db = folder / "ind.pocket.sqlite"
        self.port, self.setup_port = free_port(), free_port()
        argv = ["--db", str(self.pocket_db), "--bind", "127.0.0.1", "--port", str(self.port), "--cert",
                out["files"]["fullchain"], "--key", out["files"]["privkey"], "--setup-port", str(self.setup_port),
                "--ca-file", str(ca)]
        self.bridges = []
        self.bridge_thread = threading.Thread(target=bridge.main, args=(argv,),
                                              kwargs={"started": self.bridges.append}, daemon=True)
        self.bridge_thread.start()
        deadline = time.monotonic() + 15
        while True:
            try:
                bridge.invitation_status(self.pocket_db, "0" * 16)
                break
            except OSError:
                assert time.monotonic() < deadline, "the bridge did not start"
                time.sleep(0.05)
        self.console = ConsoleServer(self.db, 0, pocket_db=self.pocket_db)
        threading.Thread(target=self.console.serve_forever, daemon=True).start()

    def close(self):
        self.console.shutdown()
        self.console.server_close()
        for server in self.bridges:              # as a service stop: main() closes its sockets and threads
            server.shutdown()
        self.bridge_thread.join(15)
        for f in self.run.rglob("*"):
            if not f.is_dir():
                f.unlink()
        for d in sorted(self.run.rglob("*"), reverse=True):
            d.rmdir()
        self.run.rmdir()


@pytest.fixture
def spark(tmp_path, monkeypatch):
    s = Spark(tmp_path, monkeypatch)
    yield s
    s.close()


def phone(new_page, agent, trusted, **options):
    return new_page(390, 844, user_agent=agent, is_mobile=True, has_touch=True, ignore_https_errors=trusted, **options)


# Emulated trust (ignore_https_errors) covers page loads and fetches, but Chromium still refuses to register a service
# worker from a certificate it does not itself trust. A phone that installed the CA trusts it, so Pocket's offline
# shell registers there; here that one message is expected and nothing else may appear.
SW_UNTRUSTED = {"An unknown error occurred when fetching the script.",
                "An SSL certificate error occurred when fetching the script."}


def problems(page):
    return [p for p in page.problems if p not in SW_UNTRUSTED]


def test_add_a_phone_from_the_console_to_a_paired_phone(spark, new_page):
    SHOTS.mkdir(exist_ok=True)
    desk = new_page(1280, 900)
    desk.goto(spark.console.url)
    nav.go(desk, "phones")
    assert desk.url.startswith("http://neurosf.localhost:")
    expect(desk.locator("#h-phones")).to_have_text("Add a device")
    expect(desk.locator("#phoneStatus")).to_contain_text("This computer only")
    expect(desk.locator("#qrSetup")).to_be_hidden()
    desk.locator(".connection-help summary").click()
    expect(desk.locator(".network-help")).to_be_hidden()
    expect(desk.locator(".timeout-tip")).to_be_hidden()
    setup_url = desk.locator("#setupUrl").inner_text()
    app = desk.locator("#appUrl").inner_text()
    assert setup_url == f"http://127.0.0.1:{spark.setup_port}/neurosf/setup"
    assert app == f"https://127.0.0.1:{spark.port}/neurosf/pair"
    expect(desk.locator("#caPrint")).to_have_text(re.compile(r"^([0-9A-F]{4} ){15}[0-9A-F]{4}$"))
    assert desk.locator("#caCheck").text_content() == desk.locator("#caPrint").text_content()
    page = phone(new_page, IPHONE, trusted=True)
    page.goto(app + "#pair=" + spark.bridges[0].invitation)
    # The page's first statement removes it (mobile.js). Wait for that instead of reading the address at one instant:
    # on a loaded runner `goto` can return a moment before the module has run. It must be gone within two seconds.
    # Since package 3C the address keeps a page, Your machine (#spark), where the invitation is finished; never the code.
    page.wait_for_function("() => location.hash === '#spark'", timeout=2000)
    assert "pair=" not in page.url, "the code is removed from the address bar at once"
    expect(page.locator("#pairhelp")).to_have_text("This device was invited to pair with your machine. Tap Pair to finish.")
    expect(page.locator("#spark")).to_have_class(re.compile("invited"))
    expect(page.locator("#pairnudge")).to_be_hidden()
    page.screenshot(path=str(SHOTS / "phones-pocket-invited.png"))
    page.locator("#pairform button").click()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    expect(desk.locator("#phoneDone")).to_be_visible(timeout=10_000)       # the console notices by itself
    desk.screenshot(path=str(SHOTS / "phones-console-paired.png"))
    expect(desk.locator("#phoneStatus")).to_have_text("Paired.")
    expect(desk.locator("#phoneCodes")).to_be_hidden()
    # another phone, without a camera: the code typed by hand, in its groups of four
    desk.locator("#phoneAnother").click()
    expect(desk.locator("#phoneStatus")).to_contain_text("This computer only")
    code = desk.locator("#pairCode").inner_text()
    assert " " in code
    second = phone(new_page, ANDROID, trusted=True)
    second.goto(app.split("/neurosf")[0])
    expect(second.locator("#pairnudge")).to_be_visible()                     # unpaired: where pairing starts
    second.locator("#pairnudge a").click()                                   # the nudge's link opens Your machine (3C)
    expect(second.locator("html[data-view='spark']")).to_have_count(1)
    second.locator("#code").fill(code)
    second.locator("#pairform button").click()
    expect(second.locator("#linkstate")).to_have_text("Paired with your machine")
    expect(desk.locator("#phoneDone")).to_be_visible(timeout=10_000)
    expect(second.locator("#pairnudge")).to_be_hidden()
    assert desk.problems == [] and problems(page) == [] and problems(second) == []


def test_the_setup_page_guides_an_iphone_until_it_trusts_the_spark(spark, new_page, tmp_path):
    bridge.request_invitation(spark.pocket_db)                # what the console's Add a phone does
    untrusted = phone(new_page, IPHONE, trusted=False)
    untrusted.goto(f"http://127.0.0.1:{spark.setup_port}/")
    expect(untrusted.locator("h1")).to_have_text("Set up Pocket")
    expect(untrusted.locator("li[data-os=ios]")).to_have_count(2)
    for step in untrusted.locator("li[data-os=ios]").all():
        expect(step).to_be_visible()
    expect(untrusted.locator("li[data-os=android]")).to_be_hidden()
    expect(untrusted.locator("#download")).to_have_attribute("href", "/neuroscifi-ca.crt")
    expect(untrusted.locator("#trust")).to_contain_text("The secure connection isn’t ready yet")
    expect(untrusted.locator(".secure-help")).to_be_visible()
    expect(untrusted.locator(".secure-port")).to_have_text(f"TCP {spark.port}")
    expect(untrusted.locator("#next")).to_be_hidden()
    assert untrusted.locator("#fingerprint").count() == 0          # unauthenticated page: the console shows it
    SHOTS.mkdir(exist_ok=True)
    untrusted.screenshot(path=str(SHOTS / "phones-setup-iphone.png"), full_page=True)
    with untrusted.expect_download() as download:
        untrusted.locator("#download").click()
    assert download.value.suggested_filename == "neuroscifi-ca.crt"
    # save_as, not path(): a remote browser (WebKit runs in a container, ADR-107) has no local path for the download;
    # Playwright streams it here in both engines
    saved = tmp_path / "neuroscifi-ca.crt"
    download.value.save_as(saved)
    assert saved.read_bytes()[:1] == b"\x30"
    trusted = phone(new_page, ANDROID, trusted=True, bypass_csp=True)   # bypass only so axe can be injected
    trusted.goto(f"http://127.0.0.1:{spark.setup_port}/")
    expect(trusted.locator("li[data-os=android]")).to_be_hidden()
    expect(trusted.locator("li[data-os=ios]")).to_have_count(2)
    expect(trusted.locator("#trust")).to_have_text("Secure connection ready.")
    expect(trusted.locator(".secure-help")).to_be_hidden()
    expect(trusted.locator("#next")).to_be_visible()
    expect(trusted.locator("#step-check")).to_have_attribute("data-trusted", "true")
    trusted.screenshot(path=str(SHOTS / "phones-setup-android-trusted.png"), full_page=True)
    trusted.add_script_tag(path=str(AXE))
    result = trusted.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa']})")
    assert result["violations"] == [], json.dumps(result["violations"], indent=1)[:3000]
    assert untrusted.problems in ([], ) or all("Failed to load resource" in p or "ERR_CERT" in p
                                               for p in untrusted.problems)
    assert trusted.problems == []


def test_console_add_a_phone_when_pocket_is_not_running(tmp_path, new_page):
    db = tmp_path / "ind.sqlite"
    with closing(store.create(db, time.time())):
        pass
    console = ConsoleServer(db, 0, pocket_db=tmp_path / "none.sqlite")
    threading.Thread(target=console.serve_forever, daemon=True).start()
    try:
        page = new_page(1280, 900, bypass_csp=True)                    # bypass only so axe can be injected
        page.goto(console.url)
        nav.go(page, "phones")
        expect(page.locator("#phoneStopped")).to_be_visible()
        expect(page.locator("#phoneStopped")).to_contain_text("nsf start")
        expect(page.locator("#phoneCodes")).to_be_hidden()
        page.add_script_tag(path=str(AXE))
        result = page.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa']})")
        assert result["violations"] == [], json.dumps(result["violations"], indent=1)[:3000]
        assert page.problems == []
    finally:
        console.shutdown()
        console.server_close()


def test_qr_switch_and_retry_after_network_failure(spark, new_page, monkeypatch):
    # Keep all network traffic on loopback. Exercise the LAN presentation with the
    # actual code, addresses, certificate, expiry and status from the live service.
    original = bridge.invitation_reply
    monkeypatch.setattr(bridge, "invitation_reply", lambda *a: {**original(*a), "local_only": False})
    desk = new_page(1280, 900)
    desk.goto(spark.console.url)
    nav.go(desk, "phones")
    expect(desk.locator("#qrSetup svg.qr")).to_be_visible()
    expect(desk.locator("#qrPair svg.qr")).to_be_hidden()
    expect(desk.locator("#phoneStatus")).to_have_text("Waiting for your device…")
    SHOTS.mkdir(exist_ok=True)
    desk.screenshot(path=str(SHOTS / "phones-console.png"), full_page=True)
    app = desk.locator("#appUrl").inner_text()
    code = spark.bridges[0].invitation
    from neuroscifi.console.phones import qr_rows
    for slot, link in (("#qrSetup", desk.locator("#setupUrl").inner_text()), ("#qrPair", app + "#pair=" + code)):
        if slot == "#qrPair":
            desk.locator("#showPair").click()
            expect(desk.locator("#qrSetup svg.qr")).to_be_hidden()
        box = desk.locator(f"{slot} svg.qr").bounding_box()
        assert box["width"] >= 200 and abs(box["width"] - box["height"]) < 1, box
        assert desk.locator(f"{slot} .qr-fg").evaluate("e => getComputedStyle(e).fill") == "rgb(0, 0, 0)"
        # Verify the actual rendered modules and four-module quiet zone.
        assert desk.locator(f"{slot} .qr-fg").get_attribute("d") == "".join(
            f"M{x + 4} {y + 4}h1v1h-1z" for y, row in enumerate(qr_rows(link))
            for x, bit in enumerate(row) if bit == "1")
    desk.set_viewport_size({"width": 320, "height": 760})
    expect(desk.locator(".timeout-tip")).to_be_visible()
    desk.locator(".connection-help summary").click()
    expect(desk.locator(".network-help")).to_be_visible()
    expect(desk.locator(".setup-port dd")).to_have_text(f"TCP {spark.setup_port}")
    expect(desk.locator(".app-port dd")).to_have_text(f"TCP {spark.port}")
    expect(desk.locator(".network-help")).to_contain_text("sudo ufw status verbose")
    assert desk.evaluate("document.documentElement.scrollWidth <= innerWidth")
    desk.locator("#showSetup").click()
    expect(desk.locator("#qrSetup svg.qr")).to_be_visible()
    nav.go(desk, "overview")
    nav.go(desk, "phones")
    assert spark.bridges[0].invitation == code
    page = phone(new_page, IPHONE, trusted=True)
    page.goto(app + "#pair=" + code)
    expect(page.locator("#code")).to_have_value(code)
    page.route("**/api/pair", lambda route: route.abort(), times=1)
    page.locator("#pairform button").click()
    expect(page.locator("#message")).to_contain_text("Could not reach")
    expect(page.locator("#code")).to_have_value(code)
    with page.expect_request("**/api/pair") as sent:
        page.locator("#pairform button").click()
    assert sent.value.post_data_json == {"code": code, "via": "invitation"}
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    expect(desk.locator("#phoneDone")).to_be_visible()
    expect(desk.locator("#pairCode")).to_be_empty()
    expect(desk.locator("#phoneOwnNo")).to_be_focused()


def test_computer_setup_to_kept_pairing_and_revocation(spark, new_page):
    desk = new_page(1180, 800)
    desk.goto(spark.console.url)
    nav.go(desk, "phones")
    expect(desk.locator("#pairCode")).to_have_text(re.compile(r"[A-Z2-9]{4} [A-Z2-9]{4}"))
    other = new_page(1024, 768, ignore_https_errors=True)
    other.goto(desk.locator("#setupUrl").inner_text())
    other.locator("#next a").click()
    expect(other.locator("#code")).to_be_visible()
    expect(other.locator("#pairhelp")).to_contain_text("Menu → Add a device")
    expect(other.locator("#pairform")).to_contain_text("Show new codes")
    assert other.url.endswith("/neurosf#spark")
    other.locator("#code").fill(desk.locator("#pairCode").inner_text().lower())
    other.locator("#pairform button").click()
    other.locator("#keepyes").click()
    expect(other.locator("#pairhelp")).to_contain_text("This device stays paired")
    expect(other.locator("#pairform .counter")).to_be_hidden()
    desk.locator("#phoneOwnNo").click()
    expect(desk.locator("#phoneOwnSaid")).to_contain_text("private history")
    other.reload()
    expect(other.locator("#linkstate")).to_have_text("Paired with your machine")
    desk.locator("#phoneDevices button").click()
    desk.get_by_role("dialog").get_by_role("button", name="Unpair", exact=True).click()
    expect(desk.locator("#phoneDevices")).to_contain_text("No devices paired")
    expect(desk.locator("#phoneDone")).to_be_hidden()
    other.locator("#refresh").click()
    expect(other.locator("#linkstate")).to_contain_text("pair again")


def test_setup_recovers_after_window_reopens_and_checks_http_status(spark, new_page):
    page = new_page(820, 1180, user_agent=IPHONE.replace("iPhone", "Macintosh"), has_touch=True,
                    is_mobile=True, ignore_https_errors=True)
    page.route("**/icon.svg", lambda route: route.fulfill(status=404, content_type="image/svg+xml",
                                                             headers={"Access-Control-Allow-Origin": "*"}))
    page.goto(f"http://127.0.0.1:{spark.setup_port}/neurosf/setup")
    expect(page.locator("#closed")).to_be_visible()
    expect(page.locator("#download")).not_to_have_attribute("href", "/neuroscifi-ca.crt")
    assert page.locator("html").get_attribute("data-os") == "ios"
    bridge.request_invitation(spark.pocket_db)
    expect(page.locator("#download")).to_have_attribute("href", "/neuroscifi-ca.crt")
    expect(page.locator("#next")).to_be_hidden()
    expect(page.locator(".secure-help")).to_be_visible()
    expect(page.locator(".secure-port")).to_have_text(f"TCP {spark.port}")
    page.unroute("**/icon.svg")
    expect(page.locator("#next")).to_be_visible()
    expect(page.locator(".secure-help")).to_be_hidden()


def test_setup_does_not_mistake_a_network_failure_for_a_closed_window(spark, new_page):
    bridge.request_invitation(spark.pocket_db)
    page = new_page(320, 740, ignore_https_errors=True)
    page.route("**/setup.json", lambda route: route.fulfill(status=503))
    page.goto(f"http://127.0.0.1:{spark.setup_port}/neurosf/setup")
    expect(page.locator("#trust")).to_contain_text("Can’t reach your computer")
    expect(page.locator("#closed")).to_be_hidden()
    expect(page.locator(".secure-help")).to_be_hidden()
    expect(page.locator("#download")).not_to_have_attribute("href", "/neuroscifi-ca.crt")
    page.unroute("**/setup.json")
    expect(page.locator("#next")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
