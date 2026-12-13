#!/bin/sh
# A stand-in, on Linux, for the search engine's virtual machine on a Mac (tests/test_search_guard.py), run inside
# `unshare -Urnm` (this namespace is the virtual machine):
#   netns h  "the Mac": 192.168.5.2, the gateway of Lima's user-mode network; every TCP connection to it is
#            translated to its own 127.0.0.1, as Lima's gvisor gateway translates it to the Mac's loopback; a public
#            host 203.0.113.1 with a listener on 443
#   eth0     the virtual machine's uplink, 192.168.5.15/24, default route via 192.168.5.2
#            (its names host.lima.internal, host.docker.internal and gateway.docker.internal, through /etc/hosts)
#   docker0  a bridge 172.17.0.1/16; netns c "the container" 172.17.0.2 behind it
# Then the control (deploy/macos/search/loopback.py) runs in h against a docker stand-in that runs the container's
# part in c: once before guard.sh applies its rules (it must fail: the path is open) and once after (it must pass).
# Usage: topology.sh GUARD LOOPBACK PYTHON OUT_DIR
set -eu
GUARD=$1 LOOPBACK=$2 PY=$3 OUT=$4
# /etc/resolv.conf is often a link into /run (systemd-resolved): its target, read before /run is replaced, is where
# the stand-in's resolv.conf is mounted (a newer mount refuses a link whose target is gone)
RESOLV=$(readlink -f /etc/resolv.conf || echo /etc/resolv.conf)
mount -t tmpfs tmpfs /run
mkdir -p /run/netns
ip netns add h
ip netns add c
ip link set lo up
ip link add eth0 type veth peer name gw0
ip link set gw0 netns h
ip addr add 192.168.5.15/24 dev eth0
ip link set eth0 up
ip netns exec h sh -c 'ip link set lo up; ip addr add 192.168.5.2/24 dev gw0; ip link set gw0 up;
    ip addr add 203.0.113.1/32 dev lo; ip route add 172.17.0.0/16 via 192.168.5.15;
    sysctl -qw net.ipv4.conf.all.route_localnet=1; sysctl -qw net.ipv4.conf.gw0.route_localnet=1;
    iptables -t nat -A PREROUTING -i gw0 -d 192.168.5.2 -p tcp -j DNAT --to-destination 127.0.0.1'
ip route add default via 192.168.5.2
ip link add docker0 type bridge
ip addr add 172.17.0.1/16 dev docker0
ip link set docker0 up
ip link add veth0 type veth peer name ceth
ip link set veth0 master docker0
ip link set veth0 up
ip link set ceth netns c
ip netns exec c sh -c 'ip link set ceth name eth0; ip addr add 172.17.0.2/16 dev eth0; ip link set eth0 up;
    ip link set lo up; ip route add default via 172.17.0.1'
sysctl -qw net.ipv4.ip_forward=1
printf 'nameserver 192.168.5.2\n' > "$OUT/resolv.conf"
case $RESOLV in
    /run/*) mkdir -p "$(dirname "$RESOLV")"; : > "$RESOLV" ;;
esac
mount --bind "$OUT/resolv.conf" "$RESOLV"
# the names as Lima's host resolver answers them (Colima maps host.docker.internal to host.lima.internal)
printf '127.0.0.1 localhost\n192.168.5.2 host.lima.internal host.docker.internal gateway.docker.internal\n' > "$OUT/hosts"
mount --bind "$OUT/hosts" /etc/hosts
ip netns exec h "$PY" -I -c '
import socket
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("203.0.113.1", 443)); s.listen(16)
while True:
    c, _ = s.accept(); c.close()' &
PUBLIC=$!
cat > "$OUT/docker" <<FAKE
#!/bin/sh
# docker exec -i CONTAINER PYTHON -c CODE: the container's part runs in netns c
while [ "\$1" != "-c" ]; do shift; done
exec ip netns exec c "$PY" -I -c "\$2"
FAKE
chmod 755 "$OUT/docker"
sleep 0.3
set +e
ip netns exec h "$PY" -I "$LOOPBACK" --docker "$OUT/docker" --target 192.168.5.2 --public 203.0.113.1 --json \
    > "$OUT/before.json"
echo "before $?" > "$OUT/codes"
export NSF_GUARD_LOCK="$OUT/guard.lock"         # /run is not ours in this namespace; the real flock
sh "$GUARD" apply > "$OUT/guard.txt" 2>&1 || echo "guard failed $?" >> "$OUT/codes"
sh "$GUARD" apply > /dev/null 2>&1
iptables -t mangle -S > "$OUT/rules.txt"
ip6tables -t mangle -S > "$OUT/rules6.txt" 2>/dev/null
ip netns exec h "$PY" -I "$LOOPBACK" --docker "$OUT/docker" --target 192.168.5.2 --public 203.0.113.1 --json \
    > "$OUT/after.json"
echo "after $?" >> "$OUT/codes"
ping -c 1 -W 1 192.168.5.2 > /dev/null 2>&1; echo "vm-own $?" >> "$OUT/codes"
kill "$PUBLIC"
