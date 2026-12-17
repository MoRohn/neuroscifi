"""Day 1 package 6 (UAT-12, DAY1-L05): every model call counts as activity, not only a streamed one.

Live, the reading of a message (a structured, unstreamed call) took up to 13.7 s while the figure said "Present and
ready": the gateway registered only streamed calls with presence.activity."""
import threading
import time

from neuroscifi.presence import activity


def test_an_unstreamed_call_is_visible_while_it_runs(gateway, fake):
    fake.replies.append({"content": '{"r": "casual few"}', "delay": 0.6})
    seen = []

    def watch():
        end = time.monotonic() + 3
        while time.monotonic() < end and not seen:
            seen.extend(e for e in activity.snapshot() if e["purpose"] == "conversation_read")
            time.sleep(0.02)
    t = threading.Thread(target=watch)
    t.start()
    gateway.chat([{"role": "user", "content": "x"}], purpose="conversation_read")
    t.join()
    assert seen and seen[0]["subsystem"] == "reasoning" and seen[0]["activity"] == "reasoning", seen
    assert not [e for e in activity.snapshot() if e["purpose"] == "conversation_read"]      # gone once it ends
