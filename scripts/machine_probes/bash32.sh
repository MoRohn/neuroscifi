#!/bin/bash
# The body of the bash 3.2 probe (bash32.py runs it from the repository root and turns its lines into the record).
# Runs the deploy scripts, so it refuses off a GitHub-hosted macOS runner, as bash32.py does: checked first, before
# any command, by hosted_runner_reasons from bash32_guard.sh (bash's own variables, `[` and ~ only). Each failed
# condition is named, without a name or path of this machine; a guard that cannot be read or run refuses too. One
# fact per line, fields separated by a tab:
#   refused <the conditions that failed>
#   bash_version <first line of /bin/bash --version>
#   syntax <service> <exit status of /bin/bash -n> <first error line>
#   print <service and argument> <exit status> <stdout lines> <calls of the fake docker> <first error line>
# Every `run.sh print` runs under /bin/bash with a fake `docker` first on PATH and HOME in a scratch folder.
case "$0" in */*) here=${0%/*} ;; *) here=. ;; esac
reasons=""
if ! . "$here/bash32_guard.sh" 2> /dev/null || ! reasons=$(hosted_runner_reasons 2> /dev/null); then
  printf 'refused\tthe deploy scripts run here only on a GitHub-hosted macOS runner: %s\n' \
    "${reasons:-the guard could not run}"
  exit 0
fi

first() { head -n 1 "$1" | tr '\t' ' ' | cut -c 1-200; }
lines() { wc -l < "$1" | tr -d ' '; }

printf 'bash_version\t%s\n' "$(/bin/bash --version | head -n 1)"
scratch=$(mktemp -d) || exit 1
[ -n "$scratch" ] && [ -d "$scratch" ] || exit 1
mkdir "$scratch/bin" "$scratch/home"
printf '#!/bin/sh\necho "$*" >> "%s/docker.log"\nexit 0\n' "$scratch" > "$scratch/bin/docker"
chmod +x "$scratch/bin/docker"
for script in deploy/*/run.sh; do
  service=$(basename "$(dirname "$script")")
  /bin/bash -n "$script" 2> "$scratch/err"
  status=$?
  printf 'syntax\t%s\t%s\t%s\n' "$service" "$status" "$(first "$scratch/err")"
  case "$service" in
    memory) arguments="embed rerank" ;;
    voice) arguments="asr tts" ;;
    *) arguments="-" ;;
  esac
  for argument in $arguments; do
    [ "$argument" = - ] && argument=""
    : > "$scratch/docker.log"
    HOME="$scratch/home" XDG_CONFIG_HOME="$scratch/home/.config" XDG_DATA_HOME="$scratch/home/.local/share" \
      XDG_STATE_HOME="$scratch/home/.local/state" XDG_CACHE_HOME="$scratch/home/.cache" PATH="$scratch/bin:$PATH" \
      /bin/bash "$script" print $argument > "$scratch/out" 2> "$scratch/err" < /dev/null
    status=$?
    printf 'print\t%s\t%s\t%s\t%s\t%s\n' "$service${argument:+ $argument}" "$status" "$(lines "$scratch/out")" \
      "$(lines "$scratch/docker.log")" "$(first "$scratch/err")"
  done
done
rm -rf "$scratch"
