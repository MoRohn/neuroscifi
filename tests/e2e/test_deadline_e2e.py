"""Owner-only decision on scratch records. Exercise a retry and check the actual version chain."""
from contextlib import closing
import time

from playwright.sync_api import expect
from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge
from test_console_uat import Uat


def test_deadline_in_place(tmp_path, new_page):
    console = Uat(tmp_path)
    try:
        with closing(store.connect(console.path)) as db:
            original = knowledge.assert_fact(db, "Launch deadline is 2026-12-18.", time.time(), project="atlas")
            page = new_page(390, 844)
            page.goto(console.url)
            for accept in (False, True):
                page.locator("#askObjective").fill("We moved it to Monday.")
                page.locator("#askBtn").click()
                page.get_by_label("Monday, Dec 21, 2026").check()
                page.get_by_text("Review change", exact=True).click()
                page.get_by_text("View original source", exact=True).click()
                expect(page.locator(".deadline")).to_contain_text("Owner assertion")
                page.get_by_text("View original source", exact=True).click()
                if not accept:
                    page.get_by_text("Keep Friday").click()
                    expect(page.locator(".deadline")).to_contain_text("still uses Friday")
                    assert knowledge.row(db, original["id"])["status"] == "accepted"
                    assert len(knowledge.rows(db)) == 1
                    continue
                page.get_by_text("Change date").click()
                page.get_by_label("Proposed deadline").fill("2026-12-22")
                page.get_by_text("Review change", exact=True).click()
                page.route("**/api/web/deadline", lambda route: route.fulfill(status=503, json={"error": "offline"}), times=1)
                page.get_by_text("Update deadline").click()
                expect(page.locator(".deadline [role=alert]")).to_contain_text("try again")
                assert len(knowledge.rows(db)) == 1
                page.get_by_text("Update deadline").click()
                expect(page.locator(".deadline")).to_contain_text("now uses Tuesday, Dec 22")
                old = knowledge.row(db, original["id"])
                assert old["status"] == "superseded"
                assert knowledge.row(db, old["superseded_by"])["statement"] == "Launch deadline is 2026-12-22."
    finally:
        console.close()


def test_a_second_console_resolves_the_same_proposal(tmp_path, new_page):
    console = Uat(tmp_path)
    try:
        with closing(store.connect(console.path)) as db:
            knowledge.assert_fact(db, "Launch deadline is 2026-12-18.", time.time(), project="atlas")
            pages = [new_page(1280, 720), new_page(320, 568)]
            for page in pages:
                page.goto(console.url)
                page.locator("#askObjective").fill("We moved it to Monday.")
                page.locator("#askBtn").click()
                expect(page.get_by_text("Review change", exact=True)).to_be_disabled()
                page.get_by_label("Monday, Dec 21, 2026").check()
                page.get_by_text("Review change", exact=True).click()
            first, second = pages
            first.get_by_text("Update deadline").click()
            expect(first.locator(".deadline")).to_contain_text("now uses Monday")
            second.get_by_text("Update deadline").click()
            expect(second.locator(".deadline")).to_contain_text("record changed")
            second.get_by_text("Refresh deadline").click()
            second.get_by_label("Monday, Dec 28, 2026").check()
            second.get_by_text("Review change", exact=True).click()
            second.get_by_text("Keep Monday").click()
            expect(second.locator(".deadline")).to_contain_text("still uses Monday, Dec 21")
            assert len(knowledge.rows(db)) == 2
    finally:
        console.close()
