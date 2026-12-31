#!/usr/bin/env bash
# Only the fixed workflow step names are public. No log files, actions command
# channels, credentials or runner environment passed on to private commands.
set +x
set -euo pipefail
exec </dev/null >/dev/null 2>&1 3>&-
if [[ $1 != --isolated ]]; then
  cd "$RUNNER_TEMP/producer"
  exec env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 \
    CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}" RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" \
    GITHUB_RUN_ID="$GITHUB_RUN_ID" GITHUB_RUN_ATTEMPT="$GITHUB_RUN_ATTEMPT" \
    SOURCE_SHA="$SOURCE_SHA" TAG="$TAG" bash "$GITHUB_WORKSPACE/scripts/promotion/build.sh" --isolated "$1"
fi
export RUSTUP_TOOLCHAIN=1.100.1 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
export CARGO_BUILD_JOBS=2 CARGO_INCREMENTAL=0 CARGO_NET_RETRY=5
[[ $(git rev-parse HEAD) == "$SOURCE_SHA" ]]
version=$(python3 scripts/ci-version.py)
[[ -z $TAG || $TAG == "v$version" ]]
case $2 in
  audit)
    [[ $(uname -m) == x86_64 && $(getconf GNU_LIBC_VERSION) == 'glibc 2.39' ]]
    pkg-config --modversion gtk4 | grep -E '^4\.14\.'
    rustup toolchain install "$RUSTUP_TOOLCHAIN" --profile minimal --component clippy,rustfmt
    shellcheck scripts/ci-*.sh
    bash scripts/ci-audit.sh ;;
  server)
    cargo fmt --check
    cargo test --locked ;;
  e2e)
    cargo build --locked
    python3 tests/e2e.py
    python3 -B tests/plugin_options.py
    python3 -B tests/account_e2e.py --fresh
    python3 -B tests/lazycat_e2e.py
    cargo clippy --locked --all-targets -- -D warnings
    cargo clean ;;
  desktop)
    cd desktop
    cargo fmt --check
    cargo test --locked
    cargo clippy --locked --all-targets -- -D warnings
    cargo clean ;;
  client)
    mkdir incoming
    cd desktop
    cargo build --release --locked
    file target/release/bitbit-client | grep 'ELF 64-bit.*x86-64'
    ldd target/release/bitbit-client
    ./target/release/bitbit-client --help
    ./target/release/bitbit-client --extensions
    install -m755 target/release/bitbit-client ../incoming/
    cargo clean ;;
  image)
    image="ghcr.io/ca-x/bitbit:$version"
    # A scratch image only: no provenance sidecar with paths or VCS data.
    BUILDX_GIT_INFO=false docker build --pull --no-cache --network=default --platform=linux/amd64 \
      --provenance=false --sbom=false --label "org.opencontainers.image.revision=$SOURCE_SHA" \
      --label "org.opencontainers.image.version=$version" -t "$image" -f Dockerfile .
    docker image save -o incoming/image.tar "$image"
    docker builder prune --all --force ;;
  bundle)
    bash scripts/ci-bundle.sh ;;
  verify)
    VERSION="$version" RUN_ID="$GITHUB_RUN_ID" ATTEMPT="$GITHUB_RUN_ATTEMPT" bash scripts/ci-verify.sh ;;
  *) exit 1 ;;
esac
