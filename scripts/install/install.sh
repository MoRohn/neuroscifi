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
# The whole script is functions; nothing runs before the last line, and that line passes a word main() checks first,
# so a download cut short runs nothing (not even main without your options).

INSTALLER_VERSION=2026-12-11
# 1 only in the copies the site hands out as downloads (scripts/site/build_site.py changes this one line):
# "Install-NeuroSF.sh" for Linux and "Install-NeuroSF.command" for a Mac, opened with a double-click. Then the installer
# finds itself a terminal window when it has none, and keeps the window open after an error. curl | sh, sh install.sh: 0.
FROM_DOWNLOAD=0
DEFAULT_REPO=https://github.com/MoRohn/neuroscifi.git
PAGE_COMMAND="curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"
# uv: astral's installer for one uv version, checked against its sha256 before it runs (that installer then checks the
# sha256 of the uv it downloads). To move to a newer uv: put its version in UV_PIN, fetch
# https://astral.sh/uv/<version>/install.sh, and put what `sha256sum install.sh` says in UV_INSTALLER_SHA256.
UV_PIN=0.13.14
UV_INSTALLER=https://astral.sh/uv/$UV_PIN/install.sh
UV_INSTALLER_SHA256=ff643032562f2ad4a85b0553e8c00193521b244b8dfbabaa8b10d4a02b8969b7
WITHOUT_NAMES="search model memory voice autonomy files"
STANDARD_MEMORY_GIB=62      # a computer sold with 64 GiB shows 62-63 GiB to programs (the kernel keeps the rest)
STANDARD_DISK_GB=110        # the download is about 94 GB with the vision model, and room to work after it
CORE_DISK_GB=3

usage() {
    cat <<'EOF'
NeuroSciFi installer

Usage: sh install.sh [options]        (or: curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- [options])

  --check            look at this computer and recommend an install; change nothing
  --json             with --check: print one JSON object instead of the text
  --core             the core install: NeuroSciFi without the search engine, the local model, memory by meaning and
                     voice (passed to nsf setup --core)
  --standard         the standard install even where it is not recommended (passed to nsf setup as --full); Prepare
                     still lists every reason it is not recommended, and the go-ahead says so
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
Without --core or --standard the install is the one recommended for this computer: the standard install on an
NVIDIA DGX Spark that can run its services (the only machine it is run and measured on), else the core install, with
the reason. A Mac with Apple silicon gets the core install, beta: "Beta only on Mac Studio" (built for it, not yet
verified on a real Mac Studio, no guarantee); nsf setup there uses a local model server you already run (Ollama or
LM Studio) and installs none.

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
    if [ "$LOG_OPEN" = 1 ]; then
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
download() {    # download URL FILE: HTTPS only (redirects too), and a stalled download stops instead of hanging
    if have curl; then
        curl -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 10 --retry 2 \
            --speed-limit 1024 --speed-time 60 -o "$2" "$1"
    else
        wget -q --https-only -T 60 -t 3 -O "$2" "$1"
    fi
}

wget_ok() {    # a wget that can be held to HTTPS (GNU wget; busybox's cannot)
    have wget && wget --help 2>&1 | grep -q -- '--https-only'
}

sha256_of() {    # sha256_of FILE: its sha256 in hex, or nothing when this computer has no tool for it
    if have sha256sum; then sha256sum "$1" | awk '{ print $1 }'
    elif have shasum; then shasum -a 256 "$1" | awk '{ print $1 }'
    elif have openssl; then openssl dgst -sha256 "$1" | awk '{ print $NF }'
    fi
}

reachable() {    # reachable URL: any HTTP answer counts (a 404 still means the host answers)
    if have curl; then
        RC_CODE=$(curl -sS -o /dev/null -w '%{http_code}' --connect-timeout 4 --max-time 8 "$1" 2>/dev/null)
        [ -n "$RC_CODE" ] && [ "$RC_CODE" != 000 ]
    elif wget_ok; then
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

# shellcheck disable=SC2012  # the owner's uid is the third field whatever the name holds; find -user is not POSIX
mine() {    # mine PATH: PATH is there, is not a symbolic link, and belongs to this account
    [ -e "$1" ] && [ ! -L "$1" ] && [ "$(ls -ldn "$1" 2>/dev/null | awk '{ print $3 }')" = "$(id -u)" ]
}

# shellcheck disable=SC2012
mine_dir() {    # mine_dir DIR: a folder of this account (a link to one counts: what it leads to is looked at)
    [ -d "$1" ] && [ "$(ls -ldn "$1/" 2>/dev/null | awk '{ print $3 }')" = "$(id -u)" ]
}

safe_url() {    # an address without the name and password an https address can carry
    case $1 in
        https://*@*) printf 'https://%s' "$(printf '%s' "${1#https://}" | sed 's#^[^/]*@##')" ;;
        *) printf '%s' "$1" ;;
    esac
}

shown_safe() {    # shown, with the repository's address as safe_url gives it (for the log and the state)
    SS_ALL=
    for SS_ARG in "$@"; do
        [ "$SS_ARG" = "$REPO" ] && SS_ARG=$REPO_SAFE
        [ "$SS_ARG" = "--repo=$REPO" ] && SS_ARG="--repo=$REPO_SAFE"
        SS_ALL="${SS_ALL}${SS_ALL:+ }$(shown "$SS_ARG")"
    done
    printf '%s' "$SS_ALL"
}

# ---- log and state --------------------------------------------------------------------------------------------------

state_dir() {    # the state folder, made when missing and kept private; false when it is not a folder of this account
    mkdir -p "$STATE_DIR" 2>/dev/null
    mine_dir "$STATE_DIR" && chmod 700 "$STATE_DIR/" 2>/dev/null
}

open_log() {    # tried once; a log that is a link, not a plain file, or another account's is left alone (no log then)
    [ "$LOG_OPEN" = 1 ] && return 0
    [ -n "$LOG_TRIED" ] && return 1
    LOG_TRIED=1
    state_dir || return 1
    if [ -e "$LOG" ] || [ -L "$LOG" ]; then
        if ! { [ -f "$LOG" ] && mine "$LOG"; }; then return 1; fi
    fi
    if (umask 077 && : >>"$LOG") 2>/dev/null && mine "$LOG"; then
        chmod 600 "$LOG" 2>/dev/null
        LOG_OPEN=1
        printf '\n==== %s  NeuroSciFi installer %s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$INSTALLER_VERSION" \
            "$ARGS_LOGGED" >>"$LOG"
        printf 'prepare: os=%s arch=%s machine=%s memory=%sGiB disk=%sGB gpu=%s docker=%s cdi=%s python312=%s uv=%s git=%s network: github=%s huggingface=%s pypi=%s recommend=%s app=%s\n' \
            "$OS_RAW" "$ARCH_RAW" "$MACHINE" "$MEM_GIB" "$DISK_GB" "$GPU_NAME" "$DOCKER" "$CDI" "$PY312" "${UV_BIN:-none}" \
            "$GIT" "$NET_GITHUB" "$NET_HF" "$NET_PYPI" "$RECOMMEND" "$APP" >>"$LOG"
        return 0
    fi
    return 1
}

log() { [ "$LOG_OPEN" = 1 ] && printf '%s\n' "$*" >>"$LOG"; }

logged() {    # logged CMD...: the command's whole output goes to the log (when there is one), never to the screen
    if [ "$LOG_OPEN" = 1 ]; then
        log "\$ $(shown_safe "$@")"
        "$@" >>"$LOG" 2>&1 </dev/null
    else
        "$@" >/dev/null 2>&1 </dev/null
    fi
}

done_add() {
    case " $DONE " in *" $1 "*) ;; *) DONE="${DONE}${DONE:+ }$1" ;; esac
}

save_state() {    # save_state RESULT: running | interrupted | error | stopped | needs-attention | ready
    [ "$DRY_RUN" = 1 ] || [ "$CHECK" = 1 ] && return 0
    state_dir || return 0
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
                "$(json_s "$SOURCE")" "$(json_s "$REPO_SAFE")" "$(json_s "$REF")"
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

# ---- opened with a double-click (FROM_DOWNLOAD=1) --------------------------------------------------------------------

# A double-click on Linux (GNOME Files' "Run as a Program", Dolphin's "Launch") can start the installer without a
# terminal to show anything in: it then opens a terminal window and runs itself again there, once. Each try gets a mark,
# a file named in the window's first arguments (--nsf-window-mark FILE: arguments reach a terminal that hands the
# command to a running instance, the environment may not), which the window's copy deletes as it starts: deleted,
# the window is open and this copy is done (exit 0; the
# window's result is the window's). A try that does not delete it within 20 seconds is given up: this copy deletes the
# mark itself, so a window that opens after that finds its mark gone and stops at once, and only then is the next
# terminal program tried. Whoever deletes the mark first wins, so two installers never run. With no window at all it
# says why and exits 2. Never on a Mac (Finder opens a .command file in Terminal itself), over SSH (ssh -X), for
# --check --json, or without a desktop: then the installer goes on as before (without a terminal it asks for --yes).
in_a_window() {
    [ "$FROM_DOWNLOAD" = 1 ] || return 0
    if [ -n "$WINDOW_MARK" ]; then
        if ! rm "$WINDOW_MARK" 2>/dev/null; then
            printf '%s\n' "This window opened too late: the installer went on without it. Nothing was changed here."
            exit 0
        fi
        IN_WINDOW=1
        return 0
    fi
    [ "$(uname -s 2>/dev/null)" = Linux ] || return 0
    [ "$JSON" = 1 ] && return 0
    [ -z "${SSH_CONNECTION:-}${SSH_TTY:-}" ] || return 0
    has_tty && return 0
    [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || return 0
    IW_SELF=$0
    case $IW_SELF in /*) ;; *) IW_SELF=$(pwd)/$IW_SELF ;; esac
    IW_TRIED='' IW_WHY=''
    # the named terminals before x-terminal-emulator: some programs behind that alternative split -e's words again
    for IW_TERM in xdg-terminal-exec gnome-terminal ptyxis kgx konsole xfce4-terminal alacritty kitty foot wezterm \
            ghostty xterm x-terminal-emulator; do
        have "$IW_TERM" || continue
        if ! IW_MARK=$(mktemp "${TMPDIR:-/tmp}/nsf-window.XXXXXX" 2>/dev/null) || [ -z "$IW_MARK" ]; then
            IW_WHY="it could not make a file in ${TMPDIR:-/tmp} to tell when a terminal window has opened"
            break
        fi
        IW_TRIED="${IW_TRIED}${IW_TRIED:+, }$IW_TERM"
        in_terminal "$IW_TERM" /bin/sh "$IW_SELF" --nsf-window-mark "$IW_MARK" "$@" </dev/null >/dev/null 2>&1 &
        IW_PID=$!
        # Some terminals hand the window to a server and return at once, others stay until the window closes. The
        # launcher is reaped once: one that failed is passed over at once, one that returned 0 has its 20 seconds.
        IW_ALIVE=1 IW_FAILED=0 IW_WAITED=0
        while [ -e "$IW_MARK" ] && [ "$IW_WAITED" -lt 20 ]; do
            if [ "$IW_ALIVE" = 1 ] && ! kill -0 "$IW_PID" 2>/dev/null; then
                IW_ALIVE=0
                wait "$IW_PID" || { IW_FAILED=1; break; }
            fi
            sleep 1
            IW_WAITED=$((IW_WAITED + 1))
        done
        rm "$IW_MARK" 2>/dev/null || exit 0  # the window's copy took its mark: it runs there
        [ "$IW_ALIVE" = 1 ] && [ "$IW_FAILED" = 0 ] && kill "$IW_PID" 2>/dev/null
    done
    if [ -n "$IW_WHY" ]; then :
    elif [ -n "$IW_TRIED" ]; then IW_WHY="none of these terminal programs opened a window: $IW_TRIED"
    else IW_WHY="no terminal program was found to show it in"; fi
    IW_SAY="NeuroSciFi could not start: $IW_WHY. Nothing was changed. Open a terminal and run: sh $(shown "$IW_SELF")
Or follow \"Prefer a terminal\" on https://morohn.github.io/neuroscifi/get/ (one command to paste)."
    if state_dir && { { [ ! -e "$LOG" ] && [ ! -L "$LOG" ]; } || { [ -f "$LOG" ] && mine "$LOG"; }; }; then
        (umask 077 && printf '\n==== %s  NeuroSciFi installer %s  (opened without a terminal)\nerror: %s\n' \
            "$(date '+%Y-%m-%d %H:%M:%S')" "$INSTALLER_VERSION" "$IW_SAY" >>"$LOG") 2>/dev/null
        IW_SAY="$IW_SAY
Details: $(short "$LOG")"
    fi
    if have zenity; then zenity --error --no-markup --title="NeuroSciFi installer" --text="$IW_SAY" >/dev/null 2>&1
    elif have kdialog; then kdialog --title "NeuroSciFi installer" --error "$IW_SAY" >/dev/null 2>&1
    elif have notify-send; then notify-send "NeuroSciFi installer" "$IW_SAY" >/dev/null 2>&1
    fi
    printf '%s\n' "$IW_SAY" >&2
    exit 2
}

# shellcheck disable=SC2329  # called from in_a_window
in_terminal() {    # in_terminal TERM PROGRAM ARGS...: TERM's own way to run PROGRAM with ARGS, each a word of its own
    IT_TERM=$1
    shift
    case $IT_TERM in
        xdg-terminal-exec) "$IT_TERM" "$@" ;;
        gnome-terminal|ptyxis|kgx|kitty|foot) "$IT_TERM" -- "$@" ;;
        wezterm) "$IT_TERM" start -- "$@" ;;
        xfce4-terminal) "$IT_TERM" -x "$@" ;;
        *) "$IT_TERM" -e "$@" ;;        # konsole, alacritty, ghostty, xterm, x-terminal-emulator
    esac
}

# When the installer stops with an error, a window that closes at once would hide why: it waits for Return first.
# Downloads only (FROM_DOWNLOAD=1), and only where a person is looking: the window it opened itself, or a terminal it
# was opened in (a .command in Terminal, a file manager that runs it in a terminal) when the go-ahead is asked, not
# --yes, and not over SSH (ssh -t, expect and tmux may have nobody there). Not after Ctrl-C, and never while nsf start
# runs your Neuro agent.
# shellcheck disable=SC2329  # the EXIT trap's
at_exit() {
    AE_RC=$?
    cleanup
    if [ "$FROM_DOWNLOAD" = 1 ] && [ "$AE_RC" != 0 ] && [ "$AE_RC" != 130 ] && [ "$QUIET" != 1 ] && has_tty; then
        if [ "$IN_WINDOW" = 1 ] || { [ -t 0 ] && [ "$YES" != 1 ] && [ -z "${SSH_CONNECTION:-}${SSH_TTY:-}" ]; }; then
            printf '\n  Press Return to close this window. ' >/dev/tty 2>/dev/null
            IFS= read -r _ </dev/tty 2>/dev/null || :
        fi
    fi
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
            --standard) WANT_STANDARD=1 ;;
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
    case $REF in
        -*) printf 'install.sh: --ref takes a branch, a tag or a commit (not %s)\n' "$REF" >&2; return 2 ;;
    esac
    case $REPO in
        -*) printf 'install.sh: --repo takes an https://, ssh:// or git@ address, or a folder (not %s)\n' "$REPO" >&2
            return 2 ;;
        https://*|ssh://*|git@*|/*) ;;
        *) if [ ! -d "$REPO" ]; then
               printf 'install.sh: --repo takes an https://, ssh:// or git@ address, or a folder (not %s)\n' \
                   "$REPO" >&2
               return 2
           fi ;;
    esac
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

    # free disk: the core install's at the app folder; the standard install's where its download lands (the models
    # in the data folder, the images in Docker's own folder), the smaller of the two
    free_gb "$APP"
    DISK_GB=$FG_GB DISK_AT=$FG_AT
    free_gb "$DATA_HOME/neuroscifi"
    STD_DISK_GB=$FG_GB STD_DISK_AT=$FG_AT

    GPU_NVIDIA=0 GPU_NAME='' DGX=0 DOCKER=missing DOCKER_INFO='' DOCKER_KIND=docker CDI=0
    MAC_STUDIO=0 MAC_MODEL=''
    [ "$OS" = linux ] && detect_linux
    [ "$OS" = macos ] && [ "$ARCH" = aarch64 ] && detect_mac

    UV_BIN=
    if have uv; then UV_BIN=$(command -v uv); elif [ -x "$BIN_DIR/uv" ]; then UV_BIN=$BIN_DIR/uv; fi
    VENV_OK=0; venv_ok && VENV_OK=1
    PY312=0
    if have python3.12; then
        PY312=1
    elif have python3 && python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' >/dev/null 2>&1; then
        PY312=1
    elif [ -n "$UV_BIN" ] && "$UV_BIN" python find 3.12 >/dev/null 2>&1; then
        PY312=1
    fi
    GIT=0; have git && GIT=1
    FETCHER=0; { have curl || wget_ok; } && FETCHER=1
    TAR=0; have tar && TAR=1

    EX_APP=0; is_app "$APP" && EX_APP=1
    EX_RECORD=0 RECORD_DB='' RECORD_PROFILE=''
    if [ -f "$RECORD" ]; then
        EX_RECORD=1
        RECORD_DB=$(sed -n 's/^ *"db": *"\(.*\)",\{0,1\} *$/\1/p' "$RECORD" 2>/dev/null | head -n 1)
        if grep -q '"profile": *"core"' "$RECORD" 2>/dev/null; then RECORD_PROFILE=core
        elif grep -q '"profile": *"full"' "$RECORD" 2>/dev/null; then RECORD_PROFILE=full; fi
    fi
    EX_INDIVIDUAL=0
    for EX_PATH in "$RECORD_DB" "${NSF_DB:-}" "$DEFAULT_DB"; do
        [ -n "$EX_PATH" ] && [ -f "$EX_PATH" ] && EX_INDIVIDUAL=1
    done

    # what has to be reached: the package index (unless the environment is in place already, then it only warns);
    # GitHub for the app when it is not here yet, for uv when it is missing and for Python 3.12 when it is needed
    INDEX_URL=${UV_DEFAULT_INDEX:-${UV_INDEX_URL:-https://pypi.org/simple/}}
    INDEX_HOST=$(printf '%s' "$INDEX_URL" | sed -e 's#^[A-Za-z+]*://##' -e 's#^[^/]*@##' -e 's#[/:].*##')
    NEED_GITHUB=0
    if [ -z "$IN_PLACE" ] && [ "$EX_APP" = 0 ]; then case $REPO in *github.com*) NEED_GITHUB=1 ;; esac; fi
    [ -z "$UV_BIN" ] && NEED_GITHUB=1
    [ "$PY312" = 0 ] && [ "$VENV_OK" = 0 ] && NEED_GITHUB=1
    NET_GITHUB=0 NET_HF=0 NET_PYPI=0
    if [ "$FETCHER" = 1 ]; then
        reachable https://github.com && NET_GITHUB=1
        reachable https://huggingface.co && NET_HF=1
        reachable "$INDEX_URL" && NET_PYPI=1
    fi
}

free_gb() {    # free_gb PATH: FG_GB, the GB free on the disk PATH (or its nearest existing folder) is on, and FG_AT
    FG_AT=$1
    while [ ! -d "$FG_AT" ] && [ "$FG_AT" != / ] && [ -n "$FG_AT" ]; do FG_AT=$(dirname "$FG_AT"); done
    FG_KB=$(df -Pk "$FG_AT" 2>/dev/null | awk 'NR == 2 { print $4 }')
    case $FG_KB in ''|*[!0-9]*) FG_KB=0 ;; esac
    FG_GB=$(( FG_KB * 1024 / 1000000000 ))
}

detect_linux() {    # the GPU, the DGX Spark and Docker: looked for on Linux only
    if have nvidia-smi; then
        if DL_OUT=$(with_timeout 10 nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null); then
            GPU_NAME=$(printf '%s\n' "$DL_OUT" | head -n 1 | tr -d '\r')
            case $GPU_NAME in *"No devices"*|*[Ff]ailed*|*NVIDIA-SMI\ has*) GPU_NAME= ;; esac
        fi
        [ -n "$GPU_NAME" ] && GPU_NVIDIA=1
    fi
    if [ "$ARCH" = aarch64 ]; then
        case $GPU_NAME in *GB10*) DGX=1 ;; esac
        grep -qi spark "$SYSROOT/etc/dgx-release" 2>/dev/null && DGX=1
    fi

    if have docker; then
        case $(with_timeout 10 docker --version 2>/dev/null) in *[Pp]odman*) DOCKER_KIND=podman ;; esac
        DOCKER_INFO=$(with_timeout 15 docker info --format '{{json .}}' 2>&1)
        DOCKER_RC=$?
        if [ "$DOCKER_KIND" = podman ]; then
            DOCKER=not-running
        elif [ "$DOCKER_RC" = 0 ] && printf '%s' "$DOCKER_INFO" | grep -q '"ServerVersion":"[^"]' \
                && ! printf '%s' "$DOCKER_INFO" | grep -q '"ServerErrors":\["'; then
            DOCKER=usable
        elif printf '%s' "$DOCKER_INFO" | grep -qi 'permission denied'; then
            DOCKER=no-permission
        else
            DOCKER=not-running
        fi
        # rootless Docker: its daemon is the account's own (systemctl --user), not the system's
        case "${DOCKER_HOST:-}$DOCKER_INFO" in *unix:///run/user/*|*rootless*) [ "$DOCKER_KIND" = podman ] || DOCKER_KIND=rootless ;; esac
        DOCKER_ROOT=$(printf '%s' "$DOCKER_INFO" | sed -n 's/.*"DockerRootDir":"\([^"]*\)".*/\1/p' | head -n 1)
        if [ "$DOCKER" = usable ] && [ -n "$DOCKER_ROOT" ]; then
            free_gb "$DOCKER_ROOT"
            [ "$FG_GB" -lt "$STD_DISK_GB" ] && STD_DISK_GB=$FG_GB STD_DISK_AT=$FG_AT
        fi
    fi
    if printf '%s' "$DOCKER_INFO" | grep -q 'nvidia.com/gpu=all'; then
        CDI=1
    else
        for CDI_FILE in "$SYSROOT"/etc/cdi/* "$SYSROOT"/var/run/cdi/*; do
            [ -f "$CDI_FILE" ] && grep -q 'nvidia.com/gpu' "$CDI_FILE" 2>/dev/null && CDI=1
        done
    fi
}

# A Mac with Apple silicon: the core install, beta. Mac Studio by its model name (system_profiler), else by its model
# identifier (sysctl hw.model: Mac13,1 Mac13,2 M1; Mac14,13 Mac14,14 M2; Mac15,14 M3 Ultra; Mac16,9 M4 Max). A local
# model server the person already runs is looked for on its usual loopback port; nothing is installed for it.
detect_mac() {
    DM_NAME=$(with_timeout 10 system_profiler SPHardwareDataType 2>/dev/null | sed -n 's/^ *Model Name: *//p' | head -n 1)
    DM_ID=$(sysctl -n hw.model 2>/dev/null)
    case $DM_NAME in
        "Mac Studio"*) MAC_STUDIO=1 ;;
        '') case $DM_ID in Mac13,1|Mac13,2|Mac14,13|Mac14,14|Mac15,14|Mac16,9) MAC_STUDIO=1 ;; esac ;;
    esac
    if reachable http://127.0.0.1:11434/v1/models; then MAC_MODEL="Ollama (127.0.0.1:11434)"
    elif reachable http://127.0.0.1:1234/v1/models; then MAC_MODEL="LM Studio (127.0.0.1:1234)"; fi
}

recommend() {
    REASONS='' FIXES='' BLOCKS='' BLOCK_FIX='' STANDARD=0 INDEX_DOWN_OK=0
    case $OS in
        macos)
            if [ "$ARCH" != aarch64 ]; then
                MACHINE=mac MACHINE_LABEL="a Mac with an Intel processor" RECOMMEND=unsupported
                lines_add REASONS "NeuroSciFi does not install on a Mac with an Intel processor. On a Mac it needs Apple silicon (beta, built for the Mac Studio)."
                return
            fi
            MACHINE=mac RECOMMEND=core
            if [ "$MAC_STUDIO" = 1 ]; then MACHINE_LABEL="Mac Studio"; else MACHINE_LABEL="a Mac with Apple silicon"; fi
            lines_add REASONS "the local model, the search engine, voice and the vision model run in Docker with an NVIDIA GPU, which a Mac does not have; memory by meaning runs on a Mac (beta), added after the install with: nsf setup --with memory"
            needs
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
        esac
        if [ "$DOCKER_KIND" = podman ]; then
            STANDARD=0
            lines_add REASONS "the docker command here is Podman's: the four services are run and measured with Docker Engine"
            lines_add FIXES "install Docker Engine (https://docs.docker.com/engine/install/), then add the services: nsf setup --full"
        elif [ "$DOCKER" = not-running ]; then
            STANDARD=0
            lines_add REASONS "Docker is installed, but it is not running"
            if [ "$DOCKER_KIND" = rootless ]; then
                lines_add FIXES "systemctl --user start docker   (your own rootless Docker; then add the services: nsf setup --full)"
            else
                lines_add FIXES "start Docker (on most systems: sudo systemctl start docker), then add the services: nsf setup --full"
            fi
        fi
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
    # a standard install set up before has its download in place: the disk it needs is no longer free disk
    if [ "$STD_DISK_GB" -lt "$STANDARD_DISK_GB" ] && [ "$RECORD_PROFILE" != full ]; then
        [ "$STANDARD" = 1 ] || [ "$GPU_NVIDIA" = 1 ] && lines_add REASONS \
            "$STD_DISK_GB GB free at $(short "$STD_DISK_AT"): the standard install needs about $STANDARD_DISK_GB GB free (a 94 GB download and room to work)"
        STANDARD=0
    fi
    # the standard install is recommended only where it is run and measured: on the DGX Spark. Elsewhere it can be
    # asked for (--standard); nothing here checks a discrete GPU's own memory, which the local model alone needs ~44 GiB of
    if [ "$MACHINE" = linux-nvidia ]; then
        lines_add REASONS "the standard install is run and measured only on the NVIDIA DGX Spark; to try it here: --standard"
        STANDARD=0
    fi
    if [ "$STANDARD" = 1 ]; then
        RECOMMEND=standard
        lines_add REASONS "the reference machine: every service is run and measured on it"
        if [ "$NET_HF" = 0 ]; then
            lines_add REASONS "huggingface.co does not answer: the model downloads need it"
            lines_add FIXES "check that this computer can reach huggingface.co (a proxy needs HTTPS_PROXY set)"
        fi
    else
        RECOMMEND=core
    fi
    needs
}

needs() {    # what every install needs: things this computer must have before anything is changed
    if [ "$DISK_GB" -lt "$CORE_DISK_GB" ]; then
        lines_add BLOCKS "only $DISK_GB GB of disk is free at $(short "$DISK_AT"); the core install needs about $CORE_DISK_GB GB"
        BLOCK_FIX="free some disk space, or choose another place with --dir DIR"
    fi
    if [ "$FETCHER" = 0 ]; then
        lines_add BLOCKS "this computer has no curl to download with (nor a wget that can be held to HTTPS)"
        BLOCK_FIX=$(package_command curl ca-certificates)
    fi
    if [ "$TAR" = 0 ]; then
        lines_add BLOCKS "this computer has no tar to unpack downloads with"
        BLOCK_FIX=$(package_command tar)
    fi
    if [ "$FETCHER" = 1 ]; then
        NET_MISSING=
        # the package index: needed to install the packages, not to keep an environment that is in place
        if [ "$NET_PYPI" = 0 ]; then
            if [ "$VENV_OK" = 1 ] && [ -x "$APP/.venv/bin/nsf" ]; then
                INDEX_DOWN_OK=1
            else
                NET_MISSING=$INDEX_HOST
            fi
        fi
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
    if [ "$MACHINE" = mac ]; then
        row "Beta" "Beta only on Mac Studio: built for it, not yet verified on a real Mac Studio, no guarantee"
        [ "$MAC_STUDIO" = 1 ] || more "(this Mac is not a Mac Studio: untested beyond the Mac Studio it is built for)"
        if [ -n "$MAC_MODEL" ]; then row "Local model" "$MAC_MODEL answers: setup uses it to write answers"
        else row "Local model" "none running (an Ollama or LM Studio you already run is used; nothing is installed for it)"; fi
    fi
    [ "$OS" = linux ] && if [ "$GPU_NVIDIA" = 1 ]; then row "GPU" "$GPU_NAME"; else row "GPU" "no NVIDIA GPU found"; fi
    [ "$OS" = linux ] && case $DOCKER in
        usable) if [ "$CDI" = 1 ]; then row "Docker" "usable, and it can give the GPU to a container"
                else row "Docker" "usable"; fi ;;
        no-permission) row "Docker" "installed, but your account may not use it yet" ;;
        not-running) if [ "$DOCKER_KIND" = podman ]; then row "Docker" "the docker command here is Podman's"
                     elif [ "$DOCKER_KIND" = rootless ]; then row "Docker" "rootless Docker, installed but not running"
                     else row "Docker" "installed, but not running"; fi ;;
        missing) row "Docker" "not installed" ;;
    esac
    if [ -n "$UV_BIN" ]; then row "uv" "present"; else row "uv" "not yet: the install step adds it"; fi
    if [ "$PY312" = 1 ]; then row "Python 3.12" "present"
    elif [ "$VENV_OK" = 1 ]; then row "Python 3.12" "present in the app's environment"
    else row "Python 3.12" "not yet: uv downloads it"; fi
    if [ "$GIT" = 0 ] && [ -z "$IN_PLACE" ]; then row "git" "not present: NeuroSciFi is downloaded as an archive"; fi
    PR_NET=
    for PR_HOST in github.com:$NET_GITHUB huggingface.co:$NET_HF $INDEX_HOST:$NET_PYPI; do
        case $PR_HOST in *:1) PR_NET="${PR_NET}${PR_NET:+, }${PR_HOST%:1}" ;; esac
    done
    if [ "$NET_GITHUB$NET_HF$NET_PYPI" = 111 ]; then row "Network" "github.com, huggingface.co and $INDEX_HOST answer"
    elif [ -n "$PR_NET" ]; then warn "Network" "only $PR_NET answer"
    else warn "Network" "none of github.com, huggingface.co and $INDEX_HOST answers"; fi
    [ "$INDEX_DOWN_OK" = 1 ] && more "without $INDEX_HOST, the Python packages already installed are kept as they are"
    if [ "$EX_APP$EX_INDIVIDUAL$EX_RECORD" = 000 ]; then
        row "Already here" "nothing yet"
    else
        PR_FIRST=1
        if [ "$EX_APP" = 1 ]; then
            if [ -n "$IN_PLACE" ]; then PR_LINE="used as it is"; else PR_LINE="updated only by a fast-forward"; fi
            row "Already here" "the app folder $(short "$APP") ($PR_LINE)"
            PR_FIRST=0
        fi
        if [ "$EX_INDIVIDUAL" = 1 ]; then
            if [ "$PR_FIRST" = 1 ]; then row "Already here" "your individual (kept as it is)"
            else more "your individual (kept as it is)"; fi
            PR_FIRST=0
        fi
        if [ "$EX_RECORD" = 1 ]; then
            case $RECORD_PROFILE in
                core) PR_LINE="your setup choices: a core install" ;;
                full) PR_LINE="your setup choices: the standard install" ;;
                *) PR_LINE="your setup choices" ;;
            esac
            if [ "$CORE" = 1 ] && [ "$RECORD_PROFILE" != core ]; then PR_LINE="$PR_LINE (--core changes it to the core install)"
            elif [ -n "$RECORD_PROFILE" ]; then PR_LINE="$PR_LINE (setup keeps it)"; fi
            if [ "$PR_FIRST" = 1 ]; then row "Already here" "$PR_LINE"; else more "$PR_LINE"; fi
            [ "$KEEP_RECORD" = 1 ] && [ "$RECORD_PROFILE" = core ] && more "(nsf setup --full adds the services to it)"
        fi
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
    [ "$KEEP_RECORD" = 1 ] && more "(for reference only: setup keeps the install it recorded)"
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
    [ -z "$UV_BIN" ] && out "    - install uv $UV_PIN, the tool that sets up Python programs, into $(short "$BIN_DIR") (astral's installer, checked against its sha256)"
    if [ -n "$IN_PLACE" ]; then
        out "    - use NeuroSciFi as it is in $(short "$APP")"
    elif [ "$EX_APP" = 1 ]; then
        out "    - bring $(short "$APP") up to date when it has no changes of yours (else keep it as it is)"
    else
        out "    - get NeuroSciFi ($REF) from $REPO_SAFE into $(short "$APP")"
    fi
    out "    - set up its Python 3.12 environment in $(short "$APP/.venv") and its packages (about 150 MB)"
    out "    - make the nsf command available in $(short "$BIN_DIR")"
    out "    - then run nsf setup, which shows its own plan and asks before it downloads anything"
    if [ "$WANT_STANDARD" = 1 ] && [ "$RECOMMEND" != standard ]; then
        out "      (with --full: the standard install you asked for, which is not recommended on this computer)"
    fi
    [ "$DRY_RUN" = 1 ] && return 0
    if [ "$YES" = 1 ]; then
        out "  Going ahead (--yes)."
        return 0
    fi
    if [ "$TTY" != 1 ]; then
        out ""
        out "  Nothing was changed: there is no terminal to ask for your go-ahead in."
        out "  Run the installer in a terminal, or give the go-ahead with --yes:"
        case $FROM_DOWNLOAD:$0 in
            1:*|*/install.sh|*:install.sh) out "    sh $(shown "$0") --yes${ARGS_SHOWN:+ $ARGS_SHOWN}" ;;
            *) out "    $PAGE_COMMAND -s -- --yes${ARGS_SHOWN:+ $ARGS_SHOWN}" ;;
        esac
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
    if [ "$LOG_OPEN" = 1 ]; then
        UV_VERSION=$( { "$UV" --version 2>>"$LOG" | awk '{ print $2 }'; } 2>/dev/null )
    else
        UV_VERSION=$( { "$UV" --version 2>/dev/null | awk '{ print $2 }'; } 2>/dev/null )
    fi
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
        row "uv" "would install uv $UV_PIN from $UV_INSTALLER into $(short "$BIN_DIR")"
        UV=$BIN_DIR/uv
        return 0
    fi
    begin "uv" "installing uv $UV_PIN from $UV_INSTALLER ..."
    logged download "$UV_INSTALLER" "$TMP/uv-install.sh" \
        || { finish "not done"; fail "uv could not be downloaded from $UV_INSTALLER" "check the network connection, then run the same command again"; }
    IU_SUM=$(sha256_of "$TMP/uv-install.sh")
    [ -n "$IU_SUM" ] || { finish "not done"; fail "this computer has no sha256sum to check uv's installer with" "$(package_command coreutils)"; }
    log "uv installer sha256 $IU_SUM (expected $UV_INSTALLER_SHA256)"
    [ "$IU_SUM" = "$UV_INSTALLER_SHA256" ] || { finish "not done"; fail "uv's installer from $UV_INSTALLER is not the one this installer was made with (its sha256 differs), so it was not run" "run the same command again later; if it says this again, tell the NeuroSciFi project (https://github.com/MoRohn/neuroscifi/issues)"; }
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
        if [ "$GIT" = 1 ]; then row "App folder" "would get NeuroSciFi ($REF) from $REPO_SAFE into $(short "$APP")"
        else row "App folder" "would download NeuroSciFi ($REF) as an archive into $(short "$APP")"; fi
        return 0
    fi
    GA_PARENT=$(dirname "$APP")
    mkdir -p "$GA_PARENT" 2>/dev/null
    mine_dir "$GA_PARENT" || fail "$(short "$GA_PARENT"), where the app folder would go, is not a folder of your account" \
        "choose a place in a folder of yours with --dir DIR"
    # what an earlier run of the installer left half-made (its staging folders carry a mark), and only that
    for GA_OLD in "$GA_PARENT"/.neuroscifi-app.*; do
        [ -f "$GA_OLD/.neuroscifi-staging" ] && mine "$GA_OLD" && rm -rf "$GA_OLD"
    done
    PARTIAL=$(mktemp -d "$GA_PARENT/.neuroscifi-app.XXXXXX") \
        || fail "a folder could not be made in $(short "$GA_PARENT")" "free some disk space, or choose another place with --dir DIR"
    : >"$PARTIAL/.neuroscifi-staging"
    GA_NEW=$PARTIAL/app
    if [ "$GIT" = 1 ]; then
        begin "App folder" "getting NeuroSciFi ($REF) from $REPO_SAFE, the latest version only ..."
        if ! logged git clone -q --depth 1 --branch "$REF" -- "$REPO" "$GA_NEW"; then
            rm -rf "$GA_NEW"
            # a commit rather than a branch or a tag: fetch just that one
            { logged git init -q -- "$GA_NEW" && logged git -C "$GA_NEW" remote add -- origin "$REPO" \
                && logged git -C "$GA_NEW" fetch -q --depth 1 -- origin "$REF" \
                && logged git -C "$GA_NEW" checkout -q FETCH_HEAD --; } \
                || { finish "not done"; fail "NeuroSciFi could not be fetched from $REPO_SAFE ($REF)" "check the address and the network, then run the same command again"; }
        fi
        git -C "$GA_NEW" rev-parse HEAD >"$GA_NEW/.git/neuroscifi-installed" 2>/dev/null
    else
        TB=$(tarball_url)
        [ -n "$TB" ] || fail "git is needed to get NeuroSciFi from $REPO_SAFE" "$(package_command git)"
        begin "App folder" "downloading NeuroSciFi ($REF) as an archive from GitHub ..."
        mkdir -p "$GA_NEW"
        { logged download "$TB" "$TMP/app.tar.gz" && logged tar -xzf "$TMP/app.tar.gz" -C "$GA_NEW" --strip-components=1; } \
            || { finish "not done"; fail "NeuroSciFi could not be downloaded from $TB" "check the network connection, then run the same command again"; }
        printf '%s\n' "$REF" >"$GA_NEW/.neuroscifi-archive"
    fi
    is_app "$GA_NEW" || { finish "not done"; fail "what was downloaded from $REPO_SAFE is not NeuroSciFi" "check the --repo address"; }
    mv "$GA_NEW" "$APP" || { finish "not done"; fail "$(short "$APP") could not be put in place" "run the same command again"; }
    rm -rf "$PARTIAL"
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
    if ! UA_CHANGES=$(git -C "$APP" status --porcelain 2>/dev/null); then
        row "App folder" "$(short "$APP"), kept as it is (git cannot read it here)"
        return 0
    fi
    if [ -n "$UA_CHANGES" ]; then
        row "App folder" "$(short "$APP"), kept as it is: it has changes of yours"
        return 0
    fi
    # only the branch the installer gets (or the very commit it put here), from the same repository
    UA_BEFORE=$(git -C "$APP" rev-parse HEAD 2>/dev/null)
    UA_MARK=$(cat "$APP/.git/neuroscifi-installed" 2>/dev/null)
    UA_BRANCH=$(git -C "$APP" symbolic-ref -q --short HEAD 2>/dev/null)
    if [ -n "$UA_BRANCH" ] && [ "$UA_BRANCH" != "$REF" ]; then
        row "App folder" "$(short "$APP"), kept as it is: it is on the branch $UA_BRANCH, not $REF"
        return 0
    fi
    if [ -z "$UA_BRANCH" ] && { [ -z "$UA_MARK" ] || [ "$UA_MARK" != "$UA_BEFORE" ]; }; then
        row "App folder" "$(short "$APP"), kept as it is: it is not on a branch (a commit checked out by hand)"
        return 0
    fi
    UA_ORIGIN=$(git -C "$APP" config --get remote.origin.url 2>/dev/null)
    if [ "$(printf '%s' "${UA_ORIGIN%/}" | sed 's/\.git$//')" != "$(printf '%s' "${REPO%/}" | sed 's/\.git$//')" ]; then
        row "App folder" "$(short "$APP"), kept as it is: it comes from $(safe_url "${UA_ORIGIN:-no repository}"), not $REPO_SAFE"
        more "(to update it from there: git -C $(shown "$APP") pull --ff-only)"
        return 0
    fi
    UA_SHALLOW=0
    [ "$(git -C "$APP" rev-parse --is-shallow-repository 2>/dev/null)" = true ] && UA_SHALLOW=1
    if [ "$DRY_RUN" = 1 ]; then
        row "App folder" "would bring $(short "$APP") up to date with $REF (fast-forward only)"
        return 0
    fi
    begin "App folder" "bringing $(short "$APP") up to date ..."
    # a shallow copy (the installer's own) stays shallow; a full clone of yours is fetched as a full clone
    if [ "$UA_SHALLOW" = 1 ]; then set -- --depth 1; else set --; fi
    if ! logged git -C "$APP" fetch -q "$@" -- origin "$REF"; then
        finish "not done"
        warn "" "it could not be fetched (kept as it is; the log says why)"
        return 0
    fi
    UA_NEW=$(git -C "$APP" rev-parse FETCH_HEAD 2>/dev/null)
    if [ "$UA_NEW" = "$UA_BEFORE" ]; then
        finish "already up to date"
        return 0
    elif git -C "$APP" merge-base --is-ancestor HEAD FETCH_HEAD 2>/dev/null; then
        logged git -C "$APP" merge -q --ff-only FETCH_HEAD \
            || { finish "not done"; fail "$(short "$APP") could not be brought up to date" "run the same command again"; }
        finish
    elif [ "$UA_SHALLOW" = 1 ] && [ -n "$UA_MARK" ] && [ "$UA_MARK" = "$UA_BEFORE" ]; then
        # a shallow copy cannot show the ancestry: this is still exactly the commit the installer put here, with no
        # change of yours, so moving it forward loses nothing
        logged git -C "$APP" reset -q --keep FETCH_HEAD || { finish "not done"; fail "$(short "$APP") could not be brought up to date" "run the same command again"; }
        finish
    elif [ "$UA_SHALLOW" = 0 ] && git -C "$APP" merge-base --is-ancestor FETCH_HEAD HEAD 2>/dev/null; then
        finish "kept as it is"
        more "it has commits of yours that $REF does not have yet"
        return 0
    elif [ "$UA_SHALLOW" = 0 ]; then
        finish "kept as it is"
        more "it and $REF have each moved on (commits on both sides), so it is not moved"
        return 0
    else
        finish "kept as it is"
        more "it is not the commit the installer put here, and a shallow copy cannot show what changed"
        return 0
    fi
    [ -n "$UA_MARK" ] && git -C "$APP" rev-parse HEAD >"$APP/.git/neuroscifi-installed" 2>/dev/null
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
        if [ -e "$VENV" ] || [ -L "$VENV" ]; then
            # only an environment this installer made (it carries a mark) is replaced; any other is yours
            if [ -n "$IN_PLACE" ] || [ ! -f "$VENV/.neuroscifi-installer" ] || ! mine "$VENV"; then
                fail "$(short "$VENV") is not a Python 3.12 environment, and the installer did not make it" \
                    "remove it (rm -rf $(shown "$VENV")) and run the same command again"
            fi
            logged rm -rf "$VENV"
        fi
        if [ "$PY312" = 1 ]; then
            begin "Python" "creating the Python 3.12 environment ..."
        else
            begin "Python" "downloading Python 3.12 and creating the environment (about 30 MB) ..."
        fi
        logged "$UV" venv -p 3.12 "$VENV" \
            || { finish "not done"; fail "the Python 3.12 environment could not be created" "run the same command again; if it stops again, the log says why"; }
        : >"$VENV/.neuroscifi-installer"
        PY_VERSION=$("$VENV/bin/python" -c 'import platform; print(platform.python_version())' 2>/dev/null)
        finish "done: Python $PY_VERSION"
        done_add python
    fi
    if [ "$DRY_RUN" = 1 ]; then
        row "Packages" "would install NeuroSciFi's Python packages: uv pip install -e '.[web,crypto]'"
        return 0
    fi
    IP_NEW=0
    case " $DONE " in *" app "*|*" python "*) IP_NEW=1 ;; esac
    if [ "$INDEX_DOWN_OK" = 1 ] && [ "$IP_NEW" = 0 ]; then
        # the package index does not answer, and nothing new needs a package: what is installed stays
        warn "Packages" "kept as they are: $INDEX_HOST does not answer"
        APP_VERSION=$("$VENV/bin/nsf" --version 2>/dev/null | awk '{ print $2 }')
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
    LN_OLD=
    [ -L "$LINK" ] && LN_OLD=$(readlink "$LINK")
    # a link that leads nowhere, or to another NeuroSciFi's nsf, is this installer's to replace; anything else is not
    LN_REPLACE=0
    if [ -n "$LN_OLD" ] && [ "$LN_OLD" != "$NSF" ]; then
        if [ ! -e "$LINK" ]; then
            LN_REPLACE=1
        else
            case $LN_OLD in */.venv/bin/nsf) is_app "${LN_OLD%/.venv/bin/nsf}" && LN_REPLACE=1 ;; esac
        fi
    fi
    if [ -n "$LN_OLD" ] && [ "$LN_OLD" = "$NSF" ]; then
        row "nsf" "$(short "$LINK") already points to this install"
        NSF_SAY=nsf
    elif [ "$LN_REPLACE" = 1 ] && [ "$DRY_RUN" = 1 ]; then
        row "nsf" "would point $(short "$LINK") to $(short "$NSF") (it points to $(short "$LN_OLD"))"
        NSF_SAY=nsf
    elif [ "$LN_REPLACE" = 1 ]; then
        { ln -s "$NSF" "$LINK.new.$$" && mv -f "$LINK.new.$$" "$LINK"; } 2>/dev/null \
            || { rm -f "$LINK.new.$$"; fail "$(short "$LINK") could not be pointed to this install" "run the same command again"; }
        row "nsf" "$(short "$LINK") now points to this install (it pointed to $(short "$LN_OLD"))"
        NSF_SAY=nsf
        done_add link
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
                more "$(short "$BIN_DIR") is not on your PATH yet. To type nsf in a new terminal, add this line to your"
                more "shell's startup file (~/.profile, or ~/.bashrc, ~/.zshrc), then open a new terminal:"
                more "  export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
        esac
    else
        NSF_SAY=$(short "$NSF")
    fi
}

# ---- Initialize, Awaken ---------------------------------------------------------------------------------------------

run_setup() {
    set -- setup
    # after an earlier setup, no profile is passed unless --core or --standard was typed: setup keeps what it recorded
    if [ "$CORE" = 1 ] || { [ "$KEEP_RECORD" != 1 ] && [ "$PROFILE" = core ]; }; then set -- "$@" --core; fi
    [ "$WANT_STANDARD" = 1 ] && set -- "$@" --full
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
    out "    3. Keep this window open while you use it: closing it, or Ctrl-C here, stops your Neuro agent."
    out "       To start it again later: $NSF_SAY start"
    [ "$DRY_RUN" = 1 ] && { more "(would run: nsf start)"; return 0; }
    out ""
    cleanup
    TMP='' PARTIAL=''
    # Ctrl-C is nsf start's to handle (it stops NeuroSciFi); the installer only waits for it, then exits with 3 when a
    # part needed attention and start ended as asked (0 or Ctrl-C), else with start's own code
    trap ':' INT TERM
    if [ "$TTY" = 1 ]; then "$NSF" start </dev/tty; else "$NSF" start </dev/null; fi
    START_RC=$?
    log "nsf start exit $START_RC"
    if [ "$ATTENTION" = 1 ] && { [ "$START_RC" = 0 ] || [ "$START_RC" = 130 ]; }; then exit 3; fi
    exit "$START_RC"
}

# ---- the run ----------------------------------------------------------------------------------------------------------

main() {
    if [ "${1:-}" != __nsf_installer_complete__ ]; then
        printf 'install.sh: this copy of the installer is incomplete (cut short while downloading?); get it again\n' >&2
        exit 2
    fi
    shift
    QUIET=0 TMP='' PARTIAL='' YES=0 IN_WINDOW=0 WINDOW_MARK=''
    # the window a download opened for itself (in_a_window): a hidden first argument, never shown in --help or the log
    if [ "$FROM_DOWNLOAD" = 1 ] && [ "${1:-}" = --nsf-window-mark ] && [ $# -ge 2 ]; then
        case $2 in */nsf-window.*) WINDOW_MARK=$2; shift 2 ;; esac
    fi
    trap at_exit EXIT
    # Nothing made here is writable by others, whatever the account's umask (Ubuntu gives a login shell 002).
    umask "$(printf '%03o' $(( 0$(umask) | 022 )))"
    NL='
'
    CHECK=0 JSON=0 CORE=0 WANT_STANDARD=0 YES=0 NO_START=0 DRY_RUN=0 QUIET=0 ATTENTION=0 KEEP_RECORD=0 INDEX_DOWN_OK=0
    DIR_ARG='' SOURCE='' REPO=$DEFAULT_REPO REF=main WITHOUT='' STAGE=Prepare STAGE_STARTED='' LOG_OPEN='' LOG_TRIED=''
    TMP='' PARTIAL='' UV='' UV_VERSION='' APP_VERSION='' PY_VERSION='' DONE='' NSF='' NSF_SAY=nsf
    parse_args "$@" || exit 2
    if [ "$CORE" = 1 ] && [ "$WANT_STANDARD" = 1 ]; then
        printf 'install.sh: --core and --standard ask for two different installs: choose one\n' >&2
        exit 2
    fi
    REPO_SAFE=$(safe_url "$REPO")
    ARGS_SHOWN=$(shown "$@")
    ARGS_LOGGED=$(shown_safe "$@")
    [ "$JSON" = 1 ] && QUIET=1
    colours
    GIT_TERMINAL_PROMPT=0       # git never asks for a password: a repository that needs one is an error, said plainly
    GIT_HTTP_LOW_SPEED_LIMIT=1000 GIT_HTTP_LOW_SPEED_TIME=60     # and a stalled fetch stops instead of hanging
    export GIT_TERMINAL_PROMPT GIT_HTTP_LOW_SPEED_LIMIT GIT_HTTP_LOW_SPEED_TIME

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
    in_a_window "$@"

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
    # an earlier run for this same app folder (the state names it)
    ST_DIR=$(sed -n 's/.*"choices": {"profile": "[^"]*", "without": \[[^]]*\], "dir": "\([^"]*\)".*/\1/p' \
        "$STATE_FILE" 2>/dev/null | head -n 1)
    if [ "$CHECK" != 1 ] && [ "$DRY_RUN" != 1 ] && [ -f "$STATE_FILE" ] && [ "$ST_DIR" = "$APP" ]; then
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
    # the install: --core when typed; else, on a run after setup, the one setup recorded (setup keeps it, so nothing
    # is passed); else the recommended one
    KEEP_RECORD=0
    if [ "$CORE" = 1 ]; then PROFILE=core
    elif [ "$WANT_STANDARD" = 1 ]; then PROFILE=standard
    elif [ -n "$RECORD_PROFILE" ]; then
        KEEP_RECORD=1
        if [ "$RECORD_PROFILE" = core ]; then PROFILE=core; else PROFILE=standard; fi
    elif [ "$RECOMMEND" = core ]; then PROFILE=core
    else PROFILE=standard; fi
    prepare_report
    if [ "$MACHINE" = mac ] && [ "$WANT_STANDARD" = 1 ] && [ "$RECOMMEND" != unsupported ]; then
        out ""
        out "  --standard: the standard install's services run in Docker with an NVIDIA GPU, which a Mac does not have."
        out "  On a Mac: the core install (leave out --standard). Nothing was changed."
        exit 2
    fi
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
    if [ "$CHECK" = 1 ]; then
        out ""
        CK_FLAGS=
        [ "$CORE" = 1 ] && CK_FLAGS=" --core"
        [ "$WANT_STANDARD" = 1 ] && CK_FLAGS=" --standard"
        for CK_NAME in $WITHOUT; do CK_FLAGS="$CK_FLAGS --without $CK_NAME"; done
        out "  This was a check only: nothing was changed. To install:"
        out "    $PAGE_COMMAND${CK_FLAGS:+ -s --$CK_FLAGS}"
        exit 0
    fi

    # one account's install, in its own home folder: a HOME of another account (sudo without -H) is refused
    if ! mine_dir "$HOME"; then
        STAGE=Install LOG_TRIED=1      # and nothing is written there, not even the log
        if [ "$(id -u)" = 0 ]; then
            fail "this runs as root, but HOME ($HOME) belongs to another account" \
                "run the installer as yourself, without sudo (it installs for your own account)"
        fi
        fail "HOME ($HOME) is not a folder of your account" "run the installer with HOME set to your own home folder"
    fi
    stage Install
    if [ "$CORE" = 1 ]; then row "Installing" "the core install (you chose --core)"
    elif [ "$WANT_STANDARD" = 1 ] && [ "$RECOMMEND" = standard ]; then row "Installing" "the standard install (you chose --standard)"
    elif [ "$WANT_STANDARD" = 1 ]; then
        row "Installing" "the standard install, as you chose with --standard, although it is not recommended here:"
        more "the reasons are under Recommended above"
    elif [ "$KEEP_RECORD" = 1 ] && [ "$PROFILE" = core ]; then row "Installing" "the core install you set up before"
    elif [ "$KEEP_RECORD" = 1 ]; then row "Installing" "the standard install you set up before"
    elif [ "$PROFILE" = core ]; then row "Installing" "the core install (recommended)"
    else row "Installing" "the standard install (recommended)"; fi
    [ -n "$WITHOUT" ] && row "Left out" "$WITHOUT"
    TTY=0; has_tty && TTY=1
    ask_go_ahead
    trap on_interrupt INT TERM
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

main __nsf_installer_complete__ "$@"
