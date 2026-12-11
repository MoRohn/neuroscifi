#!/bin/sh
# Real clean-environment runs of scripts/install/install.sh (docs/install/VALIDATION.md records them).
#
# Each run starts a fresh container of a stock image with only what a person who runs `curl ... | sh` has besides
# the base system (curl, ca-certificates, git; procps for the interruption run), as an ordinary account (uid 1000).
# The installer is fed on standard input, as `curl | sh` does, with the committed tree of this checkout as the
# repository (a bare clone, mounted read-only at /src) and --core --yes --no-start; then `nsf check` runs inside.
# The containers reach PyPI, astral.sh and GitHub (uv and its Python 3.12) over the network, as a person's would.
#
#   sh scripts/install/validate_clean.sh [RUN...]     RUN: ubuntu debian resume offline amd64 (default: all)
#
# Results: one screen file per run and results.tsv in $OUT (default /tmp/claude-$(id -u)/nsf-validate).
# Commit first: the containers get what is committed, not the working files.
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${OUT:-/tmp/claude-$(id -u)/nsf-validate}
BRANCH=$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)
COMMIT=$(git -C "$ROOT" rev-parse --short HEAD)
FLAGS="--repo /src --ref $BRANCH --core --yes --no-start"
RUNS=${*:-ubuntu debian resume offline amd64}
AMD64_LIMIT=${AMD64_LIMIT:-1500}      # seconds: the x86 run under qemu is recorded as not finished past this
mkdir -p "$OUT"
rm -rf "$OUT/src.git"
git clone -q --bare "$ROOT" "$OUT/src.git"
cp "$ROOT/scripts/install/install.sh" "$OUT/install.sh"
[ -f "$OUT/results.tsv" ] || printf 'run\timage\tinstaller exit\tseconds\tnsf check exit\tcommit\n' >"$OUT/results.tsv"

image() {    # image NAME BASE [PLATFORM]: the stock image plus curl, ca-certificates, git, procps and a uid-1000 account
    img_platform=${3:+--platform $3}
    # shellcheck disable=SC2086
    docker build -q $img_platform -t "$1" - >/dev/null <<EOF
FROM $2
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      curl ca-certificates git procps >/dev/null && rm -rf /var/lib/apt/lists/* \
 && (userdel -r ubuntu 2>/dev/null || true) && useradd -m -u 1000 -s /bin/sh person
USER person
WORKDIR /home/person
ENV HOME=/home/person
EOF
}

record() {   # record RUN IMAGE EXIT SECONDS CHECK_EXIT
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" "$COMMIT" >>"$OUT/results.tsv"
    printf '== %s (%s): installer exit %s in %s s; nsf check exit %s\n' "$1" "$2" "$3" "$4" "$5"
}

# one fresh container: the installer on stdin, then nsf check
clean_run() {    # clean_run RUN BASE [PLATFORM] [LIMIT]
    run=$1 base=$2 platform=${3:-} limit=${4:-0}
    tag=nsf-validate-$run
    image "$tag" "$base" "$platform" || { record "$run" "$base" build-failed 0 -; return; }
    name=nsf-val-$run-$$
    if [ -n "$platform" ]; then
        docker run -d --name "$name" --memory 6g --platform "$platform" -v "$OUT/src.git:/src:ro" "$tag" sleep infinity \
            >/dev/null
    else
        docker run -d --name "$name" --memory 6g -v "$OUT/src.git:/src:ro" "$tag" sleep infinity >/dev/null
    fi
    docker cp "$OUT/install.sh" "$name:/tmp/install.sh" >/dev/null
    start=$(date +%s)
    if [ "$limit" -gt 0 ]; then
        timeout "$limit" docker exec "$name" sh -c "cat /tmp/install.sh | sh -s -- $FLAGS" >"$OUT/$run.txt" 2>&1
    else
        docker exec "$name" sh -c "cat /tmp/install.sh | sh -s -- $FLAGS" >"$OUT/$run.txt" 2>&1
    fi
    code=$?
    took=$(( $(date +%s) - start ))
    printf '\n---- nsf check ----\n' >>"$OUT/$run.txt"
    docker exec "$name" sh -c '$HOME/.local/bin/nsf check' >>"$OUT/$run.txt" 2>&1
    check=$?
    docker exec "$name" sh -c 'echo; echo "---- install.json ----"; cat ~/.local/state/neuroscifi/install.json; ls -l ~/.local/state/neuroscifi' \
        >>"$OUT/$run.txt" 2>&1
    docker rm -f "$name" >/dev/null
    record "$run" "$base${platform:+ ($platform)}" "$code" "$took" "$check"
}

# interrupted during the Python packages (Ctrl-C to the installer's process group), then run again
resume_run() {
    tag=nsf-validate-debian
    image "$tag" debian:12 || { record resume debian:12 build-failed 0 -; return; }
    name=nsf-val-resume-$$
    docker run -d --name "$name" --memory 6g -v "$OUT/src.git:/src:ro" "$tag" sleep infinity >/dev/null
    docker cp "$OUT/install.sh" "$name:/tmp/install.sh" >/dev/null
    start=$(date +%s)
    docker exec -d "$name" sh -c "setsid sh -c 'cat /tmp/install.sh | sh -s -- $FLAGS' >/tmp/first.txt 2>&1; echo \$? >/tmp/first.exit"
    # inside the container, as soon as uv is installing the packages (a fast network needs only seconds for them):
    # one second in, Ctrl-C to the installer's process group, as a terminal sends it
    docker exec "$name" sh -c 'n=0; until pgrep -f "[u]v pip install" >/dev/null; do sleep 0.05; n=$((n + 1)); [ $n -lt 12000 ] || exit 1; done
        pid=$(pgrep -f "[u]v pip install" | head -n 1); pg=$(ps -o pgid= -p "$pid" | tr -d " ")
        echo "package install (uv): pid $pid, process group $pg" > /tmp/matched.txt
        sleep 1; ps -eo pid,pgid,args > /tmp/ps-at-interrupt.txt; /bin/kill -INT -- "-$pg"'
    until docker exec "$name" test -f /tmp/first.exit; do sleep 1; done
    first=$(docker exec "$name" cat /tmp/first.exit)
    {
        echo "---- first run (interrupted with Ctrl-C during the Python packages) ----"
        docker exec "$name" cat /tmp/first.txt
        echo "exit $first"
        echo "---- processes when Ctrl-C was sent ----"
        docker exec "$name" cat /tmp/matched.txt /tmp/ps-at-interrupt.txt
        echo "---- install.json after the interruption ----"
        docker exec "$name" cat /home/person/.local/state/neuroscifi/install.json
        echo "---- second run ----"
    } >"$OUT/resume.txt" 2>&1
    docker exec "$name" sh -c "cat /tmp/install.sh | sh -s -- $FLAGS" >>"$OUT/resume.txt" 2>&1
    code=$?
    took=$(( $(date +%s) - start ))
    printf '\n---- nsf check ----\n' >>"$OUT/resume.txt"
    docker exec "$name" sh -c '$HOME/.local/bin/nsf check' >>"$OUT/resume.txt" 2>&1
    check=$?
    docker rm -f "$name" >/dev/null
    record resume "debian:12 (first run exit $first)" "$code" "$took" "$check"
}

offline_run() {
    tag=nsf-validate-ubuntu
    image "$tag" ubuntu:24.04 || { record offline ubuntu:24.04 build-failed 0 -; return; }
    start=$(date +%s)
    # shellcheck disable=SC2086  # FLAGS are words
    docker run --rm -i --network none --memory 2g -v "$OUT/src.git:/src:ro" "$tag" sh -s -- $FLAGS \
        <"$OUT/install.sh" >"$OUT/offline.txt" 2>&1
    code=$?
    record offline "ubuntu:24.04 --network none" "$code" "$(( $(date +%s) - start ))" -
}

for run in $RUNS; do
    case $run in
        ubuntu) clean_run ubuntu ubuntu:24.04 ;;
        debian) clean_run debian debian:12 ;;
        resume) resume_run ;;
        offline) offline_run ;;
        amd64) clean_run amd64 ubuntu:24.04 linux/amd64 "$AMD64_LIMIT" ;;
        *) echo "unknown run $run" >&2 ;;
    esac
done
rm -rf "$OUT/src.git"
echo "results: $OUT/results.tsv"
