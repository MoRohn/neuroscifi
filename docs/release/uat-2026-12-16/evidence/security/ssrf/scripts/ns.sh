#!/bin/bash
# Run inside: unshare -rnm bash -c '/home/rohn/neuroscifi/.omc/bin/capped /tmp/claude-1000/uat/security/ssrf/p/ns.sh OUTDIR CMD...'
# Sets up the isolated namespace (resolver files bind-mounted, stub addresses on lo), proves there is no outside
# route, starts the DNS stub and the logging listeners, runs CMD, then stops them.
set -u
SS=/tmp/claude-1000/uat/security/ssrf; P=$SS/p; OUT=$1; shift
mkdir -p $OUT
mount --bind $SS/etc/nsswitch.conf /etc/nsswitch.conf
mount --bind $SS/etc/resolv.conf /etc/resolv.conf
mount --bind $SS/etc/hosts /etc/hosts
ip link set lo up
for a in 93.184.216.34 93.184.216.35 169.254.169.254 10.0.0.1 100.64.0.1 192.168.1.1; do ip addr add $a/32 dev lo; done
for a in fd00:ec2::254 fc00::1; do ip addr add $a/128 dev lo; done
export PY=/home/rohn/neuroscifi/.venv/bin/python
{
  echo "== namespace check $(date -u +%FT%TZ)"; ip -brief addr; ip route; ip -6 route
  $PY - <<'PY'
import socket, errno
for t in [("1.1.1.1", 443), ("8.8.8.8", 53), ("2606:4700:4700::1111", 443)]:
    s = socket.socket(socket.AF_INET6 if ":" in t[0] else socket.AF_INET); s.settimeout(3)
    try:
        s.connect(t); print("OUTSIDE CONNECT SUCCEEDED", t)
    except OSError as e:
        print("outside connect", t, "->", errno.errorcode.get(e.errno, e.errno))
    finally:
        s.close()
PY
  echo "nsswitch: $(grep hosts /etc/nsswitch.conf)  resolv: $(grep nameserver /etc/resolv.conf)"
} > $OUT/namespace_check.txt 2>&1
if grep -q "OUTSIDE CONNECT SUCCEEDED" $OUT/namespace_check.txt; then echo "ABORT: outside route" >&2; exit 9; fi
DNSLOG=$OUT/dns.jsonl $PY $P/dnsstub.py & DNS=$!
TLS_CERT=$SS/tls/srv.pem TLS_KEY=$SS/tls/srv.key TLOG=$OUT/targets.jsonl $PY $P/targets.py 1 80 443s 8080 8443s 8811 & TG=$!
sleep 1
"$@"; rc=$?
kill $DNS $TG 2>/dev/null; wait 2>/dev/null
exit $rc
