#!/usr/bin/env bash
# Playwright's WebKit as a browser server in a container, for host-side browser tests on a machine where WebKit
# cannot start natively. The tests stay on the host; they connect with browser_type.connect(endpoint).
# See docs/presence-project/WEBKIT_RUNTIME.md.
#
# Usage: scripts/ui/webkit_runtime.sh pull|start|stop|status|endpoint
#
# pull      the one explicit download of the image (prints what it will fetch first)
# start     runs the server (refuses if the image is absent: it never pulls), waits until it answers, prints the endpoint
# stop      removes only the container named nsf-test-webkit that also carries the label nsf.test=webkit
# status    says whether it is running
# endpoint  prints the ws endpoint
set -euo pipefail

# The image's Playwright must match the host's Python package (1.64.1) on major.minor; pinned to the exact version.
PW_VERSION="1.64.1"
IMAGE="mcr.microsoft.com/playwright/python:v${PW_VERSION}-noble"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NAME="nsf-test-webkit"
LABEL_KEY="nsf.test"
LABEL_VALUE="webkit"
# Below the kernel's ephemeral range (32768-60999), so the tests' port-0 servers can never take it first.
PORT="${NSF_WEBKIT_PORT:-29317}"
ENDPOINT="ws://127.0.0.1:${PORT}/"

die() { echo "webkit_runtime: $*" >&2; exit 1; }

image_present() { docker image inspect "$IMAGE" >/dev/null 2>&1; }

# The id of the container that is ours by name AND by label; empty if there is none.
our_container() {
    local id label
    id="$(docker ps -aq --filter "name=^/${NAME}\$")"
    [ -n "$id" ] || return 0
    label="$(docker inspect --format "{{ index .Config.Labels \"${LABEL_KEY}\" }}" "$id")"
    [ "$label" = "$LABEL_VALUE" ] || die "a container named ${NAME} exists without the label ${LABEL_KEY}=${LABEL_VALUE}: not ours, not touched"
    echo "$id"
}

# die inside $(our_container) ends only the subshell, so every caller exits on its failure explicitly.
running() {
    local id
    id="$(our_container)" || exit 1
    [ -n "$id" ] && [ "$(docker inspect --format '{{.State.Running}}' "$id")" = "true" ]
}

port_taken() { ss -ltnH "sport = :${PORT}" | grep -q .; }

cmd_pull() {
    if image_present; then
        echo "already present: $IMAGE ($(docker image inspect --format '{{.Id}}' "$IMAGE")); nothing downloaded"
        return 0
    fi
    echo "will download ONE image: $IMAGE for linux/$(docker version --format '{{.Server.Arch}}')"
    echo "from: Microsoft Container Registry (mcr.microsoft.com), Playwright's official image"
    docker manifest inspect "$IMAGE" >/dev/null || die "the tag $IMAGE was not found; nothing downloaded"
    docker pull "$IMAGE"
    docker image inspect --format 'pulled: {{index .RepoDigests 0}} size {{.Size}} bytes' "$IMAGE"
}

cmd_start() {
    image_present || die "image $IMAGE is absent; run '$0 pull' first (an explicit network download)"
    local existing
    existing="$(our_container)" || exit 1
    if running; then
        echo "$ENDPOINT"
        return 0
    fi
    [ -z "$existing" ] || die "a stopped ${NAME} exists; run '$0 stop' first"
    ! port_taken || die "port 127.0.0.1:${PORT} is already in use; set NSF_WEBKIT_PORT to a free port"
    local avail
    avail="$(free -g | awk '/^Mem:/ {print $7}')"
    [ "${avail:-0}" -ge 12 ] || die "only ${avail} GB of memory available (need 12); not starting"

    # The image carries the browsers (/ms-playwright, webkit-2370) but neither the playwright package nor Node, so
    # the server is the host's own Playwright driver (Node + playwright-core of the installed 1.64.1 package), copied
    # into the container's own filesystem before it starts: no mount, no second download.
    local driver version
    driver="$(find "$ROOT/.venv/lib" -maxdepth 4 -type d -path '*/site-packages/playwright/driver' | head -1)"
    if [ -z "$driver" ] || [ ! -x "$driver/node" ]; then die "no Playwright driver under $ROOT/.venv"; fi
    version="$(sed -n "s/^__version__ = version = '\(.*\)'/\1/p" "$driver/../_repo_version.py")"
    [ "$version" = "$PW_VERSION" ] || die "host Playwright is ${version:-unknown}, the image is ${PW_VERSION}: they must match"

    # --network host: the pages under test are served on the host's 127.0.0.1, and the server must bind the host's
    # loopback only (--host 127.0.0.1). No ports published, no mounts, no docker socket, not privileged.
    # --pids-limit 4096: each open WebKit context (page) costs about 40 tasks (threads and processes); at 1024 the
    # server stopped answering at about 12 open contexts, whatever the page (measured 2026-12-03: tasks 505 -> 1022).
    docker create --rm --init \
        --name "$NAME" --label "${LABEL_KEY}=${LABEL_VALUE}" \
        --network host \
        --memory 6g --memory-swap 6g --cpus 4 --pids-limit 4096 --shm-size 512m \
        --cap-drop ALL --security-opt no-new-privileges \
        --user pwuser --workdir /home/pwuser \
        "$IMAGE" \
        /tmp/driver/node /tmp/driver/package/cli.js run-server --host 127.0.0.1 --port "$PORT" >/dev/null
    tar -C "$(dirname "$driver")" -cf - driver | docker cp -q - "${NAME}:/tmp" \
        || { docker rm -f "$NAME" >/dev/null; die "copying the driver into the container failed"; }
    docker start "$NAME" >/dev/null

    local _
    for _ in $(seq 1 60); do
        if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:${PORT}/"; then
            echo "$ENDPOINT"
            return 0
        fi
        running || { docker logs "$NAME" 2>&1 | tail -20 >&2 || true; die "the container exited during start"; }
        sleep 0.5
    done
    docker logs "$NAME" 2>&1 | tail -20 >&2 || true
    die "the server did not answer on 127.0.0.1:${PORT} within 30 s (container left running: '$0 stop')"
}

cmd_stop() {
    local id
    id="$(our_container)" || exit 1
    if [ -z "$id" ]; then
        echo "not running"
        return 0
    fi
    docker rm -f "$id" >/dev/null
    echo "removed ${NAME} (${id})"
}

cmd_status() {
    if running; then
        echo "running: ${NAME} at ${ENDPOINT}"
    else
        echo "not running"
        return 1
    fi
}

case "${1:-}" in
    pull) cmd_pull ;;
    start) cmd_start ;;
    stop) cmd_stop ;;
    status) cmd_status ;;
    endpoint) echo "$ENDPOINT" ;;
    *) die "usage: $0 pull|start|stop|status|endpoint" ;;
esac
