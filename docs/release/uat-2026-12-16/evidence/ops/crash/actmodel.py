"""UAT ops/crash: an OpenAI-compatible front for the product's own acting stand-in (acceptance/nervous/standin.py,
StandinGateway, evidence kind S). Plan calls (response_format name "plan") and tool calls (a body with "tools") are
answered by StandinGateway; everything else is forwarded to the ops stand-in model (UPSTREAM). Test harness only.
GET /delay?s=N  delays every step (tool) answer by N s (to widen kill windows); GET /log  the act calls answered."""
import json, sys, time, threading, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from neuroscifi.acceptance.nervous.standin import StandinGateway

PORT, UPSTREAM = int(sys.argv[1]), int(sys.argv[2])
STATE = {"delay": 0.0, "plan_delay": 0.0}
LOG = []
LOCK = threading.Lock()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send_json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        from urllib.parse import urlsplit, parse_qs
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path == "/delay":
            STATE["delay"] = float(q.get("s", ["0"])[0]); STATE["plan_delay"] = float(q.get("plan", ["0"])[0])
            return self.send_json(200, STATE)
        if u.path == "/log":
            with LOCK:
                return self.send_json(200, LOG[-int(q.get("n", ["200"])[0]):])
        return self.forward("GET", None)

    def forward(self, method, raw):
        c = http.client.HTTPConnection("127.0.0.1", UPSTREAM, timeout=120)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}
        if raw is not None:
            headers["Content-Length"] = str(len(raw))
        c.request(method, self.path, body=raw, headers=headers)
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        self.send_header("Content-Type", r.getheader("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        c.close()

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        try:
            body = json.loads(raw)
        except ValueError:
            return self.forward("POST", raw)
        fmt = body.get("response_format") or {}
        name = ((fmt.get("json_schema") or {}).get("name")) if isinstance(fmt, dict) else None
        gw = StandinGateway(seed=1)
        if name == "plan":
            time.sleep(STATE["plan_delay"])
            plan, _ = gw.structured(body["messages"], fmt["json_schema"].get("schema"), name="plan", purpose="p")
            with LOCK:
                LOG.append({"t": time.time(), "kind": "plan", "plan": plan})
            return self.reply(body, json.dumps(plan), [])
        if body.get("tools"):
            res = gw.chat(body["messages"], purpose="s", tools=body["tools"])
            calls = res.tool_calls
            with LOCK:
                LOG.append({"t": time.time(), "kind": "step",
                            "calls": [c["function"]["name"] + " " + c["function"]["arguments"][:200] for c in calls]})
            time.sleep(STATE["delay"])
            return self.reply(body, res.text, calls)
        return self.forward("POST", raw)

    def reply(self, body, content, calls):
        usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
        msg = {"role": "assistant", "content": content}
        if calls:
            msg["tool_calls"] = calls
        fin = "tool_calls" if calls else "stop"
        if not body.get("stream"):
            return self.send_json(200, {"id": "a", "object": "chat.completion", "model": body.get("model"),
                                        "choices": [{"index": 0, "message": msg, "finish_reason": fin}], "usage": usage})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        delta = {"role": "assistant", "content": content}
        if calls:
            delta["tool_calls"] = [dict(c, index=i) for i, c in enumerate(calls)]
        for obj in ({"id": "a", "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                    {"id": "a", "choices": [{"index": 0, "delta": {}, "finish_reason": fin}]},
                    {"id": "a", "choices": [], "usage": usage}):
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
