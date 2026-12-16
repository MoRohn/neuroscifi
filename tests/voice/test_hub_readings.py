"""Provisional readings of an open utterance (docs/voice/STREAMING_AND_TRANSCRIPTS.md §2): every 0.5 s of new audio
while the utterance is under 8 s, then every 1 s; one reading of an utterance at a time, skipped while one runs; a
reading runs in its own thread, so the final chunk never waits behind one, and a reading that ends after the final
chunk, a release or a forget shows nothing."""
import threading

import pytest

from neuroscifi.voice import hub as vhub

from .conftest import OWNER, pcm, wait_for
from .test_hub_transcripts import events, start

BYTES = vhub.RATE * 2


@pytest.mark.parametrize("seconds,read_at,due", [
    (0.5, 0.0, False),        # under MIN_PROVISIONAL_SECONDS
    (0.6, 0.0, True),         # the first reading
    (1.06, 0.6, True),        # 0.46 s more: one chunk of a little under 0.5 s still counts
    (0.95, 0.6, False),       # 0.35 s more is not a chunk
    (7.9, 7.4, True),         # under 8 s: every 0.5 s
    (8.4, 7.9, False),        # 8 s and longer: every 1 s
    (8.9, 7.9, True),
])
def test_reading_due_every_half_second_then_every_second(seconds, read_at, due):
    assert vhub.reading_due(int(seconds * vhub.RATE) * 2, int(read_at * vhub.RATE) * 2) is due


class Gate:
    """A speech engine whose provisional readings wait for the test; the final reading (the whole utterance with its
    last chunk) does not."""
    def __init__(self, hub, final_seconds):
        self.calls, self.open, self.final_bytes = [], threading.Event(), int(final_seconds * BYTES)
        self.running = 0
        self.overlap = 0
        hub.fake.asr.transcribe = self.transcribe

    def transcribe(self, buf, rate=16000):
        provisional = len(buf) < self.final_bytes
        self.calls.append(("provisional" if provisional else "final", len(buf) / BYTES))
        if provisional:
            self.running += 1
            self.overlap = max(self.overlap, self.running)
            self.open.wait(5)
            self.running -= 1
        return {"text": f"heard {len(buf) / BYTES:.1f}", "latency": 0.01, "audio_seconds": len(buf) / BYTES}


def test_one_reading_at_a_time_skipped_while_it_runs_and_the_final_never_waits(hub):
    s = start(hub)
    gate = Gate(hub, final_seconds=2.6)
    assert hub.audio(s, OWNER, "u0001", 0, False, pcm(0.7))["status"] == "buffered"     # reading 1 starts and waits
    wait_for(lambda: gate.calls)
    for seq in (1, 2, 3):                                                             # 0.5 s each: due, but skipped
        assert hub.audio(s, OWNER, "u0001", seq, False, pcm(0.5))["status"] == "buffered"
    assert gate.calls == [("provisional", 0.7)] and gate.overlap == 1
    final = hub.audio(s, OWNER, "u0001", 4, True, pcm(0.4))     # 2.6 s: answered while reading 1 still waits
    assert final["status"] == "final" and final["text"] == "heard 2.6" and gate.running == 1
    gate.open.set()
    wait_for(lambda: gate.running == 0)
    hub.drain()
    seen = [(e["segment"]["status"], e["segment"]["text"]) for e in events(hub, s, kind="transcript")]
    assert seen == [("final", "heard 2.6")]          # reading 1 ended after the final chunk: never shown


def test_readings_are_numbered_and_the_next_starts_after_the_last_ended(hub):
    s = start(hub)
    gate = Gate(hub, final_seconds=99)
    gate.open.set()                                     # readings end at once
    hub.audio(s, OWNER, "u0002", 0, False, pcm(0.7))
    first = wait_for(lambda: events(hub, s, kind="transcript", wait=0))
    assert [(e["reading"], e["segment"]["text"]) for e in first] == [(1, "heard 0.7")]
    answer = hub.audio(s, OWNER, "u0002", 1, False, pcm(0.5))     # carries reading 1 and starts reading 2
    assert (answer["status"], answer["text"], answer["reading"]) == ("provisional", "heard 0.7", 1)
    wait_for(lambda: len(events(hub, s, kind="transcript", wait=0)) == 2)
    readings = [(e["reading"], e["segment"]["text"]) for e in events(hub, s, kind="transcript")]
    assert readings == [(1, "heard 0.7"), (2, "heard 1.2")]
    assert [c for c, _ in gate.calls] == ["provisional", "provisional"]


def test_a_released_utterance_shows_no_late_reading(hub):
    s = start(hub)
    gate = Gate(hub, final_seconds=99)
    hub.audio(s, OWNER, "u0003", 0, False, pcm(0.7))
    wait_for(lambda: gate.calls)
    hub.capture(s, OWNER, "release")                  # mic off: the open utterance is dropped
    gate.open.set()
    wait_for(lambda: gate.running == 0)
    hub.drain()
    assert events(hub, s, kind="transcript") == []


def test_a_failed_reading_is_told_on_the_next_chunk(hub):
    s = start(hub)
    hub.fake.asr.fail = "unreachable"
    hub.audio(s, OWNER, "u0004", 0, False, pcm(0.7))
    wait_for(lambda: not hub.sessions[s].utterances["u0004"]["reading"])
    assert hub.fake.asr.calls == 1
    assert hub.audio(s, OWNER, "u0004", 1, False, pcm(0.02)) == {"status": "provisional_failed", "error": "unreachable",
                                                                  "failures": 1}


def test_one_failed_reading_does_not_end_the_live_text_and_the_final_still_comes(hub):
    """hub._provisional: a failure clears the running reading whatever it was, and the next due reading clears the
    failure, so live text goes on; the final recognition is never blocked."""
    s = start(hub)
    hub.fake.asr.fail = "unreachable"
    hub.audio(s, OWNER, "u0005", 0, False, pcm(0.7))
    wait_for(lambda: not hub.sessions[s].utterances["u0005"]["reading"])
    small = hub.audio(s, OWNER, "u0005", 1, False, pcm(0.02))        # not due yet: told, as the first failure in a row
    assert small == {"status": "provisional_failed", "error": "unreachable", "failures": 1}
    hub.audio(s, OWNER, "u0005", 2, False, pcm(0.5))         # due again, and it fails again
    wait_for(lambda: not hub.sessions[s].utterances["u0005"]["reading"])
    assert hub.audio(s, OWNER, "u0005", 3, False, pcm(0.02))["failures"] == 2
    hub.fake.asr.fail = None
    hub.audio(s, OWNER, "u0005", 4, False, pcm(0.5))         # due again: a new reading starts, the failure is cleared
    assert hub.sessions[s].utterances["u0005"]["failed"] is None
    shown = wait_for(lambda: events(hub, s, kind="transcript", wait=0))
    assert [e["segment"]["status"] for e in shown] == ["provisional"]
    assert hub.sessions[s].utterances["u0005"]["failures"] == 0       # a reading that worked starts the count again
    final = hub.audio(s, OWNER, "u0005", 5, True, pcm(0.3))
    assert final["status"] == "final"


def test_a_reading_that_raises_anything_ends_only_itself(hub):
    s = start(hub)
    real = hub.fake.asr.transcribe
    calls = []

    def boom(buf, rate=16000):
        calls.append(len(buf))
        if len(calls) == 1:
            raise RuntimeError("decoder crashed")
        return real(buf, rate)
    hub.fake.asr.transcribe = boom
    hub.audio(s, OWNER, "u0006", 0, False, pcm(0.7))
    wait_for(lambda: calls and not hub.sessions[s].utterances["u0006"]["reading"])
    hub.audio(s, OWNER, "u0006", 1, False, pcm(0.5))
    wait_for(lambda: len(calls) == 2)
    final = hub.audio(s, OWNER, "u0006", 2, True, pcm(0.3))
    assert final["status"] == "final"
