#!/usr/bin/env bash
# NeuroSciFi practice phone and phone organs (NERVOUS). On demand only; loopback only.
#
#   deploy/mobile/run.sh fetch          download the pinned Cuttlefish host tools + device images (sha256-checked)
#   deploy/mobile/run.sh build          build the organs image (adb + Appium + UiAutomator2) from Dockerfile.organs
#   deploy/mobile/run.sh device-start   start a fresh virtual phone (KVM, headless) with adb on 127.0.0.1:6520
#   deploy/mobile/run.sh device-stop    stop and remove the virtual phone and its runtime copies
#   deploy/mobile/run.sh organs-start   start the adb server (127.0.0.1:5037) and Appium (127.0.0.1:4723)
#   deploy/mobile/run.sh organs-stop    stop them
#   deploy/mobile/run.sh connect SERIAL adb connect to a loopback serial (the virtual phone: 127.0.0.1:6520)
#   deploy/mobile/run.sh portal SERIAL  install the pinned Mobilerun Portal and enable its accessibility service
#   deploy/mobile/run.sh status         what runs, which phones adb sees, Appium /status
#
# Security: every published port binds 127.0.0.1; adb runs with mDNS discovery and USB scanning off
# (ADB_MDNS=0, ADB_USB=0, ADB_MDNS_AUTO_CONNECT=0) and never with -a; the adb key lives in NSF_MOBILE_DATA/adb-home;
# cvd usage statistics are refused (--report_anonymous_usage_stats=n), no metrics transmitter is present, and
# metadata.google.internal is pinned to 127.0.0.1 inside the device container; the guest has no egress (an nftables
# drop on the container's eth0, installed and checked BEFORE the phone boots). Every download is pinned and
# sha256-checked before use; every image is pinned by digest. The organs container drops all capabilities. The device
# container needs /dev/kvm, /dev/vhost-vsock, /dev/vhost-net, /dev/net/tun, NET_ADMIN and NET_RAW (Cuttlefish
# creates its own tap devices and the egress table inside its network namespace); it publishes adb on loopback only.
# `connect` takes loopback serials only: enrolling a real phone is not built.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
set -a; . "$HERE/mobile.env"; set +a
OVERRIDE="$HOME/.config/neuroscifi/mobile/mobile.env"
if [ -f "$OVERRIDE" ]; then set -a; . "$OVERRIDE"; set +a; fi
die() { echo "run.sh: $*" >&2; exit 1; }
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
SHA='^[0-9a-f]{64}$'
LOOPBACK_SERIAL='^(127\.0\.0\.1|localhost):[0-9]{1,5}$'
# The rules hold after any override.
[[ "$NSF_MOBILE_BIND" == "127.0.0.1" ]] || die "NSF_MOBILE_BIND must be 127.0.0.1"
[[ "$NSF_MOBILE_DEVICE_IMAGE" == *@sha256:* ]] || die "NSF_MOBILE_DEVICE_IMAGE must be pinned by digest"
[[ "$NSF_MOBILE_NODE_BASE" == *@sha256:* ]] || die "NSF_MOBILE_NODE_BASE must be pinned by digest"
for v in NSF_MOBILE_CF_HOST_SHA256 NSF_MOBILE_CF_IMG_SHA256 NSF_MOBILE_PORTAL_SHA256; do
  [[ "${!v}" =~ $SHA ]] || die "$v must be a sha256"
done
for v in NSF_MOBILE_DEVICE_ADB_PORT NSF_MOBILE_APPIUM_PORT NSF_MOBILE_ADB_SERVER_PORT; do
  [[ "${!v}" =~ ^[0-9]{1,5}$ ]] || die "$v must be a port number"
done
[[ "$NSF_MOBILE_PORTAL_URL" == https://* ]] || die "NSF_MOBILE_PORTAL_URL must be https"
export ADB_MDNS=0 ADB_USB=0 ADB_MDNS_AUTO_CONNECT=0
D="$NSF_MOBILE_DATA"; CF="$D/cf"; RT="$D/runtime"
ADB_HOME="$D/adb-home"
organs_exec() { docker exec "$NSF_MOBILE_ORGANS_CONTAINER" "$@"; }

ci_url() {  # build target artifact -> signed URL (public ci.android.com builds)
  curl -fsSL --proto '=https' -m 60 "https://ci.android.com/builds/submitted/$1/$2/latest/view/$3" \
    | grep -o '"artifactUrl":"[^"]*"' | head -1 | sed -e 's/^"artifactUrl":"//' -e 's/"$//' -e 's/\\u0026/\&/g'
}
fetch_one() {  # artifact sha256: checked on the partial file before it takes its name
  local f="$CF/downloads/$1"
  if [ -f "$f" ] && echo "$2  $f" | sha256sum -c --quiet - 2>/dev/null; then return 0; fi
  mkdir -p "$CF/downloads"
  log "downloading $1"
  curl -fL --proto '=https' --retry 3 -m 3600 -o "$f.part" "$(ci_url "$NSF_MOBILE_CF_BUILD" "$NSF_MOBILE_CF_TARGET" "$1")"
  echo "$2  $f.part" | sha256sum -c --quiet - || { rm -f "$f.part"; die "sha256 mismatch for $1"; }
  mv "$f.part" "$f"
}

cmd_fetch() {
  fetch_one "$NSF_MOBILE_CF_HOST_PKG" "$NSF_MOBILE_CF_HOST_SHA256"
  fetch_one "$NSF_MOBILE_CF_IMG" "$NSF_MOBILE_CF_IMG_SHA256"
  if [ ! -x "$CF/host/bin/launch_cvd" ]; then mkdir -p "$CF/host"; tar -xzf "$CF/downloads/$NSF_MOBILE_CF_HOST_PKG" -C "$CF/host"; fi
  if [ ! -f "$CF/product/super.img" ]; then mkdir -p "$CF/product"; unzip -q -o "$CF/downloads/$NSF_MOBILE_CF_IMG" -d "$CF/product"; fi
  docker image inspect "$NSF_MOBILE_DEVICE_IMAGE" >/dev/null 2>&1 || docker pull "$NSF_MOBILE_DEVICE_IMAGE"
  log "fetched into $CF"
}

cmd_build() {
  [ -x "$CF/host/bin/adb" ] || die "run '$0 fetch' first (adb comes from the host tools)"
  local ctx; ctx="$(mktemp -d)"; trap 'rm -rf "$ctx"' RETURN
  mkdir -p "$ctx/adb"; cp "$CF/host/bin/adb" "$ctx/adb/adb"; cp "$CF/host/lib64/libc_musl.so" "$ctx/adb/libc_musl.so"
  docker build -f "$HERE/Dockerfile.organs" -t "$NSF_MOBILE_ORGANS_IMAGE" \
    --build-arg NODE_BASE="$NSF_MOBILE_NODE_BASE" --build-arg APPIUM_VERSION="$NSF_MOBILE_APPIUM_VERSION" \
    --build-arg UIA2_VERSION="$NSF_MOBILE_UIA2_VERSION" "$ctx"
}

cmd_device_start() {
  local avail; avail=$(free -g | awk '/^Mem:/{print $7}')
  [ "$avail" -ge "$NSF_MOBILE_MIN_AVAILABLE_GB" ] || die "only ${avail} GB available (< $NSF_MOBILE_MIN_AVAILABLE_GB)"
  for dev in /dev/kvm /dev/vhost-vsock /dev/vhost-net /dev/net/tun; do [ -r "$dev" ] && [ -w "$dev" ] || die "no access to $dev"; done
  [ -f "$CF/product/super.img" ] || die "run '$0 fetch' first"
  docker container inspect "$NSF_MOBILE_DEVICE_CONTAINER" >/dev/null 2>&1 && die "$NSF_MOBILE_DEVICE_CONTAINER already exists"
  cmd_device_clean
  mkdir -p "$RT/home"
  cp -a --reflink=auto "$CF/host" "$RT/host_out"        # cvd writes into both directories
  cp -a --reflink=auto "$CF/product" "$RT/product_out"
  local t0; t0=$(date +%s)
  docker run -d --rm --name "$NSF_MOBILE_DEVICE_CONTAINER" \
    --memory "$NSF_MOBILE_DEVICE_CONTAINER_MEMORY" --memory-swap "$NSF_MOBILE_DEVICE_CONTAINER_MEMORY" \
    --cpus "$NSF_MOBILE_DEVICE_CPUS" --pids-limit 4096 --cap-add NET_ADMIN --cap-add NET_RAW \
    --device /dev/kvm:/dev/kvm:rwm --device /dev/net/tun:/dev/net/tun:rwm \
    --device /dev/vhost-net:/dev/vhost-net:rwm --device /dev/vhost-vsock:/dev/vhost-vsock:rwm \
    --add-host metadata.google.internal:127.0.0.1 -e CUTTLEFISH_METRICS_TRANSMITTER_PATH=/nonexistent \
    -e ANDROID_HOST_OUT=/host_out -e ANDROID_PRODUCT_OUT=/product_out -e HOME=/cvd_home \
    -v "$RT/host_out":/host_out:rw -v "$RT/product_out":/product_out:rw -v "$RT/home":/cvd_home:rw \
    -p "127.0.0.1:${NSF_MOBILE_DEVICE_ADB_PORT}:6520" \
    --entrypoint /bin/bash "$NSF_MOBILE_DEVICE_IMAGE" \
    -c 'service cuttlefish-host-resources start >/var/log/host-resources.log 2>&1; tail -f /dev/null' >/dev/null
  # No egress: Cuttlefish masquerades the guest out through the container's eth0 (LAN and internet). Drop it
  # before boot, and new outbound connections from the container itself; adb uses vsock and is unaffected.
  # If the block cannot be installed and read back, the container goes and the phone never boots.
  docker exec -i "$NSF_MOBILE_DEVICE_CONTAINER" nft -f - <<'NFT' || { cmd_device_stop; die "could not install the egress block"; }
table inet nsf_egress {
  chain guest_forward { type filter hook forward priority -10; policy accept; oifname "eth0" counter drop; }
  chain host_output { type filter hook output priority -10; policy accept; oifname "eth0" ct state new counter drop; }
}
NFT
  docker exec "$NSF_MOBILE_DEVICE_CONTAINER" nft list table inet nsf_egress 2>/dev/null | grep -q 'oifname "eth0"' \
    || { cmd_device_stop; die "the egress block is not in place"; }
  docker exec "$NSF_MOBILE_DEVICE_CONTAINER" cvd create --host_path=/host_out --product_path=/product_out \
    --report_anonymous_usage_stats=n --cpus="$NSF_MOBILE_DEVICE_CPUS" --memory_mb="$NSF_MOBILE_DEVICE_MEMORY_MB" \
    >"$RT/cvd_create.log" 2>&1 || { tail -20 "$RT/cvd_create.log" >&2; cmd_device_stop; die "cvd create failed"; }
  log "virtual phone launched in $(( $(date +%s) - t0 )) s; adb on 127.0.0.1:${NSF_MOBILE_DEVICE_ADB_PORT}"
}

cmd_device_clean() {
  [ -d "$RT" ] || return 0
  docker run --rm --network none --memory 256m --cpus 1 --pids-limit 64 --cap-drop ALL \
    --name "${NSF_MOBILE_DEVICE_CONTAINER}-clean" \
    -v "$RT":/rt --entrypoint /bin/sh "$NSF_MOBILE_DEVICE_IMAGE" -c 'rm -rf /rt/* /rt/.[!.]* 2>/dev/null; true'
  rm -rf "$RT"
}

cmd_device_stop() {
  if docker container inspect "$NSF_MOBILE_DEVICE_CONTAINER" >/dev/null 2>&1; then
    docker exec "$NSF_MOBILE_DEVICE_CONTAINER" cvd reset -y >/dev/null 2>&1 || true
    docker rm -f "$NSF_MOBILE_DEVICE_CONTAINER" >/dev/null
  fi
  cmd_device_clean
}

cmd_organs_start() {
  docker image inspect "$NSF_MOBILE_ORGANS_IMAGE" >/dev/null 2>&1 || die "run '$0 build' first"
  docker container inspect "$NSF_MOBILE_ORGANS_CONTAINER" >/dev/null 2>&1 && die "$NSF_MOBILE_ORGANS_CONTAINER already exists"
  mkdir -p "$ADB_HOME"
  # Not --read-only: Appium refuses to start unless APPIUM_HOME is writable (verified 2026-12-10).
  # Host network so the adb server and Appium bind the host's 127.0.0.1 and reach the virtual phone's published
  # loopback port. Both bind loopback only (adb without -a; Appium --address 127.0.0.1).
  docker run -d --rm --name "$NSF_MOBILE_ORGANS_CONTAINER" --network host \
    --memory 2g --cpus 2 --pids-limit 1024 --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,size=512m --user "$(id -u):$(id -g)" -e HOME=/data/home \
    -e ADB_MDNS=0 -e ADB_USB=0 -e ADB_MDNS_AUTO_CONNECT=0 \
    -e NSF_MOBILE_BIND="$NSF_MOBILE_BIND" -e NSF_MOBILE_APPIUM_PORT="$NSF_MOBILE_APPIUM_PORT" \
    -v "$ADB_HOME":/data/home:rw "$NSF_MOBILE_ORGANS_IMAGE" >/dev/null
  for _ in $(seq 1 60); do curl -fsS -m 2 "http://127.0.0.1:$NSF_MOBILE_APPIUM_PORT/status" >/dev/null 2>&1 && break; sleep 0.5; done
  curl -fsS -m 2 "http://127.0.0.1:$NSF_MOBILE_APPIUM_PORT/status" >/dev/null || die "Appium did not answer"
  log "organs up: adb 127.0.0.1:$NSF_MOBILE_ADB_SERVER_PORT, Appium 127.0.0.1:$NSF_MOBILE_APPIUM_PORT"
}

cmd_organs_stop() {
  docker container inspect "$NSF_MOBILE_ORGANS_CONTAINER" >/dev/null 2>&1 || return 0
  organs_exec adb kill-server >/dev/null 2>&1 || true
  docker rm -f "$NSF_MOBILE_ORGANS_CONTAINER" >/dev/null
}

cmd_connect() {
  local serial="${1:?serial}"
  [[ "$serial" =~ $LOOPBACK_SERIAL ]] || die "only loopback serials here: enrolling a real phone is not built"
  docker container inspect "$NSF_MOBILE_ORGANS_CONTAINER" >/dev/null 2>&1 || die "organs are not running ('$0 organs-start')"
  local ok=0
  for _ in $(seq 1 120); do
    organs_exec adb connect "$serial" >/dev/null 2>&1 || true
    [ "$(organs_exec adb -s "$serial" get-state 2>/dev/null)" = device ] && { ok=1; break; }; sleep 1
  done
  [ "$ok" = 1 ] || die "$serial did not come online"
  for _ in $(seq 1 300); do
    [ "$(organs_exec adb -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && { ok=2; break; }; sleep 1
  done
  [ "$ok" = 2 ] || die "$serial did not finish booting"
  organs_exec adb -s "$serial" shell 'settings put global window_animation_scale 0; settings put global transition_animation_scale 0; settings put global animator_duration_scale 0; settings put global stay_on_while_plugged_in 7; locksettings set-disabled true; input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard' >/dev/null 2>&1 || true
  log "$serial booted and connected"
}

cmd_portal() {
  local serial="${1:?serial}" apk="$D/apks/com.mobilerun.portal-$NSF_MOBILE_PORTAL_VERSION.apk"
  [[ "$serial" =~ $LOOPBACK_SERIAL ]] || die "only loopback serials here: enrolling a real phone is not built"
  if [ ! -f "$apk" ]; then
    mkdir -p "$D/apks"
    curl -fL --proto '=https' -m 600 -o "$apk.part" "$NSF_MOBILE_PORTAL_URL"
    echo "$NSF_MOBILE_PORTAL_SHA256  $apk.part" | sha256sum -c --quiet - || { rm -f "$apk.part"; die "Portal APK sha256 mismatch"; }
    mv "$apk.part" "$apk"
  fi
  echo "$NSF_MOBILE_PORTAL_SHA256  $apk" | sha256sum -c --quiet - || die "Portal APK sha256 mismatch"
  docker exec -i "$NSF_MOBILE_ORGANS_CONTAINER" sh -c 'cat > /tmp/portal.apk' < "$apk"   # /tmp is a tmpfs: docker cp cannot write there
  organs_exec adb -s "$serial" install -r /tmp/portal.apk >/dev/null   # no -g: no SMS/location/phone grants
  organs_exec adb -s "$serial" shell settings put secure enabled_accessibility_services \
    com.mobilerun.portal/com.mobilerun.portal.service.MobilerunAccessibilityService
  organs_exec adb -s "$serial" shell settings put secure accessibility_enabled 1
  for _ in $(seq 1 30); do
    organs_exec adb -s "$serial" shell content query --uri content://com.mobilerun.portal/ping 2>/dev/null | grep -q pong && { log "Portal ready on $serial"; return 0; }
    sleep 1
  done
  die "Portal did not answer"
}

cmd_status() {
  docker ps --filter "name=^${NSF_MOBILE_DEVICE_CONTAINER}$" --filter "name=^${NSF_MOBILE_ORGANS_CONTAINER}$" --format '{{.Names}}\t{{.Status}}'
  organs_exec adb devices -l 2>/dev/null || echo "organs not running"
  curl -fsS -m 2 "http://127.0.0.1:$NSF_MOBILE_APPIUM_PORT/status" 2>/dev/null; echo
}

case "${1:-}" in
  fetch) cmd_fetch ;; build) cmd_build ;;
  device-start) cmd_device_start ;; device-stop) cmd_device_stop ;;
  organs-start) cmd_organs_start ;; organs-stop) cmd_organs_stop ;;
  connect) shift; cmd_connect "$@" ;; portal) shift; cmd_portal "$@" ;;
  status) cmd_status ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
