#!/bin/sh
# G5 dependency audit (UAT 2026-12-16). Read-only on the product tree; all work under $D; results into $E.
# Usage: sh deps_audit.sh            (needs python3.12, uv, network to PyPI + api.osv.dev; ~1 GB scratch at peak)
set -eu
REPO=/home/rohn/neuroscifi/.claude/worktrees/uat
CAPPED=/home/rohn/neuroscifi/.omc/bin/capped
D=/tmp/claude-1000/uat/security/deps
E=$REPO/docs/release/uat-2026-12-16/evidence/security/deps
S_PUB=7168f538
mkdir -p "$D"/home "$D"/cfg "$D"/data "$D"/state "$D"/cache "$D"/tmp "$D"/out "$E"
export HOME=$D/home XDG_CONFIG_HOME=$D/cfg XDG_DATA_HOME=$D/data XDG_STATE_HOME=$D/state XDG_CACHE_HOME=$D/cache TMPDIR=$D/tmp
export PIP_CACHE_DIR=$D/cache/pip UV_CACHE_DIR=$D/cache/uv PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
O=$D/out
PY312=$(command -v python3.12)
UV=$(command -v uv)

# 1. top-level runtime requirements the installer asks for: uv pip install -e "<app>[web,crypto]"
#    (scripts/install/install.sh:1352); extracted from pyproject.toml of S-main (worktree) and S-pub (tag v1.0.0)
extract() {  # $1 = pyproject path or "-" for stdin
  "$PY312" -I -c '
import sys, tomllib
d = tomllib.load(sys.stdin.buffer)["project"]
for r in d["dependencies"] + d["optional-dependencies"]["web"] + d["optional-dependencies"]["crypto"]: print(r)'
}
extract <"$REPO/pyproject.toml" >"$O/top-main.txt"
git -C "$REPO" show "$S_PUB:pyproject.toml" | extract >"$O/top-pub.txt"
cmp -s "$O/top-main.txt" "$O/top-pub.txt" && echo "S-pub top-level requirements identical to S-main" >"$O/pub-vs-main.txt" \
  || diff "$O/top-main.txt" "$O/top-pub.txt" >"$O/pub-vs-main.txt" || true

# 2. audit venv (pip-audit) and today's resolution of the closure (pip on Python 3.12, this host = linux aarch64)
[ -x "$D/venv/bin/python" ] || "$PY312" -m venv "$D/venv"
$CAPPED "$D/venv/bin/pip" install -q pip-audit
"$D/venv/bin/pip-audit" --version >"$O/pip-audit-version.txt"
$CAPPED "$D/venv/bin/pip" install -q --dry-run --ignore-installed --report "$O/resolve-main-linux-aarch64.json" -r "$O/top-main.txt"
"$D/venv/bin/python" -I -c '
import json,sys
r=json.load(open(sys.argv[1]))
for i in sorted(r["install"], key=lambda i:i["metadata"]["name"].lower()): print(i["metadata"]["name"]+"=="+i["metadata"]["version"])
' "$O/resolve-main-linux-aarch64.json" >"$O/closure-main-linux-aarch64.txt"
# cross-check with uv (the installer's resolver) for the other platforms the installer supports
for P in x86_64-unknown-linux-gnu aarch64-unknown-linux-gnu aarch64-apple-darwin; do
  $CAPPED "$UV" pip compile -q --no-header --no-annotate --python-version 3.12 --python-platform "$P" \
     "$O/top-main.txt" -o "$O/closure-main-uv-$P.txt"
done

# 3. pip-audit (OSV and the PyPI advisory API) on the resolved closure, no install, no deps re-resolution
for SVC in osv pypi; do
  "$D/venv/bin/pip-audit" -s "$SVC" --no-deps --disable-pip -r "$O/closure-main-linux-aarch64.txt" -f json -o "$O/audit-main-$SVC.json" || true
done
for P in x86_64-unknown-linux-gnu aarch64-apple-darwin; do
  "$D/venv/bin/pip-audit" -s osv --no-deps --disable-pip -r "$O/closure-main-uv-$P.txt" -f json -o "$O/audit-main-uv-$P.json" || true
done

# 4. the other shipped Python pins: the Mac service locks (hash-checked) and the voice image's constraints/pins
for L in memory/requirements.lock model/requirements.lock model/convert/requirements.lock \
         model/convert/requirements-linux.lock model/metal/requirements.lock voice/asr/requirements.lock voice/tts/requirements.lock; do
  N=$(echo "$L" | tr / _)
  "$D/venv/bin/pip-audit" -s osv --no-deps --disable-pip --require-hashes -r "$REPO/deploy/macos/$L" -f json -o "$O/audit-mac-$N.json" || true
done
{ grep -E '^[A-Za-z0-9_.-]+==' "$REPO/deploy/voice/constraints.txt"
  grep -hoE '"[A-Za-z0-9_.-]+==[^"]+"' "$REPO/deploy/voice/Dockerfile.asr" "$REPO/deploy/voice/Dockerfile.tts" | tr -d '"'
} | sort -u >"$O/voice-image-pins.txt"
"$D/venv/bin/pip-audit" -s osv --no-deps --disable-pip -r "$O/voice-image-pins.txt" -f json -o "$O/audit-voice-image-pins.json" || true
# optional extras the installer does NOT install (top-level pins only, for information)
"$PY312" -I -c '
import re,sys,tomllib
d=tomllib.load(open(sys.argv[1],"rb"))["project"]["optional-dependencies"]
for k in ("research","web-extract","web-render","nervous-mobile","nervous-cua","train","gpu"):
    for r in d[k]: print(re.sub(r"\[.*?\]","",r))
' "$REPO/pyproject.toml" | sort -u >"$O/optional-extras-pins.txt"
"$D/venv/bin/pip-audit" -s osv --no-deps --disable-pip -r "$O/optional-extras-pins.txt" -f json -o "$O/audit-optional-extras.json" || true

# 5. npm: the optional open-webSearch daemon lock and the dev-only root lock, via OSV querybatch (name+version only)
"$D/venv/bin/python" -I "$E/osv_npm.py" "$REPO/deploy/open-websearch/package-lock.json" >"$O/osv-npm-open-websearch.json"
"$D/venv/bin/python" -I "$E/osv_npm.py" "$REPO/package-lock.json" >"$O/osv-npm-root-dev.json"

# 6. container images: read-only inspect of images already on this machine (no pull)
for R in vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700 \
         searxng/searxng@sha256:fc1d81d7e9d04d3c8b3e23c7162feddf5c3d6aecd32e67a56eaabcb8d8747f79 \
         node@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 \
         us-docker.pkg.dev/android-cuttlefish-artifacts/cuttlefish-orchestration/cuttlefish-orchestration@sha256:b3ff94770ac3a1e3948d1fb2b34fbb75a95a0b7570e43d53db8a14e4d07f4f56 \
         neuroscifi-voice-asr:0.7.0 neuroscifi-voice-tts:0.7.0 neuroscifi-mobile-organs:0.1.0; do
  docker image inspect --format '{{json .RepoDigests}} {{.Id}} created={{.Created}} os={{.Os}}/{{.Architecture}} labels={{json .Config.Labels}}' "$R" 2>&1 | head -c 4000 | sed "s|^|$R :: |"
  echo
done >"$O/images-local.txt"

# 7. compact copies into the evidence folder
cp "$O"/top-main.txt "$O"/pub-vs-main.txt "$O"/pip-audit-version.txt "$O"/closure-main-*.txt "$O"/audit-*.json \
   "$O"/voice-image-pins.txt "$O"/optional-extras-pins.txt "$O"/osv-npm-*.json "$O"/images-local.txt "$E"/
# 7b. follow-ups used for severity and reachability (advisory ids and package name+version only go to OSV)
mkdir -p "$E/osv"
for ID in PYSEC-2026-4403 PYSEC-2026-4404 PYSEC-2026-4405 PYSEC-2026-4406 GHSA-29pf-2h5f-8g72 GHSA-69w3-r845-3855 \
          GHSA-fgcw-684q-jj6r GHSA-x9r9-c232-4q39 GHSA-xrqw-3rrv-vx5w PYSEC-2025-217 GHSA-rrmf-rvhw-rf47 GHSA-7gcm-g887-7qv7 \
          GHSA-h35f-9h28-mq5c GHSA-xmj3-9gf7-h52w GHSA-ghv9-86vm-4v8m GHSA-m6qr-m48x-3xhh GHSA-w3gc-668g-rf8f \
          GHSA-2xp8-p559-r942 GHSA-4x64-245j-54h4 GHSA-9j36-46c5-8qff GHSA-mrhx-c7xc-m3w5; do
  curl -s "https://api.osv.dev/v1/vulns/$ID" >"$E/osv/osv-$ID.json"
done
for V in 0.33.0rc1.dev910 0.33.0rc1 0.32.0; do
  curl -s -X POST https://api.osv.dev/v1/query -d "{\"package\":{\"name\":\"vllm\",\"ecosystem\":\"PyPI\"},\"version\":\"$V\"}" >"$E/osv/osv-vllm-$V.json"
done
# orjson reachability: where scrapling 0.5.1 calls orjson, and what the product calls of scrapling
mkdir -p "$D/whl" && $CAPPED "$D/venv/bin/pip" download -q --no-deps -d "$D/whl" scrapling==0.5.1
(cd "$D/whl" && unzip -q -o scrapling-0.5.1-*.whl -d x && grep -rn orjson x --include=*.py) >"$O/scrapling-orjson-uses.txt"
grep -rn -E 'scrapling|orjson|\.json\(\)|adaptive' "$REPO/src/neuroscifi" --include=*.py >"$O/product-scrapling-uses.txt" || true
# converter inputs pinned by revision + sha256
grep -n -E '"(repo|revision|sha256)"' "$REPO/src/neuroscifi/stack/catalog.json" | grep -A3 Holo >"$O/converter-input-pins.txt" || true
docker image inspect --format '{{json .Config.Labels}}' vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700 >"$O/vllm-labels.json"
cp "$O"/scrapling-orjson-uses.txt "$O"/product-scrapling-uses.txt "$O"/converter-input-pins.txt "$O"/vllm-labels.json "$E"/
# 8. clean up: the venv and caches (results stay in $O and $E)
[ "${KEEP_VENV:-0}" = 1 ] || rm -rf "$D/venv" "$D/whl" "$D/cache" "$D/tmp"/*
