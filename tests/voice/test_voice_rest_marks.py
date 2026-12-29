"""O1, voice: each final utterance and typed turn is the person speaking; session writes, polling, partial audio and
noise are nobody. Rest off: nothing is written."""
from contextlib import closing
import time

import pytest

from .conftest import OWNER, pcm, pocket_principal
from .test_hub_transcripts import start
from neuroscifi.instance import store
from neuroscifi.rest import config, observe, run


def turn_on(path):
    with closing(store.connect(path)) as db, store.write(db):
        config.write_row(db, config.RestConfig(enabled=True), time.time(), by="owner:cli")


def marks(path):
    with closing(store.connect(path)) as db:
        return {(k["person"], k["modality"]) for k in observe.marks(db)}


@pytest.fixture(autouse=True)
def clocks(monkeypatch):
    monkeypatch.setattr(run, "moment", lambda clock=None: run.Moment(time.time(), 1000.0, 1500.0, "boot-1"))


def settled(hub, path, expected):
    for _ in range(200):
        if marks(path) == expected:
            break
        time.sleep(0.02)
    time.sleep(0.1)
    assert marks(path) == expected


def test_a_final_utterance_is_the_owner_speaking(hub, instance):
    sid = start(hub)
    turn_on(instance)
    hub.audio(sid, OWNER, "utt-0001", 0, True, pcm())
    settled(hub, instance, {("owner", "voice")})


def test_a_typed_turn_of_a_pocket_voice_session_is_its_family(hub, instance):
    principal = pocket_principal()
    principal = type(principal)(**{**principal.__dict__, "person": "fam-digest"})
    sid = start(hub, principal)
    turn_on(instance)
    hub.text(sid, principal, "hello there")
    settled(hub, instance, {("fam-digest", "voice")})


def test_a_session_its_events_and_partial_audio_are_nobody(hub, instance):
    turn_on(instance)
    sid = start(hub)
    hub.audio(sid, OWNER, "utt-0002", 0, False, pcm(0.3))
    hub.events(sid, OWNER, 0, wait=0)
    hub.status(OWNER, sid)
    hub.client_status(sid, OWNER, speaking=False)
    settled(hub, instance, set())


def test_noise_is_nobody(hub, instance):
    sid = start(hub)
    turn_on(instance)
    hub.fake.asr.script = [""]
    hub.audio(sid, OWNER, "utt-0003", 0, True, pcm())
    settled(hub, instance, set())


def test_speech_writes_nothing_with_rest_off(hub, instance):
    sid = start(hub)
    hub.audio(sid, OWNER, "utt-0004", 0, True, pcm())
    settled(hub, instance, set())
