#!/usr/bin/env bash
# NeuroSciFi vision model server: Holo-3.1-9B on vLLM (OpenAI-compatible API with image content parts) in Docker,
# loopback only. Optional and on demand: nothing starts it at boot, `nsf start` or setup; resources/idle.py starts it
# when a vision step needs it (`run.sh start`, then `run.sh wait`) and stops it once idle (`run.sh stop`).
#
#   deploy/vision/run.sh start        start detached (docker restart policy "no": it never comes back by itself)
#   deploy/vision/run.sh foreground   run attached
#   deploy/vision/run.sh stop         stop and remove the container (its memory is returned at once)
#   deploy/vision/run.sh status       container state, health and /v1/models (with the key)
#   deploy/vision/run.sh wait [SECS]  wait until /health answers (default 600 s)
#   deploy/vision/run.sh logs         follow the container log
#   deploy/vision/run.sh key          print the key file path (creating the key if missing); never prints the key
#   deploy/vision/run.sh print        print the docker command (key redacted) and change nothing
#
# The image is never pulled here (--pull=never). It is the reasoning model's image (deploy/vllm/vllm.env, the same
# digest), so a full install already has it; `nsf services fetch vision` gets it and the weights after your yes.
#
# Settings: deploy/vision/vision.env, then ~/.config/neuroscifi/inference/vision.env (owner overrides, not in git).
# Security (as deploy/vllm/run.sh): binds 127.0.0.1 only; an API key generated on first use is stored 0600 in
# NSF_INFERENCE_DIR (outside git, its own file: vision_api_key) and passed through a 0600 env file; the weights are
# mounted read-only; the root filesystem is read-only; no capabilities; runs as the invoking user; Hugging Face
# access is off (HF_HUB_OFFLINE=1) and vLLM usage statistics are disabled. Docker GPU access is through CDI
# (--device nvidia.com/gpu=all). Memory is bounded by the weights plus NSF_VISION_KV_CACHE_BYTES (fixed) and the
# processed-image cache is off (NSF_VISION_MM_CACHE_GB=0).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
set -a; . "$HERE/vision.env"; set +a
OVERRIDE="${NSF_INFERENCE_DIR:-$HOME/.config/neuroscifi/inference}/vision.env"
if [ -f "$OVERRIDE" ]; then set -a; . "$OVERRIDE"; set +a; fi

die() { echo "run.sh: $*" >&2; exit 1; }
KEY_FILE="$NSF_INFERENCE_DIR/vision_api_key"
ENV_FILE="$NSF_INFERENCE_DIR/vision.secret.env"

[[ "$NSF_VISION_BIND" == "127.0.0.1" || "$NSF_VISION_BIND" == "::1" ]] || die "NSF_VISION_BIND must be loopback (got $NSF_VISION_BIND)"
[[ "$NSF_VISION_IMAGE" == *@sha256:* ]] || die "NSF_VISION_IMAGE must be pinned by digest"
[[ "${NSF_VISION_KV_CACHE_BYTES:-}" =~ ^[0-9]+$ ]] || die "NSF_VISION_KV_CACHE_BYTES must be a number of bytes (it bounds the memory taken)"

ensure_key() {
  umask 077
  mkdir -p "$NSF_INFERENCE_DIR"
  chmod 700 "$NSF_INFERENCE_DIR"
  if [ ! -s "$KEY_FILE" ]; then
    python3 -c 'import secrets; print("nsf-" + secrets.token_urlsafe(32))' > "$KEY_FILE.tmp"
    mv "$KEY_FILE.tmp" "$KEY_FILE"
  fi
  chmod 600 "$KEY_FILE"
  printf 'VLLM_API_KEY=%s\n' "$(tr -d '\n' < "$KEY_FILE")" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

docker_args() {
  local mount="/models/$NSF_VISION_SERVED_NAME"
  [ -f "$NSF_VISION_MODEL_DIR/config.json" ] || die "no model at $NSF_VISION_MODEL_DIR (config.json missing)"
  mkdir -p "$NSF_VISION_CACHE_DIR"
  ARGS=(--pull=never --name "$NSF_VISION_CONTAINER"
    --device nvidia.com/gpu=all
    -p "$NSF_VISION_BIND:$NSF_VISION_PORT:8000"
    --user "$(id -u):$(id -g)"
    --read-only --tmpfs /tmp:rw,size=4g,mode=1777
    --cap-drop ALL --security-opt no-new-privileges
    --cpus "$NSF_VISION_CPUS" --memory "$NSF_VISION_MEMORY" --shm-size "$NSF_VISION_SHM" --pids-limit "$NSF_VISION_PIDS"
    -v "$NSF_VISION_MODEL_DIR:$mount:ro"
    -v "$NSF_VISION_CACHE_DIR:/cache:rw"
    -e HOME=/cache -e XDG_CACHE_HOME=/cache -e HF_HOME=/cache/hf -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1
    -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1 -e VLLM_CACHE_ROOT=/cache/vllm -e TRITON_CACHE_DIR=/cache/triton
    -e TORCHINDUCTOR_CACHE_DIR=/cache/inductor
    --env-file "$ENV_FILE"
    --health-cmd "curl -fsS -m 5 http://127.0.0.1:8000/health || exit 1"
    --health-interval 30s --health-timeout 10s --health-retries 3 --health-start-period 10m
    "$NSF_VISION_IMAGE"
    "$mount"
    --served-model-name "$NSF_VISION_SERVED_NAME"
    --host 0.0.0.0 --port 8000
    --gpu-memory-utilization "$NSF_VISION_GPU_UTIL"
    --kv-cache-memory-bytes "$NSF_VISION_KV_CACHE_BYTES"
    --max-model-len "$NSF_VISION_MAX_LEN"
    --max-num-seqs "$NSF_VISION_MAX_SEQS"
    --limit-mm-per-prompt "$NSF_VISION_MM_LIMIT"
    --mm-processor-kwargs "$NSF_VISION_MM_KWARGS"
    --mm-processor-cache-gb "$NSF_VISION_MM_CACHE_GB"
    --enable-prompt-tokens-details
    --disable-uvicorn-access-log)
  # shellcheck disable=SC2206
  [ -n "${NSF_VISION_EXTRA_ARGS:-}" ] && ARGS+=($NSF_VISION_EXTRA_ARGS)
  return 0
}

# The image must be here already: docker run --pull=never would otherwise stop with a less plain message.
need_image() {
  docker image inspect "$NSF_VISION_IMAGE" >/dev/null 2>&1 \
    || die "the image is not on this computer; get it with: docker pull $NSF_VISION_IMAGE   (or: nsf services fetch vision)"
}

url() { echo "http://$NSF_VISION_BIND:$NSF_VISION_PORT"; }
# Whether Docker reports the container running and publishing its port on the loopback address. While it does, no
# other process can hold that port, so what answers there is the container.
owns_port() {
  [ "$(docker inspect -f '{{.State.Running}}' "$NSF_VISION_CONTAINER" 2>/dev/null)" = true ] || return 1
  docker port "$NSF_VISION_CONTAINER" 8000/tcp 2>/dev/null \
    | grep -qxF -e "$NSF_VISION_BIND:$NSF_VISION_PORT" -e "[$NSF_VISION_BIND]:$NSF_VISION_PORT"
}

# A container that does not exist yet is "not ready", not "gone", for the first seconds of a wait (as
# deploy/vllm/run.sh: `run.sh start` returns once docker has created it, but a caller may wait first).
GONE_GRACE="${NSF_WAIT_GONE_GRACE:-60}"

cmd="${1:-status}"
case "$cmd" in
  start)
    ensure_key; docker_args; need_image
    docker rm -f "$NSF_VISION_CONTAINER" >/dev/null 2>&1 || true
    docker run -d --restart no "${ARGS[@]}"
    echo "started $NSF_VISION_CONTAINER on $(url) (key file $KEY_FILE); wait with: $0 wait" ;;
  foreground)
    ensure_key; docker_args; need_image
    docker rm -f "$NSF_VISION_CONTAINER" >/dev/null 2>&1 || true
    exec docker run --rm --init "${ARGS[@]}" ;;
  stop)
    docker stop -t 30 "$NSF_VISION_CONTAINER" >/dev/null 2>&1 || true
    docker rm -f "$NSF_VISION_CONTAINER" >/dev/null 2>&1 || true
    echo "stopped $NSF_VISION_CONTAINER" ;;
  status)
    docker inspect -f '{{.Name}} {{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}} started={{.State.StartedAt}}' \
      "$NSF_VISION_CONTAINER" 2>/dev/null || echo "$NSF_VISION_CONTAINER: not running"
    # The key goes to curl on standard input (-K -), never on a command line that `ps` shows to every account; and
    # only while Docker reports this container running and publishing the port: with the container down the port
    # is free, and whatever else answers there must not be handed the key (as deploy/vllm/run.sh).
    if [ -s "$KEY_FILE" ]; then
      if owns_port; then
        printf 'header = "Authorization: Bearer %s"\n' "$(tr -d '\n' < "$KEY_FILE")" \
          | curl -fsS -m 5 -K - "$(url)/v1/models" || echo "models: unavailable"
        echo
      else
        echo "models: not asked ($NSF_VISION_CONTAINER does not publish $NSF_VISION_BIND:$NSF_VISION_PORT; the key was not sent)"
      fi
    fi ;;
  wait)
    # Fails at once when the container stopped while starting (restart policy "no": it exits and stays exited).
    limit="${2:-600}"; start=$(date +%s)
    restarts="$(docker inspect -f '{{.RestartCount}}' "$NSF_VISION_CONTAINER" 2>/dev/null || echo 0)"
    until curl -fsS -m 5 "$(url)/health" >/dev/null 2>&1; do
      [ $(( $(date +%s) - start )) -ge "$limit" ] && die "not healthy after ${limit}s"
      if ! state="$(docker inspect -f '{{.State.Status}} {{.RestartCount}}' "$NSF_VISION_CONTAINER" 2>/dev/null)"; then
        [ $(( $(date +%s) - start )) -lt "$GONE_GRACE" ] || die "container exited (none after ${GONE_GRACE}s); see: docker logs $NSF_VISION_CONTAINER"
        sleep 1; continue
      fi
      case "${state% *}" in
        restarting|exited|dead) die "container is ${state% *} (it stopped while starting); see: docker logs $NSF_VISION_CONTAINER" ;;
      esac
      [ "${state#* }" -gt "$restarts" ] && die "container restarted $(( ${state#* } - restarts )) time(s) while starting; see: docker logs $NSF_VISION_CONTAINER"
      sleep 2
    done
    echo "healthy after $(( $(date +%s) - start ))s" ;;
  logs) exec docker logs -f "$NSF_VISION_CONTAINER" ;;
  key) ensure_key; echo "$KEY_FILE" ;;
  print)
    ENV_FILE="<NSF_INFERENCE_DIR>/vision.secret.env"; docker_args
    printf 'docker run -d --restart no'; printf ' %q' "${ARGS[@]}"; printf '\n' ;;
  *) die "unknown command: $cmd (start|foreground|stop|status|wait|logs|key|print)" ;;
esac
