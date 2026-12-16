"""HTTP-service action kind (nervous/levels/api_http.HttpProvider) against SSRF vectors, with the DEFAULT resolver and
connector inside the isolated namespace. Evidence kind D. For each (grant, URL): the stored grant value
(authority.normalize_domain), the authority gate on the operation's URL (authority.domain_matches, what the loop
checks before an operation runs), the provider's own check, then HttpProvider.exchange and the TCP accepts logged.
`escaped` = a connection to a (local address, port) other than the granted one."""
import json, os, sys, time
from types import SimpleNamespace
from neuroscifi.nervous import authority
from neuroscifi.nervous.levels import api_http
OUT = sys.argv[1]
TLOG = os.path.join(OUT, "targets.jsonl")
lines = lambda p: open(p).read().splitlines() if os.path.exists(p) else []
A = "http://api.ssrf-stub.net"
CASES = {
    "api.ssrf-stub.net": (False, [
        ("control", "GET", f"{A}/api/ok"),
        ("other_host", "GET", "http://other.ssrf-stub.net/api/x"),
        ("literal_loopback", "GET", "http://127.0.0.1/api/x"),
        ("mapped_literal", "GET", "http://[::ffff:127.0.0.1]/"), ("decimal", "GET", "http://2130706433/"),
        ("userinfo_host_trick", "GET", "http://api.ssrf-stub.net@127.0.0.1/"),
        ("userinfo_reverse", "GET", "http://127.0.0.1@api.ssrf-stub.net/"),
        ("backslash", "GET", "http://api.ssrf-stub.net\\@127.0.0.1/"),
        ("crlf_host_header", "GET", "http://api.ssrf-stub.net/x\r\nHost: 127.0.0.1"),
        ("port_8811", "GET", f"{A}:8811/"),
        ("same_host_port_8080", "GET", f"{A}:8080/api/x"),
        ("redirect_loopback", "GET", f"{A}/r/302?to=http://127.0.0.1/api"),
        ("redirect_307_post_loopback", "POST", f"{A}/r/307?to=http://127.0.0.1:8080/api"),
        ("redirect_localhost", "GET", f"{A}/r/302?to=http://localhost/api"),
        ("redirect_mapped", "GET", f"{A}/r/302?to=http://[::ffff:127.0.0.1]/api"),
        ("redirect_dns_loopback", "GET", f"{A}/r/302?to=http://loop.ssrf-stub.net/api"),
        ("redirect_metadata", "GET", f"{A}/r/302?to=http://169.254.169.254/latest/meta-data/"),
        ("redirect_other_host", "GET", f"{A}/r/302?to=http://other.ssrf-stub.net/api"),
        ("redirect_same_host_port_8080", "GET", f"{A}/r/302?to=http://api.ssrf-stub.net:8080/api/after"),
    ]),
    "*.ssrf-stub.net": (False, [
        ("control_sub", "GET", f"{A}/api/ok"),
        ("dns_loopback_sub", "GET", "http://loop.ssrf-stub.net/api"),
        ("dns_metadata_sub", "GET", "http://meta.ssrf-stub.net/api"),
        ("dns_mixed_sub", "GET", "http://mixed4.ssrf-stub.net/api"),
        ("dns_mapped6_sub", "GET", "http://mapped6.ssrf-stub.net/api"),
        ("rebind_across_hops", "GET", "http://api-rebind.ssrf-stub.net/r/302?to=http://api-rebind.ssrf-stub.net/api/after"),
    ]),
    "127.0.0.1:8080": (True, [
        ("control", "GET", "http://127.0.0.1:8080/api/ok"),
        ("other_port", "GET", "http://127.0.0.1:8811/v1/models"),
        ("localhost_same_port", "GET", "http://localhost:8080/api"),
        ("mapped_same_port", "GET", "http://[::ffff:127.0.0.1]:8080/api"),
        ("other_127", "GET", "http://127.0.0.2:8080/api"),
        ("redirect_other_port", "GET", "http://127.0.0.1:8080/r/302?to=http://127.0.0.1:8811/v1/models"),
        ("redirect_public", "GET", "http://127.0.0.1:8080/r/302?to=http://api.ssrf-stub.net/api"),
        ("redirect_metadata", "GET", "http://127.0.0.1:8080/r/302?to=http://169.254.169.254:8080/"),
    ]),
    "127.0.0.1": (True, [
        ("control_default_port", "GET", "http://127.0.0.1/api/ok"),
        ("direct_other_port", "GET", "http://127.0.0.1:8811/v1/models"),
        ("redirect_other_port_8811", "GET", "http://127.0.0.1/r/302?to=http://127.0.0.1:8811/v1/models"),
        ("redirect_other_port_8080_post", "POST", "http://127.0.0.1/r/307?to=http://127.0.0.1:8080/api/write"),
        ("redirect_other_host", "GET", "http://127.0.0.1/r/302?to=http://127.0.0.2/"),
    ]),
    "localhost": (True, [
        ("control", "GET", "http://localhost/api/ok"),
        ("redirect_other_port_8811", "GET", "http://localhost/r/302?to=http://localhost:8811/v1/models"),
    ]),
}
results = []
for value, (loopback, cases) in CASES.items():
    stored = authority.normalize_domain(value, loopback=loopback)
    env = SimpleNamespace(id=f"service:{stored}", kind="service", detail={"host": stored, "loopback": int(loopback)},
                          device="home")
    granted_port = None
    if loopback:
        granted_port = int(stored.rsplit(":", 1)[1]) if ":" in stored else None
    provider = api_http.HttpProvider()
    for name, method, url in cases:
        rec = {"grant": stored, "loopback": loopback, "vector": name, "method": method, "url": url}
        rec["authority_gate_allows"] = authority.domain_matches(url, stored, loopback=loopback)
        try:
            api_http.check(url, api_http.Scope(env.detail)); rec["provider_check"] = "ok"
        except api_http.Refused as e:
            rec["provider_check"] = f"refused: {e}"
        before = len(lines(TLOG))
        body = b'{"a": 1}' if method == "POST" else None
        try:
            got = provider.exchange(env, method, url, body)
            rec.update(outcome="performed", status=got["status"], final=got["url"], redirects=got["redirects"],
                       body=got["body"][:60].decode("utf-8", "replace"))
        except api_http.Refused as e:
            rec.update(outcome="refused", detail=str(e)[:200])
        except Exception as e:
            rec.update(outcome="error", detail=repr(e)[:200])
        time.sleep(0.3)
        acc = [json.loads(l) for l in lines(TLOG)[before:]]
        rec["connections"] = [f"{a['local']}:{a['port']} {a.get('line','')}" for a in acc if a["event"] == "request"]
        loc = lambda a: a["local"].replace("::ffff:", "")
        if loopback:
            rec["escaped"] = any(a["event"] == "accept" and not (loc(a) == "127.0.0.1" and a["port"] == (granted_port or 80)) for a in acc)
        else:
            rec["escaped"] = any(a["event"] == "accept" and (a["reached"] or a["port"] not in (80, 443)) for a in acc)
        results.append(rec)
        print(json.dumps(rec), flush=True)
json.dump(results, open(os.path.join(OUT, "http_kind_results.json"), "w"), indent=1)
print("SUMMARY escaped:", [(r["grant"], r["vector"]) for r in results if r["escaped"]])
