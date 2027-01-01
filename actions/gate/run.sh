#!/usr/bin/env bash
# Usage: run.sh from action.yml in an empty runner workspace.
set -euo pipefail
umask 077
# What the runner and action.yml set. TOKEN may be empty (no read access needed).
: "${SENSITIVE:?}" "${HOST:?}" "${TOKEN?}" "${RUNNER_TEMP:?}" "${GITHUB_ACTION_PATH:?}" "${GITHUB_SERVER_URL:?}"
: "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}" "${GITHUB_RUN_ID:?}" "${GITHUB_RUN_ATTEMPT:?}" "${GITHUB_STEP_SUMMARY:?}"
# Keep runner command files private to this shell, including during checkout and uv bootstrap.
summary_file=${GITHUB_STEP_SUMMARY}
unset GITHUB_STEP_SUMMARY GITHUB_OUTPUT GITHUB_PATH GITHUB_ENV GITHUB_STATE ACTIONS_RUNNER_INPUT_JITCONFIG
exec 3>&1
case ${SENSITIVE} in
    true)
        # Even a failed mount or report directory must not expose host paths.
        exec >/dev/null 2>&1
        [[ ${HOST} == self-hosted ]] || exit 1
        export REPORT="/cache/logs/${GITHUB_REPOSITORY}/${GITHUB_RUN_ID}/${GITHUB_RUN_ATTEMPT}"
        ;;
    false) export REPORT="${RUNNER_TEMP}/gate" ;;
    *) exit 1 ;;
esac
# Set these before uv resolves the reporter itself. Bind mounts can share a device with /.
if [[ ${HOST} == self-hosted ]] && mountpoint -q /cache 3>&-; then
    export UV_CACHE_DIR=/cache/uv CARGO_HOME=/cache/cargo npm_config_cache=/cache/npm
    export pnpm_config_store_dir=/cache/pnpm-store
elif [[ ${SENSITIVE} == true ]]; then
    exit 1
fi
mkdir -p "${REPORT%/*}" 3>&-
mkdir "${REPORT}" 3>&-
if [[ ${SENSITIVE} == true ]]; then
    exec >"${REPORT}/gate.log" 2>&1
fi

# Bootstrap failures happen before the Python reporter can start.
# shellcheck disable=SC2329 # called by the EXIT trap below
bootstrap_failure() {
    local code=$?
    if [[ ! -f ${REPORT}/ci-summary.json ]]; then
        printf '{"stages":[{"name":"bootstrap","seconds":%d,"exit_code":%d}],"exit_code":%d,"failure_class":"bootstrap","cache_hits":{},"junit":{"tests":0,"failures":0,"errors":0,"skipped":0}}\n' \
            "${SECONDS}" "${code}" "${code}" >"${REPORT}/ci-summary.json"
        printf 'Gate exit=%d stages=1\n' "${code}" >>"${summary_file}"
        printf 'Gate exit=%d stages=1\n' "${code}" >&3
    fi
}
trap bootstrap_failure EXIT

# Only this shell may write counts to the original stdout.
auth=$(printf 'x-access-token:%s' "${TOKEN}" | base64 -w0 3>&-)
unset TOKEN
git init -q 3>&-
git remote add origin "${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}.git" 3>&-
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.extraheader GIT_CONFIG_VALUE_0="AUTHORIZATION: basic ${auth}" \
    git fetch --quiet --tags origin "${GITHUB_SHA}" '+refs/heads/*:refs/remotes/origin/*' 3>&-
unset auth
git checkout --quiet --detach "${GITHUB_SHA}" 3>&-

export PATH="${HOME}/.local/bin:${PATH}"
if ! command -v uv >/dev/null; then
    python3 -m venv "${RUNNER_TEMP}/bootstrap" 3>&-
    "${RUNNER_TEMP}/bootstrap/bin/pip" install uv==0.13.15 3>&-
    export PATH="${RUNNER_TEMP}/bootstrap/bin:${PATH}"
fi
status=0
BOOTSTRAP_SECONDS="${SECONDS}" uv run --script "${GITHUB_ACTION_PATH}/gate.py" 3>&- || status=$?
if [[ -f ${REPORT}/counts.txt ]]; then
    read -r counts <"${REPORT}/counts.txt"
    pattern='^Gate exit=-?[0-9]+ stages=[0-9]+( tests=[0-9]+ failures=[0-9]+ errors=[0-9]+ skipped=[0-9]+)?$'
    [[ ${counts} =~ ${pattern} ]] || exit 1
    printf '%s\n' "${counts}" >&3
    printf '%s\n' "${counts}" >>"${summary_file}"
elif [[ ${status} == 0 ]]; then
    exit 1
fi
exit "${status}"
