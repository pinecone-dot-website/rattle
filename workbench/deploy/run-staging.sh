#!/bin/bash
# Run only as an unprivileged account. No TCP listeners.
set -euo pipefail
umask 077
release=$(cd "$(dirname "$0")" && pwd)
run=${1:?private runtime directory required}
[[ $EUID -ne 0 && $run =~ ^/[a-zA-Z0-9./_-]+$ && -O $run && ! -L $run ]]
cd "$run"
[[ ! -e front.sock && ! -L front.sock ]]
private=$(mktemp -d "$run/jobs.XXXXXXXX")
pids=()
cleanup() {
    trap - EXIT TERM INT
    if (( ${#pids[@]} )); then
        kill "${pids[@]}" 2>/dev/null || true
        wait || true
    fi
    if [[ -S $run/front.sock ]]; then unlink "$run/front.sock"; fi
    rm -rf -- "$private"
}
trap cleanup EXIT
trap 'exit 1' INT TERM
cd "$private"
export PYTHONDONTWRITEBYTECODE=1
/usr/bin/python3 "$release/workbench/worker.py" serve "$private/worker.sock" &
pids+=("$!")
PYTHONPATH="$release/deps" /usr/bin/python3 "$release/workbench/staging.py" "$private" &
pids+=("$!")
sed "s|listen unix:front.sock;|listen unix:$run/front.sock;|" "$release/workbench/staging-nginx.conf" > private.conf
/usr/sbin/nginx -p "$private/" -c "$private/private.conf" -e stderr &
pids+=("$!")
for _ in {1..100}; do
    if [[ -S worker.sock && -S api.sock && -S $run/front.sock ]]; then
        chmod 660 "$run/front.sock"
        echo "Private staging ready"
        wait -n
        exit 1
    fi
    sleep .1
done
echo "Timed out waiting for staging" >&2
exit 1
