#!/bin/sh
# NeuroSciFi installer: from nothing to your Neuro agent's first answer, on your machine, for your own account.
#
#   curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh
#   curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- --core --yes
#
# To read it first:  curl -fsSLo install.sh https://morohn.github.io/neuroscifi/install.sh
#                    less install.sh
#                    sh install.sh
#
# Four stages: Prepare (look at this computer and recommend an install; nothing is changed), Install (uv, the app
# folder, its Python 3.12 environment, the nsf command; only after your go-ahead), Initialize (`nsf setup`, which
# shows its own plan and asks before it downloads anything) and Awaken (`nsf check`: your Neuro agent's first answer;
# then `nsf start` opens the console). Run with --help for the options and exit codes.
#
# It never uses sudo and never installs system packages: where one is needed it prints the exact command. Everything
# it does is per user: uv in ~/.local/bin, the app in ~/.local/share/neuroscifi/app, the state and the log (both 0600)
# in ~/.local/state/neuroscifi. Running it again continues where it stopped and checks every step again.
#
# The whole script is functions; nothing runs before the last line, so a download cut short runs nothing.

INSTALLER_VERSION=2026-12-11
DEFAULT_REPO=https://github.com/MoRohn/neuroscifi.git
PAGE_COMMAND="curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"
UV_INSTALLER=https://astral.sh/uv/install.sh
WITHOUT_NAMES="search model memory voice autonomy files"
STANDARD_MEMORY_GIB=62      # a computer sold with 64 GiB shows 62-63 GiB to programs (the kernel keeps the rest)
STANDARD_DISK_GB=110        # the download is about 94 GB with the vision model (2 GB must stay free after it)
CORE_DISK_GB=3

usage() {
    cat <<'EOF'
NeuroSciFi installer

Usage: sh install.sh [options]        (or: curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- [options])

  --check            look at this computer and recommend an install; change nothing
  --json             with --check: print one JSON object instead of the text
  --core             the core install: NeuroSciFi without the search engine, the local model, memory by meaning and
                     voice (passed to nsf setup --core)
  --without NAME     leave one part out: search, model, memory, voice, autonomy or files (repeatable; passed to
                     nsf setup)
  --yes              go ahead without asking, nsf setup's downloads included (nsf setup --yes)
  --dir DIR          where the app goes (default ${XDG_DATA_HOME:-~/.local/share}/neuroscifi/app)
  --source DIR       use this NeuroSciFi folder as it is, instead of getting one from GitHub
  --repo URL         get NeuroSciFi from this git repository (default https://github.com/MoRohn/neuroscifi.git)
  --ref REF          the branch or tag to get (default main)
  --no-start         stop after the readiness check (do not run nsf start)
  --dry-run          print every action; change nothing
  -h, --help         this text

Run from inside a NeuroSciFi folder (sh scripts/install/install.sh), it uses that folder as it is.
Without --core the install is the one recommended for this computer: the standard install where it can run the
services, else the core install, with the reason.

Exit codes: 0 ready; 3 installed and set up, but a part needs attention; 2 an error (the message names the stage, the
reason, the fix and the log); 4 this computer cannot run NeuroSciFi yet (nothing was changed); 130 interrupted
(running the same command again continues).
EOF
}

# ---- output ---------------------------------------------------------------------------------------------------------

colours() {
    C_WARN='' C_ERR='' C_BOLD='' C_OFF=''
    if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-dumb}" != dumb ]; then
        C_WARN=$(printf '\033[33m') C_ERR=$(printf '\033[31m') C_BOLD=$(printf '\033[1m') C_OFF=$(printf '\033[0m')
    fi
}

out() { [ "$QUIET" = 1 ] || printf '%s\n' "$*"; }
row() { [ "$QUIET" = 1 ] || printf '  %-15s %s\n' "$1" "$2"; }
more() { [ "$QUIET" = 1 ] || printf '  %-15s %s\n' "" "$1"; }
warn() { [ "$QUIET" = 1 ] || printf '  %-15s %s%s%s\n' "$1" "$C_WARN" "$2" "$C_OFF"; }
stage() {
    STAGE=$1
    [ "$QUIET" = 1 ] || printf '\n%s%s%s\n' "$C_BOLD" "$1" "$C_OFF"
}
# the start of a step that takes a while: its words now, "done" (with the time) when it ends
begin() {
    STEP_START=$(date +%s)
    [ "$QUIET" = 1 ] || printf '  %-15s %s ' "$1" "$2"
}
finish() {
    STEP_TOOK=$(( $(date +%s) - STEP_START ))
    if [ "$STEP_TOOK" -ge 60 ]; then STEP_TOOK="$((STEP_TOOK / 60)) min $((STEP_TOOK % 60)) s"; else STEP_TOOK="$STEP_TOOK s"; fi
    [ "$QUIET" = 1 ] || printf '%s (%s)\n' "${1:-done}" "$STEP_TOOK"
}

short() {
    case $1 in
        "$HOME") printf '~' ;;
        "$HOME"/*) printf '~%s' "${1#"$HOME"}" ;;
        *) printf '%s' "$1" ;;
    esac
}

# a command as a person would type it (arguments with spaces or quotes in single quotes)
shown() {
    SHOWN=
    for SHOWN_ARG in "$@"; do
        case $SHOWN_ARG in
            *[!A-Za-z0-9_./:=,+@%-]*|'') SHOWN_ARG="'$(printf '%s' "$SHOWN_ARG" | sed "s/'/'\\\\''/g")'" ;;
        esac
        SHOWN="${SHOWN}${SHOWN:+ }$SHOWN_ARG"
    done
    printf '%s' "$SHOWN"
}

# one failure: what happened, the fix, and where the details are; then exit 2
fail() {
    FAIL_WHAT=$1 FAIL_FIX=$2
    if [ "$DRY_RUN" != 1 ] && [ "$CHECK" != 1 ]; then
        open_log
        log "error in $STAGE: $FAIL_WHAT"
        [ -n "$STAGE_STARTED" ] && save_state error
    fi
    if [ "$QUIET" = 1 ]; then
        printf '%s\n' "$FAIL_WHAT" >&2
        exit 2
    fi
    printf '\n  %s%s stopped:%s %s\n' "$C_ERR" "$STAGE" "$C_OFF" "$FAIL_WHAT"
    printf '  %-15s %s\n' "Fix" "$FAIL_FIX"
    if [ -n "$LOG_OPEN" ]; then
        printf '  %-15s %s\n' "Details" "$(short "$LOG")"
    fi
    exit 2
}

# ---- small helpers --------------------------------------------------------------------------------------------------

have() { command -v "$1" >/dev/null 2>&1; }

with_timeout() {
    WT_SECONDS=$1
    shift
    if have timeout; then timeout "$WT_SECONDS" "$@"; else "$@"; fi
}

lines_add() {    # lines_add VAR TEXT: append TEXT as one line of VAR
    eval "LA_NOW=\${$1}"
    if [ -n "$LA_NOW" ]; then
        eval "$1=\${LA_NOW}\${NL}\$2"
    else
        eval "$1=\$2"
    fi
}

json_s() {
    printf '"%s"' "$(printf '%s' "$1" | tr -d '\000-\037' | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
}

json_list() {
    JL_FIRST=1
    printf '['
    while IFS= read -r JL_ITEM; do
        [ -n "$JL_ITEM" ] || continue
        [ "$JL_FIRST" = 1 ] || printf ','
        JL_FIRST=0
        json_s "$JL_ITEM"
    done <<EOF
$1
EOF
    printf ']'
}

tf() { if [ "$1" = 1 ]; then printf true; else printf false; fi; }

# shellcheck disable=SC2329  # called through logged()
download() {    # download URL FILE
    if have curl; then
        curl -fsSL --connect-timeout 10 --retry 2 -o "$2" "$1"
    else
        wget -q -T 30 -t 3 -O "$2" "$1"
    fi
}

reachable() {    # reachable URL: any HTTP answer counts (a 404 still means the host answers)
    if have curl; then
        RC_CODE=$(curl -sS -o /dev/null -w '%{http_code}' --connect-timeout 4 --max-time 8 "$1" 2>/dev/null)
        [ -n "$RC_CODE" ] && [ "$RC_CODE" != 000 ]
    elif have wget; then
        wget -q -T 8 -t 1 --spider "$1" >/dev/null 2>&1
        RC_CODE=$?
        [ "$RC_CODE" = 0 ] || [ "$RC_CODE" = 8 ]
    else
        return 1
    fi
}

package_command() {    # the system's own install command for these packages (said, never run)
    if have apt-get; then printf 'sudo apt-get install -y %s' "$*"
    elif have dnf; then printf 'sudo dnf install -y %s' "$*"
    elif have pacman; then printf 'sudo pacman -S --needed %s' "$*"
    elif have zypper; then printf 'sudo zypper install -y %s' "$*"
    elif have apk; then printf 'sudo apk add %s' "$*"
    else printf 'install %s with your system'"'"'s package manager' "$*"
    fi
}

is_app() {
    [ -f "$1/pyproject.toml" ] && grep -q '^name = "neuroscifi"' "$1/pyproject.toml" 2>/dev/null \
        && [ -f "$1/src/neuroscifi/cli.py" ]
}

# ---- log and state --------------------------------------------------------------------------------------------------

open_log() {
    [ -n "$LOG_OPEN" ] && return 0
    mkdir -p "$STATE_DIR" 2>/dev/null && chmod 700 "$STATE_DIR" 2>/dev/null
    if (umask 077 && : >>"$LOG") 2>/dev/null; then
        chmod 600 "$LOG" 2>/dev/null
        LOG_OPEN=1
        printf '\n==== %s  NeuroSciFi installer %s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$INSTALLER_VERSION" \
            "$ARGS_SHOWN" >>"$LOG"
        printf 'prepare: os=%s arch=%s machine=%s memory=%sGiB disk=%sGB gpu=%s docker=%s cdi=%s python312=%s uv=%s git=%s network: github=%s huggingface=%s pypi=%s recommend=%s app=%s\n' \
            "$OS_RAW" "$ARCH_RAW" "$MACHINE" "$MEM_GIB" "$DISK_GB" "$GPU_NAME" "$DOCKER" "$CDI" "$PY312" "${UV_BIN:-none}" \
            "$GIT" "$NET_GITHUB" "$NET_HF" "$NET_PYPI" "$RECOMMEND" "$APP" >>"$LOG"
    else
        LOG=/dev/null
    fi
}

log() { [ -n "$LOG_OPEN" ] && printf '%s\n' "$*" >>"$LOG"; }

logged() {    # logged CMD...: the command's whole output goes to the log, never to the screen
    log "\$ $(shown "$@")"
    "$@" >>"$LOG" 2>&1 </dev/null
}

done_add() {
    case " $DONE " in *" $1 "*) ;; *) DONE="${DONE}${DONE:+ }$1" ;; esac
}

save_state() {    # save_state RESULT: running | interrupted | error | stopped | needs-attention | ready
    [ "$DRY_RUN" = 1 ] || [ "$CHECK" = 1 ] && return 0
    mkdir -p "$STATE_DIR" 2>/dev/null && chmod 700 "$STATE_DIR" 2>/dev/null
    SS_COMPLETE=false
    case $1 in ready|needs-attention) SS_COMPLETE=true ;; esac
    SS_DONE=$(printf '%s' "$DONE" | tr ' ' '\n')
    SS_TMP="$STATE_FILE.tmp.$$"
    (
        umask 077
        {
            printf '{\n  "version": 1,\n  "installer": %s,\n' "$(json_s "$INSTALLER_VERSION")"
            printf '  "started_at": %s,\n  "updated_at": %s,\n' "$(json_s "$STARTED_AT")" \
                "$(json_s "$(date -u '+%Y-%m-%dT%H:%M:%SZ')")"
            printf '  "complete": %s,\n  "result": %s,\n  "stage": %s,\n' "$SS_COMPLETE" "$(json_s "$1")" \
                "$(json_s "$STAGE")"
            printf '  "done": %s,\n' "$(json_list "$SS_DONE")"
            printf '  "choices": {"profile": %s, "without": %s, "dir": %s, "source": %s, "repo": %s, "ref": %s, ' \
                "$(json_s "$PROFILE")" "$(json_list "$(printf '%s' "$WITHOUT" | tr ' ' '\n')")" "$(json_s "$APP")" \
                "$(json_s "$SOURCE")" "$(json_s "$REPO")" "$(json_s "$REF")"
            printf '"yes": %s, "start": %s},\n' "$(tf "$YES")" "$(tf "$((1 - NO_START))")"
            printf '  "versions": {"uv": %s, "app": %s, "python": %s}\n}\n' "$(json_s "$UV_VERSION")" \
                "$(json_s "$APP_VERSION")" "$(json_s "$PY_VERSION")"
        } >"$SS_TMP"
    ) 2>/dev/null && chmod 600 "$SS_TMP" 2>/dev/null && mv -f "$SS_TMP" "$STATE_FILE" 2>/dev/null
    rm -f "$SS_TMP" 2>/dev/null
    return 0
}

on_interrupt() {
    trap - INT TERM
    [ "$QUIET" = 1 ] || printf '\n\n  %sStopped.%s What was done is kept. Run the same command again to continue.\n' \
        "$C_WARN" "$C_OFF"
    if [ "$DRY_RUN" != 1 ] && [ "$CHECK" != 1 ] && [ -n "$STAGE_STARTED" ]; then
        log "interrupted in $STAGE"
        save_state interrupted
    fi
    [ -n "$PARTIAL" ] && rm -rf "$PARTIAL" 2>/dev/null
    exit 130
}

cleanup() {
    [ -n "$TMP" ] && rm -rf "$TMP" 2>/dev/null
    [ -n "$PARTIAL" ] && rm -rf "$PARTIAL" 2>/dev/null
    return 0
}

# ---- arguments ------------------------------------------------------------------------------------------------------

parse_args() {
    while [ $# -gt 0 ]; do
        PA_OPT=$1
        PA_VALUE=
        case $PA_OPT in
            --*=*) PA_VALUE=${PA_OPT#*=} PA_OPT=${PA_OPT%%=*} PA_HAS=1 ;;
            *) PA_HAS=0 ;;
        esac
        case $PA_OPT in
            --dir|--source|--repo|--ref|--without)
                if [ "$PA_HAS" = 0 ]; then
                    [ $# -ge 2 ] || { printf 'install.sh: %s needs a value (see --help)\n' "$PA_OPT" >&2; return 2; }
                    PA_VALUE=$2
                    shift
                fi
                [ -n "$PA_VALUE" ] || { printf 'install.sh: %s needs a value (see --help)\n' "$PA_OPT" >&2; return 2; }
                ;;
        esac
        case $PA_OPT in
            --check) CHECK=1 ;;
            --json) JSON=1 ;;
            --core) CORE=1 ;;
            --yes|-y) YES=1 ;;
            --no-start) NO_START=1 ;;
            --dry-run) DRY_RUN=1 ;;
            --dir) DIR_ARG=$PA_VALUE ;;
            --source) SOURCE=$PA_VALUE ;;
            --repo) REPO=$PA_VALUE ;;
            --ref) REF=$PA_VALUE ;;
            --without)
                case " $WITHOUT_NAMES " in
                    *" $PA_VALUE "*) ;;
                    *) printf 'install.sh: --without takes one of: %s (not %s)\n' "$WITHOUT_NAMES" "$PA_VALUE" >&2
                       return 2 ;;
                esac
                case " $WITHOUT " in *" $PA_VALUE "*) ;; *) WITHOUT="${WITHOUT}${WITHOUT:+ }$PA_VALUE" ;; esac
                ;;
            -h|--help) usage; exit 0 ;;
            *) printf 'install.sh: unknown option %s (see --help)\n' "$PA_OPT" >&2; return 2 ;;
        esac
        shift
    done
    if [ "$JSON" = 1 ] && [ "$CHECK" != 1 ]; then
        printf 'install.sh: --json goes with --check\n' >&2
        return 2
    fi
    if [ -n "$SOURCE" ] && [ -n "$DIR_ARG" ]; then
        printf 'install.sh: --source uses that folder in place, so --dir does not go with it\n' >&2
        return 2
    fi
    return 0
}

# ---- Prepare: what this computer is -----------------------------------------------------------------------------------

detect() {
    OS_RAW=$(uname -s 2>/dev/null) || OS_RAW=unknown
    ARCH_RAW=$(uname -m 2>/dev/null) || ARCH_RAW=unknown
    case $OS_RAW in
        Linux) OS=linux ;;
        Darwin) OS=macos ;;
        MINGW*|MSYS*|CYGWIN*|Windows*) OS=windows ;;
        *) OS=$(printf '%s' "$OS_RAW" | tr '[:upper:]' '[:lower:]') ;;
    esac
    case $ARCH_RAW in
        x86_64|amd64) ARCH=x86_64 ;;
        aarch64|arm64) ARCH=aarch64 ;;
        *) ARCH=$ARCH_RAW ;;
    esac

    MEM_GIB=0
    if [ -r "$SYSROOT/proc/meminfo" ]; then
        MEM_KB=$(awk '/^MemTotal:/ { print $2; exit }' "$SYSROOT/proc/meminfo" 2>/dev/null)
        case $MEM_KB in ''|*[!0-9]*) MEM_KB=0 ;; esac
        MEM_GIB=$(( (MEM_KB + 524288) / 1048576 ))
    elif [ "$OS" = macos ] && have sysctl; then
        MEM_B=$(sysctl -n hw.memsize 2>/dev/null)
        case $MEM_B in ''|*[!0-9]*) MEM_B=0 ;; esac
        MEM_GIB=$(( MEM_B / 1073741824 ))
    fi

    DISK_AT=$APP
    while [ ! -d "$DISK_AT" ] && [ "$DISK_AT" != / ] && [ -n "$DISK_AT" ]; do DISK_AT=$(dirname "$DISK_AT"); done
    DISK_KB=$(df -Pk "$DISK_AT" 2>/dev/null | awk 'NR == 2 { print $4 }')
    case $DISK_KB in ''|*[!0-9]*) DISK_KB=0 ;; esac
    DISK_GB=$(( DISK_KB * 1024 / 1000000000 ))

    GPU_NVIDIA=0 GPU_NAME=
    if have nvidia-smi; then
        GPU_NAME=$(with_timeout 10 nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -n 1 | tr -d '\r')
        [ -n "$GPU_NAME" ] && GPU_NVIDIA=1
    fi
    DGX=0
    if [ "$OS" = linux ] && [ "$ARCH" = aarch64 ]; then
        case $GPU_NAME in *GB10*) DGX=1 ;; esac
        [ -f "$SYSROOT/etc/dgx-release" ] && DGX=1
    fi

    DOCKER=missing DOCKER_INFO=
    if have docker; then
        DOCKER_INFO=$(with_timeout 15 docker info --format '{{json .}}' 2>&1)
        DOCKER_RC=$?
        if [ "$DOCKER_RC" = 0 ] && printf '%s' "$DOCKER_INFO" | grep -q '"ServerVersion":"[^"]' \
                && ! printf '%s' "$DOCKER_INFO" | grep -q '"ServerErrors":\["'; then
            DOCKER=usable
        elif printf '%s' "$DOCKER_INFO" | grep -qi 'permission denied'; then
            DOCKER=no-permission
        else
            DOCKER=not-running
        fi
    fi
    CDI=0
    if printf '%s' "$DOCKER_INFO" | grep -q 'nvidia.com/gpu=all'; then
        CDI=1
    else
        for CDI_FILE in "$SYSROOT"/etc/cdi/* "$SYSROOT"/var/run/cdi/*; do
            [ -f "$CDI_FILE" ] && grep -q 'nvidia.com/gpu' "$CDI_FILE" 2>/dev/null && CDI=1
        done
    fi

    UV_BIN=
    if have uv; then UV_BIN=$(command -v uv); elif [ -x "$BIN_DIR/uv" ]; then UV_BIN=$BIN_DIR/uv; fi
    PY312=0
    if have python3.12; then
        PY312=1
    elif have python3 && python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' >/dev/null 2>&1; then
        PY312=1
    elif [ -n "$UV_BIN" ] && "$UV_BIN" python find 3.12 >/dev/null 2>&1; then
        PY312=1
    fi
    GIT=0; have git && GIT=1
    FETCHER=0; { have curl || have wget; } && FETCHER=1
    TAR=0; have tar && TAR=1

    # what has to be reached: PyPI always; GitHub for the app (unless it is here), for uv and for Python 3.12
    NEED_GITHUB=0
    if [ -z "$IN_PLACE" ]; then case $REPO in *github.com*) NEED_GITHUB=1 ;; esac; fi
    { [ -z "$UV_BIN" ] || [ "$PY312" = 0 ]; } && NEED_GITHUB=1
    NET_GITHUB=0 NET_HF=0 NET_PYPI=0
    if [ "$FETCHER" = 1 ]; then
        reachable https://github.com && NET_GITHUB=1
        reachable https://huggingface.co && NET_HF=1
        reachable https://pypi.org/simple/ && NET_PYPI=1
    fi

    EX_APP=0; is_app "$APP" && EX_APP=1
    EX_RECORD=0 RECORD_DB='' RECORD_PROFILE=''
    if [ -f "$RECORD" ]; then
        EX_RECORD=1
        RECORD_DB=$(sed -n 's/^ *"db": *"\(.*\)",\{0,1\} *$/\1/p' "$RECORD" 2>/dev/null | head -n 1)
        grep -q '"profile": *"core"' "$RECORD" 2>/dev/null && RECORD_PROFILE=core
    fi
    EX_INDIVIDUAL=0
    for EX_PATH in "$RECORD_DB" "${NSF_DB:-}" "$DEFAULT_DB"; do
        [ -n "$EX_PATH" ] && [ -f "$EX_PATH" ] && EX_INDIVIDUAL=1
    done
}

recommend() {
    REASONS='' FIXES='' BLOCKS='' BLOCK_FIX='' STANDARD=0
    case $OS in
        macos)
            MACHINE=mac MACHINE_LABEL="a Mac" RECOMMEND=unsupported
            lines_add REASONS "NeuroSciFi does not install on a Mac yet. The Apple Mac Studio is being built as the second reference machine."
            return ;;
        windows)
            MACHINE=other MACHINE_LABEL="a Windows computer" RECOMMEND=unsupported
            lines_add REASONS "NeuroSciFi does not install on Windows: it runs on 64-bit Linux computers."
            return ;;
        linux) ;;
        *)
            MACHINE=other MACHINE_LABEL="a computer that is not Linux" RECOMMEND=unsupported
            lines_add REASONS "NeuroSciFi installs on 64-bit Linux computers; this one runs $OS_RAW."
            return ;;
    esac
    if [ "$ARCH" != x86_64 ] && [ "$ARCH" != aarch64 ]; then
        MACHINE=other MACHINE_LABEL="a Linux computer" RECOMMEND=unsupported
        lines_add REASONS "NeuroSciFi installs on 64-bit Linux computers (x86_64 or aarch64); this one is $ARCH_RAW."
        return
    fi
    if [ "$DGX" = 1 ]; then
        MACHINE=dgx-spark MACHINE_LABEL="NVIDIA DGX Spark"
    elif [ "$GPU_NVIDIA" = 1 ]; then
        MACHINE=linux-nvidia MACHINE_LABEL="a Linux computer with an NVIDIA GPU"
    else
        MACHINE=linux MACHINE_LABEL="a Linux computer"
    fi

    STANDARD=1
    if [ "$GPU_NVIDIA" = 0 ]; then
        STANDARD=0
        lines_add REASONS "no NVIDIA GPU was found: the local model, memory by meaning and voice need one"
    else
        case $DOCKER in
            missing)
                STANDARD=0
                lines_add REASONS "Docker is not installed: the four services run in Docker"
                lines_add FIXES "install Docker (https://docs.docker.com/engine/install/), then add the services: nsf setup --full" ;;
            no-permission)
                STANDARD=0
                lines_add REASONS "Docker is installed, but your account may not use it yet"
                # shellcheck disable=SC2016  # $USER is for the person to type
                lines_add FIXES 'sudo usermod -aG docker $USER   (then log out and in again, and add the services: nsf setup --full)' ;;
            not-running)
                STANDARD=0
                lines_add REASONS "Docker is installed, but it is not running"
                lines_add FIXES "sudo systemctl start docker   (then add the services: nsf setup --full)" ;;
        esac
        if [ "$DOCKER" = usable ] && [ "$CDI" = 0 ]; then
            STANDARD=0
            lines_add REASONS "Docker cannot give the NVIDIA GPU to a container yet (no CDI device nvidia.com/gpu)"
            lines_add FIXES "sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml   (then add the services: nsf setup --full)"
        fi
        if [ "$MEM_GIB" -lt "$STANDARD_MEMORY_GIB" ]; then
            STANDARD=0
            lines_add REASONS "$MEM_GIB GiB memory: the services hold about 54 GiB"
        fi
    fi
    if [ "$DISK_GB" -lt "$STANDARD_DISK_GB" ]; then
        [ "$STANDARD" = 1 ] || [ "$GPU_NVIDIA" = 1 ] && lines_add REASONS "$DISK_GB GB free disk: the services' download needs about 94 GB"
        STANDARD=0
    fi
    if [ "$STANDARD" = 1 ]; then
        RECOMMEND=standard
        if [ "$DGX" = 1 ]; then
            lines_add REASONS "the reference machine: every service is run and measured on it"
        else
            lines_add REASONS "not a reference machine: setup checks each service and says if one cannot run"
        fi
        if [ "$NET_HF" = 0 ]; then
            lines_add REASONS "huggingface.co does not answer: the model downloads need it"
            lines_add FIXES "check that this computer can reach huggingface.co (a proxy needs HTTPS_PROXY set)"
        fi
    else
        RECOMMEND=core
    fi

    # what every install needs: things this computer must have before anything is changed
    if [ "$DISK_GB" -lt "$CORE_DISK_GB" ]; then
        lines_add BLOCKS "only $DISK_GB GB of disk is free at $(short "$DISK_AT"); the core install needs about $CORE_DISK_GB GB"
        BLOCK_FIX="free some disk space, or choose another place with --dir DIR"
    fi
    if [ "$FETCHER" = 0 ]; then
        lines_add BLOCKS "this computer has neither curl nor wget to download with"
        BLOCK_FIX=$(package_command curl ca-certificates)
    fi
    if [ "$TAR" = 0 ]; then
        lines_add BLOCKS "this computer has no tar to unpack downloads with"
        BLOCK_FIX=$(package_command tar)
    fi
    if [ "$FETCHER" = 1 ]; then
        NET_MISSING=
        [ "$NET_PYPI" = 0 ] && NET_MISSING=pypi.org
        [ "$NEED_GITHUB" = 1 ] && [ "$NET_GITHUB" = 0 ] && NET_MISSING="${NET_MISSING}${NET_MISSING:+ and }github.com"
        if [ -n "$NET_MISSING" ]; then
            lines_add BLOCKS "this computer cannot reach $NET_MISSING, where NeuroSciFi and its parts are downloaded from"
            BLOCK_FIX="check the network connection (behind a proxy, set HTTPS_PROXY), then run the same command again"
        fi
    fi
    REC_REASONS=$REASONS REC_FIXES=$FIXES      # the screen says a blocking reason once, as the stage's stop
    [ -n "$BLOCK_FIX" ] && lines_add FIXES "$BLOCK_FIX"
    REASONS="${REASONS}${BLOCKS:+${REASONS:+$NL}}$BLOCKS"
}

check_json() {
    printf '{"os":%s,"arch":%s,"machine":%s,"machine_label":%s,"memory_gib":%s,"disk_free_gb":%s,' \
        "$(json_s "$OS")" "$(json_s "$ARCH")" "$(json_s "$MACHINE")" "$(json_s "$MACHINE_LABEL")" "$MEM_GIB" "$DISK_GB"
    if [ -n "$GPU_NAME" ]; then GJ_NAME=$(json_s "$GPU_NAME"); else GJ_NAME=null; fi
    printf '"gpu":{"nvidia":%s,"name":%s},"docker":%s,"cdi":%s,"python312":%s,"uv":%s,"git":%s,' \
        "$(tf "$GPU_NVIDIA")" "$GJ_NAME" "$(json_s "$DOCKER")" "$(tf "$CDI")" "$(tf "$PY312")" \
        "$(if [ -n "$UV_BIN" ]; then printf true; else printf false; fi)" "$(tf "$GIT")"
    printf '"network":{"github":%s,"huggingface":%s,"pypi":%s},"recommend":%s,"reasons":%s,"fixes":%s,' \
        "$(tf "$NET_GITHUB")" "$(tf "$NET_HF")" "$(tf "$NET_PYPI")" "$(json_s "$RECOMMEND")" \
        "$(json_list "$REASONS")" "$(json_list "$FIXES")"
    printf '"existing":{"app":%s,"individual":%s,"setup_record":%s}}\n' "$(tf "$EX_APP")" "$(tf "$EX_INDIVIDUAL")" \
        "$(tf "$EX_RECORD")"
}

prepare_report() {
    stage Prepare
    PR_FACTS="$OS_RAW $ARCH_RAW"
    [ "$MEM_GIB" -gt 0 ] && PR_FACTS="$PR_FACTS, $MEM_GIB GiB memory"
    PR_FACTS="$PR_FACTS, $DISK_GB GB free disk"
    row "This computer" "$MACHINE_LABEL ($PR_FACTS)"
    if [ "$RECOMMEND" = unsupported ]; then
        out ""
        out "  $REASONS"
        return 0
    fi
    if [ "$GPU_NVIDIA" = 1 ]; then row "GPU" "$GPU_NAME"; else row "GPU" "no NVIDIA GPU found"; fi
    case $DOCKER in
        usable) if [ "$CDI" = 1 ]; then row "Docker" "usable, and it can give the GPU to a container"
                else row "Docker" "usable"; fi ;;
        no-permission) row "Docker" "installed, but your account may not use it yet" ;;
        not-running) row "Docker" "installed, but not running" ;;
        missing) row "Docker" "not installed" ;;
    esac
    if [ -n "$UV_BIN" ]; then row "uv" "present"; else row "uv" "not yet: the install step adds it"; fi
    if [ "$PY312" = 1 ]; then row "Python 3.12" "present"; else row "Python 3.12" "not yet: uv downloads it"; fi
    if [ "$GIT" = 0 ] && [ -z "$IN_PLACE" ]; then row "git" "not present: NeuroSciFi is downloaded as an archive"; fi
    PR_NET=
    for PR_HOST in github.com:$NET_GITHUB huggingface.co:$NET_HF pypi.org:$NET_PYPI; do
        case $PR_HOST in *:1) PR_NET="${PR_NET}${PR_NET:+, }${PR_HOST%:1}" ;; esac
    done
    if [ "$NET_GITHUB$NET_HF$NET_PYPI" = 111 ]; then row "Network" "github.com, huggingface.co and pypi.org answer"
    elif [ -n "$PR_NET" ]; then warn "Network" "only $PR_NET answer"
    else warn "Network" "none of github.com, huggingface.co and pypi.org answers"; fi
    PR_HERE=''
    [ "$EX_APP" = 1 ] && PR_HERE="the app folder $(short "$APP")"
    if [ "$EX_INDIVIDUAL" = 1 ]; then
        if [ "$EX_RECORD" = 1 ]; then PR_HERE="${PR_HERE}${PR_HERE:+, }your individual"
        else PR_HERE="${PR_HERE}${PR_HERE:+ and }your individual"; fi
    fi
    [ "$EX_RECORD" = 1 ] && PR_HERE="${PR_HERE}${PR_HERE:+ and }the setup record"
    if [ -n "$PR_HERE" ]; then
        row "Already here" "$PR_HERE: kept as they are"
        [ "$RECORD_PROFILE" = core ] && [ "$CORE" != 1 ] && more "(a core install, which setup keeps; nsf setup --full adds the services)"
    else
        row "Already here" "nothing yet"
    fi
    if [ "$RECOMMEND" = standard ]; then
        row "Recommended" "the standard install: NeuroSciFi and its four services (search engine, local model,"
        more "memory by meaning, voice) and the vision model, about 94 GB to download"
    else
        row "Recommended" "the core install: NeuroSciFi without its four services, because"
    fi
    while IFS= read -r PR_LINE; do
        [ -n "$PR_LINE" ] && more "- $PR_LINE"
    done <<EOF
$REC_REASONS
EOF
    if [ -n "$REC_FIXES" ]; then
        PR_FIRST=1
        while IFS= read -r PR_LINE; do
            [ -n "$PR_LINE" ] || continue
            if [ "$PR_FIRST" = 1 ]; then row "To change that" "$PR_LINE"; else more "$PR_LINE"; fi
            PR_FIRST=0
        done <<EOF
$REC_FIXES
EOF
    fi
}

# ---- Install -----------------------------------------------------------------------------------------------------------

has_tty() { ( : </dev/tty ) 2>/dev/null; }

ask_go_ahead() {    # the plan, then one question (or --yes); no terminal and no --yes: nothing is assumed
    out "  This will:"
    [ -z "$UV_BIN" ] && out "    - install uv, the tool that sets up Python programs, from $UV_INSTALLER into $(short "$BIN_DIR")"
    if [ -n "$IN_PLACE" ]; then
        out "    - use NeuroSciFi as it is in $(short "$APP")"
    elif [ "$EX_APP" = 1 ]; then
        out "    - bring $(short "$APP") up to date when it has no changes of yours (else keep it as it is)"
    else
        out "    - get NeuroSciFi ($REF) from $REPO into $(short "$APP")"
    fi
    out "    - set up its Python 3.12 environment in $(short "$APP/.venv") and its packages (about 150 MB)"
    out "    - make the nsf command available in $(short "$BIN_DIR")"
    out "    - then run nsf setup, which shows its own plan and asks before it downloads anything"
    [ "$DRY_RUN" = 1 ] && return 0
    if [ "$YES" = 1 ]; then
        out "  Going ahead (--yes)."
        return 0
    fi
    if [ "$TTY" != 1 ]; then
        out ""
        out "  Nothing was changed: there is no terminal to ask for your go-ahead in."
        out "  Run the installer in a terminal, or give the go-ahead with --yes:"
        out "    $PAGE_COMMAND -s -- --yes${ARGS_SHOWN:+ $ARGS_SHOWN}"
        exit 2
    fi
    printf '  Go ahead? [Y/n] ' >/dev/tty
    GA_ANSWER=
    IFS= read -r GA_ANSWER </dev/tty || GA_ANSWER=n
    case $GA_ANSWER in
        ''|y|Y|yes|Yes|YES) return 0 ;;
    esac
    out "  Stopped. Nothing was changed."
    exit 0
}

uv_version() {    # UV_VERSION: what `uv --version` says, or nothing when uv does not run (a crash said in the log, not here)
    UV_VERSION=$( { "$UV" --version 2>>"${LOG_OPEN:+$LOG}${LOG_OPEN:-/dev/null}" | awk '{ print $2 }'; } 2>/dev/null )
}

install_uv() {
    if [ -n "$UV_BIN" ]; then
        UV=$UV_BIN
        uv_version
        [ -n "$UV_VERSION" ] || fail "$(short "$UV") is here, but it does not run on this computer" \
            "remove it (rm $(short "$UV")) so the installer puts a working one in its place, then run the same command again"
        row "uv" "present ($UV_VERSION)"
        return 0
    fi
    if [ "$DRY_RUN" = 1 ]; then
        row "uv" "would install uv from $UV_INSTALLER into $(short "$BIN_DIR")"
        UV=$BIN_DIR/uv
        return 0
    fi
    begin "uv" "installing uv from $UV_INSTALLER ..."
    logged download "$UV_INSTALLER" "$TMP/uv-install.sh" \
        || { finish "not done"; fail "uv could not be downloaded from $UV_INSTALLER" "check the network connection, then run the same command again"; }
    logged env UV_INSTALL_DIR="$BIN_DIR" UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1 sh "$TMP/uv-install.sh" \
        || { finish "not done"; fail "uv's installer did not finish" "run the same command again; if it stops again, the log says why"; }
    UV=$BIN_DIR/uv
    [ -x "$UV" ] || { finish "not done"; fail "uv's installer ran, but $(short "$UV") is not there" "run the same command again"; }
    uv_version
    [ -n "$UV_VERSION" ] || { finish "not done"; fail "uv was installed, but it does not run on this computer" "the log says how it stopped; uv's own page lists the computers it runs on: https://docs.astral.sh/uv/"; }
    finish "done: uv $UV_VERSION"
    done_add uv
}

tarball_url() {    # the GitHub archive of REPO at REF, or nothing for a repository elsewhere
    case $REPO in
        https://github.com/*/*)
            TB_PATH=${REPO#https://github.com/}
            TB_PATH=${TB_PATH%.git}
            TB_PATH=${TB_PATH%/}
            printf 'https://codeload.github.com/%s/tar.gz/%s' "$TB_PATH" "$REF" ;;
    esac
}

get_app() {
    if [ -n "$IN_PLACE" ]; then
        row "App folder" "$(short "$APP"), used as it is"
        return 0
    fi
    if [ -d "$APP" ] && [ "$EX_APP" != 1 ] && [ -z "$(ls -A "$APP" 2>/dev/null)" ] && [ "$DRY_RUN" != 1 ]; then
        rmdir "$APP" 2>/dev/null    # an empty folder made beforehand: the app goes in its place
    fi
    if [ -e "$APP" ] && [ "$EX_APP" != 1 ] && [ -n "$(ls -A "$APP" 2>/dev/null)" ]; then
        fail "$(short "$APP") exists and is not a NeuroSciFi folder" "choose another place with --dir DIR, or move that folder away"
    fi
    if [ "$EX_APP" = 1 ]; then
        update_app
        return 0
    fi
    if [ "$DRY_RUN" = 1 ]; then
        if [ "$GIT" = 1 ]; then row "App folder" "would get NeuroSciFi ($REF) from $REPO into $(short "$APP")"
        else row "App folder" "would download NeuroSciFi ($REF) as an archive into $(short "$APP")"; fi
        return 0
    fi
    mkdir -p "$(dirname "$APP")" || fail "$(short "$(dirname "$APP")") cannot be created" "choose another place with --dir DIR"
    PARTIAL="$APP.partial"
    rm -rf "$PARTIAL"
    if [ "$GIT" = 1 ]; then
        begin "App folder" "getting NeuroSciFi ($REF) from $REPO, the latest version only ..."
        if ! logged git clone -q --depth 1 --branch "$REF" "$REPO" "$PARTIAL"; then
            rm -rf "$PARTIAL"
            # a commit rather than a branch or a tag: fetch just that one
            { logged git init -q "$PARTIAL" && logged git -C "$PARTIAL" remote add origin "$REPO" \
                && logged git -C "$PARTIAL" fetch -q --depth 1 origin "$REF" \
                && logged git -C "$PARTIAL" checkout -q FETCH_HEAD; } \
                || { finish "not done"; fail "NeuroSciFi could not be fetched from $REPO ($REF)" "check the address and the network, then run the same command again"; }
        fi
        git -C "$PARTIAL" rev-parse HEAD >"$PARTIAL/.git/neuroscifi-installed" 2>/dev/null
    else
        TB=$(tarball_url)
        [ -n "$TB" ] || fail "git is needed to get NeuroSciFi from $REPO" "$(package_command git)"
        begin "App folder" "downloading NeuroSciFi ($REF) as an archive from GitHub ..."
        mkdir -p "$PARTIAL"
        { logged download "$TB" "$TMP/app.tar.gz" && logged tar -xzf "$TMP/app.tar.gz" -C "$PARTIAL" --strip-components=1; } \
            || { finish "not done"; fail "NeuroSciFi could not be downloaded from $TB" "check the network connection, then run the same command again"; }
        printf '%s\n' "$REF" >"$PARTIAL/.neuroscifi-archive"
    fi
    is_app "$PARTIAL" || { finish "not done"; fail "what was downloaded from $REPO is not NeuroSciFi" "check the --repo address"; }
    mv "$PARTIAL" "$APP" || { finish "not done"; fail "$(short "$APP") could not be put in place" "run the same command again"; }
    PARTIAL=
    finish
    done_add app
}

update_app() {
    if [ ! -e "$APP/.git" ]; then
        row "App folder" "$(short "$APP"), kept as it is (installed from an archive; to update it, remove the folder and run again)"
        return 0
    fi
    if [ "$GIT" = 0 ]; then
        row "App folder" "$(short "$APP"), kept as it is (git is not here to update it)"
        return 0
    fi
    UA_CHANGES=$(git -C "$APP" status --porcelain 2>/dev/null)
    if [ -n "$UA_CHANGES" ]; then
        row "App folder" "$(short "$APP"), kept as it is: it has changes of yours"
        return 0
    fi
    if [ "$DRY_RUN" = 1 ]; then
        row "App folder" "would bring $(short "$APP") up to date with $REF (fast-forward only)"
        return 0
    fi
    begin "App folder" "bringing $(short "$APP") up to date ..."
    UA_BEFORE=$(git -C "$APP" rev-parse HEAD 2>/dev/null)
    if ! logged git -C "$APP" fetch -q --depth 1 origin "$REF"; then
        finish "not done"
        warn "" "it could not be fetched (kept as it is; the log says why)"
        return 0
    fi
    UA_NEW=$(git -C "$APP" rev-parse FETCH_HEAD 2>/dev/null)
    UA_MARK=$(cat "$APP/.git/neuroscifi-installed" 2>/dev/null)
    if [ "$UA_NEW" = "$UA_BEFORE" ]; then
        finish "already up to date"
    elif logged git -C "$APP" merge -q --ff-only FETCH_HEAD; then
        finish
    elif [ -n "$UA_MARK" ] && [ "$UA_MARK" = "$UA_BEFORE" ]; then
        # a shallow copy cannot show the ancestry: this is still exactly the commit the installer put here, with no
        # change of yours, so moving it forward loses nothing
        logged git -C "$APP" reset -q --keep FETCH_HEAD || { finish "not done"; fail "$(short "$APP") could not be brought up to date" "run the same command again"; }
        finish
    else
        finish "kept as it is"
        more "it has commits of yours, so it is not moved"
        return 0
    fi
    git -C "$APP" rev-parse HEAD >"$APP/.git/neuroscifi-installed" 2>/dev/null
    done_add app
}

venv_ok() {
    [ -x "$APP/.venv/bin/python" ] \
        && "$APP/.venv/bin/python" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' >/dev/null 2>&1
}

install_python() {
    VENV=$APP/.venv
    if venv_ok; then
        PY_VERSION=$("$VENV/bin/python" -c 'import platform; print(platform.python_version())' 2>/dev/null)
        row "Python" "the environment in $(short "$VENV") is kept (Python $PY_VERSION)"
    elif [ "$DRY_RUN" = 1 ]; then
        row "Python" "would create a Python 3.12 environment in $(short "$VENV")"
    else
        if [ -e "$VENV" ]; then
            [ -n "$IN_PLACE" ] && fail "$(short "$VENV") is not a Python 3.12 environment, and it is yours" \
                "remove it (rm -rf $(short "$VENV")) and run the same command again"
            logged rm -rf "$VENV"
        fi
        if [ "$PY312" = 1 ]; then
            begin "Python" "creating the Python 3.12 environment ..."
        else
            begin "Python" "downloading Python 3.12 and creating the environment (about 30 MB) ..."
        fi
        logged "$UV" venv -p 3.12 "$VENV" \
            || { finish "not done"; fail "the Python 3.12 environment could not be created" "run the same command again; if it stops again, the log says why"; }
        PY_VERSION=$("$VENV/bin/python" -c 'import platform; print(platform.python_version())' 2>/dev/null)
        finish "done: Python $PY_VERSION"
        done_add python
    fi
    if [ "$DRY_RUN" = 1 ]; then
        row "Packages" "would install NeuroSciFi's Python packages: uv pip install -e '.[web,crypto]'"
        return 0
    fi
    if [ -x "$VENV/bin/nsf" ]; then
        begin "Packages" "checking NeuroSciFi's Python packages ..."
    else
        begin "Packages" "installing NeuroSciFi's Python packages (a first install takes a few minutes) ..."
    fi
    logged "$UV" pip install --python "$VENV/bin/python" -e "${APP}[web,crypto]" \
        || { finish "not done"; fail "NeuroSciFi's Python packages could not be installed" "run the same command again (what was downloaded is kept); if it stops again, the log says why"; }
    "$VENV/bin/nsf" --version >/dev/null 2>&1 \
        || { finish "not done"; fail "the nsf command does not run after the install" "run the same command again; if it stops again, the log says why"; }
    finish
    APP_VERSION=$("$VENV/bin/nsf" --version 2>/dev/null | awk '{ print $2 }')
    [ -e "$APP/.git" ] && have git && APP_VERSION="$APP_VERSION $(git -C "$APP" rev-parse --short HEAD 2>/dev/null)"
    done_add packages
}

link_nsf() {
    NSF=$APP/.venv/bin/nsf
    LINK=$BIN_DIR/nsf
    NSF_SAY=$NSF
    if [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$NSF" ]; then
        row "nsf" "$(short "$LINK") already points to this install"
        NSF_SAY=nsf
    elif [ -e "$LINK" ] || [ -L "$LINK" ]; then
        warn "nsf" "$(short "$LINK") is another program's, so it is left as it is"
        more "this install's nsf is $(short "$NSF")"
    elif [ "$DRY_RUN" = 1 ]; then
        row "nsf" "would link $(short "$LINK") to $(short "$NSF")"
        NSF_SAY=nsf
    else
        if ! { mkdir -p "$BIN_DIR" && ln -s "$NSF" "$LINK"; }; then
            fail "$(short "$LINK") could not be created" "run the same command again"
        fi
        row "nsf" "linked: $(short "$LINK")"
        NSF_SAY=nsf
        done_add link
    fi
    if [ "$NSF_SAY" = nsf ]; then
        case ":$PATH:" in
            *":$BIN_DIR:"*) ;;
            *)
                NSF_SAY=$(short "$LINK")
                more "$(short "$BIN_DIR") is not on your PATH yet. To type nsf in a new terminal, add it:"
                more "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.profile   (then open a new terminal)" ;;
        esac
    else
        NSF_SAY=$(short "$NSF")
    fi
}

# ---- Initialize, Awaken ---------------------------------------------------------------------------------------------

run_setup() {
    set -- setup
    [ "$PROFILE" = core ] && set -- "$@" --core
    for RS_NAME in $WITHOUT; do set -- "$@" --without "$RS_NAME"; done
    [ "$YES" = 1 ] && set -- "$@" --yes
    # one question fewer: the individual's usual place, when nothing names one yet
    RS_SHOWN=$(shown nsf "$@")
    if [ "$EX_RECORD" = 0 ] && [ "$EX_INDIVIDUAL" = 0 ] && [ -z "${NSF_DB:-}" ]; then
        set -- "$@" --db "$DEFAULT_DB"
        RS_SHOWN="$RS_SHOWN --db $(short "$DEFAULT_DB")"
    fi
    row "Running" "$RS_SHOWN"
    if [ "$DRY_RUN" = 1 ]; then
        more "(would run; it shows its own plan and asks before it downloads anything)"
        return 0
    fi
    log "\$ $(shown "$NSF" "$@")   (in the terminal: its output is shown there)"
    out ""
    if [ "$TTY" = 1 ]; then "$NSF" "$@" </dev/tty; else "$NSF" "$@" </dev/null; fi
    SETUP_RC=$?
    log "nsf setup exit $SETUP_RC"
    case $SETUP_RC in
        0) done_add setup ;;
        3) done_add setup; ATTENTION=1 ;;
        130) on_interrupt ;;
        *) fail "nsf setup stopped with an error (its message is above)" "fix what it says, then run the same command again" ;;
    esac
    if [ ! -f "$RECORD" ]; then
        out ""
        out "  Setup stopped before it changed anything. To set NeuroSciFi up later: $NSF_SAY setup"
        save_state stopped
        exit 0
    fi
}

run_check() {
    if [ "$DRY_RUN" = 1 ]; then
        row "Check" "would run: nsf check (is NeuroSciFi ready for its first question?)"
        return 0
    fi
    row "Check" "is NeuroSciFi ready for its first question? (nsf check)"
    out ""
    "$NSF" check </dev/null
    CHECK_RC=$?
    log "nsf check exit $CHECK_RC"
    case $CHECK_RC in
        0) done_add check ;;
        3) done_add check; ATTENTION=1 ;;
        130) on_interrupt ;;
        *) fail "NeuroSciFi is installed, but it is not ready yet (the check above says why)" "do what the check says, then: $NSF_SAY check" ;;
    esac
}

awaken() {
    out ""
    if [ "$NO_START" = 1 ]; then
        out "  NeuroSciFi is installed. To start it: $NSF_SAY start"
        out "    It opens the owner console in your browser: ask your Neuro agent a first question there."
        out "    To add a phone: in the console's menu choose \"Add a phone\" and scan its two codes."
        return 0
    fi
    out "  Starting NeuroSciFi ($NSF_SAY start). The owner console opens in your browser:"
    out "    1. Ask your Neuro agent a first question in the console."
    out "    2. To add a phone: in the console's menu choose \"Add a phone\" and scan its two codes."
    out "    3. To stop: press Ctrl-C here. To start again later: $NSF_SAY start"
    [ "$DRY_RUN" = 1 ] && { more "(would run: nsf start)"; return 0; }
    out ""
    trap - INT TERM EXIT
    cleanup
    if [ "$TTY" = 1 ]; then exec "$NSF" start </dev/tty; else exec "$NSF" start </dev/null; fi
}

# ---- the run ----------------------------------------------------------------------------------------------------------

main() {
    NL='
'
    CHECK=0 JSON=0 CORE=0 YES=0 NO_START=0 DRY_RUN=0 QUIET=0 ATTENTION=0
    DIR_ARG='' SOURCE='' REPO=$DEFAULT_REPO REF=main WITHOUT='' STAGE=Prepare STAGE_STARTED='' LOG_OPEN='' TMP=''
    PARTIAL='' UV='' UV_VERSION='' APP_VERSION='' PY_VERSION='' DONE='' NSF='' NSF_SAY=nsf
    parse_args "$@" || exit 2
    ARGS_SHOWN=$(shown "$@")
    [ "$JSON" = 1 ] && QUIET=1
    colours
    GIT_TERMINAL_PROMPT=0       # git never asks for a password: a repository that needs one is an error, said plainly
    export GIT_TERMINAL_PROMPT

    if [ -z "${HOME:-}" ] || [ ! -d "$HOME" ]; then
        printf 'install.sh: HOME is not set to a folder; NeuroSciFi installs for one account, in its home folder\n' >&2
        exit 2
    fi
    SYSROOT=${NSF_INSTALL_SYSROOT:-}     # tests only: where /proc/meminfo, /etc/dgx-release and the CDI folders are read
    DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
    CONFIG_HOME=${XDG_CONFIG_HOME:-$HOME/.config}
    STATE_DIR=${XDG_STATE_HOME:-$HOME/.local/state}/neuroscifi
    STATE_FILE=$STATE_DIR/install.json
    LOG=$STATE_DIR/install.log
    BIN_DIR=$HOME/.local/bin
    RECORD=$CONFIG_HOME/neuroscifi/setup.json
    DEFAULT_DB=$DATA_HOME/neuroscifi/individual.sqlite
    STARTED_AT=$(date -u '+%Y-%m-%dT%H:%M:%SZ')

    # where the app is: --source, else the folder this script sits in (scripts/install/ of a NeuroSciFi folder), else
    # --dir, else the usual place
    IN_PLACE=
    if [ -n "$SOURCE" ]; then
        APP=$(cd "$SOURCE" 2>/dev/null && pwd) || { printf 'install.sh: --source %s: no such folder\n' "$SOURCE" >&2; exit 2; }
        is_app "$APP" || { printf 'install.sh: --source %s is not a NeuroSciFi folder\n' "$SOURCE" >&2; exit 2; }
        IN_PLACE=source
    else
        case $0 in
            */install.sh)
                MY_ROOT=$(cd "$(dirname "$0")/../.." 2>/dev/null && pwd)
                if [ -n "$MY_ROOT" ] && is_app "$MY_ROOT" && [ -z "$DIR_ARG" ]; then APP=$MY_ROOT IN_PLACE=clone; fi ;;
        esac
        if [ -z "$IN_PLACE" ]; then
            APP=${DIR_ARG:-$DATA_HOME/neuroscifi/app}
            case $APP in /*) ;; *) APP=$(pwd)/$APP ;; esac
        fi
    fi

    if [ "$QUIET" != 1 ]; then
        printf '%sNeuroSciFi installer%s\n' "$C_BOLD" "$C_OFF"
        [ "$DRY_RUN" = 1 ] && out "Dry run: every action is shown, nothing is changed."
        [ "$CHECK" = 1 ] && out "Check only: this computer is looked at, nothing is changed."
    fi
    if [ "$CHECK" != 1 ] && [ "$DRY_RUN" != 1 ] && [ -f "$STATE_FILE" ]; then
        if grep -q '"complete": false' "$STATE_FILE" 2>/dev/null; then
            RESUME_STAGE=$(sed -n 's/^ *"stage": *"\([^"]*\)".*/\1/p' "$STATE_FILE" | head -n 1)
            out "Resuming the installation that stopped in ${RESUME_STAGE:-an earlier run}: each step is checked again."
        else
            out "NeuroSciFi was installed here before: each step is checked again, and what is in place is kept."
        fi
    fi

    detect
    recommend
    if [ "$JSON" = 1 ]; then
        check_json
        [ "$RECOMMEND" = unsupported ] && exit 4
        [ -n "$BLOCKS" ] && exit 2
        exit 0
    fi
    prepare_report
    if [ "$RECOMMEND" = unsupported ]; then
        out ""
        out "  Nothing was changed."
        exit 4
    fi
    if [ -n "$BLOCKS" ]; then
        FIRST_BLOCK=$(printf '%s\n' "$BLOCKS" | head -n 1)
        [ "$CHECK" = 1 ] || fail "$FIRST_BLOCK" "$BLOCK_FIX"
        out ""
        while IFS= read -r PR_LINE; do
            [ -n "$PR_LINE" ] && warn "Cannot install" "$PR_LINE"
        done <<EOF
$BLOCKS
EOF
        row "Fix" "$BLOCK_FIX"
        out ""
        out "  This was a check only: nothing was changed. NeuroSciFi cannot be installed until this is fixed."
        exit 2
    fi
    if [ "$CORE" = 1 ] || [ "$RECOMMEND" = core ]; then PROFILE=core; else PROFILE=standard; fi
    if [ "$CHECK" = 1 ]; then
        out ""
        CK_FLAGS=
        [ "$CORE" = 1 ] && CK_FLAGS=" --core"
        for CK_NAME in $WITHOUT; do CK_FLAGS="$CK_FLAGS --without $CK_NAME"; done
        out "  This was a check only: nothing was changed. To install:"
        out "    $PAGE_COMMAND${CK_FLAGS:+ -s --$CK_FLAGS}"
        exit 0
    fi

    stage Install
    if [ "$PROFILE" = core ]; then
        if [ "$CORE" = 1 ]; then row "Installing" "the core install (you chose --core)"; else row "Installing" "the core install (recommended)"; fi
    else
        row "Installing" "the standard install (recommended)"
    fi
    [ -n "$WITHOUT" ] && row "Left out" "$WITHOUT"
    TTY=0; has_tty && TTY=1
    ask_go_ahead
    trap on_interrupt INT TERM
    trap cleanup EXIT
    if [ "$DRY_RUN" != 1 ]; then
        STAGE_STARTED=1
        open_log
        log "profile=$PROFILE without=$WITHOUT"
        done_add prepare
        save_state running
        TMP=$(mktemp -d 2>/dev/null || mktemp -d -t neuroscifi) || fail "a temporary folder could not be made" "free some disk space, then run the same command again"
        [ "$(id -u)" = 0 ] && more "Note: this runs as root, so NeuroSciFi is installed for root. The system install with its own user is deploy/install.sh."
    fi
    out ""
    install_uv
    save_state running
    get_app
    save_state running
    install_python
    save_state running
    link_nsf
    save_state running

    stage Initialize
    save_state running
    run_setup
    save_state running

    stage Awaken
    save_state running
    run_check
    if [ "$ATTENTION" = 1 ]; then save_state needs-attention; else save_state ready; fi
    if [ "$DRY_RUN" = 1 ]; then
        awaken
        out ""
        out "  Dry run: nothing was changed."
        exit 0
    fi
    awaken
    [ "$ATTENTION" = 1 ] && exit 3
    exit 0
}

main "$@"
