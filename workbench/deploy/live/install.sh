#!/bin/bash
# Executed inside the verified root-only package by activate.sh.
set -euo pipefail
umask 022
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $EUID == 0 && $PWD == /root/fable-release.* ]]
base=/opt/fable-live
account=fable-live
service=fable-live.service
unit=/etc/systemd/system/$service
vhost=/etc/nginx/sites-available/fable-mvp.fyi
web=/var/www/fable-mvp-live
socket=/run/fable-live/gateway/front.sock
[[ ! -L $vhost && $(readlink /etc/nginx/sites-enabled/fable-mvp.fyi) == "$vhost" ]]
echo "96e56c385b5b368577a744b733253a5b0a947d1228862c2ccb00376b732af0f3  $vhost" | sha256sum -c -
nginx -t
[[ -s /var/www/fable-mvp.fyi/experiments/playground/index.html ]]
for lab in playground ledger retry factory overflow; do
    grep -q 'Live beta' "site/experiments/$lab/index.html"
done
[[ -s site/.well-known/security.txt && -s site/preview.png ]]
if systemctl is-active --quiet "$service"; then
    echo "The live service is already running." >&2
    exit 1
fi
if [[ -e $base || -e $unit || -e $web ]]; then
    [[ ! -L $base && ! -L $unit && ! -L $web && -f $base/managed-by-fable ]]
fi
if ! getent passwd "$account" >/dev/null; then
    useradd --system --user-group --create-home --home-dir /var/lib/fable-live --shell /usr/sbin/nologin "$account"
fi
[[ $(getent passwd "$account" | cut -d: -f6,7) == /var/lib/fable-live:/usr/sbin/nologin ]]
uid=$(id -u "$account")
[[ $(id -Gn "$account") == "$account" && $uid -ne 0 ]]
install -d -o root -g root -m 0755 "$base"
touch "$base/managed-by-fable"
install -m 0644 "$vhost" "$base/static.conf"
install -m 0644 limits.conf routes.conf smoke.py "$base/"
install -m 0755 rollback.sh "$base/rollback.sh"
release=$(mktemp -d "$base/release.XXXXXXXX")
tar --no-same-owner --no-same-permissions -xzf api.tgz -C "$release" antt bubblewrap workbench deps
install -m 0755 run-staging.sh "$release/run-staging.sh"
chmod -R a+rX,go-w "$release"
chown root:"$account" "$release"
chmod 0750 "$release"
ln -s "$release" "$base/app.new"
mv -fT "$base/app.new" "$base/app"
# Keep the original recordings-only web root untouched.
install -d -m 0755 "$web"
cp -R site/. "$web/"
chmod -R a+rX,go-w "$web"
# Limit all checker scopes together, including a job draining during a restart.
slice="user-$uid.slice"
install -d -m 0755 "/etc/systemd/system/$slice.d"
cat > "/etc/systemd/system/$slice.d/50-fable.conf" <<'UNIT'
[Slice]
CPUQuota=50%
MemoryMax=512M
MemorySwapMax=0
TasksMax=128
UNIT
sed "s/UID_NUMBER/$uid/g" fable-live.service > "$unit"
systemd-analyze verify "$unit"
systemctl daemon-reload
loginctl enable-linger "$account"
systemctl start "user@$uid.service"
# Roll back on any failure, including a bad certificate, unhealthy worker or failed reload.
rollback() {
    code=$?
    trap - EXIT INT TERM HUP
    echo "Activation failed. Restoring recordings." >&2
    "$base/rollback.sh" || echo "Rollback needs attention. See $base/static.conf." >&2
    exit "$code"
}
trap rollback EXIT
trap 'exit 1' HUP INT TERM
systemctl enable --now "$service"
wait_ready() {
    for _ in {1..120}; do
        if systemctl is-active --quiet "$service" && [[ -S $socket ]] &&
           [[ $(stat -c %a "$socket" 2>/dev/null) == 660 ]] &&
           runuser -u www-data -- test -w "$socket"; then return 0; fi
        sleep .2
    done
    journalctl --no-pager -u "$service" -n 20 >&2
    return 1
}
wait_ready
runuser -u www-data -- /usr/bin/python3 -I "$base/smoke.py" --socket "$socket"
# Exercise supervised recovery before exposing the API.
old=$(systemctl show "$service" -p MainPID --value)
systemctl kill --kill-whom=main --signal=TERM "$service"
for _ in {1..100}; do
    new=$(systemctl show "$service" -p MainPID --value)
    if [[ $new != 0 && $new != "$old" ]]; then break; fi
    sleep .2
done
[[ $new != 0 && $new != "$old" ]]
wait_ready
runuser -u www-data -- /usr/bin/python3 -I "$base/smoke.py" --socket "$socket"
echo "PASS supervised restart"
# Insert only the Fable directives. Preserve both Certbot-managed server blocks.
sed -e '1iinclude /opt/fable-live/limits.conf;' \
    -e 's|^    root /var/www/fable-mvp.fyi;$|    root /var/www/fable-mvp-live;\n    include /opt/fable-live/routes.conf;|' \
    "$base/static.conf" > "$base/live.conf"
grep -q '^    include /opt/fable-live/routes.conf;' "$base/live.conf"
cmp "$base/static.conf" "$vhost"
install -m 0644 "$base/live.conf" "$vhost.new"
mv -fT "$vhost.new" "$vhost"
nginx -t
systemctl reload nginx
for _ in {1..30}; do
    if curl --resolve fable-mvp.fyi:443:127.0.0.1 --max-time 3 -fsS \
        https://fable-mvp.fyi/experiments/playground/ -o page.html && grep -q 'Live beta' page.html; then break; fi
    sleep .3
done
runuser -u www-data -- /usr/bin/python3 -I "$base/smoke.py" --edge
systemctl is-active "$service"
trap - EXIT HUP INT TERM
echo "Live beta active at https://fable-mvp.fyi/experiments/"
echo "Restore recordings with sudo /opt/fable-live/rollback.sh"
