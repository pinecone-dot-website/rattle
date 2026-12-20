#!/bin/bash
# Run via sudo. The original recordings and TLS configuration stay on the host.
set -euo pipefail
[[ $EUID == 0 ]]
base=/opt/fable-live
vhost=/etc/nginx/sites-available/fable-mvp.fyi
if cmp -s "$base/live.conf" "$vhost"; then
    install -m 0644 "$base/static.conf" "$vhost.restore"
    mv -fT "$vhost.restore" "$vhost"
elif ! cmp -s "$base/static.conf" "$vhost"; then
    echo "Virtual host changed since activation. Disabling checks. Review $base/static.conf before restoring." >&2
    systemctl disable --now fable-live.service
    exit 1
fi
/usr/sbin/nginx -t
systemctl reload nginx
systemctl disable --now fable-live.service
echo "Recordings restored. Live verification disabled."
