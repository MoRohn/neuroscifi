"""voice flow through the console API without a microphone: status(probe), session, consent, capture, one audio
utterance (ASR), the reply's events, and its speech (TTS). Prints a JSON line of timings and words."""
import json, math, struct, sys, time, http.client
from api import BASE, TOKEN
PORT = int(BASE.rsplit(":", 1)[1])

def call(method, path, body=None, raw=None, headers=None, timeout=70):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    h = {"Authorization": f"Bearer {TOKEN}"}
    if body is not None:
        raw = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    h.update(headers or {})
    t = time.time()
    try:
        c.request(method, path, body=raw, headers=h); r = c.getresponse(); data = r.read(); st = r.status
        ctype = r.getheader("Content-Type", "")
    except Exception as e:
        return -1, round(time.time() - t, 2), f"{type(e).__name__}: {e}"
    finally:
        c.close()
    try:
        out = json.loads(data)
    except ValueError:
        out = f"<{ctype} {len(data)} bytes>"
    return st, round(time.time() - t, 2), out

def pcm(seconds, freq=220.0):
    n = int(16000 * seconds)
    return b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / 16000))) for i in range(n))

def ah(sid, utt, seq, final):
    return {"Content-Type": "audio/L16; rate=16000", "X-NSF-Session": sid, "X-NSF-Utterance": utt,
            "X-NSF-Seq": str(seq), "X-NSF-Final": "1" if final else "0"}

def run(label=""):
    out = {"label": label}
    out["status"] = call("GET", "/api/voice/status?probe=1")
    st, s, sess = call("POST", "/api/voice/session", {"action": "start", "device": "uatdev01"})
    out["session"] = (st, s, sess if st != 200 else {k: sess.get(k) for k in ("session", "state", "consent", "engines") if k in sess})
    if st != 200:
        return out
    sid = sess["session"]
    out["consent"] = call("POST", "/api/voice/consent", {"session": sid, "accept": True})[:2]
    out["capture"] = call("POST", "/api/voice/capture", {"session": sid, "action": "acquire"})[:2]
    utt = f"u{int(time.time()*1000)%10**8:08d}"
    audio = pcm(1.2)
    chunks = [audio[i:i + 32000] for i in range(0, len(audio), 32000)]
    t0 = time.time()
    res = None
    for i, ch in enumerate(chunks):
        res = call("POST", "/api/voice/audio", raw=ch, headers=ah(sid, utt, i, i == len(chunks) - 1))
    out["audio_final"] = res
    since, reply, evs = 0, None, []
    deadline = time.time() + 60
    while time.time() < deadline and reply is None:
        st, s, ev = call("GET", f"/api/voice/events?session={sid}&since={since}&wait=3")
        if st != 200:
            evs.append([st, s, ev]); break
        for e in ev.get("events", []):
            since = max(since, e.get("seq", since))
            evs.append({k: (str(v)[:160]) for k, v in e.items() if k in ("type", "text", "error", "state", "words", "said", "message", "reason", "turn", "code")})
            if e.get("type") in ("reply",):
                reply = e
        if ev.get("next") is not None:
            since = ev["next"]
    out["t_reply"] = round(time.time() - t0, 2) if reply else None
    out["events"] = evs[-12:]
    if reply:
        turn = reply["turn"]["id"] if isinstance(reply.get("turn"), dict) else reply.get("turn")
        out["speech"] = call("GET", f"/api/voice/speech?session={sid}&turn={turn}&n=0")
    # a typed line through voice (text route): reply + speech, independent of ASR
    t1 = time.time()
    out["text"] = call("POST", "/api/voice/text", {"session": sid, "text": "I like quiet evenings by the quokkamarble lake"})[:3]
    out["stop"] = call("POST", "/api/voice/session", {"action": "stop", "session": sid})[:2]
    return out

if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else ""), ensure_ascii=False)[:6000])
