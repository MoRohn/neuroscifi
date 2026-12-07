"""The speech services' rows (V1-V5), as voice/engines.py uses them (WhisperASR, KokoroTTS)."""
from __future__ import annotations

import struct
import uuid

from . import client
from .client import Result

SILENCE = b"\x00\x00" * 12000          # 0.5 s of silence, 16-bit mono
SILENCE_RATE = 24000
SENTENCE = "This is a short test of the speech service."
SAMPLE_RATE = 24000                     # engines.TTS_SAMPLE_RATE, deploy/voice/tts_server.py SAMPLE_RATE
NO_SECONDS = "the reply does not say how long the audio lasts (X-Audio-Seconds is missing or not above 0)"


def transcription_body(model: str, pcm: bytes, rate: int, language: str = "en") -> tuple[bytes, str]:
    """(body, boundary): the multipart request WhisperASR.transcribe sends, byte for byte."""
    from ...voice import engines
    boundary = uuid.uuid4().hex
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
             for k, v in (("model", model), ("language", language), ("temperature", "0"),
                          ("response_format", "json"))]
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"u.wav\"\r\n"
                 f"Content-Type: audio/wav\r\n\r\n".encode() + engines.wav(pcm, rate) + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), boundary


def _asr_model() -> str:
    from ...voice import config as vconfig
    return vconfig.DEFAULTS["asr_model"]


def _json(reply):
    try:
        return reply.json()
    except ValueError:
        return None


def _wav_format(data: bytes):
    """(channels, rate, bits) of a PCM WAV, or None when it is not one."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    at = 12
    for _ in range(64):
        if at + 8 > len(data):
            return None
        name, size = data[at:at + 4], struct.unpack("<I", data[at + 4:at + 8])[0]
        if name == b"fmt " and size >= 16 and at + 24 <= len(data):
            fmt, channels, rate, _, _, bits = struct.unpack("<HHIIHH", data[at + 8:at + 24])
            return (channels, rate, bits) if fmt == 1 else None
        at += 8 + size + (size & 1)
    return None


def _seconds(reply):
    try:
        return float(reply.headers.get("x-audio-seconds", ""))
    except ValueError:
        return None


def _speak(ctx, text):
    from ...voice import config as vconfig
    return ctx.post("/v1/audio/speech", {"input": text, "voice": vconfig.VOICES[0], "speed": 1.0,
                                         "response_format": "wav"})


def check_v1(ctx) -> Result:
    body, boundary = transcription_body(_asr_model(), SILENCE, SILENCE_RATE)
    reply = ctx.post_multipart("/v1/audio/transcriptions", body, boundary)
    data = _json(reply)
    shape = client.shape(data) if isinstance(data, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("sending a short recording", reply.status), shape)
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        return Result("fail", "the reply holds no transcribed text", shape)
    return Result("pass", "", shape)


def check_v2(ctx) -> Result:
    if ctx.health.status != 200:
        return Result("fail", client.gave("the health check (/health)", ctx.health.status))
    reply = ctx.get("/v1/models")
    data = _json(reply)
    shape = client.shape(data) if isinstance(data, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("asking for the list of models (/v1/models)", reply.status), shape)
    listed = data.get("data") if isinstance(data, dict) else None
    ids = [m.get("id") for m in listed if isinstance(m, dict)] if isinstance(listed, list) else []
    if _asr_model() not in ids:
        return Result("fail", f"the service's list of models (/v1/models) lacks {client.bounded_id(_asr_model())}",
                      shape)
    return Result("pass", "", shape)


def check_v3(ctx) -> Result:
    from ...voice import engines
    reply = _speak(ctx, engines.speakable(SENTENCE))
    if reply.status != 200:
        return Result("fail", client.gave("asking it to speak a sentence", reply.status))
    found = _wav_format(reply.body)
    if found is None:
        return Result("fail", "the reply is not WAV audio")
    channels, rate, bits = found
    if (channels, rate, bits) != (1, SAMPLE_RATE, 16):
        return Result("fail", f"the audio is {rate} Hz, {bits}-bit, {channels} channels; "
                              f"{SAMPLE_RATE} Hz, 16-bit, 1 channel is needed")
    seconds = _seconds(reply)
    if seconds is None or seconds <= 0:
        return Result("fail", NO_SECONDS)
    return Result("pass")


def check_v4(ctx) -> Result:
    """Ready as KokoroTTS.health decides it: /health answers 200 with a JSON object whose status is "ready", and
    /v1/voices answers. Stricter (rows.json `differs`): every voice the product offers is listed."""
    from ...voice import config as vconfig
    data = _json(ctx.health)
    shape = client.shape(data) if isinstance(data, dict) else {}
    if ctx.health.status != 200:
        return Result("fail", client.gave("the health check (/health)", ctx.health.status) + ", so the product "
                                          "counts speech synthesis as not ready", shape)
    if not isinstance(data, dict):
        return Result("fail", "the health check's reply is not readable (not a JSON object)", shape)
    if data.get("status") != "ready":
        return Result("fail", "the service does not say it is ready (its health status is not \"ready\"), so the "
                              "product does not use it", shape)
    reply = ctx.get("/v1/voices")
    voices = _json(reply)
    if reply.status != 200:
        return Result("fail", client.gave("asking for the list of voices (/v1/voices)", reply.status), shape)
    listed = voices.get("voices") if isinstance(voices, dict) else None
    missing = [v for v in vconfig.VOICES if not isinstance(listed, list) or v not in listed]
    if missing:
        return Result("fail", f"the list of voices lacks {len(missing)} of the {len(vconfig.VOICES)} the product "
                              "offers", shape)
    return Result("pass", "", shape)


def check_v5(ctx) -> Result:
    from ...voice import engines
    marked = _speak(ctx, engines.speakable("NeuroSciFi"))
    plain = _speak(ctx, "Neuro S F")
    if marked.status != 200 or plain.status != 200:
        return Result("fail", client.gave("asking it to speak a name", marked.status if marked.status != 200
                                          else plain.status))
    if _wav_format(marked.body) is None:
        return Result("fail", "the reply is not WAV audio")
    a, b = _seconds(marked), _seconds(plain)
    if not a or not b or a <= 0 or b <= 0:
        return Result("fail", NO_SECONDS)
    if not 0.5 <= a / b <= 2.0:
        return Result("fail", f"the marked name lasts {a / b:.1f} times as long as the plain one; 0.5 to 2.0 is "
                              "expected")
    return Result("pass")


CHECKS = {"V1": check_v1, "V2": check_v2, "V3": check_v3, "V4": check_v4, "V5": check_v5}
