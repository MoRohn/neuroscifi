"""What is said, by either side, reaches the entity's shape in the real pages (docs/presence/SEMANTIC_FORM.md), on the
console and on Pocket, in Chromium under the real CSP: the words go from the conversation bubble into the form inside
the page, the page asks only its own server what they are about, a draft is sent nowhere, and what is forgotten is gone."""
import json

from playwright.sync_api import expect

import nav
from test_bubble_e2e import CONSOLE, F, POCKET, console, finish, pocket_ask, pocket_page, replied, spark  # noqa: F401

HEARD = "([type, detail]) => window.__nsfVoice.client.dispatchEvent(new CustomEvent(type, {detail}))"
TALK = "() => window.__nsfPresence.living().talk"


# a relation is said by the body's own parts (SEMANTIC_FORM.md) or by two things it made (EXPRESSIVE_FORM.md), never by both
SHOWN = ("((r, s) => (t.relations.includes(r) && t.hold > 0.3) || (s?.relation === r && s.things >= 2))"
         "('%s', window.__nsfPresence.living().stage)")


def meaning_calls(page):
    calls = []
    page.on("request", lambda r: calls.append((r.url, r.post_data)) if r.url.endswith("/api/presence/meaning") else None)
    return calls


def until(page, what):
    page.wait_for_function(f"() => {{ const t = window.__nsfPresence?.living().talk; return Boolean(t && ({what})); }}", timeout=20_000)


def test_console_both_sides_of_a_talk_give_the_body_its_form(console, new_page):  # noqa: F811
    page = new_page(1440, 900)
    calls = meaning_calls(page)
    page.goto(console.url)
    nav.go(page, "voice")
    page.wait_for_function("() => Boolean(window.__nsfVoice && window.__nsfVoice.client)")
    nav.go(page, "presence")
    assert page.evaluate(TALK)["ideas"] == 0
    page.evaluate(HEARD, ["heard", {"utterance": "u1", "text": "The king rules the country.", "settled": "", "final": True}])
    until(page, SHOWN % "over")
    page.evaluate(HEARD, ["spoken", {"turn": "t1", "n": 0, "text": "The country needs the river.", "at": 0, "duration": 1}])
    until(page, "t.ideas >= 3 && " + SHOWN % "needs")
    assert calls and all(url.startswith(console.url.split("/?")[0].split("/#")[0].rstrip("/")) for url, _ in calls)
    assert page.evaluate("() => window.__nsfPresence.living().failures") == 0
    assert "king" not in json.dumps(page.evaluate("() => window.__nsfPresence.living()"))
    kept = page.evaluate("() => JSON.stringify([{...sessionStorage}, {...localStorage}])")
    assert "king rules" not in kept
    assert not page.problems, page.problems


def test_pocket_a_draft_is_sent_nowhere_and_unpairing_forgets_the_talk(spark, new_page):  # noqa: F811
    page = pocket_page(spark, new_page)
    calls = meaning_calls(page)
    page.locator("#objective").fill("Does the moon rule the sea, and does the sea need the wind?")
    until(page, "t.ideas > 0")
    page.wait_for_timeout(1500)
    assert calls == []
    q = "Does the moon rule the sea?"
    pocket_ask(page, q)
    finish(spark.instance, q, F.brief())
    replied(page, POCKET)
    until(page, "t.ideas > 0 && t.taken > 1")
    assert calls and all(len(body.encode()) <= 1024 for _, body in calls)
    assert not page.problems, page.problems
    nav.show(page, "#unpair")
    page.locator("#unpair").click()                 # the page starts again, so nothing said is left in it
    expect(page.locator("#linkstate")).to_have_text("Phone only")
    until(page, "(t.ideas === 0 && t.queued === 0)")
    # a request already on its way when the pairing ends is refused, as it should be, and the browser logs that
    assert [p for p in page.problems if "403 (Forbidden)" not in p] == []
