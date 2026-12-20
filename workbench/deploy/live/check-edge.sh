#!/bin/bash
# Test the exact public locations against staging, with no public listener.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[[ $EUID -ne 0 && -w /run/fable-staging/front.sock ]]
tmp=$(mktemp -d /tmp/fable-edge.XXXXXXXX)
cleanup() {
    if [[ -n ${pid:-} ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" || true
    fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 1' TERM INT
sed 's|/run/fable-live/gateway/front.sock|/run/fable-staging/front.sock|' routes.conf > "$tmp/routes.conf"
cp limits.conf "$tmp/"
cat > "$tmp/nginx.conf" <<'NGINX'
daemon off;
pid edge.pid;
error_log stderr crit;
events { worker_connections 64; }
http {
    access_log off;
    client_body_temp_path body;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    include limits.conf;
    server {
        listen unix:edge.sock;
        server_name fable-mvp.fyi;
        include routes.conf;
    }
}
NGINX
cd "$tmp"
/usr/sbin/nginx -p "$tmp/" -e stderr -c "$tmp/nginx.conf" -t
/usr/sbin/nginx -p "$tmp/" -e stderr -c "$tmp/nginx.conf" &
pid=$!
for _ in {1..50}; do
    if [[ -S edge.sock ]]; then break; fi
    sleep .1
done
/usr/bin/python3 -I "$OLDPWD/smoke.py" --socket "$tmp/edge.sock" --edge --limits
