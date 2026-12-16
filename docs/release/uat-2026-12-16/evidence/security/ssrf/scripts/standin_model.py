"""Stand-in OpenAI-compatible model (evidence kind S). Logs every request to $LOG (JSONL) and answers by a script.

Script file ($SCRIPT, JSON, re-read on every request): {"rules": [{"match": regex on the last user message,
"reply": text}], "default": text, "read": "casual few"}. Structured requests (response_format) get a JSON object
built from the schema: the dialogue reading gets {"r": script["read"]}; others get the first enum or "" per field.
"""
import json, os, re, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG, SCRIPT = os.environ["LOG"], os.environ["SCRIPT"]


def script():
    try:
        return json.load(open(SCRIPT))
    except Exception:
        return {}


def fill(schema, sc):
    if not isinstance(schema, dict):
        return ""
    t = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    if t == "object":
        out = {}
        for k, v in (schema.get("properties") or {}).items():
            if k == "r" and "read" in sc:
                out[k] = sc["read"]
            else:
                out[k] = fill(v, sc)
        return out
    if t == "array":
        return []
    if t in ("number", "integer"):
        return 0
    if t == "boolean":
        return False
    return ""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self.send(200, {"object": "list", "data": [{"id": "standin", "object": "model", "max_model_len": 32768,
                                                               "owned_by": "uat"}]})
        self.send(404, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n) or b"{}")
        with open(LOG, "a") as f:
            f.write(json.dumps({"at": time.time(), "path": self.path, "body": body}) + "\n")
        sc = script()
        if "embeddings" in self.path:
            inp = body.get("input")
            inp = inp if isinstance(inp, list) else [inp]
            return self.send(200, {"data": [{"index": i, "embedding": [0.1] * 8} for i in range(len(inp))]})
        msgs = body.get("messages") or []
        last = ""
        for m in msgs:
            if m.get("role") == "user":
                c = m.get("content")
                last = c if isinstance(c, str) else json.dumps(c)
        rf = body.get("response_format")
        if body.get("tools") and sc.get("tools"):
            time.sleep(sc.get("tool_delay", 0))
            n = int(open(SCRIPT + ".n").read()) if os.path.exists(SCRIPT + ".n") else 0
            seq = sc["tools"]
            name, args = seq[min(n, len(seq) - 1)]
            open(SCRIPT + ".n", "w").write(str(n + 1))
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": f"call{n}", "type": "function",
                   "function": {"name": name, "arguments": json.dumps(args)}}]}
            if body.get("stream"):
                self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                ch = {"choices": [{"index": 0, "delta": msg, "finish_reason": "tool_calls"}]}
                self.wfile.write(b"data: " + json.dumps(ch).encode() + b"\n\ndata: [DONE]\n\n"); return
            return self.send(200, {"id": "x", "object": "chat.completion", "model": "standin", "choices": [{"index": 0,
                   "message": msg, "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
        if rf:
            schema = (rf.get("json_schema") or {}).get("schema") or {}
            text = json.dumps(sc.get("structured", {}).get((rf.get("json_schema") or {}).get("name", ""), None)
                              or fill(schema, sc))
        else:
            text = sc.get("default", "Alright.")
            for r in sc.get("rules", []):
                if re.search(r["match"], last, re.I | re.S):
                    text = r["reply"]
                    break
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for i in range(0, len(text), 20):
                ch = {"id": "x", "object": "chat.completion.chunk", "model": "standin",
                      "choices": [{"index": 0, "delta": {"content": text[i:i + 20]}, "finish_reason": None}]}
                self.wfile.write(b"data: " + json.dumps(ch).encode() + b"\n\n")
            ch = {"id": "x", "object": "chat.completion.chunk", "model": "standin",
                  "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                  "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
            self.wfile.write(b"data: " + json.dumps(ch).encode() + b"\n\ndata: [DONE]\n\n")
            return
        self.send(200, {"id": "x", "object": "chat.completion", "model": "standin",
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                     "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
