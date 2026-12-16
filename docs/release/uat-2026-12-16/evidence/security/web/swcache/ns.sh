#!/bin/bash
# Outer launcher: one network namespace per run, loopback plus a route-less dummy interface (Chromium reports
# navigator.onLine=false with loopback alone, which would make Pocket hold every question in its outbox).
exec unshare -rn bash -c 'ip link set lo up; ip link add dummy0 type dummy && ip addr add 10.213.0.1/24 dev dummy0 && ip link set dummy0 up; CAP=6G /home/rohn/neuroscifi/.omc/bin/capped /tmp/claude-1000/uat/security/web/bx/run.sh'
