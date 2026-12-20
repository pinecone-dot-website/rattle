#!/bin/bash
# Operator entry point. The expected package digest comes from the trusted build.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(id -un) == eric && $(uname -m) == x86_64 ]]
digest=${1:?pass the SHA-256 digest of live.tgz}
[[ $digest =~ ^[0-9a-f]{64}$ ]]
api=1dd8d1ad1e3bdc3fc29eb78ccfed394623640cfd969c4bf9b208c07de78b668a
printf '%s  live.tgz\n%s  api.tgz\n' "$digest" "$api" | sha256sum -c -
sudo -v
# Recheck the snapshots in a fresh, root-only directory before extraction.
sudo /bin/bash -euc '
    umask 077
    dir=$(mktemp -d /root/fable-release.XXXXXXXX)
    install -m 0600 live.tgz api.tgz "$dir/"
    cd "$dir"
    printf "%s  live.tgz\n%s  api.tgz\n" "$1" "$2" | sha256sum -c -
    tar --no-same-owner --no-same-permissions -xzf live.tgz
    exec /bin/bash ./install.sh
' bash "$digest" "$api"
