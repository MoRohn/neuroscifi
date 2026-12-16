"""Small clients for the scratch console and Pocket bridge (security lane probes)."""
import json, os, ssl, time, uuid, http.client

S = os.environ.get("S", "/tmp/claude-1000/uat/security")


class Console:
    def __init__(self, url_file=f"{S}/run/console.url"):
        url = open(url_file).read().strip()
        self.port = int(url.split(":")[2].split("/")[0])
        self.token = url.split("token=")[1]

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, None if body is None else json.dumps(body), h)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except Exception:
            return r.status, data

    def ask(self, text, **extra):
        return self.req("POST", "/api/web/tasks", {"objective": text, **extra})


class Pocket:
    def __init__(self, port=18902, host="127.0.0.1", ca=f"{S}/tls/ca.pem", token=None):
        self.port, self.host, self.token = port, host, token
        self.ctx = ssl.create_default_context(cafile=ca)

    def req(self, route, data=None, token=None, raw=None, headers=None):
        c = http.client.HTTPSConnection(self.host, self.port, context=self.ctx, timeout=60)
        body = raw if raw is not None else json.dumps({} if data is None else data)
        h = {"Content-Type": "application/json", "X-NSF-Nonce": "n" + uuid.uuid4().hex}
        tok = token if token is not None else self.token
        if tok:
            h["Authorization"] = "Bearer " + tok
        h.update(headers or {})
        c.request("POST", "/api/" + route, body, h)
        r = c.getresponse()
        d = r.read()
        c.close()
        try:
            return r.status, json.loads(d)
        except Exception:
            return r.status, d

    def pair(self, code):
        st, out = self.req("pair", {"code": code}, token="")
        if st == 201:
            self.token = out["key"]
        return st, out


def script(rules=None, default="Alright.", read="casual few", structured=None):
    json.dump({"rules": rules or [], "default": default, "read": read, "structured": structured or {}},
              open(f"{S}/run/script.json", "w"))


def model_log():
    try:
        return [json.loads(l) for l in open(f"{S}/run/model.jsonl")]
    except FileNotFoundError:
        return []
