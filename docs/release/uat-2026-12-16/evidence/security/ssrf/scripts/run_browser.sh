#!/bin/bash
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
SS=/tmp/claude-1000/uat/security/ssrf; export HOME=$SS/home XDG_CONFIG_HOME=$SS/home/.config XDG_DATA_HOME=$SS/home/.local/share XDG_STATE_HOME=$SS/home/.local/state XDG_CACHE_HOME=$SS/home/.cache TMPDIR=$SS/tmp
PAGE=${PAGE:-https://pub.ssrf-stub.net/page/js} SSL_CERT_FILE=$SS/tls/ca.pem unshare --user --map-user=1000 --map-group=1000 /home/rohn/neuroscifi/.venv/bin/python $SS/p/probe_browser.py $1 > $1/browser_stdout.txt 2>&1
