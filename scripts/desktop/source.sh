#!/usr/bin/env bash
# Git Bash uses its own POSIX ssh and permissions on Windows runners.
set +x
set -euo pipefail
exec 4>&2 </dev/null >/dev/null 2>&1
phase=inputs
trap 'echo "Source check failed: $phase" >&4' ERR
umask 077
[[ $SOURCE_REPOSITORY =~ ^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$ && -n $SRC_DEPLOY_KEY ]]
read -r version revision < <(tr -d '\r' < scripts/desktop/candidate.txt)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && $revision =~ ^[a-f0-9]{40}$ ]]
host=$(cd scripts/promotion && "$PY" -B -c 'from source import HOST; print(HOST.strip(),end="")')
phase=setup
cd "$RUNNER_TEMP"
mkdir client-git client-src
cd client-git
trap 'rm -f identity known_hosts' EXIT
printf '%s\n' "$SRC_DEPLOY_KEY" | tr -d '\r' > identity
unset SRC_DEPLOY_KEY
printf '%s\n' "$host" > known_hosts
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
git init -q
# Do not let MSYS translate the full shell command as a single Windows path.
export MSYS2_ENV_CONV_EXCL=GIT_SSH_COMMAND
export PATH="/usr/bin:$PATH"
export GIT_SSH_COMMAND='ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile=known_hosts -i identity'
phase=fetch
if ! git fetch --quiet --no-recurse-submodules --no-tags --depth=1 --no-write-fetch-head \
  "git@github.com:$SOURCE_REPOSITORY.git" "refs/heads/build/desktop-$version:refs/heads/client" 2>fetch.log; then
  for hint in 'Permission denied' 'Host key verification failed' 'cannot spawn' 'Connection timed out' \
      'No such file' 'not found' 'invalid format' 'resolve hostname' 'bad permissions' 'unable to access' \
      'Could not resolve' 'is not a git command' 'Connection reset' 'bad config' 'unprotected private key'; do
    if grep -qiF "$hint" fetch.log; then echo "Fetch: $hint" >&4; fi
  done
  rm -f fetch.log
  echo 'Source transfer failed' >&4
  exit 1
fi
rm -f fetch.log
rm -f identity known_hosts
unset SOURCE_REPOSITORY GIT_SSH_COMMAND
phase=pin
[[ $(git rev-parse --verify 'client^{commit}') = "$revision" ]]
phase=archive
git archive client desktop/{Cargo.toml,Cargo.lock,nsh.json,theme.json,src,bitbit.ico} \
  web/public/{bitbit,bitbit-ui,bitbit-small}.png LICENSE notices/Desktop.txt | tar -xf - -C ../client-src
