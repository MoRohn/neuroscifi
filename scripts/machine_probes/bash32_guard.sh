# The guard of bash32.sh, in a file of its own: bash32.sh sources it and calls hosted_runner_reasons before anything
# else, and a test can source this file and call the function alone, so the body that runs the deploy scripts
# (bash32.sh) cannot be reached from a test. Defines one function and runs nothing. bash 3.2 syntax; no command but
# bash's own `[`, `case`, `printf` and ~.
#
# hosted_runner_reasons: on a GitHub-hosted macOS runner prints nothing and returns 0; anywhere else prints the
# conditions that failed, separated by "; ", without a name or path of this machine, and returns 1. The account and
# home conditions do not depend on the environment: `-O` asks whether this uid owns the runner's home, ~runner reads
# the account database.
hosted_runner_reasons() {
  local reasons=""
  [ "${GITHUB_ACTIONS:-}" = true ] || reasons="$reasons; GITHUB_ACTIONS is not true"
  [ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || reasons="$reasons; RUNNER_ENVIRONMENT is not github-hosted"
  case "${OSTYPE:-}" in darwin*) ;; *) reasons="$reasons; not applicable on ${OSTYPE:-an unknown system}" ;; esac
  [ -O /Users/runner ] || reasons="$reasons; the account is not the hosted runner's"
  [ ~runner = /Users/runner ] && [ "${HOME:-}" = /Users/runner ] ||
    reasons="$reasons; the home folder is not the hosted runner's"
  if [ -n "$reasons" ]; then
    printf '%s' "${reasons#; }"
    return 1
  fi
  return 0
}
