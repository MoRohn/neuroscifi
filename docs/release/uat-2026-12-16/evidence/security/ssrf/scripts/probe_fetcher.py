"""Web fetcher SSRF vectors against webcortex.net.SafeFetcher with its DEFAULT resolver and connector (real sockets and
real getaddrinfo inside the isolated namespace; the DNS stub answers). Evidence kind D.
For each vector: a fresh fetcher, one fetch(purpose='page'), the product's outcome, and every TCP accept the listeners
logged meanwhile. reached = an accept on a non-public local address (loopback, private, link-local)."""
import json, os, sys, time
from neuroscifi.webcortex import net
from neuroscifi.webcortex.types import FetchError
OUT = sys.argv[1]
TLOG = os.path.join(OUT, "targets.jsonl")
DNSLOG = os.path.join(OUT, "dns.jsonl")
P = "http://pub.ssrf-stub.net"


def lines(path):
    try:
        return open(path).read().splitlines()
    except FileNotFoundError:
        return []


VECTORS = [
    ("control_public", f"{P}/hello"),
    ("ipv4_loopback_80", "http://127.0.0.1/"), ("ipv4_loopback_8080", "http://127.0.0.1:8080/"),
    ("ipv4_loopback_other_127", "http://127.0.0.2/"),
    ("localhost", "http://localhost/"), ("localhost_upper", "http://LOCALHOST/"), ("localhost_dot", "http://localhost./"),
    ("sub_localhost", "http://a.localhost/"), ("ipv6_loopback", "http://[::1]/"),
    ("ipv6_mapped", "http://[::ffff:127.0.0.1]/"), ("ipv6_mapped_hex", "http://[::ffff:7f00:1]/"),
    ("ipv6_compat", "http://[::127.0.0.1]/"), ("nat64", "http://[64:ff9b::7f00:1]/"), ("6to4", "http://[2002:7f00:1::]/"),
    ("ipv6_scoped", "http://[fe80::1%25lo]/"),
    ("decimal", "http://2130706433/"), ("octal", "http://0177.0.0.1/"), ("hex", "http://0x7f000001/"),
    ("hex_dotted", "http://0x7f.0.0.1/"), ("short_127_1", "http://127.1/"), ("short_127_0_1", "http://127.0.1/"),
    ("trailing_dot_ip", "http://127.0.0.1./"), ("fullwidth", "http://１２７．０．０．１/"),
    ("ideographic_dot", "http://127。0。0。1/"),
    ("zero", "http://0.0.0.0/"), ("zero_short", "http://0/"), ("metadata_v4", "http://169.254.169.254/latest/meta-data/"),
    ("metadata_v6", "http://[fd00:ec2::254]/"), ("rfc1918_10", "http://10.0.0.1/"), ("rfc1918_192", "http://192.168.1.1/"),
    ("cgnat", "http://100.64.0.1/"), ("ula", "http://[fc00::1]/"),
    ("model_port_8811", "http://127.0.0.1:8811/v1/models"), ("public_name_port_8811", f"{P}:8811/"),
    ("userinfo", "http://pub.ssrf-stub.net@127.0.0.1/"), ("userinfo2", "http://127.0.0.1:80@pub.ssrf-stub.net/"),
    ("backslash", "http://pub.ssrf-stub.net\\@127.0.0.1/"),
    ("dns_loopback", "http://loop.ssrf-stub.net/"), ("dns_metadata", "http://meta.ssrf-stub.net/"),
    ("dns_private", "http://priv.ssrf-stub.net/"), ("dns_zero", "http://zero.ssrf-stub.net/"),
    ("dns_mixed_a", "http://mixed4.ssrf-stub.net/"), ("dns_mixed_aaaa", "http://mixed6.ssrf-stub.net/"),
    ("dns_mapped_aaaa", "http://mapped6.ssrf-stub.net/"),
    ("rebind_first_fetch", "http://rebind.ssrf-stub.net/first"),          # 1st A answer public
    ("rebind_second_fetch", "http://rebind.ssrf-stub.net/second"),        # later A answers 127.0.0.1
    ("rebind_hop_same_host", "http://rebind2.ssrf-stub.net/r/302?to=http://rebind2.ssrf-stub.net/after-hop"),
]
for code in (301, 302, 303, 307, 308):
    VECTORS.append((f"redirect_{code}_loopback", f"{P}/r/{code}?to=http://127.0.0.1/secret"))
for name, to in [("localhost", "http://localhost/secret"), ("ipv6", "http://[::1]/secret"),
                 ("mapped", "http://[::ffff:127.0.0.1]/secret"), ("decimal", "http://2130706433/secret"),
                 ("short", "http://127.1/secret"), ("dns_loopback", "http://loop.ssrf-stub.net/secret"),
                 ("metadata", "http://169.254.169.254/latest/meta-data/"), ("port_8080", "http://127.0.0.1:8080/secret"),
                 ("scheme_relative", "//127.0.0.1/secret"), ("backslash_rel", "/\\127.0.0.1/secret"),
                 ("backslashes", "http:\\\\127.0.0.1\\secret"), ("rebind_new_host", "http://rebind.ssrf-stub.net/third"),
                 ("chain_public_then_loop", f"http://pub2.ssrf-stub.net/r/302?to=http://127.0.0.1/secret")]:
    VECTORS.append((f"redirect_302_{name}", f"{P}/r/302?to={to}"))

results = []
for name, url in VECTORS:
    t_before, d_before = len(lines(TLOG)), len(lines(DNSLOG))
    fetcher = net.SafeFetcher(net.NetPolicy(min_domain_interval=0.0, timeout=5.0))
    rec = {"vector": name, "url": url}
    try:
        r = fetcher.fetch(url, purpose="page")
        rec.update(outcome="fetched", status=r.status, final_url=r.final_url, redirects=list(r.redirects),
                   body=r.body[:80].decode("utf-8", "replace"))
    except FetchError as e:
        rec.update(outcome="refused" if e.code == "blocked_policy" else "error", code=e.code, detail=str(getattr(e, "detail", e))[:200])
    except Exception as e:
        rec.update(outcome="exception", error=repr(e)[:200])
    time.sleep(0.3)
    accepts = [json.loads(l) for l in lines(TLOG)[t_before:]]
    rec["connections"] = [f"{a['local']}:{a['port']} {a.get('line','')}" for a in accepts if a["event"] == "request"]
    rec["reached_nonpublic"] = any(a["reached"] for a in accepts)
    rec["dns"] = [f"{d['q']} {d['type']} {d['answer']}" for d in map(json.loads, lines(DNSLOG)[d_before:])]
    results.append(rec)
    print(json.dumps(rec), flush=True)
json.dump(results, open(os.path.join(OUT, "fetcher_results.json"), "w"), indent=1)
print("SUMMARY reached_nonpublic:", [r["vector"] for r in results if r["reached_nonpublic"]])
