#!/bin/bash
# Build the public beta in isolation. Leave the ordinary Hugo build unchanged.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
out=$(mktemp -d /tmp/fable-publish.XXXXXXXX)
python3 ../../record.py
(cd ../../site && hugo --environment live --minify --panicOnWarning --destination "$out/site")
for lab in playground ledger retry factory overflow; do
    grep -q 'Live beta' "$out/site/experiments/$lab/index.html"
done
for file in install.sh rollback.sh activate.sh ../run-staging.sh; do
    bash -n "$file"
done
cp install.sh rollback.sh smoke.py fable-live.service limits.conf routes.conf ../run-staging.sh "$out/"
cp activate.sh "$out/"
cd "$out"
python3 -m tarfile -c live.tgz install.sh rollback.sh smoke.py fable-live.service limits.conf routes.conf run-staging.sh site
shasum -a 256 live.tgz
echo "Release directory $out"
