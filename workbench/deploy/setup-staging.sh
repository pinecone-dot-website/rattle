#!/bin/bash
# Run as the SSH operator in a terminal. sudo prompts locally on the host.
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID -ne 0 && $(uname -m) == x86_64 ]]
account=fable-staging
base=/opt/fable-staging
runtime=/run/fable-staging
digest=${1:?pass the SHA-256 digest of the tested api.tgz}
[[ $digest =~ ^[0-9a-f]{64}$ ]]
echo "$digest  api.tgz" | sha256sum -c -
if systemctl is-active --quiet fable-staging.service; then
    echo "A staging instance is already running." >&2
    exit 1
fi
sudo -v
if ! getent passwd "$account" >/dev/null; then
    sudo useradd --system --user-group --create-home --home-dir /var/lib/fable-staging \
        --shell /usr/sbin/nologin "$account"
fi
[[ $(getent passwd "$account" | cut -d: -f6,7) == /var/lib/fable-staging:/usr/sbin/nologin ]]
[[ $(id -Gn "$account") == "$account" && $(id -u "$account") -ne 0 ]]
uid=$(id -u "$account")
sudo loginctl enable-linger "$account"
sudo install -d -m 0750 -o root -g "$account" "$base"
release=$(sudo mktemp -d "$base/release.XXXXXXXX")
sudo install -m 0600 api.tgz "$release/api.tgz"
echo "$digest  $release/api.tgz" | sudo sha256sum -c -
sudo tar --no-same-owner --no-same-permissions -xzf "$release/api.tgz" -C "$release" antt bubblewrap workbench deps
sudo install -o root -g root -m 0755 run-staging.sh "$release/run-staging.sh"
sudo chmod -R a+rX,go-w "$release"
sudo unlink "$release/api.tgz"
# Only the operator's private group may traverse to nginx. The worker and API
# sockets live in a separate 0700 directory, hidden even from that group.
[[ $(id -gn) == "$(id -un)" ]]
sudo install -d -o "$account" -g "$(id -gn)" -m 2710 "$runtime"
sudo systemd-run --unit=fable-staging --collect --uid="$account" \
    --property=RuntimeMaxSec=2h --property=TimeoutStopSec=8s \
    --property=NoNewPrivileges=yes --property=MemoryMax=192M --property=TasksMax=64 \
    --setenv="XDG_RUNTIME_DIR=/run/user/$uid" \
    /bin/bash "$release/run-staging.sh" "$runtime"
for _ in {1..100}; do
    if [[ -S $runtime/front.sock && -w $runtime/front.sock ]]; then
        echo "Staging ready for two hours on $runtime/front.sock"
        exit 0
    fi
    sleep .1
done
sudo systemctl status --no-pager fable-staging.service
exit 1
