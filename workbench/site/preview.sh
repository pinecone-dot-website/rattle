#!/usr/bin/env bash
# Connect an already-running private instance to an isolated local Hugo build.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ -f .env ]]; then source .env; fi
: "${DEPLOY_HOST:?Set DEPLOY_HOST in the private site .env file}"
socket=${1:-/run/fable-staging/front.sock}
[[ $socket =~ ^/[a-zA-Z0-9_./-]+/front[.]sock$ ]] || exit 2
umask 077
tmp=$(mktemp -d /tmp/fable-ui.XXXXXXXX)
cleanup() {
  if [[ -n ${tunnel:-} ]]; then
    kill "$tunnel" 2>/dev/null || true
    wait "$tunnel" || true
  fi
  rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 1' TERM INT
hugo --environment staging --minify --panicOnWarning --destination "$tmp/site"
ssh -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 \
  -L "$tmp/api.sock:$socket" "$DEPLOY_HOST" \
  "test -S $socket && test -w $socket && echo ready && while test -S $socket; do sleep 5; done" >"$tmp/status" &
tunnel=$!
for _ in {1..100}; do
  if [[ -S $tmp/api.sock ]] && grep -qx ready "$tmp/status"; then
    uv run --with-requirements ../requirements-staging.txt python preview.py "$tmp/site" "$tmp/api.sock" --tunnel-pid "$tunnel"
    exit 0
  fi
  kill -0 "$tunnel" 2>/dev/null || break
  sleep .1
done
echo "Cannot reach the private staging socket. Check the service and SSH access." >&2
exit 1
