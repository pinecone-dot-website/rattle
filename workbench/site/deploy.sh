#!/usr/bin/env bash
# Build locally, then publish only the static Hugo output to the Fable site.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ -f .env ]]; then
  source .env
fi
: "${DEPLOY_HOST:?Set DEPLOY_HOST in .env}"
: "${DEPLOY_PATH:?Set DEPLOY_PATH in .env}"
[[ $DEPLOY_PATH == /var/www/fable-mvp.fyi ]] || { echo "Unexpected deployment path" >&2; exit 1; }
target="$DEPLOY_PATH"
ssh "$DEPLOY_HOST" "test -d $target && test -w $target && test ! -L $target"

python3 ../record.py
hugo --environment production --minify --cleanDestinationDir --panicOnWarning --baseURL "${DEPLOY_BASE_URL:-https://fable-mvp.fyi/}"
for file in index.html 404.html .well-known/{security.txt,gpc.json,tdmrep.json,qed.txt} llms.txt preview.png experiments/{playground,ledger,retry,factory,overflow}/index.html; do
  test -s "public/$file" || { echo "Missing $file" >&2; exit 1; }
done
rsync -avz --exclude=.DS_Store public/ "$DEPLOY_HOST:$target/"
