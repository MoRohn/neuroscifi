#!/usr/bin/env python3
"""Speech recognition on a Mac (package MS-21): the word error rate of the running service on one recording, on the
processor, for the macOS runner's evidence (.github/workflows/macos-asr.yml). It sends the recording exactly as the
voice client does (stack.contract.voice.transcription_body) to 127.0.0.1:18431 with the service's key, normalises the
reply and the reference (lower case, letters and apostrophes only) and prints {"wer", "reference", "hypothesis", ...}
as JSON.

The recording is whisper.cpp's samples/jfk.wav (an excerpt of a 1961 speech of a United States president, in the public
domain; 11 s, 16 kHz, mono, 352 078 bytes, sha256 below), fetched by the workflow from the pinned tag and checked
against that sha256 here. One recording is no measure of accuracy: it shows that the service transcribes speech, and by
how much on this one it differs from the reference. Nothing is compared with the Spark's."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request
import wave

SHA256 = "59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e"
REFERENCE = ("And so my fellow Americans, ask not what your country can do for you, ask what you can do for your "
             "country.")


def words(text) -> list[str]:
    return re.sub(r"[^a-z' ]+", " ", text.lower()).split()


def wer(reference, hypothesis) -> float:
    """Word edit distance (substitutions, deletions, insertions) over the reference's length."""
    ref, hyp = words(reference), words(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[len(hyp)] / max(1, len(ref))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--wav", required=True)
    ap.add_argument("--port", type=int, default=18431)
    a = ap.parse_args(argv)
    data = Path(a.wav).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        print("the recording is not the pinned one", file=sys.stderr)
        return 2
    with wave.open(a.wav, "rb") as fh:
        rate, pcm = fh.getframerate(), fh.readframes(fh.getnframes())
    from neuroscifi.stack.contract import client, voice
    key, why = client.voice_key()
    if not key:
        print(why, file=sys.stderr)
        return 2
    body, boundary = voice.transcription_body(voice._asr_model(), pcm, rate)
    request = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/audio/transcriptions", data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request, timeout=600) as answer:
        text = json.loads(answer.read())["text"]
    print(json.dumps({"recording": "whisper.cpp samples/jfk.wav", "sha256": SHA256, "seconds": round(len(pcm) / 2 / rate, 1),
                      "reference": REFERENCE, "hypothesis": text.strip(), "wer": round(wer(REFERENCE, text), 4),
                      "device": "processor"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
