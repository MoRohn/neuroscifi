"""TTS of a reply under a tts fault: voice session, typed line, wait for the reply event, GET its speech."""
import json, sys, time, urllib.request
from voiceflow import call
mode = sys.argv[1]
urllib.request.urlopen(f"http://127.0.0.1:27500/fault?svc=tts&mode={mode}&delay=40").read()
try:
    sid = call("POST", "/api/voice/session", {"action": "start", "device": "uatdev02"})[2]["session"]
    t0 = time.time(); call("POST", "/api/voice/text", {"session": sid, "text": "I like quiet evenings by the quokkamarble lake"})
    since, reply, evs = 0, None, []
    while time.time() - t0 < 60 and reply is None:
        st, s, ev = call("GET", f"/api/voice/events?session={sid}&since={since}&wait=3")
        for e in ev.get("events", []):
            evs.append({k: str(v)[:140] for k, v in e.items() if k in ("type", "code", "message")})
            if e.get("type") == "reply": reply = e
        since = ev.get("next", since)
    t1 = time.time()
    sp = call("GET", f"/api/voice/speech?session={sid}&turn={reply['turn']['id']}&n=0") if reply else None
    evs2 = call("GET", f"/api/voice/events?session={sid}&since={since}&wait=1")[2].get("events", [])
    print(json.dumps({"mode": mode, "t_reply": round(t1 - t0, 2), "speech": sp, "speech_s": round(time.time() - t1, 2),
                      "events": evs[-4:] + [{k: str(v)[:140] for k, v in e.items() if k in ("type", "code", "message")} for e in evs2][-4:]}))
    call("POST", "/api/voice/session", {"action": "stop", "session": sid})
finally:
    urllib.request.urlopen("http://127.0.0.1:27500/fault?svc=tts&mode=ok").read()
