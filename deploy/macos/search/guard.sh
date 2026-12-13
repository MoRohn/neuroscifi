#!/bin/sh
# NeuroSciFi's search engine on a Mac (package MS-19): the firewall inside its Linux virtual machine that keeps the
# search engine's container from reaching the Mac's own services (control M7, ACCEPTANCE_MAC AM-6.11).
#
# Why: Colima runs Lima's user-mode network ("user-v2"), whose network file Colima 0.10.3 writes with the gateway
# 192.168.5.2 (environment/vm/lima/network.go); Lima's gvisor gateway translates that address to the Mac's own
# 127.0.0.1 (lima pkg/networks/usernet/gvproxy.go, NAT gatewayIP -> 127.0.0.1), and Colima names it host.lima.internal
# and host.docker.internal. Without this, a container could open http://192.168.5.2:18441 and reach a service that
# listens on the Mac's loopback address only. Name lookups go to the name servers of the virtual machine's resolver
# (the gateway itself, or Colima's dnsmasq on the machine's own address, which asks the gateway): their port 53, and
# port 53 of the machine's own addresses, stay open, and nothing else of that network.
#
# What: one chain, NSF-SEARCH-A or NSF-SEARCH-B, in the mangle table's PREROUTING (it sees packets a container sends before they are
# routed, whatever Docker does to its own filter chains, and never the virtual machine's own traffic, which leaves
# through OUTPUT). A packet that arrives on the loopback or on an uplink returns untouched; a packet from anywhere else
# (a container's bridge) to a name server's port 53 returns; one to any address of an uplink's network, or to the
# default gateway, is dropped. IPv6 from a container is dropped whole (Docker's default bridge gives none). Applied
# again, the rules are built whole in the other chain, PREROUTING jumps to it first, and only then is the old jump
# and chain removed: there is no moment without the rules. One apply runs at a time (flock on /run).
#
#   guard.sh            install: this script as /usr/local/sbin/neuroscifi-search-guard and a systemd unit that runs
#                       it at every boot before docker.service, which requires it (if the rules cannot be made,
#                       Docker does not start: fail closed); then apply now. Colima runs it as root at every start
#                       (a provision script of mode "system", written into the profile's colima.yaml).
#   guard.sh apply      the rules, made again from the network as it is now (idempotent)
#   guard.sh show       the chain, as the control's evidence
set -eu

UNIT=/etc/systemd/system/neuroscifi-search-guard.service
SELF=/usr/local/sbin/neuroscifi-search-guard
CHAIN=NSF-SEARCH          # NSF-SEARCH-A and NSF-SEARCH-B, used in turn
LOCK=${NSF_GUARD_LOCK:-/run/neuroscifi-search-guard.lock}     # one apply at a time (the override: tests only)

uplinks() {     # interfaces that are not the loopback and not Docker's (bridges, veth pairs)
    ip -o link show | awk -F': ' '{print $2}' | sed 's/@.*//' | while read -r dev; do
        case $dev in lo|docker*|br-*|veth*) ;; *) printf '%s\n' "$dev" ;; esac
    done
}

nameservers() {
    for f in /run/systemd/resolve/resolv.conf /etc/resolv.conf; do
        [ -r "$f" ] || continue
        awk '$1 == "nameserver" && $2 ~ /^[0-9.]+$/ && $2 !~ /^127\./ {print $2}' "$f"
    done | sort -u
}

active() {      # $1: iptables or ip6tables; the chain PREROUTING jumps to now, if any
    "$1" -t mangle -S PREROUTING 2>/dev/null |
        awk -v c="$CHAIN" '$1 == "-A" && $2 == "PREROUTING" && $3 == "-j" && ($4 == c "-A" || $4 == c "-B") {print $4; exit}'
}

other() {       # $1: the active chain (or nothing); the chain to build the rules in
    if [ "$1" = "$CHAIN-A" ]; then echo "$CHAIN-B"; else echo "$CHAIN-A"; fi
}

swap() {        # $1: iptables or ip6tables, $2: the old chain, $3: the new chain, already full
    "$1" -t mangle -I PREROUTING 1 -j "$3"
    [ -n "$2" ] || return 0
    while "$1" -t mangle -D PREROUTING -j "$2" 2>/dev/null; do :; done
    "$1" -t mangle -F "$2"
    "$1" -t mangle -X "$2"
}

apply() {
    exec 9>"$LOCK"          # held until this script exits
    flock 9
    gateway=$(ip -4 route show default | awk '{for (i = 1; i < NF; i++) if ($i == "via") {print $(i + 1); exit}}')
    if [ -z "$gateway" ]; then
        echo "neuroscifi-search-guard: the virtual machine has no default route yet; no rule made" >&2
        exit 1
    fi
    devs=$(uplinks)
    nets=$(for dev in $devs; do ip -4 -o addr show dev "$dev" | awk '{print $4}'; done)
    if [ -z "$nets" ]; then
        echo "neuroscifi-search-guard: no IPv4 address on an uplink; no rule made" >&2
        exit 1
    fi
    old=$(active iptables)
    new=$(other "$old")
    iptables -t mangle -N "$new" 2>/dev/null || iptables -t mangle -F "$new"      # not jumped to: free to fill
    iptables -t mangle -A "$new" -i lo -j RETURN
    for dev in $devs; do iptables -t mangle -A "$new" -i "$dev" -j RETURN; done
    for ns in $(nameservers) $(for net in $nets; do printf '%s\n' "${net%/*}"; done); do
        iptables -t mangle -A "$new" -d "$ns" -p udp --dport 53 -j RETURN
        iptables -t mangle -A "$new" -d "$ns" -p tcp --dport 53 -j RETURN
    done
    for net in $nets "$gateway/32"; do iptables -t mangle -A "$new" -d "$net" -j DROP; done
    swap iptables "$old" "$new"
    if command -v ip6tables >/dev/null 2>&1; then
        old=$(active ip6tables)
        new=$(other "$old")
        ip6tables -t mangle -N "$new" 2>/dev/null || ip6tables -t mangle -F "$new"
        ip6tables -t mangle -A "$new" -i lo -j RETURN
        for dev in $devs; do ip6tables -t mangle -A "$new" -i "$dev" -j RETURN; done
        ip6tables -t mangle -A "$new" -j DROP
        swap ip6tables "$old" "$new"
    fi
    echo "neuroscifi-search-guard: containers cannot reach $(echo $nets) or $gateway (name servers: port 53 only)"
}

install_unit() {
    install -m 0755 "$0" "$SELF"
    cat > "$UNIT" <<UNIT
[Unit]
Description=NeuroSciFi: the search engine's containers cannot reach the Mac's own services
Wants=network-online.target
After=network-online.target
Before=docker.service containerd.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$SELF apply

[Install]
RequiredBy=docker.service
WantedBy=multi-user.target
UNIT
    systemctl daemon-reload
    systemctl enable neuroscifi-search-guard.service >/dev/null 2>&1
}

case ${1:-install} in
    apply) apply ;;
    show) iptables -t mangle -S "$(active iptables)"; iptables -t mangle -S PREROUTING ;;
    install) install_unit; apply ;;
    *) echo "usage: guard.sh [install|apply|show]" >&2; exit 2 ;;
esac
